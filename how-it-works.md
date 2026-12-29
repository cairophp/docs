# How it works

[How Cairo works, animated](https://cairophp.github.io/docs/how-cairo-works.html)
follows a request through the whole process step by step, with the file
behind each step: the start-up, the crossings between Go and PHP, the three
modes and the non-blocking layers. This page is the short version.

It describes a `server.php` that returns a `Cairo\App`. A
[program](programs.md) (`cairo run`) differs in its first two steps: its
file runs once, on a thread of its own, and at its first `serve()` each
request thread gets a copy of its handlers instead of running the file.
From step 3 on both are the same.

<!-- illustration: journey -->

1. **Declare.** `cairo serve server.php` runs the file once. `App`, `http()`,
   `get()`, `grpc()` and `service()` only record a description of the servers,
   which goes to Go.
2. **Serve.** Go opens the listeners, builds the router and compiles the
   `.proto` files (no `protoc` needed). It starts the PHP request threads and
   the offload threads; each runs `server.php` again to build its own handlers.
   An offload thread does so when its first job comes, unless the app names
   how many it wants: an app that never calls `offload()` boots on its
   request threads alone. All of them work in the directory `cairo serve`
   was started in, so `getcwd()` and a relative name mean the same in
   `server.php`, in a request and in an offload job (in releases after
   0.20.0; up to 0.20.0 the request and offload threads worked in a
   temporary directory of Cairo's). A [script of classic mode](classic.md)
   works in its own directory. Name the app's files from `__DIR__`, and
   where the server is started makes no difference.
3. **One request, one fiber.** Go accepts a request and sends it to a request
   thread: one that is running PHP and will take it within microseconds when
   there is one, else the least busy (the fewest requests in flight, passing
   over a thread whose PHP has run one fiber for 5 ms or more without
   pausing). There it starts in a new Fiber, and when the handler waits, only
   that fiber suspends.
   - **Waits that need nothing of Go stay on the PHP thread.** The thread
     keeps the timers of `Cairo\sleep()`, channels and `select()` itself, and
     watches the sockets of PHP's own functions (streams, PDO MySQL, curl,
     PDO PostgreSQL's libpq) in an epoll of its own. No goroutine is
     involved, and a sleep or a hand-over between two fibers costs about a
     microsecond.
   - **What Cairo does in Go runs there for the length of the operation**:
     the gRPC client, `Cairo\Net`, DNS, connects and TLS. The operation gets
     a goroutine and the request's `context.Context`, narrowed to the deadline of the context that asked,
     and its result wakes the fiber. The goroutine that finished an operation
     looks out for the thread's next one for 20 µs before it sleeps, so a
     fiber that calls Go again finds it awake: such a call costs about 2 µs
     on top of its own work, where two sleeping sides cost about 50.
   - `Cairo\async()` starts a child fiber on the same thread, with a child
     context. Both are PHP alone: Go has no goroutine and no context for a
     fiber.
   - A thread with nothing to run sleeps, and Go wakes it when it queues a
     request or a result for it. Neither side calls the other for that.

<!-- illustration: waits -->

4. **CPU work.** `Cairo\offload('fn', ...$args)` runs a function on the offload
   pool, so a heavy computation never stalls the fibers on a request thread.
   Code cannot move between PHP threads, so pass a function name or
   `[Class::class, 'staticMethod']`, with serializable arguments, or a
   `Cairo\OffloadTask` object: it is serialized with its input, and its
   `run()` runs on an offload thread (`offload(new Thumbnail($path, 200))`).
   The job goes from its request thread straight to the offload thread with
   the least to do, and its result straight back; an empty job takes about
   35 µs when it finds the other thread asleep, and a few microseconds when
   jobs follow one another, so `offload()` is for work that takes longer
   than that.
   A job that throws raises `Cairo\OffloadException` naming the original
   exception class. So does a result that cannot be serialized, and a job
   whose offload thread stopped while it ran.

<!-- illustration: offload -->
