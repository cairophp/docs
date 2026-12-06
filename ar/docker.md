# Docker

الصورة الرسمية هي `ghcr.io/cairophp/cairo`، لمعماريتي amd64 و arm64. وهي
الملف التنفيذي الثابت للإصدار على Alpine، ولا شيء غيره: PHP و opcache
والامتدادات كلها داخل الملف التنفيذي
([ما يحتويه الملف التنفيذي للإصدار](building.md)). توجد صورة واحدة لكل إصدار
PHP يدعمه Cairo، وهي 8.3 و 8.4 و 8.5 و 8.6، وتحمل الوسوم العادية
أحدثها.

يحتوي الملف التنفيذي على [مركز Mercure](mercure.md)، المرخّص بموجب
AGPL-3.0 وليس، مثل Cairo، بموجب Apache-2.0. والتراخيص موجودة في
الصورة، في `/usr/share/licenses/cairo`.

| الوسم | ما الذي يتبعه |
|---|---|
| `0.13.3` | ذلك الإصدار مع أحدث PHP، ولا يتحرك أبدًا |
| `0.13` | أحدث `0.13.x` مع أحدث PHP |
| `latest` | أحدث إصدار مع أحدث PHP |
| `0.13.3-php8.4` | ذلك الإصدار مع PHP 8.4، ولا يتحرك أبدًا |
| `0.13-php8.4` | أحدث `0.13.x` مع PHP 8.4 |
| `php8.4` | أحدث إصدار مع PHP 8.4 |

الأمر نفسه ينطبق على `php8.3` و `php8.5` و `php8.6`. وللإصدارات حتى 0.6.0
صورة واحدة، مع PHP 8.5، تحت الوسوم العادية فقط.

قبل 1.0 قد يغيّر الإصدار الفرعي واجهة PHP البرمجية ([الاستقرار](stability.md))،
لذا ابنِ على `0.13`، لا على `latest`. وتنتقل الوسوم العادية إلى PHP جديد عندما
يضيف Cairo إصدارًا: وللإبقاء على PHP الخاص بك أيضًا، ابنِ على `0.13-php8.6`.

مع PHP 8.3 لا يستطيع الخادم [أن يرى إعادة تشغيل opcache
قبل حدوثها](supervision.md#when-opcache-has-to-restart)، ولا تستخدم خيوط
[إعادة التحميل](reload.md) opcache: فضّل 8.4 أو أحدث.

التطبيق الذي يحتاج إلى امتدادات أكثر يبني على الصورة الأصلية بدلًا من ذلك، وهي
Cairo على صورة `php` الرسمية: [إضافة امتدادات PHP](extensions.md).

## صورة لتطبيقك

```dockerfile
FROM ghcr.io/cairophp/cairo:0.13
COPY --chown=cairo:cairo . /app
```

```sh
docker build -t my-app .
docker run -p 8080:8080 my-app
```

مجلد العمل في الصورة هو `/app`، وتشغّل `cairo serve server.php`
فيه. اجعل `server.php` يستمع على كل الواجهات (`$app->http(':8080')`)، لا
على `127.0.0.1`، وإلا فإن المنفذ المنشور لا يصل إلى شيء. ولتقديم ملف آخر
أو تمرير خيارات، أعطِ الأمر: `docker run my-app serve app/server.php
--threads 4`. `docker run ghcr.io/cairophp/cairo:0.13 version` يطبع
الإصدار.

تعمل العملية بالمستخدم `cairo` (uid 1000)، لا بالمستخدم root. انسخ ملفاتك
بالخيار `--chown=cairo:cairo` عندما يكتب التطبيق في مجلده (سجلات أو
ذاكرة تخزين مؤقت أو ملفات مرفوعة)، وركّب وحدات تخزين يستطيع uid 1000 الكتابة فيها. والمنفذ الأدنى من
1024 يحتاج إلى `USER root` في Dockerfile الخاص بك؛ أما نشر `-p 80:8080` فلا يحتاج إليه.

الصورة هي أيضًا سطر أوامر PHP ([سطر أوامر PHP](cli.md)): يشغّل الملف
التنفيذي السكربتات بصيغة `cairo php`، و `/usr/local/bin/php` رابط إليه.
لذا تعمل أوامر تطبيقك في الصورة نفسها التي يعمل بها التطبيق:

```sh
docker run --rm my-app php artisan migrate --force      # runs: cairo php artisan migrate --force
docker run --rm my-app php bin/console cache:warmup
```

في Kubernetes يكون ذلك حاوية تهيئة (init container) أو Job مع
`args: ["php", "artisan", "migrate", "--force"]`، ويكون عامل الطابور
Deployment من الصورة نفسها مع `args: ["php", "artisan", "queue:work"]`.

ثبّت حزم Composer عند بناء الصورة. Composer سكربت PHP،
لذا يعمل على الصورة أيضًا، مع الامتدادات التي سيملكها
التطبيق:

```dockerfile
FROM ghcr.io/cairophp/cairo:0.13
COPY --from=composer:2 /usr/bin/composer /usr/local/bin/composer
COPY --chown=cairo:cairo . /app
RUN php /usr/local/bin/composer install --no-dev --prefer-dist
```

يفكّ Composer ضغط الأرشيفات هنا بامتداد zip في PHP، لأن Alpine لا تحتوي
`unzip` ولا `git` ما لم تضفهما (`USER root`، `apk add --no-cache git
unzip`، `USER cairo`). ولإبقاء Composer خارج الصورة النهائية، ثبّت في
مرحلة بناء وانسخ `vendor/`:

```dockerfile
FROM composer:2 AS vendor
WORKDIR /app
COPY composer.json composer.lock ./
RUN composer install --no-dev --no-scripts --prefer-dist

FROM ghcr.io/cairophp/cairo:0.13
COPY --chown=cairo:cairo . /app
COPY --from=vendor --chown=cairo:cairo /app/vendor /app/vendor
```

يتوقف Cairo إيقافًا آمنًا عند `SIGTERM`، وهي ما يرسله `docker stop` و
Kubernetes: فينهي الطلبات الجارية لمدة تصل إلى `--grace`
(30 s). امنح الحاوية هذه المدة على الأقل (`docker stop -t 35`،
`terminationGracePeriodSeconds`).

لا يحدد حدّ وحدة المعالجة المركزية (CPU) (`docker run --cpus=2`، أو حدّ في Kubernetes) عدد
خيوط PHP: يبدأ Cairo خيطًا لكل CPU في الجهاز، وعددًا
مماثلًا لـ `offload()`، ما لم تحدد العدد (`$app->threads(4)`،
`$app->offloadThreads(2)`، أو `--threads` و `--offload-threads`). وعلى
جهاز كبير بحدّ صغير، حدّد العدد، وإلا تقاسمت الخيوط وقت CPU
القليل الذي يمنحه الحدّ. أما جانب Go من Cairo فيحسب بنفسه
وحدات المعالجة التي يسمح بها الحدّ.

## Laravel في الصورة

يعمل Laravel على Cairo عبر Octane و
[مُشغّل Cairo](https://github.com/cairophp/octane). أمر البدء
الخاص بـ Octane، `php artisan octane:start`، يعمل على الملف التنفيذي أيضًا، لكنه
عملية ثانية تبدأ Cairo وتمرّر الإشارات. وفي الصورة، ابدأ
ملف الخادم الذي كان الأمر سيبدؤه، مع ضبط إعداداته في
البيئة:

```dockerfile
FROM ghcr.io/cairophp/cairo:0.13
COPY --chown=cairo:cairo . /app
ENV LARAVEL_OCTANE=1 \
    APP_BASE_PATH=/app \
    CAIRO_OCTANE_HOST=0.0.0.0 \
    CAIRO_OCTANE_PORT=8080 \
    CAIRO_OCTANE_PUBLIC_PATH=/app/public
CMD ["serve", "vendor/cairophp/laravel-octane/bin/cairo-worker.php"]
```

المتغيّرات `CAIRO_OCTANE_MODE=fibers` و `CAIRO_OCTANE_CONCURRENCY` و `CAIRO_OCTANE_WORKERS`
و `CAIRO_OCTANE_MAX_REQUESTS` هي خيارات الأمر `--mode` و `--concurrency` و
`--workers` و `--max-requests`. وعندها يكون Cairo عملية الحاوية نفسها،
فيصل إليه `docker stop` من دون أمر يتوسط بينهما. وتعمل عمليات الترحيل وعمّال
الطوابير والمجدول من الصورة نفسها:

```sh
docker run --rm my-app php artisan migrate --force
docker run -d my-app php artisan queue:work
docker run -d my-app php artisan schedule:work
```

## macOS و Windows

يعمل Cairo على Linux فقط ([المنصات المدعومة](install.md#supported-platforms)).
على macOS و Windows، طوّر في Docker مع تركيب مشروعك:

```sh
docker run --rm -it -p 8080:8080 -v "$PWD":/app ghcr.io/cairophp/cairo:0.13
```

يشغّل Docker Desktop صورة arm64 على أجهزة Apple silicon وصورة amd64
على أجهزة Intel. ويحتفظ Cairo بشيفرتك في الذاكرة، لذا أعد تشغيل الحاوية
بعد أن تغيّر ملفًا.
