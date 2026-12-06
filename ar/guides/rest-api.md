# واجهة REST على PostgreSQL

ستبني واجهة صغيرة للمفضّلات، `/links`، على PostgreSQL: إنشاء وسرد وقراءة وحذف، مع مجمّع اتصالات وفحص للمدخلات ومعاملة ومهلة لكل استعلام. وستعرف في أثناء ذلك لماذا يحتاج كل Fiber إلى اتصال خاص به، وكم اتصالًا يفتحه الخادم.

**ما تحتاج إليه:** Cairo (يثبّته [أول تطبيق لك](first-app.md)) وخادم PostgreSQL يمكنك الوصول إليه. لتشغيل واحد في Docker:

```sh
docker run -d --name links-db -p 5432:5432 \
  -e POSTGRES_USER=app -e POSTGRES_PASSWORD=secret -e POSTGRES_DB=app postgres:16
```

تقرأ الشيفرة بيانات الاتصال من متغيّرات البيئة، ولا تقرؤها أبدًا من ملف تضيفه إلى المستودع:

```sh
export DB_DSN='pgsql:host=127.0.0.1;port=5432;dbname=app' DB_USER=app DB_PASSWORD=secret
```

يعمل MySQL و MariaDB بالطريقة نفسها مع DSN يبدأ بـ `mysql:`؛ راجع [MySQL و MariaDB](../mysql.md) لمعرفة الإعداد الوحيد الذي يستحق التغيير هناك.

## 1. الجدول

الترحيل سكربت PHP، والملف التنفيذي لـ Cairo هو أيضًا سطر أوامر PHP، لذلك يعمل بالأمر `cairo php`:

```php
<?php // migrate.php
$pdo = new PDO(getenv('DB_DSN'), getenv('DB_USER'), getenv('DB_PASSWORD'));
$pdo->exec(<<<'SQL'
    CREATE TABLE IF NOT EXISTS links (
        id         bigserial PRIMARY KEY,
        url        text NOT NULL UNIQUE,
        title      text NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now()
    )
    SQL);
echo "links is ready\n";
```

```sh
cairo php migrate.php
```

## 2. الاستعلامات في صنف مستقل

أبقِ SQL خارج المسارات. لكل استعلام عناصر نائبة: لا تصبح القيمة القادمة من الطلب جزءًا من نص SQL أبدًا.

```php
<?php // src/Links.php
final class Links
{
    public function __construct(private readonly Cairo\Pool $db)
    {
    }

    /** @return list<array{id: int, url: string, title: string, created_at: string}> */
    public function latest(int $limit, int $before): array
    {
        return $this->db->with(function (PDO $pdo) use ($limit, $before): array {
            $st = $pdo->prepare('SELECT id, url, title, created_at FROM links
                                 WHERE id < :before ORDER BY id DESC LIMIT :limit');
            $st->bindValue('before', $before, PDO::PARAM_INT);
            $st->bindValue('limit', $limit, PDO::PARAM_INT);
            $st->execute();
            return $st->fetchAll(PDO::FETCH_ASSOC);
        });
    }

    /** @return array{id: int, url: string, title: string, created_at: string}|null */
    public function find(int $id): ?array
    {
        return $this->db->with(function (PDO $pdo) use ($id): ?array {
            $st = $pdo->prepare('SELECT id, url, title, created_at FROM links WHERE id = ?');
            $st->execute([$id]);
            return $st->fetch(PDO::FETCH_ASSOC) ?: null;
        });
    }

    /** Adds a link, or returns null when the URL is there already. */
    public function add(string $url, string $title): ?int
    {
        return $this->db->with(function (PDO $pdo) use ($url, $title): ?int {
            $st = $pdo->prepare('INSERT INTO links (url, title) VALUES (?, ?)
                                 ON CONFLICT (url) DO NOTHING RETURNING id');
            $st->execute([$url, $title]);
            $id = $st->fetchColumn();
            return $id === false ? null : (int) $id;
        });
    }

    public function delete(int $id): bool
    {
        return $this->db->with(function (PDO $pdo) use ($id): bool {
            $st = $pdo->prepare('DELETE FROM links WHERE id = ?');
            $st->execute([$id]);
            return $st->rowCount() === 1;
        });
    }
}
```

تستعير `$this->db->with()` اتصالًا من المجمّع طوال تنفيذ دالة الاسترجاع ثم تُعيده بعدها. أما لماذا مجمّع وليس `PDO` واحد للتطبيق: ففي وضع Fiber يشغّل الخيط الواحد طلبات كثيرة في وقت واحد، ولا ينفّذ الاتصال الواحد إلا استعلامًا واحدًا في كل مرة. وإذا تشارك اثنان من Fibers كائن `PDO` واحدًا فسيقرأ كل منهما نتائج الآخر. يمنح `Cairo\Pool` كل Fiber اتصالًا خاصًا به، وعندما تكون كل الاتصالات قيد الاستخدام ينتظر أي Fiber يطلب اتصالًا بعدها حتى يتحرر واحد، من دون أن يحجز الخيط.

## 3. المسارات

```php
<?php // server.php
declare(strict_types=1);

use Cairo\App;
use Cairo\Http\{Request, Response};
use Cairo\Middleware;
use Cairo\Pool;
use Cairo\PoolTimeout;

require __DIR__ . '/src/Links.php';

$app = new App();

// server.php runs on every PHP thread, so each thread builds its own pool.
$db = new Pool(
    fn () => new PDO(getenv('DB_DSN'), getenv('DB_USER'), getenv('DB_PASSWORD'), [
        PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
    ]),
    max: 10,               // connections per PHP thread
    acquireTimeout: 2.0,   // seconds to wait for a free one
    maxIdleTime: 300,
);
$links = new Links($db);

$http = $app->http(':8080');
$http->use(Middleware::requestId())
     ->use(Middleware::timeout(5));

$http->get('/links', function (Request $req) use ($links): Response {
    $limit = min(100, max(1, (int) ($req->query('limit') ?? 20)));
    $before = (int) ($req->query('before') ?? PHP_INT_MAX);
    return Response::json($links->latest($limit, $before));
});

$http->get('/links/{id}', function (Request $req) use ($links): Response {
    $link = $links->find((int) $req->param('id'));
    return $link === null ? Response::json(['error' => 'no such link'], 404) : Response::json($link);
});

$http->post('/links', function (Request $req) use ($links): Response {
    try {
        $input = $req->json();
    } catch (JsonException) {
        return Response::json(['error' => 'the body is not JSON'], 400);
    }
    $url = (string) ($input['url'] ?? '');
    $title = trim((string) ($input['title'] ?? ''));
    if (!in_array(parse_url($url, PHP_URL_SCHEME), ['http', 'https'], true) || strlen($url) > 2048) {
        return Response::json(['error' => 'url: an http or https URL'], 422);
    }
    if ($title === '' || strlen($title) > 200) {
        return Response::json(['error' => 'title: 1 to 200 characters'], 422);
    }
    $id = $links->add($url, $title);
    return $id === null
        ? Response::json(['error' => 'that URL is saved already'], 409)
        : Response::json($links->find($id), 201);
});

$http->delete('/links/{id}', fn (Request $req): Response =>
    $links->delete((int) $req->param('id')) ? new Response(204) : Response::json(['error' => 'no such link'], 404));

return $app;
```

```sh
cairo serve server.php
```

```sh
curl -i localhost:8080/links -d '{"url":"https://php.net","title":"PHP"}'          # 201
curl -i localhost:8080/links -d '{"url":"https://php.net","title":"again"}'        # 409
curl -i localhost:8080/links -d '{"url":"javascript:alert(1)","title":"x"}'        # 422
curl localhost:8080/links
curl -i -X DELETE localhost:8080/links/1                                           # 204
```

تُقسَّم القائمة إلى صفحات بـ `?before=`: يرسل العميل آخر `id` لديه ويتلقى الصفحة التالية، وتبقى سريعة مهما طال الجدول.

## 4. عندما يفرغ المجمّع

مجمّع من 10 اتصالات لكل خيط، على جهاز بـ 4 نوى، يعني ما يصل إلى 40 اتصالًا بـ PostgreSQL: **عدد الخيوط مضروبًا في `max`** هو ما تراه قاعدة بياناتك، ويجب أن يبقى دون `max_connections` في الخادم. وعندما تُستهلك الاتصالات العشرة في خيط ما، ينتظر الطلب الحادي عشر اتصالًا. ومع `acquireTimeout: 2.0` ينتظر ثانيتين على الأكثر ثم يتلقى `PoolTimeout`، وينبغي أن يكون الرد 503 (الخادم مشغول، أعد المحاولة) لا 500. غلّف المسارات مرة واحدة:

```php
<?php // src/busy.php
use Cairo\Http\Response;
use Cairo\PoolTimeout;

/** Turns a handler's PoolTimeout into a 503 that tells the client to retry. */
function busy(Closure $handler): Closure
{
    return function (...$args) use ($handler): Response {
        try {
            return $handler(...$args);
        } catch (PoolTimeout) {
            return new Response(503, ['Retry-After' => '1'], "busy, retry\n");
        }
    };
}
```

ضمّنه في `server.php` بجانب `src/Links.php`، وعرّف كل مسار يستخدم المجمّع من خلاله:

```php
require __DIR__ . '/src/busy.php';

$http->get('/links', busy(function (Request $req) use ($links): Response {
    // ... as before
}));
```


تُعيد `$db->stats()` القيم `open` و `idle` و `waiting` و `max` لصفحة حالة أو لسطر في السجل.

## 5. المهل تصل إلى قاعدة البيانات

لكل طلب خمس ثوانٍ (`Middleware::timeout(5)`). وإذا كان استعلام ما ما يزال يعمل عند المهلة، ينتهي انتظاره بـ `Cairo\Context\DeadlineExceeded`، ويتلقى العميل ردّ 504، ويغلق Cairo ذلك الاتصال، لأن PostgreSQL سيظل يرسل نتيجة الاستعلام الذي قُطع. ويفتح المجمّع اتصالًا جديدًا للطلب التالي.

يمكن أن تكون لجزء بطيء ميزانية زمنية خاصة به. بحث لا يجوز أن يستغرق أكثر من ثانية واحدة، وبعدها تعرض الصفحة ما لديها:

```php
use Cairo\Context;

$http->get('/search', function (Request $req, Context $ctx) use ($db): Response {
    $q = (string) $req->query('q');
    try {
        $rows = $ctx->withTimeout(1.0)->run(fn () => $db->with(function (PDO $pdo) use ($q): array {
            $st = $pdo->prepare("SELECT id, url, title FROM links WHERE title ILIKE '%' || ? || '%' LIMIT 20");
            $st->execute([$q]);
            return $st->fetchAll(PDO::FETCH_ASSOC);
        }));
    } catch (Context\DeadlineExceeded) {
        $rows = [];
    }
    return Response::json(['results' => $rows]);
});
```

يتلقى كل معالج الطلب و `Context` الخاص به؛ ومعظمها يتجاهل الوسيط الثاني. تجد الباقي في [Context والمهل](../context.md).

## 6. شاهد الانتظارات تتداخل

امنح الخادم خيطًا واحدًا واطلب من PostgreSQL أن ينام ثانية، خمسين مرة في وقت واحد:

```php
$http->get('/sleep', fn (): Response => Response::json($db->with(
    fn (PDO $pdo) => $pdo->query('SELECT pg_sleep(1)')->fetchColumn(),
)));
```

```sh
cairo serve server.php --threads 1
time (seq 10 | xargs -P 10 -I{} curl -s -o /dev/null localhost:8080/sleep)     # about 1 s
time (seq 20 | xargs -P 20 -I{} curl -s -o /dev/null localhost:8080/sleep)     # about 2 s
```

تستغرق عشرة طلبات ثانية واحدة: انتظار libpq لا يعلّق إلا Fiber الذي ينتظر فيه. وتستغرق عشرون طلبًا ثانيتين، لأن في المجمّع عشرة اتصالات: تنتظر العشرة الثانية حتى تُعيد العشرة الأولى اتصالاتها. فالمجمّع هو الذي يحدّ العمل، لا الخيط.

## ما بنيته وإلى أين تتجه بعد ذلك

واجهة JSON بمدخلات مُتحقَّق منها، و SQL ذي معاملات، ومجمّع لكل خيط يحدّ ما تراه قاعدة البيانات، وردّ 503 عندما يمتلئ، ومهل تصل إلى الاستعلامات.

- نفّذ عدة استعلامات من طلب واحد في وقت واحد: [استدعاء عدة خدمات في وقت واحد](parallel-calls.md).
- شغّلها في الإنتاج: [أطلقه](production.md).
- التفاصيل: [مجمّعات الاتصالات](../pools.md)، و[PostgreSQL](../postgresql.md)، و[MySQL و MariaDB](../mysql.md)، و[Context والمهل](../context.md).
