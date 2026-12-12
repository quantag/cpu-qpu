# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""The page "Quantum in Excel" (docs/site/quantum-in-excel.md) against the add-in itself.

The page's examples run through the web add-in's adapter (bindings/excel-web/adapter.js) on bindings/js/libqarm.wasm,
as Excel would run them, and give what the page says:
  1. the projects example: the cost table the page builds from the four values, =QAOA(D2:F11), is 1001 at -51
     (Website and Shop); with the pair Website and Shop made expensive (F8 = 30) it is 1010 (App and Shop); the
     formula that reads the digits picks the right project for each row;
  2. =QRAND(2, 3) and the estimate of pi from =QRAND(1000, 2);
  3. the recipe "exactly k": its rows make every choice of k cheaper than any other, for the example's numbers.

    python3 -m tests.test_quantum_in_excel"""
import itertools
import json
import os
import shutil
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "docs", "site", "quantum-in-excel.md")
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


def main():
    node = shutil.which("node")
    if not node:
        print("skipped: no node")
        return
    text = open(PAGE, encoding="utf-8").read()
    # the page's tables are the ones tested
    for i, (name, v) in enumerate(zip(NAMES, VALUES)):
        assert f"| {i + 2} | {name} | {v} |" in text and f"| {i + 2} | {i} | {i} | `=-B{i + 2}-30` |" in text, name
    for r, (i, j) in enumerate(itertools.combinations(range(4), 2), 6):
        assert f"| {r} | {i} | {j} | 20 |" in text, (r, i, j)
    for s in ("=QAOA(D2:F11)", "**`1001`**", "**`-51`**", "**Website and Shop**", "change F8 (the row `0  3`) from 20 to 30",
              "**`1010`**", "**App\nand Shop**", '=IF(MID($H$2, 6-ROW(), 1)="1", "yes", "")', "=QRAND(1000, 2)",
              "=4*SUMPRODUCT(--(A1:A1000^2+B1:B1000^2<=1))/1000", "about **3.14**"):
        assert s in text, s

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

    bits, cost = r["plain"][0][0], r["plain"][0][1]
    assert (bits, cost) == ("1001", -51), r["plain"]
    chosen = [NAMES[row - 2] for row in range(2, 6) if bits[6 - row - 1] == "1"]     # MID(bits, 6-ROW(), 1)
    assert chosen == ["Website", "Shop"], chosen
    bits2 = r["conflict"][0][0]
    assert bits2 == "1010" and [NAMES[row - 2] for row in range(2, 6) if bits2[6 - row - 1] == "1"] == ["App", "Shop"]
    print(f"1) projects: QAOA gives {bits} at {cost} (Website and Shop); with the pair made expensive, {bits2} "
          "(App and Shop); the reading formula picks them")

    assert len(r["rand"]) == 2 and all(len(row) == 3 and all(0 <= x < 1 for x in row) for row in r["rand"])
    assert r["n"] == 1000 and abs(r["pi"] - 3.1416) < 0.2, r["pi"]
    print(f"2) QRAND(2, 3) is two rows of three numbers in [0, 1); pi from 1000 points: {r['pi']}")

    # 3) every choice: the best of the cost table is the best pair; every pair beats every other choice
    def total(choice, rows):
        return sum(w for i, j, w in rows if choice[i] and choice[j])
    rows = cost_table()
    by = {c: total(c, rows) for c in itertools.product((0, 1), repeat=4)}
    worst_pair = max(v for c, v in by.items() if sum(c) == 2)
    assert all(v > worst_pair for c, v in by.items() if sum(c) != 2), "exactly two"
    best = min(by, key=by.get)
    assert best == (1, 0, 0, 1) and by[best] == -51
    print("3) the recipe 'exactly 2' with P = 10: every pair costs less than any other choice; the best is "
          "Website and Shop, as QAOA found")
    print("PASS")


if __name__ == "__main__":
    main()
