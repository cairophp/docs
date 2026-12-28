# Concurrency API

A task is a fiber of its own on the PHP thread of its request, as a
goroutine is in Go. `go()` starts one and returns nothing. The task sends
what it found on a `Channel`, and a `WaitGroup` waits for the tasks:

```php
use Cairo\Channel;
use Cairo\Sync\WaitGroup;
use function Cairo\go;

$found = new Channel(count($ids));          // room for every result
$wg = new WaitGroup();
foreach ($ids as $id) {
    $wg->go(function (int $id) use ($found) {
        $found->send([$id, fetchPrice($id)]);
    }, $id);
}
$wg->wait();                                // as long as the slowest task
$found->close();
foreach ($found as [$id, $price]) {
    // ...
}
```

`go($fn, ...$args)` runs `$fn` until its first wait and then returns. The
task runs under a child of the current [context](context.md), so it has
the request's deadline and values, and what it waits for is canceled when
the request ends. Size the channel for every result, or receive while the
tasks run: a task that sends on a full channel waits for a receiver.

## Waiting for tasks

| | Like Go's | What it does |
|---|---|---|
| `Cairo\Sync\WaitGroup` | `sync.WaitGroup` | `go($fn, ...$args)` starts a task that the group counts, and `wait()` returns when every counted task has ended. `add($n)` and `done()` count by hand |
| `Cairo\Sync\Group` | `errgroup.Group` | Its tasks succeed or fail together: the first exception that leaves one cancels the others, and `wait()` throws it. `limit($n)` runs at most `$n` at a time |

```php
use Cairo\Sync\Group;

$group = (new Group())->limit(8);           // at most 8 at a time
foreach ($urls as $url) {
    $group->go(fn () => $pages->send(fetch($url)));
}
try {
    $group->wait();
} catch (FetchFailed $e) {
    // the first failure; the other tasks were canceled
}
```

A group's tasks run under the group's own context (`$group->context()`),
which is canceled at the first failure and when `wait()` returns. Both
classes belong to the PHP thread that made them, as their tasks do.

## When a task fails

There are two kinds of error, and each has its place:

- **An error you expect** (no such product, a service that answered 503) is
  caught in the task and sent on the channel, as a value. The code that
  receives decides what it means.
- **An exception that leaves a task** is a bug or a failure that nobody
  planned for. Cairo writes it to the log and ends the request: the wait
  the request is in (a channel, a `wait()`, a query), and every later one,
  throws `Cairo\Context\TaskFailed`, whose `getPrevious()` is the task's
  exception. With nothing caught, the answer is a 500.

```php
use Cairo\Context\TaskFailed;

try {
    $wg->wait();
} catch (TaskFailed $e) {
    $cause = $e->getPrevious();             // what the task threw
    // The request's context has ended: waits for cleanup go under
    // $ctx->withoutCancel(2.0)->run(...)
    return Response::json(['error' => 'try again'], 503);
}
```

So a request never answers as if all was well after one of its tasks died
without a word. What does not end a request:

- A task of a `Group`: the group takes the exception and `wait()` throws
  it, so use a `Group` where the caller handles the failure and goes on.
- A task that was canceled or is past its deadline (it ends with its own
  context's exception): it has not failed.
- A task under [`withoutCancel()`](context.md): the context that ends is
  that one, with what waits under it, and not the request's.
- A task that still runs when its request was answered: its exception is
  only in the log.

Two limits: a call into Go that is under way when a task fails (a gRPC
client's call, a native function that waits) runs to its end first, and its
fiber gets `TaskFailed` at its next wait. And in [classic mode](classic.md)
PHP's own functions wait with the thread, as under PHP-FPM, so there only
Cairo's waits (`Cairo\sleep()`, channels, the groups) are told.

## async() and await()

The older way to start a task still works. `async()` returns a `Task` that
holds the result, and `await()` returns it or throws what the task threw,
which ends no request:

```php
use function Cairo\{async, await, all};

[$a, $b] = await(all([
    async(fn () => fetchUser($id)),
    async(fn () => fetchOrders($id)),
]));
```

## Channels

`Cairo\Channel` passes values between fibers on the same PHP thread, as Go
channels do. `new Channel()` is unbuffered: `send()` waits for a receiver.
`new Channel(10)` buffers ten values. `select()` waits on several channels at
once:

```php
use Cairo\Channel;
use function Cairo\{go, select};

$jobs = new Channel(100);
go(function () use ($jobs, $ids) {
    foreach ($ids as $id) {
        $jobs->send($id);
    }
    $jobs->close();
});
foreach ($jobs as $id) { /* until closed and drained */ }

[$key, $value, $ok] = select([
    'job'  => $jobs,                // receive
    'out'  => [$results, $row],     // send
    'done' => $ctx->done(),         // closed when the request's context ends
], timeout: 0.5);                   // [null, null, false] after 0.5s; 0 never waits
```

A case is a channel, which receives, or `[$channel, $value]`, which sends;
its key names it in the answer. When several cases can go, one of them is
taken at random, as in Go, from a sequence of Cairo's own: `select()` draws
nothing from `mt_rand()`, so a script that seeds it gets the same numbers
with a `select()` in between.

A waiting fiber is suspended, not the thread, and the thread keeps the wait
itself: a `sleep()` or a hand-over between two fibers costs about a
microsecond, and fibers that sleep until the same moment wake in the order
they went to sleep. The wait also ends when the
request's context ends: with `$ctx->done()` among the cases, select() returns
that case; otherwise it throws `Context\DeadlineExceeded` or
`Context\Canceled`. After `close()`, receivers get what is buffered, then
`recv()` throws `Channel\Closed` (select() returns `ok` false), and `send()`
throws `Channel\Closed`. `trySend()` and `tryRecv()` never wait. Values stay
in PHP and are not copied, so a channel cannot cross PHP threads; use
`offload()` for that.

## Locks

The tasks of a PHP thread run one at a time and change places only at a
wait. Code with no wait in it runs in one piece and needs no lock. A lock is
for a step that waits in the middle: read a value, wait for a query or an
HTTP call, write the value back. `Cairo\Sync` has Go's:

```php
use Cairo\Sync\{Mutex, Semaphore, Once, Cond};

$lock = new Mutex();
$limit = new Semaphore(8);

$http->get('/token', function () use ($lock, $tokens): Response {
    // without the lock, every request that finds the token expired
    // asks for a new one
    $token = $lock->with(function () use ($tokens): string {
        if ($tokens->expired()) {
            $tokens->refresh();          // an HTTP call: the task waits here
        }
        return $tokens->current();
    });
    return Response::json(['token' => $token]);
});

$wg->go(fn () => $limit->with(fn () => fetch($url)));   // 8 at a time
```

| Class | What it does |
|---|---|
| `Mutex` | One task at a time: `lock()`, `tryLock()`, `unlock()`, `with($fn)` |
| `Semaphore($n)` | `$n` permits: `acquire($k = 1)`, `tryAcquire($k)`, `release($k)`, `with($fn, $k)`, `available()` |
| `Once` | `do($fn)` runs `$fn` once for the thread; a task that calls it meanwhile waits for it to end. A function that threw has run, as in Go |
| `Cond` | `new Cond(new Mutex())`: with `$cond->mutex` locked, `wait()` unlocks it, waits for `signal()` or `broadcast()`, and locks it again |

A lock that is free costs about 30 ns, and waits are served in the order
they came: a task that asks a semaphore for many permits is not passed over
by those that ask for one, and `tryLock()` and `tryAcquire()` take nothing
while a task waits.

**A lock is never left taken by a task that is gone.** A request that is
stopped at its deadline is unwound with no `finally` run, so prefer
`with()`: it gives the lock back whatever became of the function, the
deadline included. And a task that ends while it holds a lock has it
unlocked, and the log says so (`a task ended with a Cairo\Sync\Mutex
locked, which was unlocked for it`): that line is a bug in the code that
locked.

A wait for a lock ends with its context, as every wait does: at the
request's deadline, or when a task of the request failed. For a limit of
its own, wait under a context with one:

```php
try {
    $ctx->withTimeout(0.2)->run(fn () => $lock->lock());
} catch (Context\DeadlineExceeded) {
    return Response::text('busy', 503);
}
```

Whoever has the object can unlock it, as in Go: a task may unlock what its
request locked. `unlock()` of a mutex that is not locked, and `release()`
of more permits than are held, throw a `LogicException`. When the context
ends in `Cond::wait()`, it throws and the mutex is not held.

These locks are one PHP thread's. A lock made in server.php exists once in
each thread, so it orders the requests of that thread and not those of
another: for a rule that must hold for the whole server, lock in the
database (a row lock, a unique key). In classic mode a thread runs one
request at a time, and a lock orders the tasks of that request. A lock
cannot be cloned, serialized or sent to `offload()`. For a connection that
tasks share, use a [pool](pools.md), which also resets it.

A fiber also gives way without waiting: in fiber mode one that has computed
in PHP code for a whole [time slice](time-slices.md) (5 ms) lets the
thread's other fibers run and goes on after them. `Cairo\keepTurn()` keeps
the calling fiber's turn until its next wait, for the few lines that read a
value the thread's requests share, compute and write it back.

All of this is the scheduler of a PHP thread, and a script that
[`cairo php`](cli.md) runs has it too: the script is the thread's one
request. Where none runs, inside an `offload()` job and in a script's
shutdown functions, `go()` and `async()` run their task to the end before
they return (what it throws leaves `go()`),
`offload()` runs the job in place and `sleep()` blocks: the same code works,
one step after the other. A `Channel` that would have to wait there throws a
`LogicException`.
