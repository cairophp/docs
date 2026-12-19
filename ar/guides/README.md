# الأدلة

دروس عملية: يبني كل دليل خدمة صغيرة من مجلد فارغ، خطوة بخطوة، وقد نُفّذ كل أمر وكل سطر شيفرة فيه على Cairo 0.11. اختر الدليل الأقرب إلى ما تريد بناءه. يحتوي [المرجع](../README.md) على تفاصيل كل ميزة يستخدمها.

## ابدأ هنا

- [أول تطبيق لك: واجهة JSON في عشر دقائق](first-app.md): ثبّت Cairo، وعرّف المسارات في `server.php`، وشاهد خيط PHP واحدًا يخدم 50 طلبًا تنتظر في وقت واحد.
- [أي وضع يحتاجه تطبيقي؟](choose-a-mode.md): Fiber أو معزول أو كلاسيكي، في أربعة أسئلة.

## ابنِ الخدمات

- [واجهة REST على PostgreSQL](rest-api.md): مجمّع اتصالات ومهل، ورد 503 بدل تراكم الطلبات.
- [خدمة gRPC وعميلها](grpc-service.md): ملف `.proto`، والأصناف المولّدة، والتدفقات، وواجهة HTTP أمامها.
- [استدعاء عدة خدمات معًا](parallel-calls.md): ‏`async()` و `all()` ومهلة للصفحة كلها.
- [انقل عمل وحدة المعالجة المركزية (CPU) بعيدًا عن الطلب](offload-work.md): مصغّرات الصور على خيوط التفريغ.
- [تصدير متدفق وتحديثات مباشرة](live-updates.md): ملف CSV بمليون صف، وأحداث Server-Sent Events والمواضيع.
- [غرفة دردشة بـ WebSockets](chat-room.md): الغرف والبث والحدود.
- [إشعارات خاصة مع مركز Mercure](mercure-notifications.md): المركز داخل الملف التنفيذي، مع اشتراكات موقّعة.
- [الأوامر وعمّال الطوابير](workers.md): ‏`cairo php`، وعامل يشغّل أربع مهام في وقت واحد ويتوقف بشكل سليم.
- [Go and PHP in one app](go-and-php.md): an uptime monitor on
  PostgreSQL, where Go checks the sites on its own schedule and PHP keeps
  the data; PHP calls Go and Go calls PHP.
- [Rust and PHP in one app](rust-and-php.md): the same uptime monitor with
  its checks written in Rust; PHP calls Rust and Rust calls PHP.

## شغّل إطارك

- [تطبيق Laravel على Cairo عبر Octane](laravel.md)
- [تطبيق Symfony على Cairo](symfony.md)
- [WordPress وسكربتات PHP الأخرى](wordpress.md)

## الإنتاج

- [أطلقه: Docker و HTTPS والحدود](production.md)
- [راقبه: المقاييس وسجل الطلبات البطيئة والتتبع](observe.md)
- [امنع امتداد C من الحجب](c-extensions.md)
