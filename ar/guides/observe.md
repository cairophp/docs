# راقبه: المقاييس والطلبات البطيئة والتتبّع

يحتاج الخادم في الإنتاج إلى الإجابة عن ثلاثة أسئلة: هل هو يعمل، وكيف حاله، وأين قضى الطلب البطيء وقته. يجيب Cairo عن الثلاثة من Go، بسطر لكل منها في `server.php` ودون أي شيفرة في معالجاتك. ستضيف المقاييس وفحوص الحالة، وتجعل السجل يسمّي الطلبات البطيئة والثقيلة، وتكتشف طلبًا يحجز خيطه، وترسل التتبّعات إلى Jaeger.

**ما تحتاج إليه:** Cairo (يثبّته [تطبيقك الأول](first-app.md))، و Docker للتتبّعات.

## 1. تطبيق فيه ما يستحق البحث

```php
<?php // server.php
use Cairo\App;
use Cairo\Context;
use Cairo\Http\{Request, Response};
use Cairo\Middleware;

$app = new App();
$app->slowRequests(0.25)              // log requests over 250 ms, with where the time went
    ->heavyRoutes(0.05)               // name routes that run PHP for 50 ms without a pause
    ->tracing(service: 'shop', sample: 1.0)
    ->detectBlocking(0.1);            // development: a stack for a request that holds its thread

$http = $app->http(':8080');
$http->use(Middleware::requestId())
     ->use(Middleware::accessLog())
     ->use(Middleware::timeout(5));

$http->get('/', fn (): Response => Response::text("ok\n"));

// Stands in for a slow service somewhere else.
$http->get('/upstream', function (): Response {
    usleep(300_000);
    return Response::json(['temp' => 21]);
});

$http->get('/weather', function (Request $req, Context $ctx): Response {
    $curl = curl_init('http://127.0.0.1:8080/upstream');
    curl_setopt_array($curl, [
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_TIMEOUT => 2,
        CURLOPT_HTTPHEADER => ['traceparent: ' . $ctx->value('traceparent')],   // the trace goes on
    ]);
    $body = curl_exec($curl);
    return Response::json(['weather' => json_decode((string) $body, true)]);
});

$http->get('/report', function (): Response {
    $sum = 0;
    for ($i = 0; $i < 40_000_000; $i++) {   // CPU work that never waits
        $sum += $i % 7;
    }
    return Response::json(['sum' => $sum]);
});

$app->http('127.0.0.1:9100')->metrics()->health();   // for the monitoring only

return $app;
```

ثلاثة مسارات، وثلاثة أنواع من المشكلات: `/weather` ينتظر خدمة بطيئة، و `/report` يحسب لثلث ثانية، و `/` سريع. الخادم الثاني، على `127.0.0.1:9100`، هو ما تنظر إليه المراقبة: وهو ليس المنفذ العام أبدًا، لأن المقاييس تسمّي مساراتك وحركة المرور عليها.

## 2. السجل يسمّي الطلبات البطيئة والثقيلة

شغّله على خيط واحد، لتظهر المشكلة، واستدعِ كل مسار:

```sh
cairo serve server.php --threads 1
curl localhost:8080/weather
curl localhost:8080/report & curl localhost:8080/
```

```
level=WARN msg="slow request" route="GET /weather" ms=301 php_ms=0 longest_run_ms=0 http="2 in 300ms"
level=INFO msg="cairo: blocking: request 4 kept its PHP thread busy for 110ms; other requests on the thread waited. At:
  /app/server.php:40 in {closure}()"
level=WARN msg="slow request" route="GET /report" ms=339 php_ms=339 longest_run_ms=339
level=WARN msg="heavy route: move its CPU work to offload()" route="GET /report" longest_run_ms=339
level=WARN msg="slow request" route="GET /" ms=318 php_ms=318 longest_run_ms=0
```

اقرأها هكذا:

- **`/weather` انتظر، وهذا لا بأس به.** `php_ms=0`: قضى 301 ms في curl (`http="2 in 300ms"`)، وبينما انتظر خدم الخيط طلبات أخرى. الخدمة البطيئة تبطئ هذا الطلب وحده.
- **`/report` حجز الخيط.** `longest_run_ms=339`: مقطع واحد من PHP لا انتظار فيه. أعطى كاشف الحجب سطر الشيفرة، وسمّت المسارات الثقيلة المسار.
- **`/` دفع الثمن.** يحتاج إلى ميلي ثانية واحدة، ومع ذلك استغرق 318 ms، كلها `php_ms` مع أنه لم يكن لديه PHP خاص به ليشغّله: فقد انتظر في الطابور خلف `/report` على الخيط نفسه.

علاج `/report` أن تنقل عمله إلى خيط تفريغ (offload)، وهو ما يفعله [انقل عمل وحدة المعالجة المركزية (CPU) بعيدًا عن الطلب](offload-work.md) خطوة بخطوة. عندئذٍ يخدم خيط الطلب `/` بينما يُحسب التقرير.

يكلّف كل سطر قراءتين للساعة لكل انتظار، والمسارات هي أنماطها (`/orders/{id}`)، لا مسارات الروابط التي أرسلها العميل. أبقِ `slowRequests()` و `heavyRoutes()` مفعّلتين في الإنتاج. أما `detectBlocking()` فللتطوير واختبارات الحمل: فهي تقاطع الخيط لتأخذ المكدّس.

يكتب سجل الوصول (`Middleware::accessLog()`) سطرًا لكل طلب، ومعه `request_id`، الذي يرسله `requestId()` أيضًا في `X-Request-Id`: اذكره في صفحة الخطأ، فتجد الطلب في السجل. وكلفته نحو 6 µs للطلب؛ وإذا كان وكيلك يسجّل الطلبات أصلًا، فاستغنِ عنه.

## 3. مقاييس لـ Prometheus

```sh
curl -s localhost:9100/metrics | grep -E '^cairo_(http_request_duration_seconds_count|php_)'
```

```
cairo_http_request_duration_seconds_count{method="GET",route="/",status="200"} 1
cairo_http_request_duration_seconds_count{method="GET",route="/report",status="200"} 1
cairo_http_request_duration_seconds_count{method="GET",route="/upstream",status="200"} 1
cairo_http_request_duration_seconds_count{method="GET",route="/weather",status="200"} 1
cairo_php_requests_in_flight 0
cairo_php_thread_recycles_total 0
cairo_php_thread_restarts_total 0
cairo_php_threads{pool="offload"} 4
cairo_php_threads{pool="request"} 1
cairo_php_threads_busy 0
```

مخطط تكراري واحد لكل مسار يعطي المعدل والأخطاء وزمن الاستجابة. وهذه الاستعلامات لتبدأ بها لوحة المتابعة:

```promql
sum by (route) (rate(cairo_http_request_duration_seconds_count[1m]))      # requests per second
histogram_quantile(0.99, sum by (le, route) (rate(cairo_http_request_duration_seconds_bucket[5m])))   # p99
sum(rate(cairo_http_request_duration_seconds_count{status=~"5.."}[5m]))
  / sum(rate(cairo_http_request_duration_seconds_count[5m]))              # share of errors
cairo_php_threads_busy / ignoring(pool) cairo_php_threads{pool="request"} # how busy PHP is
```

ما ينبغي إطلاق تنبيه عليه:

| الإشارة | ما تعنيه |
|---|---|
| يرتفع p99 لمسار، ويبقى `cairo_php_threads_busy` منخفضًا | المسار ينتظر شيئًا ما مدة أطول: وسجل الطلبات البطيئة يخبرك ما هو |
| يبقى `cairo_php_threads_busy` قريبًا من عدد الخيوط | وحدة المعالجة هي الحدّ، أو شيء يحجب: تجده المسارات الثقيلة وكاشف الحجب |
| يرتفع `cairo_php_thread_restarts_total` | أنهى خطأ قاتل خيطًا ([إشراف الخيوط](../supervision.md)) |
| ينمو `cairo_php_requests_in_flight` بلا توقف | الطلبات تصل أسرع مما تنتهي |

## 4. فحوص الحالة للمنسّق

```sh
curl -i localhost:9100/healthz     # 200 while the process serves: the liveness probe
curl -i localhost:9100/readyz      # 200 while it takes requests: the readiness probe
```

كلاهما يردّ من Go، فيردّان حتى حين تكون خيوط PHP كلها مشغولة. عند `SIGTERM`، يتحول `/readyz` إلى 503؛ ومع `--drain 5s` تواصل العملية الخدمة طوال 5 ثوانٍ، فيتوقف موزّع الأحمال عن الإرسال قبل أن تُغلق الاتصالات ([أطلقه](production.md#5-deploys-that-drop-nothing)).

```yaml
# Kubernetes
livenessProbe:
  httpGet: { path: /healthz, port: 9100 }
readinessProbe:
  httpGet: { path: /readyz, port: 9100 }
  periodSeconds: 2
```

تقول الفحوص إن العملية تعمل، لا إن قاعدة البيانات تعمل. ولذلك عرّف مسارًا خاصًا بك يتحقق منها.

## 5. التتبّعات في Jaeger

يجعل `tracing()` كل طلب span ويرسل spans إلى جامع (collector) عبر OTLP. يستقبلها Jaeger مباشرة:

```sh
docker run --rm -d --name jaeger -p 16686:16686 -p 4318:4318 jaegertracing/jaeger:latest
OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4318 cairo serve server.php
curl localhost:8080/weather
```

افتح `http://localhost:16686` واختر الخدمة `shop`: يحتوي تتبّع `GET /weather` على span الطلب `GET /upstream`، لأن المعالج مرّر `traceparent` إلى curl. وتحمل الاستدعاءات عبر `Cairo\Grpc\Client` التتبّع من تلقاء نفسها. والتطبيق الذي يستخدم OpenTelemetry PHP SDK لا يحتاج إلى شيء أيضًا: تندرج spans الخاصة به تحت spans الخاصة بـ Cairo.

يسجّل `sample: 1.0` كل تتبّع، وهذا مناسب للتجربة. وفي الإنتاج سجّل نسبة منها (`sample: 0.1`): فكل span مسجّل يكلّف نحو 15 µs من وحدة المعالجة، وكل span غير مسجّل نحو 7 µs. ورمز الجامع المستضاف يوضع في `OTEL_EXPORTER_OTLP_HEADERS`، لا في `server.php` أبدًا. وتعطّل الجامع يُسجَّل في السجل ولا يؤخّر أي طلب أبدًا.

## إلى أين تذهب بعد ذلك

- أصلح ما وجدته: [انقل عمل وحدة المعالجة بعيدًا عن الطلب](offload-work.md)،
  [استدعِ عدة خدمات في وقت واحد](parallel-calls.md).
- التفاصيل: [المقاييس وفحوص الحالة والتتبّع](../observability.md)،
  [سجل الطلبات البطيئة](../slow-requests.md)، [المسارات الثقيلة](../heavy-routes.md)،
  [العثور على الشيفرة التي تحجب](../blocking.md)، [Middleware](../middleware.md).
