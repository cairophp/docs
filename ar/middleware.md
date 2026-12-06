# Middleware

يُعلَن Middleware في `server.php` ويعمل في Go، قبل أن يصل الطلب إلى
PHP، لذلك لا يكلّف الطلب المرفوض PHP شيئًا:

```php
use Cairo\Middleware;

$http->use(Middleware::requestId())                         // X-Request-Id, passed to PHP and echoed back
     ->use(Middleware::accessLog())
     ->use(Middleware::maxBody(1 << 20))                    // 413 above 1 MB
     ->use(Middleware::timeout(30));                        // a deadline for every request

$grpc->use(Middleware::requestId())->use(Middleware::timeout(30));
```

تعمل بالترتيب الذي أُعلنت به؛ وتقبل خوادم gRPC الدوال `requestId()` و
`accessLog()` و `timeout()` (يسري الأبكر بين مهلتها ومهلة
العميل).

من دون `maxBody()` قد يصل محتوى الطلب إلى `post_max_size` الموجود في
`php.ini` (8 MiB ما لم تضبطه): انظر
[محتوى الطلبات والنماذج والرفع](http-server.md#request-bodies-forms-and-uploads).
الطلب الذي يعلن في `Content-Length` حجمًا أكبر يحصل على 413 قبل أن يُقرأ
أي جزء من محتواه.

ليست CORS ولا حدود المعدل من مهام Cairo: اضبطها في الوكيل العكسي
الذي أمامه أو في إطار العمل لديك. أما الضغط فهو من صميم الخادم، وليس
Middleware: انظر [الضغط](compression.md).

## كلفتها

قيست على طلب بترويسات متصفح، واستعلامي MySQL، وردّ JSON
حجمه 1.5 KB (وحدات المعالجة المركزية (CPU): 2، و 4 خيوط PHP، و 64 اتصالًا؛ نحو 100 µs من
زمن CPU لكل طلب):

| Middleware | زمن CPU لكل طلب | الطلبات في الثانية |
|---|---|---|
| `accessLog()` | نحو 6 µs: يُنسَّق سطر سجل واحد ويُكتب | أقل بنحو 6% |
| `timeout()` | نحو 2.6 µs: مهلة ومؤقّت | أقل من أن يظهر في القياس |
| `requestId()` | نحو 1.8 µs: معرّف وترويسة في الاتجاهين | أقل من أن يظهر في القياس |
| الثلاثة معًا | نحو 10.6 µs | أقل بنحو 13% |

في طلب كلفته أعلى، مثل طلب إطار عمل، يكون العمل نفسه نسبة
أصغر. أما سجل الوصول الذي يكتبه الوكيل العكسي الذي أمام Cairo فلا
يكلّف Cairo شيئًا.
