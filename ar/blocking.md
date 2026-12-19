# العثور على الشيفرة التي تحجب

تتشارك Fibers خيط PHP الذي تعمل عليه، لذلك فإن الطلب الذي يشغّل حلقة طويلة على وحدة المعالجة المركزية (CPU) أو استدعاء C يحجب ولا يعترضه Cairo يعطّل كل طلب آخر على ذلك الخيط.
يبيّن [الحجب في رسوم توضيحية](blocking-in-pictures.md) كل حالة منها.
في بيئة التطوير، شغّل الكاشف:

```php
$app->detectBlocking(0.1);   // seconds a request may hold its thread without yielding
```

يراقب Go كل خيط طلبات. وعندما يحتفظ Fiber بخيطه مدة تتجاوز العتبة،
يسجّل مرة واحدة، عند أقرب نقطة آمنة له، المدة التي أمسك فيها الخيط
وموضعه في الشيفرة:

```
cairo: blocking: request 5 kept its PHP thread busy for 109ms; other requests on the thread waited. At:
  /app/routes/report.php:30 in {closure}()
```

وعندما يكون ما أمسك الخيط استدعاءً يحجب من امتداد C، يسمّي سطر ثانٍ
الدالة والامتداد:

```
level=WARN msg="a blocking call held the PHP thread" function=socket_read extension=sockets call=recv ms=302
```

إدراج ذلك الامتداد عبر [`nonBlocking()`](nonblocking.md) يجعل
انتظاراته توقف Fiber وحده. والامتدادات التي يدرجها Cairo
[بنفسه](nonblocking.md#extensions-that-are-listed-once-they-are-loaded)
لا تظهر هنا، إلا إذا أخرجتها [`blocking()`](nonblocking.md#turning-it-off)
من القائمة. يُسجَّل السطر مرة في الدقيقة لكل
دالة.

الاستدعاءات التي يعترضها Cairo (`sleep()` و `usleep()` و curl والمقابس و PDO pgsql وغيرها)
تتنازل عن التنفيذ، لذلك لا يُبلَّغ عنها أبدًا. وكذلك لا يُبلَّغ عن Fibers التي تصبح جاهزة
في اللحظة نفسها ويعمل كل منها مدة قصيرة، مثل عشر مهام تنتهي فترات نومها
معًا: يشغّلها الخيط واحدة بعد الأخرى، ويُحسب كل منها
من حيث بدأ. يكلّف الفحص نبضة مؤقّت في Go ولا يكلّف شيئًا في PHP
إلى أن يُطلَق. أما الوضع المعزول، الذي يشغّل طلبًا واحدًا لكل خيط،
فلا يُبلَّغ فيه عن شيء. يحتوي `examples/blocking` على حلقة، وعلى استدعاء طويل لـ `password_hash()`، وعلى أربعة
مسارات تتنازل عن التنفيذ.

<!-- illustration: blocking -->
