# انقل عمل وحدة المعالجة المركزية (CPU) بعيدًا عن الطلب

الانتظار رخيص في Cairo؛ أما الحساب فلا. الطلب الذي يغيّر حجم صورة أو يبني ملف PDF يحجز خيط PHP الخاص به طوال مدة حسابه، وفي وضع Fiber تنتظر كل الطلبات الأخرى على ذلك الخيط خلفه. ستبني خدمة صور مصغّرة، وترى Cairo يسمّي المسار الذي يستغرق في الحساب وقتًا أطول من اللازم، ثم تنقل العمل إلى خيوط التفريغ (offload) بـ `Cairo\offload()`.

**ما تحتاج إليه:** Cairo (يثبّته [تطبيقك الأول](first-app.md)) وصورة JPEG كبيرة (بضعة ميغابايت) لإرسالها. يحتوي الملف التنفيذي على `gd` الخاص بـ PHP مدمجًا.

## 1. خدمة صور مصغّرة، تعمل داخل الطلب

يتبع الرفع إعدادات `php.ini`، والقيم الافتراضية في PHP (2 MB للملف و8 MB للمحتوى) أصغر من أن تناسب الصور. أعطِ الخادم ملف `php.ini` خاصًا به:

```ini
; php.ini
upload_max_filesize = 20M
post_max_size = 25M
memory_limit = 256M
```

```php
<?php // src/Thumbnail.php
/** Makes a JPEG thumbnail of an image, $width pixels wide. */
final class Thumbnail implements Cairo\OffloadTask
{
    public function __construct(private readonly string $path, private readonly int $width)
    {
    }

    public function run(): string
    {
        $image = @imagecreatefromstring((string) file_get_contents($this->path));
        if ($image === false) {
            throw new InvalidArgumentException('not an image');
        }
        $small = imagescale($image, $this->width);
        ob_start();
        imagejpeg($small, null, 85);
        return (string) ob_get_clean();
    }
}
```

```php
<?php // server.php
use Cairo\App;
use Cairo\Http\{Request, Response};

require __DIR__ . '/src/Thumbnail.php';

$app = new App();
$app->threads(1)                 // one request thread, to see the effect
    ->heavyRoutes(0.05);         // warn about PHP that runs 50 ms without a pause

$http = $app->http(':8080');
$http->get('/ping', fn (): Response => Response::text("pong\n"));

$http->post('/thumbnails', function (Request $req): Response {
    $photo = $req->file('photo');
    if ($photo === null || !$photo->ok()) {
        return Response::json(['error' => 'send a photo field, up to 20 MB'], 422);
    }
    $width = min(1024, max(32, (int) ($req->query('width') ?? 200)));
    try {
        $jpeg = (new Thumbnail($photo->path, $width))->run();
    } catch (InvalidArgumentException) {
        return Response::json(['error' => 'not an image'], 422);
    }
    return new Response(200, ['Content-Type' => 'image/jpeg'], $jpeg);
});

return $app;
```

```sh
cairo serve server.php --php-ini php.ini
curl -s -F photo=@photo.jpg 'localhost:8080/thumbnails?width=300' -o thumb.jpg
```

أرسل الآن بضع صور مصغّرة، واطلب `/ping` في الوقت نفسه:

```sh
for i in 1 2 3 4; do curl -s -o /dev/null -F photo=@photo.jpg localhost:8080/thumbnails & done
time curl -s localhost:8080/ping
```

لا يفعل `/ping` شيئًا، ومع ذلك ينتظر الصور المصغّرة التي تسبقه: نحو 100 ms لكل منها لصورة من 12 ميغابكسل، أي ما يقارب نصف ثانية. ويوضح السجل السبب:

```
level=WARN msg="heavy route: move its CPU work to offload()" route="POST /thumbnails" longest_run_ms=122
```

يعيد Fiber خيطه حين ينتظر. أما `imagescale()` فلا تنتظر أبدًا: إنها تحسب، ويبقى الخيط لها حتى تنتهي.

## 2. فرّغه

خيوط التفريغ هي مجمّع ثانٍ من خيوط PHP، مخصص للمهام. سلّمها المهمة فينتظر Fiber الطلب النتيجة كما ينتظر استعلامًا، ويبقى خيط الطلب حرًا:

```php
<?php // server.php
use Cairo\{App, OffloadException};
use Cairo\Http\{Request, Response};
use function Cairo\offload;

require __DIR__ . '/src/Thumbnail.php';

$app = new App();
$app->threads(1)
    ->offloadThreads(2)          // threads for offload() jobs; the default is one per core
    ->heavyRoutes(0.05);

$http = $app->http(':8080');
$http->get('/ping', fn (): Response => Response::text("pong\n"));

$http->post('/thumbnails', function (Request $req): Response {
    $photo = $req->file('photo');
    if ($photo === null || !$photo->ok()) {
        return Response::json(['error' => 'send a photo field, up to 20 MB'], 422);
    }
    $width = min(1024, max(32, (int) ($req->query('width') ?? 200)));
    try {
        $jpeg = offload(new Thumbnail($photo->path, $width));
    } catch (OffloadException) {
        return Response::json(['error' => 'not an image'], 422);
    }
    return new Response(200, ['Content-Type' => 'image/jpeg'], $jpeg);
});

return $app;
```

أعد الاختبار نفسه: يردّ `/ping` في ميلي ثانية بينما تُصنع الصور المصغّرة، اثنتين في كل مرة، على خيوط التفريغ، ويختفي التحذير.

كيف تنتقل المهمة: يُسلسَل كائن `Thumbnail` مع خصائصه، ويُرسل إلى خيط التفريغ الأقل انشغالًا، ويُنفَّذ `run()` هناك؛ وتعود نتيجته مسلسلة. ولذلك:

- **المهمة كائن أو اسم، وليست إغلاقًا (closure) أبدًا.** لا يمكن للشيفرة أن تنتقل بين خيوط PHP. مرّر كائن `OffloadTask` أو اسم دالة (`offload('hash', 'sha256', $data)`) أو دالة ثابتة في صنف (`offload([Report::class, 'build'], $id)`). ويجب أن يحمّل `server.php`، الذي ينفّذه كل خيط، الصنف أو الدالة المعنية.
- **مرّر مدخلات صغيرة.** هنا تحمل المهمة مسار الملف المرفوع، لا محتواه؛ ويقرأ خيط التفريغ الملف بنفسه.
- **الاستثناء داخل المهمة** يعود بصورة `Cairo\OffloadException`، وتسمّي رسالته صنف الاستثناء الأصلي ورسالته.
- **اضبط حجم المجمّع على وحدة المعالجة.** خيوط التفريغ تحسب، وزيادة عددها على عدد الأنوية لا تؤدي إلا إلى إبطاء كل مهمة. و `offloadThreads('auto')`، وهو الافتراضي، خيط لكل نواة.

## 3. ما الذي يستحق offload()

تكلّف المهمة نحو 35 µs للإرسال والعودة، فأرسل إلى التفريغ ما يستغرق ميلي ثوانٍ: الصور وملفات PDF وجداول البيانات ومستندات JSON أو XML الكبيرة و `password_hash()` بكلفة عالية والضغط والتقارير. وأبقِ في الطلب ما هو سريع، وما ينتظر: فالاستعلام أو استدعاء HTTP يترك الخيط حرًا أصلًا، وخيط التفريغ الذي ينتظر أحدهما خيط لا يحسب شيئًا.

يخبرك `$app->heavyRoutes()` في التطوير وبيئة التجهيز (staging) بالمسارات التي تستحق النظر؛ ويسمّي `$app->detectBlocking()` الاستدعاء الذي يحجز الخيط أثناء الانتظار، وهذه مشكلة مختلفة ([استخدم امتداد C دون حجب](c-extensions.md)).

## ما بنيته، وإلى أين تذهب بعد ذلك

خدمة صور مصغّرة يعمل حسابها على وحدة المعالجة بجانب الطلبات بدلًا من أن يقف أمامها، وتحذير يجد لك المسار التالي من هذا النوع.

- نفّذ الإدخال والإخراج بالتوازي داخل طلب: [استدعِ عدة خدمات في وقت واحد](parallel-calls.md).
- التفاصيل: [كيف يعمل](../how-it-works.md) (الخطوة 4)،
  [المسارات الثقيلة](../heavy-routes.md)،
  [خادم HTTP: المحتوى والرفع](../http-server.md#request-bodies-forms-and-uploads).
