# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""The course "Quantum in Excel" (docs/site/quantum-in-excel.md) against the add-in itself.

Every formula of the page's code blocks whose arguments are all written out (text, numbers, array constants such as
{"00","01"}, arguments left out) runs through the web add-in's adapter (bindings/excel-web/adapter.js) on
bindings/js/libqarm.wasm, as Excel would run it: none may fail, and those whose result the page states exactly give
that result. Formulas with cell references are the lessons' tables, and are checked as tables below.

    python3 -m tests.test_quantum_in_excel"""
import json
import os
import re
import shutil
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "docs", "site", "quantum-in-excel.md")

RUNNER = r"""
import { Library } from "%(js)s/libqarm.js";
import { qnCall } from "%(xw)s/adapter.js";
// an Excel formula of literal arguments: =NAME(arg, arg, ...), each "text", a number, {array} or nothing
function args(src) {
  const out = []; let i = 0;
  const skip = () => { while (src[i] === " ") i++; };
  while (i < src.length) {
    skip();
    if (src[i] === '"') { let s = ""; i++; for (;;) { if (src[i] === '"' && src[i + 1] === '"') { s += '"'; i += 2; } else if (src[i] === '"') { i++; break; } else s += src[i++]; } out.push(s); }
    else if (src[i] === "{") { const j = src.indexOf("}", i); const rows = src.slice(i + 1, j).split(";").map((r) => r.split(",").map((c) => { c = c.trim(); return c.startsWith('"') ? c.slice(1, -1) : Number(c); })); out.push(rows); i = j + 1; }
    else { let j = i; while (j < src.length && src[j] !== ",") j++; const t = src.slice(i, j).trim(); out.push(t === "" ? undefined : Number(t)); i = j; }
    skip(); if (src[i] === ",") { i++; if (i >= src.length) out.push(undefined); }
  }
  return out;
}
const lib = await Library.load(undefined, { onMessage: null, env: { QARM_SEED: 3 } });
const res = {};
for (const f of JSON.parse(process.argv[2])) {
  const m = /^=([A-Z]+)\((.*)\)$/.exec(f);
  res[f] = qnCall(lib, m[1], args(m[2]));
}
// the lessons' tables
const t = (name, ...a) => qnCall(lib, name, a);
res.lesson2 = [0, Math.PI / 3, Math.PI / 2, Math.PI].map((x) => [t("QCOUNTS", [["ry", 0, x]], 1000, undefined, "1")[0][0], t("QENERGY", "Z", "ry 0 p0", x)[0][0]]);
res.lesson4 = t("QCOUNTS", [["gate", "qubit", "qubit"], ["h", 0, ""], ["cx", 0, 1], ["cx", 1, 2]], 1000);
const h2 = [["II", -1.0524], ["IZ", 0.3979], ["ZI", -0.3979], ["ZZ", -0.0113], ["XX", 0.1809]];
res.lesson7 = t("QVQE", h2, [["ry 0 p0; x 1; cx 0 1"]]);
res.lesson8 = t("QEVOLVE", "X 1", "Z", [[0, 0.5, 1, 1.5, 2]]);
res.lesson9 = t("QAOA", [[0, 1, 2], [1, 2, 2], [2, 3, 2], [0, 3, 2], [0, 0, -2], [1, 1, -2], [2, 2, -2], [3, 3, -2]]);
console.log(JSON.stringify(res));
"""

def code_formulas(text):
    out = []
    for block in re.findall(r"```\n(.*?)```", text, re.S):
        for line in block.splitlines():
            f = re.split(r"\s{2,}", line.strip())[0]
            bare = re.sub(r'"[^"]*"', "", f)          # outside the quotes: no cell (A1) and no placeholder (shots)
            if f.startswith("=Q") and not re.search(r"\b[A-Z]{1,2}[0-9]+\b|[a-z]", bare):
                out.append(f)
    return out


def near(a, b, tol=1e-6):
    return abs(a - b) <= tol


def main():
    node = shutil.which("node")
    if not node:
        print("skipped: no node")
        return
    text = open(PAGE, encoding="utf-8").read()
    formulas = code_formulas(text)
    assert len(formulas) >= 8, formulas
    script = RUNNER % {"js": os.path.join(ROOT, "bindings", "js"), "xw": os.path.join(ROOT, "bindings", "excel-web")}
    path = os.path.join(ROOT, "tests", ".quantum_in_excel.mjs")
    with open(path, "w") as f:
        f.write(script)
    try:
        p = subprocess.run([node, path, json.dumps(formulas)], capture_output=True, text=True, timeout=300)
    finally:
        os.remove(path)
    assert p.returncode == 0, p.stderr
    r = json.loads(p.stdout)
    for f in formulas:
        cells = r[f]
        if '"ibm"' in f:                              # the page's hardware example: the web add-in says what it needs
            assert "qnative.xll" in cells[0][0], (f, cells)
            continue
        assert not any(isinstance(c, str) and c.startswith("#QNATIVE!") for row in cells for c in row), (f, cells)
    print(f"1) the page's {len(formulas)} formulas of written-out arguments run without an error (the ibm one says it needs qnative.xll)")

    # lesson 1
    assert r['=QCOUNTS("x 0", 1000)'] == [["1", 1000]]
    assert r['=QCOUNTS("h 0; h 0", 1000)'] == [["0", 1000]]
    h = dict((o, n) for o, n in r['=QCOUNTS("h 0", 1000)'])
    assert set(h) == {"0", "1"} and 400 < h["0"] < 600, h
    assert "(Every shot is `1`" in text
    # lesson 3
    bell = r['=QCOUNTS("h 0; cx 0 1", 1000)']
    assert [o for o, _ in bell] == ["00", "11"], bell
    four = r['=QCOUNTS("h 0; cx 0 1", 1000, , {"00","01","10","11"})'][0]
    assert four[1] == 0 and four[2] == 0 and four[0] + four[3] == 1000, four
    assert near(r['=QENERGY("ZZ", "h 0; cx 0 1")'][0][0], 1) and near(r['=QENERGY("XX", "h 0; cx 0 1")'][0][0], 1)
    # lesson 5
    assert r['=QCOUNTS("h 0; h 1; cz 0 1; h 0; h 1; x 0; x 1; cz 0 1; x 0; x 1; h 0; h 1", 1000)'] == [["11", 1000]]
    # lesson 6
    rnd = r["=QRAND(2, 3)"]
    assert len(rnd) == 2 and all(len(row) == 3 and all(0 <= x < 1 for x in row) for row in rnd)
    print("2) lessons 1, 3, 5, 6: superposition, interference, the Bell pair (ZZ = XX = 1), Grover's 11, QRAND")

    # the tables of lessons 2, 4, 7, 8, 9
    import math
    for (count, z), x in zip(r["lesson2"], [0, math.pi / 3, math.pi / 2, math.pi]):
        assert abs(count / 1000 - math.sin(x / 2) ** 2) < 0.06 and near(z, math.cos(x)), (x, count, z)
    assert [o for o, _ in r["lesson4"]] == ["000", "111"], r["lesson4"]
    e, theta = r["lesson7"][0]
    assert abs(e - -1.857) < 1e-3 and abs(e + 0.72 - -1.137) < 1e-3 and abs(theta - -2.92) < 0.01, r["lesson7"]
    assert [round(v, 3) for v in r["lesson8"][0]] == [1, 0.540, -0.416, -0.990, -0.654], r["lesson8"]
    assert r["lesson9"][0][0] in ("0101", "1010") and r["lesson9"][0][1] == -4, r["lesson9"]
    for s in ("about **-1.857**", "-1.137 Hartree", "`1  0.540  -0.416  -0.990  -0.654`", "`0101` or `1010`"):
        assert s in text, s
    print(f"3) the tables: sin^2(t/2) within 0.06 and <Z> = cos t; GHZ; H2 {e:.4f} + 0.72 = {e + 0.72:.4f} Ha at "
          f"{theta:.3f}; cos 2t; the square's cut {r['lesson9'][0][0]} at -4")
    print("PASS")


if __name__ == "__main__":
    main()
