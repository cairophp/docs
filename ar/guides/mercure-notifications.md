# إشعارات خاصة مع مركز Mercure

سترسل إلى كل مستخدم مسجّل الدخول تحديثات طلباته الخاصة به لحظة بلحظة، عبر مركز [Mercure](https://mercure.rocks) المضمّن في Cairo: رمز لكل مستخدم يحدد ما يحق له سماعه، وتحديثات خاصة تُنشر من PHP، وصفحة تتابعها بـ `EventSource`. تخدم Go كل مشترك، فلا تحجز الصفحة المفتوحة خيط PHP ولا Fiber.

**ما تحتاج إليه:** Cairo (يثبّته [تطبيقك الأول](first-app.md)) ومتصفحًا. إذا كنت تحتاج فقط إلى الأحداث نفسها للجميع على خادم واحد، فإن [المواضيع](live-updates.md#3-one-message-to-every-listener-topics) أبسط؛ واستخدم Mercure للتحديثات الخاصة، وللسجل التاريخي الذي يلحق به العميل العائد، ولبرامج أخرى تنشر.

**الترخيص.** المركز هو مركز Mercure.rocks، المرخّص بموجب AGPL-3.0، وتحتويه الملفات التنفيذية للإصدارات. اقرأ
[مركز Mercure](../mercure.md) قبل أن تطلقه، وابنِ Cairo بدونه إذا لم يناسبك ذلك.

## 1. سرّ للرموز

يثق المركز بالرموز (JWTs) التي يوقّعها تطبيقك بمفتاح. أنشئ مفتاحًا عشوائيًا طويلًا وسلّمه إلى الخادم عبر البيئة:

```sh
export MERCURE_KEY="$(head -c 32 /dev/urandom | base64)"
```

## 2. توقيع رمز

يسمّي رمز المشترك المركز، وتاريخ الانتهاء، والمواضيع التي يحق لحامله سماعها. تصنع أي مكتبة JWT رمزًا كهذا؛ وفي هذا الدليل تكفي دالة من بضعة أسطر:

```php
<?php // src/jwt.php
/** Signs $claims as a JWT with HS256, as the Mercure hub expects them. */
function jwt(array $claims, string $key): string
{
    $b64 = fn (string $s): string => rtrim(strtr(base64_encode($s), '+/', '-_'), '=');
    $head = $b64(json_encode(['alg' => 'HS256', 'typ' => 'at+jwt']));
    $body = $b64(json_encode($claims));
    return "$head.$body." . $b64(hash_hmac('sha256', "$head.$body", $key, true));
}

/** A token that lets its holder hear the updates of one topic, for an hour. */
function subscriberToken(string $site, string $topic, string $key): string
{
    return jwt([
        'iss' => $site,
        'aud' => "$site/.well-known/mercure",
        'exp' => time() + 3600,
        'authorization_details' => [[
            'type' => 'https://mercure.rocks/authorization-detail',
            'actions' => ['subscribe'],
            'topics' => [['match' => $topic]],
        ]],
    ], $key);
}
```

## 3. الخادم

```php
<?php // server.php
use Cairo\App;
use Cairo\Http\{Request, Response};

require __DIR__ . '/src/jwt.php';

$site = getenv('SITE') ?: 'http://localhost:8080';
$key = (string) getenv('MERCURE_KEY');
if (strlen($key) < 32) {
    throw new RuntimeException('set MERCURE_KEY to a random secret of 32 bytes or more');
}

$app = new App();
$http = $app->http(':8080');

$http->mercure()
    ->publicUrls([$site])                      // the hub answers for this host only
    ->issuer($site, subscriber: $key)          // trusts the tokens signed with the key
    ->cookie('mercure_token');                 // see "In production" below

/** Stands in for your login: the user id would come from the session. */
function currentUser(Request $req): ?int
{
    $id = (int) $req->query('user');
    return $id > 0 ? $id : null;
}

$http->get('/', function (Request $req) use ($site, $key): Response {
    $user = currentUser($req);
    if ($user === null) {
        return Response::text("sign in first: /?user=42\n", 401);
    }
    $topic = "$site/users/$user/orders";
    $token = subscriberToken($site, $topic, $key);
    $page = <<<HTML
        <!doctype html><meta charset="utf-8"><title>Your orders</title>
        <h1>Orders of user $user</h1><ul id="updates"></ul>
        <script>
          const url = new URL('/.well-known/mercure', location.origin);
          url.searchParams.append('match', '$topic');
          const updates = new EventSource(url, { withCredentials: true });
          updates.onmessage = (e) => {
            const order = JSON.parse(e.data);
            const li = document.createElement('li');
            li.textContent = 'Order ' + order.id + ': ' + order.status;
            document.getElementById('updates').prepend(li);
          };
        </script>
        HTML;
    return new Response(200, [
        'Content-Type' => 'text/html; charset=utf-8',
        'Set-Cookie' => "mercure_token=$token; Path=/.well-known/mercure; HttpOnly; SameSite=Strict",
    ], $page);
});

// Your back office: an order changes, and its owner hears it.
$http->post('/orders/{id}/ship', function (Request $req) use ($site): Response {
    $order = ['id' => (int) $req->param('id'), 'user' => 42, 'status' => 'shipped'];
    mercure_publish(
        "$site/users/{$order['user']}/orders",
        json_encode(['id' => $order['id'], 'status' => $order['status']]),
        private: true,                          // only for tokens that name the topic
    );
    return Response::json($order);
});

return $app;
```

```sh
cairo serve server.php
```

افتح `http://localhost:8080/?user=42`، ثم اشحن طلبًا:

```sh
curl -X POST localhost:8080/orders/1001/ship
```

يظهر «Order 1001: shipped» في الصفحة فورًا. افتح
`http://localhost:8080/?user=7` في نافذة أخرى: لن تسمع شيئًا من طلبات المستخدم 42، لأن رمزها يسمّي موضوعها هي فقط، والتحديث خاص.

ما الذي حدث:

- رمز الصفحة موجود في ملف تعريف ارتباط لا يستقبله إلا مسار المركز، ولا تستطيع السكربتات قراءته (`HttpOnly`). يرسله `EventSource` مع الاشتراك.
- يردّ المركز على `/.well-known/mercure`، قبل مساراتك. وقد تحقق من توقيع الرمز وجهة الإصدار والجمهور والانتهاء، ومن الموضوع الذي يسمّيه.
- يسلّم `mercure_publish()` التحديث إلى المركز في العملية نفسها: بلا HTTP وبلا رمز. ينتظر Fiber المستدعي وحده، ولا يطول انتظاره إلا حتى يضع المركز التحديث في الطابور لكل مشترك.

المشترك بلا رمز يحصل على 401. أما من معه رمز فيمكنه الاشتراك في أي موضوع، لكنه لا يسمع تحديثًا خاصًا إلا إذا كان رمزه يسمّي موضوع التحديث، ولهذا لم يسمع المستخدم 7 شيئًا. ولكي يسمع الزوار بلا رمز التحديثات غير الخاصة، أضف `->anonymous()` إلى المركز.

## 4. برامج أخرى تنشر

ينشر عامل الطابور أو الخدمة الأخرى بطلب POST إلى المركز وبرمز خاص به. أعطِ المركز مفتاح ناشر:

```php
$http->mercure()
    ->publicUrls([$site])
    ->issuer($site, publisher: getenv('MERCURE_PUBLISHER_KEY'), subscriber: $key)
    ->cookie('mercure_token');
```

ويوقّع العامل رمزًا فيه `'actions' => ['publish']` والمواضيع التي يحق له النشر إليها، ثم يرسل بطلب POST حقول النموذج `topic` و `data` و `private=on` إلى `/.well-known/mercure` مع `Authorization: Bearer <token>`.
داخل معالجات Cairo نفسها، لا يحتاج `mercure_publish()` إلى شيء من هذا.

## 5. اللحاق بعد انقطاع الاتصال

بلا سجل تاريخي، يفوت العميل الذي كان غير متصل ما نُشر في غيابه. احفظ التحديثات في ملف فيلحق المتصفح بها من تلقاء نفسه:

```php
$http->mercure()
    ->publicUrls([$site])
    ->issuer($site, subscriber: $key)
    ->cookie('mercure_token')
    ->history(__DIR__ . '/var/mercure.db', size: 10_000);
```

يرسل `EventSource` معرّف آخر تحديث رآه عند إعادة الاتصال، ويرسل المركز ما جاء بعده، حتى بعد إعادة تشغيل الخادم.

## في الإنتاج

- **HTTPS وملف تعريف الارتباط الافتراضي.** احذف `->cookie('mercure_token')`: فملف تعريف الارتباط الافتراضي للمركز، `__Secure-mercure_access_token`، لا ينتقل إلا عبر HTTPS، وهذا ما تريده. اضبط ملف تعريف الارتباط بهذا الاسم مع `Secure`. ويتناول دليل [أطلقه](production.md) موضوع HTTPS.
- **رموز قصيرة العمر**، تُنشأ حين تطلبها الصفحة، لمواضيع المستخدم المسجّل الدخول فقط.
- **عملية واحدة.** مشتركو المركز وسجله تابعون لهذا الخادم؛ وعدة خوادم خلف موزّع أحمال هي عدة مراكز.
- **الحدود.** يقبل المركز 10,000 اشتراك في وقت واحد ما لم يقل `limits()` غير ذلك؛ وبعد تجاوز هذا الحد يحصل المشترك على 429.
- **المقاييس.** مع وجود `$http->metrics()` في أي مكان من التطبيق، تتوفر أيضًا مقاييس المركز نفسه (`mercure_subscribers_connected` و `mercure_updates_total`).

## إلى أين تذهب بعد ذلك

- التفاصيل وكل الإعدادات والترخيص: [مركز Mercure](../mercure.md).
- تحديثات مباشرة بلا رموز: [تصدير متدفق ودفع تحديثات مباشرة](live-updates.md).
