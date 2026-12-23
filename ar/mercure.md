# مركز Mercure

[Mercure](https://mercure.rocks) بروتوكول لدفع التحديثات إلى المتصفحات: تشترك الصفحة في مواضيع باستخدام `EventSource`، وكل ما يُنشر في موضوع يصل إلى جميع مشتركيه. يمكن أن يكون خادم Cairo هو المركز نفسه. تخدم Go كل مشترك، فلا يحجز المشترك خيط PHP ولا Fiber ولا ذاكرة PHP، وينشر PHP باستدعاء دالة واحدة.

> **الترخيص.** المركز هو مركز Mercure.rocks
> ([dunglas/mercure](https://github.com/dunglas/mercure))، وهو مرتبط داخل الملف التنفيذي `cairo`. وهو مرخّص بموجب **AGPL-3.0**، لا بموجب Apache-2.0 الذي يرخّص به Cairo. والملف التنفيذي الذي يحتويه عمل مركّب: كل من يمرّر ذلك الملف التنفيذي إلى غيره، أو يتيح للمستخدمين التفاعل معه عبر شبكة، تترتب عليه واجبات AGPL-3.0 بشأنه. تحتوي الإصدارات والصورة الرسمية على المركز. راجع [ملف تنفيذي بدون المركز](#a-binary-without-the-hub) إذا كان ذلك لا يناسبك. هذا وصف وليس استشارة قانونية.

## مركز داخل خادم

```php
$http = $app->http(':8080');

$key = getenv('MERCURE_KEY');   // a long random secret, never in the code
$http->mercure()
    ->publicUrls(['https://example.com'])
    ->issuer('https://example.com', publisher: $key, subscriber: $key)
    ->anonymous();

$http->post('/books', function (Request $req): Response {
    $book = saveBook($req->json());
    mercure_publish("https://example.com/books/{$book['id']}", json_encode($book));
    return Response::json($book, 201);
});
```

في المتصفح:

```js
const url = new URL('/.well-known/mercure', location.origin);
url.searchParams.append('match', 'https://example.com/books/1');
new EventSource(url).onmessage = (e) => show(JSON.parse(e.data));
```

يجيب المركز عند `/.well-known/mercure`، كما ينص البروتوكول، قبل أي مسار من مساراتك؛ ويُرفض أي مسار لك هناك عند بدء تشغيل الخادم. للعملية الواحدة مركز واحد.

| الإعداد | ما يفعله |
|---------|--------------|
| `issuer($identifier, publisher:, subscriber:, algorithm: 'HS256')` | يثق بالرموز التي تكون قيمة `iss` فيها `$identifier`. يتحقق `publisher` من رمز البرنامج الذي ينشر بطلب POST، ويتحقق `subscriber` من رمز العميل الذي يجوز له سماع التحديثات الخاصة. المفتاح سرّ لخوارزميات HS، أو مفتاح عام بصيغة PEM لغيرها. استدعِه مرة لكل جهة إصدار |
| `anonymous()` | يجوز للعملاء الذين لا يملكون رمزًا أن يشتركوا. ويحصلون على التحديثات غير الخاصة |
| `publicUrls([...])` | الروابط العامة للخادم (المخطط والمضيف). لا يجيب المركز عن أي مضيف آخر (421) |
| `resource($url)` | الجمهور (`aud`) الذي يجب أن تذكره الرموز، عندما لا يكون رابط المركز كما طلبه العميل |
| `cors([...])`, `publishOrigins([...])` | المواقع الأخرى التي يجوز لصفحاتها الاشتراك، ويجوز لها النشر بملف تعريف الارتباط الخاص بالرمز |
| `history($file, size: 0)` | يحفظ التحديثات في ملف. راجع [السجل التاريخي](#history) |
| `subscriptions()` | واجهة الاشتراكات وأحداثها: من يشترك في ماذا |
| `compatibility(8)` | يقبل أيضًا العملاء والرموز السابقة لـ Mercure 1.0. راجع [العملاء السابقون لـ 1.0](#clients-from-before-10) |
| `timeouts(heartbeat: 40, write: 600, dispatch: 5)` | بالثواني: تعليق يُرسل إلى مشترك هادئ، ومدة بقاء الاشتراك قبل أن يعيد العميل الاتصال، والمدة التي قد يستغرقها وصول تحديث إلى مشترك قبل أن يُسقط |
| `limits(total: 10000, perToken: 0, perClient: 0)` | عدد الاشتراكات التي يجوز أن تكون مفتوحة في وقت واحد: في المجموع، ومع رمز واحد، ومن عنوان واحد. يقبل المركز 10,000 في المجموع ما لم تحدّد غير ذلك، ويتلقى المشترك الذي يتجاوز حدًّا الرد 429. القيمة 0 تعني لا حدّ. خلف وكيل يكون لكل العملاء عنوان الوكيل، لذلك يحسبهم `perClient` عميلًا واحدًا هناك |
| `cookie($name)` | اسم ملف تعريف الارتباط الخاص بالرمز. الافتراضي `__Secure-mercure_access_token` ولا ينتقل إلا عبر HTTPS |
| `debugger()` | صفحة تصحيح الأخطاء في المركز عند `/.well-known/mercure/debug/`. ليست للإنتاج |

يُرفض عند بدء تشغيل الخادم مركز لا يستطيع أحد الاشتراك فيه (من دون `anonymous()` ومن دون مفتاح مشترك). وكذلك يُرفض مركز فيه `issuer()` ولا `publicUrls()` ولا `resource()`: إذ كان المركز سيأخذ الجمهور الذي يجب أن تذكره الرموز من ترويسة `Host` في الطلب، وهي من اختيار العميل.

## النشر من PHP

```php
$id = mercure_publish(
    'https://example.com/books/1',   // a topic, or a list: the topic and its alternates
    json_encode($book),
    private: false,                  // true: only for subscribers whose token names a topic of it
    id: null,                        // the update's id; the hub makes one
    type: null,                      // the event's name, for addEventListener()
    retry: null,                     // milliseconds before the client connects again
);
```

هي الدالة نفسها الموجودة في FrankenPHP بالمعاملات نفسها، فتنشر الشيفرة والمكتبات المكتوبة لها على Cairo من دون تغيير. وتذهب مباشرة إلى المركز في العملية نفسها: لا HTTP ولا رمز. ولا ينتظر إلا Fiber الذي يستدعيها، وإلى أن يضع المركز التحديث في طابور كل مشترك لا أكثر؛ فهي لا تنتظر العملاء. وتُعيد معرّف التحديث. ويطول ذلك كلما زاد عدد مشتركي الموضوع: على وحدتي معالجة مركزية (CPU) مشغولتين، 6 ms لـ 1,000 مشترك و80 ms لـ 10,000. والمعالج الذي لا يلزم عميله أن ينتظر ذلك ينشر بعد أن يرد، باستخدام `Context::defer()`.

- التحديث الذي لا يسمح به البروتوكول يُلقي `ValueError`: موضوع تحت `/.well-known/mercure` أو `*`، أو معرّف يبدأ بـ `#` أو يساوي `earliest`، أو النوع `mercure`، أو بيانات ليست بترميز UTF-8، أو `retry` سالب.
- العملية التي لا مركز فيها تُلقي `RuntimeException`. وهذا حال كل سكربت في [`cairo php`](cli.md): ينشر الأمر بطلب POST، كما يلي.
- تعمل من معالج، ومن مهمة تستمر بعد الرد (`Context::defer()`)، في وضع Fiber وفي [الوضع المعزول](isolated-mode.md).

## النشر من برنامج آخر

مع مفتاح `publisher`، يقبل المركز طلب POST عند `/.well-known/mercure` بحقول النموذج `topic` و `data` وعند الحاجة `private` و `id` و `type` و `retry`، ورمزًا في ترويسة `Authorization: Bearer`. هكذا ينشر أمر أو عامل طابور أو خدمة أخرى. ومن دون مفتاح ناشر لا يقبل المركز أي طلب POST على الإطلاق، ولا ينشر إلا `mercure_publish()`.

## الرموز

منذ Mercure 1.0 يكون الرمز رمز وصول OAuth 2.0 (من نوع JWT): تقول ترويسته `"typ": "at+jwt"`، وتسمّي مطالباته جهة الإصدار (`iss`، وهي `$identifier` في `issuer()`)، والمركز (`aud`، أي رابط المركز مثل `https://example.com/.well-known/mercure`)، وموعد الانتهاء (`exp`)، وما يُسمح به:

```json
{
  "iss": "https://example.com",
  "aud": "https://example.com/.well-known/mercure",
  "exp": 1790000000,
  "authorization_details": [{
    "type": "https://mercure.rocks/authorization-detail",
    "actions": ["subscribe"],
    "topics": [{ "match": "https://example.com/users/42" }]
  }]
}
```

يوقّع تطبيقك رمزًا كهذا لمستخدم سجّل دخوله ويسلّمه إلى المتصفح، في ملف تعريف الارتباط أو لترويسة `Authorization`؛ وتفعل ذلك أي مكتبة JWT. ويجب أن ينتهي الرمز، فأنشئ الرموز عند الحاجة. ويردّ المركز بـ 401 على رمز لا يثق به وبـ 403 على رمز لا يسمح بما طُلب.

## السجل التاريخي

من دون `history()` لا يُحفظ شيء: يسمع العميل ما يُنشر أثناء استماعه. ومعه تُخزَّن التحديثات في الملف (قاعدة بيانات [bbolt](https://github.com/etcd-io/bbolt))، فيحصل العميل الذي يعود بمعرّف آخر تحديث رآه على ما فاته، حتى بعد إعادة تشغيل الخادم. ويرسل `EventSource` ذلك المعرّف بنفسه عند إعادة الاتصال. و `size` هو عدد التحديثات المحفوظة، و0 يعني كلها. الملف خاص بعملية واحدة: لا يستطيع خادمان مشاركته.

## العملاء السابقون لـ 1.0

غيّر Mercure 1.0 ما يرسله العملاء: `?match=` بدلًا من `?topic=`، والرموز المذكورة أعلاه بدلًا من مطالبة `mercure`. يرفض المركز الصيغ القديمة ما لم تقل غير ذلك:

```php
$http->mercure()->compatibility(8);
```

ومعه يعمل عملاء الإصدار 8 من البروتوكول ورموزه (المراكز من 0.14 إلى 0.2x) إلى جانب العملاء والرموز الجديدة. وهو يخفف طريقة فحص الرموز، لذلك هو للفترة التي يستغرقها نقل عملائك، لا للأبد. وفي Symfony يتحدث مكوّن Mercure بروتوكول 1.0 منذ إصداره 0.8.

## المقاييس والسجلات

في العملية التي يكون فيها لخادم [`metrics()`](observability.md)، تكون مقاييس المركز نفسه موجودة أيضًا: `mercure_subscribers_connected` و `mercure_subscribers_total` و `mercure_updates_total` و `mercure_subscriptions_rejected_total`. والمشترك ليس طلبًا من طلبات تطبيقك: طلبات المركز ليست في `cairo_http_request_duration_seconds`، ولا تُتتبَّع، ولا ينهيها `Middleware::timeout()`.

يسجّل المركز تحذيراته وأخطاءه (مفتاح توقيع أقصر من اللازم، على سبيل المثال). ولا يسجّل كل مشترك يأتي ويذهب.

## ما ليس عليه

- **عملية واحدة.** مشتركو المركز وسجله التاريخي ملك هذه العملية. وعدة خوادم خلف موازن أحمال هي عدة مراكز؛ ويبيع مؤلفو المركز وسائل نقل تمتد عبر العمليات.
- **ليس مواضيع Cairo.** [`Topic::publish()`](websockets.md#topics) و `Response::eventsFrom()` هما طريقة Cairo الخاصة الأبسط إلى الغاية نفسها، بترخيص Cairo: يقرر معالجك من يستمع إلى ماذا، ولا توجد رموز ولا سجل تاريخي ولا بروتوكول لبرامج أخرى. وهما أيضًا الأسرع بين الاثنين: مع 10,000 مستمع على الجهاز نفسه، سلّمت مواضيع Cairo نحو 300,000 تحديث في الثانية والمركز نحو 120,000. المركز مخصص للتطبيقات والمكتبات التي تتحدث Mercure.
- **خلف وكيل**، أخبر المركز برابطه العام بـ `publicUrls()` أو `resource()`: فهو يرى مخطط طلب الوكيل ومضيفه. واضبط الوكيل على العمل من دون مخزن مؤقت وعلى مهلة زمنية طويلة للقراءة لـ `/.well-known/mercure`، كما لأي Server-Sent Events.

## ملف تنفيذي بدون المركز

ابنِ Cairo بوسم البناء `nomercure` في Go:

```sh
make build TAGS=nomercure                                   # native
docker build -f Dockerfile.static --build-arg CAIRO_TAGS=nomercure --output dist .
```

لا يحتوي ذلك الملف التنفيذي على أي شيفرة AGPL. فهو يرفض `$http->mercure()` عند بدء تشغيل الخادم، ولا توجد فيه `mercure_publish()`. وكل ما عدا ذلك كما هو. ويبيعه مؤلفو المركز أيضًا بشروط أخرى: راجع [mercure.rocks](https://mercure.rocks).

## المثال

[`examples/mercure`](https://github.com/cairophp/cairo/tree/main/examples/mercure) مركز مع صفحة تستمع ومسار ينشر.
