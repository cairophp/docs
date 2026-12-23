# إضافة امتدادات PHP

يحتوي الملف التنفيذي الافتراضي للإصدار على مجموعة ثابتة من الامتدادات
([البناء](building.md)). ولا يستطيع تحميل المزيد وقت التشغيل: فهو برنامج ثابت،
والبرنامج الثابت على musl لا يملك `dlopen()`. وهناك ثلاث طرق لمنح التطبيق
الامتدادات التي يحتاجها، ولكل منها أدوات PHP الخاصة بها:

| | الصورة الأصلية | الملف التنفيذي glibc | ملف تنفيذي ثابت خاص بك |
|---|---|---|---|
| ما هو | Cairo مبني على PHP الخاص بصورة `php` الرسمية | ملف الإصدار التنفيذي، مرتبط بـ glibc، ويحمّل الامتدادات | الملف التنفيذي الثابت مع امتدادات أكثر مدمجة فيه |
| كيف تضيف امتدادًا | `docker-php-ext-install` أو `pecl install` أو `install-php-extensions` في Dockerfile الخاص بك، كما في أي صورة `php` | `phpize` و `./configure` و `make install` مع حزمته | `cairo ext add` ثم `cairo build`، مع صورة البناء |
| يعمل على | Docker (Debian trixie) | أي Linux فيه glibc 2.36 أو أحدث | أي Linux، و `FROM scratch` أيضًا |
| الامتدادات | مشتركة (`.so`)، تُحمَّل عند البدء كما في PHP | مشتركة (`.so`)، تُحمَّل عند البدء كما في PHP | مرتبطة داخل الملف التنفيذي |

اختر الصورة الأصلية عندما يحتاج التطبيق إلى امتدادات ويعمل في حاوية. واختر
الملف التنفيذي glibc على خادم أو جهاز افتراضي، أو في صورة خاصة بك. واختر
ملفًا تنفيذيًا ثابتًا خاصًا بك عندما يجب أن يكون ملفًا واحدًا بلا libc.

أيًّا كانت الطريقة، يجب أن يُبنى الامتداد لإصدار PHP المستخدم (يذكر إصدار PECL
ما يدعمه)، وأن يكون آمنًا للخيوط: فـ Cairo يشغّل PHP في خيوط. والامتداد الذي
يفتح مقابسه الخاصة يحجب خيط PHP أثناء انتظاره، في وضع Fiber، ما لم يكن في
قائمة Cairo. والشائع منها (memcached ومُشغّل MongoDB وamqp وغيرها)
[يُسرد بعد تحميله](nonblocking.md#extensions-that-are-listed-once-they-are-loaded)،
ويسرد التطبيق أي امتداد آخر بـ [`nonBlocking()`](nonblocking.md).
ويستعرض [المستوى الذي يمكن لكل امتداد بلوغه](extension-levels.md) الامتدادات
واحدًا واحدًا. ولأداة التتبع أو أداة قياس الأداء صفحة خاصة بها:
[Datadog وامتدادات التتبع الأخرى](datadog.md).

## الصورة الأصلية

الصورة `ghcr.io/cairophp/cairo` مع `-trixie` في آخر الوسم هي Cairo مبني على
صورة [`php`](https://hub.docker.com/_/php) الرسمية لإصدار PHP نفسه:
`php:8.4-zts-trixie` لـ PHP 8.4، و `php:8.6-cli-trixie` لـ 8.6 (صور 8.6
آمنة للخيوط). إن PHP فيها، ومجلد php.ini، وأدواتها هي ما في صورة `php`،
لذا تُضاف الامتدادات بالطريقة التي توثّقها صورة `php`:

```dockerfile
FROM ghcr.io/cairophp/cairo:0.18-php8.5-trixie
USER root
RUN docker-php-ext-install pdo_mysql intl \
    && pecl install redis \
    && docker-php-ext-enable redis
USER cairo
COPY --chown=cairo:cairo . /app
```

يحتاج التثبيت إلى صلاحيات root، وتعمل الصورة بالمستخدم `cairo` (uid 1000):
انتقل إلى root من أجل التثبيت ثم عُد. يسرد `cairo php -m` ما هو محمّل،
وتحمّل خيوط الخادم الامتدادات نفسها.

| الوسم | ما الذي يتبعه |
|---|---|
| `0.18.0-php8.4-trixie` | ذلك الإصدار مع PHP 8.4، ولا يتغير أبدًا |
| `0.18-php8.4-trixie` | أحدث `0.18.x` مع PHP 8.4 |
| `php8.4-trixie` | أحدث إصدار مع PHP 8.4 |
| `0.18-trixie`، `trixie` | الأمر نفسه، مع أحدث PHP |

والأمر نفسه ينطبق على `php8.3` و `php8.5` و `php8.6`. وتبدأ الصورة كما تبدأ
صورة Alpine ([Docker](docker.md#an-image-for-your-app)): تشغّل
`cairo serve server.php` في `/app`، بالمستخدم `cairo`. و `php` فيها هو سطر
أوامر صورة `php` نفسها، لا سطر أوامر Cairo: شغّل أوامر التطبيق بـ
`cairo php`، كما في `docker run --rm my-app php artisan migrate`، حيث `php`
هو الوسيط الذي يتلقّاه `cairo` الموجود في الصورة.

تحتوي صورة `php` على امتدادات أقل من الملف التنفيذي للإصدار. فيها opcache
(يحمّله Cairo) و curl و openssl و sodium و PDO مع SQLite، لكنها لا تحتوي على
mbstring و intl و gd و zip و bcmath و pcntl و mysqli و PDO MySQL إلى أن تضيفها؛
وتضيف الصورة الأصلية لـ Cairo الامتداد `pdo_pgsql`. ويسرد `cairo php -m`
ما في صورتك.

## الملف التنفيذي glibc

لكل إصدار، إلى جانب الملفات التنفيذية الثابتة، ملف لـ glibc لكل إصدار PHP
ولكل معمارية: `cairo-php8.5-linux-amd64-gnu` وهكذا، و `cairo-linux-amd64-gnu`
مع أحدث PHP. وفيه PHP نفسه والامتدادات نفسها الموجودة في الملف التنفيذي الثابت،
وهو ثابت أيضًا باستثناء glibc، التي يستخدمها من النظام: وهذا ما يتيح له تحميل
الامتدادات. ويحتاج إلى glibc 2.36 أو أحدث (Debian 12 و Ubuntu 24.04 و RHEL 10
والتوزيعات التي صدرت في زمنها)، ويعمل على أيٍّ منها.

يجب أن يُبنى الامتداد لإصدار PHP المحدد بالضبط، لذا يأتي مع كل ملف glibc تنفيذي
حزمة تطوير خاصة به، مثل `cairo-php8.5-linux-amd64-gnu-dev.tar.gz`: وفيها ترويسات
ذلك الإصدار من PHP و `php-config` و `phpize`، وتُفكّ في `/opt/cairo/php8.5`.
ويثبّت `install.sh` الاثنين:

```sh
curl -fsSL https://raw.githubusercontent.com/cairophp/cairo/main/install.sh | CAIRO_LIBC=gnu CAIRO_PHP=8.5 bash
```

ثم ابنِ الامتداد من مصدره، كما في أي PHP، باستخدام `phpize` و `php-config`
الموجودين في الحزمة (يحتاج البناء إلى مترجم C و autoconf):

```sh
curl -fsSL https://pecl.php.net/get/redis | tar -xz && cd redis-*/
/opt/cairo/php8.5/bin/phpize
./configure --with-php-config=/opt/cairo/php8.5/bin/php-config
make && sudo make install       # into /opt/cairo/php8.5/lib/php/extensions/...
cairo php -d extension=redis -m | grep redis
```

يضع `make install` ملف `.so` في مجلد الامتدادات الخاص بالحزمة، حيث يجده
`extension=redis` بالاسم؛ ويعمل المسار المطلق من أي مكان. ولتحميله في كل مكان،
في الخوادم وفي `cairo php`، ضع `extension=redis` في
`/opt/cairo/php8.5/lib/php.ini`، وهو php.ini الذي يقرؤه الملف التنفيذي عندما
لا يُحدَّد غيره. ويُحدَّد ملف آخر بـ `--php-ini` أو `CAIRO_PHP_INI`
([إعدادات PHP](building.md)). ولا يقرأ الملف التنفيذي أبدًا php.ini الخاص
بـ PHP المثبّت في النظام.

المكتبة التي يرتبط بها الامتداد (مثل ImageMagick في imagick، على سبيل المثال)
هي مكتبة النظام، كما في أي امتداد. أما المكتبة الموجودة داخل الملف التنفيذي
أيضًا، مثل OpenSSL أو libxml2، فهي مكتبة الملف التنفيذي للامتداد كذلك: وقد يفشل
امتداد بُني على إصدار رئيسي آخر منها. ويبني CI الملف التنفيذي glibc لكل إصدار
PHP ولكل معمارية، ويبني shmop بحزمته، ويحمّله في `cairo php` وفي خادم.

## ملف تنفيذي ثابت بامتدادات أكثر

يبني [cairo CLI](cairo-cli.md#extensions-and-native-functions) ملفًا تنفيذيًا
لتطبيق ما. فهو يثبّت كل امتداد في `cairo.lock` عند إضافته، ثم يترجم
`cairo build` الامتدادات داخل الملف التنفيذي الثابت للإصدار:

```sh
cairo ext add soap                       # PHP's own
cairo ext add --pecl mailparse           # from PECL
cairo ext add --pie phpredis/phpredis    # a PIE package of Packagist's
cairo ext add --folder ext/billing       # an extension in a folder of the app
cairo build                              # .cairo/bin/cairo-runtime
cairo docker --scratch                   # an image of the binary and the app alone
```

يعمل البناء في صورة البناء الخاصة بالإصدار، وفيها PHP ومكتباته مبنية مسبقًا:
فهو يترجم الامتدادات ويربط الملف التنفيذي، ولا يُعاد بناء PHP. ويُبنى كل امتداد
كما يبني PHP امتداداته (phpize، ثم configure بالخيارات التي يعلنها)، كوحدة
من الملف التنفيذي، بالترتيب الذي يسرده ملف القفل. ويتوقف البناء إذا عرّف أحد
الامتدادات اسمًا يعرّفه الملف التنفيذي أو امتداد آخر، لأن الرابط (linker)
سيحسم ذلك بأخذ أحدهما. ثم يُشغَّل الملف التنفيذي: يجب أن يسرد `php -m` وحدات
الإصدار والوحدات المضافة تمامًا، ويجيب كل امتداد على `php --ri`، ويبدأ الخادم
على أربعة خيوط. ويذكر `cairo version` كل امتداد مع ما ثبّته.

ما الذي يحمي منه البناء:

- **مصدر لا يطابق تثبيته.** تُتحقق أرشيفات PECL من SHA-256 الخاص بها، وتُتحقق
  حزم PIE من hash ملفات الـ commit الخاص بها، وتُتحقق مصادر PHP نفسها من
  SHA-256 الذي ينشره php.net؛ ويُفكّ الأرشيف داخل مجلده الخاص، من دون روابط
  ومع حدود للأحجام.
- **شيفرة مدير الحزم.** يقرأ Cairo بيانات Packagist بنفسه، ولا يشغّل PIE ولا pecl.
  وقبل أي تنزيل يرفض امتداد Zend (مثل Xdebug: فـ[الصورة الأصلية](#the-native-image) و[الملف التنفيذي glibc](#the-glibc-binary)
  يحمّلانه كملف)، وأي حزمة ليست thread-safe، أو ليست لنظام Linux، أو لا
  تطابق PHP في التطبيق، وأي حزمة لا تُوزَّع إلا كملفات ثنائية.
- **بناء امتداد يصل إلى الخارج.** تُجلب المصادر في خطوة واحدة؛ ويعمل `configure`
  و `make` في الخطوة التالية من دون شبكة، كمستخدم لا يستطيع تغيير PHP أو مكتباته.
- **قراءة البناء للتطبيق.** يُرسل إلى Docker التثبيتات والمجلدات التي يسمّيها
  `build:`: لا `.env` ولا `.git`.
- **الثغرات المعروفة.** تُطبع استشارات Packagist الخاصة بحزم PIE المثبّتة؛
  ويرفض `--strict` البناء إذا وُجدت واحدة. ولا تنشر PECL أي استشارات.

ويحتاج المكتبة التي يرتبط بها الامتداد إلى نسختها الثابتة على Alpine: سمِّ
حزمها في `build.apk` من `cairo.yml` (`zstd-dev` و `zstd-static`). والامتداد
الذي لا تتوفر لمكتبته نسخة ثابتة هناك ينتقل إلى الصورة الأصلية بدلًا من ذلك:
إذ يبني `cairo build --debian` التثبيتات نفسها عليها.

بدون CLI، تأخذ أداة البناء ملف `cairo.lock` بنفسها، في الخطوتين نفسيهما:

```dockerfile
FROM ghcr.io/cairophp/cairo-builder:0.19-php8.6 AS build
COPY cairo.lock /app/cairo.lock
COPY ext/ /app/ext/
USER builder
RUN ["cairo-build", "fetch", "--extensions", "/app/cairo.lock"]
RUN --network=none ["cairo-build", "--extensions", "/app/cairo.lock", "-o", "/work/out/cairo"]
```

يقبل `cairo-build fetch` الوسائط نفسها التي يقبلها البناء، من دون `-o`، ويقوم
بكل ما يحتاج إلى الشبكة. ويضيف `--with` و `--with-rust`
[دوالًا أصلية](native-functions.md#building-a-binary-with-your-functions) إلى
الخطوتين. ولا تملك أداة بناء Cairo 0.18 وما قبله الخيار `--extensions`.

### باستخدام Dockerfile.static

يبني `Dockerfile.static` في مستودع Cairo PHP من جديد، مع امتدادات أكثر فيه،
وذلك من ثلاثة وسائط بناء. وهذه الطريقة بطيئة: يُترجم PHP مرة أخرى، وتُترجم
مكتباته كذلك في المرة الأولى (نحو ربع ساعة على أربعة أنوية). وهي للملف التنفيذي
الذي تريده خارج التطبيق:

| الوسيط | ما يضيفه |
|---|---|
| `EXTRA_EXTENSIONS` | خيارات `configure` في PHP: امتدادات PHP نفسها المعطّلة افتراضيًا (`--enable-shmop`، `--with-xsl`)، وخيار كل حزمة PECL أدناه |
| `PECL_EXTENSIONS` | حزم PECL بصيغة `name-version=sha256`، مع SHA-256 لأرشيف الحزمة (`apcu-5.1.28=ca9c1820…`)، تُجلب من pecl.php.net وتُتحقق وتُبنى ضمن مصادر PHP. يعطيه `sha256sum` لملف `.tgz` من `https://pecl.php.net/get/apcu-5.1.28.tgz`؛ والحزمة التي لا قيمة لها أو تكون قيمتها مختلفة توقف البناء |
| `APK_PACKAGES` | حزم Alpine التي يحتاجها البناء لهذه الحزم: حزم `-dev` و `-static` لمكتباتها |

```sh
git clone https://github.com/cairophp/cairo && cd cairo
docker build -f Dockerfile.static --output dist \
  --build-arg PHP_VERSION=8.5.13 \
  --build-arg PECL_EXTENSIONS="apcu-5.1.28=ca9c1820810a168786f8048a4c3f8c9e3fd941407ad1553259fb2e30b5f057bf" \
  --build-arg EXTRA_EXTENSIONS="--enable-apcu --enable-shmop" .
./dist/cairo php -m
```

تُبنى حزمة PECL مدمجة، لذا تحتاج إلى الإصدار الذي يُبنى مع PHP ذلك؛ و APCu
5.1.28، وهو الأحدث، لا يُبنى مع PHP 8.6 بعد. ويجب أن تكون للمكتبة التي تربطها
نسخة ثابتة على Alpine. ويبني CI ملفًا تنفيذيًا فيه APCu و shmop ويستخدم الاثنين.

ثم يكون `dist/cairo` ملفًا تنفيذيًا مثل ملف الإصدار، وفيه امتداداتك: ضعه في
صورتك كما تفعل الصورة الرسمية (`COPY dist/cairo /usr/local/bin/cairo` على
Alpine، أو `FROM scratch`).
