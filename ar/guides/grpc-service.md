# خدمة gRPC وعميلها

ستكتب خدمة مخزون بـ gRPC: ملف `.proto`، وأصناف PHP مولّدة منه، والخدمة التي تنفّذه، ودالة تعمل بالتدفق، ومسار HTTP يستدعي الخدمة بالعميل المولّد. لا `protoc`، ولا امتداد `grpc` لـ PHP، ولا حزمة `google/protobuf`: يقرأ Cairo ملفات `.proto` بنفسه ويتولّى Go خدمة الاستدعاءات.

**ما تحتاج إليه:** Cairo (يثبّته دليل [تطبيقك الأول](first-app.md)). ولاستدعاء الخدمة يدويًا، تفيد أداة [grpcurl](https://github.com/fullstorydev/grpcurl) لكنها اختيارية: فالدليل يستدعي الخدمة أيضًا من PHP.

## 1. صف الخدمة

```proto
// proto/inventory.proto
syntax = "proto3";

package inventory.v1;

service Inventory {
  rpc GetItem (GetItemRequest) returns (Item);
  rpc ListItems (ListItemsRequest) returns (stream Item);
}

message GetItemRequest {
  string sku = 1;
}

message ListItemsRequest {
  int32 min_stock = 1;
}

message Item {
  string sku = 1;
  string name = 2;
  int32 stock = 3;
  int64 price_cents = 4;
}
```

`GetItem` استدعاء عادي: طلب واحد ورد واحد. أما `ListItems` فتعمل بالتدفق: يسأل العميل مرة واحدة ويرسل الخادم عنصرًا من نوع `Item` في كل مرة.

## 2. ولّد أصناف PHP

```sh
cairo gen --out gen proto/inventory.proto
```

```
cairo gen: wrote 6 files to gen (require gen/autoload.php)
```

صار في `gen/Inventory/V1/` الآن صنف لكل رسالة (`Item` و `GetItemRequest` و `ListItemsRequest`) بخصائص مضبوطة الأنواع ومُنشئ يقبل وسائط مسمّاة، والواجهة التي تنفّذها خدمتك (`InventoryInterface`)، وعميل مضبوط الأنواع (`InventoryClient`). تأتي مساحة الأسماء من حزمة proto؛ ويحدد السطر `option php_namespace = "Acme\\Inventory";` في الملف مساحة أخرى. تتحول أسماء الحقول إلى خصائص بأسلوب camelCase، كما في protojson: فـ `price_cents` هي `$item->priceCents`. شغّل `cairo gen` من جديد كلما تغيّر ملف `.proto`.

## 3. نفّذ الخدمة

```php
<?php // src/InventoryService.php
use Cairo\Context;
use Cairo\Grpc\{Code, Exception as GrpcException, ServerStream};
use Inventory\V1\{GetItemRequest, InventoryInterface, Item, ListItemsRequest};

final class InventoryService implements InventoryInterface
{
    /** A stand-in for your database. */
    private const ITEMS = [
        'MUG-01' => ['Coffee mug', 42, 1200],
        'TEE-02' => ['T-shirt', 0, 2500],
        'CAP-03' => ['Cap', 7, 1800],
    ];

    public function GetItem(GetItemRequest $request, Context $ctx): Item
    {
        if ($request->sku === '') {
            throw new GrpcException(Code::INVALID_ARGUMENT, 'sku is required');
        }
        if (!isset(self::ITEMS[$request->sku])) {
            throw new GrpcException(Code::NOT_FOUND, "no item {$request->sku}");
        }
        return self::item($request->sku);
    }

    public function ListItems(ListItemsRequest $request, ServerStream $stream, Context $ctx): void
    {
        foreach (array_keys(self::ITEMS) as $sku) {
            $item = self::item($sku);
            if ($item->stock >= $request->minStock) {
                $stream->send($item);
            }
        }
    }

    private static function item(string $sku): Item
    {
        [$name, $stock, $price] = self::ITEMS[$sku];
        return new Item(sku: $sku, name: $name, stock: $stock, priceCents: $price);
    }
}
```

يتلقى المعالج الطلب في صورة الصنف المولّد، ويعيد الرد في صورة صنف مولّد أيضًا. ولإفشال استدعاء، ارمِ `Cairo\Grpc\Exception` مع رمز حالة gRPC: يتلقى العميل ذلك الرمز ونصّك. أما أي استثناء آخر فينهي الاستدعاء بالحالة `INTERNAL` والنص `internal error`، وتذهب تفاصيله إلى سجل الخادم وحده.

## 4. شغّلها

```php
<?php // server.php
use Cairo\App;
use Cairo\Middleware;

require __DIR__ . '/gen/autoload.php';
require __DIR__ . '/src/InventoryService.php';

$app = new App();

$app->grpc(':9000')
    ->proto(__DIR__ . '/proto/inventory.proto')
    ->service('inventory.v1.Inventory', InventoryService::class)
    ->use(Middleware::timeout(5))
    ->reflection();          // lets grpcurl and Postman list the API; leave off on a public port

return $app;
```

```sh
cairo serve server.php
```

```
level=INFO msg="grpc server listening" addr=0.0.0.0:9000 services=1 tls=false
```

استدعها بـ grpcurl:

```sh
grpcurl -plaintext localhost:9000 list
grpcurl -plaintext -d '{"sku":"MUG-01"}' localhost:9000 inventory.v1.Inventory/GetItem
grpcurl -plaintext -d '{"sku":"NOPE"}' localhost:9000 inventory.v1.Inventory/GetItem   # NotFound
grpcurl -plaintext -d '{"min_stock":1}' localhost:9000 inventory.v1.Inventory/ListItems
```

```json
{
  "sku": "MUG-01",
  "name": "Coffee mug",
  "stock": 42,
  "priceCents": "1200"
}
```

(حقول `int64` سلاسل نصية في JSON، كما يقضي تعيين JSON في protobuf؛ وهي في PHP من النوع `int`.)

فحوص السلامة (`grpc.health.v1`) مدمجة، لتستخدمها موازنات الحمل أو Kubernetes. أما الانعكاس (reflection) فليس مدمجًا: يفعّله `->reflection()`، لأنه يصف كل خدمة وكل رسالة لكل من يصل إلى المنفذ.

## 5. استدعها من PHP

يستدعي العميل المولّد الخدمة بالأصناف نفسها. في سكربت:

```php
<?php // client.php
require __DIR__ . '/gen/autoload.php';

use Cairo\Grpc\{ClientException, Code};
use Inventory\V1\{GetItemRequest, InventoryClient, ListItemsRequest};

$inventory = new InventoryClient('localhost:9000', ['timeout' => 2]);

$mug = $inventory->GetItem(new GetItemRequest(sku: 'MUG-01'));
echo "{$mug->name}: {$mug->stock} in stock\n";

foreach ($inventory->ListItems(new ListItemsRequest(minStock: 1)) as $item) {
    echo "- {$item->sku} {$item->name}\n";
}

try {
    $inventory->GetItem(new GetItemRequest(sku: 'NOPE'));
} catch (ClientException $e) {
    echo $e->getCode() === Code::NOT_FOUND ? "not found\n" : "failed: {$e->getMessage()}\n";
}
```

```sh
cairo php client.php
```

```
Coffee mug: 42 in stock
- MUG-01 Coffee mug
- CAP-03 Cap
not found
```

يرمي الاستدعاء الفاشل `Cairo\Grpc\ClientException` ومعه رمز الحالة. و `['timeout' => 2]` تمنح كل استدعاء ثانيتين؛ ويمكن أن يحمل الاستدعاء مهلته الخاصة أيضًا: `$inventory->GetItem($request, ['timeout' => 0.5, 'metadata' => ['x-trace' => $id]])`.

## 6. واجهة HTTP أمام الخدمة

تتحدث معظم المتصفحات والشركاء بـ JSON عبر HTTP. أضف خادم HTTP إلى التطبيق نفسه، يستدعي خدمة gRPC ويجيب بـ JSON:

```php
<?php // server.php
use Cairo\App;
use Cairo\Grpc\{ClientException, Code};
use Cairo\Http\{Request, Response};
use Cairo\Middleware;
use Inventory\V1\{GetItemRequest, InventoryClient};

require __DIR__ . '/gen/autoload.php';
require __DIR__ . '/src/InventoryService.php';

$app = new App();

$app->grpc(':9000')
    ->proto(__DIR__ . '/proto/inventory.proto')
    ->service('inventory.v1.Inventory', InventoryService::class)
    ->use(Middleware::timeout(5))
    ->reflection();

$inventory = new InventoryClient(getenv('INVENTORY_ADDR') ?: 'localhost:9000', ['timeout' => 1]);

$http = $app->http(':8080');
$http->get('/items/{sku}', function (Request $req) use ($inventory): Response {
    try {
        $item = $inventory->GetItem(new GetItemRequest(sku: $req->param('sku')));
    } catch (ClientException $e) {
        return match ($e->getCode()) {
            Code::NOT_FOUND => Response::json(['error' => 'no such item'], 404),
            Code::DEADLINE_EXCEEDED, Code::UNAVAILABLE => Response::json(['error' => 'try again'], 503),
            default => throw $e,
        };
    }
    return Response::json($item->toArray());
});

return $app;
```

```sh
curl localhost:8080/items/MUG-01     # {"sku":"MUG-01","name":"Coffee mug","stock":42,"priceCents":"1200"}
curl -i localhost:8080/items/NOPE    # 404
```

تعطي `toArray()` الرسالة بصيغة protojson، وهي الصيغة التي طبعها grpcurl، فهي جاهزة لـ `Response::json()`. والاستدعاء الموجَّه إلى الخدمة لا يوقف إلا Fiber طلب HTTP، وتحدّه مهلة الطلب. الخادمان هنا عملية واحدة لأجل الدليل فقط؛ أما في الإنتاج فيسمّي `INVENTORY_ADDR` عنوان الخدمة نفسها. وتتشارك كل طلبات العملية وخيوطها اتصالات العميل.

ما يعرفه المعالج من استدعاء فاشل يبقى عند المعالج: فاستثناء `ClientException` غير الملتقط ينهي طلب HTTP بالحالة 500 (وينهي استدعاء معالج gRPC بالحالة `INTERNAL`)، ويذهب نص الخادم الآخر إلى السجل ولا يصل إلى الرد. قرّر، كما في المثال السابق، ما الذي يحق لعميلك أن يعرفه.

## 7. التدفقات في الاتجاه الآخر

يستطيع العميل أن يرسل تدفقًا أيضًا. أضف إلى ملف proto:

```proto
rpc Restock (stream RestockRequest) returns (RestockSummary);

message RestockRequest { string sku = 1; int32 quantity = 2; }
message RestockSummary { int32 items = 1; int32 units = 2; }
```

ثم أعد التوليد بـ `cairo gen`، وأضف `RestockSummary` إلى سطر `use` في `src/InventoryService.php`، ونفّذ الدالة التي صارت في الواجهة: تأخذ التدفق وتعيد الملخص عندما ينتهي العميل.

```php
public function Restock(ServerStream $stream, Context $ctx): RestockSummary
{
    $items = $units = 0;
    foreach ($stream as $request) {          // RestockRequest objects, until the client closes
        $items++;
        $units += $request->quantity;
    }
    return new RestockSummary(items: $items, units: $units);
}
```

تأخذ الدالة ثنائية الاتجاه (`stream` على الطرفين) `(ServerStream $stream,
Context $ctx)`، وتقرأ بـ `foreach` أو `recv()` وتجيب بـ `send()` أولًا بأول. تجد في [gRPC](../grpc.md) جانب العميل المولّد لكل منها.

## ما بنيته، وإلى أين تذهب بعد ذلك

خدمة gRPC من ملف `.proto`، مع فحوص السلامة والانعكاس، ودالة تعمل بالتدفق، وعميل PHP، وواجهة HTTP تحوّل حالات gRPC إلى حالات HTTP.

- TLS لمنفذ gRPC: [HTTPS و HTTP/2](../https.md#grpc).
- مقاييس كل استدعاء وتتبّعه: [راقبه](observe.md).
- التفاصيل: [gRPC](../grpc.md)، و [Middleware](../middleware.md)،
  و [Context والمهل](../context.md).
