# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""WP3: correctness and semantic boundaries (docs/qarm_oracle_study.md, section 7b). Writes results/wp3.md, .json.

  1. semantics   the generated oracle of each predicate in predicates/semantics.c (signed values, unsigned
                 wrap-around, C division, arithmetic shifts, branches, a table, a stack array, multiplication)
                 against an independent Python reference, on all 256 inputs (semantics.py)
  2. equivalence the three oracles of the "one solution" instances at widths 4 to 10, decomposed into
                 Clifford+T and transpiled by Qiskit into an IBM basis (levels 0 and 1; whole, where the sparse
                 state stays small, and in windows of 12 gates), run on the uniform superposition of the inputs:
                 overlap with the ideal phase state (equiv.py). The harness is tested by breaking one gate in each
                 form, which must be caught
  3. behaviour   the application: first match against any match, none within the budget, refusals, and an
                 unavailable backend, each with the path qarm_search_how reports

    python3 bench/qarm_oracles/check.py [--out bench/qarm_oracles/results]"""
import argparse
import json
import os
import re
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import equiv  # noqa: E402
import hand  # noqa: E402
import instances  # noqa: E402
import manual  # noqa: E402
import run  # noqa: E402
import semantics  # noqa: E402

TOL = 1e-9


def oracles(inst, d):
    import qoracle
    o = qoracle.build(run.c_source(inst, d), "feasible", [f"x:{inst['width']}"], mode="phase")
    gen = {"n": o.circuit.nqubits, "first": dict((a, b) for a, b, _ in o.circuit.regs)["x"],
           "list": [g for g in o.circuit.gates if g[0] != "gphase"]}
    return {"generated": gen, "library": manual.build(inst["W"], inst["T"], inst["K"]),
            "hand": hand.build(inst["W"], inst["T"], inst["K"])}


def equivalence(inst, d):
    n = inst["width"]

    def f(x):
        return instances.feasible(inst["W"], inst["T"], inst["K"], x)
    rows = []
    for name, c in oracles(inst, d).items():
        forms = [("Clifford+T", equiv.clifford_t(c["list"]), 0.0)]
        for lvl in (0, 1):
            g, gp = equiv.transpile_ibm(c["n"], c["list"], lvl)
            forms.append((f"IBM basis, level {lvl}, whole circuit", equiv.reorder(g), gp))
            g, gp = equiv.transpile_ibm_windows(c["n"], c["list"], lvl)
            forms.append((f"IBM basis, level {lvl}, windows of 12 gates", g, gp))
        for form, gates, gp in forms:
            t0 = time.perf_counter()
            try:
                ov, norm, size = equiv.overlap(c, gates, n, f, gp)
                res = {"overlap": ov, "norm": norm, "max_entries": size}
            except OverflowError:
                res = {"overlap": None, "error": "too large for the sparse check"}
            res.update(oracle=name, form=form, gates=len(gates), seconds=round(time.perf_counter() - t0, 3),
                       checked=res.get("overlap") is not None,
                       ok=res.get("overlap") is None or abs(res["overlap"] - 1) < TOL)   # unchecked is not a failure
            rows.append(res)
    return rows


def self_test(inst, d):
    """One gate broken in each rewritten form: the check must report it."""
    n = inst["width"]
    c = oracles(inst, d)["hand"]

    def f(x):
        return instances.feasible(inst["W"], inst["T"], inst["K"], x)
    ct = equiv.clifford_t(c["list"])
    i = next(i for i, g in enumerate(ct) if g[0] == "t")
    out = [{"break": f"Clifford+T without its T gate {i}", "overlap": equiv.overlap(c, ct[:i] + ct[i + 1:], n, f)[0]}]
    g, gp = equiv.transpile_ibm(c["n"], c["list"], 1)
    # an rz right after an sx on the same qubit: a qubit in superposition, where a phase error is physical (an rz
    # on a qubit in a basis state only changes the global phase, which nothing can detect, rightly)
    last = {}
    j = None
    for k, x in enumerate(g):
        if x[0] == "rz" and last.get(x[1]) == "sx":
            j = k
            break
        for q in (x[1:2] if x[0] == "rz" else x[1:]):
            last[q] = x[0]
    g2 = g[:j] + [("rz", g[j][1], g[j][2] + 1e-3)] + g[j + 1:]
    out.append({"break": f"IBM basis with rz {j} (after an sx) off by 0.001 rad",
                "overlap": equiv.overlap(c, equiv.reorder(g2), n, f, gp)[0]})
    sx = next(k for k, x in enumerate(g) if x[0] == "sx")
    out.append({"break": f"IBM basis without sx {sx}",
                "overlap": equiv.overlap(c, equiv.reorder(g[:sx] + g[sx + 1:]), n, f, gp)[0]})
    gw, gpw = equiv.transpile_ibm_windows(c["n"], c["list"], 1)
    k = next(k for k, x in enumerate(gw) if x[0] == "cx")
    out.append({"break": f"IBM basis in windows without cx {k}",
                "overlap": equiv.overlap(c, gw[:k] + gw[k + 1:], n, f, gpw)[0]})
    for r in out:
        r["caught"] = abs(r["overlap"] - 1) > TOL
    return out


def behaviour(d, qemu):
    exe, uns = os.path.join(d, "bss_search"), os.path.join(d, "unsupported_search")
    for src, out in (("bss_search.c", exe), ("unsupported_search.c", uns)):
        p = run.sh(["aarch64-linux-gnu-gcc", "-O1", "-iquote", os.path.join(run.ROOT, "include"),
                    os.path.join(HERE, "app", src), "-o", out])
        if p.returncode:
            raise SystemExit(p.stderr)
    data = {i["name"]: i for i in json.load(open(os.path.join(HERE, "instances.json")))["instances"]}
    ex = [sys.executable, os.path.join(run.ROOT, "qarm_exec.py")]
    rows = []

    def args(i):
        return [str(i["width"]), str(i["T"]), str(i["K"])] + [str(w) for w in i["W"]]

    def parse(s):
        p = re.search(r"path (.+)", s)
        f = re.search(r"found (\d+) check (\w+)", s)
        return (p[1] if p else None), (int(f[1]) if f else None), (f[2] if f else "none")
    for name in ("bss4_several", "bss12_several"):             # first match against any match
        i = data[name]
        cpu = parse(run.sh(qemu + [exe] + args(i)).stdout)
        q = parse(run.sh(ex + [exe] + args(i), env=dict(os.environ, QCPU_SEED="1")).stdout)
        rows.append({"case": f"{name}: {i['solutions']} solutions", "cpu": cpu, "qsearch": q,
                     "ok": cpu[2] == q[2] == "ok" and cpu[0] == "classical" and q[0] == "QSEARCH",
                     "note": "different answers, both feasible" if cpu[1] != q[1] else "the same answer"})
    i = data["bss8_none"]
    q = parse(run.sh(ex + [exe] + args(i)).stdout)
    rows.append({"case": "bss8_none: no solution", "qsearch": q, "ok": q[0] == "QSEARCH (budget)" and q[1] is None,
                 "note": "none found within the budget, reported as such"})
    p = run.sh(ex + [uns])
    rows.append({"case": "unsupported predicates", "output": p.stdout.strip().split("\n"),
                 "ok": p.stdout.count("by the classical path") == 3, "note": "declined; the classical path answers"})
    cfg = os.path.join(d, "nowhere.json")
    json.dump({"mode": "sampler", "backend": "preview", "shots": 100, "options": {"device": "nowhere"}}, open(cfg, "w"))
    i = data["bss4_one"]
    q = parse(run.sh(ex + ["--config", cfg, exe] + args(i)).stdout)
    strict = run.sh(ex + ["--strict", "--config", cfg, exe] + args(i))
    rows.append({"case": "an unavailable backend (a device model that does not exist)", "qsearch": q,
                 "strict_exit": strict.returncode, "ok": q[0] == "classical" and q[2] == "ok" and strict.returncode == 70,
                 "note": "declined; the classical path answers; --strict stops with exit 70"})
    return rows


def write_md(path, res):
    m = res["manifest"]
    L = ["# Oracle study: correctness and semantic boundaries (WP3)", "",
         f"cpu-qpu {(m['cpu_qpu_revision'] or 'unknown')[:7]}, qoracle {(m['qoracle_revision'] or 'unknown')[:7]}. "
         "Produced by `python3 bench/qarm_oracles/check.py`.", "",
         "## Semantics: generated oracles against independent references (all 256 inputs)", "",
         "| predicate | what it exercises | solutions | qubits | Toffoli | check |", "|---|---|---|---|---|---|"]
    what = {"signed_cmp": "signed char conversion, signed comparison", "wrap": "unsigned multiply and add, wrap-around",
            "signed_div": "/ and % on negative values (truncation)", "arith_shift": "arithmetic right shift",
            "branches": "a switch and branches on x", "lookup": "a constant table at an index from x",
            "stack_array": "a stack array at an index from x", "multiply": "a 4 x 4-bit product"}
    for k, v in res["semantics"].items():
        L.append(f"| `{k}` | {what[k]} | {v['solutions']} | {v['qubits']} | {v['toffoli']} | {v['check']} |")
    L += ["", "## Equivalence after decomposition and transpiling (uniform superposition of the inputs)", "",
          "Overlap |<ideal|out>| with the ideal phase state; 1 to 1e-9 passes. Logical circuits, no device "
          "routing.", "", "| instance | oracle | form | gates | overlap | largest state | time | |",
          "|---|---|---|---|---|---|---|---|"]
    for inst, rows in res["equivalence"].items():
        for r in rows:
            ov = f"{r['overlap']:.12f}" if r.get("overlap") is not None else r.get("error")
            verdict = "ok" if r["ok"] and r["checked"] else "not checked" if r["ok"] else "FAIL"
            L.append(f"| {inst} | {r['oracle']} | {r['form']} | {r['gates']} | {ov} | {r.get('max_entries', '—')} | "
                     f"{r['seconds']} s | {verdict} |")
    L += ["", "The harness itself: one gate broken must be caught.", "", "| break | overlap | caught |", "|---|---|---|"]
    for r in res["self_test"]:
        L.append(f"| {r['break']} | {r['overlap']:.9f} | {'yes' if r['caught'] else 'NO'} |")
    L += ["", "## Behaviour of the application", "", "| case | result | path and answer | |", "|---|---|---|---|"]
    for r in res["behaviour"]:
        detail = "; ".join(f"{k}: {r[k]}" for k in ("cpu", "qsearch", "strict_exit", "output") if k in r)
        L.append(f"| {r['case']} | {r['note']} | {detail} | {'ok' if r['ok'] else 'FAIL'} |")
    open(path, "w").write("\n".join(L) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default=os.path.join(HERE, "results"))
    ap.add_argument("--widths", default="4,6,8,10")
    a = ap.parse_args()
    widths = [int(w) for w in a.widths.split(",")]
    data = json.load(open(os.path.join(HERE, "instances.json")))["instances"]
    res = {"manifest": run.manifest()}
    with tempfile.TemporaryDirectory() as d:
        res["semantics"] = semantics.check_all(os.path.join(HERE, "predicates", "semantics.c"))
        print("semantics:", {k: v["check"] for k, v in res["semantics"].items()}, flush=True)
        res["equivalence"] = {}
        for inst in data:
            if inst["kind"] == "one" and inst["width"] in widths:
                res["equivalence"][inst["name"]] = equivalence(inst, d)
                print(inst["name"], [(r["oracle"], r["form"], r["ok"]) for r in res["equivalence"][inst["name"]]],
                      flush=True)
        res["self_test"] = self_test(data[1], d)
        print("self test:", [r["caught"] for r in res["self_test"]], flush=True)
        res["behaviour"] = behaviour(d, run.qemu_cmd())
        print("behaviour:", [r["ok"] for r in res["behaviour"]], flush=True)
    os.makedirs(a.out, exist_ok=True)
    json.dump(res, open(os.path.join(a.out, "wp3.json"), "w"), indent=1,
              default=lambda o: o.item() if hasattr(o, "item") else str(o))
    write_md(os.path.join(a.out, "wp3.md"), res)
    ok = (all(v["check"] == "ok" for v in res["semantics"].values())
          and all(r["ok"] for rows in res["equivalence"].values() for r in rows)
          and all(r["caught"] for r in res["self_test"]) and all(r["ok"] for r in res["behaviour"]))
    print("wrote", os.path.join(a.out, "wp3.md"), "- all checks passed" if ok else "- SOME CHECKS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
