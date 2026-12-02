# A Symfony app on Cairo

A Symfony app runs on Cairo through its own front controller, with
Symfony's Runtime component, the way it runs on FrankenPHP: no
`server.php`, and `public/index.php` unchanged. You will serve a new
Symfony app, see its kernel booted once per thread, try fiber mode, and
add what only a `server.php` can give it: metrics, a gRPC server beside
it, middleware.

**You need:** Cairo ([Your first app](first-app.md) installs it) and
Composer. The binary runs Composer too, so no other PHP is needed.

## 1. A new app

```sh
cairo php /usr/local/bin/composer create-project symfony/skeleton:"7.4.*" shop
cd shop
cairo php /usr/local/bin/composer require cairophp/symfony-runtime
```

(Or `composer` as usual, if a PHP is installed. The path is where Composer
lives on your machine.) Then tell Symfony's runtime to use Cairo's, in
`composer.json`:

```json
"extra": {
    "runtime": {
        "class": "Cairo\\Symfony\\Runtime"
    }
}
```

and regenerate the autoloader, which is where Symfony reads the setting
from:

```sh
cairo php /usr/local/bin/composer dump-autoload
```

## 2. Serve it

```sh
cairo serve public/index.php
```

```
level=INFO msg="http server listening" addr=0.0.0.0:8080 routes=1 tls=false
```

`http://localhost:8080/` shows Symfony's welcome page. What happened:
`cairo serve` saw that `public/index.php` hands the app to Symfony's
runtime, and Cairo's runtime declared an HTTP server for the kernel, with
`public/` as the document root: files there are sent by Go, every other
path goes to the kernel. Each PHP thread boots the kernel once and serves
its requests one after another, resetting the services that hold a
request's state (`kernel.reset`) in between, as under FrankenPHP's worker
mode. That is **isolated mode**, the safe default for a framework.

Outside `cairo serve` nothing changes: `bin/console`, your tests and
PHP-FPM use Symfony's own runtime with the same front controller.

Add a controller to see it answer:

```php
<?php // src/Controller/HelloController.php
namespace App\Controller;

use Symfony\Component\HttpFoundation\JsonResponse;
use Symfony\Component\Routing\Attribute\Route;

final class HelloController
{
    #[Route('/hello/{name}')]
    public function __invoke(string $name): JsonResponse
    {
        return new JsonResponse(['hello' => $name, 'pid' => getmypid()]);
    }
}
```

```sh
curl localhost:8080/hello/symfony
```

Code changes need new threads, since a booted kernel keeps its code: start
the server with `--watch` while you work, and the threads are replaced
whenever a file under the app changes.

## 3. Options

The runtime takes its options from `extra.runtime` in `composer.json`, or
`APP_RUNTIME_OPTIONS` as JSON:

```sh
APP_RUNTIME_OPTIONS='{"listen":":8000","threads":16,"max_requests":10000}' cairo serve public/index.php
```

| Option | Default | |
|---|---|---|
| `listen` | `:8080` | The address of the HTTP server |
| `concurrency` | `isolated` | `isolated`, or `fibers` for an app known to be fiber-safe |
| `threads` | one per CPU core | PHP threads, so requests served at once in isolated mode |
| `max_requests` | none | Replace a thread with a fresh one after this many requests |

In isolated mode `threads` is how many requests run at once. Requests that
wait on the database or other services use no CPU while they wait, so an
app that waits a lot wants several threads per core: start at about 4 per
core and watch the slowest requests as you raise it.

## 4. Fiber mode

With `"concurrency": "fibers"`, a thread runs many requests at once, and
while one waits on the database or an HTTP call, the others run. Each
request in flight gets a kernel of its own, so services never hold two
requests; a thread with eight requests in flight holds eight kernels.

It suits an app whose code keeps no request state in static properties,
and it refuses an app with sessions: PHP has one session per thread, which
the requests of a thread would share. The skeleton turns sessions on, so
turn them off for an API that does not use them:

```yaml
# config/packages/framework.yaml
framework:
    session: false
```

```sh
APP_RUNTIME_OPTIONS='{"concurrency":"fibers","threads":1}' cairo serve public/index.php
```

With a controller that waits half a second (`usleep(500_000)`), 20
requests at once take 0.6 s on that one thread; in isolated mode with one
thread, 4 take 2.2 s. A JSON API with token authentication is the typical
fit. Try it with your test suite
and a load that runs requests side by side before you use it in
production; [Which mode does my app need?](choose-a-mode.md) has the checks.

## 5. When you need more: a server.php

The runtime covers the common case. For metrics and health probes, a gRPC
server next to the app, middleware, or a response cache on some routes,
write a `server.php` that serves the kernel itself:

```php
<?php // server.php
use App\Kernel;
use Cairo\{App, Middleware};
use Symfony\Component\Dotenv\Dotenv;

require __DIR__ . '/vendor/autoload.php';
(new Dotenv())->bootEnv(__DIR__ . '/.env');

$kernel = new Kernel($_SERVER['APP_ENV'], (bool) $_SERVER['APP_DEBUG']);

$app = (new App())->concurrency('isolated');

$http = $app->http(':8080');
$http->use(Middleware::requestId())->use(Middleware::timeout(30));
$http->publicDir(__DIR__ . '/public');
$http->fallback($kernel);                   // every other path goes to Symfony

$app->http('127.0.0.1:9100')->metrics()->health();   // for the monitoring only

return $app;
```

```sh
cairo serve server.php
```

`fallback()` takes the kernel as it is: Cairo builds the HttpFoundation
request, runs the kernel, sends the response (streamed responses as they
are written) and calls `terminate()` afterwards.

## Where to go next

- Put it in a container: [Docker](../docker.md); and in front of real
  traffic: [Ship it](production.md).
- The details: [Frameworks](../frameworks.md),
  [Isolated mode](../isolated-mode.md),
  [cairophp/symfony-runtime](https://github.com/cairophp/symfony-runtime).
