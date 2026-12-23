# سطر الأوامر

كل ما يقبله وقت تشغيل Cairo، في مكان واحد. وعند تشغيل `cairo` من دون
وسائط يطبع الملخص نفسه.

ابتداءً من الإصدار 0.18، يكون الأمر الذي تكتبه في التطبيق عادةً هو
[واجهة سطر الأوامر cairo](cairo-cli.md)، وهي تثبّت وقت التشغيل الذي يثبّته التطبيق باسم
`cairo-runtime`، وتسلّم إليه `serve` و`php` و`funcs` مع ملف
[cairo.yml](configuration.md) الخاص بالتطبيق، فتكون خياراته هي الواردة أدناه.
أما وقت التشغيل المثبّت وحده (`install.sh` من cairophp/cairo، أو الصورة) فما زال
يستجيب للأمر `cairo`.

## `cairo serve`

```sh
cairo serve server.php [options]     # a declaration: the servers server.php returns
cairo serve public/                  # a folder of scripts, served as PHP-FPM serves it
cairo serve public/index.php         # one front controller, or Symfony's (with cairophp/symfony-runtime)
cairo serve                          # cairo.yml's app.entry, or else server.php
```

ما يفعله `cairo serve` بوسيطه:

| الوسيط | يُقدَّم على أنه |
|---|---|
| ملف PHP يعيد `Cairo\App` | خادما HTTP و gRPC اللذان يعلنهما، في [الوضع](modes.md) الذي يختاره |
| متحكّم أمامي (front controller) مع ضبط وقت تشغيل Symfony على `Cairo\Symfony\Runtime` | تطبيق Symfony، في الوضع المعزول ما لم تنصّ خياراته على Fiber ([أطر العمل](frameworks.md#symfony-through-its-front-controller)) |
| مجلد، أو ملف PHP لا يعلن أي `Cairo\App` | [الوضع الكلاسيكي](classic.md) من دون إعلان: يشغّل كل طلب سكربته، كما في PHP-FPM |

| الخيار | الافتراضي | ما يفعله |
|---|---|---|
| `--threads N` | خيط لكل وحدة معالجة مركزية (CPU) يُسمح للعملية باستخدامها: عدد وحدات الجهاز، أو [حدّ المعالجات في الحاوية](docker.md) | خيوط PHP للطلبات. يتجاوز `$app->threads()` |
| `--offload-threads N` | كما في `--threads` | خيوط PHP لمهام `Cairo\offload()`. يتجاوز `$app->offloadThreads()`. مع رقم تُحمَّل الشيفرة عند بدء الخادم؛ وافتراضيًا تُحمَّل عند أول مهمة لكل خيط |
| `--config FILE` | `$CAIRO_CONFIG`، ثم `cairo.yml` في المجلد الحالي | جديد في 0.18. ملف [cairo.yml](configuration.md) المعتمد. لا يبحث وقت التشغيل أبعد من ذلك في المجلدات الأعلى؛ أما واجهة CLI فتجد ملف التطبيق وتسمّيه |
| `--php-ini FILE` | `$CAIRO_PHP_INI`؛ مع cairo.yml، حقل `php_ini` فيه أو لا شيء؛ وإلا `$PHPRC`، ثم بحث PHP نفسه | ملف `php.ini`، أو مجلد يحتوي عليه. ولا يكون المجلد الحالي أبدًا ([php.ini](configuration.md#phpini)) |
| `--grace 30s` | `limits.grace` في cairo.yml، وإلا 30 s | المدة التي ينتظرها الإيقاف انتهاء الطلبات الجارية ([إشراف الخيوط](supervision.md)) |
| `--drain 5s` | `limits.drain` في cairo.yml، وإلا 0 | بعد إشارة الإيقاف، المدة التي يواصل فيها الخادم الخدمة بينما يجيب `/readyz` بالرمز 503 ([فحوصات الصحة](observability.md#health-and-readiness-probes)) |
| `--admin-socket auto` | `admin.socket` في cairo.yml، وهو `auto`؛ و`off` من دون cairo.yml | جديد في 0.18. المكان الذي يستمع فيه [واجهة الإدارة](admin-api.md): `auto` (مكان معروف من مجلد التطبيق)، أو مسار، أو `off` |
| `--watch` | معطّل | إعادة تحميل الشيفرة عند تغيّر ملف: خيوط جديدة، ومن دون إسقاط أي طلب ([إعادة تحميل الشيفرة](reload.md)) |
| `--watch-path PATH` | مجلد ملف الخادم | ما ينظر إليه `--watch` بدلًا من ذلك؛ ويمكن تكراره، ويستلزم `--watch` |
| `--listen :8080` | `:8080` | العنوان، لمجلد أو سكربت عادي، أو لأول خادم HTTP في cairo.yml. أما الإعلان فيسمّي عناوينه بنفسه |
| `--timeout 30s` | لا شيء | مهلة لكل طلب، لمجلد أو سكربت عادي: بعدها يتوقف السكربت ويتلقى العميل الرمز 504 |
| `--time-slice 5ms` | 5 ms | المدة التي يحسب فيها الطلب قبل أن تأخذ بقية طلبات الخيط دورها؛ و`0` للحساب حتى ينتظر ([الشرائح الزمنية](time-slices.md)). يتجاوز `$app->timeSlice()` |
| `--huge-pages=false` | مفعّل | لا تطلب من النواة [الصفحات الكبيرة (huge pages)](docker.md#huge-pages) لذاكرة opcache |
| `--compress` | معطّل | [ضغط](compression.md) ما تردّ به السكربتات، لمجلد أو سكربت عادي. أما الإعلان فيستدعي `$http->compress()` |

الإشارات:

| الإشارة | ما يحدث |
|---|---|
| `SIGTERM`، `SIGINT` | الإيقاف: يجيب فحص الجاهزية بالرمز 503، وبعد `--drain` لا يُقبل أي اتصال جديد، وتُمنح الطلبات الجارية `--grace` لتنتهي. وتُنهي إشارة ثانية الانتظار |
| `SIGUSR1` | إعادة تحميل الشيفرة: يُستبدل كل خيط بخيط شغّل `server.php` من جديد، ربعها في كل مرة. والشيفرة التي يفشل تحميلها لا تستبدل شيئًا. أما الإعلان المتغيّر (مسارات أو خوادم أو عناوين جديدة) فيُرفض: أعد التشغيل من أجله |

تذهب السجلات إلى stderr، سطر منظّم لكل رسالة (`time=... level=INFO msg=...`).

الوسيط الذي يُكتب في سطر الأوامر يتقدّم على cairo.yml، والأخير يتقدّم على server.php
([cairo.yml](configuration.md)).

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
تعمل السكربتات تحت مجدول Fiber في Cairo، فتعمل فيها `async()` و`Channel`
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

ولأمر CLI نفسه في [واجهة سطر الأوامر cairo](cairo-cli.md) الأمر ذاته، ولا يحتاج إلى وقت التشغيل.

## `cairo funcs`

جديد في 0.14. يسرد [الدوال الأصلية](native-functions.md) المترجمة في الملف
التنفيذي، سطرًا لكل دالة: الاسم، ثم `quick` (تعمل على خيط PHP الذي استدعاها)
أو `waits` (تعمل في Go بينما الـ fiber معلّقة)، وأنواع Go لوسيطها ونتيجتها،
وابتداءً من 0.15 الدالة PHP التي تمثّلها.

```
$ cairo funcs
geo.distance  quick  geo.Points -> float64  Native\Geo\distance($from, $to)
geo.geocode   waits  geo.Query -> geo.Place  Native\Geo\geocode($q)
```

| الخيار | الافتراضي | ما يفعله |
|---|---|---|
| `--stubs DIR` | لا شيء | جديد في 0.15. يكتب دوال PHP كملفات stubs للمحررات وأدوات التحليل الثابت بدلًا من سردها: ملف لكل مساحة اسم (`DIR/Native/Geo/functions.php`)، ويطبع أسماء الملفات التي كتبها ([المحررات والتحليل الثابت](native-functions.md#editors-and-static-analysis)) |

## `cairo skills publish`

جديد في 0.15.2. يكتب مهارات لوكلاء البرمجة
(Claude Code وCodex وCopilot وCursor وGemini CLI وغيرها) داخل التطبيق الموجود في
مجلد العمل، ليعرف الوكيل الذي يعمل على التطبيق كيف يبني على Cairo: الأوضاع،
و HTTP و gRPC، وواجهة التزامن، والإضافات غير الحاجبة، والدوال الأصلية،
والنشر، والمزالق الشائعة، مع أفضل الممارسات لكل منها. والمهارات موجودة داخل
الملف التنفيذي وتذكر إصداره، فتصف الإصدار الذي يخدم التطبيق.

```
$ cairo skills publish --laravel
.agents/skills/cairo
.agents/skills/cairo-laravel
.claude/skills/cairo
.claude/skills/cairo-laravel
```

| الخيار | الافتراضي | ما يفعله |
|---|---|---|
| `--laravel` | معطّل | يضيف `cairo-laravel`: وقت التشغيل ([cairophp/laravel](https://github.com/cairophp/laravel)) وتعريف Octane |
| `--symfony` | معطّل | يضيف `cairo-symfony`: وقت تشغيل Symfony ([cairophp/symfony-runtime](https://github.com/cairophp/symfony-runtime)) |
| `--dir DIR` | `.agents/skills` و`.claude/skills` | يكتب في هذا المجلد بدلًا منهما؛ كرّره لأكثر من مجلد |

كل مهارة مجلد فيه ملف `SKILL.md`. تُستبدل ملفات المهارة في كل مرة،
وتبقى أي ملفات أخرى كما هي. اعتمدها مع التطبيق، وأعد النشر بعد أن ينتقل
التطبيق إلى إصدار آخر من Cairo. وتوجد في [واجهة سطر الأوامر cairo](cairo-cli.md#skills-for-coding-agents)
الأمر ذاته، الذي يكتب مهارات إصدار التطبيق، ويعيد نشرها عند `cairo upgrade`.

## `cairo admin`

جديد في 0.18. يسأل الخادم الخاص بالتطبيق الموجود في المجلد الحالي، عبر
[واجهة الإدارة](admin-api.md) الخاصة به:

```sh
cairo admin info | stats | config    # what it runs, its threads, its settings (JSON)
cairo admin reload | drain | stop
cairo admin logs [-f]
```

| الخيار | الافتراضي | ما يفعله |
|---|---|---|
| `--socket PATH` | مقبس cairo.yml في المجلد الحالي | مقبس الإدارة لخادم آخر |
| `-f` | معطّل | مع `logs`: يواصل عرض الأسطر الجديدة |

## `cairo version`

يطبع الإصدار: `cairo v0.18.0`. ابتداءً من 0.14، يسرد الملف التنفيذي الذي
أنشأه [البنّاء](native-functions.md#building-a-binary-with-your-functions) أيضًا
وحدات Go التي أُضيفت إليه، مع إصدار كل وحدة ومجموع التحقق الخاص بها.

## متغيّرات البيئة

| المتغيّر | يقرؤه | ما يفعله |
|---|---|---|
| `CAIRO_CONFIG` | `serve`، `php`، `admin` | ملف cairo.yml، مثل `--config` ([cairo.yml](configuration.md)) |
| `CAIRO_PHP_INI` | `serve`، `php` | ملف `php.ini` أو مجلده، مثل `--php-ini` |
| `CAIRO_HUGE_PAGES=off` | `serve` | مثل `--huge-pages=false` |
| `CAIRO_TIME_SLICE` | `serve` | مثل `--time-slice`: `10ms`، أو `0` لإلغائها |
| `PHPRC` | `serve`، `php` | متغيّر PHP نفسه: أين يُبحث عن `php.ini` عندما لا يُضبط أي مما سبق ولا يوجد cairo.yml |
| `CAIRO_SCHEDULER=off` | `php` | يشغّل السكربت من دون مجدول Fiber، لبرنامج له حلقة أحداث خاصة به ([سطر أوامر PHP](cli.md#programs-with-their-own-event-loop)) |
| `CAIRO_PHP_CLI` | `php` | يسلّم كل أمر `cairo php` إلى ملف PHP تنفيذي آخر ([سطر أوامر PHP](cli.md)) |
| `GOMAXPROCS` | `serve` | إن لم يُضبط، يمنح Cairo لـ Go معالجًا واحدًا لكل وحدة CPU تُسمح للعملية باستخدامها (وحدّ الحاوية يُحسب)، مضافًا إليه معالج لكل خيط PHP، فلا يضطر خيط PHP أبدًا إلى انتظار Go. وإن ضُبط، يُستخدم كما هو، ويكون العدد الافتراضي لخيوط PHP واحدًا لكل وحدة CPU في الجهاز |
| `GOGC` | `serve` | إن لم يُضبط، يضبط Cairo جامع القمامة في Go على 400: فالكومة (heap) في Go صغيرة، لأن بيانات الطلب تعيش في PHP. وإن ضُبط، يُستخدم كما هو |
| `OTEL_*` | `serve` | إعدادات OpenTelemetry الخاصة بـ `$app->tracing()` ([التتبّع](observability.md#tracing)) |

الأسرار التي يحتاجها تطبيقك (كلمات مرور قواعد البيانات ومفاتيح API) يقرؤها
PHP الخاص بك بـ `getenv()`، كما في أي خادم PHP.
