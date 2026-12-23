# Cairo\Net

مقابس و DNS من حزمة `net` في Go، للبروتوكولات التي لا يوجد لها عميل PHP.
داخل Fiber لا ينتظر إلا ذلك Fiber نفسه، وتقطع مهلة الطلب القراءة أو الكتابة
أو قبول الاتصال إذا حُجب.

```php
use Cairo\Net;

$conn = Net\dial('tcp', 'redis:6379', ['timeout' => 2]);   // also tls, unix, udp
$conn->setTimeout(5)->write("PING\r\n");
$conn->readLine("\r\n");          // "+PONG\r\n"; also read(), readExactly()

$server = Net\listen('tcp', '127.0.0.1:0');               // or 'tls' with cert/key
Cairo\async(function () use ($server) {
    $peer = $server->accept();
    while (($line = $peer->readLine()) !== null) {
        $peer->write($line);
    }
});

$udp = Net\listenPacket('udp', '0.0.0.0:0');
$udp->writeTo('ping', '10.0.0.5:9999');
[$data, $from] = $udp->readFrom(timeout: 1);

$dns = new Net\Resolver('1.1.1.1:53');                     // or the system resolver
$dns->lookupMX('example.com');   // also lookupHost/IPv4/IPv6/Addr/CNAME/TXT/NS/SRV
```

تقبل اتصالات `tls` خيارات سياق التدفق `ssl` في PHP التي يتبعها Go،
بمعناها في PHP ([الجدول](tls.md#the-contexts-ssl-options)):
`verify_peer` و `verify_peer_name` و `allow_self_signed` و `verify_depth` و
`peer_name` و `peer_fingerprint` و `cafile` و `capath` و `local_cert` و
`local_pk` و `passphrase` و `SNI_enabled` و `SNI_server_name` و
`min_proto_version` و `max_proto_version` و `alpn_protocols`. أي خيار آخر
يُطلق استثناءً. تُطلق الإخفاقات
الاستثناء `Cairo\Net\NetException` ومعه `kind` (من قيمه `dial` و `tls` و `timeout` و
`closed` و `eof` و `not_found` وغيرها)، وتُطلق المهل الزمنية الاستثناء `TimeoutException`.

تقرأ كل عملية قراءة 16 MiB على الأكثر (`read()` و `readExactly()` و `readLine()` و
`readFrom()`)، وإن كان المقروء أطول أُطلق استثناء. تبقى بايتات القراءة في ذاكرة Go
إلى أن تصل إلى PHP، وهي ذاكرة لا يحسبها `memory_limit`، وكثيرًا ما يكون الطول
هو ما أعلن عنه النظير: اقرأ الرسالة الأطول على أجزاء.

تنهي المهلة الزمنية الخاصة بالاتصال (`setTimeout()`) القراءة أو الكتابة
بإطلاق `TimeoutException`، ويبقى الاتصال مفتوحًا. أما مهلة الطلب،
أو `Context::withTimeout()` حول الاستدعاء، فتنهيها بإطلاق استثناء Context
ويُغلق الاتصال: لأن الرد على ما طُلب
سيصل لاحقًا، وستظنه القراءة التالية ردًّا على طلبها. يبقى مقبس
الحزم (datagram) والمستمِع مفتوحين.

تعيد `readFrom()` على مقبس `unixgram` القيمة `''` بوصفها مرسِل
الحزمة التي جاءت من مقبس لا اسم له.
