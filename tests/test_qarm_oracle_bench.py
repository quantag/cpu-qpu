# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""The oracle study's benchmark (bench/qarm_oracles, docs/qarm_oracle_study.md) at its two smallest widths:
  1. instances.json is what instances.py generates, and both references agree on every solution count;
  2. run.py: every generated, library and hand oracle passes the independent check on every input; the
     native solvers and the direct-library path answer right; the application
     answers right on the CPU and under QSEARCH (checked separately), reports none where there is none; the three
     unsupported predicates are declined and the program's answer is the CPU's.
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
        assert a["cpu"]["path"] == "classical" and a["qarm_exec"]["path"] == "QSEARCH", row["name"]
    assert [x["function"] for x in r["refusals"]] == ["marks", "calls", "floats"], r["refusals"]
    assert all("declined (W0 = 0)" in x["runtime"] and x["same_as_cpu"] for x in r["refusals"]), r["refusals"]
    print("2) widths 4 and 6: 18 oracles (generated, library, hand) right on every input with clean work qubits; "
          "enumeration, the dynamic program, the direct-library path and the application (CPU and QSEARCH) right, "
          "none where there is none; three refusals declined, the CPU's answers")
    print("PASS")


if __name__ == "__main__":
    main()
