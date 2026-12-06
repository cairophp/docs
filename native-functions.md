# Native functions: Go code that PHP calls

A native function is code of your app in a compiled language, built into
the `cairo` binary and called from PHP by its name. Today the language is
Go. Use one for what PHP is slow at or has no library for: a tight loop
over numbers, an image, a parser, a client of a service that only has a Go
SDK.

```go
// geo/geo.go
package geo

import (
	"context"

	"github.com/cairophp/cairo"
)

type Points struct {
	From Point `json:"from"`
	To   Point `json:"to"`
}

func init() {
	cairo.QuickFunc("geo.distance", func(in Points) (float64, error) {
		return haversine(in.From, in.To), nil
	})
	cairo.Func("geo.geocode", func(ctx context.Context, in Query) (Place, error) {
		return askTheGeocoder(ctx, in.Q)
	})
}
```

```php
use Cairo\Native;

$km = Native::call('geo.distance', ['from' => $cairo, 'to' => $alexandria]);
$place = Native::call('geo.geocode', ['q' => 'Cairo']);
```

`examples/native` in the Cairo repository is this app, with its tests.

## Two kinds of function

| | `cairo.Func` | `cairo.QuickFunc` |
|---|---|---|
| For | Anything that may wait: a query, a call to a service, a file, a lock, a long computation | What only computes, or reads what the process has in memory |
| Runs | On a goroutine, while the fiber that called is suspended | On the PHP thread that called |
| The thread meanwhile | Serves its other requests | Runs nothing else |
| Signature | `func(ctx context.Context, in In) (Out, error)` | `func(in In) (Out, error)` |
| A call costs | 1.4 to 2.2 µs when it is alone on its thread | 0.4 µs with no arguments, 0.8 µs with two points of two floats |

Those times are around the function's own, measured on one thread of a
cloud VM; larger arguments and results take longer to cross (an order of
eleven fields with a list of lines, in and out: 1.8 µs for a quick function).

A `Func` gets the context of the request that called it. It ends at the
request's deadline, when its client leaves, and when the PHP context that
the call was made under is canceled or times out
(`$ctx->withTimeout(2)->run(...)`), and PHP then gets that context's
exception (`Cairo\Context\DeadlineExceeded`, `Canceled`) whatever the
function returns. Pass `ctx` to everything that waits. A function that goes
on past the end of its context holds neither the client, which has its
answer at the deadline, nor the thread; it keeps its goroutine and the
fiber that called it until it returns.

A `QuickFunc` has no context because there is nothing in it to end: it
must not wait. One that does holds its PHP thread, with every request on
it, as blocking PHP code does.

Where PHP code is not in a fiber of a request (the declare phase of
`server.php`, an `offload()` job, a script of `cairo php` with one fiber),
a `Func` is called on the thread, which waits for it.

## Arguments and results

A function takes one value and returns one. `Native::call($name, $args)`
passes an array, which is read into the argument's type as `encoding/json`
would read an object: by the fields' `json` tags, then by their names, with
unknown keys skipped. The result is written back by the same tags
(`omitempty`, `omitzero` and `-` included). No JSON text is made in either
direction, so a string may hold any bytes.

| PHP passes | It fills |
|---|---|
| An array with string keys | A struct, or a `map[string]T` |
| A list | A slice |
| An empty array | A struct, a map or a slice |
| An int | Any integer type that holds it, or a float |
| A float | A float, or an integer type when it is whole |
| A string | A `string` or a `[]byte` |
| `null` | The zero value |

An argument of type `any` gets `map[string]any`, `[]any`, `int64`,
`float64`, `string`, `bool` and `nil`. A value that does not fit (a string
for a number, an integer too large for an `int8`) fails the call with the
kind `arguments` before the function runs.

| Go returns | PHP gets |
|---|---|
| A struct | An array with string keys, in the order of the fields |
| A map with string or integer keys | An array, keys in order |
| A slice or an array | A list |
| A `nil` slice or map | `[]` |
| A `string`, a `[]byte` | A string (a `nil` `[]byte` is `null`) |
| An integer | An int; a `uint64` beyond PHP's int is a float |
| A float, a bool | A float, a bool |
| A `nil` pointer or interface | `null` |
| A type with `MarshalJSON` | What its JSON text decodes to (`time.Time`: a string) |
| A type with `MarshalText` | That string |

Values nest 64 levels at most, and a channel or a function has no form in
PHP: such a result fails the call with the kind `internal`. A result is
PHP memory once it has crossed, so it counts against `memory_limit`: one
that does not fit fails its own call and nothing else.

## Failures

A failed call throws `Cairo\NativeException`. Its `kind` says what
happened, and PHP code decides by it:

```go
return Place{}, cairo.Error{Kind: "not_found", Message: "no such place"}
```

```php
try {
    $place = Native::call('geo.geocode', ['q' => $q]);
} catch (NativeException $e) {
    return match ($e->kind) {
        'not_found' => Response::json(['error' => 'no such place'], 404),
        default => throw $e,
    };
}
```

| `kind` | When |
|---|---|
| The function's own | It returned a `cairo.Error` with that `Kind` (wrapped with `%w` too) |
| `error` | It returned any other error |
| `arguments` | The arguments do not fit the function's type |
| `unknown` | The binary has no function of that name |
| `internal` | The function panicked, or its result could not cross |

A function that panics fails its own call: the server logs the panic with
its stack and goes on, and PHP gets `internal` with a message that names
only the function.

## Names

A name is lowercase words of letters, digits and underscores, joined by
dots, 64 bytes at most: `geo.distance`, `billing.invoice_total`. Start it
with a word of your own so that two packages do not collide. Register from
`init()`: a name that is malformed or registered twice stops the binary
when it starts, with a message that says which.

`cairo funcs` lists what a binary has:

```
$ cairo funcs
geo.distance  quick  geo.Points -> float64
geo.geocode   waits  geo.Query -> geo.Place
```

## Building a binary with your functions

The functions are part of the binary, so an app that has some runs a
binary of its own. The builder makes it: an image with the libraries, PHP
and Cairo's source of a release, which adds your Go modules and writes the
same static binary the release has, with them inside.

```sh
docker run --rm -v "$PWD:/app" ghcr.io/cairophp/cairo-builder:0.14-php8.6 \
  --with github.com/acme/geo@v1.4.0 --with /app/go/billing -o /app/bin/cairo
```

Or as a stage of your app's image:

```dockerfile
FROM ghcr.io/cairophp/cairo-builder:0.14-php8.6 AS build
COPY go/ /app/go/
RUN cairo-build --with github.com/acme/geo@v1.4.0 --with /app/go/billing -o /out/cairo

FROM ghcr.io/cairophp/cairo:0.14-php8.6
COPY --from=build /out/cairo /usr/local/bin/cairo
COPY --chown=cairo:cairo . /app
```

| Option | What it does |
|--------|--------------|
| `--with module@version` | Adds a module from where Go fetches modules. The version is a full one (`v1.4.0`, or a pseudo-version for a commit): `latest` or a branch would build another binary from the same command, and is refused |
| `--with /a/directory` | Adds the module whose `go.mod` is in that directory, by its absolute path inside the container |
| `-o FILE` | Where the binary is written |
| `--strict` | Builds nothing when a Go module that the build reaches has a known vulnerability |
| `--mercure` | Links the [Mercure hub](mercure.md) in (see below) |

The package at the root of each module is what the binary imports: its
`init()` registers the functions, and it imports the module's other
packages itself. There is an image for each PHP that a release ships, on
musl (`0.14-php8.6`: a fully static binary) and on glibc (`0.14-php8.6-gnu`:
the binary that [loads extensions](extensions.md)), for amd64 and arm64.

- **The builder's Cairo is the one you get.** Cairo is the main module of
  the build, so your module is compiled against the Cairo of the image's
  tag, whatever version of `github.com/cairophp/cairo` its `go.mod` asks
  for. Your module and Cairo share one version of each dependency they
  have in common; Go takes the newer, and the build fails when they do
  not fit.
- **What it checks.** Every `--with` value is checked by Go's own rules for
  a module path and a version before the first command runs. Go compiles a
  module without running its code, verifies each download against its
  public checksum database, and cannot be made to fetch another Go
  toolchain here. Before it builds, the builder looks for known
  vulnerabilities in the Go modules the binary reaches (`govulncheck`,
  Cairo's own modules included) and prints what it finds; `--strict` makes
  a finding, or a check that could not be made, the end of the build.
- **What a binary says of itself.** `cairo version` lists the modules that
  were added, each with its version and the checksum Go recorded, and
  `cairo funcs` the functions.

  ```console
  $ cairo version
  cairo v0.14.0
    github.com/acme/geo v1.4.0 h1:w5fcysjrx7yqtD/aO+QwRjYZOKnaM9Uh2b40tElTs3Y=
    example.com/billing => /app/go/billing
  ```
- **No Mercure hub unless you ask.** The hub is the one part of Cairo
  under the AGPL-3.0, and your code would be linked into one program with
  it. A binary of the builder leaves it out, and `$http->mercure()` then
  fails at start with a message that says so; `--mercure` links it in.
  Read the hub's license before you give such a binary, or a service that
  it runs, to others.
- **A private module** needs `GOPRIVATE` and your credentials for its host
  in the build. In a Dockerfile, pass them as a
  [build secret](https://docs.docker.com/build/building/secrets/)
  (`RUN --mount=type=secret,...`), never as a build argument or an `ENV`:
  those stay in the image's history. Go does not check a private module
  against the public checksum database, so its `go.sum` is what pins it.
- **Go code that needs a C library** needs its static library in the
  builder: add it in your stage (`RUN apk add ...` on musl,
  `apt-get install` on glibc) before `cairo-build`.

What you compile in is part of the server: it runs with the server's
rights, in its process, and a module's `init()` runs at every start of the
binary, `cairo php` and `cairo version` included. Add a module as you
would add a Composer package: one you trust, at a version you pinned.

Without Docker, in a checkout of Cairo's source, `GO_MODULES` does the
same for `scripts/build-static.sh`
(`GO_MODULES="github.com/acme/geo@v1.4.0" scripts/build-static.sh`), and
for a [native build](building.md) one file in `cmd/cairo` that imports
your package (`import _ "example.com/acme/geo"`) after `go get` of its
module.

## Security

- **Only registered names can be called.** `Native::call()` looks the name
  up among the functions of the binary and calls nothing else, so a name
  that comes from a request cannot reach anything Cairo runs internally.
  It is still your decision which of your functions a request may name:
  prefer a fixed name in the code over one from the client.
- **Arguments are checked before your code runs.** They are decoded with
  every length checked against the data, nesting is limited, and a value
  of the wrong type fails the call. Ranges and meanings are yours to check:
  what a struct field holds came from PHP, and often from a client.
- **Error texts reach PHP, not the client.** The message of an error is
  the `NativeException`'s message. Do not put into it what PHP code might
  echo and a client must not read, and answer clients with your own text.
- **A function is as trusted as Cairo itself.** It is native code in the
  server's process: it can read the process's memory and environment. Only
  compile in code you would run as the server.

## Limits

- Go only, and compiled in: a function cannot be added to a running binary
  or loaded from a shared library.
- A call passes values, not handles: a closure, a resource or an object
  with behavior does not cross, and Go cannot call back into PHP during a
  call.
- One value in, one value out. A stream of results is a list.
