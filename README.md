# Cairo documentation

User documentation for [Cairo](https://github.com/cairophp/cairo), a PHP
application server written in Go: you declare HTTP and gRPC servers in PHP,
and Go does the serving. Every request runs in its own PHP Fiber, and a
fiber that waits leaves its thread to the others, so one PHP thread can hold
thousands of requests at once.

New to Cairo? Start with the [Guides](guides/README.md): hands-on
tutorials that build a service step by step, from your first app to a
gRPC service, a Laravel or Symfony app and a server in production. The
pages below are the reference: every feature, its options and its limits.

These pages describe the `main` branch of Cairo;
[CHANGELOG.md](https://github.com/cairophp/cairo/blob/main/CHANGELOG.md) says
which release has what. Paths such as `examples/greeter` are in the Cairo
repository.

For coding agents, the site has every page as Markdown: the index is
[llms.txt](https://cairophp.github.io/docs/llms.txt) and all pages in one
file [llms-full.txt](https://cairophp.github.io/docs/llms-full.txt). In an
app, `cairo skills publish` writes skills with these pages, of the release
the binary is, where Claude Code, Codex, Copilot, Cursor and Gemini CLI find
them ([`cairo skills publish`](command-line.md#cairo-skills-publish)).

## Start

- [Install, supported platforms and known limitations](install.md)
- [The cairo CLI: set an app up, run it, upgrade it and build its image](cairo-cli.md)
- [cairo.yml: an app's settings in one file](configuration.md)
- [Docker: the official image](docker.md)
- [Adding PHP extensions: the native image and static builds](extensions.md)
- [Programs: `cairo run`, for a script or a server that a PHP file starts itself](programs.md)
- [How it works](how-it-works.md)
- [How Cairo works, animated: a request through the whole process](https://cairophp.github.io/docs/how-cairo-works.html)
- [Stability: what a release may change](stability.md)
- [Upgrading to 0.21](upgrading.md)

## API

- [PHP API: every class and function](api.md)
- [Command line: `cairo run`, `serve`, `php`, `gen`, `funcs`, `skills`, `admin` and the environment](command-line.md)

## Serving

- [HTTP server: timeouts, bodies, uploads and headers](http-server.md)
- [HTTPS and HTTP/2](https.md)
- [gRPC](grpc.md)
- [Middleware](middleware.md)
- [Response cache](response-cache.md)
- [Compression: zstd, Brotli and gzip](compression.md)
- [Streamed answers, Server-Sent Events and files](streaming.md)
- [WebSockets and topics](websockets.md)
- [TLS for outgoing connections](tls.md)

## Concurrency

- [Concurrency in each mode](modes.md)
- [Blocking, in pictures](blocking-in-pictures.md)
- [Context and deadlines](context.md)
- [Concurrency API](concurrency.md)
- [Request state: Context values](context-values.md)
- [Request-local statics](request-local.md)
- [Runtime hooks](runtime-hooks.md)
- [Extensions and other waits without a hook](nonblocking.md)
- [Which level each extension can take](extension-levels.md)
- [Time slices](time-slices.md)
- [Finding blocking code](blocking.md)
- [Finding races](races.md)
- [Slow request log](slow-requests.md)
- [Heavy routes](heavy-routes.md)

## Data and I/O

- [MySQL and MariaDB, and a recommended setting](mysql.md)
- [PostgreSQL](postgresql.md)
- [Connection pools](pools.md)
- [Cairo\Net](net.md)

## Native code

- [Native functions: Go code that PHP calls, and PHP code that Go calls](native-functions.md) (0.14, as PHP functions from 0.15)
- [Native functions in Rust](native-functions-rust.md) (0.15)
- [Native routes: HTTP routes that Go or Rust answers](native-routes.md)
- [The wire format between Go and PHP](wire-format.md)

## Running applications

- [PHP command line: artisan, bin/console and Composer on the Cairo binary](cli.md)
- [Isolated mode](isolated-mode.md)
- [Classic mode: WordPress and other script apps](classic.md)
- [Frameworks: PSR-15, Symfony and Laravel](frameworks.md)
- [Compatibility: the apps and frameworks tested on Cairo](compatibility.md)
- [Reloading the code: `--watch` and the reload signal](reload.md)
- [The admin API: status, reload, drain, stop and logs of a running server](admin-api.md)
- [Thread supervision](supervision.md)
- [Overload: more requests than the server can run](overload.md)
- [Metrics, health probes and tracing](observability.md)
- [Datadog and other tracing extensions](datadog.md)

## Tooling

- [IDE and static analysis](ide.md)
- [Building Cairo, PHP settings and the static binary](building.md)

## Changing these pages

A user-facing change in Cairo (a new or changed `Cairo\` API, CLI flag,
install step or limitation) comes with a change here: open a pull request in
this repository and link it from the Cairo pull request.

These pages are also the website. `site/build.py` turns them into the landing
page and the docs site, with two tabs: Guides, the pages listed in
[guides/README.md](guides/README.md), and Reference, the pages listed above. It also writes them as Markdown for coding agents
(`site/agents.py`: `llms.txt`, `llms-full.txt` and `md/`, where an
illustration is its code and its steps as text), which cairophp/cairo copies
into the skills of `cairo skills publish`. So write a page that reads on its
own without its illustration, and keep the steps of an illustration complete
sentences.
`.github/workflows/site.yml` publishes the result with GitHub Pages on every
push to `main`. A page appears there once it is in one of the two lists, and
its file name must be unique across both folders: it is the page's address
on the site. To build the site yourself:

```sh
pip install -r site/requirements.txt
python3 site/build.py .        # writes site/out/pages/
```

A language other than English is a folder named for its code (`ar/` for
Arabic), with the same file names as the English pages and its own
`README.md` and `guides/README.md` lists, naming the same pages in the same
order: the build fails when they differ. A page that is not translated yet is
shown in English. A translation changes the prose only: code blocks, commands
and the names of the files they link to stay as they are.

A guide is a tutorial that builds something from an empty folder, and every
command and line of code in it has been run on the release it names. Its
code blocks start with the file's name (`<?php // server.php`), so a reader
knows where each one goes.

[api.md](api.md) is generated from the stubs of a release:
`python3 site/api.py path/to/stubs/cairo.php v0.21.2 > api.md`.

A line `<!-- illustration: name -->` in a page shows an animated illustration
there on the site (GitHub shows nothing): the code on the left and what Cairo
does with it on the right, one step at a time. The illustrations are data in
`site/scenes_modes.py`, `site/scenes_core.py`, `site/scenes_ext.py` and
`site/scenes_blocking.py`; the
build fails when a page names one that does not exist, or a step names a code
line that is not in its code.
