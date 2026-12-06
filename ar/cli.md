# سطر أوامر PHP

الملف التنفيذي لـ Cairo هو أيضًا سطر أوامر PHP، لذا فإن الجهاز أو الصورة التي فيها
Cairo لا تحتاج إلى PHP ثانٍ لتشغيل `artisan` أو `bin/console` أو Composer أو سكربت
خاص بك:

```sh
cairo php artisan migrate --force
cairo php bin/console cache:clear
cairo php composer.phar install --no-dev
cairo php -r 'echo PHP_VERSION, "\n";'
```

إنه PHP الموجود داخل الملف التنفيذي، بالإصدار والامتدادات والإعدادات نفسها التي
للخادم: ما يستطيع أمر أن يستخدمه، يستطيع طلب أن يستخدمه. وانتظارات PostgreSQL
توقف هنا أيضًا Fiber الخاص بها وحده ([PostgreSQL](postgresql.md)).

## ما يحصل عليه السكربت

يعمل السكربت كما يعمل تحت `php`:

- القيمة `PHP_SAPI` هي `cli`، وهذا ما تسأل عنه أطر العمل لتعرف أنها تعمل في
  طرفية (`runningInConsole()` في Laravel).
- يبدأ `$argv` و `$argc` من السكربت؛ ويتوفر `STDIN` و `STDOUT` و `STDERR`؛
  والمخرجات غير مخزّنة مؤقتًا؛ والأخطاء تظهر؛ ولا يوجد حدّ زمني.
- حالة الخروج هي حالة السكربت: ينهي `exit(3)` الأمر بالحالة 3، وينهيه أي استثناء
  غير ملتقَط أو خطأ قاتل بالحالة 255.
- يُتجاهل السطر الأول إذا بدأ بـ `#!`.
- توجد أصناف `Cairo\`، ويعمل السكربت تحت المجدول في Cairo،
  كما يعمل الطلب. ولا يبدأ أي خادم.

## التزامن في السكربت

أي سكربت يشغّله `cairo php` يستطيع استخدام ما يستخدمه الطلب:
[`async()` و `await()` والقنوات و `select()`](concurrency.md)،
و [Context مع مهلة](context.md)، والانتظارات التي توقف Fiber الخاص بها
وحده. لا حاجة إلى إعلان شيء أو بدء شيء أولًا:

```php
<?php
// report.php
use function Cairo\{async, await, all};

$count = static function (string $sql): int {
    $pdo = new PDO(getenv('DB_DSN'), getenv('DB_USER'), getenv('DB_PASSWORD'));
    return (int) $pdo->query($sql)->fetchColumn();
};

$tasks = [
    'orders' => async(fn () => $count('SELECT count(*) FROM orders')),
    'invoices' => async(fn () => $count('SELECT count(*) FROM invoices')),
    'refunds' => async(fn () => $count('SELECT count(*) FROM refunds')),
];
print_r(await(all($tasks)));   // the three queries run at the same time
```

```sh
cairo php report.php
```

<!-- illustration: mode-cli -->

السكربت نفسه هو Fiber، وهو الأول، وكل `async()` تبدأ Fiber آخر على الخيط
نفسه. و `sleep()` والمقابس و curl و PDO وعملاء `Cairo\` توقف Fiber الذي
ينتظر وتتابع الأخرى عملها: 50 مهمة تنام كل منها ثانية واحدة تنتهي بعد ثانية واحدة،
و 20 مهمة ينفّذ كل منها استعلامًا مدته ثانية واحدة تنتهي بعد نحو ثانية واحدة أيضًا، كل منها على اتصال
خاص بها.

ما يجب أن تعرفه:

- **السكربت الذي لا يبدأ أي مهمة لا يدفع شيئًا.** ما دام السكربت هو Fiber
  الوحيد الذي يمكن أن يعمل، فإن الانتظار يحجب الخيط كما يفعل تحت `php`، من دون
  المرور بالمجدول. ويعمل `artisan` و Composer وسكربتك الخاص
  كما كانت تعمل.
- **تنتهي المهام بانتهاء السكربت.** عندما يصل السكربت إلى نهايته، أو يستدعي
  `exit()`، تُلغى المهام التي لم ينتظرها أحد: ينتهي Context الخاص بها،
  وينتهي معه ما تنتظره. استخدم `await()` لما يجب أن يكتمل.
- **تشغّل `offload()` المهمة في مكانها.** للأمر خيط PHP واحد؛ ومجمّع
  التفريغ هو مجمّع الخادم.
- **متغيرات السكربت هي المتغيرات العامة**، ومكدسه هو قاع تتبّع الاستدعاءات
  (backtrace)، ولديه 16 MiB من المكدس للتكرار العميق. وللمهمة
  `fiber.stack_size` (وهو 2 MiB ما لم تضبطه)، كما في الطلب.
- **دوال الإيقاف والمدمّرات التي تعمل بعد السكربت** تعمل من دون
  مجدول: الانتظار هناك يحجب، و `async()` تشغّل مهمتها حتى نهايتها
  قبل أن تعود.
- **الانتظار الذي لا يستطيع شيء إنهاءه يوقف الأمر.** عندما تكون كل Fibers
  نائمة ولا يمكن لأي مؤقّت أو مقبس أو عملية أن توقظ أحدها (استدعاء `recv()`
  على قناة لا يرسل إليها أحد)، يبلغ Cairo بذلك على الخرج القياسي للأخطاء
  وتكون الحالة 255، بدلًا من أن يتعلّق.

### البرامج التي لها حلقة أحداث خاصة بها

المكتبة التي لها حلقة أحداث خاصة بها لـ Fibers، مثل amphp v3 على
Revolt، توقف Fiber الخاص بالسكربت وتتوقع أن تستأنفه حلقتها الخاصة.
وتحت مجدول Cairo لا شيء يفعل ذلك، فينتهي الأمر بالرسالة
المذكورة أعلاه. شغّل هذا البرنامج خارج المجدول:

```sh
CAIRO_SCHEDULER=off cairo php worker.php
```

عندها يعمل السكربت كما يعمل تحت `php`، من دون Fiber: الانتظارات تحجب، و `async()` تشغّل
مهمتها حتى نهايتها قبل أن تعود، و `Channel` الذي يجب أن ينتظر
Fiber آخر يُطلق `LogicException`.

## الخيارات

يسردها `cairo php -h`. وهي خيارات PHP نفسها:

| الخيار | ما يفعله |
|---|---|
| `<file> [args...]`، `-f <file>` | يشغّل الملف |
| `-r <code>` | يشغّل الشيفرة، من دون وسوم `<?php` |
| من دون ملف، أو `--` | يشغّل السكربت الذي يقرؤه من الدخل القياسي |
| `-d name[=value]` | يضبط مدخلًا في INI؛ و `-d name` يفعّله |
| `-c <path>` | يبحث عن `php.ini` في هذا المجلد، أو يقرأ هذا الملف |
| `-n` | لا يقرأ أي `php.ini` |
| `-l <file>...` | يفحص الصياغة فقط؛ والحالة 255 عندما يكون في ملف خطأ |
| `-v`، `-m`، `-i`، `--ini`، `--ri <name>` | الإصدار، والوحدات، و `phpinfo()`، وملفات `php.ini` المستخدمة، وإعدادات امتداد واحد |

تأتي الخيارات قبل السكربت، وما يلي السكربت يذهب إليه. ضع
`--` قبل الوسائط التي تبدأ بشرطة عندما لا يوجد سكربت
(`cairo php -r 'var_dump($argv);' -- -v`).

يُعثر على `php.ini` كما في الخادم ([إعدادات PHP](building.md)):
`CAIRO_PHP_INI`، ثم `PHPRC`، ثم بحث PHP نفسه. وللملف المسمّى
`php-cli.ini` الأفضلية على `php.ini` في سطر الأوامر وحده، كما
في PHP.

غير متوفر: الصدفة التفاعلية (`-a`)، وخادم الويب المدمج (`-S`؛ استخدم
`cairo serve`)، والخيارات `-B` و `-R` و `-F` و `-E` و `-s` و `-w`.

## الاسم `php`

تستدعي الأدوات والسكربتات `php` بالاسم: السطر الأول من السكربت
(`#!/usr/bin/env php`)، وسكربت Composer (`"php artisan optimize"`)، وسطر
cron. امنح الملف التنفيذي هذا الاسم برابط، فيصبح سطر أوامر PHP
مهما كانت وسائطه:

```sh
ln -s /usr/local/bin/cairo /usr/local/bin/php
php artisan queue:work
```

تحتوي [الصورة الرسمية](docker.md) على هذا الرابط.

أما شيفرة PHP التي تبدأ PHP مرة أخرى فلا تحتاج إليه. القيمة `PHP_BINARY` هي الملف
التنفيذي لـ Cairo، ويشغّل الملف التنفيذي سكربتًا عندما يكون وسيطه الأول ملفًا أو أحد
خيارات PHP، لذا يعمل مجدول Laravel و `@php` في سكربتات Composer و
`Process` في Symfony مع `PhpExecutableFinder` كما هي:

```sh
/usr/local/bin/cairo artisan schedule:finish ...     # what the scheduler starts
/usr/local/bin/cairo -d memory_limit=-1 artisan package:discover
```

الأوامر `serve` و `php` و `gen` و `version` و `help` هي دائمًا أوامر Cairo نفسه،
حتى بجانب ملف بهذا الاسم.

## عمّال الطوابير والأوامر الطويلة الأخرى

العامل سكربت كأي سكربت آخر: `cairo php artisan queue:work`،
و `cairo php bin/console messenger:consume`، و `cairo php artisan schedule:work`.
تشغّل العملية الواحدة عاملًا واحدًا؛ ابدأ ما تحتاجه من العمّال تحت مُشرفك
(systemd أو Kubernetes أو Supervisor)، كما في PHP.

يتوقف العامل كما يتوقف تحت PHP، لأن الملف التنفيذي [يعالج
الإشارات](#signals) للسكربتات:

- `SIGTERM` هي ما يرسله `docker stop` و Kubernetes و systemd و Supervisor.
  ينهي `queue:work` في Laravel المهمة الجارية ثم ينتهي،
  ويفعل `messenger:consume` في Symfony الشيء نفسه.
- المهمة التي تتجاوز `--timeout` الخاصة بالعامل تُنهي العامل، فيبدأه
  مُشرفك من جديد.
- تصل `SIGINT` (Ctrl-C) إلى أمر وحدة التحكم الذي يستمع إليها.

## الإشارات

يحتوي الملف التنفيذي على امتداد `pcntl` الأصلي في PHP للسكربتات، لذا فإن الشيفرة التي تعالج
الإشارات تعمل من دون تغيير:

```php
pcntl_async_signals(true);
pcntl_signal(SIGTERM, function () use (&$stop): void {
    $stop = true;
});
pcntl_alarm(60);
```

الدوال `pcntl_signal()` و `pcntl_async_signals()` و `pcntl_signal_dispatch()` و
`pcntl_signal_get_handler()` و `pcntl_alarm()` وثوابت `SIG*` وبقية
الامتداد كلها موجودة، و `extension_loaded('pcntl')` تعيد true،
وهذا ما تسأل عنه Laravel و Symfony و Composer قبل أن تستخدمه.

الفرق عن `php` هو من يتلقى الإشارة. يسلّم النظام الإشارة إلى أي خيط في
العملية، ومعظم خيوط الملف التنفيذي هي خيوط Go،
التي لا يعمل فيها PHP. لذا تتلقى Go الإشارة وتوصلها إلى السكربت،
الذي يعالجها بإحدى طريقتين:

- **السكربت الذي يشغّل Fiber واحدًا في كل مرة**، وهو كل سكربت
  لا يستخدم `async()`، يُقاطَع كما في PHP. يعمل المعالج
  عند العبارة التالية في السكربت. وتعود مبكرًا أي `sleep()` أو `usleep()` أو `stream_select()`
  جارية، ويصل الاستثناء الذي يطلقه المعالج
  إلى الشيفرة التي كانت تعمل.
- **السكربت الذي فيه عدة Fibers** يعمل معالجه داخل Fiber، فورًا:
  في Fiber الذي يعمل، عند عبارته التالية، أو، بينما تنتظر
  كلها، في Fiber يحتفظ به Cairo لهذا الغرض. ولا تُقطع انتظارات
  Fibers الأخرى: يواصل Fiber الموجود في `sleep(30)` نومه.

المعالج مخصص لتدوين ملاحظة، لا لأداء عمل. لا يسمح PHP لأي Fiber بالتبديل بينما يعمل
معالج، لذا فمع عدة Fibers يتلقى المعالج الذي ينتظر (استعلام أو
`sleep()` أو `Cairo\sleep()` أو `await()` أو `send()` إلى قناة ممتلئة)
الاستثناء `FiberError`، "Cannot switch fibers in current execution context".
فهو يضبط علَمًا، أو يمرّر الإشارة إلى Fiber عبر قناة بـ `trySend()`،
التي لا تنتظر أبدًا، ويؤدي Fiber العمل. والسكربت الذي يشغّل Fiber واحدًا
في كل مرة استثناء: هناك ينتظر المعالج مع الخيط
عبر دوال PHP نفسها، كما في PHP، ويجري معالج المهلة الزمنية في عامل Laravel
استعلاماته.

```php
pcntl_async_signals(true);
$stop = new Cairo\Channel(1);
pcntl_signal(SIGTERM, static fn () => $stop->trySend(true));

$running = true;
$worker = Cairo\async(function () use (&$running): void {
    while ($running) {
        work();           // its waits suspend only this fiber
    }
});

$stop->recv();            // the script waits here for SIGTERM
$running = false;
Cairo\await($worker);     // the job in hand finishes
```

ما يجب أن تعرفه:

- الاستثناء الذي يطلقه المعالج بينما تنتظر كل Fibers لا توجد شيفرة تعمل
  ليصل إليها. فهو يُنهي الأمر على أنه استثناء غير ملتقَط، بالحالة 255.
- المحذوف: `pcntl_fork()` و `pcntl_rfork()` و `pcntl_forkx()`، لأن
  fork ينسخ خيطًا واحدًا من عملية لها خيوط كثيرة، منها خيوط Go؛ و
  `pcntl_sigwaitinfo()` و `pcntl_sigtimedwait()`، لأنه لا تصل أي إشارة
  من تلقاء نفسها إلى خيط ينتظر إشارة. والشيفرة التي تسأل
  بـ `function_exists()` أولًا تستغني عنها: يعمل `artisan tinker`
  ولا يستخدم fork.
- السكربت الذي يعالج إشارة ليس أبدًا [سكربتًا لا يستطيع
  شيء إيقاظه](#concurrency-in-a-script): فالإشارة تستطيع. والبرنامج الذي له حلقة
  أحداث خاصة بـ Fibers ويعالج الإشارات أيضًا ينتظر إلى الأبد
  تحت المجدول، من دون أي رسالة. شغّله مع
  [`CAIRO_SCHEDULER=off`](#programs-with-their-own-event-loop)، حيث تعمل
  إشاراته أيضًا.
- تصل الإشارة إلى السكربت بعد لحظة من وصولها إلى العملية،
  عبر Go: نحو خُمس ميلي ثانية. والسكربت الذي يرسل لنفسه
  إشارة ويستدعي `pcntl_signal_dispatch()` في العبارة التالية
  لا يجد شيئًا بعد. والإشارة التي تصل بينما تعمل آخر عبارة في السكربت
  لا تُعالَج، كما في PHP.
- الإشارة التي ليس للسكربت معالج لها تفعل ما تفعله بالملف
  التنفيذي لـ Cairo. تُنهي `SIGINT` و `SIGTERM` و `SIGHUP` الأمر، كما في
  PHP. وتُتجاهل `SIGUSR1` و `SIGUSR2` و `SIGALRM`، حيث كان `php` سينتهي:
  فـ `pcntl_alarm()` من دون معالج لـ `SIGALRM` لا تفعل شيئًا.
- الخادم لا يحتوي شيئًا من هذا. في `cairo serve` لا توجد دوال `pcntl_*`،
  مع أن `extension_loaded('pcntl')` تعيد true هناك أيضًا: فالمعالج
  في الطلب سيأخذ الإشارات التي توقف الخادم.

يحتوي `examples/cli/signals.php` في مستودع Cairo على عامل يتوقف
بعد المهمة الجارية، ومهمة لها حدّ زمني، وسكربت ينتظر
إشارة على قناة.

## الأوامر في PHP آخر

قد يحتاج أمر إلى ما يملكه PHP العادي ولا يملكه PHP الموجود في الملف التنفيذي:
`pcntl_fork()`، أو امتداد جمّعته لـ PHP الخاص بك، أو الصدفة
التفاعلية. سمِّ ذلك PHP في `CAIRO_PHP_CLI`، فيسلّم Cairo كل
أمر إليه:

```sh
export CAIRO_PHP_CLI=/usr/bin/php     # a path, or a name on PATH
cairo php artisan horizon             # runs /usr/bin/php artisan horizon
```

هكذا تعمل الخوادم التي تفصل سطر أوامر PHP عن الخادم،
ومنها صورة FrankenPHP. وهو ينطبق على `cairo php`، وعلى
[الاسم `php`](#the-name-php) وعلى الأوامر التي تبدؤها شيفرة PHP عبر
`PHP_BINARY`. تصبح العملية ذلك PHP: وسائطها وإشاراتها
وحالة خروجها هي الخاصة به. ولا يتأثر الخادم: فـ `cairo serve`
يشغّل دائمًا PHP الموجود في الملف التنفيذي.

ما يجب أن تعرفه:

- إنه PHP آخر. لا يحتوي أصناف `Cairo\` ولا مجدولًا، ويقرأ
  `php.ini` الخاص به، وله الامتدادات التي بُني بها:
  يحتاج PostgreSQL إلى `pdo_pgsql` الخاص به، وأي إصدار أو امتداد
  يختلف عن الخادم يظهر في الأوامر فقط.
- يرفض Cairo أي `CAIRO_PHP_CLI` يسمّي الملف التنفيذي لـ Cairo نفسه، تحت
  أي اسم، بما في ذلك الرابط `php`.
- في الصورة، ابدأ من صورة فيها PHP وأضف الملف التنفيذي:

  ```dockerfile
  FROM php:8.5-cli
  RUN docker-php-ext-install pcntl pdo_mysql
  COPY --from=ghcr.io/cairophp/cairo:latest /usr/local/bin/cairo /usr/local/bin/cairo
  ENV CAIRO_PHP_CLI=/usr/local/bin/php
  ```

## بدء التشغيل

يبدأ الأمر في زمن يساوي تقريبًا زمن `php` مضافًا إليه بدء الملف التنفيذي لـ Cairo:
على الجهاز الذي قيست عليه هذه الصفحات، استغرق `cairo php -r ''`
35 ms مقابل 20 ms لسطر أوامر PHP 8.5، مع المجدول أو
من دونه. ويتبع opcache الإعداد
`opcache.enable_cli`، وهو معطّل ما لم يفعّله `php.ini` الخاص بك.

يحتوي `examples/cli` في مستودع Cairo على أمر يقرأ
وسائطه والدخل القياسي وقاعدة بيانات، وآخر ينفّذ استعلاماته في
وقت واحد (`together`).
