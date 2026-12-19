#!/usr/bin/env python3
"""Writes api.md, the index of Cairo's PHP API, from the IDE stubs.

Usage: python3 site/api.py STUBS_FILE VERSION > api.md

STUBS_FILE is cairo.php of cairophp/stubs (or stubs/cairo.php of the Cairo
repository) at the release named by VERSION. Lists every public class,
interface, function, method, property and constant with the first paragraph
of its docblock, and the methods a class declares with @method; what the
stubs mark @internal is left out, but the methods of a trait are listed with
the class that uses it.
"""
import re
import sys
from pathlib import Path

USES = object()  # in a class's members: the place of a trait it uses, with the trait's name
DECL = re.compile(r"^(?:(?:final|abstract|readonly)\s+)*(class|interface|enum|trait)\s+(\w+)(.*)$")


def summary(doc: list[str]) -> str:
    """The first paragraph of a docblock, without its tags."""
    words = []
    for line in doc:
        line = re.sub(r"^\s*/?\*+/?\s?", "", line).rstrip()
        line = re.sub(r"\*/$", "", line).rstrip()
        if line.startswith("@"):
            break
        if not line.strip():
            if words:
                break
            continue
        if line.startswith("    "):  # a code example in the docblock ends the summary
            break
        words.append(line.strip())
    text = " ".join(words)
    return text[:-1] + "." if text.endswith(":") else text


def signature(lines: list[str]) -> str:
    sig = " ".join(l.strip() for l in lines)
    sig = re.sub(r"\s*\{\s*\}?$|;$", "", sig).strip()
    sig = re.sub(r"\(\s+", "(", sig)
    sig = re.sub(r",\s*\)", ")", sig)
    sig = re.sub(r"\s+\)", ")", sig)
    return re.sub(r"\s+", " ", sig)


def annotated(doc: list[str]) -> list[tuple[str, str]]:
    """The methods a class docblock declares with @method: those written in C, which the stubs have no body for."""
    members = []
    for line in doc:
        m = re.search(r"@method\s+(static\s+)?(\S+)\s+(\w+)\(", line)
        if not m:
            continue
        depth, end = 1, m.end()
        while depth and end < len(line):
            depth += {"(": 1, ")": -1}.get(line[end], 0)
            end += 1
        sig = f"{'static ' if m.group(1) else ''}{m.group(3)}({line[m.end():end - 1]}): {m.group(2)}"
        members.append((sig, line[end:].strip()))
    return members


def parse(src: str):
    """Returns [(namespace, kind, name, rest, doc, members)] and [(namespace, sig, doc)] for functions."""
    lines = src.splitlines()
    types, funcs, traits = [], [], {}
    ns, cur, doc = "", None, []
    i = 0
    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if s.startswith("/**"):
            doc = [s]
            while not s.endswith("*/"):
                i += 1
                s = lines[i].strip()
                doc.append(lines[i])
            i += 1
            continue
        m = re.match(r"^namespace\s*([\w\\]*)\s*\{", line)
        if m:
            ns, doc = m.group(1), []
        elif cur is None and DECL.match(s):
            kind, name, rest = DECL.match(s).groups()
            cur = (ns, kind, name, rest.strip(), doc, annotated(doc))
            if kind == "trait":
                traits[(ns, name)] = cur[5]
            if "@internal" not in " ".join(doc):
                types.append(cur)
            doc = []
        elif cur is not None and re.match(r"^use\s+\w+;$", s):
            cur[5].append((USES, s[3:-1].strip()))  # its methods are the class's: put in below
            doc = []
        elif cur is not None and line.startswith("    }") and len(line.rstrip()) == 5:
            cur = None
        elif s.startswith(("public ", "function ")) or (cur is not None and s.startswith(("const ", "static "))):
            body = [s]
            while not re.search(r"(\{\s*\}?|;)\s*$", body[-1]) and i + 1 < len(lines) and lines[i + 1].strip() != "{":
                i += 1
                body.append(lines[i].strip())
            if "@internal" not in " ".join(doc):
                sig = signature(body)
                if cur is None:
                    funcs.append((ns, sig, summary(doc)))
                elif not re.search(r"\b(private|protected)\b", sig):
                    cur[5].append((re.sub(r"\bfunction ", "", sig.replace("public ", "", 1), count=1), summary(doc)))
            doc = []
        elif s and not s.startswith(("{", "}", "*", "//", "<?php", "declare")):
            doc = []
        i += 1
    for t in types:
        t[5][:] = [m for sig, text in t[5] for m in (traits.get((t[0], text), []) if sig is USES else [(sig, text)])]
    return types, funcs


def render(types, funcs, version: str) -> str:
    out = [
        "# PHP API",
        "",
        f"Every class and function of Cairo's PHP API in {version}, with the first",
        "line of its documentation. The same text is in your IDE once",
        "[the stubs](ide.md) are installed (`composer require --dev cairophp/stubs`),",
        "with the examples and the exceptions each one throws. The pages of this",
        "reference show them at work.",
        "",
        "This page is generated from the stubs: `python3 site/api.py cairo.php "
        f"{version} > api.md`.",
    ]
    by_ns: dict[str, list] = {}
    for f in funcs:
        by_ns.setdefault(f[0] or "(global)", []).append(("function", f))
    for t in types:
        by_ns.setdefault(t[0] or "(global)", []).append(("type", t))
    for ns in sorted(by_ns, key=lambda n: (n != "Cairo", n)):
        out += ["", f"## {ns if ns != '(global)' else 'Global functions'}"]
        fns = [x[1] for x in by_ns[ns] if x[0] == "function"]
        if fns:
            out += ["", "Functions:", ""]
            for _, sig, text in fns:
                out.append(f"- `{sig}`" + (f"  \n  {text}" if text else ""))
        for _, (tns, kind, name, rest, doc, members) in [x for x in by_ns[ns] if x[0] == "type"]:
            full = f"{tns}\\{name}" if tns else name
            out += ["", f"### {full}", ""]
            head = f"`{kind} {name}{(' ' + rest) if rest else ''}`"
            out.append(head + (f": {summary(doc)}" if summary(doc) else ""))
            if members:
                out.append("")
                for sig, text in members:
                    out.append(f"- `{sig}`" + (f"  \n  {text}" if text else ""))
    return "\n".join(out) + "\n"


def main():
    src = Path(sys.argv[1]).read_text()
    types, funcs = parse(src)
    sys.stdout.write(render(types, funcs, sys.argv[2]))


if __name__ == "__main__":
    main()
