# تطبيقك الأول: واجهة JSON في عشر دقائق

ستثبّت Cairo، وتكتب ملف `server.php` فيه ثلاثة مسارات، وترى الفكرة التي تميّز Cairo: خمسون طلبًا ينتظر كل منها ثانية واحدة تنتهي كلها في ثانية واحدة، على خيط PHP واحد. بعد ذلك تجعل الخادم يعيد التحميل أثناء تعديلك للشيفرة، وتمنح كل طلب مهلة.

**ما تحتاج إليه:** جهاز Linux (amd64 أو arm64)، أو Docker على macOS و Windows، وأداة `curl`. لا حاجة إلى PHP ولا إلى خادم ويب: فـ Cairo يضم الاثنين.

## 1. ثبّت الملف التنفيذي

```sh
curl -fsSL https://raw.githubusercontent.com/cairophp/cairo/main/install.sh | bash
cairo version
```

ينزّل السكربت الإصدار المناسب لجهازك، ويتحقق منه مقابل المجاميع الاختبارية الخاصة بالإصدار، ثم يضع `cairo` في `/usr/local/bin`. يحتوي الملف التنفيذي على PHP 8.6 مع opcache والامتدادات الشائعة (يسردها الأمر `cairo php -m`). لاستخدام إصدار آخر من PHP، شغّل السكربت مع `CAIRO_PHP=8.4`؛ وانظر [التثبيت](../install.md) لمعرفة كل الخيارات.

على macOS أو Windows، شغّل كل أمر `cairo` في هذا الدليل داخل الصورة الرسمية بدلًا من ذلك، من مجلد تطبيقك:

```sh
docker run --rm -it -p 8080:8080 -v "$PWD":/app ghcr.io/cairophp/cairo:0.13 serve server.php
```

## 2. خادم في ملف واحد

أنشئ مجلدًا للتطبيق واكتب فيه الملف `server.php`:

```php
<?php // server.php
use Cairo\App;
use Cairo\Http\{Request, Response};

$app = new App();

$http = $app->http(':8080');
$http->get('/', fn (): Response => Response::text("Hello from Cairo\n"));
$http->get('/hello/{name}', fn (Request $req): Response => Response::json([
    'hello' => $req->param('name'),
]));

return $app;
```

شغّله:

```sh
cairo serve server.php
```

```
level=INFO msg="php threads started" request_threads=4 offload_threads=4
level=INFO msg="http server listening" addr=0.0.0.0:8080 routes=2 tls=false
```

ثم اطلب منه الرد من نافذة طرفية أخرى:

```sh
curl localhost:8080/
curl localhost:8080/hello/Ada       # {"hello":"Ada"}
```

ما الذي حدث: شغّل `cairo serve` الملف `server.php` مرة واحدة ليعرف ما أعلنتَ عنه. لم تخدم `http()` و `get()` أي شيء بنفسيهما؛ بل وصفتا خادمًا، وتولّى Go بناءه: المستمِع على المنفذ 8080 وموجّه فيه مساران. بعد ذلك بدأ Go خيوط PHP (خيطًا لكل نواة في وحدة المعالجة المركزية (CPU))، وشغّل كل خيط منها `server.php` مرة أخرى ليحصل على نسخته الخاصة من معالجاتك. يذهب كل طلب إلى أحد هذه الخيوط وتُنفَّذ فيه الإغلاقات (closures) التي كتبتها.

أي مسار رابط لا يطابق أيًّا من المسارات يحصل على 404 من Go، ولا يراه PHP أبدًا.

## 3. اقرأ طلبًا وأجب بحالة

أضف مسارًا يستقبل JSON. تفكّ `$req->json()` ترميز المحتوى وترمي `JsonException` إذا لم يكن JSON، وتحوّل أنت ذلك إلى 400؛ وأي استثناء تتركه دون التقاط يصير 500، ويذهب تتبّعه إلى السجل ولا يصل إلى العميل أبدًا.

```php
<?php // server.php
use Cairo\App;
use Cairo\Http\{Request, Response};

$app = new App();

$http = $app->http(':8080');
$http->get('/', fn (): Response => Response::text("Hello from Cairo\n"));
$http->get('/hello/{name}', fn (Request $req): Response => Response::json([
    'hello' => $req->param('name'),
]));

$http->post('/greetings', function (Request $req): Response {
    try {
        $input = $req->json();
    } catch (JsonException) {
        return Response::json(['error' => 'the body is not JSON'], 400);
    }
    $name = trim((string) ($input['name'] ?? ''));
    if ($name === '' || strlen($name) > 50) {
        return Response::json(['error' => 'name: 1 to 50 characters'], 422);
    }
    return Response::json(['greeting' => "Hello, $name!"], 201);
});

return $app;
```

أوقف الخادم بالضغط على Ctrl+C وشغّله من جديد، ثم جرّب:

```sh
curl -i localhost:8080/greetings -d '{"name":"Ada"}'      # 201 {"greeting":"Hello, Ada!"}
curl -i localhost:8080/greetings -d 'not json'            # 400
curl -i localhost:8080/greetings -d '{"name":""}'         # 422
```

لدى `Request` أيضًا الدوال `query()` و `header()` و `form()` و `file()` و `body()`، ولدى `Response` الدوال `text()` و `html()` و `json()` ومُنشئ يقبل أي حالة وأي ترويسات: `new Response(204)`، أو
`new Response(302, ['Location' => '/'])`.

## 4. خيط واحد، وخمسون طلبًا تنتظر

هذا هو الغرض الذي صُنع Cairo من أجله. أضف مسارًا ينتظر ثانية واحدة، كما ينتظر الطلب قاعدة بيانات أو خدمة أخرى، وامنح الخادم خيط PHP واحدًا فقط لترى ما يحدث:

```php
<?php // server.php
use Cairo\App;
use Cairo\Http\{Request, Response};

$app = new App();
$app->threads(1);                        // one PHP thread, to see the effect

$http = $app->http(':8080');
$http->get('/', fn (): Response => Response::text("Hello from Cairo\n"));
$http->get('/hello/{name}', fn (Request $req): Response => Response::json([
    'hello' => $req->param('name'),
]));

$http->post('/greetings', function (Request $req): Response {
    try {
        $input = $req->json();
    } catch (JsonException) {
        return Response::json(['error' => 'the body is not JSON'], 400);
    }
    $name = trim((string) ($input['name'] ?? ''));
    if ($name === '' || strlen($name) > 50) {
        return Response::json(['error' => 'name: 1 to 50 characters'], 422);
    }
    return Response::json(['greeting' => "Hello, $name!"], 201);
});

$http->get('/slow', function (): Response {
    sleep(1);                            // PHP's own sleep()
    return Response::json(['waited' => 1]);
});

return $app;
```

أعد التشغيل، وأرسل خمسين طلبًا دفعة واحدة:

```sh
time (seq 50 | xargs -P 50 -I{} curl -s -o /dev/null localhost:8080/slow)
```

```
real    0m1.03s
```

في PHP-FPM، يستغرق خمسون طلبًا ينام كل منها ثانية واحدة على عامل واحد خمسين ثانية. أما هنا فيعمل كل طلب في Fiber من PHP خاص به، ولا توقف `sleep()` إلا Fiber هذا الطلب: ويشغّل الخيط الطلب التالي في هذه الأثناء. وينطبق الأمر نفسه على الانتظارات الحقيقية في شيفرتك: استعلامات PDO على MySQL و PostgreSQL، و curl، والمقابس، و `file_get_contents('https://...')`، وعملاء `Cairo\`. أنت تكتب PHP عاديًا يحجب، وتتداخل الانتظارات.

وهذه أيضًا هي القاعدة التي يطلب منك هذا الوضع الالتزام بها: **الطلبات على الخيط الواحد تعمل جنبًا إلى جنب، لذا أبقِ حالة الطلب في الطلب نفسه**، في المتغيّرات المحلية و `Request` و `Context`، ولا تحفظها أبدًا في خاصية ثابتة أو في متغيّر عام. يتناول دليل [أي وضع يحتاجه تطبيقي؟](choose-a-mode.md) التطبيقات التي لا تستطيع الالتزام بها.

احذف السطر `threads(1)` عندما تنتهي: بشكل افتراضي يبدأ Cairo خيط PHP واحدًا لكل نواة CPU.

## 5. أعد التحميل أثناء التعديل

إعادة التشغيل يدويًا تصبح مملّة. شغّل الخادم مع `--watch`:

```sh
cairo serve server.php --watch
```

غيّر نص المسار `/`، واحفظ، ثم اطلبه من جديد: ستجد الرد الجديد، ولم يُعَد تشغيل أي شيء. يراقب Cairo ملفات PHP تحت مجلد ملف الخادم كل 250 ms، ويستبدل خيوط PHP لديه بخيوط جديدة عندما يتغيّر أحدها؛ ويُنهي الطلب الجاري عمله بالشيفرة القديمة. أما تغيير الإعلان نفسه (مسار جديد) فيجعله يعيد التشغيل في مكانه. تجد التفاصيل في [إعادة تحميل الشيفرة](../reload.md)، بما فيها الإشارة المستخدمة في عمليات النشر في الإنتاج.

## 6. مهلة لكل طلب

الطلب العالق ينبغي أن ينتهي. يعمل Middleware في Go قبل PHP، وتمنح `Middleware::timeout()` كل طلب مهلة:

```php
<?php // server.php
use Cairo\App;
use Cairo\Http\{Request, Response};
use Cairo\Middleware;

$app = new App();

$http = $app->http(':8080');
$http->use(Middleware::timeout(2));     // seconds; past it the client gets 504

$http->get('/', fn (): Response => Response::text("Hello from Cairo\n"));
$http->get('/hello/{name}', fn (Request $req): Response => Response::json([
    'hello' => $req->param('name'),
]));

$http->post('/greetings', function (Request $req): Response {
    try {
        $input = $req->json();
    } catch (JsonException) {
        return Response::json(['error' => 'the body is not JSON'], 400);
    }
    $name = trim((string) ($input['name'] ?? ''));
    if ($name === '' || strlen($name) > 50) {
        return Response::json(['error' => 'name: 1 to 50 characters'], 422);
    }
    return Response::json(['greeting' => "Hello, $name!"], 201);
});

$http->get('/slow', function (): Response {
    sleep(1);
    return Response::json(['waited' => 1]);
});

$http->get('/stuck', function (): Response {
    while (true) {
    }
});

return $app;
```

```sh
curl -i localhost:8080/stuck      # 504 Gateway Timeout, after 2 seconds
curl localhost:8080/slow          # still fine: 1 second is within the deadline
```

توقف المهلة الطلب الذي ينتظر، وكذلك الطلب الذي لا ينتظر أبدًا، مثل الحلقة السابقة: يقاطع Cairo خيط PHP، ولا يتوقف سوى ذلك الطلب. أما بقية الطلبات على الخيط فتواصل عملها.

## ما بنيته، وإلى أين تذهب بعد ذلك

واجهة JSON تتحقق من مدخلاتها، وتحتفظ بطلبات كثيرة منتظرة على خيط واحد، وتعيد التحميل أثناء تعديلك، وتوقف الطلبات التي تطول أكثر من اللازم. كل ذلك في ملف واحد وملف تنفيذي واحد.

- ضع قاعدة بيانات خلفها: [واجهة REST على PostgreSQL](rest-api.md).
- تحقّق من أن شيفرتك تناسب وضع Fiber، أو اختر وضعًا آخر:
  [أي وضع يحتاجه تطبيقي؟](choose-a-mode.md)
- نفّذ عمل الطلب بالتوازي:
  [استدعاء عدة خدمات معًا](parallel-calls.md).
- كل ما يستطيع الخادم أن يعلن عنه: [خادم HTTP](../http-server.md)،
  و [Middleware](../middleware.md)، و [واجهة PHP البرمجية](../api.md).
