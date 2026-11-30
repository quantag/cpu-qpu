# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""The oracle study's measurements (WP0 reproduction, WP1, WP2): bench/qarm_oracles/README.md.

For every instance in instances.json:
  generated   qoracle's phase oracle of predicates/bounded_subset_sum.c, the instance compiled in as constants
  library     manual.py's oracle, assembled from Qiskit's circuit library
  hand        hand.py's oracle, written gate by gate for this problem
  native      native/solve.c (-O2): the original loop (enumeration) and a dynamic program over (sum, items)
  direct      the direct-library path: qoracle and the same simulator called from Python on the C function, no
              binary and no packet
  application app/bss_search.c, one AArch64 executable reading the instance at run time: on a plain CPU (QEMU
              without a plugin: qarm_search's classical path) and under qarm_exec.py (QSEARCH: the runtime
              builds the oracle from the machine code and the instance in memory)
All three oracles are checked here, independently of qoracle's own verification: run as bit planes on every input
(X, CNOT, Toffoli, Z only), their signs must equal the reference predicate and every work qubit must return to 0.
Qubits, gates, Toffoli count and depth are counted by this script, the same way for all three.

Then the refusal boundary (predicates/unsupported.c), and a manifest of the environment.

    python3 bench/qarm_oracles/run.py [--out bench/qarm_oracles/results]
Needs qoracle (importable), clang with the AArch64 target, aarch64-linux-gnu-gcc, and QEMU user mode
(QARM_QEMU, or qemu-aarch64 on PATH)."""
import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import hand  # noqa: E402
import instances  # noqa: E402
import manual  # noqa: E402
import qarm_exec  # noqa: E402


def sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def counts(c):
    """qubits, gates by kind, Toffoli, T (7 per Toffoli), depth: the same accounting for every oracle."""
    level = [0] * c["n"]
    kinds = {"x": 0, "cx": 0, "ccx": 0, "z": 0}
    for g in c["list"]:
        if g[0] == "gphase":
            continue
        kinds[g[0]] += 1
        qs = g[1:]
        t = max(level[q] for q in qs) + 1
        for q in qs:
            level[q] = t
    return {"qubits": c["n"], "gates": sum(kinds.values()), "toffoli": kinds["ccx"], "cnot": kinds["cx"],
            "x": kinds["x"], "z": kinds["z"], "t_count": 7 * kinds["ccx"], "depth": max(level) if level else 0}


def check(c, inst):
    """Independent verification: signs on every input against the reference, work qubits back to 0."""
    try:
        sign = qarm_exec.oracle_signs(c, inst["width"])
    except qarm_exec.QarmError as e:
        return str(e)
    bad = [x for x in range(1 << inst["width"])
           if (sign[x] == -1) != instances.feasible(inst["W"], inst["T"], inst["K"], x)]
    return "ok" if not bad else f"wrong sign for x = {bad[:5]}"


def c_source(inst, d):
    """The predicate with the instance compiled in as constants."""
    src = os.path.join(d, inst["name"] + ".c")
    w = ", ".join(map(str, inst["W"]))
    open(src, "w").write(f"#define N {inst['width']}\nstatic const int W[N] = {{{w}}};\n"
                         f"#define T {inst['T']}\n#define K {inst['K']}\n"
                         + open(os.path.join(HERE, "predicates", "bounded_subset_sum.c")).read())
    return src


def generated(inst, d):
    import qoracle
    src = c_source(inst, d)
    t0 = time.perf_counter()
    o = qoracle.build(src, "feasible", [f"x:{inst['width']}"], mode="phase")
    secs = time.perf_counter() - t0
    c = o.circuit
    circ = {"n": c.nqubits, "first": dict((n, f) for n, f, _ in c.regs)["x"], "list": c.gates}
    r = o.report
    return dict(counts(circ), seconds=round(secs, 3), check=check(circ, inst),
                qoracle_report={k: r[k] for k in ("qubits", "toffoli", "depth", "loop_bound", "loop_bound_source",
                                                   "and_nodes", "xor_nodes") if k in r},
                qoracle_verification=r["verification"])


def library(inst):
    t0 = time.perf_counter()
    circ = manual.build(inst["W"], inst["T"], inst["K"])
    secs = time.perf_counter() - t0
    return dict(counts(circ), seconds=round(secs, 3), check=check(circ, inst), sum_bits=circ["sum_bits"],
                count_bits=circ["count_bits"])


def handmade(inst):
    t0 = time.perf_counter()
    circ = hand.build(inst["W"], inst["T"], inst["K"])
    secs = time.perf_counter() - t0
    return dict(counts(circ), seconds=round(secs, 3), check=check(circ, inst), sum_bits=circ["sum_bits"],
                count_bits=circ["count_bits"])


def native(inst, exe, reps=101):
    """The original loop and the dynamic program, -O2, median of reps runs in one process."""
    args = [str(reps), str(inst["width"]), str(inst["T"]), str(inst["K"])] + [str(w) for w in inst["W"]]
    out = {}
    for line in sh([exe] + args).stdout.split("\n"):
        if line.strip():
            name, x, t = line.split()
            x = int(x)
            ok = "none" if x < 0 else ("ok" if instances.feasible(inst["W"], inst["T"], inst["K"], x) else "FAILED")
            out[name] = {"answer": None if x < 0 else x, "answer_check": ok, "seconds": float(t)}
    return out


def direct(inst, d):
    """The direct-library path: qoracle's phase oracle of the C function, then the same simulation qarm_exec.py runs
    (every input as bit planes, BBHT on the signs), the answer checked by the reference predicate. No binary, no
    packet, one oracle build (the caller knows f returns 0 or 1)."""
    import qoracle
    src = c_source(inst, d)
    t0 = time.perf_counter()
    o = qoracle.build(src, "feasible", [f"x:{inst['width']}"], mode="phase")
    c = o.circuit
    circ = {"n": c.nqubits, "first": dict((n, f) for n, f, _ in c.regs)["x"], "list": c.gates}
    t1 = time.perf_counter()
    sign = qarm_exec.oracle_signs(circ, inst["width"])
    t2 = time.perf_counter()
    import numpy as np
    x, calls, rounds = qarm_exec.grover_signs(sign, inst["width"],
                                              lambda v: instances.feasible(inst["W"], inst["T"], inst["K"], v),
                                              rng=np.random.default_rng(1))
    t3 = time.perf_counter()
    return {"answer": x, "answer_check": "none" if x is None else
            ("ok" if instances.feasible(inst["W"], inst["T"], inst["K"], x) else "FAILED"),
            "oracle_calls": calls, "build_seconds": round(t1 - t0, 6), "simulate_seconds": round(t2 - t1, 6),
            "grover_seconds": round(t3 - t2, 6), "seconds": round(t3 - t0, 6)}


def application(inst, exe, qemu):
    args = [str(inst["width"]), str(inst["T"]), str(inst["K"])] + [str(w) for w in inst["W"]]
    out = {}
    t0 = time.perf_counter()
    p = sh(qemu + [exe] + args)
    out["cpu"] = {"stdout": p.stdout.strip(), "seconds": round(time.perf_counter() - t0, 3)}
    t0 = time.perf_counter()
    p = sh([sys.executable, os.path.join(ROOT, "qarm_exec.py"), exe] + args, env=dict(os.environ, QCPU_SEED="1"))
    note = re.search(r"\[qarm: (QSEARCH .*)\]", p.stderr)
    m = re.search(r"(\d+)-qubit, (\d+)-gate oracle", p.stderr)
    calls = re.search(r"(\d+) oracle calls (?:in|\()(\d+)? ?rounds?", p.stderr) or re.search(r"(\d+) oracle calls", p.stderr)
    times = re.search(r"times: oracle built and verified ([\d.]+) s, simulated on every input ([\d.]+) s, Grover "
                      r"([\d.]+) s", p.stderr)
    out["qarm_exec"] = {"stdout": p.stdout.strip(), "seconds": round(time.perf_counter() - t0, 3),
                        "build_seconds": float(times[1]) if times else None,
                        "simulate_seconds": float(times[2]) if times else None,
                        "grover_seconds": float(times[3]) if times else None,
                        "note": note.group(1) if note else p.stderr.strip()[-300:],
                        "oracle_qubits": int(m[1]) if m else None, "oracle_gates": int(m[2]) if m else None,
                        "oracle_calls": int(calls[1]) if calls else None}
    for k in ("cpu", "qarm_exec"):
        s = out[k]["stdout"]
        f = re.search(r"found (\d+) check (\w+)", s)
        out[k]["answer"] = int(f[1]) if f else None
        out[k]["answer_check"] = f[2] if f else ("none" if "none" in s else "?")
        out[k]["path"] = (re.search(r"path (\w+)", s) or [None, None])[1]
    out["executable_sha256"] = sha256(exe)
    return out


def sha256(path):
    import hashlib
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def refusals(exe, qemu):
    p = sh([sys.executable, os.path.join(ROOT, "qarm_exec.py"), exe])
    cpu = sh(qemu + [exe]).stdout.split("\n")
    rows = []
    for line, reason in zip(p.stdout.strip().split("\n"),
                            re.findall(r"QSEARCH (\w+)[,:] (.*)\]$", p.stderr, re.M)):
        rows.append({"function": reason[0], "runtime": reason[1], "program_output": line,
                     "same_as_cpu": line in cpu})
    return rows


def manifest():
    def first(cmd):
        try:
            return sh(cmd).stdout.splitlines()[0]
        except (OSError, IndexError):
            return None

    def rev(path):
        head = first(["git", "-C", path, "rev-parse", "HEAD"])
        dirty = sh(["git", "-C", path, "status", "--porcelain", "--untracked-files=no"]).stdout.strip()
        return head and head + ("-dirty" if dirty else "")

    import importlib.metadata as md
    vers = {}
    for p in ("qiskit", "numpy", "unicorn", "capstone", "lief"):
        try:
            vers[p] = md.version(p)
        except md.PackageNotFoundError:
            vers[p] = None
    import qoracle
    cpu = next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), None) \
        if os.path.exists("/proc/cpuinfo") else platform.processor()
    def installed_rev(dist):
        """The commit pip installed a package from (its direct_url.json), when it was installed from git."""
        try:
            url = json.loads(md.distribution(dist).read_text("direct_url.json") or "{}")
            return url.get("vcs_info", {}).get("commit_id")
        except md.PackageNotFoundError:
            return None

    qrev = rev(os.path.dirname(os.path.dirname(qoracle.__file__))) or installed_rev("qoracle")
    return {"cpu_qpu_revision": rev(ROOT), "qoracle_revision": qrev,
            "qoracle_path": os.path.dirname(qoracle.__file__), "os": platform.platform(), "cpu": cpu,
            "cores": os.cpu_count(), "python": platform.python_version(), "packages": vers,
            "clang": first(["clang", "--version"]), "aarch64_gcc": first(["aarch64-linux-gnu-gcc", "--version"]),
            "app_flags": "aarch64-linux-gnu-gcc -O1 -iquote include", "qoracle_flags": "clang -O1 (qoracle's default)",
            "qemu": first([qemu_cmd()[0], "--version"]), "seeds": {"instances": instances.SEED, "QCPU_SEED": 1}}


def qemu_cmd():
    q = os.environ.get("QARM_QEMU") or shutil.which("qemu-aarch64")
    if not q:
        raise SystemExit("needs QEMU user mode: QARM_QEMU or qemu-aarch64 on PATH")
    return [q] + ([] if platform.machine() == "aarch64" else ["-L", "/usr/aarch64-linux-gnu"])


def fmt_s(t):
    if t is None:
        return "—"
    if t < 1e-6:
        return f"{t * 1e9:.0f} ns"
    return f"{t * 1e6:.1f} µs" if t < 1e-3 else f"{t * 1e3:.1f} ms" if t < 1 else f"{t:.2f} s"


def write_md(path, res):
    m = res["manifest"]
    L = ["# Oracle study: measurements (WP1, WP2)", "",
         f"cpu-qpu {(m['cpu_qpu_revision'] or 'unknown')[:7]}, qoracle {(m['qoracle_revision'] or 'unknown')[:7]}; "
         f"{m['cpu']}, {m['cores']} cores. Produced by `python3 bench/qarm_oracles/run.py`. Every oracle below was "
         "checked by this script on every input (signs equal the reference predicate, work qubits back to 0), "
         "independently of qoracle's own check. Every answer below was checked by the reference predicate.", "",
         "## Phase oracles: generated from the C function, assembled from Qiskit's library, written by hand", "",
         "All in X, CNOT, Toffoli, Z; T count = 7 per Toffoli; depth over that gate set, unrouted.", "",
         "| instance | width | solutions | generated: qubits | Toffoli | depth | library: qubits | Toffoli | depth "
         "| hand: qubits | Toffoli | depth | gen/hand qubits | gen/hand Toffoli | checks |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in res["rows"]:
        g, l, h = r["generated"], r["library"], r["hand"]
        L.append(f"| {r['name']} | {r['width']} | {r['solutions']} | {g['qubits']} | {g['toffoli']} | {g['depth']} | "
                 f"{l['qubits']} | {l['toffoli']} | {l['depth']} | {h['qubits']} | {h['toffoli']} | {h['depth']} | "
                 f"{g['qubits'] / h['qubits']:.1f} | {g['toffoli'] / h['toffoli']:.2f} | "
                 f"{g['check']}, {l['check']}, {h['check']} |")
    L += ["", "## Time to an answer (software; no quantum hardware)", "",
          "Native: -O2, median of 101 runs in one process. Direct: qoracle and the simulator called from Python on "
          "the C function (one oracle build). QSEARCH: the application under qarm_exec.py (two oracle builds: one "
          "to prove the result is 0 or 1, then the phase oracle), its own timings, and the whole process. "
          "\"Simulated\" is the oracle's gates on every input; \"Grover\" is BBHT on the resulting signs.", "",
          "| instance | enumerate | DP | direct: build | simulated | Grover | QSEARCH: build | simulated | Grover | "
          "process |", "|---|---|---|---|---|---|---|---|---|---|"]
    for r in res["rows"]:
        n, dr, q = r["native"], r["direct"], r["application"]["qarm_exec"]
        L.append(f"| {r['name']} | {fmt_s(n['enumerate']['seconds'])} | {fmt_s(n['dp']['seconds'])} | "
                 f"{fmt_s(dr['build_seconds'])} | {fmt_s(dr['simulate_seconds'])} | {fmt_s(dr['grover_seconds'])} | "
                 f"{fmt_s(q['build_seconds'])} | {fmt_s(q['simulate_seconds'])} | {fmt_s(q['grover_seconds'])} | "
                 f"{fmt_s(q['seconds'])} |")
    L += ["", "## Answers", "",
          "| instance | enumerate | DP | direct (Grover) | CPU path | QSEARCH | QSEARCH oracle (runtime instance) | "
          "oracle calls |", "|---|---|---|---|---|---|---|---|"]

    def ans(d):
        return "none" if d["answer"] is None else f"{d['answer']} ({d['answer_check']})"
    for r in res["rows"]:
        a = r["application"]
        L.append(f"| {r['name']} | {ans(r['native']['enumerate'])} | {ans(r['native']['dp'])} | {ans(r['direct'])} | "
                 f"{ans(a['cpu'])} | {ans(a['qarm_exec'])} | {a['qarm_exec']['oracle_qubits']} qubits, "
                 f"{a['qarm_exec']['oracle_gates']} gates | {a['qarm_exec']['oracle_calls']} |")
    L += ["", "## Refusals (predicates/unsupported.c through QSEARCH)", "",
          "| function | runtime | program output | as on the CPU |", "|---|---|---|---|"]
    for r in res["refusals"]:
        L.append(f"| {r['function']} | {r['runtime']} | {r['program_output']} | {'yes' if r['same_as_cpu'] else 'NO'} |")
    open(path, "w").write("\n".join(L) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default=os.path.join(HERE, "results"))
    ap.add_argument("--widths", default=None, help="comma-separated widths (default: all)")
    a = ap.parse_args()
    data = json.load(open(os.path.join(HERE, "instances.json")))
    assert data == json.loads(json.dumps(instances.generate())), "instances.json differs from instances.py: regenerate"
    widths = {int(w) for w in a.widths.split(",")} if a.widths else None
    qemu = qemu_cmd()
    res = {"manifest": manifest(), "rows": []}
    with tempfile.TemporaryDirectory() as d:
        exe, uns = os.path.join(d, "bss_search"), os.path.join(d, "unsupported_search")
        solve = os.path.join(d, "solve")
        p = sh(["gcc", "-O2", os.path.join(HERE, "native", "solve.c"), "-o", solve])
        if p.returncode:
            raise SystemExit(p.stderr)
        for src, out in (("bss_search.c", exe), ("unsupported_search.c", uns)):
            p = sh(["aarch64-linux-gnu-gcc", "-O1", "-iquote", os.path.join(ROOT, "include"),
                    os.path.join(HERE, "app", src), "-o", out])
            if p.returncode:
                raise SystemExit(p.stderr)
        for inst in data["instances"]:
            if widths and inst["width"] not in widths:
                continue
            row = {k: inst[k] for k in ("name", "width", "kind", "solutions", "W", "T", "K")}
            row["generated"] = generated(inst, d)
            row["library"] = library(inst)
            row["hand"] = handmade(inst)
            row["native"] = native(inst, solve)
            row["direct"] = direct(inst, d)
            row["application"] = application(inst, exe, qemu)
            res["rows"].append(row)
            g, l, h, q = row["generated"], row["library"], row["hand"], row["application"]["qarm_exec"]
            print(f"{inst['name']}: generated {g['qubits']}q {g['toffoli']}T ({g['check']}); library {l['qubits']}q "
                  f"{l['toffoli']}T ({l['check']}); hand {h['qubits']}q {h['toffoli']}T ({h['check']}); QSEARCH "
                  f"{q['answer']} ({q['answer_check']}); direct {row['direct']['answer']} "
                  f"({row['direct']['answer_check']}); enumerate {row['native']['enumerate']['seconds'] * 1e6:.1f} us",
                  flush=True)
        res["refusals"] = refusals(uns, qemu)
    os.makedirs(a.out, exist_ok=True)
    json.dump(res, open(os.path.join(a.out, "results.json"), "w"), indent=1,
              default=lambda o: o.item() if hasattr(o, "item") else str(o))     # numpy scalars
    write_md(os.path.join(a.out, "results.md"), res)
    print("wrote", os.path.join(a.out, "results.md"))


if __name__ == "__main__":
    main()
