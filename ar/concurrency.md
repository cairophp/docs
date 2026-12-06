# واجهة التزامن

```php
use function Cairo\{async, await, all, sleep, offload};

[$a, $b] = await(all([
    async(fn () => fetchUser($id)),     // each async() is a fiber of its own on this thread
    async(fn () => fetchOrders($id)),
]));
```

يمرّر `Cairo\Channel` القيم بين Fibers على خيط PHP نفسه، كما تفعل
قنوات Go. القناة `new Channel()` بلا مخزن مؤقت: ينتظر `send()` وجود مستقبِل.
والقناة `new Channel(10)` تخزّن عشر قيم. وتنتظر `select()` عدة قنوات في
وقت واحد:

```php
use Cairo\Channel;
use function Cairo\{async, select};

$jobs = new Channel(100);
async(function () use ($jobs) {
    foreach ($ids as $id) {
        $jobs->send($id);
    }
    $jobs->close();
});
foreach ($jobs as $id) { /* until closed and drained */ }

[$key, $value, $ok] = select([
    'job'  => $jobs,                // receive
    'out'  => [$results, $row],     // send
    'done' => $ctx->done(),         // closed when the request's context ends
], timeout: 0.5);                   // [null, null, false] after 0.5s; 0 never waits
```

عندما ينتظر Fiber يُعلَّق هو، لا الخيط، ويحتفظ الخيط بالانتظار
نفسه: كلفة `sleep()` أو التسليم من Fiber إلى آخر نحو
ميكروثانية واحدة، وتستيقظ Fibers التي تنام حتى اللحظة نفسها بالترتيب
الذي نامت به. وينتهي الانتظار أيضًا عندما ينتهي Context
الطلب: فإذا كان `$ctx->done()` بين الحالات، أعادت select() تلك
الحالة؛ وإلا رمت `Context\DeadlineExceeded` أو
`Context\Canceled`. وبعد `close()` يحصل المستقبِلون على ما في المخزن المؤقت، ثم
يرمي `recv()` الاستثناء `Channel\Closed` (وتعيد select() قيمة `ok` مساوية لـ false)، ويرمي `send()`
الاستثناء `Channel\Closed`. أما `trySend()` و `tryRecv()` فلا تنتظران أبدًا. تبقى القيم
في PHP ولا تُنسخ، لذلك لا تستطيع القناة عبور خيوط PHP؛ استخدم
`offload()` لذلك.

كل هذا هو المجدول الخاص بخيط PHP، والسكربت الذي
يشغّله [`cairo php`](cli.md) يملكه أيضًا: السكربت هو الطلب الوحيد للخيط. وحيث لا
يعمل مجدول، أي داخل مهمة `offload()` وفي دوال الإيقاف في السكربت،
تشغّل `async()` مهمتها حتى نهايتها قبل أن تعود،
وتشغّل `offload()` المهمة في مكانها، وتحجب `sleep()`: الشيفرة نفسها تعمل،
خطوة بعد أخرى. وكائن `Channel` الذي سيضطر إلى الانتظار هناك يرمي
`LogicException`.
