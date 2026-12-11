# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""The pages of the QNative functions (docs/site/functions) against the core (bindings/core/qnative_core.c).

The functions are in one place, the core, and the site has a page for each. This test keeps the pages true to it:

  1. Every function of the core's table qn_functions[] has a page; the site's menu and the overview have it; there is
     no page for a function the core lacks.
  2. A function's page begins with its signature as the core has it; its "Arguments" table has the core's arguments
     in the core's order, and says "it is needed" of exactly those the core does not put in brackets; it shows the
     call on each platform: an Excel formula, an SQL query, a JavaScript call.
  3. The limits and the backends of the overview, and the gates and the ansatz operations of the language page, are
     the core's.
  4. (node) Every JavaScript example of the pages runs on bindings/js/libqarm.wasm. Where the comment of an example
     is its result as JSON, alone or before a colon, the result is that:
         q.QEVOLVE("X 1", "Z", 0.25)      // 0.8775825618903726
     A result that is sampled is written so that it is not JSON ("such as [[526, 0, 0, 474]]").

    python3 -m tests.test_docs_functions"""
import json
import math
import os
import re
import shutil
import subprocess
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES = os.path.join(ROOT, "docs", "site", "functions")
CORE = os.path.join(ROOT, "bindings", "core", "qnative_core.c")
OTHER = ["overview", "language"]                 # the pages of the section that are not a function's
PLATFORMS = [("Excel", r"^=.*\b%s\("), ("PostgreSQL", r"\b%s\("), ("JavaScript", r"\bq\.%s\(")]

DRIVER = """
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
const [lib, file] = process.argv.slice(2);
const { Library } = await import(pathToFileURL(lib).href);
const q = await Library.load(undefined, { onMessage: null });
const out = [];
for (const code of JSON.parse(readFileSync(file, "utf8"))) {
  try {
    const statement = /^(const|let|var)\\s/.test(code);
    const value = new Function("q", statement ? code : `return (${code.replace(/;\\s*$/, "")});`)(q);
    out.push({ value: value === undefined ? null : value });
  } catch (e) {
    out.push({ error: String(e.message ?? e) });
  }
}
console.log(JSON.stringify(out));
"""


def read(name):
    return open(os.path.join(PAGES, name + ".md"), encoding="utf-8").read()


def section(text, heading):
    """The text under a heading, up to the next heading of its level or above."""
    level = len(heading) - len(heading.lstrip("#"))
    m = re.search(r"^%s[ \t]*$" % re.escape(heading), text, re.M)
    assert m, f"no section {heading!r}"
    end = re.search(r"^#{1,%d} " % level, text[m.end():], re.M)
    return text[m.end():m.end() + end.start()] if end else text[m.end():]


def blocks(text, language=None):
    """The fenced code of a page: of one language, or all of it."""
    found = re.findall(r"^```(\w*)\n(.*?)^```[ \t]*$", text, re.M | re.S)
    return [code for lang, code in found if language is None or lang == language]


def table_rows(text):
    """The rows of the first table of a text, without its heading: lists of cells."""
    rows = [l for l in text.splitlines() if l.startswith("|")]
    return [[c.strip() for c in l.strip().strip("|").split("|")] for l in rows[2:]]


def split_comment(line):
    """A line of JavaScript as (code, comment): the comment starts at the // that is outside a string."""
    quote = None
    for i, ch in enumerate(line):
        if quote:
            quote = None if ch == quote and line[i - 1] != "\\" else quote
        elif ch in "\"'`":
            quote = ch
        elif line.startswith("//", i):
            return line[:i].rstrip(), line[i + 2:].strip()
    return line.rstrip(), None


def examples(text):
    """The JavaScript examples of a page: (code, expected or None), expected from a comment that is JSON."""
    out = []
    for block in blocks(text, "js"):
        last = None                              # the example a comment on the next line belongs to
        for line in block.splitlines():
            code, comment = split_comment(line)
            if code.strip():
                out.append([code.strip(), None])
                last = len(out) - 1 if comment is None else None
                target = len(out) - 1
            elif comment is not None and last is not None:
                target, last = last, None
            else:
                continue
            for text_ in ([comment, comment.split(": ")[0]] if comment else []):
                try:
                    out[target][1] = json.loads(text_)
                    break
                except ValueError:
                    pass
    return out


def close(a, b):
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(close(x, y) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
        return math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-6)
    return a == b


def main():
    core = open(CORE, encoding="utf-8").read()
    table = re.search(r"const qn_function qn_functions\[\] = \{(.*?)\};\s*const int qn_function_count", core, re.S).group(1)
    functions = re.findall(r'\{"(Q[A-Z]+)", (\d+), "([^"]*)"', table)
    assert len(functions) >= 6 and all(int(n) == len(args.split(",")) for _, n, args in functions), functions
    names = [name for name, _, _ in functions]

    # 1. a page for each function, in the menu and in the overview, and no other
    pages = sorted(f[:-3] for f in os.listdir(PAGES) if f.endswith(".md"))
    assert pages == sorted(OTHER + [n.lower() for n in names]), \
        f"docs/site/functions has {pages}; the core's functions are {names}: a page for each, and only for them"
    menu = open(os.path.join(ROOT, "tools", "build_docs_site.py"), encoding="utf-8").read()
    overview = read("overview")
    for page in pages:
        assert f'"functions/{page}"' in menu, f"functions/{page} is not in NAV of tools/build_docs_site.py"

    # 2. each page against the core's row
    for name, _, args in functions:
        text, page = read(name.lower()), f"docs/site/functions/{name.lower()}.md"
        signature = f"{name}({', '.join(args.split(','))})"
        assert text.startswith(f"# {name}: "), f"{page}: the title is '# {name}: ...'"
        assert blocks(text) and blocks(text)[0].strip() == signature, f"{page}: its first code block is {signature}"
        assert f"[`{signature}`]({name.lower()}.md)" in overview, f"the overview's table has [`{signature}`]({name.lower()}.md)"
        rows = table_rows(section(text, "## Arguments"))
        want = [a.strip("[]") for a in args.split(",")]
        assert [r[0] for r in rows] == [f"`{a}`" for a in want], f"{page}: the Arguments table has {want}, in this order"
        for a, row in zip(args.split(","), rows):
            needed = row[-1].startswith("it is needed")
            assert needed == (not a.startswith("[")), f"{page}: {a} is {'optional' if a.startswith('[') else 'needed'} in the core"
        each = section(text, "## On each platform")
        for platform, call in PLATFORMS:
            part = section(each, f"### {platform}")
            fn = name.lower() if platform == "PostgreSQL" else name
            assert any(re.search(call % fn, code, re.M) for code in blocks(part)), f"{page}: no {platform} example of {fn}"
    print(f"1-2) {len(names)} functions ({', '.join(names)}): a page for each, with the core's signature and arguments, "
          f"and its call in Excel, SQL and JavaScript")

    # 3. the limits, the backends, the gates and the ansatz operations
    define = lambda n, src=core: int(re.search(r"#define %s (\d+)" % n, src).group(1))
    opt = open(os.path.join(ROOT, "include", "qarm_opt.h"), encoding="utf-8").read()
    limits = dict((r[0], r[1].replace(",", "")) for r in table_rows(section(overview, "## Limits")))
    for words, value in (("QRAND", define("MAX_CELLS")), ("shots", define("MAX_SHOTS")), ("qubits", define("LOCAL_QUBITS")),
                         ("parameters", define("QARM_OPT_MAX_PARAMS", opt)), ("variables", define("QAOA_LOCAL")),
                         ("variables", define("QAOA_VARS"))):
        row = [v for k, v in limits.items() if words in k]
        assert len(row) == 1 and re.search(r"\b%d\b" % value, row[0]), f"the overview's limit of {words} is the core's {value}"
    backends = re.search(r'NAMES\[\] = \{([^}]*)\}', core).group(1).replace('"', "").replace(" ", "").split(",")
    assert [r[0] for r in table_rows(section(overview, "## Backends"))] == [f"`{b}`" for b in backends], backends
    language = read("language")
    gates = re.findall(r'\{"(\w+)", QARM_G_', re.search(r"GATES\[\] = \{(.*?)\};", core, re.S).group(1))
    in_page = set(re.findall(r"`(\w+)`", "\n".join(" ".join(r) for r in table_rows(section(language, "## Circuits")))))
    assert set(gates) == in_page, f"the gates of the language page {sorted(in_page)} are the core's {sorted(gates)}"
    joined = re.sub(r'"\s*\n\s*"', "", core)          # a message written as adjacent string literals
    ops = re.search(r'x q \| h q \|[^"]*', joined).group(0).split(", on ")[0].split(" | ")
    ansatz = section(language, "## Ansatz circuits")
    assert len(ops) == 7 and all(f"`{op}`" in ansatz for op in ops), f"the ansatz operations of the language page are {ops}"
    print(f"3) the overview's limits and its {len(backends)} backends, the language page's {len(gates)} gate names and "
          f"{len(ops)} ansatz operations: the core's")

    # 4. the JavaScript examples, on the committed module
    node = shutil.which("node")
    if not node:
        print("4) skipped: no node")
        print("PASS")
        return
    cases = [(page, code, expected) for page in pages for code, expected in examples(read(page))]
    assert all(any(f"q.{n}(" in code for _, code, _ in cases) for n in names), "a JavaScript example for each function"
    with tempfile.TemporaryDirectory() as d:
        driver, file = os.path.join(d, "driver.mjs"), os.path.join(d, "examples.json")
        open(driver, "w").write(DRIVER)
        json.dump([code for _, code, _ in cases], open(file, "w"))
        p = subprocess.run([node, driver, os.path.join(ROOT, "bindings", "js", "libqarm.js"), file],
                           capture_output=True, text=True, timeout=900)
    assert p.returncode == 0, p.stdout[-2000:] + p.stderr[-2000:]
    results = json.loads(p.stdout.strip().splitlines()[-1])
    assert len(results) == len(cases), (len(results), len(cases))
    checked = 0
    for (page, code, expected), r in zip(cases, results):
        assert "error" not in r, f"docs/site/functions/{page}.md: {code}\n   fails: {r.get('error')}"
        if expected is not None:
            assert close(r["value"], expected), f"docs/site/functions/{page}.md: {code}\n   gives {r['value']}, the page says {expected}"
            checked += 1
    print(f"4) {len(cases)} JavaScript examples run on libqarm.wasm; the {checked} with a result on the page give it")
    print("PASS")


if __name__ == "__main__":
    main()
