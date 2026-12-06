# إضافة امتدادات PHP

يحتوي الملف التنفيذي الافتراضي للإصدار على مجموعة ثابتة من الامتدادات
([البناء](building.md)). ولا يستطيع تحميل المزيد في وقت التشغيل: فهو
برنامج ثابت، والبرنامج الثابت على musl لا يملك `dlopen()`. وهناك ثلاث
طرق لمنح التطبيق الامتدادات التي يحتاجها، وكل منها يستخدم أدوات PHP المعتادة:

| | الصورة الأصلية | الملف التنفيذي glibc | ملف تنفيذي ثابت خاص بك |
|---|---|---|---|
| ما هي | Cairo مبني على PHP الخاص بصورة `php` الرسمية | الملف التنفيذي للإصدار، مرتبط بـ glibc، ويحمّل الامتدادات | الملف التنفيذي الثابت مع امتدادات أكثر مبنية فيه |
| كيف تضيف امتدادًا | `docker-php-ext-install` أو `pecl install` أو `install-php-extensions` في Dockerfile الخاص بك، كما في أي صورة `php` | `phpize` و `./configure` و `make install` مع حزمته | وسائط البناء، ثم بناء واحد |
| يعمل على | Docker (Debian trixie) | أي Linux فيه glibc 2.36 أو أحدث | أي Linux، و `FROM scratch` أيضًا |
| الامتدادات | مشتركة (`.so`)، تُحمَّل عند البدء كما في PHP | مشتركة (`.so`)، تُحمَّل عند البدء كما في PHP | مدمجة فيه |

اختر الصورة الأصلية عندما يحتاج التطبيق إلى امتدادات ويعمل في
حاوية. واختر الملف التنفيذي glibc على خادم أو جهاز افتراضي، أو في صورة
خاصة بك. واختر ملفًا تنفيذيًا ثابتًا خاصًا بك عندما يجب أن يكون ملفًا واحدًا من دون libc.

أيًّا كان ما تستخدمه، يجب أن يُبنى الامتداد لإصدار PHP (يذكر إصدار PECL
ما يدعمه) وأن يكون آمنًا للخيوط: فـ Cairo يشغّل PHP في خيوط.
والامتداد الذي يفتح مقابسه الخاصة يحجب خيط PHP
أثناء انتظاره، في وضع Fiber، ما لم يكن في قائمة Cairo. والشائعة
منها (memcached و مُشغّل MongoDB و amqp وغيرها)
[تُسرد بعد تحميلها](nonblocking.md#extensions-that-are-listed-once-they-are-loaded)،
ويسرد التطبيق أي امتداد آخر بـ [`nonBlocking()`](nonblocking.md).
يستعرضها [المستوى الذي يستطيع كل امتداد بلوغه](extension-levels.md)
واحدًا واحدًا.

## الصورة الأصلية

الصورة `ghcr.io/cairophp/cairo` مع `-trixie` في آخر الوسم هي Cairo مبني على
صورة [`php`](https://hub.docker.com/_/php) الرسمية لإصدار PHP نفسه:
`php:8.4-zts-trixie` لـ PHP 8.4، و `php:8.6-cli-trixie` لـ 8.6 (صور 8.6
آمنة للخيوط). إن PHP فيها، ومجلد php.ini، وأدواتها هي ما في صورة `php`،
لذا يُضاف الامتداد بالطريقة التي توثّقها صورة `php`:

```dockerfile
FROM ghcr.io/cairophp/cairo:0.13-php8.5-trixie
USER root
RUN docker-php-ext-install pdo_mysql intl \
    && pecl install redis \
    && docker-php-ext-enable redis
USER cairo
COPY --chown=cairo:cairo . /app
```

يحتاج التثبيت إلى root، وتعمل الصورة بالمستخدم `cairo` (uid 1000): انتقل إلى
root من أجله ثم عُد. يسرد `cairo php -m` ما هو محمّل،
وتحمّل خيوط الخادم الامتدادات نفسها.

| الوسم | ما الذي يتبعه |
|---|---|
| `0.13.3-php8.4-trixie` | ذلك الإصدار مع PHP 8.4، ولا يتحرك أبدًا |
| `0.13-php8.4-trixie` | أحدث `0.13.x` مع PHP 8.4 |
| `php8.4-trixie` | أحدث إصدار مع PHP 8.4 |
| `0.13-trixie`، `trixie` | الأمر نفسه، مع أحدث PHP |

الأمر نفسه ينطبق على `php8.3` و `php8.5` و `php8.6`. وتبدأ الصورة كما تبدأ
صورة Alpine ([Docker](docker.md#an-image-for-your-app)): تشغّل
`cairo serve server.php` في `/app`، بالمستخدم `cairo`. و `php` فيها هو
سطر أوامر صورة `php` الخاص بها، لا سطر أوامر Cairo: شغّل أوامر التطبيق بـ
`cairo php`، كما في `docker run --rm my-app php artisan migrate`، حيث `php`
هو الوسيط الذي يأخذه `cairo` الخاص بالصورة.

صورة `php` فيها امتدادات أقل من الملف التنفيذي للإصدار. فيها
opcache (يحمّله Cairo) و curl و openssl و sodium و PDO مع SQLite، لكن ليس فيها
mbstring ولا intl ولا gd ولا zip ولا bcmath ولا pcntl ولا mysqli ولا PDO MySQL إلى أن تضيفها؛
وتضيف الصورة الأصلية لـ Cairo `pdo_pgsql`. ويسرد `cairo php -m` ما في صورتك.

## الملف التنفيذي glibc

لكل إصدار، بجانب الملفات التنفيذية الثابتة، ملف لـ glibc لكل إصدار PHP
ولكل معمارية: `cairo-php8.5-linux-amd64-gnu` وهكذا،
و `cairo-linux-amd64-gnu` مع أحدث PHP. وفيه PHP نفسه والامتدادات نفسها التي في
الملف التنفيذي الثابت، وهو ثابت أيضًا عدا glibc، التي
يستخدمها من النظام: وهذا ما يتيح له تحميل امتداد. ويحتاج إلى
glibc 2.36 أو أحدث (Debian 12 و Ubuntu 24.04 و RHEL 10 وتوزيعات
زمنها)، ويعمل على أي منها.

يجب أن يُبنى الامتداد لإصدار PHP هذا بالضبط، لذا يحتوي الإصدار على حزمة
بجانب كل ملف glibc تنفيذي، `cairo-php8.5-linux-amd64-gnu-dev.tar.gz`: وفيها
ترويسات PHP هذا و `php-config` و `phpize`، وتُفكّ في `/opt/cairo/php8.5`.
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

يضع `make install` ملف `.so` في مجلد امتدادات الحزمة، حيث
يجده `extension=redis` بالاسم؛ ويعمل المسار المطلق من أي مكان.
ولتحميله في كل مكان، في الخوادم وفي `cairo php`، ضع `extension=redis`
في `/opt/cairo/php8.5/lib/php.ini`، وهو php.ini الذي يقرؤه الملف التنفيذي عندما لا يُسمّى
غيره. أما غيره فيُحدَّد بـ `--php-ini` أو `CAIRO_PHP_INI`
([إعدادات PHP](building.md)). ولا يقرأ الملف التنفيذي أبدًا ملف
php.ini الخاص بـ PHP الموجود في النظام.

المكتبة التي يرتبط بها الامتداد (مثل ImageMagick في imagick) هي
مكتبة النظام، كما في أي امتداد. أما المكتبة الموجودة داخل الملف التنفيذي أيضًا،
مثل OpenSSL أو libxml2، فهي مكتبة الملف التنفيذي للامتداد كذلك: وقد يفشل
امتداد بُني على إصدار رئيسي آخر منها. ويبني CI
الملف التنفيذي glibc لكل إصدار PHP ولكل معمارية، ويبني shmop بحزمته،
ويحمّله في `cairo php` وفي خادم.

## ملف تنفيذي ثابت بامتدادات أكثر

يأخذ `Dockerfile.static` في مستودع Cairo ثلاثة وسائط بناء:

| الوسيط | ما يضيفه |
|---|---|
| `EXTRA_EXTENSIONS` | خيارات `configure` في PHP: امتدادات PHP نفسها المعطّلة افتراضيًا (`--enable-shmop`، `--with-xsl`)، وخيار كل حزمة PECL أدناه |
| `PECL_EXTENSIONS` | حزم PECL بصيغة `name-version` (`apcu-5.1.28`)، تُجلب من pecl.php.net إلى مصادر PHP وتُبنى فيه |
| `APK_PACKAGES` | حزم Alpine التي يحتاجها البناء لها: حزم `-dev` و `-static` لمكتباتها |

```sh
git clone https://github.com/cairophp/cairo && cd cairo
docker build -f Dockerfile.static --output dist \
  --build-arg PHP_VERSION=8.5.13 \
  --build-arg PECL_EXTENSIONS="apcu-5.1.28" \
  --build-arg EXTRA_EXTENSIONS="--enable-apcu --enable-shmop" .
./dist/cairo php -m
```

حزمة PECL تُبنى مدمجة، لذا تحتاج إلى الإصدار الذي يُبنى مع ذلك
PHP؛ و APCu 5.1.28، وهو الأحدث، لا يُبنى مع PHP 8.6 بعد. والمكتبة التي ترتبط بها
يجب أن يكون لها بناء ثابت على Alpine. ويبني CI ملفًا تنفيذيًا فيه APCu و
shmop ويستخدم الاثنين.

ثم يكون `dist/cairo` ملفًا تنفيذيًا مثل ملف الإصدار، وامتداداتك فيه:
ضعه في صورتك كما تفعل الصورة الرسمية (`COPY dist/cairo
/usr/local/bin/cairo` على Alpine، أو `FROM scratch`).
