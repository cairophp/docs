# البناء

يرتبط Cairo بمكتبة libphp آمنة للخيوط (ZTS)، مبنية بالخيار `--enable-embed`
لإنتاج المكتبة، ويشغّل PHP بوصفه واجهة SAPI خاصة به: القيمة `PHP_SAPI` هي `cairo`.

```sh
make php            # builds PHP 8.3 (ZTS, embed) into /opt/php-zts
make build          # bin/cairo
make test           # unit + end-to-end tests (set CAIRO_TEST_MYSQL to include PDO MySQL)
make run            # serves examples/greeter
```

أو باستخدام Docker: `docker build -t cairo . && docker run -p 8080:8080 -p 9000:9000 cairo`.

يبني `make php` PHP مع opcache والامتدادات التي تتوقعها معظم
التطبيقات: mbstring و intl و openssl و sodium و zip و gd (JPEG و WebP و FreeType) و bcmath و
gmp و calendar و exif و sockets و pcntl ([للسكربتات](cli.md#signals)) و iconv و zlib و bz2 و curl و PDO مع MySQL و SQLite و
mysqli و sqlite3، والامتدادات الافتراضية في PHP (ctype و dom و fileinfo و filter و json و
session و simplexml و tokenizer و xml وبقيتها). ويسرد `scripts/build-php.sh`
حزم النظام التي تحتاجها.

يُحمَّل Opcache بوصفه امتداد Zend عند بدء التشغيل، لذا تُترجَم السكربتات مرة واحدة
لكل عملية وتتشاركها كل خيوط PHP. وهو لا يقبل واجهة SAPI الخاصة بـ cairo
باسمها، لذا يقدّم Cairo نفسه باسم آخر فقط أثناء بدء opcache؛
وتبقى `PHP_SAPI` هي `cairo`. وتسري إعدادات ini المعتادة له، ويستبعده `CAIRO_OPCACHE=0`.

ويفعّل الخادم أيضًا JIT الخاص بـ opcache حيثما كان مبنيًا في PHP، مع
`opcache.jit = tracing` و `opcache.jit_buffer_size = 64M`. يترك PHP 8.4 وما
بعده JIT معطّلًا افتراضيًا، لكن الخادم الذي يشغّل الشيفرة نفسها
لساعات يستفيد منه: خدم Laravel عبر Octane في الوضع المعزول 12% طلبات
أكثر، وخدم طلب API حقيقي 5 إلى 12% أكثر، مقابل 11 إلى 24 MB ذاكرة إضافية.
وهذه قيم افتراضية: فملف `php.ini` الذي يضبط أيًّا من السطرين يحتفظ بقيمته، لذا
فإن `opcache.jit = disable` يعطّله. والملف التنفيذي الثابت قبل PHP 8.5 لا يحتوي
JIT (انظر أدناه)، ويترك `cairo php` opcache لـ `opcache.enable_cli` كما
يفعل PHP. والامتداد الذي يستبدل `zend_execute_ex()`، مثل بعض
أدوات التحليل، يجعل opcache يعطّل JIT ويسجّل تحذيرًا؛ اضبط
`opcache.jit = disable` لإسكات ذلك.

تأتي إعدادات PHP من ملف php.ini: `cairo serve --php-ini FILE` (أو
`CAIRO_PHP_INI`، أو `PHPRC`)، وإلا فبحث PHP نفسه، ولا يكون المجلد الحالي أبدًا.
ومن دونه، تُسجَّل الأخطاء ولا تُعرض. وتذهب أسطر سجل PHP
(الأخطاء والتحذيرات و `error_log()`) إلى مسجّل Cairo مع `source=php`،
ما لم يسمّ `error_log` ملفًا. ويبقى `max_execution_time` و `max_input_time`
معطّلين مهما قال ini، لأن كل خيط PHP يشغّل طلبًا طويلًا واحدًا؛
وتأتي مهل الطلبات من `Middleware::timeout()` ومهل gRPC. و `dl()`
غير متاحة. وهناك إعداد يستحق الإضافة للتطبيقات التي تستخدم MySQL:
[`mysqlnd.collect_statistics = 0`](mysql.md#recommended-turn-off-mysqlnds-statistics).

المتطلبات: Go 1.27+، وسلسلة أدوات C، وحزم -dev المسرودة في `scripts/build-php.sh`، و PHP 8.1 أو أحدث (Fibers).

## ملف تنفيذي ثابت واحد

```sh
make static         # docker build -f Dockerfile.static --output dist .
./dist/cairo serve server.php
```

يحتوي `dist/cairo` على Cairo و PHP وكل امتداد مذكور أعلاه، مرتبطة مع musl
من دون أي مكتبات مشتركة، لذا يعمل على أي Linux بمعمارية وحدة المعالجة المركزية (CPU) نفسها،
بما في ذلك الصور `FROM scratch`. ويستخدم PHP 8.6 مع opcache
مدمج فيه؛ مرّر `--build-arg PHP_VERSION=8.4.28` لاستخدام PHP آخر، 8.3 أو أحدث.
قبل PHP 8.5 لا يمكن بناء opcache إلا بوصفه امتدادًا مشتركًا، لا يستطيع الملف
التنفيذي الثابت تحميله، لذا يرقّع البناء PHP ليبنيه مدمجًا فيه،
بترقيعات [static-php-cli](https://github.com/crazywhalecc/static-php-cli)،
ويترك JIT خارجه. ويبنيه CI مع كل إصدار PHP تشحنه الإصدارات
ويشغّل الاختبارات الشاملة على كل منها.
يؤدي `scripts/build-static.sh` العمل ويعمل أيضًا خارج Docker على Alpine.
لا يستطيع الملف التنفيذي تحميل امتدادات في وقت التشغيل، لكن البناء يستطيع إضافة المزيد
([ملف تنفيذي ثابت بامتدادات أكثر](extensions.md#a-static-binary-with-more-extensions)).
ويبني `docker build -f Dockerfile.gnu --output dist .` الملف التنفيذي نفسه
على Debian 12 مع ترك glibc مشتركة، فيحمّل الامتدادات، ومعه حزمة
بناء الامتدادات `dist/cairo-dev.tar.gz` ([ملف glibc التنفيذي](extensions.md#the-glibc-binary)).
يربط كلا البناءين [مركز Mercure](mercure.md)، المرخّص بـ AGPL-3.0؛
و `make build TAGS=nomercure` و `--build-arg CAIRO_TAGS=nomercure`
[يستبعدانه](mercure.md#a-binary-without-the-hub).
يستغرق البناء الأول نحو 15 دقيقة، وأغلبها لـ ICU و PHP. ويحتفظ Docker
بهما في طبقة خاصة، لذا لا تُبنى في البناءات اللاحقة إلا Cairo، إلى أن
يتغير `PHP_VERSION` أو السكربت. وخارج Docker، اضبط `WORK` على مجلد
ثابت للحصول على الأثر نفسه.
