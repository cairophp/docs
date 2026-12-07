"""The docs as Markdown for coding agents.

build.py calls write() with the site's output folder, and next to the HTML it
writes what an agent reads instead:

  md/<page>.md   every page of the two tabs as Markdown, in one folder (a
                 page's file name is unique across both): links between pages
                 point to md/<page>.md, and an illustration, which the site
                 animates, is its code and its steps as text
  md/README.md   the index of md/, with links relative to it
  llms.txt       the same index with the site's addresses (llmstxt.org)
  llms-full.txt  every page in one file

cairophp/cairo copies md/ into the skills that `cairo skills publish` writes
into an app, so an agent has the docs of the release it works with.
"""
import os
import re
from pathlib import Path

SITE = "https://cairophp.github.io/docs/"
SUMMARY = ("Cairo is a PHP application server in one Go binary: HTTP and gRPC servers are declared in PHP, "
           "Go does the networking, and every request runs in its own PHP fiber, so a wait suspends only its fiber.")
LINK = re.compile(r"\]\(((?:\.\./)?(?:guides/)?)([A-Za-z0-9-]+)\.md(#[\w-]+)?\)")
MARKER = re.compile(r"^<!-- illustration: ([\w-]+) -->$", re.M)


def page_name(prefix: str, name: str, folder: str) -> str:
    """The name in md/ of a page linked as prefix + name + .md from folder."""
    if name != "README":
        return name
    where = os.path.normpath(os.path.join(folder, prefix)).replace("\\", "/")
    return "guides" if where == "guides" else "overview"


def relink(text: str, folder: str) -> str:
    return LINK.sub(lambda m: f"]({page_name(m.group(1), m.group(2), folder)}.md{m.group(3) or ''})", text)


def illustration(scene) -> str:
    """A scene as text: what the site animates, in the order it shows it."""
    out = [f"**Illustration: {scene.title}.** On the site this is animated; these are its code and its steps.", ""]
    for name, lang, src in scene.code:
        out += [f"`{name}`:", "", f"```{lang}", src.rstrip("\n"), "```", ""]
    out += [f"{i}. {step.say}" for i, step in enumerate(scene.steps, 1)]
    return "\n".join(out)


def write(out: Path, pages: list, scenes: dict, release: str) -> None:
    """pages: (id, title, group, tab name, Markdown, folder of its source), in the site's order."""
    md = out / "md"
    md.mkdir(parents=True, exist_ok=True)
    full = [f"# Cairo {release} documentation", "", f"> {SUMMARY}", ""]
    for pid, title, group, tab, text, folder in pages:
        text = relink(text, folder)
        text = MARKER.sub(lambda m: illustration(scenes[m.group(1)]), text)
        text = text.rstrip("\n") + "\n"
        (md / f"{pid}.md").write_text(text)
        full += [f"<!-- page: {pid}.md ({tab}) -->", "", text]
    (md / "README.md").write_text(index(pages, release, ""))
    (out / "llms.txt").write_text(index(pages, release, SITE + "md/"))
    (out / "llms-full.txt").write_text("\n".join(full))


def index(pages: list, release: str, base: str) -> str:
    lines = [f"# Cairo {release} documentation", "", f"> {SUMMARY}", "",
             "Guides build a service from an empty folder, step by step; the Reference has every feature, "
             "its options and its limits. Each page is Markdown."]
    if base:
        lines.append(f"Every page in one file: {SITE}llms-full.txt")
    current = None
    for pid, title, group, tab, _, _ in pages:
        heading = tab if group == tab else f"{tab}: {group}"
        if heading != current:
            lines += ["", f"## {heading}", ""]
            current = heading
        lines.append(f"- [{title}]({base}{pid}.md)")
    return "\n".join(lines) + "\n"
