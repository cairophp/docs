# Blocking, in pictures

PHP developers rarely had to think about blocking: under PHP-FPM every
request has a worker to itself. Cairo runs many requests on one PHP thread,
so it matters what a request does while it waits. This page goes through
every case, one picture at a time. Press play on a picture, or step through
it: the code is on the left, and what happens to the thread is on the right.

In each picture a request is a coloured token. A dashed token **waits and
leaves its thread free**. A token with a red outline and a lock **blocks: it
holds its thread**, and the thread's lane turns red.

## 1. What "blocking" means

A blocking call is one that does not return until something outside your
code has happened: the database answered, the file lock is free, the child
process ended. Until then the thread that made the call sleeps.

<!-- illustration: blocking-fpm -->

## 2. Why it matters on a shared thread

Cairo's default mode gives every request a fiber, and the fibers of many
requests share a PHP thread. A wait that suspends only its fiber costs
nothing. A wait that blocks takes the thread from all of them.

<!-- illustration: blocking-shared -->

This is about the default mode, fibers. In [isolated mode](isolated-mode.md)
and [classic mode](classic.md) a thread runs one request at a time, so a
blocking call stalls only its own request, as under PHP-FPM.
[Concurrency in each mode](modes.md) has a picture for each.

## 3. Three things can hold a thread

<!-- illustration: blocking-kinds -->

| What the request does | Examples | On its own | What you do |
|---|---|---|---|
| Waits in a function Cairo hooks | `sleep()`, streams, curl, PDO MySQL and PostgreSQL, DNS | The fiber waits, the thread is free | Nothing |
| Waits in a function on Cairo's own list | `shell_exec()`, `proc_open()` pipes, `stream_select()`, `flock()`, `fsync()` | The fiber waits, the thread is free | Nothing |
| Waits inside a C extension that Cairo lists | memcached, amqp, the MongoDB driver, ext-sockets, a PDO driver such as dblib | The fiber waits, the thread is free | Nothing |
| Waits inside another C extension | one of your own, a PECL extension that Cairo has not measured | Blocks the thread | Name it in [`nonBlocking()`](nonblocking.md) |
| Computes in PHP code | a long loop over rows, building a report | Gives way to the thread's other requests every 5 ms ([time slices](time-slices.md)), and still uses the thread's CPU | Send long work to [`offload()`](concurrency.md) |
| Computes inside one call of a C function | `password_hash()`, image work, a big `json_encode()` | Holds the thread | Send it to [`offload()`](concurrency.md) |

## 4. Waits that Cairo hooks

Cairo replaces the waits of PHP's own functions with waits of the fiber.
This is on from the start and covers most of what a web request waits for.
[Runtime hooks](runtime-hooks.md) has the list.

<!-- illustration: hooks -->

## 5. Waits inside a C extension

An extension such as memcached brings a C library that opens its own
sockets and waits on them by calling the operating system's C library.
Cairo cannot hook every such library, so it defines those waiting calls
itself and decides, call by call, whether the fiber can wait in the
thread's place. The extensions that Cairo has measured are
[on its list](nonblocking.md#extensions-that-are-listed-once-they-are-loaded)
once they are loaded. For another, one line names it:

```php
Config::nonBlocking(['myextension']);
```

<!-- illustration: nonblocking-how -->

### Taking turns

A C library was written for a world where its calls block, so on one thread
it never saw a second call begin before the first had returned. Taking turns
keeps that true.

<!-- illustration: nonblocking-turns -->

### A gate for each connection

With `perConnection: true` the fibers take turns on each connection
instead of in the whole extension. Requests with a connection of their own
wait at the same time, and a connection that requests share still sees one
call at a time. Objects that are one connection (a statement and its
result, a channel and its queue) share its gate. It is the level Cairo
gives an extension by itself wherever it was measured right.

### Concurrent, when you know the extension

<!-- illustration: nonblocking-concurrent -->

### What the levels cost, side by side

Every level frees the thread. They differ only in whether calls into that
one extension can overlap on a thread. The picture shows the two ends:
taking turns and `concurrent: true`. A gate for each connection is as fast
as the second with a connection for each request, and as safe as the first
on a shared one.

<!-- illustration: levels-compare -->

That difference shows only when a call waits long and many requests make
it.

<!-- illustration: levels-when -->

### A lock that outlives a call

Taking turns orders calls. A database transaction keeps its lock between
calls, and that is the one case where two requests on a thread can wait for
each other.

<!-- illustration: levels-lock -->

### One function at a level of its own

<!-- illustration: levels-mixed -->

[Extensions and other waits without a hook](nonblocking.md#which-level-to-choose)
has the table of the levels and the rule of thumb, and
[Which level each extension can take](extension-levels.md) lists PHP's
extensions.

## 6. Waits that need no line: processes and locks

PHP's own functions for child processes, `stream_select()` and file locks
are on Cairo's list from the start.

<!-- illustration: nonblocking-child -->

A lock or a sync has no socket that could tell the thread when to go on.
For a lock, the fiber asks again every few milliseconds until it is free.
For a sync, Go makes the call while the fiber waits.

<!-- illustration: nonblocking-lock -->

## 7. When a deadline ends a wait

A wait on the fiber is under the request's [context](context.md), so a
deadline or a cancellation ends it. Cairo then makes sure that the answer
to the abandoned question is never read as the answer to the next one.

<!-- illustration: nonblocking-deadline -->

## 8. Work that does not wait

A fiber that computes in PHP code gives way to the thread's other requests
at the end of each [time slice](time-slices.md), 5 ms by default, so it
does not keep them waiting. It still uses its thread's CPU, and one long
call of a C function cannot be interrupted at all. Move such work to the
offload pool, which has threads of its own.

<!-- illustration: offload -->

## 9. Finding what blocks

Turn the detector on in development. It reports a request that held its
thread, and for a C extension it names the function to list.
[Finding blocking code](blocking.md) has the details.

<!-- illustration: nonblocking-find -->

## The short version

- A request that waits in PHP's own functions never blocks its thread.
- A C extension with its own sockets that Cairo has measured does not
  block either: it is listed once it is loaded. Another blocks until you
  name it in `nonBlocking()`. Named, it takes turns, which is safe for any
  extension.
- `perConnection: true` lets requests with a connection of their own
  overlap, for an extension that keeps nothing for the whole thread.
- `concurrent: true` is a promise about the extension: no lock across a
  wait, and a connection for each fiber. It is faster only where calls into
  that extension wait long and many requests make them.
- CPU work goes to `offload()`. What is left of it in a request is cut
  into [time slices](time-slices.md).
- `detectBlocking()` tells you what is left.
