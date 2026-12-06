# التثبيت

يُوزَّع Cairo في ملف تنفيذي ثابت واحد لنظام Linux على amd64 و arm64، ويحتوي على PHP و opcache والامتدادات المدمجة فيه. يوجد ملف لكل إصدار من PHP يدعمه Cairo، وهي 8.3 و8.4 و8.5 و8.6، والافتراضي هو الأحدث. لا يحتاج التشغيل إلى أي شيء آخر، ولا حتى libc. يثبّت هذا الأمر أحدث إصدار في `/usr/local/bin`:

```sh
curl -fsSL https://raw.githubusercontent.com/cairophp/cairo/main/install.sh | bash
cairo version
```

يتضمن الملف التنفيذي [مركز Mercure](mercure.md)، وهو مرخّص بموجب AGPL-3.0 ولا بموجب Apache-2.0 الذي يرخّص به Cairo؛ و[ملف تنفيذي بدونه](mercure.md#a-binary-without-the-hub) يُبنى من الشيفرة المصدرية.

يختار السكربت الملف المناسب لجهازك، ويتحقق منه مقابل الملف `SHA256SUMS` الخاص بالإصدار قبل أن يثبّت أي شيء. يختار `CAIRO_PHP=8.4` الملف الذي يحتوي PHP 8.4، و `CAIRO_VERSION=v0.13.3` إصدارًا محددًا، و `CAIRO_INSTALL_DIR` مجلدًا آخر:

```sh
curl -fsSL https://raw.githubusercontent.com/cairophp/cairo/main/install.sh | CAIRO_PHP=8.4 bash
```

تُسمّى الملفات باسم إصدار PHP الذي تحتويه، مثل `cairo-php8.4-linux-amd64`، ويُسمّى ملف أحدث إصدار من PHP أيضًا `cairo-linux-amd64`. الإصدارات حتى 0.6.0 لها ملف واحد فقط، يحتوي PHP 8.5، ويحمل الاسم العادي وحده. يثبّت `CAIRO_LIBC=gnu` ملف glibc بدلًا منه، وهو الذي يحمّل الامتدادات، مع الأدوات اللازمة لبنائها ([ملف glibc](extensions.md#the-glibc-binary)). للقيام بالأمر نفسه يدويًا، حمّل الملف من [صفحة الإصدارات](https://github.com/cairophp/cairo/releases):

```sh
curl -fsSLO https://github.com/cairophp/cairo/releases/download/v0.13.3/cairo-linux-amd64
curl -fsSLO https://github.com/cairophp/cairo/releases/download/v0.13.3/SHA256SUMS
sha256sum --check --ignore-missing SHA256SUMS
install -m 755 cairo-linux-amd64 /usr/local/bin/cairo
```

في حاوية، استخدم الصورة الرسمية ([Docker](docker.md)):

```dockerfile
FROM ghcr.io/cairophp/cairo:0.13
COPY --chown=cairo:cairo . /app
```

الملف التنفيذي هو أيضًا سطر أوامر PHP: ينفّذ `cairo php artisan migrate` سكربتًا بمساعدة PHP المدمج فيه ([سطر أوامر PHP](cli.md)).

لبنائه بنفسك، انظر [البناء](building.md). ولبيئة التطوير و PHPStan، أضف حزمة stubs ([بيئة التطوير والتحليل الثابت](ide.md)).

## المنصات المدعومة

- Linux على amd64 و arm64. لا يُدعم macOS ولا Windows، لأن Cairo يعتمد على PHP آمن للخيوط مُضمَّن في عملية Go؛ استخدم هناك [الصورة الرسمية](docker.md#macos-and-windows) في Docker.
- ‏PHP 8.3 أو 8.4 أو 8.5 أو 8.6 في ملفات الإصدارات وصورها (و8.6 هو الافتراضي)، و PHP 8.1 أو أحدث عندما تبني Cairo بنفسك. مع PHP 8.3 لا يستطيع الخادم [توقّع إعادة تشغيل opcache](supervision.md#when-opcache-has-to-restart)، ولا تستخدم خيوط [إعادة التحميل](reload.md) opcache، لذلك فضّل 8.4 أو أحدث.
- PostgreSQL (عبر `pdo_pgsql` الخاص بـ PHP، على libpq) و MySQL أو MariaDB (عبر PDO MySQL و mysqli من خلال التدفقات المعترَضة).

## القيود المعروفة

- **أمان Fiber.** تتشارك الطلبات على الخيط نفسه المتغيرات العامة والخصائص الثابتة. في وضع Fiber الافتراضي، احفظ حالة الطلب في `Request` و `Context`؛ لا يملأ Cairo القيم `$_GET` و `$_POST` و `$_SERVER`. شغّل الشيفرة التي تعتمد عليها، أو على كائنات مفردة لكل طلب، مع `->concurrency('isolated')`.
- **الامتدادات الحاجبة للخيط.** تغطي خطافات التشغيل: sleep وتدفقات PHP والمقابس (sockets) و DNS و curl و `pgsql:` و `stream_select()` والعمليات الفرعية وأقفال الملفات، وامتدادات C التي يسردها Cairo [بعد تحميلها](nonblocking.md#extensions-that-are-listed-once-they-are-loaded) (مثل memcached و amqp ومُشغّل MongoDB و ext-sockets وغيرها). أي امتداد C آخر يفتح مقابسه الخاصة يحجب الخيط كله، حتى يسرده التطبيق بـ[`nonBlocking()`](nonblocking.md)؛ و `App::detectBlocking()` يسمّي الامتدادات التي تفعل ذلك.
- **الامتدادات.** يحتوي الملف التنفيذي الافتراضي على مجموعة ثابتة من الامتدادات ([البناء](building.md))، ولا يستطيع تحميل غيرها (`dl()` معطّلة). لـ phpredis و imagick و mongodb وغيرها من امتدادات PECL، استخدم ملف glibc أو الصورة الأصلية، فهما يحمّلانها، أو ابنِ ملفًا تنفيذيًا ثابتًا يضمّها ([إضافة امتدادات PHP](extensions.md))، ويجب أن تكون آمنة للخيوط. يتوفر `pcntl` لسكربتات `cairo php` فقط، من دون `pcntl_fork()` ([الإشارات](cli.md#signals)).
- **عملية واحدة.** يشغّل Cairo عملية واحدة فيها خيوط PHP كثيرة، ولا يستخدم fork. يُنهي الخطأ القاتل في PHP خيطه فقط، فيُستبدل بآخر، لكن العطل في شيفرة C يُسقط العملية كلها، لذلك شغّله تحت مُشرف (مثل systemd أو Kubernetes) يعيد تشغيله.
- **غير مشمول:** HTTP/3.
