"""Illustrations of blocking: what it is, why a shared thread makes it matter, and each way Cairo moves a wait off the thread."""
from ill import Lane, Mark, Scene, Step, Tok

FPM = Scene(
    id="blocking-fpm",
    title="Blocking, as PHP has always done it: a worker for each request",
    code=[("report.php, under PHP-FPM", "php", """<?php
$pdo = new PDO(DSN, USER, PASS);
$rows = $pdo->query('SELECT SLEEP(1)');  // 1 s
echo 'done';
""")],
    lanes=[Lane("q", "nginx · waiting for a worker", "queue"),
           Lane("w1", "PHP-FPM worker 1", "php"),
           Lane("w2", "PHP-FPM worker 2", "php")],
    tokens=[Tok("A", "req A", 0), Tok("B", "req B", 1), Tok("C", "req C", 2)],
    marks=[Mark("idle", "asleep in the kernel: 0% CPU", "w1", 2.7, "red"),
           Mark("idle2", "asleep in the kernel: 0% CPU", "w2", 2.7, "red"),
           Mark("cost", "no worker is free", "q", 2.6, "muted")],
    steps=[
        Step("Under PHP-FPM a worker runs one request from its first line to its last. Three requests arrive and there are two workers: A and B start, and C waits for a free one.",
             lines=["new PDO"], clock="0 s", at={"A": ("w1", 0), "B": ("w2", 0), "C": ("q", 0)}),
        Step("Each query asks the database and then waits for the answer inside a C library. That is a blocking call: the worker sleeps until the answer comes, and can do nothing else.",
             lines=["query("], at={"A": ("w1", 0, "block"), "B": ("w2", 0, "block")}, show=("idle", "idle2"), held=("w1", "w2")),
        Step("C still waits, although both workers use no CPU at all. To serve more requests that wait, PHP-FPM needs more workers, and each is a process with its own memory.",
             lines=["query("], show=("cost",), held=("w1", "w2")),
        Step("After one second A and B are answered, and only now does C get a worker.",
             lines=["echo"], clock="1 s", at={"A": ("w1", 3, "done"), "B": ("w2", 3, "done"), "C": ("w1", 0, "block")}, held=("w1",)),
        Step("C took two seconds for one second of work. You never had to think about blocking in PHP, because a worker was yours alone: the only cost was the number of workers.",
             clock="2 s", at={"C": ("w1", 1.5, "done")}),
    ],
)

SHARED = Scene(
    id="blocking-shared",
    title="A shared thread: one blocking call stalls every request on it",
    code=[("server.php", "php", """Config::threads(1);

$http->get('/orders', function () use ($pdo) {
    return Response::json($pdo->query(SQL));   // 20 ms
});
$http->get('/cart', function () use ($cache) {
    return Response::json($cache->get('cart')); // 300 ms
});
""")],
    lanes=[Lane("go", "Go · net/http", "go"),
           Lane("t1", "PHP thread 1", "php", "many requests, a fiber each"),
           Lane("park", "Parked on thread 1", "wait", "the thread's epoll")],
    tokens=[Tok("A", "orders", 0), Tok("B", "orders", 1), Tok("C", "cart", 3), Tok("D", "orders", 2)],
    marks=[Mark("free", "the fibers wait, the thread is free", "t1", 2.7, "nile"),
           Mark("held", "the whole thread sleeps in C's call", "t1", 2.8, "red"),
           Mark("ready", "ready, but nobody can run them", "park", 2.9, "red")],
    steps=[
        Step("On Cairo many requests share one PHP thread, each in a fiber of its own. A and B ask MySQL, which Cairo hooks: their fibers park, and the thread is free at once.",
             lines=["query(SQL)"], clock="0 ms", at={"A": ("park", 0), "B": ("park", 1)}, show=("free",)),
        Step("C calls an extension that Cairo was not told about. Its C library waits for its server the way it always has: with the thread.",
             lines=["get('cart')"], clock="1 ms", at={"C": ("t1", 0, "block")}, show=("held",), held=("t1",)),
        Step("MySQL answers A and B after 20 ms. Their fibers are ready, but the thread is asleep inside C's call and cannot run them. D arrives and waits too.",
             clock="20 ms", at={"A": ("park", 0, "queued"), "B": ("park", 1, "queued"), "D": ("go", 0)}, show=("ready",), held=("t1",)),
        Step("C's answer comes after 300 ms. The thread wakes, and only now do A, B and D go on: 300 ms for requests that needed 20.",
             lines=["return Response::json($pdo"], clock="300 ms",
             at={"C": ("go", 3, "done"), "A": ("go", 1, "done"), "B": ("go", 2, "done"), "D": ("t1", 0)}),
        Step("This is why blocking matters on Cairo and never did under PHP-FPM: a blocking call takes the thread from every request on it. So every wait has to suspend its fiber alone.",
             at={"D": ("go", 0, "done")}),
    ],
)

KINDS = Scene(
    id="blocking-kinds",
    title="Three things can hold a thread, and what answers each",
    code=[("three handlers", "php", """// 1. a wait in a function Cairo hooks
sleep(1); $pdo->query(SQL); curl_exec($ch);

// 2. a wait inside a C extension
$client->get('key');

// 3. no wait at all: the CPU works
password_hash($secret, PASSWORD_BCRYPT, ['cost' => 14]);
""")],
    lanes=[Lane("t1", "PHP thread 1", "php"),
           Lane("park", "Parked on thread 1", "wait", "timers, epoll"),
           Lane("off", "Offload pool", "off", "its own threads")],
    tokens=[Tok("A", "req A", 0), Tok("B", "req B", 3), Tok("C", "req C", 2), Tok("J", "hash", 2, True)],
    marks=[Mark("hooked", "hooked: nothing to do", "park", 2.6, "nile"),
           Mark("blocks", "blocks: Cairo cannot see into it", "t1", 2.8, "red"),
           Mark("listed", "listed: parks like the others", "park", 3, "nile"),
           Mark("busy", "busy: there is no wait to move", "t1", 2.8, "sun"),
           Mark("moved", "the work left the thread", "off", 2.6, "nile")],
    steps=[
        Step("A waits in a function that Cairo hooks: `sleep()`, streams, curl, PDO MySQL and PostgreSQL. Its fiber parks and the thread is free. There is nothing for you to do.",
             lines=["sleep(1)"], at={"A": ("park", 0)}, show=("hooked",)),
        Step("B waits inside a C extension that opens its own sockets. The ones Cairo has measured (memcached, amqp, the MongoDB driver) are on its list once they are loaded. This one is not, so its wait blocks and holds the thread.",
             lines=["$client->get"], at={"B": ("t1", 0, "block")}, show=("blocks",), held=("t1",)),
        Step("Name the extension once, with `Config::nonBlocking([...])`, and the same wait parks the fiber like a hooked one.",
             lines=["$client->get"], at={"B": ("park", 1)}, show=("listed",)),
        Step("C does not wait at all: it computes, inside one call of a C function. A fiber gives way between two lines of PHP, never inside such a call, and no hook can change that.",
             lines=["password_hash"], at={"C": ("t1", 0)}, show=("busy",), held=("t1",)),
        Step("Send such work to `offload()`. It runs on threads of its own, and the request's fiber parks until the result is back.",
             lines=["password_hash"], at={"C": ("park", 2), "J": ("off", 0, "run")}, show=("moved",)),
        Step("`detectBlocking()` tells you which of the three you have: it logs the request that held its thread, and for a C extension the function to list.",
             at={"A": ("t1", 2, "done"), "B": ("t1", 3, "done"), "C": ("t1", 4, "done"), "J": ("-",)}),
    ],
)

HOW = Scene(
    id="nonblocking-how",
    title="A listed extension: how its wait leaves the thread",
    code=[("server.php", "php", """Config::nonBlocking(['memcached']);

$http->get('/item', function () use ($cache) {
    $item = $cache->get('item:42');
    return Response::json($item);
});
""")],
    lanes=[Lane("t1", "PHP thread 1", "php", "runs fibers"),
           Lane("libc", "recv(), as Cairo defines it", "go", "in place of the C library's"),
           Lane("park", "Parked on thread 1", "wait", "the thread's epoll"),
           Lane("srv", "memcached server", "queue")],
    tokens=[Tok("A", "req A", 0), Tok("B", "req B", 1), Tok("R", "answer", 6, True)],
    marks=[Mark("who", "who called? Memcached::get: listed", "libc", 3, "nile"),
           Mark("try", "read without waiting: nothing yet", "libc", 3, "gold"),
           Mark("watch", "the epoll watches the socket", "park", 2.8, "gold"),
           Mark("same", "returns what a blocking recv() returns", "libc", 2.9, "nile")],
    steps=[
        Step("`get()` runs libmemcached, a C library. It sends the question on a socket of its own and calls `recv()` to wait for the answer.",
             lines=["$cache->get"], clock="0 ms", at={"A": ("t1", 0)}, lit=("t1",)),
        Step("The `recv()` it reaches is Cairo's: the binary defines the C library's waiting calls itself. Cairo first asks which PHP function is running, and `Memcached::get` is on the list.",
             lines=["nonBlocking(['memcached'])"], at={"A": ("libc", 0, "run")}, show=("who",), lit=("libc",)),
        Step("It reads without waiting. The answer is not there yet. A plain `recv()` would now put the thread to sleep.",
             lines=["$cache->get"], show=("try",), lit=("libc",)),
        Step("Cairo parks the fiber instead, and the thread's epoll watches the library's socket. The thread is free.",
             lines=["$cache->get"], at={"A": ("park", 0)}, show=("watch",)),
        Step("Another request runs on the same thread in the meantime.",
             clock="1 ms", at={"B": ("t1", 0)}, lit=("t1",)),
        Step("The server answers. The epoll reports the socket, and the fiber wakes where it left off, inside `recv()`.",
             clock="3 ms", at={"R": ("srv", 1, "done"), "B": ("t1", 4, "done"), "A": ("libc", 0, "run")}, lit=("libc",)),
        Step("Now the read succeeds, and `recv()` returns the bytes as the blocking call would have. libmemcached noticed nothing, and not a line of the extension changed.",
             lines=["return Response::json"], at={"R": ("-",), "A": ("t1", 0)}, show=("same",), lit=("t1",)),
        Step("The same happens for `poll`, `select`, `send`, `connect`, `accept`, `read`, `write`, `epoll_wait`, the sleeps and `waitpid`, in any extension you list.",
             at={"A": ("t1", 3, "done")}),
    ],
)

TURNS = Scene(
    id="nonblocking-turns",
    title="Taking turns: one fiber of a thread inside the extension at a time",
    code=[("server.php", "php", """Config::nonBlocking(['memcached']);   // takes turns

$http->get('/item', function () use ($cache) {
    return Response::json($cache->get('item'));
});
$http->get('/ping', fn () => Response::text('pong'));
""")],
    lanes=[Lane("t1", "PHP thread 1", "php"),
           Lane("gate", "At the gate of memcached", "queue", "waits for its turn"),
           Lane("in", "Inside memcached", "wait", "one fiber of the thread")],
    tokens=[Tok("A", "item", 0), Tok("B", "item", 1), Tok("C", "ping", 2)],
    marks=[Mark("mid", "in the middle of its call", "in", 2.6, "gold"),
           Mark("one", "one call at a time, as when it blocked", "in", 2.9, "nile"),
           Mark("freed", "the thread is not held", "t1", 2.8, "nile")],
    steps=[
        Step("An extension you list takes turns unless you say otherwise. A enters `Memcached::get()`, and its wait parks the fiber, inside the extension.",
             lines=["$cache->get"], clock="0 ms", at={"A": ("in", 0, "wait")}, show=("mid",)),
        Step("B calls the same extension on the same thread. A is still in the middle of its call, so B waits at the gate. A C library may keep something between two steps of one call that a second call would overwrite.",
             lines=["$cache->get"], at={"B": ("gate", 0, "wait")}, show=("mid",)),
        Step("Neither of them holds the thread. A `/ping` runs and is answered while both wait.",
             lines=["get('/ping'"], clock="1 ms", at={"C": ("t1", 0)}, show=("freed",)),
        Step("A's answer arrives after 100 ms. A leaves the extension, and the gate lets B in.",
             clock="100 ms", at={"C": ("t1", 4, "done"), "A": ("t1", 3, "done"), "B": ("in", 0, "wait")}),
        Step("B is answered at 200 ms. On this thread the library saw one call at a time, exactly as it did when its calls blocked. That makes this level safe for any extension, with no review.",
             clock="200 ms", at={"B": ("t1", 2, "done")}, show=("one",)),
    ],
)

CONCURRENT = Scene(
    id="nonblocking-concurrent",
    title="concurrent: true: fibers inside together, a connection each",
    code=[("server.php", "php", """Config::nonBlocking(['memcached'], concurrent: true);

$http->get('/item', function () {
    $cache = new Memcached();           // its own
    $cache->addServer('cache', 11211);
    return Response::json($cache->get('item'));
});
""")],
    lanes=[Lane("t1", "PHP thread 1", "php"),
           Lane("in", "Inside memcached", "wait", "several fibers at once"),
           Lane("srv", "memcached server", "queue")],
    tokens=[Tok("A", "req A", 0), Tok("B", "req B", 1), Tok("C", "req C", 2)],
    marks=[Mark("own", "three connections, three answers", "srv", 2, "nile"),
           Mark("mixed", "one socket, two fibers: refused", "srv", 2, "red"),
           Mark("rule", "no lock, no thread state across a wait", "in", 2.4, "gold")],
    steps=[
        Step("With `concurrent: true` there is no gate. A, B and C are inside the extension at the same time, each parked on a connection of its own.",
             lines=["concurrent: true", "new Memcached"], clock="0 ms",
             at={"A": ("in", 0, "wait"), "B": ("in", 1, "wait"), "C": ("in", 2, "wait")}, show=("own",)),
        Step("All three are answered after 100 ms. Taking turns would have needed 300.",
             lines=["return Response::json"], clock="100 ms",
             at={"A": ("t1", 0, "done"), "B": ("t1", 1, "done"), "C": ("t1", 2, "done")}),
        Step("What you promise in return: the extension holds no lock, and nothing of the thread, across a wait. One that does freezes the thread when a second fiber enters it.",
             lines=["concurrent: true"], show=("rule",)),
        Step("And each fiber needs its own connection. Two that wait on one raw socket are refused with an error, `socket is already in use by another fiber`, because their answers would mix.",
             clock="", at={"A": ("in", 0, "wait"), "B": ("in", 1, "fail"), "C": ("-",)}, show=("mixed",)),
        Step("If you do not know the extension that well, leave it taking turns.",
             at={"A": ("t1", 0, "done"), "B": ("t1", 1, "done")}),
    ],
)

CHILD = Scene(
    id="nonblocking-child",
    title="A child process: its pipes and its exit, with nothing declared",
    code=[("server.php", "php", """$http->get('/pdf', function () {
    $pdf = shell_exec('wkhtmltopdf page.html -');
    return Response::text($pdf);
});
""")],
    lanes=[Lane("t1", "PHP thread 1", "php"),
           Lane("park", "Parked on thread 1", "wait", "the pipe, then the exit"),
           Lane("child", "Child process", "off", "wkhtmltopdf")],
    tokens=[Tok("A", "req A", 0), Tok("B", "req B", 1), Tok("P", "renders", 6, True)],
    marks=[Mark("empty", "the pipe is empty", "park", 2.4, "gold"),
           Mark("out", "output, then exit status", "child", 2.6, "nile")],
    steps=[
        Step("`shell_exec()` starts the command and reads its output from a pipe. You declare nothing for this: PHP's own process and stream functions are on Cairo's list from the start.",
             lines=["shell_exec"], clock="0 s", at={"A": ("t1", 0), "P": ("child", 0, "run")}),
        Step("The pipe is empty while the command works. The read parks the fiber, and the thread's epoll watches the pipe.",
             lines=["shell_exec"], at={"A": ("park", 0)}, show=("empty",)),
        Step("The thread runs other requests in the meantime.",
             clock="0.5 s", at={"B": ("t1", 0)}),
        Step("The command writes its output and exits. The fiber reads it, and waits for the exit status the same way.",
             lines=["return Response::text"], clock="2 s",
             at={"B": ("t1", 4, "done"), "P": ("child", 0, "done"), "A": ("t1", 0)}, show=("out",)),
        Step("The same goes for `exec()`, `system()`, `passthru()`, the pipes of `proc_open()`, `proc_close()` and `stream_select()`. A write to a pipe that is full waits on the fiber too.",
             at={"A": ("t1", 3, "done"), "P": ("-",)}),
    ],
)

LOCK = Scene(
    id="nonblocking-lock",
    title="A file lock: nothing to watch, so the fiber asks again",
    code=[("server.php", "php", """$http->post('/report', function () {
    $f = fopen('/data/report.lock', 'c');
    flock($f, LOCK_EX);     // a cron job holds it
    writeReport();
    flock($f, LOCK_UN);
    return Response::text('written');
});
""")],
    lanes=[Lane("t1", "PHP thread 1", "php"),
           Lane("park", "Parked on thread 1", "wait"),
           Lane("file", "report.lock", "queue", "whoever holds the lock")],
    tokens=[Tok("A", "req A", 0), Tok("B", "req B", 1), Tok("C", "cron job", 6, True)],
    marks=[Mark("free", "a free lock is taken at once", "t1", 2.8, "nile"),
           Mark("nofd", "no socket: an epoll cannot watch a lock", "park", 2.5, "gold"),
           Mark("again", "asks again after 1, 2, 4, 8, then every 16 ms", "park", 2.9, "muted"),
           Mark("got", "request A holds the lock", "t1", 2.2, "nile")],
    steps=[
        Step("`flock()` first asks for the lock without waiting. A lock that is free is taken at once, with no detour.",
             lines=["LOCK_EX"], clock="0 s", at={"A": ("t1", 0)}, show=("free",)),
        Step("Here a cron job holds it. A lock is not a socket: the kernel has no way to tell an epoll that it has become free, and no way to end a wait for it.",
             lines=["LOCK_EX"], at={"C": ("file", 0, "wait")}, show=("nofd",)),
        Step("So nothing waits in the kernel. The fiber parks for a moment and asks again, a little later each time.",
             lines=["LOCK_EX"], at={"A": ("park", 0)}, show=("again",)),
        Step("The thread runs other requests in the meantime.",
             clock="1 s", at={"B": ("t1", 0)}),
        Step("The cron job is done. The fiber's next try gets the lock, 16 ms later at most, and it writes.",
             lines=["writeReport"], clock="3 s", at={"B": ("t1", 4, "done"), "C": ("-",), "A": ("t1", 0)}, show=("got",)),
        Step("A record lock of `fcntl()` and a System V semaphore wait the same way, and a request that gives up at its deadline leaves nothing behind. `fsync()` and `fdatasync()` have nothing to ask again: Go makes those calls while the fiber waits.",
             lines=["return Response::text"], at={"A": ("t1", 3, "done")}),
    ],
)

DEADLINE = Scene(
    id="nonblocking-deadline",
    title="A deadline ends the wait, and the old answer is never read",
    code=[("server.php", "php", """$http->get('/item', function ($r, $ctx) use ($cache) {
    try {
        $v = $ctx->withTimeout(0.5)->run(
            fn () => $cache->get('slow'));
    } catch (DeadlineExceeded) {
        return Response::text('later', 503);
    }
    return Response::json($v);
});
""")],
    lanes=[Lane("t1", "PHP thread 1", "php"),
           Lane("park", "Parked on thread 1", "wait", "under a 0.5 s deadline"),
           Lane("srv", "memcached server", "queue", "still working on it")],
    tokens=[Tok("A", "req A", 0), Tok("R", "late answer", 6, True)],
    marks=[Mark("left", "0.5 s left", "park", 2.4, "gold"),
           Mark("over", "the context ended", "park", 2.4, "red"),
           Mark("throw", "DeadlineExceeded", "t1", 2.4, "red"),
           Mark("shut", "socket shut down", "srv", 3.2, "red")],
    steps=[
        Step("The call runs under a context with half a second left. Its wait parks the fiber as always.",
             lines=["withTimeout(0.5)", "$cache->get"], clock="0 s", at={"A": ("park", 0)}, show=("left",)),
        Step("Half a second passes and no answer has come. The context ends and wakes the fiber.",
             lines=["withTimeout(0.5)"], clock="0.5 s", at={"A": ("park", 0, "queued")}, show=("over",)),
        Step("The library's call fails, and `DeadlineExceeded` is thrown in your code. The request answers without the value, on time.",
             lines=["catch (DeadlineExceeded)", "'later', 503"], at={"A": ("t1", 0)}, show=("throw",)),
        Step("Cairo also shuts the library's socket down. The server is still working on the old question, and its late answer would otherwise be read as the answer to the next call.",
             clock="0.8 s", at={"A": ("t1", 3, "done"), "R": ("srv", 1, "fail")}, show=("shut",)),
        Step("So the connection's next call fails cleanly instead of returning someone else's data. The same holds for a stream, a database connection and a socket of ext-sockets: open a new one for what follows.",
             at={"R": ("-",)}),
    ],
)

FIND = Scene(
    id="nonblocking-find",
    title="Finding the call that blocks, and listing it",
    code=[("server.php", "php", """Config::detectBlocking(0.1);
Config::blocking(['sockets']);      // taken out in step 5

$http->get('/feed', function () use ($sock) {
    socket_write($sock, "next\\n");
    return Response::text(socket_read($sock, 4096));
});
""")],
    lanes=[Lane("go", "Go · watches each thread", "go"),
           Lane("t1", "PHP thread 1", "php"),
           Lane("park", "Parked on thread 1", "wait"),
           Lane("log", "Log", "queue")],
    tokens=[Tok("A", "feed", 0), Tok("B", "req B", 1)],
    marks=[Mark("over", "busy past 0.1 s", "go", 2.6, "red"),
           Mark("line", "function=socket_read extension=sockets", "log", 2.3, "gold"),
           Mark("fix", "listed: the wait parks", "park", 2.6, "nile")],
    steps=[
        Step("`socket_read()` waits for its peer. `blocking()` took ext-sockets off Cairo's list here, so it stands for an extension that is not listed: the wait holds the thread.",
             lines=["socket_read"], clock="0 ms", at={"A": ("t1", 0, "block")}, held=("t1",)),
        Step("B arrives for the same thread and has to wait behind it.",
             clock="50 ms", at={"B": ("t1", 1, "queued")}, held=("t1",)),
        Step("Go sees the thread busy past the threshold. The time went by inside one of the C library's waiting calls, so Cairo knows which PHP function made it.",
             lines=["detectBlocking(0.1)"], clock="100 ms", show=("over",), held=("t1",), lit=("go",)),
        Step("The log names the function, its extension and the call. For an extension of your own, that name is what goes in `nonBlocking()`.",
             clock="300 ms", at={"A": ("go", 0, "done"), "B": ("go", 1, "done")}, show=("line",)),
        Step("With ext-sockets on the list again, the same read parks its fiber and B runs at once. Nothing is logged, because nothing held the thread.",
             lines=["blocking(['sockets'])"], clock="0 ms", at={"A": ("park", 0), "B": ("t1", 0)}, show=("fix",)),
    ],
)

SCENES = [FPM, SHARED, KINDS, HOW, TURNS, CONCURRENT, CHILD, LOCK, DEADLINE, FIND]
