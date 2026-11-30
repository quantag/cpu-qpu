# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""WP4: the complete cost (docs/qarm_oracle_study.md, section 7c). Writes results/wp4.md, results/wp4.json.

  construction  qoracle's build of the generated oracle split into its parts: compiling the C file, measuring
                the loop bound (f run on every input), symbolic execution and the circuit, and verification
                (circuit against the CPU emulator on every input); peak memory of a whole build, in its own process
  search        what a complete search costs, for each oracle:
                  known M   the textbook schedule when the number of solutions M is known (ground truth, a
                            separate condition: the runtime does not know M): k = floor(pi / 4 theta) iterations,
                            success sin^2((2k + 1) theta), runs to reach 95%, Toffolis and depth of those runs
                  unknown M BBHT as the runtime runs it, 400 seeds: oracle calls (mean, median, 95th percentile),
                            classical checks, success within the budget
                each iteration is the oracle and a diffuser (H, X, a multi-controlled Z on the n inputs: a V-chain
                of 2(n - 3) + 1 Toffolis on clean work qubits the oracle already has, X, H)
  device        one Grover iteration routed onto IBM Fez's model (156 qubits, heavy hex, cz/rz/sx/x), Qiskit
                level 1, seed 1: two-qubit gates, depth, qubits used. An oracle wider than the device: "does not fit"
  execution     the application under qarm_exec.py, cold (empty oracle cache) and warm (QARM_ORACLE_CACHE)

    python3 bench/qarm_oracles/cost.py [--out bench/qarm_oracles/results] [--widths 4,6,8,10,12]"""
import argparse
import json
import math
import os
import random
import re
import statistics
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check  # noqa: E402
import equiv  # noqa: E402
import instances  # noqa: E402
import run  # noqa: E402

SEEDS = 400
TARGET = 0.95


def _timed_build(src, spec):
    """One qoracle build with its parts timed by wrapping the functions build calls: compiling, the loop-bound
    measurement (the CPU emulator on every input; 0 when qoracle derives the bound from the code, which is then
    part of translation), verification; translation is the rest."""
    import qoracle
    from qoracle import frontend, verify
    t = {"compile": 0.0, "loop_bound": 0.0, "verify": 0.0}
    saved = (frontend.compile_c, verify.CPU.back_edges, qoracle.check_oracle)

    def wrap(key, fn):
        def w(*a, **k):
            t0 = time.perf_counter()
            try:
                return fn(*a, **k)
            finally:
                t[key] += time.perf_counter() - t0
        return w
    frontend.compile_c = wrap("compile", saved[0])
    verify.CPU.back_edges = wrap("loop_bound", saved[1])
    qoracle.check_oracle = wrap("verify", saved[2])
    try:
        t0 = time.perf_counter()
        o = qoracle.build(src, "feasible", spec, mode="phase")
        t["total"] = time.perf_counter() - t0
    finally:
        frontend.compile_c, verify.CPU.back_edges, qoracle.check_oracle = saved
    t["translate"] = t["total"] - t["compile"] - t["loop_bound"] - t["verify"]
    return o, t


def construction(inst, d, reps=5):
    src = run.c_source(inst, d)
    spec = [f"x:{inst['width']}"]
    runs = []
    for _ in range(reps):
        o, t = _timed_build(src, spec)
        runs.append(t)
    med = {k: statistics.median(r[k] for r in runs) for k in runs[0]}
    # the peak resident size of the process itself (VmHWM, reset by exec; ru_maxrss is not, and would report the
    # parent's size for a child it forked)
    hwm = "print(next(l.split()[1] for l in open('/proc/self/status') if l.startswith('VmHWM')))"
    code = f"import qoracle; qoracle.build({src!r}, 'feasible', {spec!r}, mode='phase'); {hwm}"
    p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    base = subprocess.run([sys.executable, "-c", f"import qoracle; {hwm}"], capture_output=True, text=True)
    v = o.report["verification"]
    return dict(med, loop_bound_value=o.report["loop_bound"],
                loop_bound_source=("derived" if str(o.report.get("loop_bound_source")).startswith("derived") else "measured"),
                verified_inputs=v["inputs_tested"],
                exhaustive=v["exhaustive"], reps=reps,
                peak_rss_mb=int(p.stdout.strip()) / 1024 if p.stdout.strip() else None,
                import_rss_mb=int(base.stdout.strip()) / 1024 if base.stdout.strip() else None)


def diffuser(n, first, anc):
    """2|s><s| - I up to a global phase, on inputs first .. first + n - 1; anc: n - 3 clean work qubits."""
    xs = list(range(first, first + n))
    g = [("h", q) for q in xs] + [("x", q) for q in xs] + [("h", xs[-1])]
    ctrl, tgt = xs[:-1], xs[-1]
    k = len(ctrl)
    if k == 1:
        g.append(("cx", ctrl[0], tgt))
    elif k == 2:
        g.append(("ccx", ctrl[0], ctrl[1], tgt))
    else:
        chain = [("ccx", ctrl[0], ctrl[1], anc[0])] + [("ccx", ctrl[j], anc[j - 2], anc[j - 1]) for j in range(2, k - 1)]
        g += chain + [("ccx", ctrl[k - 1], anc[k - 3], tgt)] + list(reversed(chain))
    g += [("h", xs[-1])] + [("x", q) for q in xs] + [("h", q) for q in xs]
    return g


def iteration(c, n):
    work = [q for q in range(c["n"]) if not c["first"] <= q < c["first"] + n]
    return [g for g in c["list"] if g[0] != "gphase"] + diffuser(n, c["first"], work[:max(0, n - 3)])


def depth(nq, gates):
    level = [0] * nq
    for g in gates:
        qs = g[1:]
        t = max(level[q] for q in qs) + 1
        for q in qs:
            level[q] = t
    return max(level)


def search(inst, circs):
    n, M = inst["width"], inst["solutions"]
    N = 1 << n
    out = {}
    if M:
        th = math.asin(math.sqrt(M / N))
        k = max(0, int(math.floor(math.pi / (4 * th))))
        p = math.sin((2 * k + 1) * th) ** 2
        reps = 1 if p >= TARGET else math.ceil(math.log(1 - TARGET) / math.log(1 - p))
        out["known_m"] = {"iterations": k, "success": p, "runs_for_95": reps, "oracle_calls": k * reps}
    sign = [(-1 if instances.feasible(inst["W"], inst["T"], inst["K"], x) else 1) for x in range(N)]
    import numpy as np
    s = np.array(sign, dtype=np.int8)
    import qarm_exec
    calls, checks, found = [], [], 0
    for seed in range(SEEDS):
        x, c, r = qarm_exec.grover_signs(s, n, lambda v: sign[v] == -1, rng=random.Random(seed))
        calls.append(c)
        checks.append(r)
        found += x is not None
    q = sorted(calls)
    out["bbht"] = {"seeds": SEEDS, "success_within_budget": found / SEEDS, "calls_mean": statistics.mean(calls),
                   "calls_median": statistics.median(calls), "calls_p95": q[int(0.95 * (len(q) - 1))],
                   "classical_checks_mean": statistics.mean(checks), "budget": 4.5 * math.sqrt(N) + 4}
    out["per_oracle"] = {}
    for name, c in circs.items():
        it = iteration(c, n)
        t_it = sum(g[0] == "ccx" for g in it)
        d_it = depth(c["n"], it)
        row = {"qubits": c["n"], "toffoli_per_iteration": t_it, "depth_per_iteration": d_it}
        if "known_m" in out:
            km = out["known_m"]
            row.update(known_m_toffoli=t_it * km["oracle_calls"], known_m_depth_per_run=d_it * km["iterations"])
        row["bbht_mean_toffoli"] = t_it * out["bbht"]["calls_mean"]
        out["per_oracle"][name] = row
    return out


def device(inst, circs):
    """One Grover iteration of each oracle routed onto Fez's model."""
    import warnings
    warnings.filterwarnings("ignore")
    from qiskit import transpile
    from qiskit_ibm_runtime.fake_provider import FakeFez
    dev = FakeFez()
    out = {}
    for name, c in circs.items():
        if c["n"] > dev.num_qubits:
            out[name] = {"fits": False, "qubits": c["n"], "device_qubits": dev.num_qubits}
            continue
        qc = equiv.to_qiskit(c["n"], iteration(c, inst["width"]))
        t0 = time.perf_counter()
        t = transpile(qc, dev, optimization_level=1, seed_transpiler=1)
        secs = time.perf_counter() - t0
        ops = t.count_ops()
        used = len({t.find_bit(q).index for inst_ in t.data for q in inst_.qubits})
        logical_2q = sum(1 for g in iteration(c, inst["width"]) if g[0] == "cx") + 6 * sum(
            1 for g in iteration(c, inst["width"]) if g[0] == "ccx")
        out[name] = {"fits": True, "qubits": c["n"], "qubits_used": used, "two_qubit": ops.get("cz", 0),
                     "two_qubit_unrouted": logical_2q, "routing_overhead": ops.get("cz", 0) / max(1, logical_2q),
                     "depth": t.depth(), "transpile_seconds": round(secs, 2)}
    return out


def execution(inst, exe):
    args = [str(inst["width"]), str(inst["T"]), str(inst["K"])] + [str(w) for w in inst["W"]]
    out = {}
    with tempfile.TemporaryDirectory() as cache:
        for label in ("cold", "warm"):
            t0 = time.perf_counter()
            p = run.sh([sys.executable, os.path.join(run.ROOT, "qarm_exec.py"), exe] + args,
                       env=dict(os.environ, QCPU_SEED="1", QARM_ORACLE_CACHE=cache))
            wall = time.perf_counter() - t0
            m = re.search(r"times: oracle (built and verified|from the cache) ([\d.]+) s, simulated on every input "
                          r"([\d.]+) s, Grover ([\d.]+) s", p.stderr)
            f = re.search(r"found (\d+) check (\w+)", p.stdout)
            out[label] = {"wall": wall, "oracle_source": m[1] if m else None, "oracle": float(m[2]) if m else None,
                          "simulate": float(m[3]) if m else None, "grover": float(m[4]) if m else None,
                          "answer_check": f[2] if f else ("none" if "none" in p.stdout else "?")}
    return out


def fmt(t):
    return run.fmt_s(t)


def write_md(path, res):
    m = res["manifest"]
    L = ["# Oracle study: the complete cost (WP4)", "",
         f"cpu-qpu {(m['cpu_qpu_revision'] or 'unknown')[:7]}, qoracle {(m['qoracle_revision'] or 'unknown')[:7]}; "
         f"{m['cpu']}, {m['cores']} cores. Produced by `python3 bench/qarm_oracles/cost.py`. Software simulation "
         "and resource counts; no quantum hardware.", "",
         "## Construction of the generated oracle (qoracle, the instance compiled in)", "",
         "Median of 5 builds in one process. Peak memory: the whole build in its own process, and in brackets that "
         "process with qoracle imported and nothing built.", "",
         "| instance | compile | loop bound: how, time | translate | verify (every input) | total | inputs "
         "verified | peak memory |", "|---|---|---|---|---|---|---|---|"]
    for r in res["rows"]:
        c = r["construction"]
        L.append(f"| {r['name']} | {fmt(c['compile'])} | {'derived, in translate' if c.get('loop_bound_source') == 'derived' else 'measured, ' + fmt(c['loop_bound'])} | {fmt(c['translate'])} | "
                 f"{fmt(c['verify'])} | {fmt(c['total'])} | {c['verified_inputs']}"
                 f"{' (all)' if c['exhaustive'] else ''} | {c['peak_rss_mb']:.0f} MB ({c['import_rss_mb']:.0f}) |")
    L += ["", "## Search", "",
          "Known M is a separate condition: it uses the true number of solutions, which the runtime does not "
          "have. Unknown M is BBHT as the runtime runs it (400 seeds).", "",
          "| instance | M | known M: iterations | success | runs for 95% | oracle calls | BBHT: success in budget | "
          "calls mean | median | 95th pct | classical checks |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in res["rows"]:
        s, b = r["search"], r["search"]["bbht"]
        k = s.get("known_m")
        kk = (f"{k['iterations']} | {k['success']:.3f} | {k['runs_for_95']} | {k['oracle_calls']}" if k
              else "— | — | — | —")
        L.append(f"| {r['name']} | {r['solutions']} | {kk} | {b['success_within_budget']:.3f} | {b['calls_mean']:.1f} | "
                 f"{b['calls_median']:.0f} | {b['calls_p95']} | {b['classical_checks_mean']:.1f} |")
    L += ["", "Per oracle: one iteration is the oracle and the diffuser.", "",
          "| instance | oracle | qubits | Toffoli per iteration | depth per iteration | known M: Toffoli in all | "
          "BBHT: Toffoli, mean |", "|---|---|---|---|---|---|---|"]
    for r in res["rows"]:
        for name, o in r["search"]["per_oracle"].items():
            L.append(f"| {r['name']} | {name} | {o['qubits']} | {o['toffoli_per_iteration']} | "
                     f"{o['depth_per_iteration']} | {o.get('known_m_toffoli', '—')} | {o['bbht_mean_toffoli']:.0f} |")
    L += ["", "## One iteration on IBM Fez's model (156 qubits, heavy hex)", "",
          "| instance | oracle | qubits | fits | two-qubit gates routed | unrouted (6 per Toffoli) | routing factor | "
          "depth | transpile |", "|---|---|---|---|---|---|---|---|---|"]
    for r in res["rows"]:
        for name, d in r["device"].items():
            if not d["fits"]:
                L.append(f"| {r['name']} | {name} | {d['qubits']} | no: {d['qubits']} > {d['device_qubits']} | — | — "
                         "| — | — | — |")
            else:
                L.append(f"| {r['name']} | {name} | {d['qubits']} | yes ({d['qubits_used']} used) | {d['two_qubit']} | "
                         f"{d['two_qubit_unrouted']} | {d['routing_overhead']:.2f} | {d['depth']} | "
                         f"{d['transpile_seconds']} s |")
    L += ["", "## Execution: the application under qarm_exec.py, cold and with the oracle cache", "",
          "| instance | cold: oracle | simulate | Grover | process | warm: oracle | simulate | Grover | process | "
          "answers |", "|---|---|---|---|---|---|---|---|---|---|"]
    for r in res["rows"]:
        e = r["execution"]
        c, w = e["cold"], e["warm"]
        L.append(f"| {r['name']} | {fmt(c['oracle'])} | {fmt(c['simulate'])} | {fmt(c['grover'])} | {fmt(c['wall'])} | "
                 f"{fmt(w['oracle'])} ({w['oracle_source']}) | {fmt(w['simulate'])} | {fmt(w['grover'])} | "
                 f"{fmt(w['wall'])} | {c['answer_check']}, {w['answer_check']} |")
    open(path, "w").write("\n".join(L) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default=os.path.join(HERE, "results"))
    ap.add_argument("--widths", default="4,6,8,10,12")
    a = ap.parse_args()
    widths = [int(w) for w in a.widths.split(",")]
    data = json.load(open(os.path.join(HERE, "instances.json")))["instances"]
    res = {"manifest": run.manifest(), "rows": []}
    with tempfile.TemporaryDirectory() as d:
        exe = os.path.join(d, "bss_search")
        p = run.sh(["aarch64-linux-gnu-gcc", "-O1", "-iquote", os.path.join(run.ROOT, "include"),
                    os.path.join(HERE, "app", "bss_search.c"), "-o", exe])
        if p.returncode:
            raise SystemExit(p.stderr)
        for inst in data:
            if inst["width"] not in widths or inst["kind"] == "several" and inst["width"] not in (4, 12):
                continue
            row = {k: inst[k] for k in ("name", "width", "kind", "solutions")}
            circs = check.oracles(inst, d)
            row["construction"] = construction(inst, d)
            row["search"] = search(inst, circs)
            row["device"] = device(inst, circs) if inst["kind"] == "one" else {}
            row["execution"] = execution(inst, exe)
            res["rows"].append(row)
            print(inst["name"], "built", fmt(row["construction"]["total"]), "bbht",
                  row["search"]["bbht"]["success_within_budget"], "device",
                  {k: v.get("two_qubit", "no fit") for k, v in row["device"].items()}, flush=True)
    os.makedirs(a.out, exist_ok=True)
    json.dump(res, open(os.path.join(a.out, "wp4.json"), "w"), indent=1,
              default=lambda o: o.item() if hasattr(o, "item") else str(o))
    write_md(os.path.join(a.out, "wp4.md"), res)
    print("wrote", os.path.join(a.out, "wp4.md"))


if __name__ == "__main__":
    main()
