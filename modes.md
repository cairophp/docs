# Concurrency in each mode

Cairo runs PHP in five ways. In every one of them a request (or a script)
can run work at the same time with the [concurrency API](concurrency.md):
`Cairo\go()`, `async()` and `await()`, channels and `select()`,
[contexts with deadlines](context.md) and `offload()`. What changes from one
mode to the next is how requests share a PHP thread.

| Mode | How it starts | Requests on a thread at once | Inside one request | Made for |
|---|---|---|---|---|
| [Fibers](modes.md#fiber-mode) (the default) | `cairo run server.php` | many, a fiber each | `go()` and `async()` tasks run in fibers | apps that keep no request state in globals or statics |
| [Isolated](modes.md#isolated-mode) | `Config::concurrency('isolated')` | one | the same | Laravel through Octane, apps with globals |
| [Classic](modes.md#classic-mode) | `Config::concurrency('classic')` and `scripts()` | one, in a new PHP request | the same; the script itself runs on the thread's stack | WordPress and other script apps |
| [A folder](modes.md#a-folder) | `cairo run public/` | one, PHP's own SAPI request | the same as classic | a folder of scripts or a front controller, as under PHP-FPM |
| [A script](modes.md#a-script) | `cairo run import.php` | none: no server starts | the script is the first fiber | commands, workers, scripts |

`concurrency()` is a setting of the process, also `app.mode` in
[cairo.yml](configuration.md). The mode is how requests are answered: the
program itself always runs in a fiber.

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
  with a buffer open keeps its own output, and a buffer it leaves open is
  dropped when it ends. A fiber the app makes itself (`new Fiber`) writes
  into the buffers of the code that resumed it, as under PHP.
- `session_start()` throws an `Error`: PHP has one session for a thread,
  which its requests would share. Keep an app with PHP's sessions in
  [isolated mode](isolated-mode.md).
- `set_time_limit()` returns false and changes nothing: PHP's timer would
  stop whichever request runs when it goes off. Use
  [`Middleware::timeout()`](middleware.md).
- `ini_set()`, `date_default_timezone_set()` and `setlocale()` change the
  thread, for every request on it. Set them in the program, before
  `serve()`.
- The superglobals are not filled, and `filter_input()` finds no input:
  read a request from its `Request`.

<!-- illustration: mode-fibers -->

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

## A folder

`cairo run public/` serves a folder as nginx and PHP-FPM serve it. Each
request is PHP's own SAPI request, with no Cairo PHP code around the script,
and Cairo's concurrency functions are there from its first line. See
[Serving a folder](classic.md#serving-a-folder).

<!-- illustration: mode-plain -->

## A script

A file that starts no server is a script. It runs once, as the first fiber of
the scheduler on its thread, so its tasks overlap their waits. While the
script is the only fiber, a wait uses the thread as under `php`, so a command
that starts no task pays nothing. See [Programs](programs.md#a-script) and
[PHP command line](cli.md).

<!-- illustration: mode-cli -->

## The same checks in every mode

This function runs as a route in fiber, isolated and classic mode, as a
script of a folder, and as a script of its own:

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
| `offload('hash', ...)` | the hash; in place in a script, which has no offload threads |
