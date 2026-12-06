# استدعاء عدة خدمات في وقت واحد

الصفحة التي تحتاج إلى ملف شخصي وقائمة طلبات وبعض التوصيات تطلبها عادةً واحدًا بعد الآخر، فيكون زمنها مجموع الأزمنة الثلاثة. ستبني هنا نقطة نهاية من هذا النوع، ثم تجعل الاستدعاءات الثلاثة تعمل في الوقت نفسه باستخدام `Cairo\async()` و `await()`، وتمنح الاستدعاء الاختياري ميزانية زمنية خاصة به، وتُبقي الصفحة تعمل عندما تفشل إحدى الخدمات.

**ما تحتاج إليه:** Cairo (يثبّته [أول تطبيق لك](first-app.md)). «الخدمات» هنا مسارات في التطبيق نفسه تنتظر عمدًا، فلا حاجة إلى شيء آخر.

## 1. ثلاث خدمات بطيئة وصفحة تستدعيها

```php
<?php // server.php
use Cairo\{App, Context};
use Cairo\Http\{Request, Response};

require __DIR__ . '/src/fetch.php';

$app = new App();
$http = $app->http(':8080');

// Stand-ins for other services: each waits as long as ?ms says.
$http->get('/fake/{what}', function (Request $req): Response {
    usleep(1000 * (int) ($req->query('ms') ?? 100));
    return Response::json(['what' => $req->param('what')]);
});

$http->get('/dashboard', function (): Response {
    $start = microtime(true);
    $profile = fetchJson('http://127.0.0.1:8080/fake/profile?ms=300');
    $orders = fetchJson('http://127.0.0.1:8080/fake/orders?ms=300');
    $recommended = fetchJson('http://127.0.0.1:8080/fake/recommended?ms=300');
    return Response::json([
        'profile' => $profile, 'orders' => $orders, 'recommended' => $recommended,
        'took_ms' => (int) ((microtime(true) - $start) * 1000),
    ]);
});

return $app;
```

استدعاءات HTTP هنا curl عادي، داخل دالة مستقلة:

```php
<?php // src/fetch.php
/** GETs a URL and decodes its JSON, or throws. */
function fetchJson(string $url, float $timeout = 5.0): array
{
    $ch = curl_init($url);
    curl_setopt_array($ch, [
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_TIMEOUT_MS => (int) ($timeout * 1000),
    ]);
    $body = curl_exec($ch);
    $status = curl_getinfo($ch, CURLINFO_RESPONSE_CODE);
    if ($body === false || $status !== 200) {
        throw new RuntimeException("GET $url failed: " . ($body === false ? curl_error($ch) : "status $status"));
    }
    return json_decode($body, true, flags: JSON_THROW_ON_ERROR);
}
```

```sh
cairo serve server.php
curl localhost:8080/dashboard        # "took_ms": 900 or a little more
```

ثلاثة استدعاءات مدة كل منها 300 ms، واحد بعد الآخر: 900 ms. كل استدعاء curl ينتظر من دون أن يحجز خيط PHP (فتعمل طلبات أخرى في أثناء ذلك)، لكن هذا الطلب نفسه ينتظر كل استدعاء بدوره.

## 2. شغّلها في الوقت نفسه

تبدأ `Cairo\async($fn)` تنفيذ `$fn` في Fiber جديد ضمن الطلب نفسه، وتُعيد `Task` فورًا. وتنتظر `await($task)` نتيجتها، وتنتظر `all([...])` عدة مهام وتحافظ على مفاتيحها:

```php
<?php // server.php
use Cairo\{App, Context};
use Cairo\Http\{Request, Response};
use function Cairo\{async, await, all};

require __DIR__ . '/src/fetch.php';

$app = new App();
$http = $app->http(':8080');

$http->get('/fake/{what}', function (Request $req): Response {
    usleep(1000 * (int) ($req->query('ms') ?? 100));
    return Response::json(['what' => $req->param('what')]);
});

$http->get('/dashboard', function (): Response {
    $start = microtime(true);
    $results = await(all([
        'profile' => async(fn () => fetchJson('http://127.0.0.1:8080/fake/profile?ms=300')),
        'orders' => async(fn () => fetchJson('http://127.0.0.1:8080/fake/orders?ms=300')),
        'recommended' => async(fn () => fetchJson('http://127.0.0.1:8080/fake/recommended?ms=300')),
    ]));
    return Response::json($results + ['took_ms' => (int) ((microtime(true) - $start) * 1000)]);
});

return $app;
```

```sh
curl localhost:8080/dashboard        # "took_ms": about 300
```

تتداخل فترات الانتظار الثلاث: تستغرق الصفحة بقدر أبطأ استدعاء فيها. ويعمل هذا بالطريقة نفسها في كل الأوضاع، ومنها الوضع المعزول والوضع الكلاسيكي، ومع كل انتظار يعترضه Cairo: استعلامات PDO (اتصال واحد لكل مهمة: خذ الاتصالات من [مجمّع](rest-api.md))، و curl، و `file_get_contents()` على رابط، والمقابس، وعميل gRPC، و `Cairo\sleep()`.

تعمل المهام على خيط PHP الخاص بالطلب، فتكلّف كل مهمة Fiber واحدًا (بضع ميكروثوانٍ)، لا خيطًا ولا عملية. ولا تشارك متغيّرات الطلب إلا عبر ما تمرّره إليها: `use` في الإغلاق (closure)، وقيمته المُعادة.

## 3. ميزانية زمنية للجزء الاختياري

التوصيات ميزة إضافية لا أكثر. إذا استغرقت أكثر من 200 ms، فينبغي أن تُعرض الصفحة من دونها. امنح هذا الاستدعاء Context له مهلته الخاصة:

```php
$http->get('/dashboard', function (Request $req, Context $ctx): Response {
    $start = microtime(true);

    $profile = async(fn () => fetchJson('http://127.0.0.1:8080/fake/profile?ms=300'));
    $orders = async(fn () => fetchJson('http://127.0.0.1:8080/fake/orders?ms=300'));
    $recommended = $ctx->withTimeout(0.2)->run(
        fn () => async(fn () => fetchJson('http://127.0.0.1:8080/fake/recommended?ms=500')),
    );

    try {
        $suggestions = await($recommended);
    } catch (Context\DeadlineExceeded) {
        $suggestions = [];                 // gave up after 200 ms
    }

    return Response::json([
        'profile' => await($profile),
        'orders' => await($orders),
        'recommended' => $suggestions,
        'took_ms' => (int) ((microtime(true) - $start) * 1000),
    ]);
});
```

تنشئ `withTimeout(0.2)` Context فرعيًا من Context الطلب ينتهي بعد 0.2 ثانية؛ وتجعله `run()` هو الحالي أثناء تنفيذ دالة الاسترجاع الخاصة بها، فترثه المهمة التي تبدأ هناك. وعندما ينتهي، يتوقف استدعاء curl الذي ينتظر تحته فورًا ويُلقي `Context\DeadlineExceeded`. أما الطلب نفسه فيواصل عمله. وتعمل `withCancel()` بالطريقة نفسها وتنتهي عندما تستدعي `cancel()`.

## 4. عندما تفشل خدمة

تنتظر `all()` كل المهام، ثم تُلقي أول استثناء ألقته إحداها، فيؤدي فشل استدعاء واحد إلى فشل الصفحة. وعندما يجوز أن يفشل جزء ما، انتظره وحده وقرّر ما تفعل:

```php
$orders = async(fn () => fetchJson('http://127.0.0.1:8080/fake/orders?ms=300'));
// ...
try {
    $orderList = await($orders);
} catch (RuntimeException $e) {
    error_log("orders: {$e->getMessage()}");     // your log, not the client's
    $orderList = null;                           // the page shows "orders unavailable"
}
```

لا تصل الأخطاء إلى العميل إلا بالطريقة التي تختارها: الاستثناء الذي يخرج من المعالج يصبح ردّ 500 عاديًا، وتُسجَّل رسالته وتتبّعه في سجل الخادم.

## 5. مهلة تشمل الطلب كله

امنح الخادم مهلة حتى لا يتجاوزها أي طلب مهما بلغ عدد المهام التي يبدؤها:

```php
use Cairo\Middleware;

$http->use(Middleware::timeout(2));
```

عند انقضاء ثانيتين تُلقي كل مهمة في الطلب ما زالت تنتظر استثناءً، ويتلقى العميل ردّ 504. وتُوقَف أيضًا المهمة التي لا تنتظر أبدًا (حلقة طويلة).

## ما بنيته وإلى أين تتجه بعد ذلك

نقطة نهاية زمنها هو زمن أبطأ استدعاء مطلوب فيها، مع جزء اختياري يتخلى عن العمل في وقته، وفشل يُبقي الصفحة تعمل بشكل منقوص بدلًا من أن يعطّلها.

- العمل الذي يحتاج إلى وحدة المعالجة المركزية (CPU) لا إلى الشبكة يُنقل إلى مكان آخر: [انقل عمل وحدة المعالجة بعيدًا عن الطلب](offload-work.md).
- مرّر القيم بين المهام فور وصولها بالقنوات و `select()`: [واجهة التزامن](../concurrency.md).
- التفاصيل: [Context والمهل](../context.md)، و[خطافات التشغيل](../runtime-hooks.md) (أي الانتظارات تتداخل).
