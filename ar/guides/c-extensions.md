# منع امتداد C من الحجب

تنتظر PDO و curl وتدفقات PHP والدالة `sleep()` داخل Fiber الطلب في كل بناء من Cairo: حين ينتظر طلب، تعمل الطلبات الأخرى على خيطه. أما امتداد C الذي يفتح مقابسه الخاصة (ext-sockets و memcached و amqp ومُشغّل MongoDB) فينتظر داخل شيفرة C الخاصة به، ويحجب هذا الانتظار الخيط كله ما لم يكن الامتداد في قائمة Cairo. يُدرج Cairo
[الامتدادات التي قاسها](../nonblocking.md#extensions-that-are-listed-once-they-are-loaded)
في قائمته من تلقاء نفسه متى حُمّلت. أما الامتداد الذي لا يعرفه، كامتداد خاص بشركتك مثلًا، فعليك أنت أن تُدرجه. هنا يؤدي ext-sockets هذا الدور: سترى كيف يحجب، وتجده بكاشف الحجب، وتصلحه بسطر واحد، أولًا بالطريقة الآمنة ثم بالطرق السريعة.

**ما تحتاج إليه:** Cairo (يثبّته [تطبيقك الأول](first-app.md)) و Python 3 لتشغيل خدمة صغيرة تتصل بها. الامتداد `sockets` موجود في الملف التنفيذي.

## 1. خدمة تردّ ببطء

خدمة مخزون ببروتوكول أسطر: ترسل `STOCK A1` فتردّ `A1 7` بعد نصف ثانية.

```python
# stockd.py: a slow line protocol, "STOCK <sku>" -> "<sku> <units>" after half a second
import asyncio

async def serve(reader, writer):
    while line := await reader.readline():
        sku = line.decode().split()[-1]
        await asyncio.sleep(0.5)
        writer.write(f"{sku} 7\n".encode())
        await writer.drain()
    writer.close()

async def main():
    server = await asyncio.start_server(serve, '127.0.0.1', 7000)
    async with server:
        await server.serve_forever()

asyncio.run(main())
```

```sh
python3 stockd.py &
```

## 2. التطبيق الذي يحجب

```php
<?php // server.php
use Cairo\App;
use Cairo\Http\{Request, Response};

/** Asks the stock service for one SKU over its line protocol. */
function stock(string $sku): string
{
    $socket = socket_create(AF_INET, SOCK_STREAM, SOL_TCP);
    socket_set_option($socket, SOL_SOCKET, SO_RCVTIMEO, ['sec' => 2, 'usec' => 0]);
    if (!@socket_connect($socket, '127.0.0.1', 7000)) {
        throw new RuntimeException('stock service unreachable');
    }
    socket_write($socket, "STOCK $sku\n");
    $line = socket_read($socket, 256, PHP_NORMAL_READ);
    socket_close($socket);
    return trim((string) $line);
}

$app = (new App())->threads(1)->detectBlocking(0.1)
    ->blocking(['sockets']);   // off Cairo's list, as an extension it does not know

$http = $app->http(':8080');
$http->get('/', fn (): Response => Response::text("ok\n"));
$http->get('/stock/{sku}', fn (Request $req): Response =>
    Response::text(stock($req->param('sku')) . "\n"));

return $app;
```

ext-sockets موجود في قائمة Cairo، و `blocking()` تُخرجه منها: فتحجب انتظاراته الخيط كما تفعل انتظارات الامتداد المجهول. الخيط واحد، فالأثر واضح. أرسل عشرة طلبات مخزون دفعة واحدة، وطلبًا واحدًا إلى `/` أثناء تنفيذها:

```sh
cairo serve server.php
for i in $(seq 10); do curl -s localhost:8080/stock/A$i > /dev/null & done
curl -w '%{time_total}s\n' localhost:8080/
```

تستغرق الطلبات العشرة 5 ثوانٍ، واحدًا بعد الآخر، أما `/` الذي يحتاج إلى ميلي ثانية واحدة فينتظر 4.9 ثانية خلفها. ويوضح الكاشف السبب:

```
level=WARN msg="a blocking call held the PHP thread" function=socket_read extension=sockets call=recv ms=501 hint="list the extension with $app->nonBlocking() to have its waits suspend only the fiber"
level=INFO msg="cairo: blocking: request 2 kept its PHP thread busy for 124ms; other requests on the thread waited. At:
  /app/server.php:14 in stock()
  /app/server.php:24 in {closure}()"
```

يذكر السطر الأول الدالة وامتدادها واستدعاء النظام الذي انتظرت فيه. ويعطي الثاني سطر شيفرتك. شغّل مجموعة اختباراتك أو اختبار حمل مع تفعيل `detectBlocking()`، فيظهر كل استدعاء من هذا النوع.

## 3. إدراج الامتداد في القائمة: التناوب

بدلًا من سطر `blocking()`:

```php
$app = (new App())->threads(1)->detectBlocking(0.1)
    ->nonBlocking(['sockets']);
```

الطلبات نفسها: يردّ `/` الآن في أقل من ميلي ثانية، وتستغرق الطلبات العشرة 5 ثوانٍ كما كانت. فالانتظار في `socket_read()` يعلّق Fiber الخاص به فقط، فيخدم الخيط كل ما عداه، لكن Fibers الخيط الواحد تتناوب داخل الامتداد: استدعاء واحد إليه في كل مرة.

هذا هو الافتراضي الآمن، وهو مناسب لأي امتداد حتى لو لم تعرف عنه شيئًا: ترى المكتبة استدعاءً واحدًا في كل مرة على الخيط، تمامًا كما كان من قبل، ويظل الاتصال الذي تتشاركه الطلبات (مقبض دائم، أو عميل في singleton) يعمل.

## 4. التزامن: لكل طلب اتصاله الخاص

هنا يفتح كل طلب مقبسًا خاصًا به، ولا يحتفظ ext-sockets بأي حالة للخيط عبر الانتظار. لذلك يمكن للاستدعاءات أن تتداخل:

```php
$app = (new App())->threads(1)->detectBlocking(0.1)
    ->nonBlocking(['sockets'], concurrent: true);
```

تستغرق الطلبات العشرة الآن 0.52 ثانية معًا، على خيط واحد.

يجعل `concurrent: true` أمرين من مسؤوليتك:

- **يحتاج كل Fiber إلى اتصال خاص به**: اتصال لكل طلب، أو اتصال من [مجمّع](../pools.md). إذا انتظر اثنان من Fibers على مقبس واحد فإنهما يفشلان بالرسالة `socket is already in use by another fiber`.
- **يجب ألا يحتفظ الامتداد بقفل أو بحالة للخيط عبر الانتظار.** إن كنت لا تعرف، فاتركه يعمل بالتناوب.
  يجيب [المستوى الذي يتحمله كل امتداد](../extension-levels.md) عن ذلك في الامتدادات الشائعة: memcached و redis و amqp و mongodb و ldap و ssh2 وغيرها.

## 5. بوابة لكل اتصال: سريع، وآمن على اتصال مشترك

```php
$app = (new App())->threads(1)->detectBlocking(0.1)
    ->nonBlocking(['sockets'], perConnection: true);
```

تستغرق الطلبات العشرة هنا أيضًا نحو نصف ثانية. تتناوب Fibers على كل مقبس بدلًا من الامتداد كله، فتتداخل الطلبات التي لها مقبس خاص بها، وإذا استخدم اثنان من Fibers مقبسًا واحدًا حصل كل منهما على ردّه الخاص، في الحالة التي يفشل فيها `concurrent: true`. ولا يطلب من الامتداد إلا شيئًا واحدًا: ألا يحتفظ بشيء للخيط كله عبر الانتظار. ويرى Cairo بنفسه [أي كائناته هي اتصال واحد](../nonblocking.md#a-gate-for-each-connection).

هذا هو المستوى المسجّل لـ ext-sockets في قائمة Cairo. احذف السطر، وسطر `blocking()` أيضًا، فيتصرف التطبيق على النحو نفسه.

## 6. في تطبيقك

- الامتداد الموجود في قائمة Cairo لا يحتاج إلى شيء: فله أسرع مستوى ثبتت صحته بالقياس.
- فعّل `detectBlocking()` في التطوير وفي اختبارات الحمل، واقرأ `extension=` في كل سطر، وأدرج تلك الامتدادات في القائمة.
- ابدأ بكل امتداد في وضع التناوب. وانقل أحدها إلى `perConnection: true` أو `concurrent: true` حين تكون اتصالاته لكل طلب وقد
  [اختبرته](../extension-levels.md#testing-an-extension-yourself).
- الدوال الخاصة بـ PHP التي تنتظر (`stream_select()` و `exec()` و `flock()` و `mail()` وعمليات بحث DNS) لا تحتاج إلى سطر: فهي في القائمة أصلًا.
- الامتداد الذي ليس في الملف التنفيذي (phpredis و imagick و mongodb) يأتي مع الصورة الأصلية أو مع بناء ثابت خاص بك:
  [إضافة امتدادات PHP](../extensions.md). قائمة `nonBlocking()` واحدة تخدم كل البناءات، لأن الامتداد غير المحمّل يُتجاهل.

## إلى أين تذهب بعد ذلك

- التفاصيل: [الامتدادات والانتظارات الأخرى التي لا خطاف لها](../nonblocking.md)،
  [المستوى الذي يتحمله كل امتداد](../extension-levels.md)،
  [العثور على الشيفرة التي تحجب](../blocking.md)،
  [الحجب في رسوم توضيحية](../blocking-in-pictures.md).
- اعثر على بقية ما يبطئ الخادم: [راقبه](observe.md).
