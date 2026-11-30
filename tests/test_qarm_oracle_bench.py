# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""The oracle study's benchmark (bench/qarm_oracles, docs/qarm_oracle_study.md) at its two smallest widths:
  1. instances.json is what instances.py generates, and both references agree on every solution count;
  2. run.py: every generated, library and hand oracle passes the independent check on every input; the
     native solvers and the direct-library path answer right; the application
     answers right on the CPU and under QSEARCH (checked separately), reports none where there is none; the three
     unsupported predicates are declined and the program's answer is the CPU's;
  3. check.py (WP3) at widths 4 and 6: the semantic predicates against their references, every oracle still the
     phase oracle after Clifford+T and Qiskit's IBM basis (on a superposition), every broken gate caught, and the
     application's paths (first or any match, the budget, refusals, an unavailable backend);
  4. cost.py (WP4) at width 4: the build's parts add up to its total, BBHT finds every solution within its budget and none where
     there is none, the generated oracle fits IBM Fez's model at 4 bits, and the second run takes the oracle from
     QARM_ORACLE_CACHE with the same answers;
  5. improve.py (WP5) at widths 4 and 6: with qoracle's qubit reuse every oracle (main and held-out instances, the
     semantic predicates) is still right on every input, with the same Toffolis and fewer qubits;
  6. demo.py (WP6): one executable, its hash checked before every run, through every path: the CPU, qarm_exec.py,
     the QEMU plugin (when QARM_QEMU_INCLUDE is set), Fez's noise model (declined at 4 bits, end to end at 2), an
     unsupported predicate, an unavailable backend, and the direct-library path.
Needs qoracle, Qiskit, clang with the AArch64 target, aarch64-linux-gnu-gcc and QEMU (QARM_QEMU)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BENCH = os.path.join(ROOT, "bench", "qarm_oracles")


def main():
    sys.path.insert(0, BENCH)
    import instances
    d = json.load(open(os.path.join(BENCH, "instances.json")))
    assert d == json.loads(json.dumps(instances.generate())), "instances.json is stale"
    for i in d["instances"]:
        assert instances.count_by_enumeration(i["W"], i["T"], i["K"]) == instances.count_by_dp(i["W"], i["T"], i["K"]) \
            == i["solutions"], i["name"]
    print(f"1) {len(d['instances'])} instances: the two references agree on every solution count")
    try:
        import qoracle  # noqa: F401
        import qiskit  # noqa: F401
    except ImportError as e:
        print(f"2) skipped: {e.name} is not installed")
        return
    if not (os.environ.get("QARM_QEMU") or shutil.which("qemu-aarch64")) or not shutil.which("aarch64-linux-gnu-gcc"):
        print("2) skipped: needs QEMU user mode (QARM_QEMU) and aarch64-linux-gnu-gcc")
        return
    with tempfile.TemporaryDirectory() as out:
        p = subprocess.run([sys.executable, os.path.join(BENCH, "run.py"), "--widths", "4,6", "--out", out],
                           capture_output=True, text=True)
        assert p.returncode == 0, p.stdout + p.stderr
        r = json.load(open(os.path.join(out, "results.json")))
    assert len(r["rows"]) == 6
    for row in r["rows"]:
        assert row["generated"]["check"] == row["library"]["check"] == row["hand"]["check"] == "ok", row["name"]
        assert row["hand"]["toffoli"] < row["generated"]["toffoli"] and row["hand"]["qubits"] < row["library"]["qubits"]
        want = "none" if row["solutions"] == 0 else "ok"
        assert row["native"]["enumerate"]["answer_check"] == row["native"]["dp"]["answer_check"] == want, row["name"]
        assert row["direct"]["answer_check"] == want, (row["name"], row["direct"])
        a = row["application"]
        for path in ("cpu", "qarm_exec"):
            want = "none" if row["solutions"] == 0 else "ok"
            assert a[path]["answer_check"] == want, (row["name"], path, a[path])
        assert a["cpu"]["path"] == "classical", row["name"]
        assert a["qarm_exec"]["path"] == ("QSEARCH (budget)" if row["solutions"] == 0 else "QSEARCH"), row["name"]
    assert [x["function"] for x in r["refusals"]] == ["marks", "calls", "floats"], r["refusals"]
    assert all("declined (W0 = 0)" in x["runtime"] and x["same_as_cpu"] for x in r["refusals"]), r["refusals"]
    print("2) widths 4 and 6: 18 oracles (generated, library, hand) right on every input with clean work qubits; "
          "enumeration, the dynamic program, the direct-library path and the application (CPU and QSEARCH) right, "
          "none where there is none; three refusals declined, the CPU's answers")
    with tempfile.TemporaryDirectory() as out:
        p = subprocess.run([sys.executable, os.path.join(BENCH, "check.py"), "--widths", "4,6", "--out", out],
                           capture_output=True, text=True)
        assert p.returncode == 0 and "all checks passed" in p.stdout, p.stdout + p.stderr
        r = json.load(open(os.path.join(out, "wp3.json")))
    assert len(r["semantics"]) == 8 and all(v["check"] == "ok" for v in r["semantics"].values())
    forms = [x for rows in r["equivalence"].values() for x in rows]
    assert len(forms) == 30 and all(x["ok"] and x["checked"] for x in forms), forms
    print("3) WP3 at widths 4 and 6: 8 semantic predicates right on all 256 inputs; 30 rewritten oracles (Clifford+T, "
          "IBM basis at levels 0 and 1, whole and windowed) equal to the phase oracle on a superposition; 4 broken "
          "gates caught; the application's paths reported")
    with tempfile.TemporaryDirectory() as out:
        p = subprocess.run([sys.executable, os.path.join(BENCH, "cost.py"), "--widths", "4", "--out", out],
                           capture_output=True, text=True)
        assert p.returncode == 0, p.stdout + p.stderr
        r = json.load(open(os.path.join(out, "wp4.json")))
    assert [x["name"] for x in r["rows"]] == ["bss4_none", "bss4_one", "bss4_several"]
    for row in r["rows"]:
        c, b, e = row["construction"], row["search"]["bbht"], row["execution"]
        parts = [c["compile"], c["loop_bound"], c["translate"], c["verify"]]      # medians of each: about the total
        assert min(parts) >= 0 and 0.8 * c["total"] <= sum(parts) <= 1.2 * c["total"] and c["exhaustive"], c
        assert b["success_within_budget"] == (0.0 if row["solutions"] == 0 else 1.0), (row["name"], b)
        assert e["cold"]["oracle_source"] == "built and verified" and e["warm"]["oracle_source"] == "from the cache"
        assert e["cold"]["answer_check"] == e["warm"]["answer_check"] == ("none" if row["solutions"] == 0 else "ok")
    dev = r["rows"][1]["device"]
    assert all(d["fits"] and d["two_qubit"] > 0 for d in dev.values()), dev
    print("4) WP4 at width 4: the build's parts add up; BBHT finds every solution within its budget, none where there "
          "is none; one Grover iteration of each oracle routed onto IBM Fez's model; the second run takes the oracle "
          "from the cache, same answers")
    with tempfile.TemporaryDirectory() as out:
        p = subprocess.run([sys.executable, os.path.join(BENCH, "improve.py"), "--widths", "4,6", "--out", out],
                           capture_output=True, text=True)
        assert p.returncode == 0 and "all checks passed" in p.stdout, p.stdout + p.stderr
        r = json.load(open(os.path.join(out, "wp5.json")))
    rows = r["main"] + r["heldout"]
    assert len(rows) == 12 and all(x["after"]["qubits"] < x["before"]["qubits"] for x in rows)
    assert all(x["after"]["toffoli"] == x["before"]["toffoli"] for x in rows)
    print(f"5) WP5 at widths 4 and 6: qubit reuse on {len(rows)} instances (half held out) and 8 semantic predicates: "
          "right on every input, the same Toffolis, fewer qubits")
    with tempfile.TemporaryDirectory() as out:
        p = subprocess.run([sys.executable, os.path.join(BENCH, "demo.py"), "--out", out], capture_output=True, text=True)
        assert p.returncode == 0 and "every path as expected" in p.stdout, p.stdout + p.stderr
        r = json.load(open(os.path.join(out, "wp6.json")))
    print(f"6) WP6: one executable through {len(r['steps'])} paths, each as expected (the CPU's classical path, "
          "QSEARCH, the noise model's refusal at 4 bits and its answer at 2, two declines, the library path)")
    print("PASS")


if __name__ == "__main__":
    main()
