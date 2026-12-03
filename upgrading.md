# Upgrading to 0.11

0.11 is a security release: the fixes from a review of 0.10, in every mode.
Requests now reach PHP by PHP's own rules and within `php.ini`'s limits, and
nothing one request leaves on its thread reaches the next. A few behaviours
change on the way. This page lists them by what your app does, with what to
change; the
[CHANGELOG](https://github.com/cairophp/cairo/blob/main/CHANGELOG.md) has
every fix.

First, the versions: the image tag `ghcr.io/cairophp/cairo:0.11`, the stubs
`cairophp/stubs:^0.11` ([Stability](stability.md) says why to pin the
minor version).

## Request bodies and uploads

| What changed | What to do |
|---|---|
| Bodies and uploads follow `php.ini`: PHP's defaults are 8 MiB a body (`post_max_size`) and 2 MiB a file (`upload_max_filesize`). Cairo allowed 32 MiB before | Raise them in a `php.ini` of your own (`cairo serve --php-ini php.ini`) for forms that take more |
| `$http->maxBodies()` bounds the bytes of bodies a server holds at once, 256 MiB by default; past it a request gets 503 | Set it to what the machine can spare ([HTTP server](http-server.md)) |
| A body has 60 seconds to arrive on a server with no read timeout | Set `timeouts(read: ...)` to the longest upload you accept |

## Paths, headers and cookies

| What changed | What to do |
|---|---|
| `$_SERVER['REQUEST_URI']` is no longer decoded, as under PHP-FPM | Compare decoded paths with `$req->path()` or `PATH_INFO`, or `rawurldecode()` it |
| A one-part route parameter no longer takes a `/` through `%2F`: such a path is a 404 | Declare the parameter as the rest of the path: `{name...}` |
| A header whose name has `_` or another character that is no letter, digit or `-` no longer reaches PHP | Send `X-Token`, not `X_Token` |
| A cookie's name is not URL-decoded, and a `+` in its value stays a plus sign, as under PHP-FPM | Nothing, unless your code relied on the old decoding |

## Sessions and limits

| What changed | What to do |
|---|---|
| In isolated mode a session ends with its request, as under PHP-FPM | Call `session_start()` in each request that uses one, or set `session.auto_start` |
| `session_start()` throws in fiber mode | Serve an app with sessions in isolated mode ([Which mode does my app need?](guides/choose-a-mode.md)) |
| `set_time_limit()` and `max_execution_time` no longer change anything in fiber and isolated mode | Use `Middleware::timeout()` |
| A thread past `maxRequests()` or `maxMemory()` serves on while as many threads as the pool has are still finishing their requests | Nothing: it is replaced once one of them has ended |

## Deadlines and connections

| What changed | What to do |
|---|---|
| A stream, an ext-sockets socket or a `Cairo\Net` connection whose read or write ended at the request's deadline (or a `withTimeout()`) is closed | Open a new one after catching the exception, or use the connection's own timeout (`stream_set_timeout()`, `setTimeout()`) |
| Code that never waits is stopped at its deadline also when the client has left, and in a fiber the app made itself (`new Fiber`), where `sleep()` and socket reads now throw `Context\DeadlineExceeded` | Nothing, unless code caught nothing there |
| A pool's connection that `get()` gave under `Context::run()` stays the fiber's after `run()` returns; after such a context ended, the fiber's next `get()` gives a new connection | Nothing, in most apps |
| A pool's `$reset` no longer sees an open transaction: it is rolled back first | Remove your own rollback from `$reset` if you like |
| `Cairo\Net` reads of more than 16 MiB are made in pieces | Read in a loop until you have what you need |

## TLS of PHP's client streams

| What changed | What to do |
|---|---|
| A stream with `verify_peer` off still verifies the server's name, as under PHP | Turn `verify_peer_name` off as well where that is meant (tests only) |
| A context with an `ssl` option that Cairo's TLS cannot follow no longer connects, and the error names the option | Drop the option, or open an issue for the one you need ([TLS for outgoing connections](tls.md)) |

## gRPC and WebSockets

| What changed | What to do |
|---|---|
| A gRPC server answers reflection (grpcurl, Postman) only when declared | Add `$grpc->reflection()` where the API is not public |
| A status from `Cairo\Grpc\Client` that a handler lets through is no longer passed to its caller: it is logged and the call ends with `INTERNAL` | In a gateway, catch `Cairo\Grpc\ClientException` and throw a `Cairo\Grpc\Exception` with the code and text the caller may read |
| `cairo gen` refuses an `option php_namespace` that is no PHP namespace | Fix the option in the `.proto` file |
| A WebSocket handler that asks for messages of more than 1 GiB (`maxMessage:`) throws | Ask for less |
