# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""WP5: one improvement, measured before and after (docs/qarm_oracle_study.md, section 7d). Writes
results/wp5.md and results/wp5.json.

The improvement is qoracle's qubit reuse (build(..., reuse=True)): an XOR node computed into the qubit of an
operand nothing reads afterwards, and an AND node used only by one XOR sent straight into that XOR's qubit. It was
chosen because qubits were the dominant cost (WP2: 3.7x to 20.7x a hand design; WP4: the oracle stops fitting a
156-qubit device at 6 bits). The Toffoli count cannot change, by construction; that is checked too.

Before and after, the same settings, on:
  - the 15 instances the study was developed on (instances.json), and
  - 15 held-out instances from another seed (instances_heldout.json), never looked at while the change was made;
  - the eight semantic predicates (WP3), against their references;
and for every oracle: the independent check on every input (signs, clean work qubits), qubits, Toffolis, depth,
the ratio to the hand oracle, whether it fits IBM Fez's 156 qubits, and for the "one solution" instances that fit
after but not before, one Grover iteration routed onto Fez's model. The rewritten forms of WP3 (Clifford+T, Qiskit's
IBM basis in windows) are checked on a superposition for the reused oracles at 4 and 6 bits.

    python3 bench/qarm_oracles/improve.py [--out bench/qarm_oracles/results]"""
import argparse
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cost  # noqa: E402
import equiv  # noqa: E402
import hand  # noqa: E402
import instances  # noqa: E402
import run  # noqa: E402
import semantics  # noqa: E402

FEZ = 156


def oracle(src, fn, bits, reuse):
    import qoracle
    o = qoracle.build(src, fn, [f"x:{bits}"], mode="phase", reuse=reuse)
    c = o.circuit
    return o, {"n": c.nqubits, "first": dict((a, b) for a, b, _ in c.regs)["x"],
               "list": [g for g in c.gates if g[0] != "gphase"]}


def measure(inst, d):
    src = run.c_source(inst, d)
    h = hand.build(inst["W"], inst["T"], inst["K"])
    hc = run.counts(h)
    row = {k: inst[k] for k in ("name", "width", "kind", "solutions")}
    for label, reuse in (("before", False), ("after", True)):
        o, circ = oracle(src, "feasible", inst["width"], reuse)
        c = run.counts(circ)
        row[label] = dict(c, check=run.check(circ, inst), fits_fez=c["qubits"] <= FEZ,
                          qubits_over_hand=c["qubits"] / hc["qubits"], toffoli_over_hand=c["toffoli"] / hc["toffoli"],
                          qoracle_verified=o.report["verification"]["work_qubits_clean"],
                          xor_in_place=o.report.get("xor_in_place"), and_folded=o.report.get("and_folded"))
        row[label + "_circuit"] = circ
    row["hand"] = hc
    return row


def device_row(inst, circ):
    """One Grover iteration of the reused oracle routed onto Fez's model."""
    d = cost.device(inst, {"generated, reuse": circ})
    return d["generated, reuse"]


def equivalence(inst, circ):
    def f(x):
        return instances.feasible(inst["W"], inst["T"], inst["K"], x)
    out = []
    forms = [("Clifford+T", equiv.clifford_t(circ["list"]), 0.0)]
    for lvl in (0, 1):
        g, gp = equiv.transpile_ibm_windows(circ["n"], circ["list"], lvl)
        forms.append((f"IBM basis, level {lvl}, windows of 12 gates", g, gp))
    for form, gates, gp in forms:
        ov = equiv.overlap(circ, gates, inst["width"], f, gp)[0]
        out.append({"form": form, "overlap": ov, "ok": abs(ov - 1) < 1e-9})
    return out


def write_md(path, res):
    m = res["manifest"]
    L = ["# Oracle study: one improvement, before and after (WP5)", "",
         f"cpu-qpu {(m['cpu_qpu_revision'] or 'unknown')[:7]}, qoracle {(m['qoracle_revision'] or 'unknown')[:7]}. "
         "Produced by `python3 bench/qarm_oracles/improve.py`. The improvement: qoracle's qubit reuse "
         "(`reuse=True`). Every oracle checked on every input by this script.", ""]
    for key, title in (("main", "The instances the study was developed on"), ("heldout", "Held-out instances")):
        L += [f"## {title}", "",
              "| instance | qubits before | after | reduction | Toffoli before | after | depth before | after | "
              "qubits / hand, before | after | fits Fez (156) before | after | checks |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in res[key]:
            b, a = r["before"], r["after"]
            L.append(f"| {r['name']} | {b['qubits']} | {a['qubits']} | {1 - a['qubits'] / b['qubits']:.0%} | "
                     f"{b['toffoli']} | {a['toffoli']} | {b['depth']} | {a['depth']} | {b['qubits_over_hand']:.1f} | "
                     f"{a['qubits_over_hand']:.1f} | {'yes' if b['fits_fez'] else 'no'} | "
                     f"{'yes' if a['fits_fez'] else 'no'} | {b['check']}, {a['check']} |")
        L.append("")
    L += ["## The semantic predicates (WP3), against their references", "",
          "| predicate | qubits before | after | reduction | Toffoli before | after | check after |",
          "|---|---|---|---|---|---|---|"]
    for k, v in res["semantics"].items():
        L.append(f"| `{k}` | {v['before']['qubits']} | {v['after']['qubits']} | "
                 f"{1 - v['after']['qubits'] / v['before']['qubits']:.0%} | {v['before']['toffoli']} | "
                 f"{v['after']['toffoli']} | {v['after']['check']} |")
    L += ["", "## On IBM Fez's model: one Grover iteration of the reused oracle (one-solution instances that fit)", "",
          "| instance | qubits | two-qubit gates routed | unrouted | routing factor | depth |", "|---|---|---|---|---|---|"]
    for name, d in res["device"].items():
        if d["fits"]:
            L.append(f"| {name} | {d['qubits']} | {d['two_qubit']} | {d['two_qubit_unrouted']} | "
                     f"{d['routing_overhead']:.2f} | {d['depth']} |")
        else:
            L.append(f"| {name} | {d['qubits']} | does not fit | | | |")
    L += ["", "## Rewritten forms of the reused oracles, on a superposition", "", "| instance | form | overlap | |",
          "|---|---|---|---|"]
    for name, rows in res["equivalence"].items():
        for r in rows:
            L.append(f"| {name} | {r['form']} | {r['overlap']:.12f} | {'ok' if r['ok'] else 'FAIL'} |")
    open(path, "w").write("\n".join(L) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default=os.path.join(HERE, "results"))
    ap.add_argument("--widths", default="4,6,8,10,12")
    a = ap.parse_args()
    widths = {int(w) for w in a.widths.split(",")}
    main_set = json.load(open(os.path.join(HERE, "instances.json")))
    held = json.load(open(os.path.join(HERE, "instances_heldout.json")))
    assert main_set == json.loads(json.dumps(instances.generate())), "instances.json is stale"
    assert held == json.loads(json.dumps(instances.generate(instances.HELDOUT_SEED))), "instances_heldout.json is stale"
    res = {"manifest": run.manifest(), "main": [], "heldout": [], "device": {}, "equivalence": {}}
    with tempfile.TemporaryDirectory() as d:
        for key, data in (("main", main_set), ("heldout", held)):
            for inst in data["instances"]:
                if inst["width"] not in widths:
                    continue
                r = measure(inst, d)
                if inst["kind"] == "one":
                    res["device"][inst["name"]] = device_row(inst, r["after_circuit"])
                    if inst["width"] <= 6:
                        res["equivalence"][inst["name"]] = equivalence(inst, r["after_circuit"])
                del r["before_circuit"], r["after_circuit"]
                res[key].append(r)
                print(inst["name"], r["before"]["qubits"], "->", r["after"]["qubits"], "qubits;", r["before"]["toffoli"],
                      "->", r["after"]["toffoli"], "Toffoli;", r["before"]["check"], r["after"]["check"], flush=True)
        res["semantics"] = {}
        src = os.path.join(HERE, "predicates", "semantics.c")
        for name, ref in semantics.REFERENCES.items():
            row = {}
            for label, reuse in (("before", False), ("after", True)):
                _, circ = oracle(src, name, 8, reuse)
                import qarm_exec
                sign = qarm_exec.oracle_signs(circ, 8)
                bad = [x for x in range(256) if (sign[x] == -1) != bool(ref(x))]
                row[label] = dict(run.counts(circ), check="ok" if not bad else f"differs at {bad[:5]}")
            res["semantics"][name] = row
    os.makedirs(a.out, exist_ok=True)
    json.dump(res, open(os.path.join(a.out, "wp5.json"), "w"), indent=1,
              default=lambda o: o.item() if hasattr(o, "item") else str(o))
    write_md(os.path.join(a.out, "wp5.md"), res)
    ok = (all(r[k]["check"] == "ok" and r["before"]["toffoli"] == r["after"]["toffoli"]
              for key in ("main", "heldout") for r in res[key] for k in ("before", "after"))
          and all(v["after"]["check"] == "ok" for v in res["semantics"].values())
          and all(x["ok"] for rows in res["equivalence"].values() for x in rows))
    print("wrote", os.path.join(a.out, "wp5.md"), "- all checks passed" if ok else "- SOME CHECKS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
