# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""The page "Quantum in Excel" (bindings/excel-web/index.html, served at quantag.github.io/cpu-qpu/excel-web/) against
the add-in itself.

The page's examples run through the web add-in's adapter (bindings/excel-web/adapter.js) on bindings/js/libqarm.wasm,
as Excel would run them, and give what the page says:
  1. the projects example: the cost table the page shows, =QAOA(D2:F11), is 1001 at -51 (Website and Shop); with the
     pair Website and Shop made expensive (F8 = 30) it is 1010 (App and Shop); the formula that marks the chosen
     projects picks them; the hero's worksheet shows the same answer;
  2. =QRAND(2, 3) and the estimate of pi from =QRAND(1000, 2);
  3. the recipe "exactly k": its rows make every choice of k cheaper than any other, for the example's numbers;
  4. the page's links to files beside it and to the documentation exist in docs/html.

    python3 -m tests.test_quantum_in_excel"""
import html
import itertools
import json
import os
import re
import shutil
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "bindings", "excel-web", "index.html")
SITE = os.path.join(ROOT, "docs", "html")
VALUES = [5, 4, 3, 6]                                   # Website, App, Training, Shop
NAMES = ["Website", "App", "Training", "Shop"]


def cost_table(conflict=None):
    rows = [[i, i, -v - 30] for i, v in enumerate(VALUES)]
    rows += [[i, j, 30 if (i, j) == conflict else 20] for i, j in itertools.combinations(range(4), 2)]
    return rows


RUNNER = r"""
import { Library } from "%(js)s/libqarm.js";
import { qnCall } from "%(xw)s/adapter.js";
const lib = await Library.load(undefined, { onMessage: null });
const [plain, conflict] = JSON.parse(process.argv[2]);
const pts = qnCall(lib, "QRAND", [1000, 2]);
const inside = pts.filter(([x, y]) => x * x + y * y <= 1).length;
console.log(JSON.stringify({ plain: qnCall(lib, "QAOA", [plain]), conflict: qnCall(lib, "QAOA", [conflict]),
                             rand: qnCall(lib, "QRAND", [2, 3]), pi: 4 * inside / 1000, n: pts.length }));
"""


def cells(row_html):
    return [html.unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", row_html)]


def main():
    node = shutil.which("node")
    if not node:
        print("skipped: no node")
        return
    page = open(PAGE, encoding="utf-8").read()
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", page)))
    # the page's two tables of the example are the ones tested
    data = re.search(r'aria-label="The data, columns A and B">(.*?)</table>', page, re.S).group(1)
    rows = [cells(r) for r in re.findall(r"<tr>(.*?)</tr>", data, re.S)][2:]
    assert rows == [[n, str(v)] for n, v in zip(NAMES, VALUES)], rows
    cost = re.search(r'aria-label="The cost table, columns D to F">(.*?)</table>', page, re.S).group(1)
    rows = [cells(r) for r in re.findall(r"<tr>(.*?)</tr>", cost, re.S)][2:]
    want = [[str(i), str(j), f"=-B{i + 2}-30" if i == j else str(w)] for i, j, w in cost_table()]
    assert rows == want, rows
    for s in ("=QAOA(D2:F11)", "answers 1001 with a total cost of −51", "Website and Shop", "from 20 to 30",
              "answers 1010", "App and Shop", '=IF(MID($H$2, 6-ROW(), 1)="1", "yes", "")', "=QRAND(1000, 2)",
              "=4*SUMPRODUCT(--(A1:A1000^2+B1:B1000^2<=1))/1000", "about 3.14", "P = 10 and k = 2"):
        assert s in text, s
    assert 'textContent = "1001"' in page and 'textContent = "-51"' in page          # the hero's sheet

    script = RUNNER % {"js": os.path.join(ROOT, "bindings", "js"), "xw": os.path.join(ROOT, "bindings", "excel-web")}
    path = os.path.join(ROOT, "tests", ".quantum_in_excel.mjs")
    with open(path, "w") as f:
        f.write(script)
    try:
        p = subprocess.run([node, path, json.dumps([cost_table(), cost_table((0, 3))])], capture_output=True,
                           text=True, timeout=300)
    finally:
        os.remove(path)
    assert p.returncode == 0, p.stderr
    r = json.loads(p.stdout)

    bits, total = r["plain"][0][0], r["plain"][0][1]
    assert (bits, total) == ("1001", -51), r["plain"]
    mark = lambda b: [NAMES[row - 2] for row in range(2, 6) if b[6 - row - 1] == "1"]   # MID(b, 6-ROW(), 1)
    assert mark(bits) == ["Website", "Shop"]
    bits2 = r["conflict"][0][0]
    assert bits2 == "1010" and mark(bits2) == ["App", "Shop"], r["conflict"]
    print(f"1) projects: QAOA gives {bits} at {total} (Website and Shop); with the pair made expensive, {bits2} "
          "(App and Shop); the marking formula picks them; the hero shows the same answer")

    assert len(r["rand"]) == 2 and all(len(row) == 3 and all(0 <= x < 1 for x in row) for row in r["rand"])
    assert r["n"] == 1000 and abs(r["pi"] - 3.1416) < 0.2, r["pi"]
    print(f"2) QRAND(2, 3) is two rows of three numbers in [0, 1); pi from 1000 points: {r['pi']}")

    def score(choice, rows):
        return sum(w for i, j, w in rows if choice[i] and choice[j])
    by = {c: score(c, cost_table()) for c in itertools.product((0, 1), repeat=4)}
    worst_pair = max(v for c, v in by.items() if sum(c) == 2)
    assert all(v > worst_pair for c, v in by.items() if sum(c) != 2), "exactly two"
    assert min(by, key=by.get) == (1, 0, 0, 1) and min(by.values()) == -51
    print("3) the recipe 'exactly 2' with P = 10: every pair costs less than any other choice; the best is "
          "Website and Shop, as QAOA found")

    links = [u for u in re.findall(r'(?:href|src)="([^"#]+)', page) if not re.match(r"[a-z]+:", u)]
    missing = [u for u in links if not os.path.exists(os.path.normpath(os.path.join(SITE, "excel-web", u)))]
    assert not missing, f"not in docs/html (run python3 tools/build_docs_site.py): {missing}"
    print(f"4) the page's {len(links)} links to the site resolve in docs/html")
    print("PASS")


if __name__ == "__main__":
    main()
