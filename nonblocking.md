# Extensions and other waits without a hook

[Runtime hooks](runtime-hooks.md) cover PHP's streams, curl, MySQL and
PostgreSQL. Other things wait too: `stream_select()`, a child process, a
file lock, and every C extension that opens its own sockets (memcached,
amqp, the MongoDB driver, ext-sockets).

Cairo handles those with one mechanism instead of a hook for each. It
defines the C library's waiting calls itself (`poll`, `select`, `recv`,
`send`, `read`, `write`, `connect`, `accept`, `epoll_wait`, `waitpid`, the
sleeps, `flock`, `fsync`, and the waiting locks of `fcntl` and `lockf`), in
every build: the native images and the static binaries. When one of them would block, Cairo looks at which PHP function is
running. If that function is on the list, the fiber waits and the thread
runs its other requests. If it is not, the call blocks as it always did.

<!-- illustration: nonblocking-how -->

[Blocking, in pictures](blocking-in-pictures.md) walks through every case
on this page and the ones around it.

## What needs no line in your app

These functions of PHP's own are on Cairo's list from the start:

| Function | What waits on the fiber |
|---|---|
| `stream_select()` | the wait for any of its streams |
| `shell_exec()`, `exec()`, `system()`, `passthru()` | the command's output and its exit |
| `proc_open()` pipes: `fread()`, `fgets()`, `fwrite()`, `stream_get_contents()`, `file_put_contents()` | a pipe that is empty, or full |
| `proc_close()` | the child's exit |
| `stream_socket_accept()` | the next connection |
| `flock()` | a lock that someone else holds |
| `fsync()`, `fdatasync()` | the sync |

A lock or a sync has no socket to watch, so Go makes that call while the
fiber waits. A lock that is free is taken at once, with no detour.

With one PHP thread, 50 requests that each sit in `stream_select()` for a
second finish in about a second.

<!-- illustration: nonblocking-child -->

<!-- illustration: nonblocking-lock -->

## Listing an extension

```php
$app->nonBlocking(['memcached', 'sockets']);
```

An entry is an extension's name, one of its functions
(`'sockets:socket_read'`, `'redis:Redis::get'`), or a PDO driver
(`'pdo:dblib'`). An extension that is not loaded is ignored, so one list
serves every build of your app. Nothing changes at build time or in the
Docker image.

An extension counts the same whether it is built into PHP or loaded from a
`.so` file. With PHP 8.3 and 8.4, Cairo loads such a file without
`RTLD_DEEPBIND`, as PHP 8.5 does by itself: a library loaded with it looks
for `poll` and `read` in the C library first, and its waits would go past
Cairo.

A PDO driver is listed from its first call on: `new PDO('dblib:...')` and
`PDO::connect()` wait on the fiber while they connect, as the queries do
afterwards. PDO MySQL and PDO PostgreSQL need no entry: Cairo has
[hooks](runtime-hooks.md) of its own for them.

A class of yours that extends a class of a listed extension
(`class Cache extends Memcached`) is listed with it: the methods it inherits
wait on the fiber too.

### Taking turns, the default

The fibers of a thread take turns in a listed extension. While one waits
inside it, another fiber that calls the extension waits for the first to
come out. Every other request on the thread keeps running.

This is safe for any extension, with no knowledge of how it works. The
library sees one call at a time on a thread, exactly as it does when its
waits block. A connection that several requests share (a persistent
handle, a singleton client) keeps working: each call gets its own answer.

The cost is that calls into that one extension do not overlap on a thread.
Five requests that each wait 0.3 s in it take 1.5 s between them, while a
request that does not use the extension is answered at once.

<!-- illustration: nonblocking-turns -->

### Concurrent

```php
$app->nonBlocking(['sockets'], concurrent: true);
```

The fibers are inside the extension at the same time, so 50 requests that
each wait a second finish in about a second. Two things become your
responsibility:

- **Each fiber needs a connection of its own.** Take them from a
  [pool](pools.md) or open one per request. Two fibers that wait on the same
  socket fail with `socket is already in use by another fiber`.
- **The extension must not hold a lock, or state of the thread, across a
  wait.** One that does freezes the thread when a second fiber enters it.
  If you do not know, leave it taking turns.

<!-- illustration: nonblocking-concurrent -->

## The calls stay what they were

A listed call only moves its wait. What it returns is what the blocking call
returns:

- A socket's own timeout (`SO_RCVTIMEO`, `SO_SNDTIMEO`) ends the wait with
  the same error.
- A send returns once all of it is sent.
- `MSG_WAITALL` fills the buffer.
- A descriptor that is non-blocking already is left alone.

A record lock (`fcntl()` with `F_SETLKW`, `lockf()`) that another process
holds is the one call that waits differently. The kernel cannot wait for it
in the background, so the fiber asks again every few milliseconds until the
lock is free. The lock is taken up to 16 ms after it was released, and two
processes that wait for each other's locks are ended by the request's
deadline, not by the kernel's deadlock error.

The request's deadline ends a wait too. The call fails, the exception of the
[context](context.md) is thrown, and the library's socket is shut down, so
that a late answer is never read as the answer to the next call. Sockets
that PHP code reads itself (ext-sockets, streams) are left open.

<!-- illustration: nonblocking-deadline -->

## Finding what still blocks

With [`detectBlocking()`](blocking.md) on, a call that held the thread is
logged with the function and the extension that made it:

```
level=WARN msg="a blocking call held the PHP thread" function=socket_read extension=sockets call=recv ms=302
```

That name is what goes in `nonBlocking()`.

<!-- illustration: nonblocking-find -->

## Turning it off

```php
$app->hooks(Hook::ALL & ~Hook::EXTENSIONS);
```

## Limits

- A PDO connection whose DSN names a file or an alias of `php.ini`
  (`uri:file:///...`, `pdo.dsn.name`) blocks while it connects: Cairo reads
  the driver from the DSN's own prefix. Its queries do not block.
- A deadline keeps running while a fiber waits for its turn.
- With `opcache.protect_memory` on (a debugging setting), a class of yours
  that extends a class of a listed extension keeps the blocking calls for
  the methods it inherits.
- A function belongs to the first entry that names it: `'ext:function'` and
  `'ext'` in one list are not combined.
- Linux before 6.4 has no non-waiting write for pipes, so there a large
  write to a pipe goes 4 KiB at a time.

`examples/nonblocking` has a route for each case.
