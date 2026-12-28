# Finding races

In [fiber mode](modes.md) the requests of a PHP thread share its static
properties, and another request runs whenever one waits. Code that reads a
static, waits and writes it back can lose what the other request wrote, and
code that keeps the current user in a static can answer with somebody else's.
Neither shows with one request at a time, so tests pass and the mistake
comes with the load. The race detector finds both:

```sh
cairo serve --race server.php
```

It watches every use of a static property of the app's classes while the app
runs, and logs a property that tasks race for, once, with the three lines of
code that make the race.

## A stale write

```php
$http->get('/buy', function (): Response {
    $left = Stock::$left;           // line 53
    sleep(0.05);                    // the payment: another request runs
    Stock::$left = $left - 1;       // line 55
    return Response::text((string) Stock::$left);
});
```

Two requests that come together both read 1000 and both write 999:

```
level=WARN msg="race (stale write)" property=Stock::$left read=/app/server.php:53 changed=/app/server.php:55 written=/app/server.php:55 hint="a task wrote what it had made of an old value, ..."
```

`read` is where the task read the property, `changed` where another task
changed it after that, and `written` where the first task wrote what it had
made of the old value. When the line is in a function, the line that called
it is there too. The ways out:

- Change it in one step with no wait in it: `Stock::$left--`, `.=`,
  `$list[$key] = $value`.
- Hold a [lock](concurrency.md#locks) from the read to the write, when the
  wait has to be in the middle.
- What is made once, such as a client that connects, is
  [`Sync\Once`](concurrency.md#locks)'s: two requests that both find it
  missing make it twice.

No wait has to be in the code: a [time slice](time-slices.md) can end
between the read and the write too.

A report is not a proof. The detector sees that a task read the property,
that another one changed it and that the first one then assigned to it. It
cannot see what the assigned value was made of, so a value that has nothing
to do with what was read is reported too. Look at the three lines first, and
[leave the property out](#turning-it-on) when the code is right.

## Another request's value

```php
$http->get('/hello/{name}', function (Request $r): Response {
    CurrentUser::$name = $r->param('name');     // line 61
    sleep(0.05);                                // a query
    return Response::text('hello ' . CurrentUser::$name);   // line 63
});
```

```
level=WARN msg="race (another request's value)" property=CurrentUser::$name set=/app/server.php:61 changed=/app/server.php:61 used=/app/server.php:63 hint="one request's value reached another: ..."
```

A request gave the property a value of its own, another request gave it
another, and the first one used that. Keep such a value in a variable, in
the request's [context](context-values.md), or in a static that is
[registered as request-local](request-local.md).

## In a test run

Start the server with the detector, run the app's tests or a load test with
requests at the same time against it, and stop the server with `SIGINT` or
`SIGTERM`. It exits with status 66 when it found a race, so a CI job fails:

```sh
cairo serve --race server.php & server=$!
vendor/bin/phpunit --testsuite api
kill -INT $server; wait $server
```

The detector reports what happened while it was on. A race that no two
requests made is not found, so give it requests that overlap.

## Turning it on

| Where | How |
|---|---|
| Command line | `cairo serve --race`, or `--race=false` for off |
| Environment | `CAIRO_RACE=on`; `0`, `false`, `no` and `off` are off |
| cairo.yml | `diagnostics.detect_races: true` |
| server.php | `$app->detectRaces()` |

The flag and the environment come before the other two. An app that asks for
it in server.php has the server start anew once, before it listens, because
the detector has to be there before PHP compiles any code.

A property that tasks race for on purpose is left out by its name:

```php
$app->detectRaces(ignore: ['App\Stats::$lastSeen']);
```

A class with no name is told by its place, as
`class@anonymous(/app/server.php:12)::$user`, and is left out by that.

## What it does not report

- A change in one step (`++`, `.=`, a key of an array), a cache that two
  requests fill with the same value, a value that is put back as it was.
- A task that sets a property and uses it before it waits, and does so again
  after the wait, such as a tenant or a locale that is set for each step.
  Each step uses its own value.
- What `RequestLocal` registered, and the statics of an app that runs in
  [worlds](request-local.md#worlds-several-booted-apps-on-one-thread), as
  Laravel does on [cairophp/laravel](https://github.com/cairophp/laravel):
  each request has its own there, and the log says so once.

And what it cannot see:

- The properties of objects: a service that all requests share and that keeps
  something in `$this`. The [leak detector](request-local.md#finding-statics-that-hold-request-state)
  looks into the objects that statics lead to.
- Two requests that write one key of a shared array
  (`Cart::$items['total'] = $total`). A key is changed in one step, and the
  detector follows the whole property, not each key of it.
- Globals, the static variables of a function, and a write through a
  reference to a static (`$x = &Stock::$left`).
- The first use on a thread of a class whose declaration names constants
  that PHP has yet to evaluate.
- PHP threads against each other: each has statics of its own. What they
  share is [shared by a name](concurrency.md#shared-by-every-thread), and
  each step on it is one that nothing comes between.

In [isolated and classic mode](isolated-mode.md) a thread runs one request at
a time, so only the tasks of one request can race.

## What it costs

PHP's JIT is off while the detector is on, and it notes every use of a
static. A Symfony page that only computes took 17 to 34% more CPU than on
the same server without the detector, and most of that is the JIT's. It is
for development and tests, not for production. A server that was started
without it runs none of it.

`examples/races` in the repository has each mistake, and the same routes done
right.
