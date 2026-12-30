# Concurrency in each mode

Cairo runs PHP in five ways. In every one of them a request (or a script)
can run work at the same time with the [concurrency API](concurrency.md):
`Cairo\async()`, `await()` and `all()`, channels and `select()`,
[contexts with deadlines](context.md) and `offload()`. What changes from one
mode to the next is how requests share a PHP thread.

| Mode | How it starts | Requests on a thread at once | Inside one request | Made for |
|---|---|---|---|---|
| [Fibers](modes.md#fiber-mode) (the default) | `cairo serve server.php`, `cairo run server.php` | many, a fiber each | `async()` tasks run in fibers | apps that keep no request state in globals or statics |
| [Isolated](modes.md#isolated-mode) | `->concurrency('isolated')`, `cairo run --mode isolated` | one | the same | Laravel through Octane, apps with globals |
| [Classic](modes.md#classic-mode) | `->concurrency('classic')` and `scripts()`, `cairo run --mode classic` | one, in a new PHP request | the same; the script itself runs on the thread's stack | WordPress and other script apps |
| [No declaration](modes.md#no-declaration) | `cairo serve public/` | one, PHP's own SAPI request | the same as classic | a folder or a front controller, as under PHP-FPM |
| [`cairo php`](modes.md#cairo-php) | `cairo php script.php` | the script is the thread's one request | the script is the first fiber | commands, workers, scripts |

`cairo run` and its `--mode` are in releases after 0.20.0:
[Choosing the mode](programs.md#choosing-the-mode).

In every mode, a wait that Cairo hooks (`sleep()`, PDO MySQL and
PostgreSQL, curl, streams, the `Cairo\` clients) suspends only the fiber
that waits. Fiber mode uses that between requests; every mode uses it
between the tasks of one request.

What a wait does to a thread, and what happens when one blocks instead, is
shown step by step in [Blocking, in pictures](blocking-in-pictures.md).

## Fiber mode

One thread holds many requests. Each starts in a fiber of its own, and
when its handler waits, only that fiber suspends: the thread runs the next
request meanwhile. This is why one PHP thread can hold thousands of
requests that wait on databases and APIs. Code must keep its request state
on the `Request`, in [Context values](context-values.md) or in
[request-local statics](request-local.md), because other requests run on
the same thread. A request that computes instead of waiting gives way to
them every 5 ms ([time slices](time-slices.md)).

What PHP keeps once for a thread follows from that:

- An output buffer (`ob_start()`) belongs to the request that opened it,
  and inside a request to the `async()` task that did. A request that waits
  with a buffer open keeps its own output. A buffer that a handler leaves
  open is part of its answer when it returns nothing, and is dropped
  otherwise. A fiber the app makes itself (`new Fiber`) writes
  into the buffers of the code that resumed it, as under PHP.
- `set_time_limit()` returns false and changes nothing: PHP's timer would
  stop whichever request runs when it goes off. Use
  [`Middleware::timeout()`](middleware.md).
- `ini_set()`, `date_default_timezone_set()` and `setlocale()` change the
  thread, for every request on it. Set them in `server.php`.
- What a function of PHP's keeps for its next call is the request's own, also
  after a wait (from 0.21): the text that `strtok()` cuts,
  `http_get_last_response_headers()`, the fields that
  `output_add_rewrite_var()` adds to forms, and the seed of `mt_srand()`.
  Before, a request that waited between two such calls could go on with
  another request's. `mb_ereg_search_regs()` and its kin throw a
  `RuntimeException` where another request took their text over: use
  `preg_match_all()`.
- An error handler between `set_error_handler()` and
  `restore_error_handler()` has its own request's errors alone, also where
  the code between them waits (from 0.21). One that a request leaves set
  stays for the thread.
- Your code can wait where PHP calls it: in a `__wakeup()`, in the comparison
  of a `usort()`, in a `__toString()`. Two calls take one request at a time,
  because PHP has one memory for them on a thread: `array_multisort()`, and
  `preg_replace_callback()` with a pattern of 32 groups or more. PHP's own
  waits hold the thread in there, and `Cairo\sleep()` or a channel throws a
  `FiberError`.
- A global variable of your own and a static property are the thread's. The
  superglobals and the session are not: see the next two sections.

<!-- illustration: mode-fibers -->

### `$_GET`, `echo` and `exit()` in fiber mode

PHP's own way to read a request and to answer it works in every mode (in
releases after 0.20.0; before, fiber mode filled no superglobals and sent no
`echo`):

```php
$http->get('/hello', function (): void {
    if (!isset($_GET['name'])) {
        http_response_code(400);
        exit('Who are you?');
    }
    setcookie('seen', '1');
    header('X-Page: hello');
    echo 'Hello, ', htmlspecialchars($_GET['name']);
});
```

Many requests run on one PHP thread, and each has its own of all of these,
also after a wait:

- **To read:** `$_GET`, `$_POST`, `$_FILES`, `$_COOKIE`, `$_REQUEST`,
  `$_SERVER`, `php://input`, `filter_input()` and its kin. What a request
  writes into a superglobal is gone when it ends. `$_SERVER` also has what
  the process's environment and your file put there as the thread started,
  under the request's own keys.
- **To answer:** `echo`, `header()`, `setcookie()`, `http_response_code()`,
  `flush()`, `headers_send()`, `fastcgi_finish_request()`. A handler that
  returns nothing answers with what it echoed. One that returns an answer
  sends that, with the headers and cookies that it set beside it, and what
  it echoed goes to the server's output. A header that the returned
  `Response` names itself counts, and so does its status.
- **`exit()`** ends the request, not the thread. The answer is what was
  echoed until then.

An answer goes whole, with its length, until it is flushed or holds 1 MiB:
from then on it is [streamed](streaming.md#classic-php-echo-flush-and-friends).

A task of `go()` or `async()` reads the superglobals of its request, for as
long as the request runs. What a task echoes is not in the answer: it goes to
the server's output. `exit()` in a task ends the task.

Code that keeps the request in global variables of its own still needs
[isolated](isolated-mode.md) or [classic mode](classic.md).
[`examples/plain-php`](https://github.com/cairophp/cairo/tree/main/examples/plain-php)
is an app that uses each of them, and a session.

### Sessions in fiber mode

PHP's own sessions work in fiber mode too (in releases after 0.20.0; before,
`session_start()` threw an `Error` there):

```php
$http->get('/visits', function (): void {
    session_start();
    $_SESSION['visits'] = ($_SESSION['visits'] ?? 0) + 1;
    echo 'Visit ', $_SESSION['visits'];
});
```

Each request has a session of its own, also after a wait: `$_SESSION`, the
session's id and cookie, `session_name()` and the `session.*` settings. It is
written and closed before the answer goes, as under PHP-FPM.

- **Two requests of one visitor run one after the other**, as under PHP-FPM:
  the second waits in `session_start()` until the first has written the
  session. It holds no thread meanwhile, so other visitors do not wait. Call
  `session_write_close()` as soon as you are done with the session, and the
  visitor's next request goes on earlier.
- **A save handler and session settings that are set in `server.php` before
  the server starts** are for every request: `session_set_save_handler()`,
  `session_name()`, `ini_set('session.save_path', …)`. What a handler sets is
  for its own request.
- **One task of a request uses the session at a time.** While a task waits in
  a session function, a second task of the request that calls one gets a
  `RuntimeException`. Read the session before you start tasks, and write it
  after you have waited for them.
- **Outside an HTTP request** (in a gRPC method, or in a task that runs on
  after its request) `session_start()` throws an `Error`.
- The wait for a session's file, and those of the `redis` save handler,
  suspend only the fiber. The `memcached` save handler's waits hold the thread.

## Isolated mode

A thread runs one request at a time, and the requests that find every
thread busy wait in Go, in one queue ([overload](overload.md) says in which
order). The superglobals
are filled, `echo` and `header()` are the answer, and after each request
Cairo clears them and runs your resets. Inside a request, `async()` tasks
still run in fibers of that request, so their waits overlap. See
[Isolated mode](isolated-mode.md).

<!-- illustration: mode-isolated -->

## Classic mode

Every request is a new PHP request, as under PHP-FPM: the script loads the
app's files, and its globals, functions and constants are its own. The
script runs on its thread's own stack, not in a fiber, so its own waits
hold the thread as they would hold a PHP-FPM worker. Its `async()` tasks run
in fibers of the request, and `await()` lets their waits overlap. See
[Classic mode](classic.md).

<!-- illustration: mode-classic -->

## No declaration

A folder, or a PHP file that declares no `Cairo\App`, is served as nginx and
PHP-FPM serve it: `cairo serve public/`. Each request is PHP's own SAPI
request, with no Cairo PHP code around the script, and Cairo's concurrency
functions are there from its first line. See
[Serving with no declaration](classic.md#serving-with-no-declaration).

<!-- illustration: mode-plain -->

## `cairo php`

The binary is also PHP's command line. A script is the one request of one
PHP thread, and it runs as the first fiber of the scheduler, so its
`async()` tasks overlap their waits. While the script is the only fiber, a
wait uses the thread as under `php`, so a command that starts no task pays
nothing. See [PHP command line](cli.md).

<!-- illustration: mode-cli -->

## The same checks in every mode

This function runs as a route in fiber, isolated and classic mode, as a
script of a folder served with no declaration, and with `cairo php`:

```php
use Cairo\{Channel, Context};
use function Cairo\{async, await, all, sleep, select, offload};

$tasks = [async(fn () => sleep(0.2)), async(fn () => sleep(0.2)), async(fn () => sleep(0.2))];
foreach ($tasks as $task) { await($task); }                        // 200 ms in all

await(all([async(fn () => \usleep(200000)), async(fn () => \usleep(200000))]));

[$key] = select(['never' => new Channel()], 0.05);                 // null after 50 ms

try {
    Context::current()->withTimeout(0.05)->run(fn () => sleep(1));
} catch (Context\DeadlineExceeded $e) {
    // after 50 ms
}

$hash = offload('hash', 'sha256', 'cairo');
```

In each of the five, on Cairo 0.8.1 with PHP 8.6:

| Check | Result |
|---|---|
| three `Cairo\sleep(0.2)` in `async()` tasks | 200 ms |
| two `usleep(200000)` under `all()` | 200 ms |
| two PDO MySQL `SELECT SLEEP(0.2)`, a connection each | 202 ms |
| a `Channel` between a task and its reader | 1, 2, 3 |
| `select()` on a channel nobody sends to, with a 0.05 s timeout | `null` after 50 ms |
| `withTimeout(0.05)` around `sleep(1)` | `Context\DeadlineExceeded` |
| `offload('hash', ...)` | the hash; in place for `cairo php`, whose one thread has no offload pool |
