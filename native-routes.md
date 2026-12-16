# Native routes: HTTP routes that Go answers

A native route is an HTTP route that a handler of your app, compiled into
the `cairo` binary, answers by itself. No PHP thread runs for its requests
and no framework sees them. The route names its language where you
declare it, so whoever reads `server.php` knows which language answers.

```go
// chirps/routes.go
package chirps

import (
	"net/http"

	"github.com/cairophp/cairo"
)

func init() {
	cairo.Route("chirps.feed", http.HandlerFunc(feed))
}

func feed(w http.ResponseWriter, r *http.Request) {
	page := r.URL.Query().Get("page")
	rows, err := db.QueryContext(r.Context(), "select ... limit 50 offset ?", offset(page))
	if err != nil {
		http.Error(w, "internal server error", http.StatusInternalServerError)
		return
	}
	defer rows.Close()
	w.Header().Set("Content-Type", "application/json")
	writeFeed(w, rows)
}
```

```php
use Cairo\Http\GoRoute;

$http = $app->http(':8080');
$http->get('/api/v1/chirps', new GoRoute('chirps.feed'));
$http->get('/', fn (Request $req) => new Response(200, [], 'PHP answers this one'));
```

`examples/native` in the Cairo repository has one: `/near/{point}`, which
Go answers from the same data that `/nearest` reads through PHP.

## When to use one

Use a native route for a hot route whose answer needs nothing of your
framework: a feed, a lookup, a health check of your own, a webhook that
only stores what it gets. The request skips PHP, and so it skips the
framework's middleware, sessions and authentication too.

When the route needs those, keep it in PHP and call a
[native function](native-functions.md) from its controller: the framework
does its part, and Go does the heavy part.

## The handler

A Go route is a plain `net/http` handler, `cairo.Route(name, handler)`,
called from `init()`, so any handler you have works, a router such as chi
inside it too.

- **Path parameters** are `r.PathValue("id")` for a route declared as
  `/chirps/{id}`. Cairo's router is Go's `http.ServeMux`, so its patterns
  are the router's: `{name}` is one segment and `{name...}` the rest of the
  path. A parameter that would leave its place (an encoded `/`, a `..`) is
  answered 404 before the handler runs, as for a PHP route.
- **The context** `r.Context()` ends when the client leaves and at the
  route's timeout (`Middleware::timeout()`), so pass it to every query and
  call.
- **The body** is limited by php.ini's `post_max_size`, as a PHP route's
  is: a longer one is answered 413.
- **A panic** answers 500 and is logged with the route's name; the server
  goes on.
- **Names** are those of native functions: lowercase words of letters,
  digits and `_`, joined by dots, 64 bytes at most. A route and a function
  may have the same name.

The request is a client's: check every part of it as you would in PHP.

## What runs around it

What Cairo does in Go runs around a native route, as around any route:

- the middleware of `$http->use()`,
- `$http->metrics()` and the traces, labelled with the route's pattern,
- the route's timeout, and `->noTimeout()` on the route,
- `compress()`,
- TLS and HTTP/2.

What PHP does does not run: your framework, its middleware, its sessions
and its authentication. A route that needs a user checks the request's
token itself. `->cache()` and `->streamBody()` act on what PHP answers or
reads, so a native route refuses them: its handler caches and reads its
body as it likes.

## Checked at start

The class you declare the route with is its language. Cairo checks it
against the binary before it listens, and does not start when:

- the binary has no route of that name: `this binary has no go route
  chirps.feed (cairo funcs lists them)`,
- the route of that name is the other language's: `chirps.feed is a rust
  route, not a go one: declare it with RustRoute, not GoRoute`,
- `->cache()` or `->streamBody()` follows it.

`cairo funcs` lists the routes of a binary after its functions:

```text
$ cairo funcs
...
chirps.feed  go route  new Cairo\Http\GoRoute('chirps.feed')
```

## Building a binary with your routes

Routes are built in as native functions are: a Go module that calls
`cairo.Route()` from `init()`, compiled into the binary by the builder
image. See
[Building a binary with your functions](native-functions.md#building-a-binary-with-your-functions).
