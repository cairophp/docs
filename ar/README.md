# توثيق Cairo

التوثيق الموجّه للمستخدمين لـ [Cairo](https://github.com/cairophp/cairo)، وهو خادم تطبيقات PHP مكتوب بلغة Go: تُعلن خوادم HTTP و gRPC بلغة PHP، وتتولى Go عملية الخدمة. يعمل كل طلب داخل Fiber خاص به في PHP، وحين ينتظر Fiber يترك خيطه لبقية Fibers، فيستطيع خيط PHP واحد أن يحمل آلاف الطلبات في وقت واحد.

جديد على Cairo؟ ابدأ بـ[الأدلة](guides/README.md): دروس عملية تبني خدمة صغيرة خطوة بخطوة، من أول تطبيق إلى خدمة gRPC وتطبيق Laravel أو Symfony وخادم في بيئة الإنتاج. الصفحات التالية هي المرجع: كل ميزة وخياراتها وحدودها.

تصف هذه الصفحات الفرع `main` من Cairo؛ ويوضح [CHANGELOG.md](https://github.com/cairophp/cairo/blob/main/CHANGELOG.md) أي إصدار يحتوي على ماذا. المسارات مثل `examples/greeter` موجودة في مستودع Cairo.

## البداية

- [التثبيت والمنصات المدعومة والقيود المعروفة](install.md)
- [The cairo CLI: set an app up, run it, upgrade it and build its image](cairo-cli.md)
- [cairo.yml: an app's settings in one file](configuration.md)
- [Docker: the official image](docker.md)
- [Adding PHP extensions: the native image and static builds](extensions.md)
- [كيف يعمل](how-it-works.md)
- [كيف يعمل Cairo بالرسوم المتحركة: طلب عبر العملية كلها](https://cairophp.github.io/docs/how-cairo-works.html)
- [الاستقرار: ما الذي يجوز للإصدار أن يغيّره](stability.md)
- [Upgrading to 0.18](upgrading.md)

## واجهة البرمجة

- [PHP API: every class and function](api.md)
- [Command line: `cairo serve`, `php`, `gen`, `funcs`, `skills`, `admin` and the environment](command-line.md)

## تقديم الخدمة

- [خادم HTTP: المهل الزمنية والأجسام والرفع والترويسات](http-server.md)
- [HTTPS و HTTP/2](https.md)
- [gRPC](grpc.md)
- [Middleware](middleware.md)
- [ذاكرة التخزين المؤقت للردود](response-cache.md)
- [الضغط: zstd و Brotli و gzip](compression.md)
- [الردود المتدفقة وأحداث Server-Sent والملفات](streaming.md)
- [WebSockets والمواضيع (topics)](websockets.md)
- [مركز Mercure](mercure.md)
- [TLS للاتصالات الصادرة](tls.md)

## التزامن

- [التزامن في كل وضع](modes.md)
- [الحجب بالصور](blocking-in-pictures.md)
- [Context والمهل (deadlines)](context.md)
- [واجهة برمجة التزامن](concurrency.md)
- [حالة الطلب: قيم السياق (Context values)](context-values.md)
- [المتغيرات الساكنة المحلية للطلب (Request-local statics)](request-local.md)
- [خطافات التشغيل (Runtime hooks)](runtime-hooks.md)
- [الامتدادات والانتظارات الأخرى التي لا تملك خطافًا](nonblocking.md)
- [Which level each extension can take](extension-levels.md)
- [Time slices](time-slices.md)
- [البحث عن الشيفرة الحاجبة](blocking.md)
- [سجل الطلبات البطيئة](slow-requests.md)
- [المسارات الثقيلة](heavy-routes.md)

## البيانات والإدخال والإخراج

- [MySQL و MariaDB، وإعداد موصى به](mysql.md)
- [PostgreSQL](postgresql.md)
- [مجمّعات الاتصالات](pools.md)
- [Cairo\Net](net.md)

## الشيفرة الأصلية

- [Native functions: Go code that PHP calls, and PHP code that Go calls](native-functions.md) (0.14, as PHP functions from 0.15)
- [Native functions in Rust](native-functions-rust.md) (0.15)
- [Native routes: HTTP routes that Go or Rust answers](native-routes.md)
- [The wire format between Go and PHP](wire-format.md)

## تشغيل التطبيقات

- [سطر أوامر PHP: artisan و bin/console و Composer على ملف Cairo التنفيذي](cli.md)
- [الوضع المعزول](isolated-mode.md)
- [الوضع الكلاسيكي: WordPress وتطبيقات السكربت الأخرى](classic.md)
- [الأطر: PSR-15 و Symfony و Laravel](frameworks.md)
- [التوافق: التطبيقات والأطر المختبرة على Cairo](compatibility.md)
- [إعادة تحميل الشيفرة: ‏`--watch` وإشارة إعادة التحميل](reload.md)
- [The admin API: status, reload, drain, stop and logs of a running server](admin-api.md)
- [الإشراف على الخيوط](supervision.md)
- [Overload: more requests than the server can run](overload.md)
- [المقاييس وفحوص الصحة والتتبع](observability.md)
- [Datadog and other tracing extensions](datadog.md)

## الأدوات

- [IDE and static analysis](ide.md)
- [بناء Cairo وإعدادات PHP والملف الثابت](building.md)
