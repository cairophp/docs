# Extensions and other waits without a hook

[Runtime hooks](runtime-hooks.md) cover PHP's streams, curl, MySQL and
PostgreSQL. Other things wait too: `stream_select()`, a child process, a
file lock, and every C extension that opens its own sockets (memcached,
amqp, the MongoDB driver, ext-sockets).

Cairo handles those with one mechanism instead of a hook for each, and
with no line in your app for PHP's own functions and for the extensions it
has measured. It
defines the C library's waiting calls itself (`poll`, `select`, `recv`,
`send`, `read`, `write`, `connect`, `accept`, `epoll_wait`, `waitpid`, the
sleeps, `flock`, `fsync`, the waiting locks of `fcntl` and `lockf`, and the
waits of System V semaphores and message queues), in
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
| `proc_open()` pipes and sockets, and the streams of `stream_socket_pair()` (the sockets in releases after 0.20.0): `fread()`, `fgets()`, `fwrite()`, `stream_get_contents()`, `file_put_contents()` | a pipe or a socket that is empty, or full |
| standard input, a terminal and a named pipe (in releases after 0.20.0): `fgets()`, `fread()`, `file_get_contents()`, `file()`, `readfile()`, `copy()`, `hash_file()`, the methods of `SplFileObject` | input that is not there yet, or a pipe that is full |
| `fopen()` and the others that open a file, on a named pipe (in releases after 0.20.0) | the other side of the pipe, which nobody has opened yet |
| `proc_close()` | the child's exit |
| `pcntl_wait()`, `pcntl_waitpid()`, `pcntl_waitid()` (in releases after 0.20.0) | a child that ends, stops or goes on |
| `stream_socket_accept()` | the next connection |
| `flock()` | a lock that someone else holds |
| `session_start()` (in releases after 0.20.0) | the session's file, while another request of the same visitor has it |
| `fsync()`, `fdatasync()` | the sync |
| `dns_get_record()`, `checkdnsrr()`, `getmxrr()`, `gethostbyaddr()` | the resolver's answer |
| `mail()`, `mb_send_mail()`, `pclose()` | the sendmail program, or the command of a `popen()`, until it has ended |
| `sem_acquire()` | a System V semaphore that someone else holds |
| `msg_receive()`, `msg_send()` | a System V message queue that is empty, or full |

A sync has no socket to watch, so Go makes that call while the fiber
waits. A lock that is free is taken at once. One that is held is asked for
again from the fiber, after 1 ms at first and every 16 ms at most, so a
waiter gets a lock up to 16 ms after it was released. Nothing waits for the
lock in the fiber's place: a request that gave up at its deadline leaves no
thread and no open file behind.

A wait for one child ends as the child does. A wait for any child, or for one
that stops, asks again as a lock does, up to 16 ms late. One that its deadline
ends has taken no child: the next wait gets it.

The lookups wait inside the C library, in code of its own.
A thread of Go's makes the C library's call meanwhile, so the resolver is
the system's as before: its `resolv.conf`, its search list, every record
type. At most 32 such calls run at once, and the next ones wait on their
fibers for a place. A lookup that a deadline ended frees its fiber at once
and runs on in the background to the resolver's own timeout. One that was
still waiting for its place then is not made at all.

`popen()` and `pclose()` are Cairo's own pair. The shell is started as the
C library starts it, and `pclose()`, `mail()` and the commands of `exec()`
wait for their child on the fiber. PHP's end of the pipe is close-on-exec,
so no other command of the process holds it open: a mail program that
reads its input to the end is done once PHP has closed the pipe, whatever
the other requests have started meanwhile. A command that a deadline left
(in `pclose()`, `proc_close()` or `exec()`) runs on, and Cairo collects it
when it ends, so it leaves no zombie process.

A semaphore or a message queue is asked for without waiting and asked
again from the fiber, after 1 ms at first and 16 ms at most, so a waiter
learns of a free semaphore up to 16 ms late.

With one PHP thread, 50 requests that each sit in `stream_select()` for a
second finish in about a second.

<!-- illustration: nonblocking-child -->

<!-- illustration: nonblocking-lock -->

## Extensions that are listed once they are loaded

An extension that was measured to hold the thread needs no line either.
When it is loaded, Cairo lists it, at the level it was measured right at,
with fibers on connections of their own and on one connection that they
share:

| Level with no line of yours | Extensions |
|---|---|
| [A gate for each connection](#a-gate-for-each-connection) | sockets, ftp, ldap, gearman, pecl_http, memcached, mongodb, redis (phpredis), ssh2, sqlsrv, odbc, amqp, and PDO's dblib, odbc, sqlsrv and firebird drivers |
| [Taking turns](#taking-turns) | imap, oci8, PDO's oci driver, snmp, grpc, smbclient, gnupg |
| Its waits for a lock only | SQLite, through PDO or sqlite3 (in releases after 0.20.0) |

So a request that waits inside memcached, or in a query through
`pdo_sqlsrv`, does not hold up the other requests of its thread, with
nothing in `server.php`. An extension that is not on the list, one of your
own for instance, blocks the thread as before until
[you list it](#listing-an-extension).

- **A line of yours comes over it.** `nonBlocking(['memcached'],
  concurrent: true)` gives memcached that level, whatever Cairo's list
  says.
- **Cairo's own [hooks](runtime-hooks.md) are not part of it.** Sleeps,
  streams, curl, PDO MySQL and PDO PostgreSQL wait as they did.
- **phpredis is on it for its gate alone.** Its waits are those of PHP's
  streams and never held the thread. Listed, a client that the tasks of a
  request share gives each task its own reply
  ([measured](extension-levels.md#phpredis-on-a-client-that-tasks-share)).
- **SQLite is on it for its waits for a lock alone**, in releases after
  0.20.0. A request that waits until another connection has given its lock
  back suspends only its fiber. Reading, writing and syncing the file is
  disk work, and stays on the thread
  ([how it behaves](extension-levels.md#extensions-with-waits-of-their-own)).
- **dba is not on it.** Its waits are for a file as well, and no level made
  it faster.
- **[`blocking()`](#turning-it-off) takes an extension off**, and its waits
  hold the thread again.

Up to Cairo 0.12 no extension was listed until the app listed it.

### What changes for an app that never listed them

One call is still whole: no two fibers are inside one connection at once,
and each call gets its own answer. Two things are new for a connection that
requests share, such as a client that a framework keeps in a static:

- **The calls of two requests can alternate on it.** While a request waits
  for something else between two of its calls, another request's call goes
  in. A sequence that must not be interrupted (a transaction, a pipeline)
  needs a connection of its own: take it from a [pool](pools.md).
- **A request's deadline ends a wait inside the extension, and
  [closes that connection](#the-calls-stay-what-they-were).** The client
  must reconnect after a call that failed, as with PDO.

## Listing an extension

```php
$app->nonBlocking(['memcached', 'sockets']);
```

A line of your own lists an extension that Cairo does not list, or gives
one that it does another level.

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
[hooks](runtime-hooks.md) of its own for them. Listing one all the same
(`'pdo:mysql'`, `'pdo:pgsql'`, `'mysqli'`, `'pgsql'`) makes it take turns,
which is the way to keep an app working that shares one connection between
requests.

A class of yours that extends a class of a listed extension
(`class Cache extends Memcached`) is listed with it: the methods it inherits
wait on the fiber too.

### In cairo.yml

From Cairo 0.21, [cairo.yml](configuration.md) has the same lists, with no
line in the app's code. An entry is a name alone, which takes turns, or a
name with its level:

```yaml
non_blocking:
  - my_ext                                        # takes turns
  - {name: my_client, per_connection: true}
  - {name: my_db, concurrent: true, max: 16}

blocking: [mongodb]                               # their waits hold the thread
```

A list has one place, the file or the code: one that is in both is an error
at start that names the two.

### Taking turns

This is the level of an entry that says nothing else. The fibers of a
thread take turns in the extension. While one waits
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

An extension that calls your code back holds its turn while the callback
runs: the handler of `AMQPQueue::consume()` or `GearmanWorker::work()`, a
user function of SQLite. A task that the callback starts and waits for can
still call the extension. Such a call goes in beside the one that waits for
its callback, and its own waits hold the thread, as with no entry. Up to
Cairo 0.12 it waited for a turn that only the callback's return gave, until
the request's deadline.

### A gate for each connection

```php
$app->nonBlocking(['ftp'], perConnection: true);
```

The fibers of a thread take turns on each connection instead of in the
whole extension. A call waits only for the fiber that is inside a call on
the same connection. Fibers on connections of their own wait at the same
time, and a connection that requests share keeps working: each call gets
its own answer.

The connection is the object a method is called on, or the first argument
of a function when that is an object or a resource (`ftp_get($ftp, ...)`,
`socket_read($socket, ...)`). A PDO statement's connection is its `PDO`
object. A call on no connection, the one that connects for instance, waits
for nobody.

Five requests that each fetch a file over ftp, on a connection of their
own, took 1.5 s between them with this level and 7.6 s taking turns
([measured](extension-levels.md#a-gate-for-each-connection-measured)).

A library often puts several objects on one connection: a statement and
its result, a channel and its queue, an sftp resource beside its session.
Two fibers on two of them would be inside one connection at once, so Cairo
remembers which connection a thing belongs to, and a call on any of them
waits at that connection's gate. It knows this without a list of each
extension's functions, by three rules:

- What a call on a connection returns belongs to that connection, when it
  is an object of the extension or a resource: `odbc_prepare($conn, ...)`
  returns a statement of `$conn`.
- An object that is constructed from another object of the extension
  belongs to that one's connection: `new AMQPChannel($connection)`, and
  `new AMQPQueue($channel)` after it.
- `Memcached` objects made with the same persistent id are one connection,
  and so are `MongoDB\Driver\Manager` objects made with the same URI,
  unless `disableClientPersistence` gives one a client of its own.

A tie that is wrong makes a thing take turns with a connection that is not
its own: slower, never two fibers inside one connection. What the rules
miss is a library that shares a connection in a way no call shows. Such an
extension takes turns, and so does one that keeps something for the whole
thread, or a lock across its wait on connections of their own.

### Concurrent

```php
$app->nonBlocking(['sockets'], concurrent: true);
```

The fibers are inside the extension at the same time, so 50 requests that
each wait a second finish in about a second. Two things become your
responsibility:

- **Each fiber needs a connection of its own.** Take them from a
  [pool](pools.md) or open one per request. Two fibers that wait on the same
  socket fail with `socket is already in use by another fiber`, and that is
  the mild case: a library that locks its connection across the wait, as
  the LDAP library does, freezes the thread when a second fiber uses the
  same handle.
- **The extension must not hold a lock, or state of the thread, across a
  wait.** One that does freezes the thread when a second fiber enters it.
  If you do not know, leave it taking turns.

<!-- illustration: nonblocking-concurrent -->

### Concurrent, with a limit

```php
$app->nonBlocking(['sockets'], concurrent: true, max: 16);
```

At most 16 fibers of a thread are inside the extension at the same time.
The next one waits on its fiber for a place, as it waits for its turn
otherwise, and every other request keeps running. `max` goes from 1 to 64,
and `max: 1` is taking turns.

This is for a library that takes only so many calls of one thread at once.
Oracle's client is one: with more than 21 statements under way on a thread
it ended the whole server process. So `'pdo:oci'` has a limit of 16 by
itself at the concurrent level, and you only name a number to change it.

Six requests that each wait 0.3 s take 0.9 s with `max: 2`: two at a time.

A limit counts fibers, not connections: a [pool](pools.md) bounds how many
connections a thread opens, and the limit how many calls are under way.

### Which level to choose

Every level frees the thread. A request that waits inside a listed
extension never holds up a request that does not use it, whichever level
the extension has. The levels differ in one thing only: whether two calls
into **the same extension** on **the same PHP thread** can wait at the same
time.

<!-- illustration: levels-compare -->

| | Taking turns | `perConnection: true` | `concurrent: true` |
|---|---|---|---|
| The thread while a call waits | free | free | free |
| Requests that do not use the extension | run at once | run at once | run at once |
| Calls into the extension on one thread | one after the other | together on connections of their own, one after the other on the same one | together |
| Five requests that each wait 0.3 s in it | 1.5 s | 0.3 s with a connection each | 0.3 s |
| A connection that requests share | works | works | fails: with an error at best, with a frozen thread at worst |
| What you must know about the extension | nothing | that it keeps nothing of the thread across a wait, and shares a connection only [in a way Cairo sees](#a-gate-for-each-connection) | that it keeps no lock, and nothing of the thread, across a wait |
| Connections you need | one for a thread is enough | one for a thread works, one for each request in flight is what makes it faster | one for each request in flight |

For an extension that Cairo lists by itself, that choice is made: it has
the fastest level that was measured right. The rest of this section is for
an entry of your own, and for the extensions that take turns.

A way to think about taking turns: it is what PHP-FPM gives an extension.
An FPM worker serves one request at a time, so the extension sees one call
at a time in each worker. Taking turns gives it one call at a time on each
PHP thread. The extension's own calls move as fast as they would with as
many FPM workers as you have threads, and everything else on the thread
stays concurrent. `concurrent: true` is what goes beyond that.

So the question is how long one call waits, and how often requests make
it.

- **Fast calls: taking turns costs nothing.** A `get` from memcached on the
  same network is answered in well under a millisecond. A call is inside
  the extension only that long, so two requests rarely meet at the gate, and
  `concurrent: true` would gain nothing you could measure.
- **Slow calls made by many requests: this is where `concurrent: true`
  pays.** A report that takes 300 ms, a call that waits for the next message
  of a queue, a server on another continent. While one request is inside,
  the others stand at the gate, and their [deadlines](context.md) keep
  running there.

<!-- illustration: levels-when -->

A rule of thumb: multiply the time of one call by the number of such calls
a thread makes in a second. 2 ms, 100 times a second, is 0.2: the gate is
open most of the time. 300 ms, 5 times a second, is 1.5: more than fits in
a second, so a queue grows. A result near 1 or above it means the extension
needs more room, and there are two ways to give it:

- **More PHP threads.** Each thread has a gate of its own, so 8 threads make
  8 calls at a time. This needs no knowledge of the extension.
- **`perConnection: true` or `concurrent: true`**, for an extension that
  can take it, with a connection for each request.

[Which level each extension can take](extension-levels.md) lists PHP's
extensions with what was measured for each.

Start with taking turns. To see whether calls queue, send your slow route as
many requests at once as it gets at its peak, and compare the slowest answer
with the answer to one request alone. When the two are close, nothing
queues, and there is nothing to change.

### A lock that outlives a call

Taking turns orders the calls into an extension. It knows nothing of what a
call leaves behind on the server, and a database transaction leaves a lock
there until it commits.

Request A begins a transaction and then waits for something else, an HTTP
call for instance. Request B, on the same PHP thread, writes to the same
row or the same SQLite file: it waits for A's lock, inside the extension.
When A comes back to commit, B is inside, so A waits at the gate. A waits
for B, and B waits for A, until the database's lock timeout or the
request's deadline ends B's call.

<!-- illustration: levels-lock -->

Measured with SQLite listed to take turns and a busy timeout of 2 s: B
failed with `database is locked` after 2,005 ms, and A committed after that.
With `concurrent: true` and a connection for each request, B wrote after
335 ms. With no line of yours SQLite behaves like that too, in releases after
0.20.0: B waits on its own connection and A can commit. Up to 0.20.0, SQLite
with no entry had the same outcome as with taking turns, and the whole
thread stood still as well.

It takes two requests on the same thread, and a wait of another kind inside
a transaction. Three ways out:

- Keep a transaction free of other waits: fetch first, then begin.
- Make the driver `concurrent: true`, with a connection for each request.
- Give the database a short lock timeout, so that the stall is short.

### One function at a level of its own

Often one call of an extension waits long and the rest are fast. An entry
can name that function, and it then follows its own entry while the rest of
the extension follows the extension's:

```php
$app->nonBlocking(['sockets']);                               // takes turns
$app->nonBlocking(['sockets:socket_read'], concurrent: true); // does not
```

The entry that names a function always counts for that function, whichever
of the two lines comes first. It works the other way round as well: an
extension that is concurrent, with one function that takes turns.

<!-- illustration: levels-mixed -->

A concurrent function can be in the middle of its wait while another
function of the extension runs. So the promise of `concurrent: true` holds
for that function next to all the others: it keeps no lock and nothing of
the thread across its wait, and each fiber calls it on a connection of its
own. The other functions still never overlap each other.

## The calls stay what they were

A listed call only moves its wait. What it returns is what the blocking call
returns:

- A socket's own timeout (`SO_RCVTIMEO`, `SO_SNDTIMEO`) ends the wait with
  the same error.
- A send returns once all of it is sent.
- `MSG_WAITALL` fills the buffer.
- A descriptor that is non-blocking already is left alone.

A lock that another process holds (`flock()`, and a record lock: `fcntl()`
with `F_SETLKW`, `lockf()`) is the one call that waits differently. The
kernel has no way to end a wait for a lock, so the fiber asks again every
few milliseconds until the lock is free. The lock is taken up to 16 ms
after it was released, and two processes that wait for each other's record
locks are ended by the request's deadline, not by the kernel's deadlock
error.

The request's deadline ends a wait too. The call fails, the exception of the
[context](context.md) is thrown, and the connection is closed, so that a
late answer is never read as the answer to the next call: a library's
connection, and a socket of ext-sockets whose read or write was under way.
Its next use fails, and the code opens a new one. A datagram socket and a
listening socket are left open.

<!-- illustration: nonblocking-deadline -->

## Finding what still blocks

With [`detectBlocking()`](blocking.md) on, a call that held the thread is
logged with the function and the extension that made it:

```
level=WARN msg="a blocking call held the PHP thread" function=socket_read extension=sockets call=recv ms=302
```

That name is what goes in `nonBlocking()`. ext-sockets stands in here for
an extension that is not on the list: Cairo lists it by itself, so it shows
up only where [`blocking()`](#turning-it-off) took it off.

<!-- illustration: nonblocking-find -->

## Turning it off

One extension, or one entry:

```php
$app->blocking(['memcached', 'pdo:odbc']);
```

Its waits hold the thread as PHP's own do, whoever listed it: Cairo, or a
`nonBlocking()` line. A name takes the same forms as in `nonBlocking()`.

Every extension that Cairo lists by itself, so that only your own
`nonBlocking()` lines count, as up to Cairo 0.12:

```php
$app->hooks(Hook::ALL & ~Hook::LOADED);
```

The whole mechanism, PHP's own functions from
[the first table](#what-needs-no-line-in-your-app) included:

```php
$app->hooks(Hook::ALL & ~Hook::EXTENSIONS);
```

## Limits

- A PDO connection whose DSN names a file or an alias of `php.ini`
  (`uri:file:///...`, `pdo.dsn.name`) blocks while it connects: Cairo reads
  the driver from the DSN's own prefix. Its queries do not block.
- A deadline keeps running while a fiber waits for its turn.
- A fiber that waited for its turn before an extension called your code
  back waits until that call has returned. Only a call that arrives while
  the callback runs goes in beside it.
- An object of a listed extension that waits when PHP frees it (a
  connection that says goodbye to its server) waits on the fiber when the
  entry names the extension. One that PHP's garbage collector frees waits
  with the thread.
- The same goes for a `PDO` or `PDOStatement` object under an entry that
  names its driver (`'pdo:odbc'`): the goodbye the driver sends when PHP
  frees the object waits on the fiber.
- A library that keeps a lock of its own while it waits freezes the thread
  when a second fiber goes in at the concurrent level
  ([measured cases](extension-levels.md#what-no-entry-covers)). Such a
  library takes turns.
- A stream that a listed extension hands to PHP (an ssh2 channel) is read
  and written with PHP's stream functions. `fread()`, `fgets()`,
  `fwrite()`, `stream_get_contents()`, `file_put_contents()` and the others
  that read and write a stream wait on the fiber where the extension is `concurrent: true`, and with the thread
  where it takes turns or has a gate for each connection.
- With `opcache.protect_memory` on (a debugging setting), a class of yours
  that extends a class of a listed extension keeps the blocking calls for
  the methods it inherits.
- Linux before 6.4 has no non-waiting write for pipes, so there a large
  write to a pipe goes 4 KiB at a time.

`examples/nonblocking` has a route for each case.
