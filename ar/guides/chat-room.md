# غرفة دردشة بـ WebSockets

ستبني دردشة بغرف: صفحة تتصل عبر WebSocket، ومعالجًا يتحقق ممن يتصل، ومواضيع توصل كل رسالة إلى جميع من في الغرفة. تصل الرسائل إلى ألف عضو بتكلفة تعادل تكلفتها لعضوين، لأن Go هو من يوزّعها، لا PHP.

**ما تحتاج إليه:** Cairo (يثبّته دليل [تطبيقك الأول](first-app.md)) ومتصفح.

## 1. الخادم

```php
<?php // server.php
use Cairo\App;
use Cairo\Http\{Request, Response, Topic, WebSocket};

$app = new App();
$http = $app->http(':8080');

$http->get('/', fn (): Response => Response::html(file_get_contents(__DIR__ . '/chat.html')));

$http->get('/rooms/{room}', function (Request $req): Response {
    $room = $req->param('room');
    $name = trim((string) $req->query('name'));
    if (!preg_match('/^[a-z0-9-]{1,32}$/', $room) || $name === '' || mb_strlen($name) > 20) {
        return Response::text("a room of a-z, 0-9 and -, and a name of 1 to 20 characters\n", 422);
    }
    $topic = "room.$room";

    return Response::websocket(function (WebSocket $ws) use ($topic, $name): void {
        $ws->subscribe($topic);
        Topic::publish($topic, json_encode(['system' => "$name joined"]));
        try {
            while (($message = $ws->receive()) !== null) {
                $text = trim($message->data);
                if ($text !== '' && mb_strlen($text) <= 500) {
                    Topic::publish($topic, json_encode(['from' => $name, 'text' => $text]));
                }
            }
        } finally {
            Topic::publish($topic, json_encode(['system' => "$name left"]));
        }
    }, maxMessage: 4096);
})->noTimeout();

return $app;
```

ما يفعله كل جزء:

- **يعمل معالج المسار أولًا، كما في أي طلب.** يتحقق من الغرفة والاسم، ولا يحوّل الاتصال إلى WebSocket إلا `Response::websocket()`. وفي تطبيق حقيقي تتحقق هنا من الجلسة أو من رمز وتجيب بـ 401 بدلًا من ذلك.
- **يعمل معالج المقبس في Fiber الطلب** ما دام المقبس مفتوحًا. تنتظر `receive()`، ولا توقف إلا Fiber هذا الطلب، وتعيد `null` عندما يغادر العميل.
- **تتولى `subscribe()` و `Topic::publish()`** التوزيع إلى الجميع. تُنشر الرسالة مرة واحدة، ويكتبها Go إلى كل مقبس مشترك في الغرفة، بما فيه هذا المقبس: لا حلقة PHP على الأعضاء، ولا يؤخر اتصال بطيء لدى أي عضو بقية الأعضاء.
- **الحدود.** يغلق `maxMessage: 4096` أي مقبس يرسل أكثر من ذلك في رسالة واحدة؛ ويقيّد المعالج أيضًا الرسالة بـ 500 حرف قبل أن ينشرها. والرسالة النصية التي ليست بترميز UTF-8 لا تصل إلى PHP أبدًا.
- **`noTimeout()`**: المقبس مقصود له أن يبقى، ومهلة الخادم كانت ستنهيه.

يجب أن يكون `Origin` المتصفح هو مضيف الصفحة نفسه، حتى لا يستطيع موقع آخر فتح مقبس بملفات تعريف الارتباط الخاصة بمستخدميك. مرّر `origins:` إلى `Response::websocket()` للسماح لغيره.

## 2. الصفحة

```html
<!-- chat.html -->
<!doctype html>
<meta charset="utf-8">
<title>Chat</title>
<form id="join">
  <input id="room" value="lobby" required> <input id="name" placeholder="Your name" required>
  <button>Join</button>
</form>
<ul id="log"></ul>
<form id="say" hidden><input id="text" autocomplete="off" required> <button>Send</button></form>
<script>
  const $ = (id) => document.getElementById(id);
  let ws;
  $('join').onsubmit = (e) => {
    e.preventDefault();
    const url = `ws://${location.host}/rooms/${encodeURIComponent($('room').value)}?name=${encodeURIComponent($('name').value)}`;
    ws = new WebSocket(url);
    ws.onmessage = (m) => {
      const msg = JSON.parse(m.data);
      const li = document.createElement('li');
      li.textContent = msg.system ?? `${msg.from}: ${msg.text}`;
      $('log').append(li);
    };
    ws.onopen = () => { $('join').hidden = true; $('say').hidden = false; $('text').focus(); };
    ws.onclose = () => { $('say').hidden = true; $('join').hidden = false; };
  };
  $('say').onsubmit = (e) => { e.preventDefault(); ws.send($('text').value); $('text').value = ''; };
</script>
```

لاحظ `textContent`: تُعرض الرسالة نصًا لا HTML أبدًا، فلا يستطيع أحد أن يضع سكربتًا في صفحات الآخرين.

```sh
cairo serve server.php
```

افتح `http://localhost:8080/` في نافذتين، وانضم إلى الغرفة نفسها باسمين، وتحادثا. أغلق إحدى النافذتين: تقول الأخرى إن ذلك الاسم غادر.

## 3. رسائل من جانب الخادم

يستطيع أي شيء أن ينشر في غرفة، لا أعضاؤها وحدهم: مسار، أو مهمة، أو نتيجة مهمة في طابور. والإعلان لكل غرفة مفتوحة استدعاء واحد لكل غرفة:

```php
$http->post('/rooms/{room}/announce', function (Request $req): Response {
    // check that the caller may announce: an admin's session or a token
    $sent = Topic::publish('room.' . $req->param('room'), json_encode(['system' => $req->body()]));
    return Response::json(['delivered_to' => $sent]);
});
```

تعيد `Topic::publish()` عدد العملاء الذين استمعوا، ولا تنتظرهم أبدًا. والعميل الذي يقرأ أبطأ مما تتكلم غرفته يُسقَط عندما تنتظره 64 رسالة؛ وتعيد صفحة المثال السابق الاتصال عندما ينضم المستخدم من جديد (والصفحة الحقيقية ستعيد الاتصال من تلقاء نفسها، بعد تأخير قصير).

## 4. إلى أي مدى يصل خادم واحد

يحتفظ المقبس بـ Fiber الخاص به وهو ينتظر في `receive()`: نحو 24 KB من ذاكرة PHP (و 60 KB من العملية في المجموع) ولا شيء من وحدة المعالجة المركزية (CPU). ويُحسب `memory_limit` في PHP لكل خيط PHP، فمع القيمة الافتراضية 128M يحمل الخيط نحو 5,300 مقبس؛ ارفعه في `php.ini` للمزيد. وتحتاج العملية إلى واصف ملف لكل اتصال
(`ulimit -n`). والمواضيع ملك العملية: خادمان خلف موازن حمل لا يتشاركان غرفهما. والغرف التي تمتد عبر عدة خوادم تحتاج إلى ناقل رسائل بينها (Redis pub/sub أو NATS)، ولا يوفّره Cairo؛ أو وجّه كل أعضاء الغرفة إلى الخادم نفسه.

## ما بنيته، وإلى أين تذهب بعد ذلك

دردشة بغرف، ومدخلات متحقَّق منها، وتوزيع إلى الجميع يكلّف PHP استدعاءً واحدًا لكل رسالة، وإعلانات من جانب الخادم.

- خلاصات في اتجاه واحد لا تكلّف Fiber لكل عميل:
  [تصدير متدفق وتحديثات مباشرة](live-updates.md).
- التفاصيل: [WebSockets والمواضيع](../websockets.md) (الحدود، ورموز الإغلاق، وكلفة المقبس)، و [Middleware](../middleware.md).
- المجلد `examples/websocket` في مستودع Cairo خادم قابل للتشغيل فيه كل ما سبق.
