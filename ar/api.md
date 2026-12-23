# واجهة PHP البرمجية

كل صنف ودالة في واجهة Cairo البرمجية لـ PHP في الإصدار v0.18.0، مع السطر الأول
من توثيقه. والنص نفسه موجود في بيئة التطوير لديك متى ثُبّتت
[حزمة stubs](ide.md) (`composer require --dev cairophp/stubs`)،
مع الأمثلة والاستثناءات التي يرميها كل منها. وتُظهر صفحات هذا
المرجع هذه الدوال وهي تعمل.

هذه الصفحة مولَّدة من حزمة stubs: `python3 site/api.py cairo.php v0.18.0 > api.md`.

## Cairo

الدوال:

- `function select(array $cases, ?float $timeout = null): array`  
  ينتظر عدة عمليات على القنوات، وينفّذ أول عملية يمكن أن تمضي، كما تفعل select في Go. كل حالة هي Channel (استقبال) أو [Channel, value] (إرسال)؛ والمفاتيح تسمّي الحالات. يعيد [key, value, ok]: القيمة المستلَمة (null في حالة الإرسال)، وتكون ok قيمتها false عندما يجد الاستقبال القناة مغلقة (بما في ذلك قناة done() الخاصة بـ Context). وعندما تكون عدة حالات جاهزة تُختار واحدة منها عشوائيًا.
- `function async(callable $fn): Task`  
  يشغّل $fn بالتزامن في Fiber خاص به، ضمن Context الحالي. يعمل حتى أول تعليق له، ثم تعود async(). وحيث لا يعمل مجدول (مثل مهمة offload() أو دالة إيقاف في سكربت)، يعمل $fn حتى نهايته قبل أن تعود async().
- `function await(Task $task): mixed`  
  ينتظر مهمة؛ ويعيد رمي استثنائها.
- `function all(array $tasks): Task`  
  مهمة تنتهي عندما تنتهي جميع $tasks، وتكون نتائجها بالترتيب نفسه (مع الاحتفاظ بالمفاتيح).
- `function sleep(float $seconds): void`  
  ينام دون أن يحجب الخيط: يتعلّق Fiber، ويشغّل الخيط Fibers أخرى إلى أن ينقضي الوقت. ويرمي Context\DeadlineExceeded أو Context\Canceled إذا انتهى Context الطلب أولًا.
- `function keepTurn(): void`  
  يُبقي دور Fiber المستدعي حتى ينتظر في المرة التالية: فلا تنتهي حصّته الزمنية قبل (App::timeSlice())، فلا يعمل أي طلب آخر من الخيط بين هذه النقطة وذلك الانتظار. وهذا للعبارات القليلة التي تقرأ شيئًا تشترك فيه طلبات الخيط ثم تكتب فيه (متغير ثابت، أو كائن يبقى بعد انتهاء الطلب)، وتعتمد على أن تعمل معًا.
- `function offload(OffloadTask|string|array $fn, mixed ...$args): mixed`  
  ينفّذ الأعمال كثيفة الحساب على مجمّع خيوط التفريغ، فيواصل خيط الطلب هذا خدمة Fibers أخرى. ويتعلّق Fiber المستدعي إلى أن ينتهي العمل.

### Cairo\App

`class App`

- `maxInFlight(int $n): static`  
  الضغط العكسي (Backpressure): حدّ أقصاه $n من الطلبات قيد التنفيذ لكل خيط طلبات (القيمة 0، وهي الافتراضية، تعني بلا حدّ). وتنتظر الطلبات الزائدة في Go، وهذا يكلّف goroutine لا ذاكرة PHP، إلى أن ينتهي أحدها أو ينتهي Context الخاص به. استخدمها عندما يستهلك كل طلب قدرًا كبيرًا من الذاكرة.
- `newestFirstAfter(float $seconds): static`  
  الحمل الزائد: أيّ طلب يُنفَّذ بعد غيره حين ينتظر عدد من الطلبات أكثر مما يستطيع الخادم تشغيله. تنتظر الطلبات خيط PHP في الوضع المعزول والوضع الكلاسيكي، وتنتظر مكانًا ضمن maxInFlight() في وضع Fiber، فيُنفَّذ أطولها انتظارًا أولًا. فإذا انتظر ذلك الطلب $seconds (0.1 افتراضيًا)، يُنفَّذ الأحدث بدلًا منه، إلى أن يصبح الأقدم أحدث من ذلك مجددًا: ففي ظل الحمل الزائد يكون الأقدم هو الأقرب إلى المهلة الزمنية الخاصة بعميله، والخادم الذي يخدمها بالترتيب لا يجيب أحدًا في وقته. والقيمة 0 تُبقي ترتيب الوصول.
- `maxQueueWait(float $seconds): static`  
  الحمل الزائد: لا يُنفَّذ الطلب الذي انتظر $seconds للحصول على خيط PHP (في الوضع المعزول والوضع الكلاسيكي) أو على مكان ضمن maxInFlight(). فيتلقى عميله الرد 503 مع Retry-After، أو استدعاء gRPC بالحالة UNAVAILABLE، في تلك اللحظة. والقيمة 0، وهي الافتراضية، تترك الطلب ينتظر حتى تنقضي مهلته، أو حتى يغادر عميله.
- `maxRequests(int $n): static`  
  تستبدل خيط الطلبات بخيط جديد بعد أن يخدم $n من الطلبات (القيمة 0، وهي الافتراضية، تعني أبدًا). وينهي الخيط القديم الطلبات التي يحملها أولًا، فلا يفشل أي منها. استخدمها للحدّ من التسرّبات البطيئة.
- `maxMemory(int|string $limit): static`  
  تستبدل خيط الطلبات بخيط جديد متى بلغ، بعد أحد الطلبات، استخدامه لذاكرة PHP (memory_get_usage()) قيمةً تساوي $limit أو تزيد عليها: بالبايت، أو بنص مثل '256M' (القيمة 0، وهي الافتراضية، تعني أبدًا).
- `timeSlice(float $seconds): static`  
  الشرائح الزمنية، في وضع Fiber: الطلب الذي تحسب شيفرته لمدة $seconds دون أن ينتظر (القيمة الافتراضية 0.005، والحد الأدنى 0.001؛ ولا يُحتسب الخيط الذي ينتظر دوره في المعالج أو يبقى داخل استدعاء واحد على أنه يحسب) يفسح المجال لطلبات الخيط الأخرى، ويستأنف بعد أن تأخذ دورها، وذلك بعد $seconds على الأكثر. ومن تلك اللحظة، وحتى ينتظر الطلب، تصبح شرائحه ربع $seconds (والحد الأدنى 0.001): فقد أثبت أنه يحسب. ومن دون هذه الشرائح، يُبقي الطلب الذي يحسب لمدة ثانية كل طلب يشترك معه في الخيط منتظرًا تلك الثانية. ولا يُخبَر الكود بذلك: يستمر من حيث توقف، كما يحدث بعد الانتظار. ولا يفسح الطلب المجال إلا حيث لا يجري غير شيفرة PHP الخاصة به، فلا يكون ذلك داخل مقارنة usort()، أو أثناء عمل autoloader، أو __get()، أو ملف يعمل عليه include_once، ولا داخل استدعاء طويل واحد لدالة C، ولا أثناء معالج أخطاء ضبطه الطلب منذ انتظاره الأخير ما زال قائمًا؛ وتنتهي الشريحة التي تجاوزت حدّها داخل __get() أو داخل استدعاء آخر أجرته PHP من تلقاء نفسها بعد عودته (من PHP 8.4). أما الشيفرة التي تقرأ ما تشترك فيه طلبات الخيط ثم تكتبه، وتعتمد على ألا يعمل طلب آخر بينهما، فتحتفظ بدورها عبر Cairo\keepTurn(). والقيمة 0 تعطّلها: فيحتفظ الطلب بخيطه حتى ينتظر أو ينتهي. ويتجاوز `cairo serve --time-slice` هذا الإعداد.
- `recycleLimits(): array`
- `http(?string $listen = null): Http\Server`  
  خادم HTTP على $listen (":8080"، "127.0.0.1:8080"). ويُعاد الخادم الذي يعلنه cairo.yml على $listen، أو أوّل خادم فيه إن لم يُعطَ $listen، كما أعدّه الملف، ليضيف server.php مساراته إليه.
- `grpc(?string $listen = null): Grpc\Server`  
  خادم gRPC على $listen (":50051"). ويُعاد الخادم الذي يعلنه cairo.yml على $listen، أو أوّل خادم فيه إن لم يُعطَ $listen، كما أعدّه الملف، ليضيف server.php خدماته إليه.
- `configured(string $setter): bool`  
  هل يضبط cairo.yml ما يضبطه $setter، أو على App، بالنسبة إلى 'http' و 'grpc'، هل يعلن خادمًا من هذا النوع (وهو ما تعيده http() و grpc() دون عنوان): وذلك لمشغّل إطار العمل، الذي يترك الأمر عندئذٍ للملف.
- `__construct()`  
  يبدأ App مما يضبطه cairo.yml، متى كان للخادم ملف كهذا.
- `threads(int|string $threads): static`  
  عدد خيوط PHP: 'auto' أو رقم. و'auto'، وهي الافتراضية، تعني خيطًا لكل وحدة معالجة تستطيع العملية استخدامها: معالجات الجهاز، أو في حاوية لها حدّ للمعالجات فهذا الحدّ مقرّبًا إلى الأعلى (2 على الأقل). ويُقلع كل خيط التطبيق، لذا اذكر رقمًا حيث تكون الذاكرة هي العائق.
- `offloadThreads(int|string $threads): static`  
  عدد خيوط PHP لمهام Cairo\offload(): 'auto' (خيط لكل وحدة معالجة تستطيع العملية استخدامها، كما تحسبها threads()) أو رقم. ومع 'auto'، وهي الافتراضية، لا يشغّل خيط التفريغ server.php إلا عند وصول أول مهمة له، فالتطبيق الذي لا يستدعي offload() لا يُقلع عليها. أما إذا سمّيت رقمًا فتُقلع عند بدء الخادم، كما تفعل خيوط الطلبات.
- `concurrency(string $mode): static`  
  'fibers' (الافتراضي): يشغّل كل خيط PHP طلبات كثيرة في وقت واحد. 'isolated': يشغّل كل خيط طلبًا واحدًا في كل مرة، للتطبيقات التي تحتفظ بحالة الطلب في المتغيرات العامة أو الكائنات المفردة (singletons). وتحصل الطلبات المعزولة أيضًا على $_GET و $_POST و $_COOKIE و $_SERVER و $_REQUEST، ويجوز لها أن تطبع مخرجاتها بـ echo وأن تستدعي header() بدلًا من إعادة Response. 'classic': معزول، ولكل طلب فيه أيضًا طلب PHP خاص به، كما في PHP-FPM: فما يعرّفه الطلب (الدوال والأصناف والثوابت والمتغيرات العامة والملفات المضمَّنة) يزول قبل الطلب التالي. وهو للتطبيقات التي هي مجموعة من السكربتات، مثل WordPress (انظر Http\Server::scripts()).
- `serve(): void`  
  يعلن خوادم هذا التطبيق، ويخدمها على خيط PHP هذا، ويعود عندما يُؤمَر الخيط بالتوقف. وهو لمشغّل إطار العمل، ويُستدعى من الملف الذي يشغّله cairo serve، وذلك الملف لا يعيد App أبدًا (cairophp/symfony-runtime: تنهي وحدة التحكم الأمامية في Symfony السكربت بـ exit(0) بعد أن يعود المشغّل). أما server.php الذي يعيد App الخاص به فلا يستدعيها.
- `detectBlocking(float $seconds = 0.1): static`  
  أداة مساعدة للتطوير: تسجّل مع مكدسها أي طلب يُبقي خيط PHP مشغولًا أكثر من $seconds دون أن ينتظر Cairo (حلقة على المعالج، أو استدعاء يحجب لا يعترضه Cairo)، لأن كل طلب آخر على ذلك الخيط ينتظر في أثناء ذلك. والقيمة 0 (الافتراضية) تعطّلها. ولا يُبلَّغ عن الوضع المعزول، حيث يُتوقَّع الحجب.
- `detectLeaks(bool $on = true, array $ignore = []): static`  
  أداة مساعدة للتطوير: تسجّل الخصائص الثابتة التي تحمل حالة طلب دون أن تكون محلية للطلب (انظر Cairo\RequestLocal)، حتى لا يقرأ طلب قيمة طلب آخر.
- `slowRequests(float $seconds = 1.0): static`  
  تسجّل كل طلب يستغرق أكثر من $seconds، مع بيان أين ذهب وقته، ويُقاس في Go دون أي شيفرة في التطبيق.
- `heavyRoutes(float $seconds = 0.05): static`  
  تسجّل تحذيرًا لكل مسار يشغّل PHP مدة أطول من $seconds دون أن يتنازل عن التنفيذ (حلقة على المعالج، أو json_encode كبيرة، أو معالجة صور)، لأن كل طلب آخر على خيطه ينتظر في أثناء ذلك.
- `tracing(?string $service = null, ?string $endpoint = null, ?float $sample = null): static`  
  تتتبّع كل طلب واستدعاء gRPC بـ OpenTelemetry وترسل spans إلى مجمِّع (collector) عبر OTLP فوق HTTP. والطلب الذي يصل ومعه ترويسة W3C traceparent يواصل ذلك التتبّع. ويحصل PHP على span الطلب في صورة $ctx->value('traceparent') في معالجه، وفي صورة ترويسة traceparent لطلب HTTP، ليمرّره في استدعاءاته أو يواصل به بواسطة OpenTelemetry SDK الخاص به؛ أما الاستدعاءات عبر Cairo\Grpc\Client فتحمله من تلقاء نفسها.
- `resetAfterRequest(object|callable ...$things): static`  
  أشياء تُعاد تهيئتها بعد كل طلب في الوضع المعزول: كائنات لها الدالة reset() (Cairo\Resettable، و ResetInterface في Symfony) أو دوال قابلة للاستدعاء. استخدمها للخدمات التي تحتفظ بحالة لكل طلب.
- `hooks(int $flags): static`  
  الدوال البرمجية في PHP التي تحجب، والتي تعلّق Fiber بدلًا من أن تحجب الخيط: Hook::ALL (الافتراضي)، أو Hook::NONE، أو أعلام Hook::*.
- `nonBlocking(array $extensions, bool $concurrent = false, int $max = 0, bool $perConnection = false): static`  
  تجعل انتظارات مزيد من الامتدادات تعلّق Fiber بدلًا من أن تحجب الخيط: استدعاءات poll() و select() و recv() و read() و connect() و waitpid() فيها، وأقفال الملفات وعمليات المزامنة. والمدخل هو اسم امتداد ("memcached")، أو إحدى دوالّه ("sockets:socket_read" و "redis:Redis::get")، أو مُشغّل PDO ("pdo:sqlite").
- `blocking(array $extensions): static`  
  تترك انتظارات هذه الامتدادات تحجب الخيط، كما تفعل انتظارات PHP نفسها: كل مدخل (يُسمّى كما في nonBlocking()) لا يكون في أي قائمة، لا قائمة الامتدادات المحمّلة ولا قائمة Cairo الخاصة ولا قائمة nonBlocking(). وذلك لمكتبة تسيء التصرف عندما تعلّق انتظاراتها Fiber. وتعطّل Hook::LOADED قائمة الامتدادات المحمّلة كلها: hooks(Hook::ALL & ~Hook::LOADED).
- `handle(string $name, callable $handler): static`  
  يعلن معالجًا تستدعيه شيفرة Go في التطبيق بالاسم، بـ cairo.Call(ctx, 'orders.paid', $in, &$out): وهو مستهلك طابور أو مؤقّت تشغّله Go (cairo.OnStart)، وعمله عمل PHP.

### Cairo\Resettable

`interface Resettable`: خدمة تحتفظ بحالة لكل طلب؛ انظر App::resetAfterRequest().

- `reset(): void`

### Cairo\Context

`class Context`: ما يعمل تحته Fiber الحالي: مهلة وإلغاء وقيم، كما يفعل context.Context في Go مع goroutine.

- `static current(): self`  
  Context الشيفرة الجارية: Context الطلب أو مهمة async() الخاصة بها، أو الذي جعله run() الحالي.
- `static set(string $key, mixed $value): void`  
  يخزّن قيمة لـ Fiber الحالي ولمهام async() التي يبدؤها.
- `static get(string $key, mixed $default = null): mixed`  
  قيمة $key في هذا Fiber أو في أصوله، أو $default.
- `static has(string $key): bool`
- `static getOrSet(string $key, callable $make): mixed`  
  قيمة $key؛ وعندما لا توجد قيمة يخزّن $make() ويعيدها.
- `static defer(callable $fn): void`  
  يشغّل $fn عندما ينتهي Fiber الحالي (آخر دالة مؤجَّلة تعمل أولًا). وفي الطلب يكون ذلك بعد إرسال رده. وتحت Context الخاص بـ run() كذلك: فالذي ينتهي هو Fiber، لا ذلك Context.
- `deadline(): ?\DateTimeImmutable`
- `remaining(): float`  
  الثواني المتبقية قبل المهلة، أو INF عندما لا توجد مهلة.
- `err(): ?Context\ContextException`  
  سبب انتهاء Context (هو أو Context اشتُقّ منه)، أو null ما دام حيًّا.
- `value(string $key, mixed $default = null): mixed`  
  قيمة ألحقها Middleware في Go بالطلب، مثل 'request_id' من Middleware::requestId(). أما القيم التي تخزّنها شيفرة PHP فتُقرأ بـ Context::get().
- `withTimeout(float $seconds): self`  
  Context فرعي ينتهي بعد $seconds من الآن، أو أبكر إذا انتهى هذا. شغّل الشيفرة تحته بـ run(): فكل استدعاء لـ Cairo تجريه (HTTP و gRPC والمقابس و SQL و sleep والقنوات ومهام async()) ينتهي معه.
- `withDeadline(\DateTimeInterface|float $at): self`  
  مثل withTimeout()، بوقت مطلق.
- `withCancel(): self`  
  Context فرعي ينتهي عندما يُستدعى cancel() عليه، أو عندما ينتهي هذا.
- `withoutCancel(float $seconds): self`  
  Context فرعي لا ينتهي عندما ينتهي هذا، للتنظيف الذي يجب أن يصل إلى خادم بعد أن أُلغي الطلب أو تجاوز مهلته: إعادة قفل، أو توديع نظير. وينتهي بعد $seconds من الآن، ويحتفظ بقيم هذا. هو context.WithoutCancel() في Go، مع الوقت الذي قد يستغرقه التنظيف: `$ctx->withoutCancel(2)->run(fn () => $lock->release())`.
- `cancel(): void`  
  ينهي هذا Context (وما اشتُقّ منه): ترمي استدعاءات Cairo العاملة تحته Context\Canceled، وتُغلق قناة done() الخاصة به. لا يمكن إلغاء إلا كائنات Context المنشأة بـ withTimeout() أو withDeadline() أو withCancel().
- `run(callable $fn): mixed`  
  يشغّل $fn وهذا Context هو الحالي، في Fiber الحالي؛ ويعيد ما يعيده $fn. `$ctx->withTimeout(0.5)->run(fn () => $client->get($url))`.
- `done(): Channel`  
  قناة تُغلق عندما ينتهي هذا Context (انقضت المهلة أو أُلغي)، لاستعمالها مع select(): `select(['job' => $jobs, 'done' => $ctx->done()])`. ولا تحمل قيمًا أبدًا.
- `throwIfDone(): void`

### Cairo\Channel

`class Channel implements \IteratorAggregate, \Countable`: قناة بين Fibers في خيط PHP واحد، كما في Go: ينتظر send() إلى أن يأخذ المستقبِل القيمة (أو، مع سعة، إلى أن يتوفر مكان)، وينتظر recv() قيمة. والانتظار يعلّق Fiber وحده، وينتهي أيضًا عندما ينتهي Context الطلب (يُرمى Context\DeadlineExceeded أو Context\Canceled). وبعد close() يستنزف المستقبِلون ما هو مخزّن، ثم يحصلون على Channel\Closed؛ ويرمي send() الاستثناء Channel\Closed.

- `send(mixed $value): void`
- `recv(): mixed`  
  القيمة التالية؛ ويرمي Channel\Closed متى أُغلقت القناة واستُنزفت.
- `tryRecv(mixed &$value = null): bool`  
  مثل recv() دون انتظار: false عندما لا توجد قيمة جاهزة.
- `trySend(mixed $value): bool`  
  مثل send() دون انتظار: false عندما لا يمكن أخذ القيمة الآن.
- `close(): void`
- `isClosed(): bool`
- `count(): int`  
  القيم المخزّنة الآن.
- `capacity(): int`
- `getIterator(): \Generator`  
  يستقبل إلى أن تُغلق القناة وتُستنزف.

### Cairo\Task

`class Task`: وحدة عمل متزامن تبدأ بـ async().

### Cairo\OffloadTask

`interface OffloadTask`: مهمة لـ offload() تحمل مدخلاتها بنفسها: يُسلسَل الكائن ويُرسل إلى خيط تفريغ ويُشغَّل بـ run() هناك. ويجب أن يكون صنفها قابلًا للتحميل على كل خيط (معلنًا أو محمَّلًا تلقائيًا من server.php).

- `run(): mixed`

### Cairo\OffloadException

`class OffloadException extends \RuntimeException`: رمت مهمة مفرَّغة استثناءً، وتسمّي الرسالة صنف الاستثناء الأصلي؛ أو توقف خيط التفريغ قبل أن تنتهي المهمة.

### Cairo\Hook

`class Hook`: خطافات التشغيل: دوال PHP التي تحجب، وتعلّق Fiber الحالي بدلًا من أن تحجب الخيط كله. انظر App::hooks().

- `const NONE = 0`
- `const SLEEP = 1`  
  sleep() و usleep() و time_nanosleep()
- `const SOCKETS = 2`  
  القراءات والكتابات على تدفقات tcp:// و unix://: mysqlnd (PDO MySQL و mysqli)، وعملاء Redis، و fsockopen()
- `const CURL = 16`  
  curl_exec(): تعلّق انتظارات مقابس curl Fiber
- `const CONNECT = 4`  
  الاتصالات على تدفقات tcp:// و unix://، عبر موصِّل Go (ومنه DNS)
- `const DNS = 8`  
  gethostbyname() و gethostbynamel()، عبر محلِّل Go
- `const PGSQL = 32`  
  PDO pgsql: تعلّق انتظارات libpq للخادم (الاستعلامات والاتصالات و COPY والكائنات الكبيرة و getNotify()) Fiber
- `const EXTENSIONS = 64`  
  تعلّق انتظارات ما في قائمة Cairo وقائمة App::nonBlocking() Fiber: poll و select و recv و read و connect و waitpid وأقفال الملفات، ...
- `const LOADED = 128`  
  مع EXTENSIONS: الامتدادات المحمّلة المعروفة بإمساك الخيط تكون في القائمة دون سطر في التطبيق (تبيّن App::nonBlocking() أيها)
- `const ALL = self::SLEEP | self::SOCKETS | self::CONNECT | self::DNS | self::CURL | self::PGSQL | self::EXTENSIONS | self::LOADED`

### Cairo\Middleware

`class Middleware`: Middleware يشغّله Go قبل أن يصل الطلب إلى PHP. أعلنه على خادم، بالترتيب (الأول يعمل أولًا).

- `static requestId(): self`  
  يُبقي X-Request-Id الوارد (في gRPC: x-request-id) إن كان صالحًا، أو يضبط معرّفًا جديدًا؛ ويُعاد في الرد.
- `static accessLog(): self`  
  سطر سجل واحد لكل طلب: الطريقة والمسار والحالة والبايتات والوقت والعميل ومعرّف الطلب.
- `static maxBody(int $bytes): self`  
  يرفض محتوى الطلبات الأكبر من $bytes بـ 413. لـ HTTP فقط.
- `static timeout(float $seconds): self`  
  يمنح كل طلب مهلة على بعد $seconds (في gRPC: الأبكر بين هذه ومهلة العميل). وبعدها تُوقَف شيفرة PHP بـ Context\DeadlineExceeded حتى لو لم تنتظر I/O أبدًا، ويحصل العميل على 504 أو DEADLINE_EXCEEDED.

### Cairo\Cache

`class Cache`

- `static purge(string ...$tags): void`  
  يُسقط الردود المخزّنة مؤقتًا لكل مسار يسمّي ->cache() فيه إحدى $tags، على كل خوادم هذه العملية. استدعِه عندما تتغير البيانات التي وراء تلك المسارات.

### Cairo\PoolTimeout

`class PoolTimeout extends \RuntimeException`: لم يجد Cairo\Pool اتصالًا حرًّا ضمن المهلة الزمنية للحصول عليه.

### Cairo\Pool

`class Pool`: مجمّع اتصالات لكل خيط (PDO وعملاء Redis والمقابس)، فيحصل كل Fiber على اتصاله الخاص: يجب ألا يستخدم أكثر من Fiber واحد الاتصال نفسه في وقت واحد أبدًا.

- `get(): mixed`  
  اتصال Fiber الحالي: هو نفسه في كل استدعاء داخل هذا Fiber، ويعود إلى المجمّع عندما ينتهي Fiber (ويُسقَط إذا أُلغي الطلب؛ استدعِ discard() بعد خطأ في الاتصال). والمهمة الفرعية من async() تحصل على اتصال خاص بها. وتحت Context::run() هو اتصال Fiber أيضًا، ويبقى كذلك بعده: لكن متى انتهى Context كان هو الحالي هناك (withTimeout() نفدت مهلته)، فإن ما كان الاتصال في منتصفه غير معروف، فيُسقَط ويفتح get() التالي اتصالًا آخر.
- `with(callable $fn): mixed`  
  يستعير اتصالًا لـ $fn وحدها، ثم يعيده. وعندما ترمي $fn استثناءً، أو يُلغى الطلب في الأثناء، يُسقَط الاتصال بدلًا من ذلك: فقد يكون قُطع في منتصف رد.
- `put(): void`  
  يعيد اتصال Fiber الحالي قبل أن ينتهي Fiber.
- `discard(): void`  
  يُسقط اتصال Fiber الحالي (انكسر)؛ وقد يفتح المجمّع اتصالًا جديدًا.
- `stats(): array`

### Cairo\Native

`class Native`: يستدعي دالة أصلية: شيفرة بلغة مُترجَمة بناها التطبيق في الملف التنفيذي cairo الخاص به (`cairo.Func` و `cairo.QuickFunc` في Go).

- `static call(string $name, array<int|string, mixed> $args = []): mixed`  
  استدعِ الدالة الأصلية $name بـ $args وأعِد نتيجتها.

### Cairo\NativeException

`class NativeException extends \RuntimeException`: استدعاء دالة أصلية فشل. يبيّن `kind` كيف فشل: أحد أنواع Cairo الخاصة، أو النوع الذي حدّدته الدالة لخطئها (`cairo.Error{Kind: "not_found"}` في Go).

- `__construct(public readonly string $kind, string $message, ?\Throwable $previous = null)`

### Cairo\RequestLocal

`class RequestLocal`: خصائص ثابتة تحمل حالة طلب واحد، مثل المستأجر (tenant) الحالي أو المستخدم أو مثيل التطبيق. يشغّل خيط PHP طلبات كثيرة في وقت واحد، فالخاصية الثابتة العادية مشتركة بينها كلها: سيقرأ طلب القيمة التي ضبطها طلب آخر. أما الخاصية الثابتة المسجَّلة فتحتفظ بقيمة منفصلة لكل طلب.

- `static register(string $class, string ...$properties): void`  
  يعطي كل خاصية ثابتة من $properties في $class قيمة واحدة لكل طلب.

### Cairo\World

`class World`: قيم خاصة به للخصائص الثابتة لأصناف التطبيق، لشيفرة كُتبت لتطبيق واحد في كل عملية. يحتفظ التطبيق الذي أقلعه إطار العمل بحالته في خصائص ثابتة: حاويته وواجهاته (facades) وما تتذكره حزمه. والخيط الذي يشغّل عدة تطبيقات مُقلَعة جنبًا إلى جنب، واحدًا لكل طلب قيد التنفيذ، يعطي كل تطبيق World، ويشغّل كل طلب في World تطبيقه.

- `__construct()`
- `static keep(array $objects): int`  
  تطبيق مُقلَع واحد لكل طلبات الخيط. ومن الآن يكون لكل World قيمه الخاصة للخصائص المعلنة في $objects أيضًا، ويبدأ بما تحمله الآن، كما يبدأ بما كانت الخصائص الثابتة تحمله عندما أُنشئ أول World. ويُقلع الخيط تطبيقه مرة واحدة، خارج كل World، ويحتفظ بكائنات التطبيق، ويشغّل كل طلب في World على ذلك التطبيق الواحد.
- `__destruct()`
- `run(callable $fn): mixed`  
  يشغّل $fn في هذا World ويعيد ما تعيده. وتعود الشيفرة التي استدعت run() إلى World الخاص بها بعد ذلك.
- `__serialize(): array`

## الدوال العامة

الدوال:

- `function mercure_publish(string|array $topics, string $data = '', bool $private = false, ?string $id = null, ?string $type = null, ?int $retry = null): string`  
  ينشر تحديثًا إلى مركز Mercure في هذه العملية ($http->mercure())، دون HTTP ودون رمز. وينتظر Fiber المستدعي وحده، بقدر ما يستغرقه المركز في تسليم التحديث إلى طوابير مشتركيه؛ ولا ينتظر العملاء.

## Cairo\Channel

### Cairo\Channel\Closed

`class Closed extends \RuntimeException`: أُغلقت القناة: لا إرسال بعد الآن، ولا شيء بقي ليُستقبَل.

- `__construct()`

## Cairo\Context

### Cairo\Context\ContextException

`class ContextException extends \RuntimeException`

### Cairo\Context\DeadlineExceeded

`class DeadlineExceeded extends ContextException`

- `__construct()`

### Cairo\Context\Canceled

`class Canceled extends ContextException`

- `__construct()`

## Cairo\Grpc

### Cairo\Grpc\Server

`class Server`

- `use(\Cairo\Middleware $middleware): static`  
  يضيف Middleware في جانب Go: requestId() و accessLog() و timeout()؛ انظر Cairo\Middleware.
- `proto(string $file): static`  
  ملف .proto يعرّف الخدمات. يترجمه Go عند البدء.
- `service(string $name, object|string $handler): static`
- `maxDuration(float $seconds): static`  
  حدّ أعلى بالثواني لأي استدعاء، يُطبَّق عندما يضبط العميل مهلة أبعد أو لا يضبط أي مهلة.
- `reflection(bool $on = true): static`  
  يجيب عن انعكاس الخادم (grpc.reflection.v1 و v1alpha)، وتستخدمه أدوات مثل grpcurl لاستدعاء خادم دون ملفات .proto الخاصة به. وهو يخبر كل عميل يصل إلى المنفذ بخدمات التطبيق ورسائله، لذلك يبقى معطّلًا ما لم يُطلَب.
- `tls(string $certFile, string $keyFile): static`  
  يخدم gRPC عبر TLS بالشهادة الموجودة في $certFile (PEM: الشهادة، ثم سلسلتها) والمفتاح الخاص في $keyFile. وتُقرأ الملفات مرة أخرى عندما تتغير.

### Cairo\Grpc\Code

`class Code`: رموز حالة gRPC.

- `const OK = 0`
- `const CANCELLED = 1`
- `const UNKNOWN = 2`
- `const INVALID_ARGUMENT = 3`
- `const DEADLINE_EXCEEDED = 4`
- `const NOT_FOUND = 5`
- `const ALREADY_EXISTS = 6`
- `const PERMISSION_DENIED = 7`
- `const RESOURCE_EXHAUSTED = 8`
- `const FAILED_PRECONDITION = 9`
- `const ABORTED = 10`
- `const OUT_OF_RANGE = 11`
- `const UNIMPLEMENTED = 12`
- `const INTERNAL = 13`
- `const UNAVAILABLE = 14`
- `const DATA_LOSS = 15`
- `const UNAUTHENTICATED = 16`

### Cairo\Grpc\Exception

`class Exception extends \RuntimeException`: ارمِه من معالج لتعيد حالة gRPC إلى العميل.

- `__construct(int $code, string $message = '', ?\Throwable $previous = null)`

### Cairo\Grpc\ClientException

`class ClientException extends Exception`: حالة استدعاء أو تدفق أجراه Cairo\Grpc\Client: يُرمى حيث أُجري الاستدعاء. وهو Cairo\Grpc\Exception، لكنه ليس حالة لمستدعي المعالج الذي أجرى الاستدعاء: فنصه هو نص الخادم الآخر، أو يسمّيه (عنوان، أو ملف شهادة). وإذا تُرك دون التقاط في معالج gRPC أنهى الاستدعاء بـ INTERNAL، كما يفعل أي استثناء ليس حالة، ويذهب إلى السجل. ولتمرير حالة، التقطه وارمِ Cairo\Grpc\Exception بما يجوز للمستدعي أن يقرأه.

### Cairo\Grpc\ServerStream

`class ServerStream implements \IteratorAggregate`: تدفق طريقة بثّ تُخدَم. يعيد recv() رسالة العميل التالية (كائنًا مولَّدًا عندما تنفّذ الخدمة واجهة مولَّدة، وإلا مصفوفة protojson)، أو null متى انتهى العميل؛ ويرسل send() ردًا واحدًا. وتكتبه الواجهات المولَّدة بصيغة ServerStream<Request, Reply>.

- `recv(): array|object|null`
- `send(array|object $message): void`
- `getIterator(): \Generator`

### Cairo\Grpc\Client

`class Client`: عميل gRPC فوق grpc-go، للاستدعاءات الأحادية. الرسائل مصفوفات protojson (أو كائنات رسائل مولَّدة)، ويرمّزها Go بواصفات ملفات .proto المعطاة. ويكتب `cairo gen` أيضًا عميلًا مكتوبًا لكل خدمة (GreeterClient) يحمل واصفاته.

- `call(string $method, array|object $request, array $options = []): array`  
  يستدعي طريقة أحادية ويعيد الرد مصفوفة protojson. وأي حالة غير OK ترمي Cairo\Grpc\ClientException مع رمزها.
- `invoke(string $method, array|object $request, array $options = []): Reply`  
  مثل call()، مع ترويسات الرد وذيوله (trailers).
- `stream(string $method, array $options = [], ?string $class = null): ClientStream`  
  يفتح استدعاء تدفق (تدفق من العميل، أو ثنائي الاتجاه). و$class هو صنف الرد المولَّد الذي يبنيه recv()، أو null للمصفوفات.
- `serverStream(string $method, array|object $request, array $options = [], ?string $class = null): ClientStream`  
  يبدأ استدعاء تدفق من الخادم بطلبه الواحد؛ واقرأ الردود بـ recv() أو foreach.

### Cairo\Grpc\ClientStream

`class ClientStream implements \IteratorAggregate`: استدعاء تدفق أُجري بـ Client::stream() أو serverStream()، أو بطريقة التدفق في عميل مولَّد. send() و closeSend() للطلبات، و recv() للردود (null عند النهاية؛ والاستدعاء الفاشل يرمي Cairo\Grpc\ClientException). والتكرار عليه يقرأ الردود. وتكتبه العملاء المولَّدة بصيغة ClientStream<Request, Reply>.

- `__destruct()`
- `send(array|object $message): void`
- `closeSend(): void`  
  لا مزيد من الطلبات: يرى الخادم نهاية تدفق العميل. ويعود متى كُتبت الطلبات التي أُرسلت.
- `recv(): array|object|null`
- `closeAndRecv(): array|object`  
  لطرق التدفق من العميل: ينهي الطلبات ويقرأ الرد الواحد.
- `close(): void`  
  يلغي الاستدعاء إن كان لا يزال يعمل.
- `headers(): array`
- `trailers(): array`
- `getIterator(): \Generator`

### Cairo\Grpc\Reply

`class Reply`

- `__construct(public readonly array $message, public readonly array $headers, public readonly array $trailers)`

## Cairo\Http

### Cairo\Http\Server

`class Server`

- `get(string $path, callable|array|GoRoute|RustRoute $handler): static`
- `post(string $path, callable|array|GoRoute|RustRoute $handler): static`
- `put(string $path, callable|array|GoRoute|RustRoute $handler): static`
- `patch(string $path, callable|array|GoRoute|RustRoute $handler): static`
- `delete(string $path, callable|array|GoRoute|RustRoute $handler): static`
- `route(string $method, string $path, callable|array|object $handler): static`
- `cache(float $ttl, float $staleWhileRevalidate = 0, array $vary = [], array $tags = []): static`  
  يدع Go يجيب عن طلبات GET المتكررة للمسار المعلن قبل هذا الاستدعاء مباشرة، دون تشغيل PHP.
- `noTimeout(): static`  
  لا يسري Middleware::timeout() على المسار المعلن قبل هذا الاستدعاء مباشرة: لرد يدوم ما دام عميله باقيًا، مثل ما يفعله Response::events()، أو لتنزيل طويل.
- `streamBody(): static`  
  يقرأ معالج المسار المعلن قبل هذا الاستدعاء مباشرة محتوى الطلب على قطع، بـ Request::read()، بينما يرسله العميل: رفع أكبر من الذاكرة، أو عميل يواصل الكلام وهو يُجاب. ويكون body() فارغًا حينئذٍ، ولا يُحلَّل نموذج، ولا ينطبق post_max_size في php.ini ولا المهلة الزمنية للقراءة في الخادم: المعالج هو من يقول متى قرأ ما يكفي.
- `fallback(callable|array|object $handler): static`  
  يعالج كل طلب لا يطابقه أي مسار آخر ولا مسار ثابت، بأي طريقة: معالج Cairo، أو PSR-15 RequestHandlerInterface، أو Symfony HttpKernelInterface، أو Laravel HTTP Kernel (انظر Cairo\Http\Adapter). وبهذا يعمل تطبيق إطار عمل كامل على Cairo. ويطابق المسار "GET /" كل مسار GET أيضًا، فلا تعلنه حينئذٍ.
- `static(string $prefix, string $dir): static`  
  يخدم الملفات الموجودة تحت $dir عند $prefix. يخدمها Go؛ ولا يعمل PHP. والقواعد هي قواعد publicDir(): لا تُخدَم مصادر PHP ولا الملفات المخفية أبدًا، ولا يمكن للمسارات أن تخرج من $dir، ومنها الروابط الرمزية. ويُخدَم المجلد بملف index.html الخاص به، ولا يُعرض محتواه أبدًا.
- `publicDir(string $dir): static`  
  يخدم الملفات الموجودة تحت $dir عند مساراتها هي، كما يفعل الجذر الوثائقي لخادم ويب (public/ في Laravel)، ويمرّر كل طلب آخر إلى المسارات. يخدم Go الملفات؛ ولا يعمل PHP. ولا تُخدَم مصادر PHP ولا الملفات المخفية (.env و .git) أبدًا، إلا .well-known في المستوى الأعلى (security.txt وتحديات ACME)، ولا يمكن للمسارات أن تخرج من $dir، ومنها الروابط الرمزية.
- `scripts(string $dir, string $front = 'index.php'): static`  
  يخدم سكربتات PHP الموجودة تحت $dir كما يفعل خادم ويب أمام PHP-FPM، للتطبيقات التي هي مجموعة سكربتات (WordPress): يشغّل /a/b.php الملف b.php، ويشغّل /x.php/more الملف x.php مع PATH_INFO بقيمة /more، ويشغّل المجلد ملف index.php الخاص به، ويشغّل المسار الذي لا يسمّي شيئًا $front، وهو المتحكم الأمامي ($dir/index.php افتراضيًا). أما بقية الملفات تحت $dir فيخدمها Go، كما يخدمها publicDir()؛ ولا يُخدَم مصدر أي سكربت أبدًا، ولا الملفات المخفية. ويحتاج إلى App::concurrency('classic'): لكل طلب طلب PHP خاص به. ويرى السكربت المتغيرات العامة الفائقة و php://input و echo و header() كما في PHP-FPM.
- `sendfile(string $dir, string $prefix = ''): static`  
  يدع الرد يسمّي ملفًا تحت $dir، فيرسله Go بدلًا منه: Response::file()، أو الترويسة X-Sendfile مع مسار الملف، كما تضبطها الشيفرة المكتوبة لـ Apache. وتفعل ذلك ردود الملفات في Symfony و Laravel بعد BinaryFileResponse::trustXSendfileTypeHeader(). ومع $prefix تسمّي الترويسة X-Accel-Redirect ومسار رابط تحته الملف أيضًا، كما في الشيفرة المكتوبة لـ nginx. يرسل Go الملف مع النطاقات (ranges) و If-Modified-Since بينما يواصل خيط PHP عمله؛ ولا يمكن لمسار أن يخرج من $dir، ومنها الروابط الرمزية.
- `compress(array $encodings = [], int $minBytes = 1024, array $types = [], array $levels = []): static`  
  يضغط الردود للعملاء الذين يقبلون ذلك (Accept-Encoding). يفعل Go ذلك لكل ما يجيب عنه هذا الخادم: المسارات، وملفات static() و publicDir() و sendfile()، والتدفق قطعة قطعة، بحيث ينهي كل flush() قطعة.
- `maxBodies(int $bytes): static`  
  كم بايتًا من محتوى الطلبات يحتفظ به الخادم في وقت واحد لـ PHP، في الذاكرة وفي ملفات مرفوعة: 256 MiB ما لم تحدد هذه الدالة غير ذلك. والطلب الذي سيتجاوزها يُجاب بـ 503 مع Retry-After، فلا يمكن لما يرسله العملاء بالتوازي أن يكبّر العملية أو يملأ القرص بلا حدّ. ويقيَّد محتوى الطلب الواحد بـ post_max_size في php.ini، والنموذج بـ upload_max_filesize و max_file_uploads و max_input_vars و max_multipart_body_parts و file_uploads، كما في PHP-FPM؛ وتُحفظ ملفاته تحت upload_tmp_dir، في مجلد لا يقرؤه إلا الخادم.
- `use(\Cairo\Middleware $middleware): static`  
  يضيف Middleware في جانب Go؛ انظر Cairo\Middleware.
- `metrics(string $path = '/metrics'): static`  
  يخدم مقاييس العملية عند $path بصيغة نص Prometheus، ويجمعها: كل طلب HTTP بحسب الطريقة والمسار والحالة مع مدة استغراقه (cairo_http_request_duration_seconds)، واستدعاءات gRPC المخدومة (cairo_grpc_call_duration_seconds)، وخيوط PHP (cairo_php_*)، وبيئة Go التشغيلية والعملية. يجيب Go؛ ولا يعمل PHP. ومن دون هذا الاستدعاء لا يُقاس شيء.
- `mercure(): Mercure`  
  يخدم مركز Mercure عند /.well-known/mercure ويعيد إعداداته: انظر Mercure. وللعملية مركز واحد.
- `health(string $live = '/healthz', string $ready = '/readyz'): static`  
  يجيب عن فحوص الصحة دون PHP. يعيد GET $live الرمز 200 ما دامت العملية تخدم: فحص الحيوية (liveness). ويعيد GET $ready الرمز 200 متى بدأت خيوط PHP تقبل الطلبات، و503 منذ اللحظة التي تُؤمَر فيها العملية بالتوقف: فحص الجاهزية (readiness). ويواصل `cairo serve --drain 5s` الخدمة تلك المدة بعد الإشارة، فيرى موزّع الحمل الرمز 503 ويتوقف عن الإرسال قبل أن تُغلق الاتصالات.
- `timeouts(float $read = 0, float $write = 0, float $header = 10, float $idle = 120): static`  
  حدود زمنية للاتصال، بالثواني (0: بلا حدّ). يغطي $read رأس الطلب ومحتواه، ويغطي $write الرد. ويقيّد $header المدة التي يستغرقها العميل في إرسال رأس طلب، ويقيّد $idle المدة التي ينتظر فيها اتصال keep-alive طلبه التالي: ولهما قيم افتراضية، فلا يستطيع عميل لا يرسل شيئًا أن يمسك اتصالًا إلى الأبد. ومن دون $read يبقى أمام المحتوى 60 ثانية ليصل، ما لم يقرأه مساره بنفسه (streamBody()).
- `tls(string $certFile, string $keyFile): static`  
  يخدم HTTPS بالشهادة الموجودة في $certFile (PEM: الشهادة، ثم سلسلتها) والمفتاح الخاص في $keyFile. والعملاء الذين يطلبون HTTP/2 يحصلون عليه. وتُقرأ الملفات مرة أخرى عندما تتغير، فلا تحتاج شهادة مجدَّدة إلى إعادة تشغيل.
- `autoTls(array $domains, string $cacheDir, string $email = '', string $directory = ''): static`  
  يخدم HTTPS بشهادات تصدرها Let's Encrypt وتجدّدها لـ $domains. واستدعاء هذه الدالة يعني قبول شروط خدمة جهة إصدار الشهادات.
- `h2c(): static`  
  يقبل أيضًا HTTP/2 دون TLS، من العملاء الذين يبدؤون به (موزّع حمل أو وكيل مضبوط على ذلك). ويبقى HTTP/1.1. وليس لخادم فيه tls() أو autoTls()، فلديه HTTP/2 أصلًا.
- `redirectHttp(string $listen = ':80'): static`  
  يستمع أيضًا على $listen دون TLS، ويحوّل كل طلب يصل إلى هناك إلى العنوان نفسه على هذا الخادم (308). لخادم فيه tls() أو autoTls().

### Cairo\Http\Request

`class Request`

- `method(): string`
- `path(): string`  
  المسار، مفكوك الترميز ("/a b" لـ /a%20b). ويحمله REQUEST_URI كما كتبه العميل.
- `param(string $name): ?string`  
  معامل مسار، مفكوك الترميز. والمسار الذي يضع شرطة مائلة في أحد المعاملات التي هي جزء واحد، أو ".." في أي منها، يكون 404.
- `query(string $name): ?string`
- `header(string $name): ?string`
- `protocol(): string`  
  بروتوكول الطلب: "HTTP/1.1" أو "HTTP/2.0".
- `secure(): bool`  
  هل وصل الطلب إلى Cairo عبر TLS. خلف وكيل ينهي TLS بنفسه تكون القيمة false: اقرأ الترويسة التي يضبطها الوكيل.
- `body(): string`
- `read(int $max = 65536): ?string`  
  القطعة التالية من المحتوى، بحدّ أقصى $max بايت (1 MiB على الأكثر)، على مسار فيه streamBody()؛ وتكون null متى أرسل العميل كل شيء. وينتظر Fiber الخاص به وحده حتى يرسل العميل.
- `earlyHints(array $headers): void`  
  يرسل 103 Early Hints قبل الرد، ليبدأ المتصفح بما تحتاجه الصفحة بينما يصنعها المعالج.
- `json(): mixed`
- `form(): array`  
  حقول النموذج من محتوى urlencoded أو multipart/form-data، متداخلة بحسب قواعد الأقواس في PHP ("tags[]" و "a[b]")، مثل $_POST.
- `file(string $field): ?UploadedFile`  
  أول ملف مرفوع أُرسل باسم $field (أو "$field[]")، إن وُجد.
- `files(): array`

### Cairo\Http\UploadedFile

`class UploadedFile`: ملف من طلب multipart/form-data. يُحذف ملفه المؤقت بعد الطلب ما لم يُنقل بـ moveTo() (أو move_uploaded_file()).

- `readonly string $field`
- `readonly string $name`  
  اسم ملف العميل، دون مجلدات.
- `readonly string $type`
- `readonly int $size`
- `readonly string $path`
- `readonly int $error`  
  أحد رموز UPLOAD_ERR_* في PHP.
- `ok(): bool`
- `contents(): string`
- `moveTo(string $target): void`  
  ينقل الملف إلى $target؛ ويرمي استثناءً عندما لا يستطيع.

### Cairo\Http\Response

`class Response`

- `__construct(public readonly int $status = 200, public readonly array $headers = [], public readonly string $body = '')`
- `static stream(callable $writer, int $status = 200, array $headers = []): self`  
  رد يُرسل محتواه بينما يعمل $writer: يحصل العميل على الحالة والترويسات أولًا، ثم على كل Stream::write() عند حدوثه، وينتهي الرد عندما يعود $writer.
- `static file(string $path, array $headers = []): self`  
  رد هو الملف الموجود عند $path، يرسله Go بدلًا من المحتوى: مع النطاقات و If-Modified-Since، ودون أن يمسك خيط PHP. ويجب أن يكون الملف تحت مجلد أُعطي لـ $http->sendfile(). ونوع المحتوى هو نوع اسم الملف، ما لم يحمل $headers نوعًا.
- `static events(callable $source, array $headers = []): self`  
  رد Server-Sent Events: يرسل $source أحداثًا ما دام يعمل، ويقرؤها المتصفح بـ EventSource.
- `static eventsFrom(string|array $topics, array $headers = [], float $keepAlive = 15.0): self`  
  رد Server-Sent Events يخدمه Go: يحصل العميل على ما يُنشر إلى $topics (Topic::publish()) ما دام باقيًا، ولا يعمل PHP من أجله. ويقرر المعالج من يجوز له أن يستمع إلى ماذا، ويعيد هذا، فينتهي Fiber الخاص به.
- `static websocket(callable $handler, array $origins = [], array $protocols = [], int $maxMessage = 65536, float $ping = 30.0): self`  
  WebSocket: يصبح الاتصال WebSocket، ويعمل $handler معه في Fiber الطلب إلى أن يعود، فيُغلق المقبس.
- `static text(string $body, int $status = 200): self`
- `static html(string $body, int $status = 200): self`
- `static json(mixed $data, int $status = 200): self`

### Cairo\Http\Stream

`class Stream`: محتوى رد يُرسل بينما يعمل معالجه (Response::stream()). تكون الحالة والترويسات عند العميل قبل أول write().

- `write(string $bytes): void`  
  يرسل $bytes. ويعود فورًا ما دام لدى Go متسع لها، وإلا انتظر Fiber الخاص به وحده خلف عميل يقرأ ببطء. والقطع المكتوبة معًا تغادر معًا.

### Cairo\Http\Events

`class Events`: أحداث رد Server-Sent Events (Response::events())، الذي يقرؤه المتصفح بـ EventSource.

- `send(string $data, ?string $event = null, ?string $id = null): void`  
  يرسل حدثًا واحدًا. يسمّيه $event لـ addEventListener()؛ ومن دون اسم يكون "message". ويرسل المتصفح آخر $id رآه في الترويسة Last-Event-ID عندما يتصل مرة أخرى.
- `comment(string $text = ''): void`  
  سطر يتجاهله المتصفح: ما يمنع وكيلًا من إغلاق تدفق هادئ.
- `retry(int $milliseconds): void`  
  يخبر المتصفح بمدة الانتظار قبل أن يتصل مرة أخرى.

### Cairo\Http\Message

`class Message`: رسالة واحدة من WebSocket.

- `__construct(public readonly string $data, public readonly bool $binary = false)`

### Cairo\Http\WebSocket

`class WebSocket`: WebSocket، في Fiber الطلب الذي طلبه (Response::websocket()). ينتهي المقبس عندما يعود معالجه.

- `receive(): ?Message`  
  رسالة العميل التالية. ينتظر Fiber الخاص به وحده إلى أن تصل واحدة، ويعيد null متى أغلق العميل أو غادر، واستُقبل كل ما أرسله.
- `send(string $data, bool $binary = false): void`  
  يرسل رسالة: نصًا، ويجب أن يكون UTF-8، أو بيانات ثنائية. ويعود فورًا ما دام لدى Go متسع لها، وإلا انتظر Fiber الخاص به وحده خلف عميل يقرأ ببطء.
- `close(int $code = 1000, string $reason = ''): void`  
  يغلق المقبس بحالة تختارها، متى صار ما أُرسل عند العميل. والمعالج الذي يعود فحسب يغلقه بـ 1000؛ والحالات من 3000 إلى 4999 خاصة بالتطبيق. ويعيد receive() ما كان العميل قد أرسله بعد، ثم null.
- `subscribe(string ...$topics): void`  
  يحصل العميل على ما يُنشر إلى هذه المواضيع (Topic::publish()) رسائل نصية، يرسلها Go: ولا يعمل هذا Fiber من أجلها.
- `unsubscribe(string ...$topics): void`  
  ينهي ذلك لهذه المواضيع. والمقبس الذي ينتهي يغادر كل مواضيعه.

### Cairo\Http\Topic

`class Topic`: المواضيع: تُنشر الرسالة مرة واحدة، ويرسلها Go إلى كل عميل يستمع، أي WebSockets التي اشتركت (WebSocket::subscribe()) وردود Server-Sent Events من Response::eventsFrom(). والمواضيع خاصة بعملية هذا الخادم، ولا يُحفظ شيء: يسمع العميل ما يُنشر بينما يستمع.

- `static publish(string $topic, string $data, ?string $event = null, ?string $id = null): int`  
  ينشر $data إلى $topic، ويعيد عدد العملاء الذين يستمعون إليه. ولا ينتظرهم، ويجوز استدعاؤه من أي مكان: معالج، أو مهمة، أو defer(). يحصل WebSocket على $data رسالة نصية؛ ويحصل عميل Server-Sent Events على حدث يحملها، يُسمّى $event إن أُعطي، ومعه $id.

### Cairo\Http\Adapter

`class Adapter`: يشغّل شيفرة إطار العمل بوصفها معالجات في Cairo: معالجات طلبات PSR-15 (Slim و Mezzio وأي حزمة PSR-15) عبر PSR-7، ونوى Symfony أو Laravel عبر HttpFoundation. وتقبل معالجات المسارات و $http->fallback() هذه الكائنات مباشرة؛ وهذه الدوال لمن يريد فعل ذلك يدويًا.

- `static psr15(object $handler, ?object $factory = null): \Closure`  
  معالج Cairo يشغّل معالج PSR-15. ويصنع $factory كائنات PSR-7 (مصنع طلب خادم وتدفق وملف مرفوع من PSR-17 في واحد)؛ وافتراضيًا مصنع nyholm/psr7 أو guzzlehttp/psr7، أيهما مثبّت.
- `static symfony(object $kernel, string $requestClass = 'Symfony\Component\HttpFoundation\Request'): \Closure`  
  معالج Cairo يشغّل Symfony HttpKernelInterface، أو Laravel HTTP Kernel مع $requestClass بقيمة 'Illuminate\Http\Request'. ويعمل terminate() بعد إرسال الرد.
- `static psr17(): object`  
  مصانع PSR-17 الخاصة بتنفيذ PSR-7 المثبّت: nyholm/psr7 أو guzzlehttp/psr7 أو php-http/discovery أو laminas-diactoros (Mezzio) أو slim/psr7.
- `static toPsr7(Request $req, object $factory): object`  
  PSR-7 ServerRequestInterface لـ $req؛ وتصبح معاملات المسار سمات (attributes).
- `static fromPsr7(object $response): Response`  
  Response من Cairo انطلاقًا من PSR-7 ResponseInterface. والمحتوى مجهول الحجم، أو الكبير، يُرسل قطعًا أثناء قراءته.
- `static toSymfony(Request $req, string $class = 'Symfony\Component\HttpFoundation\Request'): object`  
  Request من Symfony (أو Laravel) لـ $req؛ وتصبح معاملات المسار سمات. ويُصنع كما يصنعه المتحكم الأمامي تحت PHP-FPM (Request::createFromGlobals())، أي مما تحمله المتغيرات العامة الفائقة، بواسطة المصنع الذي ضبطه التطبيق (Request::setFactory()) أو بمُنشئ الصنف. ولا يُستخدم Request::create()، فهو للاختبارات: يحلّل عنوان URL صُنع له، ويبني سلسلة الاستعلام من جديد، ويمنح الطلب ترويسات لم يرسلها عميله (User-Agent و Accept و Accept-Language و Accept-Charset).
- `static fromSymfony(object $response, ?object $request = null): Response`  
  Response من Cairo انطلاقًا من Response من Symfony (أو Laravel). والرد المتدفق، والملف الذي لا تتركه أي ترويسة X-Sendfile للخادم، يُرسلان هنا مباشرة، بينما تكتبهما دالة الاسترجاع الخاصة بهما: ولا يكون Response العائد حينئذٍ إلا بديلًا يمثّلهما.

### Cairo\Http\GoRoute

`class GoRoute`: يجيب عن المسار معالج Go المسجَّل تحت $name بـ cairo.Route()، على خادم HTTP في Go: لا خيط PHP ولا إطار عمل.

- `__construct(public readonly string $name)`

### Cairo\Http\RustRoute

`class RustRoute`: يجيب عن المسار معالج Rust المسجَّل تحت $name بـ `route` في cairo::module! لمكتبة Rust الخاصة بالملف التنفيذي، كما يفعل GoRoute بمعالج Go.

- `__construct(public readonly string $name)`

### Cairo\Http\Mercure

`class Mercure`: مركز Mercure لخادم HTTP، عند /.well-known/mercure: تشترك المتصفحات في المواضيع بـ EventSource، وما يُنشر إلى موضوع يذهب إلى كل مشتركيه. وينشر PHP بـ mercure_publish()؛ وتنشر برامج أخرى بطلب POST ورمز. ويخدم Go كل مشترك: فلا يُمسَك خيط PHP ولا Fiber.

- `issuer(string $identifier, string $publisher = '', string $subscriber = '', string $algorithm = 'HS256'): static`  
  يثق برموز مُصدِر واحد: $identifier هو مطالبة `iss` فيها. ويتحقق $publisher من رمز برنامج ينشر بطلب POST، ويتحقق $subscriber من رمز عميل يشترك في التحديثات الخاصة؛ اترك أحدهما فارغًا فلا يأخذ المركز رمزًا لذلك الدور. والمفتاح سرّ لخوارزميات HS، أو مفتاح عام بصيغة PEM لغيرها (RS256 و ES256 و EdDSA وما يشبهها). اقرأ المفاتيح من البيئة، لا من الشيفرة أبدًا.
- `anonymous(): static`  
  يدع العملاء بلا رمز يشتركون. ويحصلون على التحديثات غير الخاصة.
- `cors(array $origins): static`  
  المواقع التي يجوز لصفحاتها أن تشترك من متصفح (CORS)، بوصفها أصولًا (origins): 'https://app.example.com'، أو '*' لأي موقع. وصفحات أصل المركز نفسه لا تحتاج إلى شيء.
- `publishOrigins(array $origins): static`  
  المواقع التي يجوز لصفحاتها أن تنشر بملف تعريف الارتباط الذي يحمل الرمز. والبرنامج الذي يرسل رمزه في ترويسة Authorization لا يحتاج إلى شيء.
- `history(string $file, int $size = 0): static`  
  يحتفظ بالتحديثات في $file، فيحصل العميل العائد ومعه معرّف آخر حدث على ما فاته، وبعد إعادة التشغيل أيضًا. و$size عدد التحديثات المحفوظة، و0 لحفظها كلها. ومن دون هذا الاستدعاء لا يُحفظ شيء: يحصل العميل على ما يُنشر بينما يستمع.
- `subscriptions(): static`  
  يفعّل واجهة الاشتراكات والأحداث التي تخبر من يشترك في ماذا.
- `compatibility(int $version = 8): static`  
  يقبل أيضًا العملاء والرموز في بروتوكول ما قبل Mercure 1.0 (`?topic=` ومطالبة `mercure`)، طوال المدة التي يستغرقها نقلهم: $version هو 8، أو 7 لأقدمها. وهو يخفف طريقة فحص الرموز، فعطّله من جديد عندما ينتقل العملاء.
- `resource(string $identifier): static`  
  الجمهور (`aud`) الذي يجب أن تسمّيه الرموز، بوصفه رابطًا مطلقًا. ومن دونه يكون رابط المركز كما طلبه العميل، وهو ليس الرابط العام خلف وكيل ينهي TLS: فحدّده هناك ('https://example.com/.well-known/mercure').
- `publicUrls(array $urls): static`  
  يجيب فقط عن هذه الروابط العامة للخادم (المخطط والمضيف)؛ والطلب لمضيف آخر يحصل على 421.
- `timeouts(float $heartbeat = 40.0, float $write = 600.0, float $dispatch = 5.0): static`  
  ثوانٍ. $heartbeat: يذهب تعليق إلى مشترك هادئ بهذه الوتيرة، لئلا يغلق أي وكيل اتصاله. $write: يُغلق المشترك بعد هذه المدة، ويتصل من جديد. $dispatch: كم يجوز أن يستغرق تحديث واحد في الوصول إلى مشترك قبل أن يُسقَط المشترك. والقيمة 0 تعطّل الأولين.
- `const SUBSCRIPTIONS = 10000`  
  كم اشتراكًا يحتفظ به المركز في وقت واحد ما لم تحدد limits() غير ذلك.
- `limits(int $total = self::SUBSCRIPTIONS, int $perToken = 0, int $perClient = 0): static`  
  كم اشتراكًا يجوز أن يكون مفتوحًا في وقت واحد: في المجموع، ومع رمز واحد، ومن عنوان عميل واحد. و0 تعني بلا حدّ. وللمركز حدّ في المجموع من البداية، لأن الاشتراك لا يكلّف عميله شيئًا ويكلّف الخادم ذاكرة. وليس له حدّ لعنوان العميل: فخلف وكيل يكون لكل العملاء عنوان الوكيل.
- `cookie(string $name): static`  
  اسم ملف تعريف الارتباط الذي يرسل المتصفح رمزه فيه. والافتراضي `__Secure-mercure_access_token` لا يُرسَل إلا عبر HTTPS: أعطِ اسمًا دون تلك البادئة للتطوير عبر HTTP العادي.
- `debugger(): static`  
  يخدم صفحة تنقيح المركز عند /.well-known/mercure/debug/. وليست للإنتاج.

## Cairo\Net

الدوال:

- `function dial(string $network, string $address, array $options = []): Conn`  
  يتصل بـ $address عبر حزمة net في Go. $network: tcp و tcp4 و tcp6 و unix و udp و udp4 و udp6، أو tls (عميل TCP + TLS). وفي معالج طلب أو مهمة async() ينتظر Fiber وحده.
- `function listen(string $network, string $address, array $options = []): Listener`  
  يستمع إلى الاتصالات. $network: tcp و tcp4 و tcp6 و unix، أو tls (مرّر cert، و key ما لم يحتوه ملف cert). والمنفذ 0 يختار منفذًا حرًّا.
- `function listenPacket(string $network, string $address): PacketConn`  
  مقبس مخططات بيانات (datagram): udp أو udp4 أو udp6 أو unixgram.

### Cairo\Net\Conn

`class Conn`: اتصال تدفق. تنتظر القراءات والكتابات مدة أقصاها المهلة الزمنية المضبوطة بـ setTimeout() (بلا مهلة افتراضيًا)، ومهلة الطلب.

- `__destruct()`
- `setTimeout(?float $seconds): static`  
  المهلة الزمنية بالثواني لكل قراءة وكتابة؛ null أو 0 لعدم وجودها.
- `read(int $max = 65536): string`  
  حتى $max بايت (16 MiB على الأكثر)، بمجرد وصول أي شيء؛ و'' عند نهاية التدفق.
- `readExactly(int $length): string`  
  $length بايت بالضبط (16 MiB على الأكثر)؛ ويرمي NetException (من النوع "eof") إذا أغلق النظير أولًا.
- `readLine(string $eol = "\n", int $max = 65536): ?string`  
  حتى $eol وبما فيه (على ألا يتجاوز $max بايت)؛ وما بقي من التدفق إذا انتهى أولًا، أو null عند نهاية التدفق.
- `write(string $data): int`  
  يكتب كل $data؛ ويعيد طولها.
- `closeWrite(): void`  
  يغلق جانب الكتابة: فيقرأ النظير نهاية التدفق.
- `close(): void`

### Cairo\Net\Listener

`class Listener`

- `__destruct()`
- `accept(?float $timeout = null): Conn`  
  الاتصال التالي؛ وينتظر $timeout ثانية على الأكثر (null: بلا حدّ).
- `close(): void`

### Cairo\Net\PacketConn

`class PacketConn`

- `__destruct()`
- `readFrom(int $max = 65536, ?float $timeout = null): array`
- `writeTo(string $data, string $address, ?float $timeout = null): int`
- `close(): void`

### Cairo\Net\Resolver

`class Resolver`: DNS عبر محلِّل Go. مرّر خادمًا ("1.1.1.1:53") ليُسأل بدلًا من محلِّل النظام. وعمليات البحث عن أسماء غير موجودة ترمي NetException من النوع "not_found".

- `lookupHost(string $host): array`
- `lookupIPv4(string $host): array`
- `lookupIPv6(string $host): array`
- `lookupAddr(string $ip): array`
- `lookupCNAME(string $host): string`
- `lookupTXT(string $name): array`
- `lookupMX(string $name): array`
- `lookupNS(string $name): array`
- `lookupSRV(string $service, string $proto, string $name): array`  
  _$service._$proto.$name؛ ومع '' للاثنين يُبحث عن $name كما هو.

### Cairo\Net\NetException

`class NetException extends \RuntimeException`

- `__construct(string $message, public readonly string $kind = 'io')`  
  $kind: dial أو tls أو listen أو timeout أو closed أو eof أو io أو not_found أو lookup

### Cairo\Net\TimeoutException

`class TimeoutException extends NetException`
