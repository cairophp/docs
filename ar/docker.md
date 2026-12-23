# Docker

الصورة الرسمية هي `ghcr.io/cairophp/cairo`، لمعماريتي amd64 و arm64. وهي الملف التنفيذي الثابت للإصدار على Alpine، ولا شيء غيره: PHP و opcache والامتدادات كلها داخل الملف التنفيذي ([ما يحتويه الملف التنفيذي للإصدار](building.md)). توجد صورة واحدة لكل إصدار PHP يدعمه Cairo، وهي 8.3 و 8.4 و 8.5 و 8.6، وتحمل الوسوم العادية أحدثها.

يحتوي الملف التنفيذي على [مركز Mercure](mercure.md)، وهو مرخّص بموجب AGPL-3.0 وليس، مثل Cairo، بموجب Apache-2.0. وتوجد التراخيص في الصورة، في `/usr/share/licenses/cairo`.

| الوسم | ما الذي يتبعه |
|---|---|
| `0.18.0` | ذلك الإصدار مع أحدث PHP، ولا يتحرك أبدًا |
| `0.18` | أحدث `0.18.x` مع أحدث PHP |
| `latest` | أحدث إصدار مع أحدث PHP |
| `0.18.0-php8.4` | ذلك الإصدار مع PHP 8.4، ولا يتحرك أبدًا |
| `0.18-php8.4` | أحدث `0.18.x` مع PHP 8.4 |
| `php8.4` | أحدث إصدار مع PHP 8.4 |

الأمر نفسه ينطبق على `php8.3` و `php8.5` و `php8.6`. وللإصدارات حتى 0.6.0 صورة واحدة، مع PHP 8.5، تحت الوسوم العادية فقط.

قبل 1.0 قد يغيّر الإصدار الفرعي واجهة PHP البرمجية ([الاستقرار](stability.md))، لذا ابنِ على `0.18` لا على `latest`. وتنتقل الوسوم العادية إلى PHP جديد عندما يضيف Cairo إصدارًا جديدًا؛ ولتبقى على PHP 8.6 مهما حدث، ابنِ على `0.18-php8.6`.

مع PHP 8.3 لا يستطيع الخادم [أن يرى قادمة إعادة تشغيل opcache](supervision.md#when-opcache-has-to-restart)، ولا تستخدم خيوط [إعادة التحميل](reload.md) opcache؛ لذا فضّل 8.4 أو أحدث.

التطبيق الذي يحتاج إلى امتدادات أكثر يضع فيه ملفًا تنفيذيًا ثابتًا خاصًا به، تكون الامتدادات مدمجة فيه (`cairo ext add`، ثم `cairo build` أو `cairo docker` من [cairo CLI](cairo-cli.md#extensions-and-native-functions))، أو يبني على الصورة الأصلية، وهي Cairo على صورة `php` الرسمية: [إضافة امتدادات PHP](extensions.md). ويكتب `cairo docker --scratch` صورة بلا أساس إطلاقًا: فيها الملف التنفيذي، وشهادات الجهات الموثوقة لديه، و`/tmp`، والتطبيق، ويعمل بالمستخدم uid 1000، من دون shell.

التطبيق الذي فيه [دوال أصلية](native-functions.md)، وهي شيفرة Go يستدعيها PHP الخاص به، يضع داخل هذه الصورة ملفًا تنفيذيًا خاصًا به، يُبنى بصورة البناء `ghcr.io/cairophp/cairo-builder` (من الإصدار 0.14): [بناء ملف تنفيذي مع دوالك](native-functions.md#building-a-binary-with-your-functions).

## صورة لتطبيقك

```dockerfile
FROM ghcr.io/cairophp/cairo:0.18
COPY --chown=cairo:cairo . /app
```

```sh
docker build -t my-app .
docker run -p 8080:8080 my-app
```

مجلد العمل في الصورة هو `/app`، وتشغّل فيه `cairo serve`: القيمة `app.entry` في [cairo.yml](configuration.md) الخاص بالتطبيق، وإلا فالملف `server.php` (قبل 0.18 كانت تشغّل `cairo serve server.php`). اجعل الخادم يستمع على كل الواجهات (`$app->http(':8080')`، أو في cairo.yml `listen: ${CAIRO_LISTEN:-127.0.0.1:8000}` مع `ENV CAIRO_LISTEN=:8080` في الصورة)، لا على `127.0.0.1`، وإلا فلن يصل المنفذ المنشور إلى شيء. ولتقديم ملف آخر أو تمرير خيارات، أعطِ الأمر: `docker run my-app serve app/server.php --threads 4`. ويطبع `docker run ghcr.io/cairophp/cairo:0.18 version` الإصدار.

من الإصدار 0.18 يكون الملف التنفيذي أيضًا `/usr/local/bin/cairo-runtime`، وهو الاسم الذي يمنحه له [cairo CLI](cairo-cli.md). ويكتب `cairo docker` في CLI ملف Dockerfile شبيهًا بالأمثلة هنا لأي تطبيق، ومعه وقت التشغيل الخاص به حيث يحتوي `cairo.yml` على `build:`.

تعمل العملية بالمستخدم `cairo` (uid 1000)، لا بالمستخدم root. انسخ ملفاتك بالخيار `--chown=cairo:cairo` عندما يكتب التطبيق في مجلده (سجلات، أو ذاكرة تخزين مؤقت، أو ملفات مرفوعة)، وركّب وحدات التخزين التي يُسمح للمستخدم uid 1000 بالكتابة فيها. أما المنفذ الأقل من 1024 فيحتاج إلى `USER root` في Dockerfile الخاص بك، ونشر `-p 80:8080` وحده لا يكفي.

الصورة هي أيضًا سطر أوامر PHP ([سطر أوامر PHP](cli.md)): يشغّل الملف التنفيذي السكربتات بصيغة `cairo php`، و`/usr/local/bin/php` رابط إليه. لذا تعمل أوامر تطبيقك في الصورة نفسها التي يعمل فيها التطبيق:

```sh
docker run --rm my-app php artisan migrate --force      # runs: cairo php artisan migrate --force
docker run --rm my-app php bin/console cache:warmup
```

في Kubernetes يكون ذلك حاوية تهيئة (init container) أو Job مع `args: ["php", "artisan", "migrate", "--force"]`، ويكون عامل الطابور Deployment من الصورة نفسها مع `args: ["php", "artisan", "queue:work"]`.

ثبّت حزم Composer عند بناء الصورة. فـ Composer سكربت PHP، لذا يعمل على الصورة أيضًا، مع الامتدادات التي سيملكها التطبيق:

```dockerfile
FROM ghcr.io/cairophp/cairo:0.18
COPY --from=composer:2 /usr/bin/composer /usr/local/bin/composer
COPY --chown=cairo:cairo . /app
RUN php /usr/local/bin/composer install --no-dev --prefer-dist
```

يفكّ Composer الأرشيفات هنا بامتداد zip في PHP، لأن Alpine لا تحتوي `unzip` ولا `git` إلا إذا أضفتهما (`USER root`، و`apk add --no-cache git unzip`، و`USER cairo`). ولإبقاء Composer خارج الصورة النهائية، ثبّت الحزم في مرحلة بناء منفصلة، وانسخ `vendor/` منها:

```dockerfile
FROM composer:2 AS vendor
WORKDIR /app
COPY composer.json composer.lock ./
RUN composer install --no-dev --no-scripts --prefer-dist

FROM ghcr.io/cairophp/cairo:0.18
COPY --chown=cairo:cairo . /app
COPY --from=vendor --chown=cairo:cairo /app/vendor /app/vendor
```

يتوقف Cairo إيقافًا سلسًا عند `SIGTERM`، وهي الإشارة التي يرسلها `docker stop` وKubernetes: فينهي الطلبات الجارية لمدة تصل إلى `--grace` (30 s). امنح الحاوية هذه المدة على الأقل (`docker stop -t 35`، و`terminationGracePeriodSeconds`).

يحدّد حدّ وحدات المعالجة (`docker run --cpus=2`، أو حدّ في Kubernetes) عدد خيوط PHP لتطبيق لا يسمّي عددها: يبدأ Cairo خيط طلبات واحدًا لكل وحدة معالجة في الحدّ، مُقرَّبًا إلى الأعلى، وبحدّ أدنى 2، وبالعدد نفسه لـ `offload()`. ومع `--cpus=2` على جهاز فيه 12 وحدة معالجة يكون العدد 2 و2. وحتى Cairo 0.16.0 كان خيط واحد لكل وحدة معالجة في الجهاز، أي 12 و12 هناك، وكان كل خيط يبدأ التطبيق بداخله.

| الحاوية | خيوط الطلبات | خيوط offload |
|---|---|---|
| بلا حدّ، 4 وحدات معالجة | 4 | 4 |
| `--cpus=2` | 2 | 2 |
| `--cpus=1.5` | 2 | 2 |
| `--cpus=1` أو أقل | 2 | 2 |

ثلاثة أمور لا يخبر بها الحدّ Cairo:

- *طلب* CPU في Kubernetes من دون حدّ، و CPU shares (`--cpu-shares`): قد تستخدم الحاوية كل وحدات المعالجة، لذا يُحسب ذلك العدد. فسمِّ العدد (`$app->threads(4)`، أو `--threads 4`).
- الذاكرة. يُقلع كل خيط التطبيق ويملك `memory_limit` خاصًا به، فإن كانت الذاكرة هي الشحيحة، فسمِّ عددًا من الخيوط أقل من وحدات المعالجة.
- [الوضع المعزول والوضع الكلاسيكي](modes.md)، حيث ينفّذ الخيط طلبًا واحدًا في كل مرة، والتطبيق الذي ينتظر قاعدة بياناته يحتاج إلى خيوط أكثر من وحدات المعالجة: سمِّ العدد هناك على كل حال.

مع ضبط `GOMAXPROCS` في البيئة، يترك Cairo معالجات Go كما ضبطتها، ويحسب وحدات المعالجة في الجهاز للخيوط كما كان من قبل.

## الصفحات الكبيرة

يطلب `cairo serve` من النواة صفحات بحجم 2 MiB للجزء من ذاكرة opcache المستخدم فعليًا: السكربتات المترجَمة وشيفرة JIT، التي تمرّ بها كل الطلبات. تجد وحدة المعالجة الذاكرة عبر ذاكرة تخزين مؤقت صغيرة، تغطي مع هذه الصفحات مساحة أكبر 512 مرة، وطلب إطار العمل يمرّ عبر ميغابايتات من الشيفرة. وقد قيس ذلك بتشغيل خادمين جنبًا إلى جنب: يستهلك طلب Laravel معالجة أقل بنسبة 6%، وصفحة Symfony أقل بنسبة 2 إلى 3%، وصفحة PHP عادية كما كانت من قبل.

- يحتاج إلى الصفحات الكبيرة الشفافة (transparent huge pages) على المضيف بالوضع `madvise` أو `always` (`cat /sys/kernel/mm/transparent_hugepage/enabled`)، وهو ما تأتي به معظم التوزيعات، وإلى Linux 6.1. والحاوية تأخذ إعداد مضيفها. وإلا فلا يتغير شيء ولا يُسجَّل شيء.
- يكلّف بضعة ميغابايتات من الذاكرة، لأن الصفحة الكبيرة التي استُخدم جزء منها تكون محجوزة كلها. و`--huge-pages=false` أو `CAIRO_HUGE_PAGES=off` يوقفها.
- للتحقق منها: يعرض `grep ShmemPmdMapped /proc/$(pidof cairo)/smaps_rollup` الذاكرة التي يشغلها الخادم على الصفحات الكبيرة.
- ذاكرة PHP تبقى على الصفحات الصغيرة، فعلى الصفحات الكبيرة لم تُظهر القياسات أي تحسن إضافي لتطبيق Laravel أو Symfony أو صفحة PHP عادية. أما مفتاح PHP الخاص بها، `USE_ZEND_ALLOC_HUGE_PAGES=1` في بيئة الخادم، فما زال يعمل.

## Laravel في الصورة

يعمل Laravel على Cairo عبر Octane و[مُشغّل Cairo](https://github.com/cairophp/octane). وأمر البدء الخاص بـ Octane، `php artisan octane:start`، يعمل على الملف التنفيذي أيضًا، لكنه عملية ثانية تبدأ Cairo وتمرّر إليه الإشارات. وفي الصورة، شغّل ملف الخادم الذي كان الأمر سيشغّله، مع ضبط إعداداته في البيئة:

```dockerfile
FROM ghcr.io/cairophp/cairo:0.18
COPY --chown=cairo:cairo . /app
ENV LARAVEL_OCTANE=1 \
    APP_BASE_PATH=/app \
    CAIRO_OCTANE_HOST=0.0.0.0 \
    CAIRO_OCTANE_PORT=8080 \
    CAIRO_OCTANE_PUBLIC_PATH=/app/public
CMD ["serve", "vendor/cairophp/laravel-octane/bin/cairo-worker.php"]
```

المتغيّرات `CAIRO_OCTANE_MODE=fibers` و`CAIRO_OCTANE_CONCURRENCY` و`CAIRO_OCTANE_WORKERS` و`CAIRO_OCTANE_MAX_REQUESTS` تقابل خيارات الأمر `--mode` و`--concurrency` و`--workers` و`--max-requests`. وعندها يكون Cairo هو عملية الحاوية نفسها، فيصل إليه `docker stop` مباشرة من دون أمر يتوسط بينهما. وتعمل عمليات الترحيل وعمّال الطوابير والمجدول من الصورة نفسها:

```sh
docker run --rm my-app php artisan migrate --force
docker run -d my-app php artisan queue:work
docker run -d my-app php artisan schedule:work
```

## macOS و Windows

يعمل Cairo على Linux فقط ([المنصات المدعومة](install.md#supported-platforms)). أما على macOS و Windows، فيشغّله [cairo CLI](cairo-cli.md) داخل Docker نيابةً عنك: إذ يشغّل `cairo serve` هناك صورة تطبيقك مع ربط التطبيق بها ونشر منافذها. ومن دون CLI، طوّر داخل Docker مع تركيب مشروعك:

```sh
docker run --rm -it -p 8080:8080 -v "$PWD":/app ghcr.io/cairophp/cairo:0.18
```

يشغّل Docker Desktop صورة arm64 على أجهزة Apple silicon، وصورة amd64 على أجهزة Intel. ويحتفظ Cairo بشيفرتك في الذاكرة، لذا أعد تشغيل الحاوية بعد أن تغيّر أي ملف.
