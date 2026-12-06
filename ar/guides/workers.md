# الأوامر وعمّال الطوابير

الملف التنفيذي لـ Cairo هو أيضًا سطر أوامر PHP: ينفّذ `cairo php` السكربتات وعمليات الترحيل و `artisan` و `bin/console` و Composer باستخدام PHP المدمج فيه. ستشغّل بضعة أوامر، ثم تكتب عامل طابور على PostgreSQL ينجز أربع مهام في وقت واحد ضمن عملية واحدة، ويتوقف بشكل سليم عندما يُطلب منه ذلك.

**ما تحتاج إليه:** Cairo (يثبّته [أول تطبيق لك](first-app.md)) وقاعدة بيانات PostgreSQL المستخدمة في [واجهة REST على PostgreSQL](rest-api.md)، مع `DB_DSN` و `DB_USER` و `DB_PASSWORD` نفسها في البيئة.

## 1. الملف التنفيذي بصفة `php`

```sh
cairo php -v
cairo php -r 'echo PHP_VERSION, "\n";'
cairo php -d memory_limit=512M script.php
cairo php artisan migrate --force          # a Laravel app
cairo php bin/console cache:clear          # a Symfony app
cairo php composer.phar install --no-dev   # Composer, from its phar
```

يعمل السكربت كما يعمل تحت `php`: قيمة `PHP_SAPI` هي `cli`، و `$argv` موجود، ورمز الخروج هو رمز السكربت. وعلى جهاز أو صورة لا يحتويان PHP آخر، اجعل الاسم `php` يشير إلى الملف التنفيذي، فتجده الأدوات التي تستدعي `php`:

```sh
ln -s /usr/local/bin/cairo /usr/local/bin/php
php artisan queue:work
```

تفعل الصورة الرسمية ذلك مسبقًا.

## 2. طابور في جدول

```php
<?php // queue.php
/** Creates the jobs table, then queues $argv[1] jobs (10 by default). */
$pdo = new PDO(getenv('DB_DSN'), getenv('DB_USER'), getenv('DB_PASSWORD'));
$pdo->exec(<<<'SQL'
    CREATE TABLE IF NOT EXISTS jobs (
        id          bigserial PRIMARY KEY,
        payload     jsonb NOT NULL,
        status      text NOT NULL DEFAULT 'queued',
        finished_at timestamptz
    )
    SQL);
$add = $pdo->prepare('INSERT INTO jobs (payload) VALUES (?)');
$count = (int) ($argv[1] ?? 10);
for ($i = 1; $i <= $count; $i++) {
    $add->execute([json_encode(['email' => "user$i@example.com"])]);
}
echo "queued $count jobs\n";
```

```sh
cairo php queue.php 20
```

## 3. عامل ينفّذ أربع مهام في وقت واحد

كل مهمة هنا «ترسل بريدًا إلكترونيًا»، أي نصف ثانية من انتظار خادم آخر. مهمة واحدة في كل مرة تعني عشر ثوانٍ لعشرين مهمة. أما مع `Cairo\async()` فتشغّل عملية واحدة أربع حلقات تأخذ كل منها مهمة، وتتداخل فترات انتظارها:

```php
<?php // worker.php
use Cairo\Channel;
use function Cairo\{all, async, await};

const LOOPS = 4;

/** Takes the next queued job, or null. SKIP LOCKED lets many loops and workers share the table. */
function claim(PDO $pdo): ?array
{
    $row = $pdo->query(<<<'SQL'
        UPDATE jobs SET status = 'running'
        WHERE id = (SELECT id FROM jobs WHERE status = 'queued' ORDER BY id
                    FOR UPDATE SKIP LOCKED LIMIT 1)
        RETURNING id, payload
        SQL)->fetch(PDO::FETCH_ASSOC);
    return $row === false ? null : ['id' => $row['id'], 'payload' => json_decode($row['payload'], true)];
}

function sendEmail(array $payload): void
{
    usleep(500_000);                 // stands in for the mail server's answer
}

// SIGTERM (docker stop, systemd, Kubernetes) and Ctrl-C ask the worker to stop.
pcntl_async_signals(true);           // handle signals as they come, as PHP needs to be told
$stop = new Channel(1);
pcntl_signal(SIGTERM, static fn () => $stop->trySend(true));
pcntl_signal(SIGINT, static fn () => $stop->trySend(true));

$running = true;
$loops = [];
for ($n = 1; $n <= LOOPS; $n++) {
    $loops[] = async(function () use (&$running, $n): void {
        $pdo = new PDO(getenv('DB_DSN'), getenv('DB_USER'), getenv('DB_PASSWORD'));   // a connection per loop
        while ($running) {
            $job = claim($pdo);
            if ($job === null) {
                Cairo\sleep(1);      // nothing queued: look again in a second
                continue;
            }
            sendEmail($job['payload']);
            $pdo->prepare("UPDATE jobs SET status = 'done', finished_at = now() WHERE id = ?")
                ->execute([$job['id']]);
            echo "loop $n: job {$job['id']} done\n";
        }
    });
}

$stop->recv();                       // waits here until a signal arrives
echo "stopping after the jobs in hand\n";
$running = false;
await(all($loops));
echo "stopped\n";
```

```sh
cairo php queue.php 20
time cairo php worker.php            # press Ctrl-C once the queue is empty
```

```
loop 1: job 1 done
loop 2: job 2 done
loop 3: job 3 done
loop 4: job 4 done
...
loop 4: job 20 done
^Cstopping after the jobs in hand
stopped
```

تنتهي المهام العشرون في نحو ثانيتين ونصف، أي خمس دورات من أربع مهام. وما يجعل ذلك ممكنًا:

- **اتصال واحد لكل حلقة.** ينفّذ اتصال PDO استعلامًا واحدًا في كل مرة، لذلك تفتح كل حلقة اتصالها الخاص، كما يفعل كل طلب من مجمّع في الخادم.
- **الانتظار يعلّق حلقة واحدة.** تعلّق `usleep()` والاستعلامات و `Cairo\sleep()` Fiber الذي يستدعيها؛ وتعمل الحلقات الأخرى في أثناء ذلك. وينطبق الأمر نفسه على curl والمقابس وتدفقات PHP، فتتصرف `sendEmail()` حقيقية تستخدم عميل SMTP أو HTTP بالطريقة نفسها.
- **معالج الإشارة يرسل إلى قناة فقط.** لا يجوز لمعالج أن ينتظر في سكربت فيه عدة Fibers، لذلك يسلّم الإشارة بـ `trySend()` التي لا تنتظر أبدًا، ويتولى السكربت الرئيسي الإيقاف: تُنهي الحلقات المهمة التي بين يديها ثم تنتهي.
- **`FOR UPDATE SKIP LOCKED`** تتيح للحلقات، ولعدة عمليات عاملة، أن تأخذ المهام من جدول واحد من دون أن تأخذ مهمة بعينها مرتين.

`LOOPS` هو عنصر التحكم: حلقات أكثر للمهام التي تنتظر في معظم وقتها، وأقل للمهام التي تحسب في معظم وقتها، حيث تؤدي عملية واحدة لكل نواة أداءً أفضل.

## 4. تشغيله فعليًا

العامل عملية طويلة العمر؛ دع المُشرف لديك يبدأها ويعيد تشغيلها، وأوقفها بـ `SIGTERM`:

```ini
# /etc/systemd/system/mail-worker.service
[Service]
ExecStart=/usr/local/bin/cairo php /srv/app/worker.php
EnvironmentFile=/srv/app/worker.env
Restart=always
KillSignal=SIGTERM
TimeoutStopSec=30
```

في Docker تشغّل الصورة الرسمية `php` بصفتها `cairo php`، فيكون العامل هو الصورة نفسها المستخدمة للخادم لكن بأمر آخر:

```sh
docker run -d --env-file worker.env my-app php worker.php
```

لا تحتاج عمّال أطر العمل إلى شيء من هذا الدليل: يعمل `cairo php artisan
queue:work` و `cairo php bin/console messenger:consume`، وينهيان المهمة التي بين يديهما عند `SIGTERM` ثم ينتهيان، كما يفعلان تحت PHP.

## إلى أين تتجه بعد ذلك

- التفاصيل: [سطر أوامر PHP](../cli.md) (الخيارات والإشارات والبرامج التي لها حلقة أحداث خاصة بها و `CAIRO_PHP_CLI`)، و[واجهة التزامن](../concurrency.md).
- عمّال Laravel في الصورة: [Docker](../docker.md#laravel-in-the-image).
