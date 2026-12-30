"""Illustrations of the two levels of a listed extension: taking turns and concurrent, what each costs, when the difference shows, and a lock that outlives a call."""
from ill import Lane, Mark, Scene, Step, Tok

COMPARE = Scene(
    id="levels-compare",
    title="The same three requests, taking turns and concurrent",
    code=[("server.php, taking turns", "php", """Config::nonBlocking(['memcached']);
"""),
          ("server.php, concurrent", "php", """Config::nonBlocking(['memcached'], concurrent: true);
"""),
          ("the handler, the same for both", "php", """$http->get('/report', function () {
    $cache = new Memcached();   // its own connection
    $cache->addServer('cache', 11211);
    return Response::json($cache->get('report'));
});
""")],
    lanes=[Lane("gate", "Taking turns · at the gate", "queue", "waits for its turn"),
           Lane("in1", "Taking turns · inside memcached", "wait", "one fiber of the thread"),
           Lane("in2", "Concurrent · inside memcached", "wait", "several fibers at once")],
    tokens=[Tok("A", "req A", 0), Tok("B", "req B", 1), Tok("C", "req C", 2),
            Tok("X", "req X", 3), Tok("Y", "req Y", 4), Tok("Z", "req Z", 5)],
    marks=[Mark("all", "all three after 300 ms", "in2", 3.6, "nile"),
           Mark("last", "the last one after 900 ms", "gate", 2.6, "gold"),
           Mark("free", "the thread is free in both", "gate", 2.6, "nile")],
    steps=[
        Step("Six requests ask memcached for a report that takes 300 ms. A, B and C run where memcached takes turns: A is inside, B and C wait at the gate. X, Y and Z run where it is concurrent: all three are inside at once.",
             lines=["nonBlocking(['memcached']);", "concurrent: true", "$cache->get"], clock="0 ms",
             at={"A": ("in1", 0, "wait"), "B": ("gate", 0, "wait"), "C": ("gate", 1, "wait"),
                 "X": ("in2", 0, "wait"), "Y": ("in2", 1, "wait"), "Z": ("in2", 2, "wait")}),
        Step("After 300 ms the server has answered. Concurrent, that is all three requests. Taking turns, it is A alone, and now B goes in.",
             clock="300 ms",
             at={"A": ("in1", 2, "done"), "B": ("in1", 0, "wait"), "C": ("gate", 0, "wait"),
                 "X": ("in2", 0, "done"), "Y": ("in2", 1, "done"), "Z": ("in2", 2, "done")}, show=("all",)),
        Step("B is answered at 600 ms, and C goes in.",
             clock="600 ms", at={"B": ("in1", 3, "done"), "C": ("in1", 0, "wait")}),
        Step("C is answered at 900 ms. Three calls of 300 ms, one after the other, are 900 ms. That is the whole difference between the two levels: how long calls into this one extension wait for each other.",
             clock="900 ms", at={"C": ("in1", 4, "done")}, show=("last",)),
        Step("What does not differ: in both rows the thread was never held, and every request that does not use memcached ran at once. Taking turns only makes this extension's calls queue.",
             show=("free",)),
    ],
)

WHEN = Scene(
    id="levels-when",
    title="When taking turns costs nothing, and when it costs a lot",
    code=[("server.php", "php", """Config::nonBlocking(['memcached']);   // takes turns

$http->get('/user', function () use ($cache) {
    return Response::json($cache->get('user')); // 1 ms
});
$http->get('/report', function () use ($cache) {
    return Response::json($cache->get('big'));  // 300 ms
});
""")],
    lanes=[Lane("t1", "PHP thread 1", "php"),
           Lane("gate", "At the gate of memcached", "queue", "waits for its turn"),
           Lane("in", "Inside memcached", "wait", "one fiber of the thread")],
    tokens=[Tok("A", "user", 0), Tok("B", "user", 1), Tok("C", "report", 3), Tok("D", "report", 4), Tok("E", "report", 5)],
    marks=[Mark("open", "the gate is open: nobody waited", "gate", 2, "nile"),
           Mark("queue", "a queue builds behind a slow call", "gate", 3.1, "red"),
           Mark("rule", "time of one call x calls a second", "in", 2.8, "gold")],
    steps=[
        Step("A call that takes a millisecond is inside the extension for a millisecond. A asks for a user at 0 ms.",
             lines=["get('user')"], clock="0 ms", at={"A": ("in", 0, "wait")}),
        Step("A is answered at 1 ms. B arrives at 4 ms and finds the gate open. Fast calls rarely meet, so taking turns costs nothing you could measure, and `concurrent: true` would gain nothing.",
             lines=["get('user')"], clock="4 ms", at={"A": ("t1", 3, "done"), "B": ("in", 0, "wait")}, show=("open",)),
        Step("A call that waits long is another matter. C asks for a report that takes 300 ms.",
             lines=["get('big')"], clock="10 ms", at={"B": ("t1", 4, "done"), "A": ("-",), "C": ("in", 0, "wait")}),
        Step("D and E arrive while C waits, and stand at the gate with nothing to do. The last of them is answered after 900 ms. This is where `concurrent: true` pays: slow calls, made by many requests.",
             lines=["get('big')"], clock="50 ms", at={"B": ("-",), "D": ("gate", 0, "wait"), "E": ("gate", 1, "wait")}, show=("queue",)),
        Step("A rule of thumb: multiply the time of one call by the calls a thread makes in a second. 2 ms x 100 is 0.2, and the gate is mostly open. 300 ms x 5 is 1.5: more than fits, the queue grows, and deadlines end the requests at its back.",
             show=("rule",)),
    ],
)

MIXED = Scene(
    id="levels-mixed",
    title="One function at a level of its own",
    code=[("server.php", "php", """Config::nonBlocking(['sockets']);    // takes turns
Config::nonBlocking(['sockets:socket_read'],
    concurrent: true);                // this one does not

socket_write($socket, $question);
$answer = socket_read($socket, 4096);   // the long wait
""")],
    lanes=[Lane("gate", "At the gate of ext-sockets", "queue", "waits for its turn"),
           Lane("in", "Inside ext-sockets, taking turns", "wait", "socket_write() and the rest"),
           Lane("own", "Inside socket_read()", "wait", "concurrent: no gate")],
    tokens=[Tok("A", "read", 0), Tok("B", "read", 1), Tok("C", "write", 3), Tok("D", "write", 4)],
    marks=[Mark("both", "both wait at once, a socket each", "own", 3, "nile"),
           Mark("turn", "the rest still takes turns", "gate", 2.4, "gold"),
           Mark("order", "either order of the two lines", "in", 2.8, "muted")],
    steps=[
        Step("An entry can name one function. Here ext-sockets takes turns, and `socket_read()`, the call that waits long, is concurrent.",
             lines=["nonBlocking(['sockets']);", "sockets:socket_read", "concurrent: true"]),
        Step("A and B call `socket_read()`, each on a socket of its own. They follow the function's own entry: both wait at once, and no gate is in their way.",
             lines=["socket_read($socket"], clock="0 ms", at={"A": ("own", 0, "wait"), "B": ("own", 1, "wait")}, show=("both",)),
        Step("C and D call `socket_write()`, which no entry names. It follows the extension's entry: C is inside, and D waits for its turn.",
             lines=["socket_write"], clock="1 ms", at={"C": ("in", 0, "wait"), "D": ("gate", 0, "wait")}, show=("turn",)),
        Step("The entry that names a function always counts for that function. Which of the two lines comes first makes no difference.",
             lines=["nonBlocking(['sockets']);", "sockets:socket_read"], show=("order",)),
        Step("Use it for the one call of an extension that waits long, when you know that call keeps nothing across its wait and each fiber has a connection of its own. The other functions still never overlap each other.",
             clock="", at={"A": ("own", 3, "done"), "B": ("own", 4, "done"), "C": ("in", 3, "done"), "D": ("in", 0, "wait")}),
    ],
)

LOCK = Scene(
    id="levels-lock",
    title="Taking turns, and a lock that outlives a call",
    code=[("server.php", "php", """Config::nonBlocking(['pdo:sqlite']);   // takes turns
"""),
          ("request A", "php", """$db->beginTransaction();   // takes the write lock
$rate = $rates->fetch();   // an HTTP call, 300 ms
$db->exec($insert);
$db->commit();
"""),
          ("request B, on the same thread", "php", """$db->exec($update);        // needs the write lock
""")],
    lanes=[Lane("t1", "PHP thread 1", "php", "A's HTTP call waits here"),
           Lane("gate", "At the gate of SQLite", "queue", "waits for its turn"),
           Lane("in", "Inside SQLite", "wait", "one fiber of the thread")],
    tokens=[Tok("A", "req A", 0), Tok("B", "req B", 1)],
    marks=[Mark("holds", "A holds the write lock", "t1", 2.4, "gold"),
           Mark("for", "waits for A's lock", "in", 2.4, "gold"),
           Mark("both", "each waits for the other", "gate", 2.6, "red"),
           Mark("late", "2 s, where 0.4 s would do", "in", 2.4, "red"),
           Mark("out", "concurrent: B waits 300 ms", "in", 2.6, "nile")],
    steps=[
        Step("A begins a transaction, which takes the database's write lock. That call returns, so nobody is inside the extension. A goes on to an HTTP call and waits for it.",
             lines=["beginTransaction", "$rates->fetch"], clock="0 ms", at={"A": ("t1", 0, "wait")}, show=("holds",)),
        Step("B, on the same thread, writes to the database. The lock is A's, so B waits for it inside the extension, where SQLite asks again until its busy timeout.",
             lines=["$db->exec($update)"], clock="50 ms", at={"B": ("in", 0, "wait")}, show=("holds", "for")),
        Step("A's HTTP call is done. A wants to write and commit, but B is inside, so A waits at the gate. Now A waits for B to come out, and B waits for A to commit.",
             lines=["$db->exec($insert)"], clock="300 ms", at={"A": ("gate", 0, "wait")}, show=("both",)),
        Step("Nothing moves until B's timeout ends its call. B fails with `database is locked` after 2 s, and only then can A commit.",
             lines=["$db->commit"], clock="2 s", at={"B": ("t1", 3, "fail"), "A": ("t1", 4, "done")}, show=("late",)),
        Step("Taking turns orders calls, and this lock outlives a call. Keep other waits out of a transaction, or make the driver `concurrent: true` with a connection for each request: there B simply waits its 300 ms.",
             lines=["nonBlocking(['pdo:sqlite'])"], clock="", at={"A": ("t1", 3, "done"), "B": ("in", 0, "wait")}, show=("out",)),
    ],
)

SCENES = [COMPARE, WHEN, MIXED, LOCK]
