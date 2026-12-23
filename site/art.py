"""Inline SVG for the Cairo site: icons and feature cards."""

_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{}</svg>'

ICONS = {
    "arrow": '<path d="M5 12h14M13 6l6 6-6 6"/>',
    "bolt": '<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>',
    "github": '<path fill="currentColor" stroke="none" d="M12 2a10 10 0 0 0-3.16 19.49c.5.09.68-.22.68-.48v-1.7c-2.78.6-3.37-1.34-3.37-1.34-.45-1.16-1.1-1.47-1.1-1.47-.9-.62.07-.6.07-.6 1 .07 1.53 1.03 1.53 1.03.9 1.52 2.34 1.08 2.91.83.09-.65.35-1.09.63-1.34-2.22-.25-4.55-1.11-4.55-4.94 0-1.09.39-1.98 1.03-2.68-.1-.25-.45-1.27.1-2.64 0 0 .84-.27 2.75 1.02a9.6 9.6 0 0 1 5 0c1.91-1.3 2.75-1.02 2.75-1.02.55 1.37.2 2.39.1 2.64.64.7 1.03 1.59 1.03 2.68 0 3.84-2.34 4.69-4.57 4.93.36.31.68.92.68 1.85v2.75c0 .27.18.58.69.48A10 10 0 0 0 12 2z"/>',
    "menu": '<path d="M4 6h16M4 12h16M4 18h16"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
    "theme": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    "edit": '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="m13.5 6.5 4 4"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.6 3.8 5.6 3.8 9s-1.3 6.4-3.8 9c-2.5-2.6-3.8-5.6-3.8-9S9.5 5.6 12 3z"/>',
    "swap": '<path d="M4 8h14l-4-4M20 16H6l4 4"/>',
    "code": '<path d="m8 8-4 4 4 4M16 8l4 4-4 4M13.5 5l-3 14"/>',
    "hook": '<path d="M9 3v10a4 4 0 0 0 8 0v-2"/><path d="m14 13 3-3 3 3"/>',
    "branch": '<circle cx="6" cy="5" r="2"/><circle cx="6" cy="19" r="2"/><circle cx="18" cy="9" r="2"/><path d="M6 7v10M18 11c0 4-6 3-11 6"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "cpu": '<rect x="6" y="6" width="12" height="12" rx="2"/><rect x="9.5" y="9.5" width="5" height="5"/><path d="M9 2v3M15 2v3M9 19v3M15 19v3M2 9h3M2 15h3M19 9h3M19 15h3"/>',
    "db": '<ellipse cx="12" cy="5.5" rx="7" ry="2.5"/><path d="M5 5.5v13c0 1.4 3.1 2.5 7 2.5s7-1.1 7-2.5v-13M5 12c0 1.4 3.1 2.5 7 2.5s7-1.1 7-2.5"/>',
    "layers": '<path d="m12 3 9 5-9 5-9-5z"/><path d="m3 13 9 5 9-5"/>',
    "zap": '<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>',
    "shield": '<path d="M12 3 4 6v6c0 4.5 3.4 8 8 9 4.6-1 8-4.5 8-9V6z"/><path d="m9 12 2 2 4-4"/>',
    "pulse": '<path d="M3 12h4l3-7 4 14 3-7h4"/>',
    "box": '<path d="m12 2 9 5v10l-9 5-9-5V7z"/><path d="m3 7 9 5 9-5M12 12v10"/>',
    "lock": '<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/>',
}


def icon(name: str) -> str:
    return _ICON.format(ICONS[name])


# What the binary is made of: the first section after the hero.
INSIDE = [
    ("code", "PHP itself", "PHP 8.3 to 8.6, thread-safe, with opcache and the usual extensions built in. <code>cairo php</code> is its command line. No PHP on the machine, no PHP-FPM.", "install", "Install"),
    ("globe", "Servers", "A full PHP application server: HTTP/2, HTTPS with automatic certificates, gRPC, WebSockets and Server-Sent Events. No nginx or PHP-FPM in front.", "http-server", "HTTP server"),
    ("layers", "A scheduler", "Each request runs in its own fiber. A wait suspends that fiber alone and the thread runs the others. Time slices keep one heavy request from holding the rest.", "how-it-works", "How it works"),
    ("branch", "A concurrency library", "<code>async()</code>, <code>await()</code>, channels, <code>select()</code>, deadlines, connection pools and <code>offload()</code> for CPU work.", "concurrency", "Concurrency API"),
    ("box", "The command line", "<code>cairo</code> installs the runtime an app pins, serves it, runs its commands and workers, adds extensions and builds its binary.", "cairo-cli", "The cairo CLI"),
    ("zap", "Go and Rust", "Functions and whole routes of your app in Go or Rust, compiled into the same binary and called from PHP as PHP functions.", "native-functions", "Native functions"),
]

CARDS = [
    ("globe", "HTTP, HTTP/2, HTTPS", "Routes and middleware declared in PHP, served by Go's net/http. Let's Encrypt certificates on their own, limits on every body and every write.", "http-server", "HTTP server"),
    ("swap", "gRPC, no protoc", "Unary and streaming calls, health and reflection. <code>cairo gen</code> writes typed classes, a service interface and a client.", "grpc", "gRPC"),
    ("pulse", "Real time", "Server-Sent Events, WebSockets with topics, and a Mercure hub in the binary. A listener costs Go, not a PHP thread.", "websockets", "WebSockets and topics"),
    ("clock", "Reload, no dropped request", "<code>--watch</code> in development, a signal in production: threads are replaced a quarter at a time.", "reload", "Reloading the code"),
    ("shield", "Built to be watched", "Prometheus metrics, health probes, OpenTelemetry traces, and a log that names slow requests and what blocks.", "observability", "Observability"),
    ("bolt", "Cached and compressed", "<code>->cache()</code> answers repeated requests from Go without PHP, and <code>compress()</code> sends zstd, gzip or Brotli while the thread moves on.", "response-cache", "Response cache"),
    ("cpu", "Time slices", "A request that computes for 5 ms gives way to the other requests of its thread and goes on after them. On by default, with nothing to set.", "time-slices", "Time slices"),
    ("hook", "Overload", "Given more requests than it can run, Cairo serves the newest first once the oldest is old, so most clients are still answered in time. <code>maxQueueWait()</code> refuses the rest with a 503.", "overload", "Overload"),
    ("lock", "Supervision", "A fatal error ends one PHP thread, not the server. Its requests get a 500, a fresh thread takes its place, and the others serve on.", "supervision", "Thread supervision"),
]


def cards_html(cards=None) -> str:
    out = []
    for ic, title, text, page, link in cards or CARDS:
        out.append(f'<article class="card"><div class="ic">{icon(ic)}</div><h3>{title}</h3><p>{text}</p>'
                   f'<a href="docs.html#{page}">{link} →</a></article>')
    return "".join(out)
