# تطبيق Symfony على Cairo

يعمل تطبيق Symfony على Cairo عبر متحكّمه الأمامي الخاص، بمكوّن Runtime في Symfony، كما يعمل على FrankenPHP: دون `server.php`، ومع بقاء `public/index.php` كما هو. ستشغّل تطبيق Symfony جديدًا، وترى طلباته تنتظر جنبًا إلى جنب على خيط واحد، وتحتفظ بجلسة، وتضيف ما لا يعطيه إلا `server.php`: المقاييس، وخادم gRPC بجواره، و Middleware.

**ما تحتاج إليه:** Cairo (يثبّته دليل [تطبيقك الأول](first-app.md)) و Composer. يشغّل الملف التنفيذي Composer أيضًا، فلا حاجة إلى PHP آخر.

## 1. تطبيق جديد

```sh
cairo php /usr/local/bin/composer create-project symfony/skeleton:"7.4.*" shop
cd shop
cairo php /usr/local/bin/composer require cairophp/symfony-runtime
```

(أو `composer` كالمعتاد، إن كان PHP مثبتًا. والمسار هو المكان الذي يوجد فيه Composer على جهازك.) بعد ذلك أخبر Runtime في Symfony أن يستخدم Runtime الخاص بـ Cairo، في `composer.json`:

```json
"extra": {
    "runtime": {
        "class": "Cairo\\Symfony\\Runtime"
    }
}
```

وأعد توليد المحمّل التلقائي، فهو المكان الذي يقرأ منه Symfony هذا الإعداد:

```sh
cairo php /usr/local/bin/composer dump-autoload
```

## 2. شغّله

```sh
cairo serve public/index.php
```

```
level=INFO msg="http server listening" addr=0.0.0.0:8080 routes=1 tls=false
```

يعرض العنوان `http://localhost:8080/` صفحة الترحيب في Symfony. ما الذي حدث: رأى `cairo serve` أن `public/index.php` يسلّم التطبيق إلى Runtime في Symfony، فأعلن Runtime الخاص بـ Cairo عن خادم HTTP للنواة (kernel)، وجعل `public/` جذر المستندات: يرسل Go الملفات الموجودة هناك، وتذهب كل المسارات الأخرى إلى النواة. يُقلع خيط PHP النواة مرة واحدة ويحتفظ بها، كما في وضع العامل في FrankenPHP، ويعيد Symfony ضبط الخدمات التي تحمل حالة الطلب (`kernel.reset`) قبل كل طلب. ويعمل Runtime في **وضع Fiber**: يشغّل الخيط عدة طلبات في وقت واحد، لكل منها نواة خاصة به، وعندما ينتظر أحدها قاعدة البيانات أو استدعاء HTTP تعمل الأخرى (الخطوة 4).

خارج `cairo serve` لا يتغير شيء: يستخدم `bin/console` واختباراتك و PHP-FPM Runtime الخاص بـ Symfony مع المتحكّم الأمامي نفسه.

أضف متحكّمًا لترى الرد:

```php
<?php // src/Controller/HelloController.php
namespace App\Controller;

use Symfony\Component\HttpFoundation\JsonResponse;
use Symfony\Component\Routing\Attribute\Route;

final class HelloController
{
    #[Route('/hello/{name}')]
    public function __invoke(string $name): JsonResponse
    {
        return new JsonResponse(['hello' => $name, 'pid' => getmypid()]);
    }
}
```

```sh
curl localhost:8080/hello/symfony
```

تحتاج تغييرات الشيفرة إلى خيوط جديدة، لأن النواة المُقلَعة تحتفظ بشيفرتها: شغّل الخادم مع `--watch` أثناء عملك، فتُستبدل الخيوط كلما تغيّر ملف تحت التطبيق.

## 3. الخيارات

يأخذ Runtime خياراته من `extra.runtime` في `composer.json`، أو من `APP_RUNTIME_OPTIONS` بصيغة JSON:

```sh
APP_RUNTIME_OPTIONS='{"listen":":8000","threads":16,"max_requests":10000}' cairo serve public/index.php
```

| الخيار | الافتراضي | |
|---|---|---|
| `listen` | `:8080` | عنوان خادم HTTP |
| `concurrency` | `fibers` | `fibers`، أو `isolated` لطلب واحد في كل مرة على الخيط |
| `in_flight` | `8` | وضع Fiber: الطلبات الجارية في الخيط في وقت واحد، ولكل منها نواة خاصة به |
| `timeout` | `30` | الثواني التي يجوز أن يستغرقها الطلب قبل أن يتوقف ويُجاب بـ 504 |
| `threads` | واحد لكل نواة في وحدة المعالجة المركزية (CPU) | خيوط PHP |
| `max_requests` | لا شيء | استبدال الخيط بخيط جديد بعد هذا العدد من الطلبات |

يشغّل الخادم `threads` مضروبًا في `in_flight` من الطلبات في وقت واحد، ويحتفظ بهذا العدد من النوى واتصالات قاعدة البيانات في حدّه الأقصى. الطلبات التي تنتظر كثيرًا (استعلام بطيء، أو استدعاء خدمة أخرى) تحتاج إلى قيمة أعلى لـ `in_flight`؛ أما الطلبات التي تتجاوزها فتنتظر مكانًا.

## 4. طلبات جنبًا إلى جنب

أعطِ التطبيق متحكّمًا ينتظر، كما يفعل استعلام بطيء أو استدعاء خدمة أخرى:

```php
<?php // src/Controller/SlowController.php
namespace App\Controller;

use Symfony\Component\HttpFoundation\JsonResponse;
use Symfony\Component\Routing\Attribute\Route;

final class SlowController
{
    #[Route('/slow')]
    public function __invoke(): JsonResponse
    {
        usleep(500_000);

        return new JsonResponse(['waited' => 0.5]);
    }
}
```

وشغّله على خيط واحد:

```sh
APP_RUNTIME_OPTIONS='{"threads":1}' cairo serve public/index.php
```

يستغرق ثمانية طلبات في وقت واحد 0.53 s على ذلك الخيط الواحد: ينتظر كل منها نصف ثانيته بينما تنتظر الطلبات الأخرى نصف ثانيتها. ويستغرق ستة عشر طلبًا 1.04 s، لأن `in_flight` يساوي 8 فتنتظر الطلبات الثمانية التالية مكانًا. ومع `"concurrency": "isolated"` وخيط واحد، يستغرق أربعة طلبات 2.02 s، واحدًا بعد الآخر.

لكل طلب جارٍ نواة خاصة به، فلا تحمل خدمات النواة طلبين أبدًا، وتكون اللغة التي يضبطها Symfony للطلب (`Request::setLocale()`) خاصة بذلك الطلب. أما ما يحتفظ به الطلب في خاصية ثابتة أو في متغيّر عام فهو ملك الخيط: يتضمن دليل [أي وضع يحتاجه تطبيقي؟](choose-a-mode.md) الفحوص اللازمة.

### الجلسات

لدى PHP جلسة واحدة لكل خيط، ولا تستطيع الطلبات الجارية جنبًا إلى جنب تقاسمها. تأتي الحزمة بحزمة تجميعية (bundle) هي `Cairo\Symfony\CairoSymfonyBundle`، تمنح كل طلب جلسة خاصة به: خدمة الجلسة في Symfony كما هي، مع ملف تعريف الارتباط ومدة الحياة ومعالج الحفظ من `framework.session`. سجّلها Symfony Flex في `config/bundles.php` عندما ثبّتّ الحزمة، فتعمل جلسات الهيكل الأساسي (skeleton) كما هي:

```php
<?php // src/Controller/VisitsController.php
namespace App\Controller;

use Symfony\Component\HttpFoundation\JsonResponse;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\Routing\Attribute\Route;

final class VisitsController
{
    #[Route('/visits')]
    public function __invoke(Request $request): JsonResponse
    {
        $session = $request->getSession();
        $session->set('visits', $session->get('visits', 0) + 1);

        return new JsonResponse(['visits' => $session->get('visits')]);
    }
}
```

```sh
curl -c jar -b jar localhost:8080/visits    # {"visits":1}
curl -c jar -b jar localhost:8080/visits    # {"visits":2}
```

يختلف أمران عن جلسات PHP نفسها. فالمعرّف الذي لا يعرفه المخزن لا يُؤخذ أبدًا من ملف تعريف الارتباط. وتُخزَّن الجلسة بـ `serialize()` لا بصيغة الجلسات في PHP، فالجلسات التي كتبها التطبيق تحت PHP-FPM تبدأ هنا فارغة: نقل التطبيق يُخرج زواره من الجلسة مرة واحدة.

التطبيق الذي لديه جلسات ولا تتوفر له الحزمة التجميعية (لا Flex، ولا سطر في `config/bundles.php`) يُخدَم في الوضع المعزول، ويذكر السجل ذلك.

### الوضع المعزول

```sh
APP_RUNTIME_OPTIONS='{"concurrency":"isolated","threads":16}' cairo serve public/index.php
```

يخدم الخيط عندئذ طلبًا واحدًا في كل مرة، كما يفعل عامل FrankenPHP أو RoadRunner، ويكون `threads` هو عدد الطلبات التي تعمل في وقت واحد. وهو لتطبيق شيفرته غير آمنة حين تعمل الطلبات جنبًا إلى جنب (حالة الطلب في خصائص ثابتة، أو مكتبة تحتفظ بها هناك)؛ والجلسات فيه هي جلسات PHP نفسها.

## 5. عندما تحتاج إلى المزيد: ملف server.php

يغطي Runtime الحالة الشائعة. وللمقاييس وفحوص السلامة، أو خادم gRPC بجوار التطبيق، أو Middleware، أو ذاكرة تخزين مؤقت للردود على بعض المسارات، اكتب `server.php` يخدم النواة بنفسه:

```php
<?php // server.php
use App\Kernel;
use Cairo\{App, Middleware};
use Symfony\Component\Dotenv\Dotenv;

require __DIR__ . '/vendor/autoload.php';
(new Dotenv())->bootEnv(__DIR__ . '/.env');

$kernel = new Kernel($_SERVER['APP_ENV'], (bool) $_SERVER['APP_DEBUG']);

$app = (new App())->concurrency('isolated');

$http = $app->http(':8080');
$http->use(Middleware::requestId())->use(Middleware::timeout(30));
$http->publicDir(__DIR__ . '/public');
$http->fallback($kernel);                   // every other path goes to Symfony

$app->http('127.0.0.1:9100')->metrics()->health();   // for the monitoring only

return $app;
```

```sh
cairo serve server.php
```

تأخذ `fallback()` النواة كما هي: يبني Cairo طلب HttpFoundation، ويشغّل النواة، ويرسل الرد (والردود المتدفقة كما تُكتب)، ثم يستدعي `terminate()`.

## إلى أين تذهب بعد ذلك

- ضعه في حاوية: [Docker](../docker.md)؛ وأمام حركة مرور حقيقية:
  [أطلقه](production.md).
- التفاصيل: [أطر العمل](../frameworks.md)،
  و [الوضع المعزول](../isolated-mode.md)،
  و [cairophp/symfony-runtime](https://github.com/cairophp/symfony-runtime).
