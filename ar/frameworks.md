# أطر العمل: PSR-15 و Symfony و Laravel

تقبل معالجات المسارات و `$http->fallback()` أيضًا كائنات أطر العمل:

```php
$http->fallback($psr15Handler);   // Psr\Http\Server\RequestHandlerInterface (Slim, Mezzio, ...)
$http->fallback($symfonyKernel);  // Symfony\Component\HttpKernel\HttpKernelInterface
$http->fallback($laravel->make(Illuminate\Contracts\Http\Kernel::class));
$http->post('/webhooks/{source}', new WebhookHandler());   // PSR-15 on one route
```

يستقبل `fallback()` كل طلب لا يطابقه أي مسار ولا مسار ثابت، أيًّا كانت طريقته. تحصل معالجات PSR-15 على طلب PSR-7 يُبنى بمكتبة nyholm/psr7 أو guzzlehttp/psr7، أيهما كانت مثبّتة. ويحمل هذا الطلب الترويسات والاستعلام وملفات تعريف الارتباط والنموذج بعد تحليله والملفات المرفوعة ومعاملات المسار على هيئة سمات. أما نوى Symfony و Laravel فتحصل على طلب HttpFoundation، ويعمل `terminate()` بعد إرسال الرد، ويجوز له استخدام قاعدة البيانات كما يفعل المعالج. تُرسل الردود المتدفقة (`StreamedResponse` و `response()->stream()` و `eventStream()` في Laravel) أثناء كتابة دالة الاسترجاع الخاصة بها لها، وتُرسل ردود الملفات على قطع، أو يرسلها Go عندما يثق التطبيق بالترويسة `X-Sendfile`: انظر [الردود المتدفقة](streaming.md). وكائن `Cairo\Context` الخاص بالطلب هو السمة `cairo.context`. ويجري `Cairo\Http\Adapter` التحويلات يدويًا: `psr15()` و `symfony()` و `toPsr7()` و `fromPsr7()` و `toSymfony()` و `fromSymfony()`.

تحفظ أغلب تطبيقات أطر العمل حالة الطلب في الخدمات والمتغيرات العامة، لذلك شغّلها مع `->concurrency('isolated')` إلى أن يثبت أنها آمنة مع Fiber. انظر `examples/frameworks`. وتجد تطبيقات PSR-15 كائنات PSR-7 الخاصة بها بنفسها: يبني Cairo الطلب بمكتبة nyholm/psr7 أو guzzlehttp/psr7 أو php-http/discovery أو laminas-diactoros (لـ Mezzio) أو slim/psr7، أيها كانت مثبّتة. أما التطبيقات التي اختُبرت وكيف اختُبرت ففي [التوافق](compatibility.md).

## Symfony عبر المتحكم الأمامي

لا يحتاج تطبيق Symfony إلى `server.php`. ثبّت حزمة وقت التشغيل، كما تفعل مع `runtime/frankenphp-symfony` في FrankenPHP:

```sh
composer require cairophp/symfony-runtime
```

سمِّ صنف وقت التشغيل فيها في `composer.json` (ثم نفّذ `composer dump-autoload`)، أو في `APP_RUNTIME` ضمن متغيّرات البيئة:

```json
"extra": {
    "runtime": {
        "class": "Cairo\\Symfony\\Runtime"
    }
}
```

ثم قدّم المتحكم الأمامي الخاص بالتطبيق:

```sh
cairo serve public/index.php
```

يسلّم الملف `public/index.php` في Symfony التطبيق إلى مكوّن Runtime (`vendor/autoload_runtime.php`)، الذي ينشئ صنف وقت التشغيل الذي أُعطيه. وتحت `cairo serve` يبني `Cairo\Symfony\Runtime` خادم HTTP للنواة، ويجعل `public/` [جذر المستندات](#the-document-root)، ويخدمها على كل خيط PHP؛ أما في أي مكان آخر (`bin/console` و PHP-FPM والاختبارات) فهو وقت التشغيل الأصلي في Symfony، فلا يتغير شيء آخر. تُقرأ ملفات `.env` كما يقرؤها Symfony. والحزمة هي [cairophp/symfony-runtime](https://github.com/cairophp/symfony-runtime)؛ وتحتاج إلى Cairo 0.12 أو أحدث، وإلى 0.13.2 لموقع بعدة لغات.

يأخذ وقت التشغيل خياراته من `APP_RUNTIME_OPTIONS` (بصيغة JSON) أو من `extra.runtime` في `composer.json`، كما تفعل أوقات التشغيل في Symfony نفسها:

| الخيار | الافتراضي | |
|---|---|---|
| `listen` | `:8080` | عنوان خادم HTTP |
| `concurrency` | `fibers` | `fibers`: يشغّل الخيط طلبات كثيرة في وقت واحد، ولكل طلب نواة خاصة به. `isolated`: طلب واحد في كل مرة لكل خيط PHP |
| `in_flight` | `8` | وضع Fiber: الطلبات التي يعالجها الخيط في وقت واحد ([`maxInFlight()`](supervision.md)) |
| `timeout` | `30` | الثواني التي يجوز أن يستغرقها الطلب قبل أن يُوقف ويُردّ عليه بالرمز 504 |
| `threads` | الافتراضي في Cairo | خيوط PHP |
| `max_requests` | لا شيء | يُعاد تدوير الخيط بعد هذا العدد من الطلبات ([الإشراف](supervision.md)) |

```sh
APP_RUNTIME_OPTIONS='{"listen":":80","threads":16}' cairo serve public/index.php
```

```json
"extra": {
    "runtime": {
        "class": "Cairo\\Symfony\\Runtime",
        "listen": ":8080",
        "in_flight": 16
    }
}
```

في وضع Fiber، وهو الافتراضي، يشغّل الخيط طلبات كثيرة في وقت واحد ويعطي كل طلب قيد المعالجة نواة خاصة به: فلا تحمل خدمات النواة طلبين أبدًا. وتعود النواة إلى خيطها بعد `terminate()`، ويعيد Symfony ضبط الخدمات التي تحمل حالة الطلب (`kernel.reset`) قبل طلبها التالي. ولكل نواة حاويتها واتصالها بقاعدة البيانات، لذلك يحدّ `in_flight` ما يحمله الخيط؛ وتنتظر الطلبات الزائدة عليه مكانًا. وفي الوضع المعزول تخدم نواة واحدة طلبات خيطها واحدًا بعد الآخر، كما في وضع العامل في FrankenPHP.

في الوضعين يستمر الطلب في العمل عندما يغادر عميله، كما في PHP-FPM، حتى بلوغ `timeout`: فالانتظار الذي ينتهي بمغادرة العميل سيقطع اتصال قاعدة البيانات الذي ينتظر عليه. أما الرد المتدفق فيتوقف مع عميله.

**الجلسات.** جلسات Symfony هي جلسات PHP نفسها (`session_start()`)، واحدة لكل خيط، ولا تستطيع الطلبات المتزامنة أن تتشاركها. ويمنح Bundle الحزمة، `Cairo\Symfony\CairoSymfonyBundle` (يسجّله Symfony Flex؛ وبدون Flex أضفه إلى `config/bundles.php`)، التطبيقَ في وضع Fiber جلسات خاصة بطلباته: خدمة الجلسة في Symfony على تخزين لا يمر بوحدة الجلسات في PHP، مع ملف تعريف الارتباط والعمر ومعالج الحفظ المأخوذة من `framework.session` (ملفات مسار الحفظ، أو خدمة المعالج في التطبيق). ولا يُتبنّى أبدًا معرّف لا يعرفه المخزن؛ ومع الملفات تُقفل الجلسة ما دام طلب يفتحها، فيتناوب طلبان لزائر واحد؛ وتُخزَّن البيانات بـ `serialize()` لا بصيغة الجلسات في PHP، لذلك تبدأ الجلسة المكتوبة تحت PHP-FPM أو في الوضع المعزول فارغة في وضع Fiber، والعكس صحيح. ويُخدم التطبيق الذي فيه جلسات ولا يستخدم هذا Bundle في الوضع المعزول، ويذكر السجل ذلك مرة واحدة، ويُرفض `"concurrency": "fibers"` له.

اللغة المحلية التي يضبطها Symfony لكل طلب (`Request::setLocale()`، التي تضبط اللغة المحلية الافتراضية في PHP) هي خاصة بالطلب نفسه في وضع Fiber ابتداءً من Cairo 0.13.2 ([اللغة المحلية الافتراضية](request-local.md#the-default-locale))؛ وفي Cairo أقدم منه تكون خاصة بالخيط، ويجب أن يعمل الموقع الذي يجيب بعدة لغات هناك في الوضع المعزول. أما ما لا يفصله وضع Fiber فهو ما تملكه شيفرة التطبيق نفسها مرة واحدة لكل خيط: الخصائص الثابتة والمتغيرات العامة.

يعمل `--watch` و[إشارة إعادة التحميل](reload.md) مع المتحكم الأمامي: مجلد التطبيق هو المجلد الذي يعلو `public/`.

ولما يتجاوز هذه الخيارات (خوادم gRPC والمقاييس و Middleware)، اكتب `server.php` وأعطه النواة: `$http->fallback($kernel)`، كما سبق.

يستطيع مشغّل إطار العمل الذي تكتبه بنفسك أن يفعل ما تفعله الحزمة: أن يبني `Cairo\\App` في الملف الذي يشغّله `cairo serve` وأن يستدعي `$app->serve()`، الذي يخدم إلى أن يُطلب من الخيط التوقف ثم يعود، بدل أن يُرجع App (`examples/serve`).

## جذر المستندات

يخدم `$http->publicDir($dir)` الملفات الموجودة تحت `$dir` على مساراتها نفسها، كما يخدم nginx أو Caddy جذر المستندات، ويرسل كل طلب آخر إلى المسارات و `fallback()`:

```php
$http->publicDir(__DIR__ . '/public');   // /build/app.css, /favicon.ico, /robots.txt
$http->fallback($kernel);                // everything else
```

يخدم Go الملفات؛ ولا تعمل أي شيفرة PHP لها. لا تُخدم إلا طلبات GET و HEAD للملفات العادية. ولا تُخدم شيفرة PHP ولا الملفات والمجلدات المخفية (`.env` و `.git/`) أبدًا كملفات: تذهب هذه المسارات إلى التطبيق. وشيفرة PHP هي كل ملف ينتهي اسمه بـ `.php` أو `.phtml` أو `.pht` أو `.phar` أو `.inc`، أو فيه `.php` يتبعه شيء آخر (`config.php.bak` و `index.php~` و `page.php5`: ما يتركه محرر أو عملية نشر من سكربت). والمجلد المخفي الوحيد الذي يُخدم هو `.well-known` في المستوى الأعلى (`security.txt` وتحديات ACME وروابط التطبيقات). ولا تستطيع المسارات الخروج من `$dir`، ولا تُتبع الروابط الرمزية التي تشير إلى خارجه.

يخدم `$http->static($prefix, $dir)` الملفات الموجودة تحت `$dir` على `$prefix` بالقواعد نفسها، ويردّ بالرمز 404 على كل مسار آخر تحت `$prefix`: لا شيفرة PHP ولا ملف مخفي ولا شيء خارج `$dir` ولا عرض لمحتويات المجلد. ويُخدم المجلد بملف `index.html` فيه إن وُجد.

```php
$http->static('/assets', __DIR__ . '/assets');   // /assets/app.js, /assets/docs/ (its index.html)
```
