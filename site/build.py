#!/usr/bin/env python3
"""Builds the Cairo landing page, docs site and logo sheet.

Usage: python3 build.py DOCS_CHECKOUT [pyramid|tower]

Reads the Markdown pages of cairophp/docs and src/, and writes two copies:
  out/pages/     full HTML documents for GitHub Pages
  out/artifact/  the same, with index.html as a body fragment for a claude.ai Artifact
The second argument picks the logo used on the pages (default: pyramid).
Needs mistune 3 and Pygments.
"""
import html
import json
import os
import re
import sys
from pathlib import Path

import mistune
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name, PhpLexer
from pygments.util import ClassNotFound

import art
import ill
import scenes_blocking
import scenes_core
import scenes_ext
import scenes_levels
import scenes_modes

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
RELEASE = "v0.11.0"
SCENES = {sc.id: sc for sc in scenes_modes.SCENES + scenes_core.SCENES + scenes_ext.SCENES + scenes_blocking.SCENES + scenes_levels.SCENES}
FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com">'
         '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
         '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Geist:wght@400;500;550;600;650;700'
         '&family=Geist+Mono:wght@400;500;600&display=swap">')
FMT = HtmlFormatter(nowrap=True)


def hl(src: str, lang: str) -> str:
    try:
        lexer = PhpLexer(startinline=not src.startswith("<?php")) if lang == "php" else get_lexer_by_name(lang)
    except ClassNotFound:
        return html.escape(src)
    return highlight(src, lexer, FMT)


def code_block(src: str, lang: str = "") -> str:
    lang = (lang or "").strip().split()[0] if lang and lang.strip() else ""
    body = hl(src, lang) if lang else html.escape(src)
    label = f'<span class="lang">{html.escape(lang)}</span>' if lang else ""
    return (f'<div class="codeblock">{label}<button type="button" class="copy">Copy</button>'
            f'<pre class="hl"><code>{body}</code></pre></div>')


def slug(text: str) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", "", text)).lower()
    return re.sub(r"[^\w\- ]", "", text).strip().replace(" ", "-")


class Renderer(mistune.HTMLRenderer):
    def __init__(self, page: str):
        super().__init__(escape=False)
        self.page = page
        self.folder = "."

    def block_code(self, code, info=None):
        return code_block(code, info)

    def heading(self, text, level, **attrs):
        if level == 1:
            return f"<h1>{text}</h1>\n"
        hid = f"{self.page}--{slug(text)}"
        return f'<h{level} id="{hid}">{text}<a class="anchor" href="#{hid}" aria-label="Link to this section">#</a></h{level}>\n'

    def table(self, text):
        return f'<div class="table-scroll"><table>{text}</table></div>\n'

    def link(self, text, url, title=None):
        if re.fullmatch(r"#[\w-]+", url):  # a section of this page
            return super().link(text, f"#{self.page}--{url[1:]}", title)
        return super().link(text, page_link(url, self.folder), title)


def page_link(url: str, folder: str) -> str:
    """A link between two Markdown pages, as an address of the one-page site.

    Guides live in guides/ and the reference at the top, so a guide links to
    a reference page as ../x.md and a reference page to a guide as guides/x.md.
    A page's address is its file name, which is unique across both folders.
    """
    m = re.fullmatch(r"((?:\.\./)?(?:guides/)?)([A-Za-z0-9-]+)\.md(?:#([\w-]+))?", url)
    if not m:
        return url
    where = os.path.normpath(os.path.join(folder, m.group(1))).replace("\\", "/")
    name = m.group(2)
    if name == "README":
        name = "guides" if where == "guides" else "overview"
    return f"#{name}" + (f"--{m.group(3)}" if m.group(3) else "")


def render(md_text: str, page: str, folder: str = ".") -> str:
    r = Renderer(page)
    r.folder = folder
    return mistune.create_markdown(renderer=r, plugins=["table"])(md_text)


def load_nav(index: Path):
    """Returns the text of a list page and its groups [(group, [(id, title)])]."""
    text = index.read_text().split("## Changing these pages")[0]
    groups, current = [], None
    for line in text.splitlines():
        if line.startswith("## "):
            current = (line[3:].strip(), [])
            groups.append(current)
        m = re.match(r"- \[(.+?)\]\(([a-z0-9-]+)\.md\)", line)
        if m and current:
            current[1].append((m.group(2), m.group(1)))
    return text, groups


def fix_source(page: str, text: str) -> str:
    # install.md still names v0.2.0; the README of cairophp/cairo and the latest release say the latest release.
    return text.replace("v0.2.0", RELEASE) if page == "install" else text


def logo_svg(name: str) -> str:
    svg = (SRC / "logos" / f"{name}.svg").read_text()
    svg = re.sub(r"<metadata>.*?</metadata>", "", svg, flags=re.S)  # provenance data the file store adds
    svg = svg.replace(' xmlns:c2pa="http://c2pa.org/manifest"', "")
    svg = re.sub(r"<!--.*?-->\s*", "", svg, flags=re.S)
    svg = re.sub(r"<title>.*?</title>\s*", "", svg)
    svg = svg.replace('role="img" aria-label="Cairo"', 'aria-hidden="true" focusable="false"')
    return " ".join(svg.split())


GROUP_ICONS = {"Start here": "bolt", "Build services": "box", "Run your framework": "layers", "Production": "shield",
               "Start": "bolt", "API": "code", "Serving": "globe", "Concurrency": "branch", "Data and I/O": "db",
               "Running applications": "cpu", "Tooling": "edit"}
TABS = (("guides", "Guides"), ("reference", "Reference"))


def inline(title: str) -> str:
    """A nav title with its `code` spans."""
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", html.escape(title))


def plain_text(body: str) -> str:
    text = re.sub(r"</(p|li|h\d|pre|td|th|tr|ul|ol)>|<br\s*/?>|\n", " ", body)
    text = re.sub(r'<a class="anchor"[^>]*>#</a>|<button[^>]*>.*?</button>|<span class="lang">.*?</span>|<[^>]+>', "", text)
    return " ".join(html.unescape(text).split())


def build_docs(docs: Path, logo: str) -> str:
    guides_home, guide_groups = load_nav(docs / "guides" / "README.md")
    overview, ref_groups = load_nav(docs / "README.md")
    # (id, title, group, tab, source file, folder): each tab starts with its own home page
    order = [("guides", "Guides", "Guides", "guides", "guides/README.md", "guides")]
    order += [(p, t, g, "guides", f"guides/{p}.md", "guides") for g, items in guide_groups for p, t in items]
    order += [("overview", "Overview", "Reference", "reference", "README.md", ".")]
    order += [(p, t, g, "reference", f"{p}.md", ".") for g, items in ref_groups for p, t in items]
    seen = set()
    for pid, *_ in order:
        if pid in seen:
            sys.exit(f"build: two pages are named {pid}.md; a page's file name is its address on the site")
        seen.add(pid)

    sections, index = [], []
    for i, (pid, title, group, tab, src_name, folder) in enumerate(order):
        if pid == "guides":
            text = guides_home
        elif pid == "overview":
            text = overview
        else:
            text = fix_source(pid, (docs / src_name).read_text())
        body = render(text, pid, folder)
        tab_name = dict(TABS)[tab]
        index.append({"id": pid, "title": re.sub(r"`", "", title), "tab": tab_name, "text": plain_text(body)})
        body = ill.expand(body, SCENES, pid)
        same = [o for o in order if o[3] == tab]
        k = same.index(order[i])
        pager = '<nav class="pager" aria-label="Pages">'
        if k > 0:
            pager += f'<a class="prev" href="#{same[k - 1][0]}"><small>← Previous</small>{inline(same[k - 1][1])}</a>'
        if k + 1 < len(same):
            pager += f'<a class="next" href="#{same[k + 1][0]}"><small>Next →</small>{inline(same[k + 1][1])}</a>'
        pager += "</nav>"
        crumb = f"{tab_name} · {group}" if group != tab_name else tab_name
        sections.append(f'<article class="page" data-id="{pid}" data-tab="{tab}" data-src="{src_name}" '
                        f'data-title="{html.escape(re.sub(r"`", "", title))}">'
                        f'<p class="crumb">{html.escape(crumb)}</p>{body}{pager}</article>')

    nav = []
    for tab, home, home_title, groups in (("guides", "guides", "All guides", guide_groups),
                                          ("reference", "overview", "Overview", ref_groups)):
        parts = [f'<ul class="home"><li><a href="#{home}">{home_title}</a></li></ul>']
        for group, items in groups:
            links = "".join(f'<li><a href="#{pid}">{inline(t)}</a></li>' for pid, t in items)
            parts.append(f"<h4>{art.icon(GROUP_ICONS.get(group, 'bolt'))}{html.escape(group)}</h4><ul>{links}</ul>")
        nav.append(f'<div class="nav" data-tab="{tab}">{"".join(parts)}</div>')

    tabs = "".join(f'<a class="tab" data-tab="{t}" href="#{"guides" if t == "guides" else "overview"}">{n}</a>' for t, n in TABS)
    tpl = (SRC / "docs.html").read_text()
    for name in ("menu", "search", "github", "theme", "edit"):
        tpl = tpl.replace("{{ICON_%s}}" % name.upper(), art.icon(name))
    return (tpl.replace("{{LOGO}}", logo_svg(logo)).replace("{{NAV}}", "".join(nav)).replace("{{TABS}}", tabs)
               .replace("{{RELEASE}}", RELEASE).replace("{{PAGES}}", "".join(sections))
               .replace("{{INDEX}}", json.dumps(index, ensure_ascii=False).replace("</", "<\\/")))


BENCH = {  # requests/s, 2026-11-21, one machine: fullbench-2026-11-19/rerun-2026-11-21/README.md
    "servers": ["Cairo", "Swoole", "ReactPHP", "Amp", "FrankenPHP", "RoadRunner", "nginx + FPM"],
    "rows": {
        "hello": [49706, 153997, 34916, 13282, 11485, 11470, 10828],
        "json": [51162, 161837, 34030, 13672, 11353, 11478, 11395],
        "cpu": [3996, 5151, 4520, 3886, 2973, 3519, 3357],
        "sleep": [11990, 12129, 12127, 11064, 1968, 1933, 1939],
        "curl": [11267, 11010, 6381, 2612, 1890, 1857, 1839],
        "pgsql": [19033, 15058, 9684, 6574, 4944, 6484, 6370],
        "mysql": [26403, 37091, 8933, 3971, 6895, 9241, 7845],
    },
}


def bench_parts():
    head = "".join(f'<th scope="col"{" class=me" if s == "Cairo" else ""}>{html.escape(s)}</th>' for s in BENCH["servers"])
    rows = []
    for case, vals in BENCH["rows"].items():
        best = max(vals)
        cells = "".join(f'<td class="{"me " if i == 0 else ""}{"best" if v == best else ""}">{v:,}</td>' for i, v in enumerate(vals))
        rows.append(f"<tr><td>{case}</td>{cells}</tr>")
    sleep = BENCH["rows"]["sleep"]
    top = max(sleep)
    bars = "".join(
        f'<div class="bar{" me" if s == "Cairo" else ""}"><span>{html.escape(s)}</span>'
        f'<span class="track"><span class="fill" style="width:{v / top * 100:.1f}%"></span></span>'
        f'<span class="val">{v:,}</span></div>' for s, v in zip(BENCH["servers"], sleep))
    return head, "".join(rows), bars


CODE_HERO = """<?php // server.php
use Cairo\\App;
use Cairo\\Http\\{Request, Response};

$app = (new App())->threads(1);
$http = $app->http(':8080');

$http->get('/hello/{name}', fn (Request $req): Response =>
    Response::json(['hello' => $req->param('name')]));

$http->get('/slow', function (): Response {
    sleep(1);            // PHP's own sleep(): only this fiber waits
    return Response::json(['waited' => 1]);
});

return $app;
"""

# The examples are cut from the guides (guides/*.md), where they were run as they stand.
CODE_PAR = """$http->get('/dashboard', function (Request $req, Context $ctx): Response {
    $profile = async(fn () => fetchJson('http://profile/me'));
    $orders = async(fn () => fetchJson('http://orders/recent'));
    $recommended = $ctx->withTimeout(0.2)->run(
        fn () => async(fn () => fetchJson('http://recommend/for-me')),
    );

    try {
        $suggestions = await($recommended);
    } catch (Context\\DeadlineExceeded) {
        $suggestions = [];          // gave up after 200 ms
    }

    // three calls of 300 ms each: the page takes 300 ms, not 900
    return Response::json([
        'profile' => await($profile),
        'orders' => await($orders),
        'recommended' => $suggestions,
    ]);
});
"""

CODE_GRPC = """final class InventoryService implements InventoryInterface   // cairo gen wrote the interface
{
    public function GetItem(GetItemRequest $request, Context $ctx): Item
    {
        if (!isset(self::ITEMS[$request->sku])) {
            throw new GrpcException(Code::NOT_FOUND, "no item {$request->sku}");
        }
        return self::item($request->sku);
    }

    public function ListItems(ListItemsRequest $request, ServerStream $stream, Context $ctx): void
    {
        foreach (array_keys(self::ITEMS) as $sku) {
            $stream->send(self::item($sku));          // the client has each item as it is sent
        }
    }
}

$app->grpc(':9000')
    ->proto(__DIR__ . '/proto/inventory.proto')     // compiled by Cairo, no protoc
    ->service('inventory.v1.Inventory', InventoryService::class)
    ->use(Middleware::timeout(5));
"""

CODE_WS = """$http->get('/rooms/{room}', function (Request $req): Response {
    $topic = 'room.' . $req->param('room');
    $name = (string) $req->query('name');

    return Response::websocket(function (WebSocket $ws) use ($topic, $name): void {
        $ws->subscribe($topic);                       // Go delivers the room's messages
        Topic::publish($topic, json_encode(['system' => "$name joined"]));
        try {
            while (($message = $ws->receive()) !== null) {   // waits on the fiber
                Topic::publish($topic, json_encode(['from' => $name, 'text' => $message->data]));
            }
        } finally {
            Topic::publish($topic, json_encode(['system' => "$name left"]));
        }
    }, maxMessage: 4096);
})->noTimeout();
"""

CODE_POOL = """// server.php runs on every PHP thread, so each thread builds its own pool.
$db = new Pool(
    fn () => new PDO(getenv('DB_DSN'), getenv('DB_USER'), getenv('DB_PASSWORD')),
    max: 10,               // connections per PHP thread
    acquireTimeout: 2.0,   // seconds to wait for a free one, then PoolTimeout
);

$http->get('/links/{id}', function (Request $req) use ($db): Response {
    $link = $db->with(function (PDO $pdo) use ($req): array|false {
        $st = $pdo->prepare('SELECT id, url, title FROM links WHERE id = ?');
        $st->execute([(int) $req->param('id')]);    // the query waits on the fiber
        return $st->fetch(PDO::FETCH_ASSOC);
    });
    return $link ? Response::json($link) : Response::json(['error' => 'no such link'], 404);
});
"""

INSTALL_BIN = """curl -fsSL https://raw.githubusercontent.com/cairophp/cairo/main/install.sh | bash
"""


def panel(src: str, lang: str) -> str:
    return f'<button type="button" class="copy">Copy</button><pre class="hl"><code>{hl(src, lang)}</code></pre>'


def build_landing(logo: str) -> str:
    head, rows, bars = bench_parts()
    lg = logo_svg(logo)
    out = (SRC / "landing.html").read_text()
    parts = {
        "LOGO": lg, "CARDS": art.cards_html(), "RELEASE": RELEASE,
        "ICON_GITHUB": art.icon("github"), "ICON_ARROW": art.icon("arrow"),
        "INSTALL_BIN": panel(INSTALL_BIN, "sh"), "CODE_HERO": panel(CODE_HERO, "php"),
        "CODE_PAR": panel(CODE_PAR, "php"), "CODE_GRPC": panel(CODE_GRPC, "php"),
        "CODE_WS": panel(CODE_WS, "php"), "CODE_POOL": panel(CODE_POOL, "php"),
        "BENCH_HEAD": head, "BENCH_ROWS": rows, "BARS": bars,
    }
    for sid in ("journey", "mode-fibers", "mode-isolated", "mode-classic", "mode-plain", "mode-cli",
                "blocking-fpm", "blocking-shared", "nonblocking-how", "nonblocking-turns", "nonblocking-lock"):
        parts["ILL_" + sid.upper().replace("-", "_")] = ill.render(SCENES[sid])
    for k, v in parts.items():
        out = out.replace("{{%s}}" % k, v)
    return out + LANDING_JS


LANDING_JS = """<script>
(function () {
  document.querySelectorAll('[role="tablist"]').forEach(function (list) {
    var tabs = list.querySelectorAll('[role="tab"]');
    tabs.forEach(function (t) {
      t.addEventListener('click', function () {
        tabs.forEach(function (o) {
          var on = o === t;
          o.setAttribute('aria-selected', on ? 'true' : 'false');
          document.getElementById(o.getAttribute('aria-controls')).hidden = !on;
        });
      });
    });
  });
  document.addEventListener('click', function (e) {
    var b = e.target.closest('.copy');
    if (!b) return;
    var text = b.parentNode.querySelector('pre').innerText;
    try { navigator.clipboard.writeText(text).then(function () { b.textContent = 'Copied'; setTimeout(function () { b.textContent = 'Copy'; }, 1500); }, function () {}); } catch (err) {}
  });
  if (window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches) {
    document.querySelectorAll('.scene animate, .scene animateMotion').forEach(function (a) { a.remove(); });
    var r = document.querySelector('.scene .reqs'); if (r) r.remove();
  }
})();
</script>"""


def build_logos() -> str:
    tiles = []
    for name, title, idea in (
        ("stack", "New 1: Stacked courses",
         "A pyramid of four courses, one per PHP thread. The third course, in Nile teal, has slid east: a fiber moving on while the others wait."),
        ("ring", "New 2: The tower in a C",
         "Cairo Tower, flat and teal, standing inside a gold C. It reads as a badge at any size and spells the name without letters."),
        ("sunrise", "New 3: Sunset behind the pyramid",
         "Two shapes only: the oldest skyline of Cairo. The flattest of the six, good for a favicon and for stickers."),
        ("lettermark", "New 4: The C with a pyramid inside",
         "An app-icon lettermark: a bold C on a desert-gold tile, its counter cut as a pyramid."),
        ("pyramid", "Earlier: The pyramid",
         "A pyramid lit from the east, with a teal crescent for the C of Cairo."),
        ("tower", "Earlier: Cairo Tower",
         "The lotus-topped tower: a lattice shaft, the lotus crown and a mast light."),
    ):
        svg = logo_svg(name).replace('aria-hidden="true" focusable="false"', f'role="img" aria-label="Cairo logo, {name}"')
        tiles.append(f'''<section class="idea"><h2>{title}</h2><p>{idea}</p>
<div class="row"><div class="tile dark">{svg}</div><div class="tile light">{svg}</div>
<div class="small"><div class="lockup dark">{svg}<span>Cairo</span></div><div class="lockup light">{svg}<span>Cairo</span></div>
<div class="sizes">{svg}{svg}{svg}</div></div></div>
<p class="file">Source: <code>src/logos/{name}.svg</code></p></section>''')
    return f'''<header class="hd"><a href="index.html">← Cairo</a><h1>Logo ideas</h1><p>Six directions, each a small flat SVG shown on dark and light, beside the wordmark and at 16, 32 and 64 px. Pick one and the site switches to it with one build flag.</p></header>
<main>{"".join(tiles)}</main>
<style>
:root {{ --bg: #080A13; --ink: #EEF0F8; --muted: #9EA5BE; --line: rgba(220,226,255,.12); color-scheme: dark; }}
body {{ margin: 0; background: var(--bg); color: var(--ink); font: 16px/1.6 Inter, system-ui, sans-serif; }}
.hd, main {{ max-width: 64rem; margin: 0 auto; padding-left: max(20px, env(safe-area-inset-left, 0px)); padding-right: max(20px, env(safe-area-inset-right, 0px)); }}
.hd {{ padding-block: 3rem 1rem; }} .hd a {{ color: #61D8CB; text-decoration: none; }}
h1, h2 {{ font-family: Sora, system-ui, sans-serif; letter-spacing: -0.03em; margin: 0.4rem 0; }}
h1 {{ font-size: clamp(2rem, 5vw, 3rem); }} .hd p, .idea > p {{ color: var(--muted); max-width: 44rem; }}
.idea {{ border-top: 1px solid var(--line); padding-block: 2.5rem; }}
.row {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 1rem; margin-top: 1.5rem; }}
.tile {{ border-radius: 28px; aspect-ratio: 1; display: grid; place-items: center; max-width: 100%; }}
.tile svg {{ width: 70%; height: 70%; }}
.dark {{ background: radial-gradient(circle at 50% 30%, #1A1F45, #0B0D1A); border: 1px solid var(--line); }}
.light {{ background: #F6F3EC; color: #141829; }}
.small {{ display: grid; gap: 1rem; align-content: start; }}
.lockup {{ border-radius: 18px; display: flex; align-items: center; gap: .7rem; padding: 1rem 1.2rem; font: 700 1.6rem Sora, system-ui, sans-serif; letter-spacing: -0.03em; }}
.lockup svg {{ width: 48px; height: 48px; }}
.sizes {{ display: flex; align-items: end; gap: 1rem; padding: 1rem 1.2rem; border: 1px solid var(--line); border-radius: 18px; }}
.sizes svg:nth-child(1) {{ width: 16px; height: 16px; }} .sizes svg:nth-child(2) {{ width: 32px; height: 32px; }} .sizes svg:nth-child(3) {{ width: 64px; height: 64px; }}
.file {{ font-size: .85rem; }} code {{ font-family: "JetBrains Mono", monospace; color: #FFD996; }}
@media (max-width: 720px) {{ .row {{ grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); }} .small {{ grid-column: 1 / -1; }} }}
</style>'''


def head(title: str, desc: str, css: str, logo: str, fragment: bool) -> str:
    meta = (f'<title>{title}</title>\n<meta name="claude:viewport-fit-sides" content="cover">\n'
            f'<meta name="description" content="{html.escape(desc)}">\n'
            f'<link rel="icon" href="{logo}.svg" type="image/svg+xml">\n{FONTS}\n<style>{css}</style>\n')
    if fragment:
        return meta
    return ('<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
            f'{meta}</head>\n<body>\n')


def main():
    docs = Path(sys.argv[1])
    logo = sys.argv[2] if len(sys.argv) > 2 else "pyramid"
    landing = build_landing(logo)
    docs_body = build_docs(docs, logo)
    logos = build_logos()
    ill_css, ill_js = (SRC / "ill.css").read_text(), f'<script>{(SRC / "ill.js").read_text()}</script>'
    landing += ill_js
    docs_body += ill_js
    landing_css = (SRC / "landing.css").read_text() + ill_css
    docs_css = (SRC / "docs.css").read_text() + ill_css
    ldesc = "Cairo is a PHP application server in one Go binary: HTTP and gRPC declared in PHP, every request in its own fiber."
    end = "</body>\n</html>\n"
    for name, fragment in (("pages", False), ("artifact", True)):
        out = ROOT / "out" / name
        out.mkdir(parents=True, exist_ok=True)
        (out / "index.html").write_text(head("Cairo", ldesc, landing_css, logo, fragment) + landing + ("" if fragment else end))
        (out / "docs.html").write_text(head("Cairo Docs", "Documentation for Cairo, the PHP application server in one Go binary.", docs_css, logo, False) + docs_body + end)
        (out / "logos.html").write_text(head("Cairo Logos", "Logo ideas for Cairo.", "", logo, False) + logos + end)
        for n in ("pyramid", "tower", "stack", "ring", "sunrise", "lettermark"):
            (out / f"{n}.svg").write_text((SRC / "logos" / f"{n}.svg").read_text())
        stale = out / "logo.svg"
        if stale.exists():
            stale.unlink()
    print("built", ROOT / "out", "with the", logo, "logo")


if __name__ == "__main__":
    main()
