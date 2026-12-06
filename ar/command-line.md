# سطر الأوامر

كل ما يقبله الملف التنفيذي `cairo`، في مكان واحد. وعند تشغيل `cairo` من دون
وسائط يطبع الملخص نفسه.

## `cairo serve`

```sh
cairo serve server.php [options]     # a declaration: the servers server.php returns
cairo serve public/                  # a folder of scripts, served as PHP-FPM serves it
cairo serve public/index.php         # one front controller, or Symfony's (with cairophp/symfony-runtime)
```

ما يفعله `cairo serve` بوسيطه:

| الوسيط | يُقدَّم على أنه |
|---|---|
| ملف PHP يعيد `Cairo\App` | خادما HTTP و gRPC اللذان يعلنهما، في [الوضع](modes.md) الذي يختاره |
| متحكم أمامي (front controller) مع ضبط وقت تشغيل Symfony على `Cairo\Symfony\Runtime` | تطبيق Symfony، في الوضع المعزول ما لم تنص خياراته على Fiber ([أطر العمل](frameworks.md#symfony-through-its-front-controller)) |
| مجلد، أو ملف PHP لا يعلن أي `Cairo\App` | [الوضع الكلاسيكي](classic.md) من دون إعلان: يشغّل كل طلب سكربته، كما في PHP-FPM |

| الخيار | الافتراضي | ما يفعله |
|---|---|---|
| `--threads N` | خيط لكل نواة في وحدة المعالجة المركزية (CPU) | خيوط PHP للطلبات. يتجاوز `$app->threads()` |
| `--offload-threads N` | خيط لكل نواة CPU | خيوط PHP لمهام `Cairo\offload()`. يتجاوز `$app->offloadThreads()` |
| `--php-ini FILE` | `$CAIRO_PHP_INI`، ثم `$PHPRC`، ثم بحث PHP نفسه | ملف `php.ini`، أو مجلد يحتوي واحدًا. لا يكون المجلد الحالي أبدًا |
| `--grace 30s` | 30 s | المدة التي ينتظر فيها الإيقاف انتهاء الطلبات الجارية ([إشراف الخيوط](supervision.md)) |
| `--drain 5s` | 0 | بعد إشارة الإيقاف، المدة التي يواصل فيها الخدمة بينما يجيب `/readyz` بالرمز 503 ([فحوصات الصحة](observability.md#health-and-readiness-probes)) |
| `--watch` | معطّل | يعيد تحميل الشيفرة عند تغيّر ملف: خيوط جديدة، ومن دون إسقاط أي طلب ([إعادة تحميل الشيفرة](reload.md)) |
| `--watch-path PATH` | مجلد ملف الخادم | ما ينظر إليه `--watch` بدلًا من ذلك؛ ويمكن تكراره، ويستلزم `--watch` |
| `--listen :8080` | `:8080` | العنوان، لمجلد أو سكربت عادي. أما الإعلان فيسمّي عناوينه بنفسه |
| `--timeout 30s` | لا شيء | مهلة لكل طلب، لمجلد أو سكربت عادي: بعدها يتوقف السكربت ويتلقى العميل 504 |
| `--compress` | معطّل | [يضغط](compression.md) ما تردّ به السكربتات، لمجلد أو سكربت عادي. أما الإعلان فيستدعي `$http->compress()` |

الإشارات:

| الإشارة | ما يحدث |
|---|---|
| `SIGTERM`، `SIGINT` | الإيقاف: يجيب فحص الجاهزية بالرمز 503، وبعد `--drain` لا يُقبل أي اتصال جديد، وتُمنح الطلبات الجارية `--grace` لتنتهي. وتُنهي إشارة ثانية الانتظار |
| `SIGUSR1` | إعادة تحميل الشيفرة: يُستبدل كل خيط بخيط شغّل `server.php` من جديد، ربعها في كل مرة. والشيفرة التي يفشل تحميلها لا تستبدل شيئًا. أما الإعلان المتغيّر (مسارات أو خوادم أو عناوين جديدة) فيُرفض: أعد التشغيل من أجله |

تذهب السجلات إلى stderr، سطر منظّم لكل رسالة (`time=... level=INFO msg=...`).

## `cairo php`

سطر أوامر PHP نفسه، مع PHP المدمج في الملف التنفيذي: يقبل `cairo php`
ما يقبله `php`.

```sh
cairo php -v
cairo php -r 'echo PHP_VERSION, "\n";'
cairo php -d memory_limit=512M script.php
cairo php artisan migrate
cairo php bin/console cache:clear
cairo php composer.phar install
```

يكون الملف التنفيذي PHP أيضًا عندما يبدأ باسم `php` (رابط
اسمه `php`، كما في الصورة الرسمية) أو بوسائط PHP نفسها.
تعمل السكربتات تحت مجدول Fiber في Cairo، لذا تعمل فيها `async()` و `Channel`
وبقية دوال التزامن. وفي [سطر أوامر PHP](cli.md) التفاصيل:
الإشارات، وملف `php.ini` الذي يقرؤه، والبرامج التي لها حلقة أحداث
خاصة بها.

## `cairo gen`

```sh
cairo gen [--out gen] [-I DIR]... file.proto...
```

يكتب أصناف PHP للرسائل، وواجهة لكل خدمة، وعميلًا لكل منها، من ملفات
`.proto` ([gRPC](grpc.md)).

| الخيار | الافتراضي | ما يفعله |
|---|---|---|
| `--out DIR` | `gen` | مكان الملفات؛ ويحمّلها الملف `autoload.php` الموجود هناك |
| `-I DIR` | لا شيء | مجلدات إضافية للبحث عن الملفات التي يستوردها ملف `.proto`، بعد مجلده هو؛ ويمكن تكراره |

## `cairo version`

يطبع الإصدار: `cairo v0.13.3`.

## متغيّرات البيئة

| المتغيّر | يقرؤه | ما يفعله |
|---|---|---|
| `CAIRO_PHP_INI` | `serve`، `php` | ملف `php.ini` أو مجلده، مثل `--php-ini` |
| `PHPRC` | `serve`، `php` | متغيّر PHP نفسه: أين يُبحث عن `php.ini` عندما لا يُضبط أي مما سبق |
| `CAIRO_SCHEDULER=off` | `php` | يشغّل السكربت من دون مجدول Fiber، لبرنامج له حلقة أحداث خاصة به ([سطر أوامر PHP](cli.md#programs-with-their-own-event-loop)) |
| `CAIRO_PHP_CLI` | `php` | يسلّم كل أمر `cairo php` إلى ملف PHP تنفيذي آخر ([سطر أوامر PHP](cli.md)) |
| `GOMAXPROCS` | `serve` | إن لم يُضبط، يمنح Cairo لـ Go معالجًا واحدًا لكل نواة CPU مضافًا إليه معالج لكل خيط PHP، فلا يضطر خيط PHP أبدًا إلى انتظار Go. وإن ضُبط، يُستخدم كما هو |
| `GOGC` | `serve` | إن لم يُضبط، يضبط Cairo جامع القمامة في Go على 400: فالكومة (heap) في Go صغيرة، لأن بيانات الطلب تعيش في PHP. وإن ضُبط، يُستخدم كما هو |
| `OTEL_*` | `serve` | إعدادات OpenTelemetry الخاصة بـ `$app->tracing()` ([التتبّع](observability.md#tracing)) |

الأسرار التي يحتاجها تطبيقك (كلمات مرور قواعد البيانات ومفاتيح API) يقرؤها
PHP الخاص بك بـ `getenv()`، كما في أي خادم PHP.
