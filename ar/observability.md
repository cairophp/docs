# المقاييس وفحوص الحالة والتتبّع

ما تُبلغه عملية Cairo عن نفسها للأجهزة المحيطة بها: أرقام يجمعها Prometheus، وفحوص لمنسّق الحاويات أو لموازن الأحمال، وتتبّعات OpenTelemetry. كل منها سطر واحد في `server.php`، وتتولى Go العمل، ولا يعمل شيء منها ما لم تعلنه:

```php
$app->tracing(service: 'orders');                              // traces, sent with OTLP

$http = $app->http(':8080');                                   // the app
$http->get('/orders/{id}', [OrderController::class, 'show']);

$app->http('127.0.0.1:9100')->metrics()->health();             // for the monitoring only
```

يجيب [سجل الطلبات البطيئة](slow-requests.md) و[المسارات الثقيلة](heavy-routes.md) و[كاشف الحجب](blocking.md) عن سؤال مختلف: أين ذهب زمن طلب واحد، في السجل.

## المقاييس

تقدّم `$http->metrics()` مقاييس العملية كلها عند `GET /metrics` على ذلك الخادم، بصيغة Prometheus النصية، وتفعّل جمعها. وتضعها `metrics('/internal/metrics')` في مكان آخر.

| المقاييس | ما هي |
|---|---|
| `cairo_http_request_duration_seconds` | مخطط تكراري (histogram) لكل طلب HTTP، بحسب `method` و `route` و `status`. وقيمة `_count` فيه هي عدد الطلبات، فيعطي مقياس واحد المعدل والأخطاء وزمن الاستجابة لكل مسار |
| `cairo_grpc_call_duration_seconds` | الشيء نفسه لاستدعاءات gRPC التي تخدمها العملية، بحسب `method` (`helloworld.Greeter/SayHello`) و `code` (`OK` و `NotFound`: واحد من رموز gRPC السبعة عشر، و `Unknown` لاستدعاء انتهى برقم آخر) |
| `cairo_php_threads{pool="request"}`, `{pool="offload"}` | خيوط PHP |
| `cairo_php_threads_busy` | خيوط الطلبات التي تشغّل PHP في هذه اللحظة. اقترابه من `cairo_php_threads` لمدة طويلة يعني أن وحدة المعالجة المركزية (CPU) هي الحدّ، أو أن شيئًا [يحجب](blocking.md) |
| `cairo_php_requests_in_flight` | الطلبات التي تحملها خيوط PHP أو تنتظرها: ومع Fibers يكون معظمها منتظرًا للإدخال والإخراج |
| `cairo_php_thread_restarts_total` | الخيوط التي بدأت من جديد بعد خطأ قاتل ([الإشراف](supervision.md)) |
| `cairo_php_thread_recycles_total` | الخيوط التي استُبدلت عند `maxRequests()` أو `maxMemory()` |
| `go_*`, `process_*` | بيئة تشغيل Go والعملية: الذاكرة وثواني CPU والملفات المفتوحة و goroutines |

```promql
sum by (route) (rate(cairo_http_request_duration_seconds_count[1m]))                 # requests per second, by route
histogram_quantile(0.95, sum by (le, route) (rate(cairo_http_request_duration_seconds_bucket[5m])))   # p95, by route
sum(rate(cairo_http_request_duration_seconds_count{status=~"5.."}[5m]))
  / sum(rate(cairo_http_request_duration_seconds_count[5m]))                         # share of errors
cairo_php_threads_busy / ignoring(pool) cairo_php_threads{pool="request"}            # how busy PHP is
```

`route` هو المسار كما أعلنه `server.php` (`/orders/{id}`)، لا مسار الرابط في الطلب. والطلب الذي لم يطابق أي مسار قيمة `route` فيه فارغة. أما التطبيق الذي يُخدَم عبر `fallback()`، كما هو الحال مع [إطار عمل](frameworks.md)، فله مسار واحد هو `/`: لا يعرف Cairo مسارات إطار العمل.

لا تأتي التسميات أبدًا مما يملك العميل حرية اختياره. فالطريقة التي ليست من طرق HTTP تُحسب `other`، واستدعاء gRPC لطريقة لا توجد في أي خدمة معلنة لا يُحسب (ولا تُحسب خدمتا الفحص والانعكاس المدمجتان). وتمتد الفئات (buckets) من 1 ms إلى 10 s.

تصف الأرقام العملية كلها، على أي خادم توجد نقطة النهاية، وهي تقول الكثير عن التطبيق: مساراته وحركته وأخطاءه. ضع نقطة النهاية على خادم خاص بها لا يصل إليه إلا نظام المراقبة لديك، على `127.0.0.1` أو عنوان خاص، كما في المثال أعلاه. ولا تُحسب نقطة النهاية، مثل الفحوص أدناه، في المقاييس ولا تُتتبَّع.

```yaml
# prometheus.yml
scrape_configs:
  - job_name: cairo
    static_configs:
      - targets: ['10.0.0.5:9100']
```

## فحصا الحياة والجاهزية

تجيب `$http->health()` عن فحصين على ذلك الخادم من دون تشغيل PHP، فيجيبان حتى عندما تكون كل خيوط PHP مشغولة:

- `GET /healthz` يردّ 200 ما دامت العملية تخدم. استخدمه فحصًا للحياة.
- `GET /readyz` يردّ 200 حالما تقبل خيوط PHP الطلبات، ويردّ 503 منذ اللحظة التي يُطلب فيها من العملية أن تتوقف. استخدمه فحصًا للجاهزية.

تسمّيهما `health('/live', '/ready')` باسمين مختلفين. ويمكن وضعهما على الخادم الذي عليه المقاييس، وعلى منفذ الخدمة أيضًا، عندما يفحص موازن الأحمال هناك.

لا يفتح خادم Cairo منافذه إلا بعد أن يعمل `server.php` على كل خيوط PHP، وهي المرحلة التي يُقلع فيها إطار العمل، فالعملية التي تقبل الاتصالات جاهزة. والطرف الآخر هو الذي يحتاج إلى عناية. يواصل موازن الأحمال إرسال الطلبات إلى عملية لحظة بعد أن يُطلب منها التوقف. ويغطي `--drain` تلك اللحظة:

```sh
cairo serve server.php --drain 5s
```

عند SIGTERM أو SIGINT يردّ فحص الجاهزية بـ 503 فورًا ويواصل Cairo الخدمة كما كان لمدة 5 ثوانٍ. ثم يتوقف عن قبول الاتصالات وينهي الطلبات الجارية ([إيقاف الخادم](supervision.md))، طوال `--grace` على الأكثر. وتُنهي إشارة ثانية الانتظار. ومن دون `--drain`، وهو الافتراضي، يتوقف عن القبول فورًا.

```yaml
# Kubernetes
livenessProbe:
  httpGet: { path: /healthz, port: 9100 }
readinessProbe:
  httpGet: { path: /readyz, port: 9100 }
  periodSeconds: 2
terminationGracePeriodSeconds: 40   # more than --drain plus --grace
```

في [الصورة الرسمية](docker.md) التي فيها `wget` من BusyBox:

```dockerfile
HEALTHCHECK CMD wget -qO /dev/null http://127.0.0.1:9100/healthz || exit 1
```

تقول الفحوص إن العملية تعمل وتقبل الطلبات، لا إن قاعدة بيانات التطبيق يمكن الوصول إليها. ولفحص يسأل PHP، عرّف مسارًا خاصًا بك واجعله يتحقق مما تحتاج إليه.

## التتبّع

تجعل `$app->tracing()` كل طلب HTTP وكل استدعاء gRPC span، وترسل spans على دفعات إلى جامع (collector) بـ OTLP عبر HTTP. إنه OpenTelemetry Go SDK، يُعدّه Cairo.

```php
$app->tracing(service: 'orders', endpoint: 'http://otel-collector:4318', sample: 0.1);
```

يمكن ترك كل وسيط، وعندئذ تحسم المتغيّرات القياسية في البيئة الأمر:

| الوسيط | المتغيّر | عند غيابهما معًا |
|---|---|---|
| `service` | `OTEL_SERVICE_NAME` | `cairo` |
| `endpoint` | `OTEL_EXPORTER_OTLP_ENDPOINT` | `https://localhost:4318` |
| `sample`، نسبة التتبّعات التي تُسجَّل | `OTEL_TRACES_SAMPLER` و `OTEL_TRACES_SAMPLER_ARG` | كل تتبّع |

نقطة النهاية هي العنوان الأساسي للجامع، ويُضاف إليه `/v1/traces`. ويقرأ المُصدِّر أيضًا `OTEL_EXPORTER_OTLP_HEADERS` و `OTEL_EXPORTER_OTLP_TIMEOUT` و `OTEL_EXPORTER_OTLP_CERTIFICATE` وإعدادات الدفعات `OTEL_BSP_*`، وتضيف `OTEL_RESOURCE_ATTRIBUTES` سمات إلى كل span. ومكان رمز الجامع المستضاف هو `OTEL_EXPORTER_OTLP_HEADERS` لا `server.php`. والجامع الذي لا يمكن الوصول إليه يُسجَّل كتحذير ولا يؤخّر طلبًا أبدًا: تنتظر spans في طابور محدود وتُسقَط عندما يمتلئ.

يُسمّى كل span باسم مساره، `GET /orders/{id}`، أو باسم طريقة gRPC، `helloworld.Greeter/SayHello`، وله السمات التي تحددها اتفاقيات OpenTelemetry: في HTTP الطريقة والمسار والمسار في الرابط والحالة والبروتوكول وعنوان العميل ووكيل المستخدم. ويُقتطع مسار الرابط ووكيل المستخدم عند 2048 بايت (يغيّر `OTEL_SPAN_ATTRIBUTE_VALUE_LENGTH_LIMIT` ذلك)، وتُستبعد سلسلة الاستعلام، وكذلك ترويسة `Host`. والرد 500 أو أكثر يعلّم span بالفشل، وكذلك حالة gRPC التي يكون الخادم هو المسؤول عنها (`INTERNAL` و `UNAVAILABLE` و `DEADLINE_EXCEEDED` وما شابهها)، لا التي يكون المتصل مسؤولًا عنها (`NOT_FOUND` و `INVALID_ARGUMENT`).

### التتبّعات عبر الخدمات

الطلب الذي يصل بترويسة W3C `traceparent` يواصل ذلك التتبّع: يكون span الخاص به ابنًا لـ span المتصل. ومن دون الترويسة يبدأ تتبّع جديد.

من PHP يستمر التتبّع هكذا:

- الاستدعاءات عبر `Cairo\Grpc\Client` هي spans تحت الطلب الذي يجريها، وتحمل التتبّع إلى الخدمة التي تستدعيها. لا شيء عليك فعله.
- أما الاستدعاءات التي ينفّذها PHP بنفسه، بـ curl أو بعميل HTTP، فمرّر span في ترويسة:

  ```php
  $http->get('/orders/{id}', function (Request $req, Context $ctx): Response {
      $curl = curl_init('http://stock/items/' . $req->param('id'));
      curl_setopt($curl, CURLOPT_HTTPHEADER, ['traceparent: ' . $ctx->value('traceparent')]);
      // ...
  });
  ```

  `$ctx->value('traceparent')` هو span الطلب، في معالجات HTTP و gRPC على السواء، وهو `null` عندما يكون التتبّع معطّلًا.
- التطبيق الذي فيه OpenTelemetry PHP SDK لا يحتاج إلى شيء: ترويسة `traceparent` للطلب الذي يراه هي span الخاص بـ Cairo، فتتدلى تحته spans التي ينشئها SDK (الاستعلامات واستدعاءات ذاكرة التخزين المؤقت وما يخص إطار العمل نفسه).

ليس للمتصل أن يقرر هل يُسجَّل التتبّع، لأن العميل يستطيع إرسال أي `traceparent`. ومع `sample` يُسجَّل التتبّع الوارد بقرعة يجريها الخادم، بتلك النسبة، أيًّا كان معرّفه وعلامة أخذ العينة فيه، ويُسجَّل التتبّع الذي يبدأ هنا بحسب معرّف التتبّع، كما تأخذ OpenTelemetry العينات. ومن دون `sample` يُسجَّل كل تتبّع. أما spans التي ينشئها span مسجَّل في العملية (استدعاءات gRPC التي ينفّذها PHP) فتتبعه.

خلف متصلين موثوق بهم (شبكة خدمات أو خوادم من خوادمك) ويجب أن يقرروا في التتبّع كله، اترك `sample` واضبط `OTEL_TRACES_SAMPLER`، مثلًا على `parentbased_traceidratio` مع `OTEL_TRACES_SAMPLER_ARG=0.1`: فأدوات أخذ العينات `parentbased_*` تتبع علامة المتصل.

ترويسة W3C `Baggage` لا تُقبل: فما يضعه العميل فيها كان سيُمرَّر، على أنه من هذه الخدمة نفسها، إلى الخدمات التي يستدعيها PHP.

## كلفته

لا شيء عندما لا يُعلَن: عندئذ لا تُغلَّف المعالجات إطلاقًا. وعند الإعلان، يكون العمل لكل طلب، في Go، ولا يمس خيط PHP.

قيس على جهاز سحابي بـ 4 نوى والحمل على الجهاز نفسه، بوصفه زمن CPU لعملية Cairo لكل طلب (مسار `Hello`، وردّ JSON من 20 صفًا):

| المُعلَن | `Hello` | JSON من 20 صفًا |
|---|---|---|
| لا شيء | 52.7 µs | 65.5 µs |
| `metrics()` | 53.3 µs | 64.7 µs |
| `tracing(sample: 0.1)` | 60.3 µs | 74.9 µs |
| `tracing()`، مع تسجيل كل تتبّع | 68.0 µs | 82.7 µs |
| `metrics()` و `tracing()` | 70.5 µs | 85.3 µs |

لا تكلّف المقاييس شيئًا يمكن قياسه: ملاحظة واحدة في المخطط التكراري لكل طلب. ويكلّف كل span مسجَّل نحو 15 µs، معظمها في OpenTelemetry SDK الذي يحفظ span ويرسله. أما الطلب الذي لا يُسجَّل فيكلّف مع ذلك من 6 إلى 8 µs: فهو يحصل على معرّفات span، ويُسلَّم PHP إياها، لتعلم الخدمات التي يستدعيها أن التتبّع لم تؤخذ عينته. وعلى خادم مشغول، اضبط `sample`.

يحتوي `examples/observability` في مستودع Cairo على الثلاثة جميعًا، مع استدعاء gRPC من PHP في تتبّع واحد.
