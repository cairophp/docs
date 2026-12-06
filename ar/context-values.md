# حالة الطلب: Context values

المتغيرات العامة والخصائص الثابتة مشتركة بين كل Fiber على الخيط، لذلك
توضع حالة الطلب في Context بدلًا منها:

```php
use Cairo\Context;

Context::set('user', $user);                 // this fiber and the tasks it starts
Context::get('user');                        // null (or a default) when unset
Context::has('tenant');
Context::getOrSet('db', fn () => $pool->get());
Context::defer(fn () => $pool->put(Context::get('db')));   // when the fiber ends
```

تتبع القيم سلوك `context.WithValue` في Go: ترى مهمة `async()` قيم أصلها،
وما تضبطه من قيمة يبقى داخل المهمة. تعمل دوال الاسترجاع المؤجَّلة بترتيب
عكسي، آخرها أولًا، عند انتهاء Fiber؛ وفي الطلب يكون ذلك بعد إرسال الرد.
وينطبق ذلك أيضًا تحت `$ctx->withTimeout(...)->run(...)`: فالذي ينتهي هو Fiber،
لا Context الذي جعله `run()` هو الحالي.

القواعد التي تُبقي Fibers آمنة: بيانات كل طلب تعيش في `Request` و
`Context`، لا في المتغيرات العامة الفائقة (فـ Cairo لا يملأ `$_GET`/`$_SERVER`)، والاستدعاءات
التي تحجب ولم يعترضها Cairo بعد تعطّل كل Fiber على خيطها. استخدم `Cairo\offload()` للعمل الثقيل على وحدة المعالجة المركزية (CPU).
