# gRPC

يحوّل `cairo gen` ملفات `.proto` إلى PHP: صنف لكل رسالة (خصائص مكتوبة الأنواع، ومُنشئ بوسائط مسمّاة، و `fromArray()` / `toArray()`)، وصنف من الثوابت لكل enum، ولكل خدمة واجهة تُنفَّذ وعميل مكتوب الأنواع. ولا يحتاج إلى `protoc` ولا إلى بيئة تشغيل `google/protobuf`.

```sh
cairo gen --out gen proto/helloworld.proto     # -I DIR for imports
```

```php
require __DIR__ . '/gen/autoload.php';

final class Greeter implements Helloworld\GreeterInterface
{
    public function SayHello(HelloRequest $request, Cairo\Context $ctx): HelloReply
    {
        if ($request->name === '') {
            throw new Cairo\Grpc\Exception(Cairo\Grpc\Code::INVALID_ARGUMENT, 'name is required');
        }
        return new HelloReply(message: "Hello {$request->name}");
    }
}
```

يقرأ Go كل استدعاء بواسطة واصف الدالة ويمرّره إلى PHP على هيئة مصفوفة بشكل protojson؛ وعندما يكون أول معامل في المعالج صنفًا مولَّدًا، يبنيه Cairo بـ `fromArray()`، ويعود الكائن المُرجَع عبر `toArray()`. أما المعالجات التي تأخذ مصفوفات عادية وتُرجعها فتظل تعمل.

ينهي المعالج استدعاءه بحالة عن طريق رمي `Cairo\Grpc\Exception`: يذهب رمزها ونصها إلى العميل. وأي استثناء آخر ينهي الاستدعاء بالحالة INTERNAL والنص `internal error`، ويُكتب في السجل. أما الرمز الذي ليس من رموز gRPC (0، أو فوق 16) فيُرسل على أنه UNKNOWN.

تُكتب المصفوفة مباشرة من بايتات الرسالة، ويُحوَّل الرد إلى بايتات بالطريقة نفسها: لا كائن رسالة ولا نص JSON بينهما. أما الرسالة التي تحمل نوعًا معروفًا من `google.protobuf`، ورسالة من ملف proto2، وقيمة بإحدى الصيغ الأكثر تساهلًا التي يقرؤها protojson (رقم مكتوب كسلسلة نصية في حقل من 32 بتًا مثلًا)، فتسلك الطريق الأطول عبر protojson نفسه. والنتيجة واحدة في الحالتين؛ والفرق في الكلفة فقط، نحو 0.15 µs مقابل 2.5 µs لرسالة صغيرة. والرد الذي ليس رسالة من نوع الدالة (حقل من نوع خاطئ، أو حقل ليس في الرسالة) ينهي استدعاءه بالحالة INTERNAL؛ ويذكر السجل ما الخطأ فيه، ولا يعرف العميل إلا نوع الرسالة.

تحتوي مصفوفة الرسالة على كل حقل من كل رسالة فيها، سواء ضُبط أم لا، لذلك فهي أكبر من بايتات الرسالة: قائمة من ألف رسالة فارغة هي بضعة كيلوبايتات من البايتات وألف مصفوفة. تستقبل gRPC رسائل حجمها 4 MiB على الأكثر، ولا يعطي Cairo خيط PHP إلا الرسائل التي تشغل مصفوفتها نحو 32 MiB من الذاكرة على الأكثر وتتداخل صيغة JSON فيها 512 مستوى على الأكثر، وهذا ما يفكّ PHP ترميزه. والرسالة الأكبر أو الأعمق تُنهي استدعاءها بالحالة RESOURCE_EXHAUSTED قبل أن يراها PHP، وكذلك الرد الذي هو بهذا الحجم على استدعاء أجراه PHP بـ `Cairo\Grpc\Client`: يرمي الاستدعاء `Cairo\Grpc\ClientException` بهذا الرمز.

التعيين: تستخدم الخصائص أسماء حقول protojson (بنمط lowerCamelCase)؛ والأعداد الصحيحة من 64 بتًا هي `int` في PHP؛ و `bytes` سلاسل خام؛ و enum أعداد `int` مع ثوابت؛ والحقول `optional` و `oneof` تقبل القيمة null؛ والأنواع المتداخلة تُسمّى `Outer_Inner`؛ وتبقى الأنواع المعروفة `google.protobuf.*` بصيغة protojson (سلسلة نصية لـ `Timestamp`). والحقل الذي لا يستطيع PHP أن يجعل `json_name` الخاص به اسم خاصية (`"user-id"`) يحتفظ بهذا الاسم مفتاحًا له في المصفوفة، وتحمل خاصيته اسم الحقل نفسه (`$user_id`). ويرفض `cairo gen` قيمة `option php_namespace` التي ليست مساحة أسماء PHP، في الملف وفي الملفات التي يستوردها: فمساحة الأسماء تُكتب في الأصناف وهي مجلدها تحت `--out`.

تحصل دوال التدفق على `Cairo\Grpc\ServerStream`. تأخذ معالجات تدفق الخادم `(request, stream, ctx)` وتستدعي `send()` لإرسال ردودها؛ وتأخذ معالجات تدفق العميل والتدفق ثنائي الاتجاه `(stream, ctx)` وتستدعي `recv()` (أو `foreach`) لقراءة رسائل العميل حتى `null`. ويُرجع معالج تدفق العميل ردّه، وينهي الاستثناء التدفق بحالته:

```php
public function CountUp(CountRequest $request, ServerStream $stream, Cairo\Context $ctx): void
{
    for ($i = 1; $i <= $request->count; $i++) {
        $stream->send(new HelloReply(message: "{$request->name} $i"));
    }
}

public function Chat(ServerStream $stream, Cairo\Context $ctx): void
{
    foreach ($stream as $request) {           // HelloRequest objects
        $stream->send(new HelloReply(message: "Hello {$request->name}"));
    }
}
```

يضع `send()` الرد في طابور ليكتبه Go باستدعاء واحد، ويعود دون تبديل Fiber؛ ومتى صار 64 ردًا في الانتظار، ينتظر هو حتى يتوفر مكان. وتصل الردود الموضوعة في الطابور إلى العميل قبل حالة الاستدعاء، ويُرمى فشل الكتابة (غادر العميل) عند `send()` التالي.

يقرأ Go رسائل العميل قبل المعالج، ابتداءً من أول `recv()`: 64 رسالة أو 1 MiB على الأكثر، وبعدها يواجه العميل التحكم في التدفق في HTTP/2 كما يواجهه مع أي قارئ بطيء. ولا ينتظر `recv()` إلا عندما لا تكون هناك رسالة وصلت، فلا يدفع المعالج الذي يقرأ رسائل كثيرة انتظارًا لكل واحدة.

<!-- illustration: grpc-stream -->

فحص الصحة (`grpc.health.v1`) مدمج. أما الانعكاس (reflection) في الخادم، الذي تسأل به أدوات مثل grpcurl و Postman الخادم عمّا يقدّمه، فتفعّله أنت:

```php
$app->grpc(':9000')->proto(__DIR__ . '/proto/app.proto')->reflection();
```

ويعمل `grpcurl -plaintext localhost:9000 list` حينئذ. يصف الانعكاس كل خدمة ورسالة في التطبيق لكل من يصل إلى المنفذ، لذلك أبقِه معطّلًا حيث يكون المنفذ عامًا وواجهة API ليست عامة.

يسري حدّان على كل خادم:

- **للرد 60 ثانية ليُكتب.** يُتخلّى عن عميل التدفق الذي لا يستلم ردودًا بعد هذه المدة: يرمي `send()` في المعالج، وينتهي الاستدعاء بالحالة `CANCELLED`. أما العميل الذي يقرأ، مهما كان بطيئًا، فيبقى.
- **للاتصال الواحد 250 استدعاءً مفتوحًا على الأكثر.** ينتظر العميل الذي يتجاوز هذا العدد بالاستدعاء التالي حتى ينتهي أحدها، وتفعل مكتبة gRPC عنده ذلك بنفسها.

لخدمة gRPC عبر TLS، أعطِ الخادم شهادة: `$app->grpc(':9000')->tls($certFile, $keyFile)`. تُعاد قراءة ملفي PEM عندما يتغيران؛ انظر [HTTPS و HTTP/2](https.md).

استدعاء خدمات gRPC: يحمل العميل المولَّد واصفات `.proto` الخاصة به، ويأخذ `Cairo\Grpc\Client` مصفوفات مع ملفات `.proto`. تعمل الاستدعاءات عبر grpc-go على goroutine في Go (ينتظر Fiber فقط، وتحدّ مهلة الطلب من الاستدعاء)؛ وتُشارَك الاتصالات بين الطلبات والخيوط.

```php
$greeter = new Helloworld\GreeterClient('greeter:9000', ['timeout' => 2]);   // tls => true or [cafile, cert, key, server_name]
$reply = $greeter->SayHello(new HelloRequest(name: 'Cairo'), ['metadata' => ['x-trace' => $id]]);

$client = new Cairo\Grpc\Client('greeter:9000', ['protos' => [__DIR__ . '/proto/helloworld.proto']]);
$reply = $client->call('/helloworld.Greeter/SayHello', ['name' => 'Cairo']);       // a protojson array
$full = $client->invoke('/helloworld.Greeter/SayHello', ['name' => 'Cairo']);      // ->message, ->headers, ->trailers
```

تُرمى `Cairo\Grpc\ClientException` مع رمز الحالة عند أي حالة غير OK، وكذلك عند استدعاء تعذّر إجراؤه. وهي `Cairo\Grpc\Exception`، فالشيفرة التي تلتقط تلك تلتقط هذه. لكنها حالة الخادم الآخر، وليست حالة موجّهة إلى من استدعى معالج gRPC الذي أجرى الاستدعاء: فنصها نص الخادم الآخر، أو يسمّيه (العنوان الذي تعذّر الوصول إليه). وإذا تُركت دون التقاط في معالج أنهت الاستدعاء الذي يُخدم بالحالة INTERNAL وذهبت إلى السجل، مثل أي استثناء ليس حالة. والمعالج الذي هو بوابة يختار ما يعرفه من استدعاه:

```php
try {
    return $this->backend->SayHello($request);
} catch (Cairo\Grpc\ClientException $e) {
    if ($e->getCode() === Cairo\Grpc\Code::NOT_FOUND) {
        throw new Cairo\Grpc\Exception(Cairo\Grpc\Code::NOT_FOUND, "nobody is called {$request->name}");
    }
    throw $e;   // INTERNAL for the caller, the backend's words for the log
}
```

`examples/gateway` خادم من هذا النوع، جاهز للتشغيل.

تُرجع دوال التدفق `Cairo\Grpc\ClientStream`، وترمي دالتاه `send()` و `recv()` الاستثناء نفسه:

```php
foreach ($greeter->CountUp(new CountRequest(name: 'n', count: 3)) as $reply) { ... }   // server streaming

$join = $greeter->JoinNames();                     // client streaming
$join->send(new HelloRequest(name: 'Ada'));
$reply = $join->closeAndRecv();

$chat = $greeter->Chat();                           // bidirectional
$chat->send(new HelloRequest(name: 'one'));
$reply = $chat->recv();                             // null once the server is done
$chat->closeSend();
```

وفي `Cairo\Grpc\Client` الشيء نفسه عبر `stream()` و `serverStream()`. يحتفظ التدفق بمهلة الطلب، ويلغيه `close()` (أو التخلص من الكائن).

يعمل تدفق العميل مثل تدفق المعالج. يضع `send()` الطلب في طابور ليكتبه Go ويعود؛ ومتى صار 64 طلبًا في الانتظار، ينتظر هو حتى يتوفر مكان. والطلب الذي ليس رسالة من نوع الدالة يرفضه `send()` الخاص به؛ والذي تعذّرت كتابته يُرمى عند `send()` التالي أو عند `closeSend()`، الذي يعود حين يُكتب كل ما أُرسل. وتأتي حالة الاستدعاء من `recv()`، بعد الردود التي وصلت قبلها. وتُقرأ الردود مسبقًا في Go، 64 أو 1 MiB على الأكثر، ولا ينتظر `recv()` إلا عندما لا يكون قد وصل أي رد.

تنتقل الرسائل بين العميل و PHP كما تنتقل في الخادم: مباشرة بين بايتات protobuf ومصفوفة PHP، مع protojson للاستثناءات نفسها.
