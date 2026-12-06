# WordPress وسكربتات PHP الأخرى

كثير من شيفرة PHP عبارة عن مجلد سكربتات يشغّلها خادم الويب واحدًا بعد آخر: WordPress، أو لوحة إدارة قديمة، أو `index.php` و `contact.php`. يخدمها Cairo كما يفعل nginx و PHP-FPM، في **الوضع الكلاسيكي**: كل طلب هو طلب PHP جديد، وتعمل `$_GET` و `$_POST` والجلسات و `header()` و `echo` كما عملت دائمًا. ستخدم مجلدًا بأمر واحد، ثم تضع WordPress على Cairo، مع `server.php` يضيف مهلة لكل طلب وسجل وصول، في الملف التنفيذي نفسه.

**ما تحتاج إليه:** Cairo (يثبّته دليل [تطبيقك الأول](first-app.md)). وفي جزء WordPress، خادم MySQL أو MariaDB.

## 1. مجلد سكربتات، دون إعدادات

```php
<?php // site/index.php
session_start();
$_SESSION['visits'] = ($_SESSION['visits'] ?? 0) + 1;
?>
<!doctype html>
<title>Classic PHP</title>
<p>You have been here <?= (int) $_SESSION['visits'] ?> times.</p>
<form method="post" action="/contact.php">
  <input name="email" type="email" required> <button>Subscribe</button>
</form>
```

```php
<?php // site/contact.php
$email = filter_input(INPUT_POST, 'email', FILTER_VALIDATE_EMAIL);
if ($email === null || $email === false) {
    http_response_code(422);
    exit("Please give a valid email address.\n");
}
header('Content-Type: text/plain');
echo 'Subscribed: ', htmlspecialchars($email), "\n";
```

```sh
cairo serve site/
```

افتح `http://localhost:8080/`: يزداد العدّاد مع كل زيارة (فالجلسة تعمل)، وترسل الاستمارة بياناتها إلى `contact.php`. لا شيء في هذه الملفات يعرف Cairo. ما يفعله `cairo serve` بمجلد:

- يشغّل `/` الملف `index.php`، ويشغّل `/contact.php` ذلك السكربت، وأي مسار رابط لا يقابله ملف يشغّل `index.php` (روابط أنيقة، كما يريدها WordPress و Laravel).
- يرسل Go الملفات الأخرى (CSS والصور)؛ ولا يعمل PHP من أجلها.
- لا تُرسل شيفرة PHP أبدًا بوصفها ملفًا، ولا الملفات المخفية (`.env` و `.git/`)، ولا ما يتركه المحرر وراءه (`config.php.bak` و `index.php~`).
- كل طلب هو طلب PHP حقيقي خاص به: ما يعرّفه سكربت يزول عند السكربت التالي، كما في PHP-FPM.

لدى سطر الأوامر الإعدادات التي يملكها مجمّع PHP-FPM:

```sh
cairo serve site/ --listen :80 --threads 16 --timeout 30s --php-ini php.ini
```

الخيار `--threads` هو عدد الطلبات التي تعمل في وقت واحد، مثل `pm.max_children`، والخيار `--timeout` مهلة يتوقف السكربت بعدها ويتلقى العميل
504. ويعمل المتحكّم الأمامي الواحد بالطريقة نفسها:
`cairo serve public/index.php`.

## 2. WordPress

نزّل WordPress بجوار المكان الذي سيوجد فيه `server.php`:

```sh
curl -fsSL https://wordpress.org/latest.tar.gz | tar xz      # makes wordpress/
cp wordpress/wp-config-sample.php wordpress/wp-config.php
```

اضبط قاعدة البيانات في `wordpress/wp-config.php` (`DB_NAME` و `DB_USER` و `DB_PASSWORD` و `DB_HOST`) واملأ المفاتيح وقيم الملح (salts) من `https://api.wordpress.org/secret-key/1.1/salt/`. ثم أعطِ PHP الإعدادات التي يحبها WordPress:

```ini
; php.ini
memory_limit = 256M
upload_max_filesize = 64M
post_max_size = 64M
opcache.enable = 1
opcache.memory_consumption = 128
```

الأمر `cairo serve wordpress/ --php-ini php.ini` يخدمه فعلًا. ويضيف `server.php` ما لا يستطيع سطر الأوامر قوله:

```php
<?php // server.php
use Cairo\{App, Middleware};

$app = (new App())
    ->concurrency('classic')
    ->threads(16);

$http = $app->http(':8080');
$http->use(Middleware::timeout(30))          // a deadline for every request
     ->use(Middleware::accessLog());
$http->scripts(__DIR__ . '/wordpress');      // the folder, served as above

return $app;
```

```sh
cairo serve server.php --php-ini php.ini
```

افتح `http://localhost:8080/` فيبدأ المثبّت. يعمل كل ما يحتاجه الموقع: المثبّت، والمقالات، والتعليقات، والبحث، والخلاصات، وتسجيل الدخول، ولوحة التحكم، والروابط الدائمة الجميلة (الإعدادات، الروابط الدائمة: لا قواعد إعادة كتابة لتكتبها، فالمسار الذي لا ملف له يصل أصلًا إلى `index.php`)، وواجهة REST، ورفع الوسائط، و wp-cron.

كم خيطًا: يشغّل الخيط الواحد طلبًا واحدًا في كل مرة، كما يفعل عامل PHP-FPM، فحدّد عددها كما تحدّد `pm.max_children`: بما يكفي للطلبات التي تنتظر قاعدة البيانات في وقت واحد، ودون إفراط يستنفد معه MySQL اتصالاته.

## 3. صفحات أسرع

**اتصالات قاعدة البيانات الدائمة**، للسكربتات التي تكتبها بنفسك. يفتح كل طلب اتصالًا جديدًا، كما في PHP-FPM. أما الاتصال الدائم (`PDO::ATTR_PERSISTENT`) فيبقى مع خيطه من طلب إلى التالي، مما يوفّر إنشاء اتصال في كل طلب: زيادة بنحو 20% في عدد الطلبات في الثانية لصفحة فيها استعلامان. أنهِ المعاملات داخل السكربت، لأن الطلب التالي على الخيط يتلقى الاتصال كما تُرك.

**Opcache.** هو مفعّل في الصورة الرسمية؛ ومع ملف `php.ini` الخاص بك، فعّله كما سبق. يحمّل كل طلب ملفات WordPress من جديد، و opcache هو ما يجعل ذلك رخيصًا.

**العمل المتزامن داخل السكربت.** دوال التزامن في Cairo موجودة في كل سكربت، دون شيء تثبّته. يمكن لإضافة أو صفحة تستدعي ثلاث واجهات برمجية أن تستدعيها في وقت واحد:

```php
use function Cairo\{async, await, all};

[$weather, $news] = await(all([
    async(fn () => wp_remote_get('https://api.example.com/weather')),
    async(fn () => wp_remote_get('https://api.example.com/news')),
]));
```

تتداخل انتظارات الاستدعاءين. ويعمل بقية السكربت كما عمل دائمًا.

## 4. في الإنتاج

- **HTTPS**: ضع الشهادة في الإعلان (`$http->autoTls(['example.com'], '/var/lib/cairo/certs')`)، أو أنهِ TLS في وكيل واضبط `WP_HOME` و `WP_SITEURL` في `wp-config.php`. انظر [أطلقه](production.md).
- **الملفات المرفوعة** تذهب إلى `wp-content/uploads`، ويجب أن يستطيع مستخدم الخادم الكتابة فيه؛ ثم يرسل Go الملفات.
- **التحديثات والإضافات**: يكتب WordPress ملفات PHP عندما يحدّث نفسه. ومع تفعيل `validate_timestamps` في opcache (وهو الافتراضي في PHP)، تُستخدم الملفات الجديدة خلال `opcache.revalidate_freq` (2 ث). ومع تعطيله، أرسل [إشارة إعادة التحميل](../reload.md) بعد كل تغيير.

## إلى أين تذهب بعد ذلك

- تفاصيل الوضع الكلاسيكي، وما يحصل عليه السكربت، والأرقام مقارنة بـ PHP-FPM و FrankenPHP: [الوضع الكلاسيكي](../classic.md).
- تطبيقات Laravel و Symfony أسرع في [الوضع المعزول](choose-a-mode.md)
  منها في الكلاسيكي: [Laravel](laravel.md)، [Symfony](symfony.md).
