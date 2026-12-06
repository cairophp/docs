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

A binary has the functions of the Go packages that its `cmd/cairo`
imports. In a checkout of Cairo's source, add a file there that imports
yours and [build](building.md) as usual:

```go
// cmd/cairo/app.go
package main

import _ "example.com/acme/geo"
```

```sh
go get example.com/acme/geo@v1.4.0
make build
```

What you compile in is part of the server: it runs with the server's
rights, in its process, and a version of Go and of your module's
dependencies that you choose. Pin the version and keep its `go.sum`.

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
