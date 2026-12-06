# TLS للاتصالات الصادرة

تتناول هذه الصفحة الاتصالات التي تفتحها PHP. أما تقديم HTTPS، فانظر
[HTTPS و HTTP/2](https.md).

يوفّر Cairo بنفسه وسائل النقل `ssl://` و `tls://` و `tlsv1.x://`، ومُغلِّف
`https://` حين لا يكون في PHP مُغلِّف له. ويتولى `crypto/tls` في Go المصافحة
والتشفير، وتحصل PHP على مقبس عادي نحو Go، فتعمل `file_get_contents('https://…')`
و `stream_socket_client('tls://…')` وكل ما بُني عليهما دون ext/openssl، ولا توقف
إلا Fiber الخاص بها.
وتُرقّي `stream_socket_enable_crypto()` اتصال `tcp://` مفتوحًا
(STARTTLS، كما يفعل عملاء SMTP و IMAP): يجري Go المصافحة في goroutine
ويواصل التدفق عمله عبر TLS. وتُعطّل `stream_socket_enable_crypto($s, false)`
TLS من جديد، كما يفعل عملاء FTP بعد `CCC`: يرسل Go ما كتبته PHP،
ثم close_notify، وينتظر ما يرسله الطرف الآخر (إلى حدّ المهلة الزمنية للتدفق)،
ويواصل التدفق عمله بنص صريح؛ ويمكنه تشغيل TLS مرة أخرى لاحقًا. وحين
تُبنى PHP مع ext/openssl، تظل وسائل النقل فيها تخدم الشيفرة التي خارج
Fibers الخاصة بـ Cairo.

## خيارات `ssl` في السياق

يتبع Go خيارات سياق التدفق كما يفعل ext/openssl. كل خيار في قائمة PHP
موجود في إحدى المجموعات الثلاث أدناه، ولا يُسقَط أي منها
دون إعلام: فالاتصال الذي في سياقه خيار لا يستطيع TLS في Go اتباعه
يفشل، ويسمّي الخطأ ذلك الخيار.

```php
$context = stream_context_create(['ssl' => [
    'verify_peer' => false,            // a certificate that signed itself
    'verify_peer_name' => false,
    'peer_fingerprint' => ['sha256' => $digest],   // and no other than this one
]]);
$stream = stream_socket_client('tls://db.internal:6380', $errno, $error, 5, STREAM_CLIENT_CONNECT, $context);
```

| الخيارات | ما يفعله Go |
|---------|--------------|
| `verify_peer`, `cafile`, `capath`, `allow_self_signed`, `verify_depth` | يتحقق من شهادات الخادم حتى جهة إصدار: جهة النظام، أو جهات `cafile` و `capath`. مفعّل ما لم يُعطَّل. ومع `allow_self_signed` تُقبل شهادة وقّعت نفسها، ويجب أن تظل صالحة. و `verify_depth` هو عدد الشهادات التي يجوز أن تعلو شهادة الخادم نفسه |
| `verify_peer_name`, `peer_name` | يتحقق من أن الشهادة تخص المضيف، أو تخص `peer_name`. وهو فحص قائم بذاته، مفعّل ما لم يُعطَّل: فمع تعطيل `verify_peer` وحده يظل الاسم يُفحص، كما في PHP |
| `peer_fingerprint` | يقارن بصمة الشهادة، مهما قال الخياران السابقان: سلسلة بصمة md5 أو sha1 بالنظام الست عشري، أو مصفوفة بصمات حسب خوارزميتها (`md5` و `sha1` و `sha224` و `sha256` و `sha384` و `sha512`)، ويجب أن تتطابق كلها |
| `local_cert`, `local_pk`, `passphrase` | شهادة العميل |
| `SNI_enabled`, `SNI_server_name` | الاسم الذي يُخبَر به الخادم (SNI) هو المضيف أو `peer_name`؛ ويعطي `SNI_server_name` اسمًا آخر، وتعطيل `SNI_enabled` لا يرسل أي اسم. وتُفحص الشهادة لأجل المضيف أو `peer_name` في الحالتين |
| `crypto_method`, `min_proto_version`, `max_proto_version` | إصدارات TLS، مع اسم وسيلة النقل (`tlsv1.2://`). وما يسمح بـ TLS 1.2 أو أحدث لا ينزل عنه: فالإصدار الأقدم له وسيلة نقل خاصة (`tlsv1.0://`) أو `min_proto_version` |
| `alpn_protocols` | البروتوكولات المعروضة على الخادم |
| `capture_peer_cert`, `capture_peer_cert_chain` | `peer_certificate` و `peer_certificate_chain` في السياق، ككائنات ext/openssl. يتطلب ext/openssl؛ ويُرفض بدونه |

ما لا أثر له في مصافحة يجريها Go، ويُقبل: `ciphers` (يختار Go الشِّفرات بنفسه،
من القائمة التي يحتفظ بها مطوّروه؛ والخادم الذي يحتاج واحدة خارجها
لا يمكن الوصول إليه)، و `disable_compression` (لا يضغط Go أبدًا)، و `security_level`
حتى 1، والخيارات المتعلقة بالجلسات والبيانات المبكرة
(`no_ticket` و `session_data` و `early_data` وأخواتها: لا يستأنف Go أي
جلسة ولا يرسل بيانات مبكرة)، وخيارات الخادم، والأسماء
التي تعود إلى ما قبل PHP 5.6 ولم تعد PHP تقرؤها (`CN_match`).

المرفوض: `psk_client_cb`، و `security_level` فوق 1 (لا يعد Go بمستويات
OpenSSL الأعلى)، وأي خيار ليس في قائمة PHP، وخيارا `capture_`
على PHP بلا ext/openssl. والخيار الذي قيمته
`null` يُعدّ غير مضبوط.

تُطابَق الشهادة مع الأسماء البديلة للموضوع (subject alternative names). ولا يرجع Go
إلى الاسم الشائع (common name)، بخلاف ext/openssl الذي ما زال يفعل ذلك مع شهادة
بلا تلك الأسماء.

## خادم TLS في PHP

إن `stream_socket_server('tls://…')` مع `local_cert` هو خادم ext/openssl نفسه،
في Fiber أيضًا، وكذلك الاتصالات التي يقبلها: كل خيار `ssl` للخادم يعمل
كما في PHP، ويقع انتظار القبول والمصافحة والقراءة على Fiber. وترفض PHP بلا
ext/openssl فتح خادم من هذا النوع.
ويُرفض استدعاء `stream_socket_enable_crypto()` بطريقة تشفير خاصة بالخادم، على اتصال
قبله خادم `tcp://`.
