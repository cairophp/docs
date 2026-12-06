# توثيق Cairo

التوثيق الموجّه للمستخدمين لـ [Cairo](https://github.com/cairophp/cairo)، وهو خادم تطبيقات PHP مكتوب بلغة Go: تُعلن خوادم HTTP وgRPC بلغة PHP، وتتولى Go عملية الخدمة. يعمل كل طلب داخل Fiber خاص به في PHP، وحين ينتظر Fiber يترك خيطه لبقية الـ Fibers، فيستطيع خيط PHP واحد أن يحمل آلاف الطلبات في وقت واحد.

جديد على Cairo؟ ابدأ بـ[الأدلة](guides/README.md): دروس عملية تبني خدمة صغيرة خطوة بخطوة، من أول تطبيق إلى خدمة gRPC وتطبيق Laravel أو Symfony وخادم في بيئة الإنتاج. الصفحات التالية هي المرجع: كل ميزة وخياراتها وحدودها.

تصف هذه الصفحات الفرع `main` من Cairo؛ ويوضح [CHANGELOG.md](https://github.com/cairophp/cairo/blob/main/CHANGELOG.md) أي إصدار يحتوي على ماذا. المسارات مثل `examples/greeter` موجودة في مستودع Cairo.

## البداية

- [التثبيت والمنصات المدعومة والقيود المعروفة](install.md)
- [Docker: الصورة الرسمية](docker.md)
- [إضافة امتدادات PHP: الصورة الأصلية والبناءات الثابتة](extensions.md)
- [كيف يعمل](how-it-works.md)
- [كيف يعمل Cairo بالرسوم المتحركة: طلب عبر العملية كلها](https://cairophp.github.io/docs/how-cairo-works.html)
- [الاستقرار: ما الذي يجوز للإصدار أن يغيّره](stability.md)
- [الترقية إلى 0.13](upgrading.md)

## واجهة البرمجة

- [PHP API: كل صنف ودالة](api.md)
- [سطر الأوامر: ‏`cairo serve` و`php` و`gen` والبيئة](command-line.md)

## تقديم الخدمة

- [HTTP: المهل والأجسام والرفع والترويسات](http-server.md)
- [HTTPS وHTTP/2](https.md)
- [gRPC](grpc.md)
- [الوسيط البرمجي (Middleware)](middleware.md)
- [ذاكرة التخزين المؤقت للردود](response-cache.md)
- [الضغط: zstd وBrotli وgzip](compression.md)
- [الردود المتدفقة وأحداث Server-Sent والملفات](streaming.md)
- [WebSockets والمواضيع (topics)](websockets.md)
- [مركز Mercure](mercure.md)
- [TLS للاتصالات الصادرة](tls.md)

## التزامن

- [التزامن في كل وضع](modes.md)
- [الحجب بالصور](blocking-in-pictures.md)
- [السياق والمهل (deadlines)](context.md)
- [واجهة برمجة التزامن](concurrency.md)
- [حالة الطلب: قيم السياق (Context values)](context-values.md)
- [المتغيرات الساكنة المحلية للطلب (Request-local statics)](request-local.md)
- [خطافات التشغيل (Runtime hooks)](runtime-hooks.md)
- [الامتدادات والانتظارات الأخرى التي لا تملك hook](nonblocking.md)
- [المستوى الذي تأخذه كل امتداد](extension-levels.md)
- [البحث عن الشيفرة المعطِّلة](blocking.md)
- [سجل الطلبات البطيئة](slow-requests.md)
- [المسارات الثقيلة](heavy-routes.md)

## البيانات والإدخال والإخراج

- [MySQL وMariaDB، وإعداد موصى به](mysql.md)
- [PostgreSQL](postgresql.md)
- [مجمّعات الاتصالات](pools.md)
- [Cairo\Net](net.md)

## تشغيل التطبيقات

- [سطر أوامر PHP: artisan وbin/console وComposer على ملف Cairo التنفيذي](cli.md)
- [الوضع المعزول](isolated-mode.md)
- [الوضع الكلاسيكي: WordPress وتطبيقات السكربت الأخرى](classic.md)
- [الأطر: PSR-15 وSymfony وLaravel](frameworks.md)
- [التوافق: التطبيقات والأطر المختبرة على Cairo](compatibility.md)
- [إعادة تحميل الشيفرة: ‏`--watch` وإشارة إعادة التحميل](reload.md)
- [الإشراف على الخيوط](supervision.md)
- [المقاييس وفحوص الصحة والتتبع](observability.md)

## الأدوات

- [IDE والتحليل الثابت](ide.md)
- [بناء Cairo وإعدادات PHP والملف الثابت](building.md)
