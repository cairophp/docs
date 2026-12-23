# أطلقه: Docker و HTTPS والحدود

يعمل تطبيقك على جهازك. يأخذه هذا الدليل إلى خادم يواجه الإنترنت: صورة، و HTTPS بشهادات تلقائية، والحدود التي تحميه من العملاء البطيئين والشرهين، وخيوط بحجم يناسب العمل، وعمليات نشر لا تُسقط أي طلب، وقائمة تحقق قصيرة. يعتمد على [أول تطبيق](first-app.md)، لكن كل خطوة تنطبق على أي `server.php`.

**ما تحتاج إليه:** Docker على جهازك، ولـ HTTPS خادم له عنوان IP عام واسم نطاق يشير إليه.

## 1. صورة

```dockerfile
# Dockerfile
FROM ghcr.io/cairophp/cairo:0.13
COPY --chown=cairo:cairo . /app
```

```sh
docker build -t my-app .
docker run --rm -p 8080:8080 my-app
```

الصورة هي الملف التنفيذي الثابت للإصدار على Alpine. تشغّل `cairo serve server.php` في `/app`، بالمستخدم `cairo` (المعرّف 1000) لا root. ويجب أن يستمع `server.php` على كل الواجهات (`':8080'` لا `'127.0.0.1:8080'`)، وإلا لن يصل المنفذ المنشور إلى شيء.

مع اعتماديات Composer، ثبّتها في مرحلة بناء مستقلة، فتحصل الصورة على `vendor/` من دون Composer:

```dockerfile
FROM composer:2 AS vendor
WORKDIR /app
COPY composer.json composer.lock ./
RUN composer install --no-dev --no-scripts --prefer-dist --optimize-autoloader

FROM ghcr.io/cairophp/cairo:0.13
COPY --chown=cairo:cairo . /app
COPY --from=vendor --chown=cairo:cairo /app/vendor /app/vendor
```

ثبّت الإصدار الفرعي (`0.13`): قبل 1.0 قد يغيّر الإصدار الفرعي واجهة PHP البرمجية ([الاستقرار](../stability.md)). والتطبيق الذي يحتاج إلى امتداد PHP لا يتضمنه الملف التنفيذي (phpredis و imagick و mongodb) يُبنى بدلًا من ذلك على الصورة الأصلية: [إضافة امتدادات PHP](../extensions.md).

## 2. HTTPS بشهادات تلقائية

يحصل Cairo على شهادات Let's Encrypt ويجدّدها بنفسه. أعلن النطاقات ومجلدًا لحفظها فيه:

```php
<?php // server.php
use Cairo\App;
use Cairo\Http\{Request, Response};
use Cairo\Middleware;

$app = new App();

$http = $app->http(':443');
$http->autoTls(['example.com', 'www.example.com'], '/var/lib/cairo/certs', email: 'ops@example.com')
     ->redirectHttp(':80')                              // http:// answers with a redirect to https://
     ->timeouts(read: 30, write: 60, header: 10, idle: 120)
     ->maxBodies(256 << 20)
     ->use(Middleware::requestId())
     ->use(Middleware::accessLog())
     ->use(Middleware::timeout(30));

$http->get('/', fn (): Response => Response::text("Hello from Cairo\n"));

$app->http('127.0.0.1:9100')->metrics()->health();      // for monitoring, never public

return $app;
```

```dockerfile
# Dockerfile
FROM ghcr.io/cairophp/cairo:0.13
USER root
RUN mkdir -p /var/lib/cairo/certs && chown cairo:cairo /var/lib/cairo/certs
COPY --chown=cairo:cairo . /app
```

```sh
docker run -d --name app -p 80:80 -p 443:443 -v certs:/var/lib/cairo/certs my-app
```

تحتاج المنافذ الأدنى من 1024 إلى root داخل الحاوية، ومن هنا `USER root`. يحفظ الحجم (volume) الشهادات بين عمليات النشر، فلا يطلب إعادة التشغيل شهادات جديدة من Let's Encrypt (فهي تحدّ عدد المرات المسموح بها). ويكون HTTP/2 مفعّلًا لـ HTTPS افتراضيًا. وإذا كانت لديك شهادات خاصة بك، فاستخدم `tls($cert, $key)` بدلًا من ذلك؛ وتُقرأ الملفات من جديد عندما تتغير. وخلف موازن أحمال أو وكيل ينهي TLS، أبقِ `':8080'` و HTTP العادي، واقرأ عنوان العميل والمخطط من الترويسات التي يضبطها الوكيل. راجع [HTTPS و HTTP/2](../https.md).

## 3. الحدود التي تحميك

يقف خادم Go بين الإنترنت و PHP لديك. وحدوده هي ما يمنع قلة من العملاء السيئين من استنزافه كله:

| الإعداد | ما يمنعه | اضبطه على |
|---|---|---|
| `timeouts(header: 10)` | عميل يرسل ترويساته بايتًا بعد بايت (slowloris) | مفعّل افتراضيًا |
| `timeouts(idle: 120)` | اتصالات تُفتح ثم تُترك | مفعّل افتراضيًا |
| `timeouts(read: 30)` | محتوى لا ينتهي | أطول رفع تقبله |
| `timeouts(write: 60)` | عميل لا يقرأ الرد أبدًا | زمن أكبر تنزيل |
| `Middleware::timeout(30)` | طلب يعمل أو ينتظر مدة أطول من اللازم | أبطأ صفحاتك، مع هامش؛ ويتلقى العميل 504 |
| `post_max_size` و `upload_max_filesize` في `php.ini` | المحتويات الكبيرة وعمليات الرفع الكبيرة (8 MB و2 MB افتراضيًا) | ما تحتاجه نماذجك |
| `maxBodies(256 << 20)` | محتويات كبيرة كثيرة في وقت واحد تلتهم الذاكرة | ما يستطيع الجهاز تخصيصه |

المسارات التي تبثّ تدفقات (Server-Sent Events و WebSockets) تأخذ `->noTimeout()`. ارفع حدود المحتوى في ملف `php.ini` خاص بك: انسخه إلى الصورة وابدأ بـ `serve server.php --php-ini /app/php.ini`، أو اضبط `PHPRC`. كل ما يتعلق بالمحتويات والمسارات والترويسات التي تصل إلى PHP: [خادم HTTP](../http-server.md).

## 4. كم خيطًا

`$app->threads()` (أو `--threads`) هو عدد خيوط الطلبات في PHP؛ والافتراضي خيط لكل نواة في وحدة المعالجة المركزية (CPU).

- **وضع Fiber**: يحمل خيط واحد طلبات كثيرة، فتتبع الخيوط وحدة المعالجة لا الحركة. الافتراضي صحيح؛ وزيادة قليلة (1.5 لكل نواة) قد تفيد عندما تحسب بعض الطلبات على فترات طويلة.
- **الوضع المعزول والوضع الكلاسيكي**: يعالج الخيط طلبًا واحدًا في كل مرة، فعدد الخيوط هو عدد الطلبات التي تعمل في وقت واحد. الطلبات التي تنتظر قاعدة البيانات لا تستهلك وحدة المعالجة، فابدأ بنحو 4 لكل نواة وراقب أبطأ الطلبات (p99 في المقاييس) أثناء رفع العدد.

`$app->offloadThreads()` مخصص لمهام `offload()`، وافتراضيها خيط لكل نواة. لكل خيط `memory_limit` خاص به، فيحتاج الجهاز في أسوأ الأحوال إلى نحو عدد الخيوط مضروبًا في `memory_limit`.

أعد تدوير الخيوط إذا كان تطبيقك أو أحد الامتدادات يسرّب الذاكرة:

```php
$app->maxRequests(10_000)->maxMemory('256M');
```

يُستبدل الخيط الذي تجاوز حدًّا بخيط جديد بعد انتهاء طلباته؛ ولا يُقطع أي منها. يشرح [إشراف الخيوط](../supervision.md) ما يحدث عند الخطأ القاتل وكيف يتوقف الخادم.

## 5. عمليات نشر لا تُسقط شيئًا

للشيفرة الجديدة: ابنِ صورة جديدة واستبدل الحاوية. عند `SIGTERM` (أي `docker stop`) يتوقف Cairo عن قبول الاتصالات وينتظر الطلبات الجارية، 30 ثانية افتراضيًا (`--grace`). ومع وجود موازن أحمال أمامه، أخبره أولًا:

```sh
docker run ... my-app serve server.php --drain 5s
```

لمدة 5 ثوانٍ يردّ فحص الجاهزية (`/readyz` على منفذ المراقبة) بـ 503 بينما تظل الطلبات تُخدَم، فيتوقف الموازن عن الإرسال قبل أن تُغلق الاتصالات. اجعل المهلة الزمنية لإيقاف الحاوية أطول من `--drain` مضافًا إليه `--grace`.

على خادم تحدّثه في مكانه، تبدّل إشارة إعادة التحميل الشيفرة من دون إعادة تشغيل: `kill -USR1 <pid>`. يُستبدل كل خيط بآخر يحمل الشيفرة الجديدة، ربعًا في كل مرة، والشيفرة التي يفشل تحميلها لا تستبدل شيئًا. راجع [إعادة تحميل الشيفرة](../reload.md).

## 6. قائمة التحقق

- [ ] الصورة مثبّتة على إصدار فرعي، وتعمل بالمستخدم `cairo`.
- [ ] HTTPS: `autoTls()` أو `tls()`، أو TLS ينهيه الوكيل لديك.
- [ ] `Middleware::timeout()` على كل خادم؛ و `noTimeout()` على التدفقات فقط.
- [ ] حدود المحتوى في `php.ini` تناسب نماذجك؛ و `maxBodies()` يناسب الذاكرة.
- [ ] `metrics()` و `health()` على عنوان خاص، لا على المنفذ العام أبدًا.
- [ ] gRPC: `->reflection()` فقط حيث لا تكون الواجهة عامة؛ و `tls()` على منفذ عام.
- [ ] يبقى `opcache` مفعّلًا (وهو كذلك في الصورة)، و `display_errors` معطّلًا (تذهب الأخطاء إلى السجل، لا إلى العملاء أبدًا).
- [ ] الأسرار تأتي من البيئة، لا من ملفات في الصورة.
- [ ] مُشرف يعيد تشغيل العملية: `--restart` في Docker، أو Kubernetes، أو systemd. تحمل عملية واحدة خيوطًا كثيرة، وانهيار في امتداد C يُسقطها كلها.
- [ ] السجلات: يكتب Cairo أسطرًا منظّمة إلى stderr؛ اجمعها.

## إلى أين تتجه بعد ذلك

- شاهد ما يفعله في الإنتاج: [راقبه](observe.md).
- التفاصيل: [Docker](../docker.md)، و[HTTPS و HTTP/2](../https.md)، و[خادم HTTP](../http-server.md)، و[إشراف الخيوط](../supervision.md)، و[إعادة تحميل الشيفرة](../reload.md).
