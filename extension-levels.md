# Which level each extension can take

An extension that waits on sockets of its own needs an entry in
[`nonBlocking()`](nonblocking.md), and an entry has one of two levels: it
takes turns, or it is `concurrent: true`. This page goes through PHP's
extensions and says for each one whether it needs an entry, and whether
that entry can be concurrent.

The short version:

- **Taking turns is the safe answer** for every extension that an entry
  helps at all. When in doubt, leave it there.
- **`concurrent: true` is a yes only where a table says so and says
  "measured".** For anything else,
  [test it](extension-levels.md#testing-an-extension-yourself) before you
  rely on it.
- At the concurrent level **each fiber needs a connection of its own**,
  whatever the extension.

## How the answers were found

**Measured** means it ran on Cairo for this page, on one PHP thread with
PHP 8.5. PHP's own extensions ran with the libraries of Ubuntu 24.04
(OpenLDAP 2.6, net-snmp 5.9, SQLite 3.45, PostgreSQL 16, MariaDB 10.11).
The extensions from PECL ran in Cairo's native image: memcached 3.4.0,
redis 6.3.0, mongodb 2.5.9, amqp 2.2.0, ssh2 1.6.1, gearman 2.2.1 and
rdkafka 6.0.5. Five fibers, each with a connection of its
own, each ask a question that the server answers after 0.3 s. An extension
passes a level when every fiber gets its own answer and the thread never
stands still. At the concurrent level the five must also finish in about
the time of one, and so must 40 at once, five times in a row. The same five
fibers then share one connection, to see how that fails.

**From the library** means it did not run. It says which waiting calls of
the C library the extension's own library uses (read from the library that
Ubuntu 24.04 ships) and whether it starts threads. Where all its waits are
calls that Cairo defines (`poll`, `select`, `recv`, `send`, `read`, `write`,
`connect`, the sleeps), an entry moves them to the fiber. Whether two fibers
may be inside at once cannot be read from that, so those rows never say
yes.

## Extensions that need no entry

Cairo has [hooks](runtime-hooks.md) of its own for these. Fibers are inside
them at the same time from the start.

| Extension | Waits through | Fibers at once | Found by |
|---|---|---|---|
| PHP's streams: `file_get_contents()` and `fopen()` over HTTP, `fsockopen()`, `stream_socket_client()` | the streams hook | yes | measured |
| curl | the curl hook | yes, a handle for each fiber | measured |
| mysqli, PDO MySQL | mysqlnd, on PHP's streams | yes, a connection for each fiber | measured |
| pgsql, PDO PostgreSQL | the libpq hook | yes, a connection for each fiber | measured |
| redis (phpredis) | PHP's streams | yes, a connection for each fiber | measured |
| memcache, soap | PHP's streams | yes, a connection for each fiber | not run: they use PHP's streams |

A connection that two fibers use at once fails here as it does anywhere.
With five fibers on one connection:

- mysqli threw `Commands out of sync` for four of them, and PDO MySQL threw
  error 2014 for two.
- With pgsql and PDO PostgreSQL the request hung until its deadline.
- With redis the fibers read each other's replies. The request ended only
  with the extension's read timeout of 60 s, in errors such as
  `protocol error, got 'v' as reply type byte`. The thread stayed free
  meanwhile.

An app that shares one connection between requests can list the driver. A
client that a framework keeps for the life of the worker, a singleton or a
static property is such a connection. Listed, the driver takes turns, and
the same five fibers on one connection each got their own answer:

```php
$app->nonBlocking(['redis']);   // or 'pdo:mysql', 'mysqli', 'pdo:pgsql', 'pgsql'
```

Requests that share a connection share its transaction too. Taking turns
orders their calls and nothing more.

## Extensions that need an entry

| Extension | Entry | Taking turns | `concurrent: true` | Found by |
|---|---|---|---|---|
| sockets | `'sockets'` | yes | **yes**, a socket for each fiber | measured, and in Cairo's own tests |
| ftp | `'ftp'` | yes | **yes**, a connection for each fiber | measured |
| ldap | `'ldap'` | yes | **yes**, a connection for each fiber | measured |
| sqlite3, PDO SQLite | `'sqlite3'`, `'pdo:sqlite'` | yes | **yes**, a connection for each fiber | measured |
| snmp | `'snmp'` | yes | **no** | measured |
| memcached | `'memcached'` | yes | **yes**, a `Memcached` object for each fiber | measured |
| gearman | `'gearman'` | yes | **yes**, a client for each fiber | measured |
| amqp | `'amqp'` | yes | **yes**, a connection for each fiber | measured |
| mongodb | `'mongodb'` | yes | not with the driver's shared client, which is its default | measured |
| ssh2 | `'ssh2'` | in part: reading a command's output holds the thread | **yes**, a connection for each fiber | measured |
| PDO dblib | `'pdo:dblib'` | expected | not known | from the library |
| odbc, PDO ODBC | `'odbc'`, `'pdo:odbc'` | expected | no | from the library |
| oci8 and PDO OCI, sqlsrv and PDO sqlsrv, PDO Firebird, ibm_db2 | the extension's name, or `'pdo:'` and the driver's | not known | not known | not looked at |

What stands behind each row:

- **ftp.** Five fibers took 1,510 ms with no entry (the thread stood still
  for all of it), 1,515 ms taking turns with the thread free, and 303 ms
  concurrent. Forty at once took 306 ms. On one shared connection the
  concurrent level failed with `socket is already in use by another fiber`,
  and the connection was of no use afterwards.
- **ldap.** One search through a slow link took 0.6 s. Five took 3.6 s with
  no entry and taking turns, and 0.9 s concurrent, as did forty. A handle
  that two fibers use at the concurrent level **freezes the thread**: the
  LDAP library locks the handle across its wait, and the second fiber waits
  for that lock on the thread itself. Taking turns, a shared handle works.
- **sqlite3 and PDO SQLite.** The one wait in SQLite is for a database that
  another connection has locked, up to the busy timeout. With no entry that
  wait holds the thread. Reading and writing the file is disk work, which
  no entry changes. Taking turns suits SQLite: it lets one connection write
  at a time anyway, and five writers that queue at the gate were done in
  443 ms, against 839 ms for five that ask SQLite again and again. Choose
  the concurrent level when requests keep a transaction open across other
  waits ([a lock that outlives a call](nonblocking.md#a-lock-that-outlives-a-call)).
  A connection that fibers share fails there with errors such as
  `no such table`.
- **snmp.** The net-snmp library waits on the sockets of all its open
  sessions together. With five `SNMP` objects at the concurrent level, one
  request failed with `socket is already in use by another fiber` and the
  thread stood still for 0.9 s. Taking turns, every answer was right and
  the thread was free.
- **memcached.** Five fibers took 1,525 ms with no entry (the thread stood
  still for all of it), 1,518 ms taking turns with the thread free, and
  317 ms concurrent. Forty at once took 323 to 356 ms. On one shared object
  the concurrent level failed with `socket is already in use by another
  fiber`, and the object worked again afterwards. A `Memcached` object with
  a persistent id is one connection for the whole thread, so it counts as
  shared.
- **gearman.** One job through the slow link took 0.6 s. Five took 3,046 ms
  with no entry and taking turns, and 613 ms concurrent. Forty at once took
  655 to 677 ms. A client that fibers share at the concurrent level failed
  after 40 s and was of no use afterwards.
- **amqp.** Connecting, opening a channel and getting a message all wait on
  the fiber: five fibers took 12.1 s with no entry and taking turns, and
  2.4 s concurrent, the time of one. So does the goodbye: when PHP frees an
  `AMQPConnection`, the library closes it with one more round trip, and the
  thread stood still for 0 to 4 ms of its 0.3 s. A
  connection that fibers share at the concurrent level never answered at
  all: a shared amqp connection takes turns, never `concurrent: true`.
- **mongodb.** Queries wait on the fiber at both levels. By default the
  driver keeps one client for every `Manager` with the same URI, so
  requests share its connection: take turns, where five fibers on one
  `Manager` each got their own answer. At the concurrent level the same
  five failed with `No suitable servers found`. With the driver option
  `disableClientPersistence` each `Manager` has a connection of its own:
  five fibers then took 0.9 s at the concurrent level, the time of one,
  and freeing a `Manager`, which is one more round trip, waits on the fiber
  as with amqp.
- **ssh2.** Connecting, logging in and starting a command wait on the fiber
  once the extension is listed. The command's output is another matter: the
  channel is a PHP stream, read with `stream_get_contents()` or `fread()`,
  and those are not functions of the extension. At the concurrent level
  that read waits on the fiber too: five fibers, each with a connection of
  its own, took 0.5 s, the time of one, and the thread stood still for
  5 ms. Forty at once took 1.1 to 1.2 s, with every answer right. Taking
  turns, the read holds the thread for the 0.3 s the command takes
  ([a stream that an extension hands to PHP](extension-levels.md#what-no-entry-covers)).
- **PDO dblib.** FreeTDS waits in `poll`, `recv` and `send`. It also has
  locks of its own, and nobody looked at when it holds them.
- **odbc and PDO ODBC.** unixODBC, which stands between PHP and the
  database's driver, by default keeps a lock around every call into the
  driver. A second fiber would wait for that lock on the thread.

## Extensions that an entry does not help

| Extension | Why | Instead |
|---|---|---|
| rdkafka | librdkafka talks to the brokers on threads of its own, and the PHP thread waits for them on a condition variable. That is not a call Cairo can move to a fiber. Measured: `consume(300)` held the thread for 300 ms at every level | Ask with a timeout of 0 and `Cairo\sleep()` in between, or run the consumer as a script with [`cairo php`](cli.md) |
| grpc (PECL) | The same: gRPC's library has its own threads | [`Cairo\Grpc\Client`](grpc.md) |
| sysvsem, sysvmsg | `semop()` and `msgrcv()` are not among the calls Cairo defines. Measured for sysvsem: `sem_acquire()` held the thread at every level | `sem_acquire($sem, true)`, which does not wait, with `Cairo\sleep()` in between, or `flock()`, which waits on the fiber |
| imap | PHP's manual says that the extension is not thread-safe and not for thread-safe builds of PHP, which Cairo is | A mail library written in PHP, which uses PHP's streams |
| event, ev, uv, swoole, openswoole, parallel | They bring an event loop or threads of their own | They are not made to run inside a request of another server |

## Extensions that do not wait

bcmath, gmp, gd, imagick, intl, mbstring, iconv, sodium, zip, zlib, the XML
extensions, json, apcu, igbinary, msgpack, protobuf and yaml compute, or
read and write memory. There is no wait to move, and an entry changes
nothing. A long piece of work in one of them (resizing an image, hashing a
password) holds the thread: give it to [`offload()`](concurrency.md).

## What no entry covers

- **A name lookup that the library makes itself** (`getaddrinfo()`) is not
  one of the calls Cairo defines. Where lookups are slow, give the library
  an address.
- **A persistent connection** is one connection for all requests of a
  thread. At the concurrent level that is a shared connection.
- **An object that the garbage collector frees.** A library that says
  goodbye to its server when PHP frees the connection's object waits on the
  fiber, as its functions do, where the entry names the extension. Not when
  the object was part of a cycle and PHP's garbage collector frees it: no
  fiber can run in the middle of a collection, so that goodbye holds the
  thread for one round trip. On a local network that is a fraction of a
  millisecond. The same goes for an object that is freed while its fiber
  is being ended, and for what a resource does when it is freed.
- **A stream that an extension hands to PHP**, such as an ssh2 channel, is
  read by PHP's own stream functions. Where the extension is
  `concurrent: true`, those reads and writes wait on the fiber. Where it
  takes turns they hold the thread: PHP does not know whose stream it has
  until the library is in the middle of its call, which is too late to
  wait for a turn.

## Testing an extension yourself

A route that sends many fibers into the extension at once, each with a
connection of its own, and a fiber aside that measures whether the thread
ever stood still:

```php
use function Cairo\{all, async, await};

$app->threads(1);
$app->nonBlocking(['memcached'], concurrent: true);

$http->get('/try', function () {
    $stall = 0.0;
    $done = false;
    $watch = async(function () use (&$stall, &$done) {
        $last = hrtime(true);
        while (!$done) {
            Cairo\sleep(0.005);
            $now = hrtime(true);
            $stall = max($stall, ($now - $last) / 1e6 - 5);
            $last = $now;
        }
    });
    $start = hrtime(true);
    $wrong = array_filter(await(all(array_map(fn (int $i) => async(function () use ($i) {
        $cache = new Memcached();          // a connection of its own
        $cache->addServer('cache', 11211);
        $cache->set("try-$i", $i);
        return $cache->get("try-$i") !== $i;
    }), range(1, 40)))));
    $done = true;
    await($watch);
    return Response::json([
        'ms' => (hrtime(true) - $start) / 1e6,
        'thread_stood_still_ms' => $stall,
        'wrong_answers' => count($wrong),
    ]);
});
```

The calls must take long enough to overlap, so point it at a server that is
far away, or put a proxy that delays in between. Then look for three
things:

- **The time** is about that of one fiber alone, not 40 times it.
- **The thread never stood still** for more than a few milliseconds.
  [`detectBlocking()`](blocking.md) reports the same from the server's side.
- **No answer is wrong**, and none fails with
  `socket is already in use by another fiber`. The server's log names the
  function when that happens in a listed extension: `two fibers of a PHP
  thread wait on one connection`.

Run it many times, and with the calls your app really makes. A test that
passes is evidence and not proof: a lock that the library takes on a rare
path will not show. That is why taking turns is the default, and why an
entry can name [one function](nonblocking.md#one-function-at-a-level-of-its-own)
that you have tested while the rest of its extension takes turns.
