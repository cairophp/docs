# تطبيق Laravel على Cairo عبر Octane

يعمل Laravel على Cairo عبر [Laravel Octane](https://laravel.com/docs/octane) ومُشغّل `cairophp/laravel-octane`، كما يعمل على FrankenPHP أو Swoole أو RoadRunner: يقلع تطبيقك مرة واحدة لكل خيط ويخدم طلبات كثيرة. ستشغّل تطبيق Laravel جديدًا، وتجعل صفحة تستدعي خدمتين في وقت واحد بـ `Octane::concurrently()`، وتجرّب وضع Fiber، وتشغّل التطبيق دون Octane، وتشغّل عامل الطابور والمجدول على الملف التنفيذي نفسه.

**ما تحتاج إليه:** Cairo (يثبّته دليل [تطبيقك الأول](first-app.md)) و Composer. الملف التنفيذي هو أيضًا سطر أوامر PHP، ومعه امتداد `pcntl` الذي تحتاجه أوامر Octane، فلا حاجة إلى PHP آخر.

## 1. تطبيق جديد مع Octane

```sh
composer create-project laravel/laravel shop
cd shop
composer require laravel/octane cairophp/laravel-octane
```

يشغّل Octane الخادم بالملف التنفيذي `cairo` الذي يجده في `PATH` (وقد وضعه سكربت التثبيت هناك) أو في جذر المشروع؛ ويسمّي الخيار `--binary=/path/to/cairo` ملفًا آخر.

## 2. شغّله

```sh
cairo php artisan octane:start --server=cairo
```

```
   INFO  Server running on http://127.0.0.1:8000 (isolated mode).

level=INFO msg="http server listening" addr=127.0.0.1:8000 routes=1 tls=false
```

العنوان `http://127.0.0.1:8000/` هو صفحة الترحيب في Laravel. اضبط `OCTANE_SERVER=cairo` في `.env` فلا يحتاج `octane:start` إلى `--server`. ما الذي يعمل:

- يُقلع كل خيط PHP تطبيقك مرة واحدة ويخدم طلبًا واحدًا في كل مرة؛ وبين طلبين تفرّغ مستمِعات Octane الحالة التي تركها الطلب (حارس المصادقة، والطلب، والجلسة). هذا هو **الوضع المعزول**، وهو النموذج نفسه في كل خوادم Octane.
- يرسل Go الملفات الموجودة تحت `public/`، وتذهب كل المسارات الأخرى إلى Laravel.
- الخيار `--workers` هو عدد الخيوط (خيط لكل نواة افتراضيًا)، والخيار `--max-requests` (القيمة الافتراضية 500) هو عدد الطلبات التي يخدمها تطبيق مُقلَع قبل أن يُستبدل خيطه بخيط جديد.

تعمل أوامر `php artisan` بالطريقة نفسها مع الملف التنفيذي:
`cairo php artisan migrate` و `cairo php artisan tinker`.

## 3. استدعاءان في وقت واحد

الصفحة التي تسأل خدمتين واحدة بعد الأخرى تنتظر مجموع زمنيهما. أما `Octane::concurrently()` فتشغّل إغلاقاتها (closures) في وقت واحد، كلٌّ منها في Fiber من الطلب على Cairo، فتتداخل انتظاراتها:

```php
<?php // routes/web.php
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Route;
use Laravel\Octane\Facades\Octane;

Route::get('/slow', function () {
    usleep(300_000);                          // stands in for a slow service
    return ['ok' => true];
});

Route::get('/dashboard', function () {
    $start = microtime(true);
    [$a, $b] = Octane::concurrently([
        fn () => Http::get(url('/slow'))->json(),
        fn () => Http::get(url('/slow'))->json(),
    ]);
    return ['a' => $a, 'b' => $b, 'took_ms' => (int) ((microtime(true) - $start) * 1000)];
});
```

```sh
cairo php artisan octane:start --server=cairo --workers=4
curl 127.0.0.1:8000/dashboard        # "took_ms": about 300, not 600
```

على FrankenPHP و RoadRunner تشغّل `concurrently()` الإغلاقات واحدًا بعد آخر؛ وعلى Swoole يُسلسَل كل إغلاق ويُرسل إلى عامل مهام. أما على Cairo فتعمل داخل الطلب، بوصفها Fibers منه، بتطبيق الطلب نفسه وحاويته، فيستطيع الإغلاق استخدام كل ما يستطيع الطلب استخدامه. وتعمل `Cairo\async()` و `await()` داخل الطلب أيضًا.

## 4. وضع Fiber

في الوضع المعزول لا يفعل الخيط الذي ينتظر استعلامًا بطيئًا شيئًا آخر في هذه الأثناء. أما في **وضع Fiber** فيشغّل كل خيط عدة طلبات في وقت واحد (الخيار `--concurrency`، وقيمته الافتراضية 8)، وعندما ينتظر أحدها تعمل الأخرى. ولا يزال الخيط يُقلع تطبيقك مرة واحدة. ويعمل كل طلب في عالم خاص به على ذلك التطبيق: يبدأ بالتطبيق كما تركه الإقلاع، كما في PHP-FPM، ويزول ما فعله بالتطبيق عندما ينتهي، فلا شيء يحتاج إلى إعادة ضبط بين طلبين. ليس في `octane:start` الخاص بـ Octane خيار لذلك، لذا يشغّل أمر المُشغّل نفسه الخادم:

```sh
cairo php artisan octane:cairo --mode=fibers --workers=4 --concurrency=16
```

مع خيط واحد (`--workers=1`)، يستغرق 16 طلبًا إلى `/slow` في وقت واحد نصف ثانية بدلًا من خمس.

يؤتي ثماره عندما تنتظر الطلبات في أغلبها: ففي صفحة فيها استعلامان واستدعاءان إلى خدمة أخرى مدة كل منهما 200 ms، خدمت 4 خيوط، يشغّل كل منها 16 طلبًا معًا، 151 طلبًا في الثانية، بينما خدم 40 عاملًا معزولًا 95 طلبًا، وبذاكرة 168 MB بدلًا من 267 MB. وعندما تكون الطلبات حسابية في أغلبها، فلا يكسب شيئًا. ويأخذ الطلب اتصاله بقاعدة البيانات من مجمّع اتصالات خيطه، لذا فإن `--workers` مضروبًا في `--concurrency` هو أكبر عدد من الاتصالات يفتحها الخادم إلى قاعدة بياناتك.

ما يختلف عن الوضع المعزول:

- قد يستغرق الطلب `max_execution_time` من `config/octane.php` (30 ثانية). وبعدها يتلقى عميله `504` ويتوقف ذلك الطلب، وتواصل الطلبات المجاورة له عملها.
- ما تملكه PHP مرة واحدة لكل خيط تتشاركه طلباته: المتغيّر `static` داخل دالة، والمتغيّر العام، والمنطقة الزمنية، وأي `ini_set()`. شغّل مجموعة اختباراتك على الخادم مع `--detect-leaks` أولًا: فهو يسجّل ما تركه طلب للطلبات الأخرى.
- الشيفرة التي تضمّن ملفًا داخل طلب وتتذكر ذلك في خاصية ثابتة ستضمّنه من جديد في الطلب التالي، الذي يبدأ عالمه دون تلك الذاكرة: فاحمِ مثل هذا الملف بـ `require_once` أو `function_exists()`.
- المخرجات التي يطبعها الطلب بـ `echo` بدلًا من إعادة رد تذهب إلى مخرجات الخادم، لا إلى عميله.

هذا هو المُشغّل من الإصدار 0.4 فصاعدًا، مع Cairo 0.12.1. يخدم وضع Fiber الحزمةُ [cairophp/laravel](https://github.com/cairophp/laravel) التي يثبّتها المُشغّل؛ وفي [README](https://github.com/cairophp/octane) الخاص بالمُشغّل القياسات وطريقة اختيار `--concurrency`.

## 5. دون Octane

التطبيق الذي لا يستخدم شيئًا من واجهة Octane البرمجية يمكنه الاستغناء عن Octane. تخدمه `cairophp/laravel` وحدها بالطريقة نفسها التي يخدمه بها وضع Fiber، مع `server.php` خاص بك تضيف إليه المسارات والخوادم:

```sh
composer require cairophp/laravel
cairo php artisan cairo:install     # writes server.php and config/cairo.php
cairo php artisan cairo:serve
```

```
   INFO  Server running on http://127.0.0.1:8000 (one app for each thread, a new world for each request).
```

يقبل `cairo:serve` الخيارات `--threads` و `--in-flight` (الطلبات التي يشغّلها الخيط في وقت واحد) و `--timeout` و `--watch` وغيرها؛ ومعه `cairo:reload` و `cairo:stop` و `cairo:status`. ويمكن لحاوية أن تشغّل `cairo serve server.php` مباشرة، دون artisan بينهما. وتظل الحزم التي تتابع الطلبات عبر أحداث Octane (مثل Laravel Telescope) تعمل: فبيئة التشغيل تطلق هذه الأحداث. تجد في [README](https://github.com/cairophp/laravel) الخاص بها الإعدادات ومجمّعات الاتصالات وما يبقى مشتركًا بين الطلبات.

## 6. إعادة التحميل والطوابير والمجدول

```sh
cairo php artisan octane:start --server=cairo --watch     # development: reload on change
cairo php artisan octane:reload --server=cairo            # after a deploy
```

يراقب Cairo الملفات بنفسه (دون Node ودون chokidar)، ويستبدل كل خيط بخيط أقلع التطبيق من جديد؛ ولا يفشل أي طلب. يعيد تغيير `.env` تشغيل الخادم في مكانه عند استخدام `--watch`؛ وبعد عملية نشر تغيّر `.env`، أعد تشغيله.

عمّال الطوابير والمجدول أوامر:

```sh
cairo php artisan queue:work
cairo php artisan schedule:work
```

يتوقفان بشكل سليم عند `SIGTERM`، بعد أن ينهيا المهمة الجارية. وفي Docker تشغّل الصورة الرسمية التطبيق نفسه خادمًا أو عاملًا بحسب أمرها؛ انظر [Docker: Laravel في الصورة](../docker.md#laravel-in-the-image).

## ما ليس متوفرًا بعد

- HTTPS في خادم Octane: أنهِ TLS في وكيل أمامه، أو شغّل التطبيق من `server.php` خاص بك مع `$http->fallback($kernel)` و TLS هناك ([أطر العمل](../frameworks.md)).

## إلى أين تذهب بعد ذلك

- انشره: [Docker](../docker.md#laravel-in-the-image)، [أطلقه](production.md).
- التفاصيل: [cairophp/octane](https://github.com/cairophp/octane)،
  و [cairophp/laravel](https://github.com/cairophp/laravel)،
  و [أطر العمل](../frameworks.md)، و [الوضع المعزول](../isolated-mode.md)،
  و [الخصائص الثابتة المحلية للطلب](../request-local.md#laravel).
