# الأدلة

دروس عملية: يبني كل دليل خدمة صغيرة من مجلد فارغ، خطوة بخطوة، وقد نُفّذ كل أمر وكل سطر شيفرة فيه على Cairo 0.11. اختر الدليل الأقرب إلى ما تريد بناءه. يحتوي [المرجع](../README.md) على تفاصيل كل ميزة يستخدمها.

## ابدأ هنا

- [أول تطبيق لك: واجهة JSON في عشر دقائق](first-app.md)
  declare routes in `server.php`, and see one PHP thread serve 50 waiting
  requests at once.
- [أي وضع يحتاجه تطبيقي؟](choose-a-mode.md)
  classic, in four questions.

## ابنِ الخدمات

- [واجهة REST على PostgreSQL](rest-api.md)
  a 503 instead of a pile-up.
- [خدمة gRPC وعميلها](grpc-service.md)
  generated classes, streams, and an HTTP front for it.
- [استدعاء عدة خدمات معًا](parallel-calls.md)
  and a deadline for the whole page.
- [انقل عمل وحدة المعالجة المركزية (CPU) بعيدًا عن الطلب](offload-work.md)
  offload threads.
- [تصدير متدفق وتحديثات مباشرة](live-updates.md)
  million rows, Server-Sent Events and topics.
- [غرفة دردشة بـ WebSockets](chat-room.md)
- [إشعارات خاصة مع مركز Mercure](mercure-notifications.md)
  the hub in the binary, with signed subscriptions.
- [الأوامر وعمّال الطوابير](workers.md)
  runs four jobs at once and stops cleanly.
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
