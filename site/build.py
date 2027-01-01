#!/usr/bin/env python3
"""Builds the Cairo landing page and docs site.

Usage: python3 build.py DOCS_CHECKOUT

Reads the Markdown pages of cairophp/docs and src/, and writes two copies:
  out/pages/     full HTML documents for GitHub Pages
  out/artifact/  the same, with index.html as a body fragment for a claude.ai Artifact
  out/pages/ar/  the Arabic site, when there is an ar/ folder of pages (see README.md)
  how-cairo-works.html (src/how-cairo-works.html, copied as it is) is in both
  llms.txt, llms-full.txt and md/: the pages as Markdown for coding agents (agents.py)
The logo is src/logos/cairo.svg, and the favicon src/logos/favicon.svg.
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

import agents
import art
import ill
import scenes_blocking
import scenes_core
import scenes_ext
import scenes_levels
import scenes_modes

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
RELEASE = "v0.21.2"
SCENES = {sc.id: sc for sc in scenes_modes.SCENES + scenes_core.SCENES + scenes_ext.SCENES + scenes_blocking.SCENES + scenes_levels.SCENES}
FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com">'
         '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
         '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Geist:wght@400;500;550;600;650;700'
         '&family=Geist+Mono:wght@400;500;600&display=swap">')
FMT = HtmlFormatter(nowrap=True)
SITE = "https://cairophp.github.io/docs/"  # where the site is published; hreflang needs absolute addresses
# The words of the site's own interface, per language. English is the default: its output does not change.
# A language is built only when its folder exists (ar/ for Arabic), with English as the fallback for any page
# that has no translation yet. Keys are placeholders in src/docs.html and in the page text build.py makes.
UI = {
    "en": {
        "name": "English", "dir": "ltr", "title": "Cairo Docs",
        "desc": "Documentation for Cairo, the PHP application server in one Go binary.",
        "pages": "Pages", "sections": "Sections", "search": "Search", "search_label": "Search the docs",
        "search_placeholder": "Search the guides and the reference",
        "no_results_pre": "No page mentions “", "no_results_post": "”.",
        "main": "Main", "how": "How it works", "github": "Cairo on GitHub", "theme": "Switch light and dark",
        "documentation": "Documentation", "on_page": "On this page", "edit": "Edit this page on GitHub",
        "prev": "← Previous", "next": "Next →", "copy": "Copy", "copied": "Copied",
        "anchor": "Link to this section", "guides": "Guides", "reference": "Reference",
        "all_guides": "All guides", "overview": "Overview", "fallback": "",
    },
    "ar": {
        "name": "العربية", "dir": "rtl", "title": "توثيق Cairo",
        "desc": "توثيق Cairo، خادم تطبيقات PHP في ملف تنفيذي واحد مكتوب بلغة Go.",
        "pages": "الصفحات", "sections": "الأقسام", "search": "بحث", "search_label": "البحث في التوثيق",
        "search_placeholder": "ابحث في الأدلة والمرجع",
        "no_results_pre": "لا توجد صفحة تذكر “", "no_results_post": "”.",
        "main": "التنقل الرئيسي", "how": "كيف يعمل", "github": "Cairo على GitHub",
        "theme": "التبديل بين الوضع الفاتح والداكن", "documentation": "صفحات التوثيق",
        "on_page": "في هذه الصفحة", "edit": "تعديل هذه الصفحة على GitHub",
        "prev": "السابق", "next": "التالي", "copy": "نسخ", "copied": "تم النسخ",
        "anchor": "رابط لهذا القسم", "guides": "الأدلة", "reference": "المرجع",
        "all_guides": "كل الأدلة", "overview": "نظرة عامة",
        "fallback": "هذه الصفحة لم تُترجم بعد، وتظهر هنا بالإنجليزية.",
    },
}


def locales(docs: Path) -> list:
    """English, then every other language that has a folder of pages in the checkout."""
    return ["en"] + [code for code in UI if code != "en" and (docs / code).is_dir()]


def prefix(lang: str) -> str:
    """The way from a language's page back to the site's root, where the shared files are."""
    return "" if lang == "en" else "../"


def page_file(lang: str) -> str:
    return "docs.html" if lang == "en" else f"{lang}/docs.html"


def lang_switch(lang: str, langs: list) -> str:
    """A link to the same page in each other language, keeping the section (the URL hash) when clicked."""
    links = "".join(
        f'<a class="lang" data-lang-switch data-base="{prefix(lang)}{page_file(x)}" '
        f'href="{prefix(lang)}{page_file(x)}" hreflang="{x}" lang="{x}">{UI[x]["name"]}</a>'
        for x in langs if x != lang)
    return links


def lang_js(langs: list) -> str:
    if len(langs) < 2:
        return ""
    return ("<script>(function () {\n  document.querySelectorAll('[data-lang-switch]').forEach(function (a) {\n"
            "    function go() { a.href = a.getAttribute('data-base') + location.hash; }\n"
            "    go(); window.addEventListener('hashchange', go);\n  });\n})();</script>")


def alternates(langs: list) -> str:
    """hreflang links in the head: each language's page, and the English page as the default."""
    if len(langs) < 2:
        return ""
    links = [f'<link rel="alternate" hreflang="{x}" href="{SITE}{"" if x == "en" else x + "/"}docs.html">'
             for x in langs]
    links.append(f'<link rel="alternate" hreflang="x-default" href="{SITE}docs.html">')
    return "\n".join(links) + "\n"


def hl(src: str, lang: str) -> str:
    try:
        lexer = PhpLexer(startinline=not src.startswith("<?php")) if lang == "php" else get_lexer_by_name(lang)
    except ClassNotFound:
        return html.escape(src)
    return highlight(src, lexer, FMT)


def code_block(src: str, lang: str = "", copy: str = "Copy") -> str:
    lang = (lang or "").strip().split()[0] if lang and lang.strip() else ""
    body = hl(src, lang) if lang else html.escape(src)
    label = f'<span class="lang">{html.escape(lang)}</span>' if lang else ""
    return (f'<div class="codeblock">{label}<button type="button" class="copy">{copy}</button>'
            f'<pre class="hl"><code>{body}</code></pre></div>')


def slug(text: str) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", "", text)).lower()
    return re.sub(r"[^\w\- ]", "", text).strip().replace(" ", "-")


class Renderer(mistune.HTMLRenderer):
    def __init__(self, page: str, ui: dict = UI["en"]):
        super().__init__(escape=False)
        self.page = page
        self.folder = "."
        self.ui = ui

    def block_code(self, code, info=None):
        return code_block(code, info, self.ui["copy"])

    def heading(self, text, level, **attrs):
        if level == 1:
            return f"<h1>{text}</h1>\n"
        hid = f"{self.page}--{slug(text)}"
        return (f'<h{level} id="{hid}">{text}<a class="anchor" href="#{hid}" '
                f'aria-label="{self.ui["anchor"]}">#</a></h{level}>\n')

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


def render(md_text: str, page: str, folder: str = ".", ui: dict = UI["en"]) -> str:
    r = Renderer(page, ui)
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


def logo_svg() -> str:
    svg = (SRC / "logos" / "cairo.svg").read_text()
    svg = re.sub(r"<metadata>.*?</metadata>", "", svg, flags=re.S)  # provenance data the file store adds
    svg = svg.replace(' xmlns:c2pa="http://c2pa.org/manifest"', "")
    svg = re.sub(r"<!--.*?-->\s*", "", svg, flags=re.S)
    svg = re.sub(r"<title>.*?</title>\s*", "", svg)
    svg = svg.replace('role="img" aria-label="Cairo"', 'aria-hidden="true" focusable="false"')
    return " ".join(svg.split())


GROUP_ICONS = {"Start here": "bolt", "Build services": "box", "Run your framework": "layers", "Production": "shield",
               "Start": "bolt", "API": "code", "Serving": "globe", "Concurrency": "branch", "Data and I/O": "db",
               "Running applications": "cpu", "Tooling": "edit"}


def inline(title: str) -> str:
    """A nav title with its `code` spans."""
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", html.escape(title))


def plain_text(body: str) -> str:
    text = re.sub(r"</(p|li|h\d|pre|td|th|tr|ul|ol)>|<br\s*/?>|\n", " ", body)
    text = re.sub(r'<a class="anchor"[^>]*>#</a>|<button[^>]*>.*?</button>|<span class="lang">.*?</span>|<[^>]+>', "", text)
    return " ".join(html.unescape(text).split())


def check_parity(groups, english, lang: str) -> None:
    """A translated list page names the same pages, in the same groups and order, as the English one."""
    shape = lambda gs: [[pid for pid, _ in items] for _, items in gs]
    if shape(groups) != shape(english):
        sys.exit(f"build: the {lang} list pages must name the same pages, in the same groups and order, as the English ones")


def build_docs(docs: Path, lang: str = "en", langs=("en",)) -> tuple:
    """The one-page site in one language, and the pages as Markdown for agents.py (English is the one used).
    A page with no translation in the language's folder is shown in English."""
    ui = UI[lang]
    src = docs if lang == "en" else docs / lang
    guides_home, guide_groups = load_nav(src / "guides" / "README.md")
    overview, ref_groups = load_nav(src / "README.md")
    en_guide_groups, en_ref_groups = load_nav(docs / "guides" / "README.md")[1], load_nav(docs / "README.md")[1]
    check_parity(guide_groups, en_guide_groups, lang)
    check_parity(ref_groups, en_ref_groups, lang)
    # (id, title, group, tab, source file, folder): each tab starts with its own home page
    order = [("guides", ui["guides"], ui["guides"], "guides", "guides/README.md", "guides")]
    order += [(p, t, g, "guides", f"guides/{p}.md", "guides") for g, items in guide_groups for p, t in items]
    order += [("overview", ui["overview"], ui["reference"], "reference", "README.md", ".")]
    order += [(p, t, g, "reference", f"{p}.md", ".") for g, items in ref_groups for p, t in items]
    seen = set()
    for pid, *_ in order:
        if pid in seen:
            sys.exit(f"build: two pages are named {pid}.md; a page's file name is its address on the site")
        seen.add(pid)

    sections, index, markdown = [], [], []
    for i, (pid, title, group, tab, src_name, folder) in enumerate(order):
        fallback = False
        if pid == "guides":
            text = guides_home
        elif pid == "overview":
            text = overview
        else:
            fallback = not (src / src_name).exists()
            text = fix_source(pid, ((docs if fallback else src) / src_name).read_text())
        body = render(text, pid, folder, UI["en"] if fallback else ui)
        tab_name = ui[tab]
        markdown.append((pid, title, group, tab_name, text, folder))
        index.append({"id": pid, "title": re.sub(r"`", "", title), "tab": tab_name, "text": plain_text(body)})
        body = ill.expand(body, SCENES, pid)
        same = [o for o in order if o[3] == tab]
        k = same.index(order[i])
        pager = f'<nav class="pager" aria-label="{ui["pages"]}">'
        if k > 0:
            pager += f'<a class="prev" href="#{same[k - 1][0]}"><small>{ui["prev"]}</small>{inline(same[k - 1][1])}</a>'
        if k + 1 < len(same):
            pager += f'<a class="next" href="#{same[k + 1][0]}"><small>{ui["next"]}</small>{inline(same[k + 1][1])}</a>'
        pager += "</nav>"
        crumb = f"{tab_name} · {group}" if group != tab_name else tab_name
        # The article says its language and direction, so a page shown in English in an RTL site reads LTR.
        attr = "" if lang == "en" else (' lang="en" dir="ltr"' if fallback else f' lang="{lang}" dir="{ui["dir"]}"')
        note = (f'<p class="fallback" lang="{lang}" dir="{ui["dir"]}">{ui["fallback"]}</p>'
                if fallback and lang != "en" else "")
        sections.append(f'<article class="page" data-id="{pid}" data-tab="{tab}" data-src="{src_name}" '
                        f'data-title="{html.escape(re.sub(r"`", "", title))}"{attr}>'
                        f'<p class="crumb">{html.escape(crumb)}</p>{note}{body}{pager}</article>')

    nav = []
    for tab, home, home_title, groups, en_groups in (
            ("guides", "guides", ui["all_guides"], guide_groups, en_guide_groups),
            ("reference", "overview", ui["overview"], ref_groups, en_ref_groups)):
        parts = [f'<ul class="home"><li><a href="#{home}">{home_title}</a></li></ul>']
        for (group, items), (en_group, _) in zip(groups, en_groups):
            links = "".join(f'<li><a href="#{pid}">{inline(t)}</a></li>' for pid, t in items)
            parts.append(f"<h4>{art.icon(GROUP_ICONS.get(en_group, 'bolt'))}{html.escape(group)}</h4><ul>{links}</ul>")
        nav.append(f'<div class="nav" data-tab="{tab}">{"".join(parts)}</div>')

    tabs = "".join(f'<a class="tab" data-tab="{t}" href="#{"guides" if t == "guides" else "overview"}">{ui[t]}</a>'
                   for t in ("guides", "reference"))
    tpl = (SRC / "docs.html").read_text()
    for name in ("menu", "search", "github", "theme", "edit"):
        tpl = tpl.replace("{{ICON_%s}}" % name.upper(), art.icon(name))
    for key, value in ui.items():
        tpl = tpl.replace("{{UI_%s}}" % key.upper(), html.escape(value))
    tpl = (tpl.replace("{{ROOT}}", prefix(lang)).replace("{{LANG_SWITCH}}", lang_switch(lang, list(langs)))
           .replace("{{LANG_JS}}", lang_js(list(langs))))
    body = (tpl.replace("{{LOGO}}", logo_svg()).replace("{{NAV}}", "".join(nav)).replace("{{TABS}}", tabs)
            .replace("{{RELEASE}}", RELEASE).replace("{{PAGES}}", "".join(sections))
            .replace("{{INDEX}}", json.dumps(index, ensure_ascii=False).replace("</", "<\\/")))
    return body, markdown


BENCH = {  # requests/s, median of three 8-second runs, one cloud VM, 2026-12-24: Cairo = main at 7b7a563 (the code of
    # v0.20.0). cairophp/benchmarks results-v0.20.0/main.md has every round.
    "servers": ["Cairo", "Swoole", "ReactPHP", "Amp", "FrankenPHP", "RoadRunner", "nginx + FPM"],
    "pages": [  # (key, title, what the page does)
        ("plain-hello", "Plain PHP: hello", "A plain PHP script answers a short text."),
        ("plain-mysql", "Plain PHP: MySQL", "One query by primary key in MariaDB."),
        ("laravel-hello", "Laravel: hello", "A Laravel 13 route through Octane."),
        ("laravel-rows", "Laravel: 20 rows as JSON", "Eloquent reads 20 rows from SQLite."),
        ("symfony-hello", "Symfony: hello", "A Symfony 8 controller through its runtime."),
        ("symfony-rows", "Symfony: 20 rows in Twig", "DBAL reads 20 rows, Twig renders the page."),
    ],
    # None: not measured (no bridge or runtime serves the app; FPM on the plain pages only).
    "sets": {
        "jit": {  # every server with Cairo's defaults: opcache.jit = 1054, a 64M buffer, mysqlnd.collect_statistics = 0
            "plain-hello": [75353, 246774, 63978, 26814, 15569, 10505, 16244],
            "plain-mysql": [50822, 52182, 20750, 6957, 11312, 8423, 9524],
            "laravel-hello": [3692, 1674, 1992, None, 1758, 975, None],
            "laravel-rows": [1411, 965, 978, None, 929, 710, None],
            "symfony-hello": [28097, 28968, None, None, 9413, 4178, None],
            "symfony-rows": [9260, 6641, None, None, 4137, 2653, None],
        },
        "nojit": {  # every server with the JIT off, Cairo included
            "plain-hello": [74168, 232151, 48594, 20310, 15717, 9437, 15745],
            "plain-mysql": [47824, 52776, 15267, 5763, 10837, 7146, 9261],
            "laravel-hello": [3470, 1670, 1633, None, 1560, 1090, None],
            "laravel-rows": [1486, 988, 902, None, 897, 738, None],
            "symfony-hello": [16201, 19263, None, None, 9122, 3969, None],
            "symfony-rows": [7572, 6117, None, None, 3936, 2504, None],
        },
    },
}


def bench_parts():
    """The benchmark section's three panels (out of the box, JIT on, JIT off): a bar chart for each page, then the whole table."""
    servers = BENCH["servers"]
    out = {}
    jit, nojit = BENCH["sets"]["jit"], BENCH["sets"]["nojit"]
    # Out of the box: Cairo's row of the first set (its own defaults) beside the others' rows of the second (PHP's).
    shipped = {page: jit[page][:1] + nojit[page][1:] for page, _, _ in BENCH["pages"]}
    for key, rows in {"shipped": shipped, **BENCH["sets"]}.items():
        charts = []
        for page, title, what in BENCH["pages"]:
            vals = rows[page]
            top = max(v for v in vals if v is not None)
            bars = "".join(
                f'<div class="bar{" me" if s == "Cairo" else ""}"><span>{html.escape(s)}</span>'
                f'<span class="track"><span class="fill" style="width:{v / top * 100:.1f}%"></span></span>'
                f'<span class="val">{v:,}</span></div>' for s, v in zip(servers, vals) if v is not None)
            charts.append(f'<figure class="bars"><figcaption><b>{html.escape(title)}</b> {html.escape(what)}</figcaption>{bars}</figure>')
        head = "".join(f'<th scope="col"{" class=me" if s == "Cairo" else ""}>{html.escape(s)}</th>' for s in servers)
        body = []
        for page, title, _ in BENCH["pages"]:
            vals = rows[page]
            best = max(v for v in vals if v is not None)
            cells = "".join(
                f'<td class="{"me " if i == 0 else ""}{"best" if v == best else ""}">{f"{v:,}" if v is not None else "–"}</td>'
                for i, v in enumerate(vals))
            body.append(f'<tr><th scope="row">{html.escape(title)}</th>{cells}</tr>')
        table = (f'<div class="table-scroll"><table><caption>Requests per second, median of three 8-second runs; – not measured</caption>'
                 f'<thead><tr><th scope="col">Page</th>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>')
        out[key] = f'<div class="bench-charts">{"".join(charts)}</div>{table}'
    return out


# server.php as `cairo init` writes it (its comments and the autoloader's lines left out).
CODE_HERO = """<?php // server.php
use Cairo\\Context;
use Cairo\\Http\\{Request, Response, Server};

$http = new Server();            // the HTTP server of cairo.yml

$http->get('/', fn (Request $req, Context $ctx): Response =>
    Response::text("Hello from Cairo\\n"));

$http->serve();
"""

# The file behind the terminal beside it: run as it stands on the release above.
CODE_WAIT = """<?php // server.php
use Cairo\\Config;
use Cairo\\Http\\{Response, Server};

Config::threads(1);              // one PHP thread for every request

$http = new Server(':8080');

$http->get('/slow', function (): Response {
    sleep(1);            // PHP's own sleep(): only this fiber waits
    return Response::json(['waited' => 1]);
});

$http->serve();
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

$grpc = new Server(':9000');
$grpc->service(InventoryService::class);         // no .proto file to name, no protoc
$grpc->use(Middleware::timeout(5));
$grpc->serve();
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

CODE_POOL = """// Each PHP thread that answers requests gets a pool of its own.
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

# Cut from guides/workers.md, section 3.
CODE_WORKER = """// worker.php: one process, four loops. Run it with: cairo run worker.php
$stop = new Channel(1);
Signal::notify($stop, Signal::TERM, Signal::INT);

$running = true;
$loops = new WaitGroup();
for ($n = 1; $n <= LOOPS; $n++) {
    $loops->go(function () use (&$running, $n): void {
        $pdo = new PDO(getenv('DB_DSN'), getenv('DB_USER'), getenv('DB_PASSWORD'));   // a connection per loop
        while ($running) {
            $job = claim($pdo);
            if ($job === null) {
                Cairo\\sleep(1);      // nothing queued: look again in a second
                continue;
            }
            sendEmail($job['payload']);          // half a second of waiting: the other loops run
            $pdo->prepare("UPDATE jobs SET status = 'done', finished_at = now() WHERE id = ?")
                ->execute([$job['id']]);
            echo "loop $n: job {$job['id']} done\\n";
        }
    });
}

$stop->recv();                       // waits here until SIGTERM or Ctrl-C arrives
$running = false;
$loops->wait();                      // the loops finish the job in hand
"""

# Cut from native-functions.md and native-functions-rust.md.
CODE_GO = """// geo/geo.go
package geo

import (
	"context"

	"github.com/cairophp/cairo"
)

func init() {
	cairo.QuickFunc("geo.distance", func(in Points) (float64, error) {
		return haversine(in.From, in.To), nil
	})
	cairo.Func("geo.geocode", func(ctx context.Context, in Query) (Place, error) {
		return askTheGeocoder(ctx, in.Q)
	})
}
"""

CODE_RUST = """// src/lib.rs
#[derive(Deserialize)]
pub struct Target {
    host: String,
    port: u16,
    timeout_ms: Option<u64>,
}

/// Whether something accepts a connection there.
fn check(ctx: &cairo::Context, target: Target) -> Result<Check, cairo::Error> {
    connect(&target, ctx.remaining())
}

cairo::module! {
    waits "monitor.check" => check,
}
"""

CODE_NATIVE_PHP = """use function Native\\Geo\\distance;      // the Go function
use function Native\\Geo\\geocode;
use function Native\\Monitor\\check;     // the Rust function

$km = distance(from: $cairo, to: $alexandria);
$place = geocode(q: 'Cairo');        // waits on the fiber, like a query
$db = check('10.0.0.5', 5432, timeout_ms: 500);   // ['up' => true, 'ms' => 1.8]
"""

INSTALL_CLI = """curl -fsSL https://raw.githubusercontent.com/cairophp/cli/main/install.sh | sh
cairo init
cairo run --watch
"""

INSTALL_GO = """go install github.com/cairophp/cli/cmd/cairo@latest
cairo init
cairo run --watch
"""

INSTALL_RUNTIME = """curl -fsSL https://raw.githubusercontent.com/cairophp/cairo/main/install.sh | bash
cairo run server.php
"""

# What a developer pastes into a coding agent. Plain text: the agent reads
# it, so it names each command and file in full, and never guesses the
# framework (the CLI does not either): it asks.
INSTALL_AGENT = """Set this project up to run on Cairo, the runtime for PHP apps (https://github.com/cairophp/cairo), and learn how to build on it.

1. Install the cairo CLI, unless `cairo version` already works:
- Linux or macOS: curl -fsSL https://raw.githubusercontent.com/cairophp/cli/main/install.sh | sh
- Windows: go install github.com/cairophp/cli/cmd/cairo@latest, or download cairo-windows-amd64.exe from https://github.com/cairophp/cli/releases, check it against that release's SHA256SUMS and save it as cairo.exe on the PATH.
On macOS and Windows the Cairo runtime runs in Docker, so Docker must be running.

2. In the project's root, run `cairo init` unless there is a cairo.yml already. Add --laravel for a Laravel app or --symfony for a Symfony app. If you are not sure which framework the app uses, ask me: never guess.

3. Run `cairo skills publish`, with the same --laravel or --symfony flag. It writes the skills of the app's Cairo release into .agents/skills and .claude/skills.

4. Before you write any code for Cairo, read .agents/skills/cairo/SKILL.md, and cairo-laravel/SKILL.md or cairo-symfony/SKILL.md beside it, and follow them for everything you build here. Their references/ and docs/ folders hold the details, and https://cairophp.github.io/docs/llms.txt is the whole documentation.

5. Run `cairo run --watch`, check that http://127.0.0.1:8000 answers, and tell me what you set up.
"""


def panel(src: str, lang: str) -> str:
    return f'<button type="button" class="copy">Copy</button>{block(src, lang)}'


def block(src: str, lang: str) -> str:
    return f'<pre class="hl"><code>{hl(src, lang)}</code></pre>'


def build_landing() -> str:
    bench = bench_parts()
    lg = logo_svg()
    out = (SRC / "landing.html").read_text()
    parts = {
        "LOGO": lg, "CARDS": art.cards_html(), "INSIDE": art.cards_html(art.INSIDE), "RELEASE": RELEASE,
        "HERO_BG": " ".join(re.sub(r"<!--.*?-->", "", (SRC / "hero-bg.svg").read_text(), flags=re.S).split()),
        "ICON_GITHUB": art.icon("github"), "ICON_ARROW": art.icon("arrow"), "ICON_THEME": art.icon("theme"),
        "INSTALL_CLI": block(INSTALL_CLI, "sh"), "INSTALL_GO": block(INSTALL_GO, "sh"),
        "INSTALL_RUNTIME": block(INSTALL_RUNTIME, "sh"), "INSTALL_AGENT": block(INSTALL_AGENT, "text"),
        "CODE_HERO": panel(CODE_HERO, "php"), "CODE_WAIT": panel(CODE_WAIT, "php"),
        "CODE_WORKER": panel(CODE_WORKER, "php"), "CODE_GO": panel(CODE_GO, "go"),
        "CODE_RUST": panel(CODE_RUST, "rust"), "CODE_NATIVE_PHP": panel(CODE_NATIVE_PHP, "php"),
        "CODE_PAR": panel(CODE_PAR, "php"), "CODE_GRPC": panel(CODE_GRPC, "php"),
        "CODE_WS": panel(CODE_WS, "php"), "CODE_POOL": panel(CODE_POOL, "php"),
        "BENCH_SHIPPED": bench["shipped"], "BENCH_JIT": bench["jit"], "BENCH_NOJIT": bench["nojit"],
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
    // The install card has one button, for the tab that is open.
    var pre = b.dataset.copy ? document.querySelector(b.dataset.copy + ' [role="tabpanel"]:not([hidden]) pre') : b.parentNode.querySelector('pre');
    var text = pre.innerText;
    try { navigator.clipboard.writeText(text).then(function () { b.textContent = 'Copied'; setTimeout(function () { b.textContent = 'Copy'; }, 1500); }, function () {}); } catch (err) {}
  });
  if (window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches) {
    document.querySelectorAll('.scene animate, .scene animateMotion').forEach(function (a) { a.remove(); });
    var r = document.querySelector('.scene .reqs'); if (r) r.remove();
  }
})();
</script>"""


SITE = "https://cairophp.github.io/docs/"


def share_tags(title: str, desc: str) -> str:
    """What a link to the landing page shows on X, LinkedIn, Slack and the like."""
    t, d = html.escape(title), html.escape(desc)
    return (f'<meta property="og:type" content="website">\n<meta property="og:url" content="{SITE}">\n'
            f'<meta property="og:title" content="{t}">\n<meta property="og:description" content="{d}">\n'
            f'<meta property="og:image" content="{SITE}og.png">\n<meta property="og:image:width" content="1200">\n'
            f'<meta property="og:image:height" content="630">\n<meta name="twitter:card" content="summary_large_image">\n')


def head(title: str, desc: str, css: str, fragment: bool, lang: str = "en", root: str = "", extra: str = "", share: str = "") -> str:
    meta = (f'<title>{title}</title>\n<meta name="claude:viewport-fit-sides" content="cover">\n'
            f'<meta name="description" content="{html.escape(desc)}">\n{share}'
            f'<link rel="icon" href="{root}favicon.svg" type="image/svg+xml">\n{FONTS}\n{extra}<style>{css}</style>\n')
    if fragment:
        return meta
    html_attr = f'lang="{lang}"' + (' dir="rtl"' if UI[lang]["dir"] == "rtl" else "")
    return (f'<!doctype html>\n<html {html_attr}>\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
            f'{meta}</head>\n<body>\n')


def main():
    docs = Path(sys.argv[1])
    langs = locales(docs)
    landing = build_landing()
    ill_css, ill_js = (SRC / "ill.css").read_text(), f'<script>{(SRC / "ill.js").read_text()}</script>'
    landing += ill_js
    landing_css = (SRC / "landing.css").read_text() + ill_css
    ltitle = "Cairo: a modern runtime for PHP apps"
    ldesc = ("Cairo is a modern runtime for PHP apps: one binary with PHP inside that serves HTTP, gRPC and WebSockets, "
             "runs commands and workers, and is non-blocking for database queries and API calls.")
    share = share_tags(ltitle, ldesc)
    end = "</body>\n</html>\n"
    # English is built as it always was when there is no other language; a language adds its own CSS only.
    for name, fragment in (("pages", False), ("artifact", True)):
        out = ROOT / "out" / name
        out.mkdir(parents=True, exist_ok=True)
        (out / "index.html").write_text(head(ltitle, ldesc, landing_css, fragment, share=share) + landing + ("" if fragment else end))
        for lang in (langs if name == "pages" else ["en"]):
            ui = UI[lang]
            css = (SRC / "docs.css").read_text() + ill_css
            if len(langs) > 1:
                css += (SRC / "locales.css").read_text()
            if (SRC / f"{lang}.css").exists():
                css += (SRC / f"{lang}.css").read_text()
            page, pages_md = build_docs(docs, lang, langs)
            if lang == "en":
                markdown = pages_md  # the agents' copy is the English site
            body = page + ill_js
            d = out if lang == "en" else out / lang
            d.mkdir(parents=True, exist_ok=True)
            (d / "docs.html").write_text(head(ui["title"], ui["desc"], css, False, lang, prefix(lang), alternates(langs))
                                         + body + end)
        for n in ("cairo", "favicon"):
            (out / f"{n}.svg").write_text((SRC / "logos" / f"{n}.svg").read_text())
        (out / "og.png").write_bytes((SRC / "og.png").read_bytes())   # the image a shared link shows
        # The animated explainer is a page of its own, complete as it is.
        (out / "how-cairo-works.html").write_text((SRC / "how-cairo-works.html").read_text())
        agents.write(out, markdown, SCENES, RELEASE)
    print("built", ROOT / "out")


if __name__ == "__main__":
    main()
