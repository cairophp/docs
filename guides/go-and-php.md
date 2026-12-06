# Go and PHP in one app: signed webhooks and a rate limit

You will build a part of a shop's API that most shops end up needing:
orders that, once paid, are announced to the client's own servers by
**webhooks**, signed, sent again until they get through, and never to an
address inside your network; and a **rate limit** for each API client that
holds for the whole server, not for one worker.

PHP keeps what it is good at: the routes, the database, the rules of an
order. Go takes what PHP cannot do from inside a request: work that lives
beside the requests, from the server's start to its stop, and state that
every PHP thread shares. Both directions are in the same app:

| Piece | Where | Why there |
|-------|-------|-----------|
| Routes, API keys, orders, SQL | PHP | The app's rules, where the rest of your code is |
| Rate limit (`ratelimit.take`) | Go, called from PHP | One bucket per client for the whole process. PHP's threads share no memory: a limit kept in PHP is a limit per thread |
| Webhook sender | Go, calls PHP | It runs whether or not a request comes in, sends 16 at a time, and waits for slow receivers without holding a PHP thread |
| Which deliveries are due, what became of them (`webhooks.claim`, `webhooks.settle`) | PHP, called from Go | It is the database's and the app's business: Go asks for it by name |
| Test ping (`webhooks.ping`) | Go, called from PHP | The same signed request as a delivery, while the client waits for the answer |

**This guide needs Cairo 0.14, which is not released yet.** Its code was run
on Cairo's `main` (commit `91da8b2`) with PHP 8.6 and PostgreSQL 16, and
[Before 0.14](#before-014-a-binary-from-cairos-main) says how to build the
binary until the release. The reference for everything used here is
[Native functions](../native-functions.md).

**You need:** Cairo for the first step ([Your first app](first-app.md)
installs it; step 3 builds the binary that serves the app), Go 1.27, Docker,
and a PostgreSQL server:

```sh
docker run -d --name shop-db -p 5432:5432 \
  -e POSTGRES_USER=app -e POSTGRES_PASSWORD=secret -e POSTGRES_DB=shop postgres:16
export DB_DSN='pgsql:host=127.0.0.1;port=5432;dbname=shop' DB_USER=app DB_PASSWORD=secret
```

The finished app has this layout:

```
shop/
├── go/shop/          the Go module: compiled into the cairo binary
│   ├── go.mod
│   ├── ratelimit.go
│   ├── ratelimit_test.go
│   ├── webhooks.go
│   └── send.go
├── src/              the PHP classes
├── migrate.php
├── server.php
└── receiver.php      a client's endpoint, to watch the webhooks arrive
```

## 1. The tables

Four tables: the API clients (only a hash of each key), their orders, the
webhooks they subscribed, and one row for each delivery of an event to a
webhook. A delivery row is written in the same transaction as the payment
that it announces, so there is a webhook for every payment and none for a
payment that was rolled back. That is the *outbox*: Go reads it, PHP writes
it, and the database is all they share.

```php
<?php // migrate.php
declare(strict_types=1);

$pdo = new PDO(getenv('DB_DSN'), getenv('DB_USER'), getenv('DB_PASSWORD'), [
    PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
]);
$pdo->exec(<<<'SQL'
    CREATE TABLE IF NOT EXISTS clients (
        id          bigserial PRIMARY KEY,
        name        text NOT NULL UNIQUE,
        key_sha256  text NOT NULL UNIQUE
    );
    CREATE TABLE IF NOT EXISTS orders (
        id          bigserial PRIMARY KEY,
        client_id   bigint NOT NULL REFERENCES clients,
        email       text NOT NULL,
        total_cents bigint NOT NULL CHECK (total_cents > 0),
        status      text NOT NULL DEFAULT 'pending',
        created_at  timestamptz NOT NULL DEFAULT now(),
        paid_at     timestamptz
    );
    CREATE TABLE IF NOT EXISTS webhooks (
        id          bigserial PRIMARY KEY,
        client_id   bigint NOT NULL REFERENCES clients,
        url         text NOT NULL,
        secret      text NOT NULL
    );
    CREATE TABLE IF NOT EXISTS deliveries (
        id              bigserial PRIMARY KEY,
        webhook_id      bigint NOT NULL REFERENCES webhooks ON DELETE CASCADE,
        event           text NOT NULL,
        payload         text NOT NULL,
        attempts        int NOT NULL DEFAULT 0,
        next_attempt_at timestamptz NOT NULL DEFAULT now(),
        locked_until    timestamptz,
        delivered_at    timestamptz,
        dead            boolean NOT NULL DEFAULT false,
        last_status     int,
        last_error      text
    );
    CREATE INDEX IF NOT EXISTS deliveries_due ON deliveries (next_attempt_at)
        WHERE delivered_at IS NULL AND NOT dead;
    SQL);

// `cairo php migrate.php acme` adds an API client and prints its key, once:
// the database keeps only its hash.
if (isset($argv[1])) {
    $key = bin2hex(random_bytes(24));
    $st = $pdo->prepare('INSERT INTO clients (name, key_sha256) VALUES (?, ?)');
    $st->execute([$argv[1], hash('sha256', $key)]);
    echo "API key of {$argv[1]}: {$key}\n";
}
echo "the tables are ready\n";
```

```sh
cairo php migrate.php acme
```

```
API key of acme: 5802e6bddc4282ecc468ff40fb6a5731f40fb7ee7affc2b7
the tables are ready
```

Keep the key: the examples below send it as `$KEY`.

```sh
export KEY=5802e6bddc4282ecc468ff40fb6a5731f40fb7ee7affc2b7   # yours
```

## 2. The Go module

A native function lives in a Go module of yours. Its root package
registers its functions from `init()`, and the build imports that package.

```sh
mkdir -p go/shop && cd go/shop
go mod init example.com/shop
```

### The rate limit: a function PHP calls on its own thread

A token bucket for each client: it holds `burst` tokens, refills at `rate`
a second, and each request takes one. The buckets are a map in Go's memory,
one for the whole process, behind a mutex.

```go
// go/shop/ratelimit.go
package shop

import (
	"context"
	"sync"
	"time"

	"github.com/cairophp/cairo"
)

// A token bucket for each API client, in Go's memory: one for the whole
// process, which every PHP thread reads and writes. PHP's threads share no
// memory, so a limit kept in PHP would be a limit per thread.
type bucket struct {
	tokens float64
	at     time.Time // when tokens was last computed
	full   time.Time // when the bucket is full again if nobody takes
}

var limits = struct {
	sync.Mutex
	buckets map[string]*bucket
}{buckets: map[string]*bucket{}}

// More clients than this at once is an attack or a bug: refuse new ones
// rather than grow without bound.
const maxBuckets = 100_000

type TakeIn struct {
	Key   string  `json:"key"`
	Rate  float64 `json:"rate"`  // tokens a second
	Burst float64 `json:"burst"` // tokens a bucket holds
}

type Verdict struct {
	Allowed    bool    `json:"allowed"`
	RetryAfter float64 `json:"retry_after"` // seconds, when not allowed
}

func init() {
	cairo.QuickFunc("ratelimit.take", take)
	cairo.OnStart(sweepBuckets)
}

// take is a QuickFunc: it runs on the PHP thread that calls it, takes a
// lock for a few hundred nanoseconds and never waits for anything else.
func take(in TakeIn) (Verdict, error) {
	if in.Key == "" || in.Rate <= 0 || in.Burst < 1 {
		return Verdict{}, cairo.Error{Kind: "invalid", Message: "a key, a rate and a burst of 1 or more"}
	}
	now := time.Now()
	limits.Lock()
	defer limits.Unlock()
	b := limits.buckets[in.Key]
	if b == nil {
		if len(limits.buckets) >= maxBuckets {
			return Verdict{RetryAfter: 1}, nil
		}
		b = &bucket{tokens: in.Burst, at: now}
		limits.buckets[in.Key] = b
	}
	b.tokens = min(in.Burst, b.tokens+now.Sub(b.at).Seconds()*in.Rate)
	b.at = now
	allowed := b.tokens >= 1
	if allowed {
		b.tokens--
	}
	b.full = now.Add(time.Duration((in.Burst - b.tokens) / in.Rate * float64(time.Second)))
	if allowed {
		return Verdict{Allowed: true}, nil
	}
	return Verdict{RetryAfter: (1 - b.tokens) / in.Rate}, nil
}

// sweepBuckets forgets, once a minute, the buckets that have filled up
// again: a client that comes back starts with a full one anyway.
func sweepBuckets(ctx context.Context) error {
	tick := time.NewTicker(time.Minute)
	defer tick.Stop()
	for {
		select {
		case <-ctx.Done():
			return nil
		case now := <-tick.C:
			limits.Lock()
			for key, b := range limits.buckets {
				if now.After(b.full) {
					delete(limits.buckets, key)
				}
			}
			limits.Unlock()
		}
	}
}
```

`take` is a `cairo.QuickFunc`: it runs on the PHP thread that calls it and
returns in about a microsecond, which is cheaper than handing it to a
goroutine and back. A quick function must never wait (the lock here is held
for a few hundred nanoseconds); a function that waits is a `cairo.Func`,
as the next file has. `sweepBuckets` is the first thing here that Go calls
on its own: `cairo.OnStart` runs it on a goroutine once the server has
started, and its context ends when the server stops.

The map is bounded twice: idle buckets are swept, and past 100,000 clients
a new one is refused rather than the map growing without end.

### The sender: Go calls PHP

Go owns the loop that sends webhooks. What is due, and what to do with the
result, is the database's business, so it asks PHP, by the name of a
handler that `server.php` declares.

```go
// go/shop/webhooks.go
package shop

import (
	"context"
	"errors"
	"log/slog"
	"sync"
	"time"

	"github.com/cairophp/cairo"
)

// Delivery is one webhook to send, as the handler webhooks.claim returns
// it. The payload is the JSON text PHP made: Go sends it byte for byte, so
// the signature is over exactly what the receiver reads.
type Delivery struct {
	ID      int64  `json:"id"`
	URL     string `json:"url"`
	Secret  string `json:"secret"`
	Event   string `json:"event"`
	Payload string `json:"payload"`
}

// Result is what became of one delivery, for webhooks.settle.
type Result struct {
	ID     int64  `json:"id"`
	OK     bool   `json:"ok"`
	Status int    `json:"status"`
	Error  string `json:"error"`
}

const (
	batch    = 50 // deliveries claimed at once
	inFlight = 16 // sent at the same time
)

// wake has room for one signal: PHP calls webhooks.wake after it commits
// new deliveries, and the sender goes at once instead of at its next tick.
var wake = make(chan struct{}, 1)

func init() {
	cairo.QuickFunc("webhooks.wake", func(struct{}) (bool, error) {
		select {
		case wake <- struct{}{}:
		default: // a signal is waiting already
		}
		return true, nil
	})
	cairo.Func("webhooks.ping", ping)
	cairo.OnStart(sendWebhooks)
}

type PingIn struct {
	URL    string `json:"url"`
	Secret string `json:"secret"`
}

type Pong struct {
	Status int   `json:"status"`
	Millis int64 `json:"ms"`
}

// ping sends a signed test event and waits for the answer. It is a Func:
// it runs on a goroutine under the request's context while the fiber that
// called it is suspended, so a slow receiver holds neither the PHP thread
// nor, past the request's deadline, the request.
func ping(ctx context.Context, in PingIn) (Pong, error) {
	start := time.Now()
	r := send(ctx, Delivery{URL: in.URL, Secret: in.Secret, Event: "ping", Payload: `{"event":"ping"}`})
	if r.Error != "" {
		return Pong{}, cairo.Error{Kind: "unreachable", Message: r.Error}
	}
	return Pong{Status: r.Status, Millis: time.Since(start).Milliseconds()}, nil
}

// sendWebhooks runs beside the requests from the server's start to its
// stop: it asks PHP for the deliveries that are due, sends them, and tells
// PHP what became of each.
func sendWebhooks(ctx context.Context) error {
	for {
		n, err := sendBatch(ctx)
		var failed cairo.Error
		switch {
		case errors.As(err, &failed) && failed.Kind == "unknown_handler":
			return nil // a server.php without webhooks
		case err != nil && ctx.Err() == nil:
			slog.Warn("webhooks", "err", err)
		case n == batch:
			continue // more are due
		}
		select {
		case <-ctx.Done():
			return nil
		case <-wake:
		case <-time.After(5 * time.Second):
		}
	}
}

func sendBatch(ctx context.Context) (int, error) {
	var due []Delivery
	claim, cancel := context.WithTimeout(ctx, 5*time.Second)
	defer cancel()
	if err := cairo.Call(claim, "webhooks.claim", map[string]int{"limit": batch}, &due); err != nil {
		return 0, err
	}
	if len(due) == 0 {
		return 0, nil
	}

	results := make([]Result, len(due))
	slots := make(chan struct{}, inFlight)
	var wg sync.WaitGroup
	for i, d := range due {
		slots <- struct{}{}
		wg.Go(func() {
			defer func() { <-slots }()
			results[i] = send(ctx, d)
		})
	}
	wg.Wait()

	settle, cancel := context.WithTimeout(ctx, 5*time.Second)
	defer cancel()
	return len(due), cairo.Call(settle, "webhooks.settle", map[string]any{"results": results}, nil)
}
```

What each part does:

- **`cairo.OnStart(sendWebhooks)`**: the loop runs from the server's start
  to its stop. It claims up to 50 deliveries, sends them 16 at a time, and
  settles them, then waits for a wake-up or five seconds. A batch that was
  full goes on at once: more are due.
- **`cairo.Call(claim, "webhooks.claim", ...)`** runs the PHP handler of
  that name in a fiber, as a request runs, and reads what it returns into
  `due` by the `json` tags. Each call gets its own deadline (5 s): a call
  has no other.
- **`webhooks.wake`** is how PHP says "there is something to send": a
  quick function that drops a signal into a channel with room for one. A
  payment is delivered within milliseconds instead of at the next tick, and
  payments that come while the sender is busy leave one signal between
  them, not one each.
- **`webhooks.ping`** is a `cairo.Func`: it runs on a goroutine under the
  context of the request that called it, while that request's fiber is
  suspended, so the PHP thread serves other requests meanwhile. A failure
  comes back to PHP as a `Cairo\NativeException` whose `kind` is
  `unreachable`.

### Signing, and the address guard

```go
// go/shop/send.go
package shop

import (
	"context"
	"crypto/hmac"
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/netip"
	"os"
	"strconv"
	"strings"
	"syscall"
	"time"
)

// client is the one HTTP client of the webhooks, with its pool of
// connections, shared by the sender and webhooks.ping.
var client = webhookClient()

// send POSTs one delivery, signed with its webhook's secret:
// Shop-Signature: t=<unix time>,v1=<hex HMAC-SHA256 of "<t>.<payload>">.
func send(ctx context.Context, d Delivery) Result {
	ctx, cancel := context.WithTimeout(ctx, 10*time.Second)
	defer cancel()
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, d.URL, strings.NewReader(d.Payload))
	if err != nil {
		return Result{ID: d.ID, Error: err.Error()}
	}
	t := strconv.FormatInt(time.Now().Unix(), 10)
	mac := hmac.New(sha256.New, []byte(d.Secret))
	mac.Write([]byte(t + "." + d.Payload))
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("User-Agent", "shop-webhooks/1")
	req.Header.Set("Shop-Event", d.Event)
	req.Header.Set("Shop-Delivery", strconv.FormatInt(d.ID, 10))
	req.Header.Set("Shop-Signature", "t="+t+",v1="+hex.EncodeToString(mac.Sum(nil)))

	resp, err := client.Do(req)
	if err != nil {
		return Result{ID: d.ID, Error: err.Error()}
	}
	defer resp.Body.Close()
	_, _ = io.Copy(io.Discard, io.LimitReader(resp.Body, 64<<10)) // so the connection is reused
	return Result{ID: d.ID, OK: resp.StatusCode >= 200 && resp.StatusCode < 300, Status: resp.StatusCode}
}

// webhookClient sends to public addresses only. A webhook's URL is the
// client's choice, and without this check it could make the server POST to
// its own network (a database's admin port, a cloud's metadata service).
// The check is on the address that is dialed, after DNS, so a name that
// resolves to a private address is refused as well. Redirects are not
// followed, for the same reason.
func webhookClient() *http.Client {
	allowPrivate := os.Getenv("SHOP_WEBHOOKS_PRIVATE") == "allow" // for a receiver on your own machine
	dialer := &net.Dialer{
		Timeout: 5 * time.Second,
		Control: func(_, address string, _ syscall.RawConn) error {
			host, _, err := net.SplitHostPort(address)
			if err != nil {
				return err
			}
			ip, err := netip.ParseAddr(host)
			if err != nil {
				return err
			}
			ip = ip.Unmap()
			if !allowPrivate && (!ip.IsGlobalUnicast() || ip.IsPrivate()) {
				return fmt.Errorf("%s is not a public address", ip)
			}
			return nil
		},
	}
	return &http.Client{
		Transport: &http.Transport{
			DialContext:         dialer.DialContext,
			TLSHandshakeTimeout: 5 * time.Second,
			MaxIdleConnsPerHost: 4,
		},
		CheckRedirect: func(*http.Request, []*http.Request) error {
			return http.ErrUseLastResponse
		},
	}
}
```

A receiver checks `Shop-Signature` before it believes a byte of the body
(the receiver in step 6 does). The time in it lets a receiver refuse an old
delivery that someone recorded and sends again.

A webhook's URL is the client's to choose, so without a guard a client
could make your server POST into your own network: an admin port, a
cloud's metadata service at `169.254.169.254`. The dialer's `Control`
function sees the address that is about to be dialed, after DNS, so a name
that resolves to a private address is refused too, and redirects are not
followed. `SHOP_WEBHOOKS_PRIVATE=allow` turns the guard off for a receiver
on your own machine, as in this guide; never in production.

### Its dependencies, and a test

```sh
go get github.com/cairophp/cairo@v0.14.0   # until 0.14 is out: @main
go mod tidy
```

The package `github.com/cairophp/cairo` is pure Go, so your module builds
and tests like any other, with no PHP:

```go
// go/shop/ratelimit_test.go
package shop

import "testing"

func TestBurstThenRefuse(t *testing.T) {
	in := TakeIn{Key: "test-burst", Rate: 1, Burst: 3}
	for i := range 3 {
		if v, err := take(in); err != nil || !v.Allowed {
			t.Fatalf("take %d: %+v, %v", i+1, v, err)
		}
	}
	v, err := take(in)
	if err != nil || v.Allowed || v.RetryAfter <= 0 || v.RetryAfter > 1 {
		t.Fatalf("take 4: %+v, %v; want refused for up to a second", v, err)
	}
}
```

```sh
go test ./...
```

```
ok  	example.com/shop	0.003s
```

Outside a running server, `cairo.Call` fails at once with the kind
`not_running`, so a test of code that calls PHP runs that code without the
call, or tests the parts around it.

```sh
cd ../..
```

## 3. A binary with the module in it

The functions are compiled into the `cairo` binary, so the app runs a
binary of its own. The builder image makes it: the same static binary that
a release ships, with your module inside.

```sh
docker run --rm -v "$PWD:/app" ghcr.io/cairophp/cairo-builder:0.14-php8.6 \
  --with /app/go/shop -o /app/bin/cairo
export PATH="$PWD/bin:$PATH"
```

`--with /app/go/shop` names the module by its directory inside the
container; a module you publish is named by its path and version instead
(`--with github.com/acme/shop@v1.0.0`). The builder compiles your module
against its own Cairo, whatever version your `go.mod` asks for.

### Before 0.14: a binary from Cairo's main

The builder image is published with the release. Until then, build the
binary from a checkout of Cairo's `main`. With Docker, build the builder
image there and use it as above:

```sh
git clone https://github.com/cairophp/cairo ~/cairo-src
docker build -f ~/cairo-src/Dockerfile.static --target builder -t cairo-builder:main ~/cairo-src
docker run --rm -v "$PWD:/app" cairo-builder:main --with /app/go/shop -o /app/bin/cairo
```

Or natively, on a machine with a thread-safe PHP
([Building Cairo](../building.md) has `make php`):

```sh
cd ~/cairo-src
go run ./scripts/go-modules "$OLDPWD/go/shop"   # adds the module to this checkout and imports it
make build                                      # bin/cairo
cd - && export PATH="$HOME/cairo-src/bin:$PATH"
```

This guide was run with the native build.

### What the binary says of itself

```sh
cairo funcs
```

```
ratelimit.take  quick  shop.TakeIn -> shop.Verdict
webhooks.ping   waits  shop.PingIn -> shop.Pong
webhooks.wake   quick  struct {} -> bool
```

`cairo version` lists the modules that were compiled in. The handlers are
not there: they are PHP's, declared when `server.php` runs.

## 4. The PHP side

Three small classes keep the SQL out of the routes. Every query has
placeholders, and every query of a client's data names the client: a client
reads and pays its own orders only.

```php
<?php // src/Clients.php
declare(strict_types=1);

final class Clients
{
    public function __construct(private readonly Cairo\Pool $db)
    {
    }

    /** The client whose key this is ("Bearer <key>"), or null. */
    public function byAuthorization(?string $header): ?int
    {
        if ($header === null || !preg_match('/^Bearer ([0-9a-f]{48})$/', $header, $m)) {
            return null;
        }
        return $this->db->with(function (PDO $pdo) use ($m): ?int {
            $st = $pdo->prepare('SELECT id FROM clients WHERE key_sha256 = ?');
            $st->execute([hash('sha256', $m[1])]);
            $id = $st->fetchColumn();
            return $id === false ? null : (int) $id;
        });
    }
}
```

```php
<?php // src/Orders.php
declare(strict_types=1);

final class Orders
{
    public function __construct(private readonly Cairo\Pool $db)
    {
    }

    public function create(int $client, string $email, int $totalCents): int
    {
        return $this->db->with(function (PDO $pdo) use ($client, $email, $totalCents): int {
            $st = $pdo->prepare('INSERT INTO orders (client_id, email, total_cents) VALUES (?, ?, ?) RETURNING id');
            $st->execute([$client, $email, $totalCents]);
            return (int) $st->fetchColumn();
        });
    }

    /** @return array<string, mixed>|null */
    public function find(int $client, int $id): ?array
    {
        return $this->db->with(function (PDO $pdo) use ($client, $id): ?array {
            $st = $pdo->prepare('SELECT id, email, total_cents, status, created_at, paid_at
                                 FROM orders WHERE id = ? AND client_id = ?');
            $st->execute([$id, $client]);
            return $st->fetch(PDO::FETCH_ASSOC) ?: null;
        });
    }

    /**
     * Marks the order paid and queues an order.paid delivery for each of the
     * client's webhooks, in one transaction: a delivery exists if and only if
     * the payment does. Returns false when the order is not pending.
     */
    public function pay(int $client, int $id): bool
    {
        return $this->db->with(function (PDO $pdo) use ($client, $id): bool {
            $pdo->beginTransaction();
            $st = $pdo->prepare("UPDATE orders SET status = 'paid', paid_at = now()
                                 WHERE id = ? AND client_id = ? AND status = 'pending'
                                 RETURNING id, email, total_cents, paid_at");
            $st->execute([$id, $client]);
            $order = $st->fetch(PDO::FETCH_ASSOC);
            if ($order === false) {
                $pdo->rollBack();
                return false;
            }
            $payload = json_encode(['event' => 'order.paid', 'order' => $order], JSON_THROW_ON_ERROR);
            $st = $pdo->prepare("INSERT INTO deliveries (webhook_id, event, payload)
                                 SELECT id, 'order.paid', ? FROM webhooks WHERE client_id = ?");
            $st->execute([$payload, $client]);
            $pdo->commit();
            return true;
        });
    }
}
```

```php
<?php // src/Webhooks.php
declare(strict_types=1);

final class Webhooks
{
    private const MAX_ATTEMPTS = 8;

    public function __construct(private readonly Cairo\Pool $db)
    {
    }

    /** @return array{id: int, secret: string} */
    public function subscribe(int $client, string $url): array
    {
        $secret = bin2hex(random_bytes(32));
        $id = $this->db->with(function (PDO $pdo) use ($client, $url, $secret): int {
            $st = $pdo->prepare('INSERT INTO webhooks (client_id, url, secret) VALUES (?, ?, ?) RETURNING id');
            $st->execute([$client, $url, $secret]);
            return (int) $st->fetchColumn();
        });
        return ['id' => $id, 'secret' => $secret];
    }

    /** @return array{url: string, secret: string}|null */
    public function find(int $client, int $id): ?array
    {
        return $this->db->with(function (PDO $pdo) use ($client, $id): ?array {
            $st = $pdo->prepare('SELECT url, secret FROM webhooks WHERE id = ? AND client_id = ?');
            $st->execute([$id, $client]);
            return $st->fetch(PDO::FETCH_ASSOC) ?: null;
        });
    }

    /** @return list<array<string, mixed>> */
    public function deliveries(int $client, int $webhook): array
    {
        return $this->db->with(function (PDO $pdo) use ($client, $webhook): array {
            $st = $pdo->prepare('SELECT d.id, d.event, d.attempts, d.next_attempt_at, d.delivered_at,
                                        d.dead, d.last_status, d.last_error
                                 FROM deliveries d JOIN webhooks w ON w.id = d.webhook_id
                                 WHERE w.id = ? AND w.client_id = ? ORDER BY d.id DESC LIMIT 50');
            $st->execute([$webhook, $client]);
            return $st->fetchAll(PDO::FETCH_ASSOC);
        });
    }

    /**
     * The deliveries that are due, leased for a minute: until the lease ends
     * no other claim takes them, and one that was never settled (the server
     * stopped in the middle) is sent again after it.
     *
     * @return list<array{id: int, url: string, secret: string, event: string, payload: string}>
     */
    public function claim(int $limit): array
    {
        return $this->db->with(function (PDO $pdo) use ($limit): array {
            $st = $pdo->prepare("UPDATE deliveries d
                                 SET locked_until = now() + interval '1 minute', attempts = d.attempts + 1
                                 FROM webhooks w
                                 WHERE w.id = d.webhook_id AND d.id IN (
                                     SELECT id FROM deliveries
                                     WHERE delivered_at IS NULL AND NOT dead AND next_attempt_at <= now()
                                       AND (locked_until IS NULL OR locked_until < now())
                                     ORDER BY next_attempt_at LIMIT ? FOR UPDATE SKIP LOCKED)
                                 RETURNING d.id, w.url, w.secret, d.event, d.payload");
            $st->bindValue(1, $limit, PDO::PARAM_INT);
            $st->execute();
            return array_map(fn (array $row): array => ['id' => (int) $row['id']] + $row, $st->fetchAll(PDO::FETCH_ASSOC));
        });
    }

    /**
     * Records what became of each delivery. A failed one is tried again after
     * 10 s, 20 s, 40 s and so on, an hour at most between two attempts, and
     * given up after the eighth.
     *
     * @param list<array{id: int, ok: bool, status: int, error: string}> $results
     */
    public function settle(array $results): void
    {
        $this->db->with(function (PDO $pdo) use ($results): void {
            $done = $pdo->prepare('UPDATE deliveries SET delivered_at = now(), locked_until = NULL,
                                          last_status = ?, last_error = NULL WHERE id = ?');
            $failed = $pdo->prepare("UPDATE deliveries SET locked_until = NULL, last_status = ?, last_error = ?,
                                            next_attempt_at = now() + least(3600, 10 * 2 ^ (attempts - 1)) * interval '1 second',
                                            dead = attempts >= ?
                                     WHERE id = ?");
            $pdo->beginTransaction();
            foreach ($results as $r) {
                if ($r['ok']) {
                    $done->execute([$r['status'], $r['id']]);
                } else {
                    $failed->execute([$r['status'] ?: null, mb_substr($r['error'], 0, 500), self::MAX_ATTEMPTS, $r['id']]);
                }
            }
            $pdo->commit();
        });
    }
}
```

`claim()` is what makes the sender safe to run more than once. `FOR UPDATE
SKIP LOCKED` lets two servers claim at the same moment without taking the
same rows, and the lease (`locked_until`, a minute) keeps a delivery from
being claimed again while it is on its way. A batch takes 40 s at most (50
deliveries, 16 at a time, 10 s each), well inside the lease. A delivery
whose result was never settled, because the server stopped in the middle,
is claimed again when its lease ends.

Now `server.php`, with both directions in it:

```php
<?php // server.php
declare(strict_types=1);

use Cairo\App;
use Cairo\Context;
use Cairo\Http\Request;
use Cairo\Http\Response;
use Cairo\Middleware;
use Cairo\Native;
use Cairo\NativeException;
use Cairo\Pool;

require __DIR__ . '/src/Clients.php';
require __DIR__ . '/src/Orders.php';
require __DIR__ . '/src/Webhooks.php';

$app = new App();

// server.php runs on every PHP thread: each has its own pool.
$db = new Pool(
    fn () => new PDO(getenv('DB_DSN'), getenv('DB_USER'), getenv('DB_PASSWORD'), [
        PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
    ]),
    max: 10,
    acquireTimeout: 2.0,
);
$clients = new Clients($db);
$orders = new Orders($db);
$webhooks = new Webhooks($db);

// ---- Go calls PHP: the two handlers of the webhook sender (go/shop/webhooks.go).

$app->handle('webhooks.claim', fn (array $args, Context $ctx): array
    => $webhooks->claim(max(1, min(100, (int) ($args['limit'] ?? 50)))));

$app->handle('webhooks.settle', function (array $args, Context $ctx) use ($webhooks): array {
    $webhooks->settle($args['results'] ?? []);
    return [];
});

// ---- PHP calls Go: every route is behind an API key and a rate limit.

/**
 * Wraps a handler: the client must send its API key, and may make 5
 * requests a second with bursts of 20. The handler gets the client's id.
 *
 * @param callable(Request, int): Response $handler
 */
$api = fn (callable $handler): Closure => function (Request $req) use ($handler, $clients): Response {
    $client = $clients->byAuthorization($req->header('Authorization'));
    if ($client === null) {
        return Response::json(['error' => 'unauthorized'], 401);
    }
    $verdict = Native::call('ratelimit.take', ['key' => "client:$client", 'rate' => 5, 'burst' => 20]);
    if (!$verdict['allowed']) {
        return new Response(429, [
            'Content-Type' => 'application/json',
            'Retry-After' => (string) ceil($verdict['retry_after']),
        ], '{"error":"too many requests"}');
    }
    return $handler($req, $client);
};

/** The request's JSON object, or [] for anything else. */
function input(Request $req): array
{
    $in = json_decode($req->body(), true);
    return is_array($in) ? $in : [];
}

$http = $app->http(getenv('SHOP_HTTP') ?: ':8080')
    ->use(Middleware::timeout(10));

$http->post('/orders', $api(function (Request $req, int $client) use ($orders): Response {
    $in = input($req);
    $email = filter_var($in['email'] ?? null, FILTER_VALIDATE_EMAIL);
    $total = filter_var($in['total_cents'] ?? null, FILTER_VALIDATE_INT, ['options' => ['min_range' => 1]]);
    if ($email === false || $total === false) {
        return Response::json(['error' => 'email and total_cents (a positive integer) are required'], 422);
    }
    return Response::json(['id' => $orders->create($client, $email, $total)], 201);
}));

$http->get('/orders/{id}', $api(function (Request $req, int $client) use ($orders): Response {
    $order = $orders->find($client, (int) $req->param('id'));
    return $order === null ? Response::json(['error' => 'not found'], 404) : Response::json($order);
}));

$http->post('/orders/{id}/pay', $api(function (Request $req, int $client) use ($orders): Response {
    if (!$orders->pay($client, (int) $req->param('id'))) {
        return Response::json(['error' => 'no pending order with that id'], 409);
    }
    Native::call('webhooks.wake'); // the sender goes now, not at its next tick
    return Response::json(['status' => 'paid']);
}));

$http->post('/webhooks', $api(function (Request $req, int $client) use ($webhooks): Response {
    $url = input($req)['url'] ?? null;
    $scheme = is_string($url) ? parse_url($url, PHP_URL_SCHEME) : null;
    if (!in_array($scheme, ['http', 'https'], true) || strlen($url) > 2000) {
        return Response::json(['error' => 'url must be an http or https URL'], 422);
    }
    return Response::json($webhooks->subscribe($client, $url), 201);
}));

// Sends a signed test event now and says what the receiver answered.
$http->post('/webhooks/{id}/ping', $api(function (Request $req, int $client) use ($webhooks): Response {
    $hook = $webhooks->find($client, (int) $req->param('id'));
    if ($hook === null) {
        return Response::json(['error' => 'not found'], 404);
    }
    try {
        return Response::json(Native::call('webhooks.ping', $hook));
    } catch (NativeException $e) {
        if ($e->kind !== 'unreachable') {
            throw $e;
        }
        return Response::json(['error' => 'the receiver could not be reached', 'detail' => $e->getMessage()], 502);
    }
}));

$http->get('/webhooks/{id}/deliveries', $api(fn (Request $req, int $client): Response
    => Response::json($webhooks->deliveries($client, (int) $req->param('id')))));

return $app;
```

- **`$app->handle('webhooks.claim', ...)`** declares what Go's
  `cairo.Call(ctx, "webhooks.claim", ...)` runs. A handler gets the
  arguments as an array and a `Context` that ends with the caller's
  deadline. Go reaches these two names and nothing else of the app.
  `claim` bounds the limit it is given, as it would bound a request's.
- **`Native::call('ratelimit.take', ...)`** returns the Go struct as an
  array with its `json` keys: `['allowed' => true, 'retry_after' => 0.0]`.
- **`Native::call('webhooks.wake')`** comes after `pay()` has committed: the
  sender then reads a row that is there.
- **`Native::call('webhooks.ping', $hook)`** passes the row as it came from
  the database; its keys are the `json` tags of `PingIn`. The route answers
  the failure's message to the client, because the receiver is the
  client's own and that is what a test ping is for; for anything else,
  answer with your own text and log Go's.

## 5. Run it

```sh
SHOP_WEBHOOKS_PRIVATE=allow cairo serve server.php
```

In another terminal:

```sh
curl -s localhost:8080/orders -H "Authorization: Bearer $KEY" \
  -d '{"email":"mona@example.com","total_cents":12900}'
```

```json
{"id":1}
```

```sh
curl -s localhost:8080/orders/1                      # no key
curl -s localhost:8080/webhooks -H "Authorization: Bearer $KEY" \
  -d '{"url":"http://127.0.0.1:8081/hooks"}'
```

```
{"error":"unauthorized"}
{"id":1,"secret":"73cbadf67a8758e4eda6458215ee6710260ffb7bcdc630fdf16949a2aa4be09a"}
```

The secret is shown once, to give to the receiver. Nothing listens on port
8081 yet, so the ping fails, and a payment's webhook too:

```sh
curl -s -X POST localhost:8080/webhooks/1/ping -H "Authorization: Bearer $KEY"
curl -s -X POST localhost:8080/orders/1/pay -H "Authorization: Bearer $KEY"
curl -s localhost:8080/webhooks/1/deliveries -H "Authorization: Bearer $KEY"
```

```
{"error":"the receiver could not be reached","detail":"Post \"http://127.0.0.1:8081/hooks\": dial tcp 127.0.0.1:8081: connect: connection refused"}
{"status":"paid"}
[{"id":1,"event":"order.paid","attempts":1,"next_attempt_at":"2026-12-06 19:02:33.818211+00","delivered_at":null,"dead":false,"last_status":null,"last_error":"Post \"http://127.0.0.1:8081/hooks\": dial tcp 127.0.0.1:8081: connect: connection refused"}]
```

The payment woke the sender, which claimed the delivery, failed to send it,
and settled it for a second try ten seconds later.

## 6. A receiver, and the retry

This is the client's side: a second Cairo app that checks the signature.

```php
<?php // receiver.php
declare(strict_types=1);

// A client's endpoint for the shop's webhooks: it checks the signature
// before it believes a byte of the body.

use Cairo\App;
use Cairo\Http\Request;
use Cairo\Http\Response;

$secret = getenv('RECEIVER_SECRET') ?: throw new RuntimeException('set RECEIVER_SECRET');
$delay = (int) getenv('RECEIVER_DELAY'); // seconds, to play a slow receiver

$app = new App();
$app->http(getenv('RECEIVER_HTTP') ?: ':8081')->post('/hooks', function (Request $req) use ($secret, $delay): Response {
    sleep($delay);
    // Shop-Signature: t=<unix time>,v1=<hex HMAC-SHA256 of "<t>.<body>">
    parse_str(str_replace(',', '&', $req->header('Shop-Signature') ?? ''), $sig);
    $t = (int) ($sig['t'] ?? 0);
    $expected = hash_hmac('sha256', "$t." . $req->body(), $secret);
    if (abs(time() - $t) > 300 || !hash_equals($expected, (string) ($sig['v1'] ?? ''))) {
        return Response::json(['error' => 'bad signature'], 401);
    }
    $event = json_decode($req->body(), true, flags: JSON_THROW_ON_ERROR);
    // A delivery can come twice (a retry after a lost answer): Shop-Delivery
    // is its id, to skip one you have seen.
    error_log(sprintf('%s, delivery %s', $event['event'], $req->header('Shop-Delivery')));
    return Response::json(['ok' => true]);
});

return $app;
```

Start it with the secret of the webhook:

```sh
export RECEIVER_SECRET=73cbadf67a8758e4eda6458215ee6710260ffb7bcdc630fdf16949a2aa4be09a   # yours
cairo serve receiver.php
```

Within ten seconds the delivery goes through on its second attempt, and
the receiver logs it:

```
level=INFO msg="order.paid, delivery 1" source=php thread=0
```

```sh
curl -s localhost:8080/webhooks/1/deliveries -H "Authorization: Bearer $KEY"
```

```json
[{"id":1,"event":"order.paid","attempts":2,"next_attempt_at":"2026-12-06 19:02:33.818211+00","delivered_at":"2026-12-06 19:02:33.829394+00","dead":false,"last_status":200,"last_error":null}]
```

Pay a second order now that the receiver is up, and its webhook arrives
almost at once: in the database, `delivered_at` was 4 ms after `paid_at`,
where the first one, which waited for its retry, took 10 s.

And a request that did not come from the shop:

```sh
curl -s localhost:8081/hooks -H 'Shop-Signature: t=1700000000,v1=00' -d '{"event":"order.paid"}'
```

```json
{"error":"bad signature"}
```

## 7. One PHP thread, twenty slow receivers

A receiver that takes a second to answer is common, and it must not hold
your server. Restart both with one PHP thread for the shop and a second of
delay at the receiver:

```sh
SHOP_WEBHOOKS_PRIVATE=allow cairo serve --threads 1 server.php
RECEIVER_DELAY=1 cairo serve receiver.php
```

Then 25 pings at once:

```sh
time (for i in $(seq 25); do
  curl -s -o /dev/null -w "%{http_code}\n" -X POST localhost:8080/webhooks/1/ping \
    -H "Authorization: Bearer $KEY" &
done; wait) | sort | uniq -c
```

```
     20 200
      5 429

real	0m1.083s
```

Twenty pings that each waited a second for the receiver were answered in
one second by one PHP thread: each `webhooks.ping` waited on a goroutine
while its fiber was suspended, and the thread went on to the next request.
The five others were over the client's burst of 20: `ratelimit.take`
refused them before any work was done.

## 8. The address guard

Start the shop without `SHOP_WEBHOOKS_PRIVATE`, subscribe a name that
resolves to your own machine and a cloud's metadata address, and ping the
three webhooks:

```sh
cairo serve server.php
```

```sh
curl -s localhost:8080/webhooks -H "Authorization: Bearer $KEY" -d '{"url":"http://localhost:8081/hooks"}'
curl -s localhost:8080/webhooks -H "Authorization: Bearer $KEY" -d '{"url":"http://169.254.169.254/latest/meta-data/"}'
for id in 1 2 3; do curl -s -X POST localhost:8080/webhooks/$id/ping -H "Authorization: Bearer $KEY"; echo; done
```

```
{"error":"the receiver could not be reached","detail":"Post \"http://127.0.0.1:8081/hooks\": dial tcp 127.0.0.1:8081: 127.0.0.1 is not a public address"}
{"error":"the receiver could not be reached","detail":"Post \"http://localhost:8081/hooks\": dial tcp 127.0.0.1:8081: 127.0.0.1 is not a public address"}
{"error":"the receiver could not be reached","detail":"Post \"http://169.254.169.254/latest/meta-data/\": dial tcp 169.254.169.254:80: 169.254.169.254 is not a public address"}
```

## 9. When things go wrong

| What happens | What the app does |
|--------------|-------------------|
| A receiver is down or answers 5xx | Tried again after 10 s, 20 s, 40 s, and so on, an hour at most between tries; after the eighth the delivery is `dead` |
| The server stops in the middle of a batch | The sender's context ends, its sends stop, and the batch is not settled. The deliveries are claimed again when their lease ends, a minute later: a receiver can get one twice, which is why each carries `Shop-Delivery` |
| A handler throws | `cairo.Call` returns a `cairo.Error` with the kind `php` and the exception's message, the server's log has the trace, and the sender tries again at its next tick |
| PHP is slow to answer a claim | The call's 5 s deadline ends it: the handler is stopped as a request would be, and `Call` returns `context.DeadlineExceeded` |
| Two or more servers run the app | Each runs a sender, and `SKIP LOCKED` gives them different rows. The rate limit is each process's own, though: with three replicas a client gets three times the rate. Divide the rate by the replicas, or keep the buckets in a store that they share |

## 10. What each crossing costs

Measured on one thread of a 4-core cloud VM, with the binary of this guide:

| Call | Time |
|------|------|
| `Native::call('webhooks.wake')`, a quick function with no arguments | 0.35 µs |
| `Native::call('ratelimit.take', [...])`, three arguments and a lock | 1.1 µs |
| A `cairo.Func`, alone on its thread, around the function's own time | 1.4 to 2.2 µs ([reference](../native-functions.md#two-kinds-of-function)) |
| `cairo.Call()` of a handler, alone | 50 µs, nearly all of it the wake-up of a sleeping PHP thread |

The rate limit adds about a microsecond to a request that also reads its
API key from PostgreSQL. A handler call is dearer, which is why the sender
asks for 50 deliveries in one call and settles them in one: two calls for
a batch, not a hundred.

## When Go is not the answer

Go is the place for what lives beside the requests and for state that the
whole process shares. It is not the place for work that PHP's own C
extensions already do. The first version of this guide made photo
thumbnails in Go (`golang.org/x/image`), and measured them: a 12-megapixel
JPEG scaled to 640 pixels took about 350 ms in Go and 130 ms with GD in
PHP. GD on the request's thread would hold the thread for those 130 ms;
`Cairo\offload()` runs it on the offload threads instead, and
[Move CPU work off the request](offload-work.md) builds exactly that.

## Ship it

The builder can be a stage of your app's image: it compiles the module, and
the final image is the official one with your binary in it.

```dockerfile
FROM ghcr.io/cairophp/cairo-builder:0.14-php8.6 AS build
COPY go/ /app/go/
RUN cairo-build --strict --with /app/go/shop -o /out/cairo

FROM ghcr.io/cairophp/cairo:0.14-php8.6
COPY --from=build /out/cairo /usr/local/bin/cairo
COPY --chown=cairo:cairo . /app
```

`--strict` stops the build when a Go module it reaches has a known
vulnerability. [Ship it](production.md) has the rest: HTTPS, limits and
the image.

## What you built

- A Go module with three functions (`cairo.QuickFunc` twice, `cairo.Func`
  once) and two loops beside the requests (`cairo.OnStart`), compiled into
  the binary.
- PHP that calls Go by name with `Cairo\Native::call()` and decides by the
  `kind` of a `NativeException`.
- Go that calls PHP by name with `cairo.Call()`, through two handlers that
  `server.php` declares with `$app->handle()`.
- Webhooks with an outbox, leases, retries with backoff, signatures and a
  guard against your own network; and a rate limit for the whole process.

[Native functions](../native-functions.md) has every rule behind them:
which values cross and how, the kinds of failure, what a call may do in
isolated and classic mode, and the builder's options.
