# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""The SQL examples of QNative for PostgreSQL (examples/postgres/*.sql) and the page "Quantum in SQL"
(bindings/postgres-web/index.html, served at quantag.github.io/cpu-qpu/postgres/), on a real PostgreSQL server
with the extension.

An example file is plain SQL, for psql, pgAdmin or any client. After each query that gives rows, a comment block
shows them as psql would (lines that start with "--  ": the column names, then the rows; "--  ... (N rows)" when
only the first rows are shown). The test runs each file in one session and compares every result with its block:

  - the column names, the number of rows and every cell that is not a number: the same;
  - numbers: the same to the digits shown. Under "--  (the numbers vary a little from run to run)", a measured
    value (shots) may differ by 12% of the largest value of its column (by half of it under "--  (the numbers
    vary from run to run)": a small sample). A chart (a bar of # or dots) may differ by one
    character, and where numbers vary by 12% of the longest bar too. Under "--  (yours will differ)" only the
    column names are compared (random numbers, the version text).

  1. Every file runs without an error, and every result is what its block shows.
  2. The page: its SQL examples (each <pre class="sql">, in order, in one session, after the example files) give
     the results in its <pre class="out"> blocks, compared in the same way; the answer in its heading is the first
     example's; its links to files exist, and it names every example file.

    python3 -m tests.test_postgres_examples [--write] [FILE ...]

--write puts the results of this run into the blocks ("--  ?" marks a new one), for whoever edits the examples.
Linux and Windows; cmake, a C compiler, PostgreSQL with its server headers (as tests/test_postgres.py)."""
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLES = os.path.join(ROOT, "examples", "postgres")
PAGE = os.path.join(ROOT, "bindings", "postgres-web", "index.html")
SHOWN = 24                                        # rows of a result a block shows before "... (N rows)"
VARY, VARY_MORE, DIFFER = "(the numbers vary a little from run to run)", "(the numbers vary from run to run)", "(yours will differ)"
SLACK = {"vary": 0.12, "vary more": 0.5}           # of the largest value of the column
FOOT = re.compile(r"^\((\d+) rows?\)$")
NUM = re.compile(r"^-?(?!0\d)(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$")     # 007 and 0101 are text: outcomes, bits


def results(out):
    """psql's unaligned output (-A -F tab, with footers) as [(columns, rows)]"""
    sets, lines, i = [], out.split("\n"), 0
    while i < len(lines):
        if lines[i] == "":
            i += 1
            continue
        cols, rows = lines[i].split("\t"), []
        i += 1
        while i < len(lines) and not FOOT.match(lines[i]):
            rows.append(lines[i].split("\t"))
            i += 1
        assert i < len(lines), ("a result without its footer", cols, rows[:3])
        assert int(FOOT.match(lines[i]).group(1)) == len(rows), (cols, len(rows), lines[i])
        sets.append((cols, rows))
        i += 1
    return sets


def blocks(lines):
    """The output blocks of a file's lines: (first, last + 1) of each run of lines that start with '--  '"""
    out, i = [], 0
    while i < len(lines):
        if lines[i].startswith("--  "):
            j = i
            while j < len(lines) and lines[j].startswith("--  "):
                j += 1
            out.append((i, j))
            i = j
        else:
            i += 1
    return out


def parse(block):
    """(columns, rows, total rows or None, mode) of a block's lines"""
    body = [ln[4:].rstrip() for ln in block]
    mode = "exact"
    while body and body[-1].startswith("(") and body[-1].endswith(")") and not FOOT.match(body[-1]):
        mode = {VARY: "vary", VARY_MORE: "vary more", DIFFER: "differ"}.get(body[-1], mode)
        body.pop()
    total = None
    m = body and re.match(r"^\.\.\. \((\d+) rows\)$", body[-1])
    if m:
        total = int(m.group(1))
        body.pop()
    if not body or body == ["?"]:
        return None, [], total, mode
    cells = [[c.strip() for c in re.split(r" \|(?: |$)", ln)] for ln in body]      # a last cell may be empty
    return cells[0], cells[1:], total, mode


def render(cols, rows, mode):
    shown = rows[:SHOWN]
    width = [max(len(r[k]) for r in [cols] + shown) for k in range(len(cols))]
    right = [bool(shown) and all(NUM.match(r[k]) or r[k] == "" for r in shown) for k in range(len(cols))]
    out = []
    for r in [cols] + shown:
        out.append("--  " + " | ".join(r[k].rjust(width[k]) if right[k] and r is not cols else r[k].ljust(width[k])
                                        for k in range(len(cols))).rstrip())
    if len(rows) > SHOWN:
        out.append(f"--  ... ({len(rows)} rows)")
    if mode != "exact":
        out.append("--  " + {"vary": VARY, "vary more": VARY_MORE, "differ": DIFFER}[mode])
    return out


def same(want, got, loose):
    if NUM.match(want) and NUM.match(got):
        a, b = float(want), float(got)
        if loose is not None:
            return abs(a - b) <= loose
        digits = len(want.split("e")[0].split("E")[0].split(".")[1]) if "." in want else 0
        return abs(a - b) <= 0.5000001 * 10 ** -digits * (10 ** int(re.split("[eE]", want)[1]) if re.search("[eE]", want) else 1)
    return want == got


def compare(where, block, cols, rows):
    wcols, wrows, total, mode = parse(block)
    assert wcols is not None, f"{where}: an empty block ('--  ?'): run with --write"
    assert wcols == cols, f"{where}: columns {cols}, the block shows {wcols}"
    if mode == "differ":
        return
    n = total if total is not None else len(wrows)
    assert len(rows) == n, f"{where}: {len(rows)} rows, the block shows {n}: {rows[:6]}"
    for k in range(len(cols)):
        col = [r[k] for r in wrows]
        nums = [abs(float(v)) for v in col if NUM.match(v)]
        loose = (SLACK[mode] * max(nums) + 1e-9) if mode in SLACK and nums else None
        bars = all(re.fullmatch(r"[#.]*\*?", v) for v in col)     # a chart: a bar's length is a rounded number
        slack = 1 + (SLACK[mode] * max(len(v) for v in col) if mode in SLACK else 0)
        for i, w in enumerate(col):
            got = rows[i][k]
            ok = abs(len(w) - len(got)) <= slack if bars and re.fullmatch(r"[#.]*\*?", got) else same(w, got, loose)
            assert ok, f"{where}: row {i + 1}, {cols[k]}: {got}, the block shows {w}"


def run_file(srv, path, write):
    text = open(path, encoding="utf-8").read()
    lines = text.split("\n")
    p = srv.psql_sets(text)
    assert p.returncode == 0, (os.path.basename(path), p.stderr[-2500:])
    sets, bl = results(p.stdout), blocks(lines)
    name = os.path.basename(path)
    assert len(sets) == len(bl), (f"{name}: {len(sets)} results and {len(bl)} blocks: each query that gives rows "
                                  f"has a block after it", [s[0] for s in sets][:40])
    if write:
        for (a, b), (cols, rows) in reversed(list(zip(bl, sets))):
            lines[a:b] = render(cols, rows, parse(lines[a:b])[3])
        open(path, "w", encoding="utf-8", newline="\n").write("\n".join(lines))
        return len(sets)
    for (a, b), (cols, rows) in zip(bl, sets):
        compare(f"{name}, line {a + 1}", lines[a:b], cols, rows)
    return len(sets)


def server(d):
    """A PostgreSQL server of the test's own with the extension, from this source: (server, version) or a reason"""
    from tests import test_postgres as T
    if not (sys.platform.startswith("linux") or T.WIN):
        return None, "the PostgreSQL extension is tested on Linux and on Windows"
    if not shutil.which("cmake"):
        return None, "no cmake"
    pg_config = T.postgres()
    if not pg_config:
        return None, "no PostgreSQL with its server programs and headers"
    os.chmod(d, 0o755)
    if T.WIN:
        subprocess.run(["icacls", d, "/grant", "*S-1-5-32-545:(OI)(CI)F", "/Q"], capture_output=True)
    b = os.path.join(d, "build")
    p = subprocess.run(["cmake", "-S", T.PG, "-B", b, "-DCMAKE_BUILD_TYPE=Release", f"-DPG_CONFIG={pg_config}"],
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stdout[-3000:] + p.stderr[-3000:]
    p = subprocess.run(["cmake", "--build", b, "--config", "Release"], capture_output=True, text=True)
    assert p.returncode == 0, p.stdout[-6000:] + p.stderr[-3000:]
    lib = None
    for base, _, files in os.walk(b):
        if "qnative.dll" in files or "qnative.so" in files:
            lib = os.path.join(base, "qnative.dll" if T.WIN else "qnative.so").replace("\\", "/")
    assert lib, os.listdir(b)
    home = os.path.join(d, "pg")
    os.mkdir(home)
    srv = T.Server(T.out([pg_config, "--bindir"]), home, {"QARM_SEED": "7", "QARM_CONFIG": ""})
    for name in ("qnative--1.0.sql", "qnative--1.0--1.1.sql"):
        script = open(os.path.join(T.PG, name)).read()
        srv.sql(re.sub(r"^\\echo .*$", "", script, flags=re.M).replace("MODULE_PATHNAME", lib))

    def psql_sets(text):                          # with column names and footers: a result's rows are known
        return subprocess.run([os.path.join(srv.bin, "psql" + T.EXE), "-X", "-q", "-A", "-F", "\t", "-P", "footer=on",
                               "-v", "ON_ERROR_STOP=1", "-h", srv.host, "-p", str(srv.port), "-U", "postgres",
                               "-d", "postgres", "-f", "-"], input=text, capture_output=True, text=True, timeout=3000,
                              env=dict(os.environ, PGCLIENTENCODING="UTF8", PGOPTIONS="-c client_min_messages=warning"))
    srv.psql_sets = psql_sets
    return srv, T.out([pg_config, "--version"])


def page_examples(page):
    """The page's SQL, in order, as one script, and its results as blocks: each <pre class="sql"> that gives rows
    has a <pre class="out"> after it, as psql prints a result (class "out vary": measured numbers; "out differ":
    only the column names are compared)."""
    def plain(s):
        return html.unescape(re.sub(r"<[^>]+>", "", s))
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    sql = [plain(m) for m in re.findall(r'<pre class="sql"[^>]*>(.*?)</pre>', page, re.S)]
    out = []
    for cls, body in re.findall(r'<pre class="out([^"]*)"[^>]*>(.*?)</pre>', page, re.S):
        lines = [ln.strip() for ln in plain(body).strip("\n").split("\n") if not re.fullmatch(r"[-+]+", ln.strip())]
        block = ["--  " + ln for ln in lines]
        if "vary" in cls:
            block.append("--  " + VARY)
        if "differ" in cls:
            block.append("--  " + DIFFER)
        out.append(block)
    return sql, out


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    write = "--write" in sys.argv
    d = tempfile.mkdtemp(prefix="qx", dir=os.environ.get("RUNNER_TEMP"))
    srv = None
    try:
        srv, version = server(d)
        if not srv:
            print("skipped: " + version)
            return
        files = sorted(f for f in os.listdir(EXAMPLES) if f.endswith(".sql"))
        assert files, EXAMPLES
        for f in files:
            if args and f not in args and os.path.splitext(f)[0] not in args:
                continue
            n = run_file(srv, os.path.join(EXAMPLES, f), write)
            titles = re.findall(r"^-- ## (.+)$", open(os.path.join(EXAMPLES, f), encoding="utf-8").read(), re.M)
            print(f"1) {f}: {len(titles)} examples, {n} results " + ("written into their blocks" if write else
                                                                    "as their blocks show"))
        if not args and os.path.exists(PAGE):
            page = open(PAGE, encoding="utf-8").read()
            sql, out = page_examples(page)
            assert len(sql) >= 8 and len(out) >= 6, (len(sql), len(out))
            p = srv.psql_sets("\n".join(sql))                  # one session, as a reader who follows the page
            assert p.returncode == 0, p.stderr[-2500:]
            sets = results(p.stdout)
            assert len(sets) == len(out), (len(sets), len(out), [c for c, _ in sets])
            for i, (block, (cols, rows)) in enumerate(zip(out, sets)):
                compare(f"the page's result {i + 1}", block, cols, rows)
            hero = re.search(r'getElementById\("hero-result"\)\.innerHTML =\s*"([^"]*)"', page).group(1)
            assert "Website" in hero and "Shop" in hero and "App" not in hero, hero     # the answer of the example below
            site = os.path.join(ROOT, "docs", "html", "postgres")
            assert open(os.path.join(site, "index.html"), encoding="utf-8").read() == page, \
                "docs/html/postgres/index.html is stale: run tools/build_docs_site.py"
            missing = [h for h in re.findall(r'href="([^"#:]+)"', page)
                       if not os.path.exists(os.path.normpath(os.path.join(site, h)))]
            assert not missing, missing
            for f in files:
                assert f"examples/postgres/{f}" in page, f
            print(f"2) the page: its {len(sql)} SQL examples give the {len(out)} results it shows ({version}); its links to "
                  "files exist, and it names every example file")
    finally:
        if srv:
            srv.stop()
        shutil.rmtree(d, ignore_errors=True)
    print("PASS")


if __name__ == "__main__":
    main()
