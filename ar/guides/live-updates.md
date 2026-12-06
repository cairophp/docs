# تصدير متدفق ودفع تحديثات مباشرة

بعض الردود لا ينبغي أن تنتظر حتى تكتمل: تصدير CSV لمليون صف، أو خلاصة تقدّم، أو أخبار يعرضها المتصفح لحظة وقوعها. ستبني ثلاثة منها على خادم واحد: تصدير متدفق يستهلك ذاكرة ثابتة، وخلاصة Server-Sent Events يكتبها Fiber في PHP، وخلاصة إعلانات يمكن لآلاف المتصفحات متابعتها دون تشغيل أي PHP لها.

**ما تحتاج إليه:** Cairo (يثبّته [تطبيقك الأول](first-app.md)) ومتصفحًا، أو `curl -N` الذي يطبع التدفق كما يصل.

## 1. تصدير CSV متدفق

```php
<?php // server.php
use Cairo\{App, Middleware};
use Cairo\Http\{Events, Request, Response, Stream, Topic};

$app = new App();
$http = $app->http(':8080');
$http->use(Middleware::timeout(30));

/** Stands in for a query that yields rows one at a time. */
function orders(int $count): Generator
{
    for ($id = 1; $id <= $count; $id++) {
        yield ['id' => $id, 'customer' => "customer $id", 'total' => $id % 97 * 1.5];
    }
}

$http->get('/export/orders.csv', fn (): Response => Response::stream(
    function (Stream $out): void {
        $out->write("id,customer,total\n");
        $csv = fopen('php://memory', 'w+');
        $n = 0;
        foreach (orders(1_000_000) as $row) {
            fputcsv($csv, $row, escape: '');
            if (++$n % 1000 === 0) {          // write in pieces of 1,000 rows
                rewind($csv);
                $out->write(stream_get_contents($csv));
                ftruncate($csv, 0);
                rewind($csv);
            }
        }
        rewind($csv);
        $out->write(stream_get_contents($csv));
    },
    headers: [
        'Content-Type' => 'text/csv',
        'Content-Disposition' => 'attachment; filename="orders.csv"',
    ],
));

return $app;
```

```sh
cairo serve server.php
curl -s localhost:8080/export/orders.csv | head -3
curl -s localhost:8080/export/orders.csv | wc -l      # 1000001
```

يتلقى العميل الترويسات فورًا، ثم ناتج كل `write()` لحظة تنفيذه. لا يحتفظ الخادم بأكثر من جزء من الملف، فمليون صف يكلّف ما يكلّفه ألف صف. وتقرأ التصديرات الحقيقية من مؤشر قاعدة البيانات بالطريقة نفسها (`PDOStatement::fetch()` في حلقة).

ما ينبغي معرفته عن التدفق:

- يعمل في Fiber الطلب، فيمكنه أن ينتظر (الصفوف التالية) وتعمل الطلبات الأخرى في الأثناء.
- يعود `write()` فورًا ما دام لدى Go متسع؛ أما مع عميل يقرأ ببطء فينتظر، فالعميل البطيء يبطئ تصديره وحده.
- العميل الذي ينصرف ينهيه: يرمي `write()` التالي الاستثناء `Cairo\Context\Canceled`، فاتركه يمرّ.
- مهلة الطلب (30 ثانية هنا) ما زالت سارية. والتصدير الذي يستغرق أطول يحتاج إلى مهلة أطول، أو إلى إلغائها: `->noTimeout()` على المسار.

## 2. خلاصة أحداث يكتبها PHP

Server-Sent Events تدفق يفهمه المتصفح: `new
EventSource(url)` يتصل ويستقبل الأحداث ويعيد الاتصال من تلقاء نفسه
إذا انقطع الاتصال. أضف صفحة ومسارًا يرسل ساعة الخادم كل ثانية، قبل `return $app;` (قائمة الأخبار في الصفحة تمتلئ في الخطوة 3):

```php
$http->get('/', fn (): Response => Response::html(<<<'HTML'
    <!doctype html>
    <title>Live</title>
    <p>Server time: <b id="clock">…</b></p>
    <ul id="news"></ul>
    <script>
      const feed = new EventSource('/clock');
      feed.addEventListener('tick', (e) => document.getElementById('clock').textContent = e.data);
      const news = new EventSource('/news');
      news.addEventListener('news', (e) => {
        const li = document.createElement('li');
        li.textContent = JSON.parse(e.data).text;
        document.getElementById('news').prepend(li);
      });
    </script>
    HTML));

$http->get('/clock', fn (Request $req): Response => Response::events(function (Events $events): void {
    $events->retry(2000);                         // reconnect after 2 s if the connection drops
    while (true) {
        $events->send(gmdate('H:i:s'), event: 'tick');
        Cairo\sleep(1);
    }
}))->noTimeout();
```

افتح `http://localhost:8080/` فتتحرك الساعة. ومع `curl -N
localhost:8080/clock` ترى صيغة البيانات كما تُرسل عبر الشبكة:

```
retry: 2000

event: tick
data: 09:41:07

event: tick
data: 09:41:08
```

كل عميل لـ `/clock` هو Fiber ينام بين حدثين: نحو 50 KB من الذاكرة ولا استهلاك لوحدة المعالجة المركزية (CPU) أثناء انتظاره، فيحمل خيط PHP واحد آلافًا منها. وتنتهي الحلقة حين ينصرف العميل، لأن `send()` و `sleep()` ترميان `Context\Canceled` حينئذٍ. وللمسار `noTimeout()`: فالخلاصة يُقصد بها أن تبقى مفتوحة، ومهلة الخادم كانت ستنهيها بعد 30 ثانية.

## 3. رسالة واحدة لكل مستمع: المواضيع

الساعة يكتبها لكل عميل Fiber خاص به. أما الأخبار فهي نفسها للجميع، فينبغي أن تُنشر مرة واحدة وتوصلها Go. هذا هو معنى المواضيع (topics): `Topic::publish()` يرسل رسالة إلى كل عميل يستمع إلى موضوع، و `Response::eventsFrom()` يجعل الطلب مستمعًا ينتهي Fiber الخاص به فورًا. أضف مسارين آخرين:

```php
// Each browser that opens / listens here; no PHP runs for it afterwards.
$http->get('/news', fn (): Response => Response::eventsFrom('news'));

// Anyone with the token may post news, which every listener gets at once.
$http->post('/news', function (Request $req): Response {
    $token = (string) getenv('NEWS_TOKEN');
    if ($token === '' || !hash_equals($token, (string) $req->header('Authorization'))) {
        return Response::json(['error' => 'not allowed'], 403);
    }
    $input = json_decode($req->body(), true);
    $text = is_array($input) ? trim((string) ($input['text'] ?? '')) : '';
    if ($text === '' || strlen($text) > 280) {
        return Response::json(['error' => 'text: 1 to 280 characters'], 422);
    }
    $listeners = Topic::publish('news', json_encode(['text' => $text]), event: 'news');
    return Response::json(['delivered_to' => $listeners]);
});
```

```sh
NEWS_TOKEN='Bearer change-me' cairo serve server.php
```

افتح الصفحة في نافذتي متصفح، ثم انشر:

```sh
curl localhost:8080/news -H 'Authorization: Bearer change-me' -d '{"text":"Hello, everyone"}'
# {"delivered_to":2}
```

تعرضه الصفحتان فورًا. يقرر معالج `GET /news` من يحق له الاستماع إلى ماذا (تحقق من جلسة أو رمز هناك، كما في أي مسار) ثم يعود؛ وتحتفظ Go بالاتصال وتكتب الأحداث. المستمع لا يكلّف Fiber، فيحمل الخادم الواحد منهم بقدر ما لديه من واصفات الملفات والذاكرة.

تعيش المواضيع داخل العملية: فالرسالة تصل إلى عملاء هذا الخادم فقط، والعميل الذي لم يكن متصلًا حين نُشرت لا يستقبلها. وللحصول على سجل تاريخي، حتى يستلم العميل العائد ما فاته، وللتحديثات التي لا يراها إلا بعض المستخدمين، ولبرامج أخرى تنشر، استخدم [مركز Mercure](mercure-notifications.md).

## 4. أيها تستخدم

| ما تريده | الاستخدام | كلفة العميل |
|---|---|---|
| ردّ كبير يُرسل أثناء إنتاجه | `Response::stream()` | طلبه، حتى ينتهي الرد |
| أحداث تختلف من عميل إلى آخر (تقدّم مهمته الخاصة، أسعاره الخاصة) | `Response::events()` | Fiber، نحو 50 KB، ولا استهلاك لوحدة المعالجة أثناء الانتظار |
| الأحداث نفسها لعدة عملاء | `Response::eventsFrom()` و `Topic::publish()` | لا Fiber؛ تكتب Go الأحداث |
| رسائل في الاتجاهين (دردشة، ألعاب، تعاون) | [WebSockets](chat-room.md) | Fiber، أو لا شيء فيما توصله المواضيع |
| سجل تاريخي للعملاء العائدين، تحديثات خاصة، برامج أخرى تنشر | [Mercure](mercure-notifications.md) | لا شيء في PHP |

## إلى أين تذهب بعد ذلك

- رسائل في الاتجاهين: [غرفة دردشة بـ WebSockets](chat-room.md).
- خلف nginx أو وكيل آخر، أوقف التخزين المؤقت (buffering) فيه لهذه المسارات
  (`Response::events()` يرسل أصلًا `X-Accel-Buffering: no` من أجل nginx).
- التفاصيل: [الردود المتدفقة و Server-Sent Events والملفات](../streaming.md)،
  [WebSockets والمواضيع](../websockets.md#topics).
