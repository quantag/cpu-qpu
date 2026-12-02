# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""Q-ARM against CUDA-Q on the same CPU: five workloads, written once in Q-ARM C (bench/qarm) and once in CUDA-Q
Python (bench/cudaq), the same mathematics in both (bench/README.md).

  python3 bench/run.py [--quick] [--out bench/results]

Each program prints "result ..." (checked against the others: exact values to 1e-8, shot counts within
statistics) and "time COLD WARM": the quantum part's wall time on the first call and on a second one in the same
process (CUDA-Q compiles a kernel on its first call). Each is run 3 times; the medians are reported, and the
process's whole wall time (start-up and imports included). Q-ARM runs three ways:
  plain   the binary alone: qarm.h's own state vector (the classical path), -O2 -fopenmp
  native  linked with libqarm (-DQARM_RUNTIME), its exact backend
  qemu    the same AArch64 binary as a user runs it, under QEMU with the plugin (QARM_QEMU, if set)
"""
import argparse
import json
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BENCH = os.path.join(ROOT, "bench")
INC = os.path.join(ROOT, "include")
LIB = [os.path.join(ROOT, "runtime", "libqarm", f) for f in ("qarm_rt.c", "qarm_sim.c", "qarm_json.c", "qarm_ibm.c", "qarm_qdmi.c", "qarm_qrmi.c",
                                                              "qarm_target.c", "qarm_resynth.c", "qarm_search.c")]
LIB += ["-iquote", os.path.join(ROOT, "runtime", "libqarm", "qdmi")]   # the qdmi backend's vendored QDMI headers
WORKLOADS = [  # name, what, sizes (quick sizes), the size's meaning, CUDA-Q's largest size
    ("ghz", "GHZ state, 1000 shots", [8, 12, 16, 20], [8, 12], "qubits", 20),
    ("qaoa", "QAOA MaxCut, 3 layers, 20 energies", [8, 12, 16, 20], [8, 12], "qubits", 16),
    ("vqe_grad", "VQE energy and gradient, 5n parameters", [8, 12, 16, 20], [8, 12], "qubits", 16),
    ("trotter", "Trotter evolution, order 2, 50 steps", [8, 12, 16, 20], [8, 12], "qubits", 20),
    ("dynamic", "repetition code with feed-forward, 2000 shots, 5 qubits", [1, 4, 16], [1, 4], "rounds", 16),
]
# CUDA-Q's qpp-cpu takes about 10 s for one expectation value at 20 qubits on the reference machine, so QAOA
# (40 of them) and the VQE gradient (402) at 20 qubits would run for 7 minutes to over an hour per process:
# they are not run, and the tables say so. Trotter at 20 qubits runs into the limit below.
REPEAT = 3
SLOW = 60                                         # a process slower than this runs once, not REPEAT times
LIMIT = 900                                       # seconds for one process


class Declined(Exception):
    """The program's classical path refused the size (exit 2): Q-ARM plain stops at 12 qubits."""


def sh(cmd, env=None, timeout=LIMIT, declinable=False):
    t0 = time.perf_counter()
    p = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=timeout)
    wall = time.perf_counter() - t0
    if p.returncode == 2 and declinable:
        raise Declined(p.stderr.strip())
    if p.returncode:
        raise RuntimeError(" ".join(cmd) + "\n" + p.stdout + p.stderr)
    return p.stdout, wall


def parse(out):
    res = re.search(r"^result \S+ (.*)$", out, re.M)
    tm = re.search(r"^time (\S+) (\S+)$", out, re.M)
    if not res or not tm:
        raise RuntimeError("no result or time in:\n" + out)
    return res.group(1), float(tm.group(1)), float(tm.group(2))


def lines_of_code(path):
    """Lines that are not blank and not only a comment (the license header and docstrings excluded)."""
    text = open(path).read()
    if path.endswith(".py"):
        text = re.sub(r'"""(.|\n)*?"""', "", text)
        return sum(1 for l in text.splitlines() if l.strip() and not l.strip().startswith("#"))
    text = re.sub(r"/\*(.|\n)*?\*/", "", text)
    return sum(1 for l in text.splitlines() if l.strip() and not l.strip().startswith("//"))


def agree(name, size, results):
    """Every implementation's result against the first one's."""
    vals = {k: v for k, v in results.items()}
    ref_k, ref = next(iter(vals.items()))
    for k, v in vals.items():
        a, b = ref.split(), v.split()
        if name in ("ghz", "dynamic"):            # "<good> of <shots>"
            ga, gb, shots = int(a[0]), int(b[0]), int(a[2])
            if name == "ghz":
                assert ga == gb == shots, (name, size, k, v)
            else:                                 # the same rate within 5 standard deviations
                p = (ga + gb) / (2 * shots)
                sd = (2 * p * (1 - p) / shots) ** 0.5 * shots + 1
                assert abs(ga - gb) <= 5 * sd, (name, size, ref_k, ref, k, v)
        else:
            for x, y in zip(map(float, a), map(float, b)):
                assert abs(x - y) <= 1e-8 * max(1.0, abs(x)), (name, size, ref_k, ref, k, v)


def build(d, have_qemu):
    cc = os.environ.get("CC", "gcc")
    exes = {}
    for name, *_ in WORKLOADS:
        src = os.path.join(BENCH, "qarm", name + ".c")
        base = [cc, "-O2", "-fopenmp", "-iquote", INC, "-iquote", os.path.join(BENCH, "qarm")]
        exes["plain", name] = os.path.join(d, name + "_plain")
        sh(base + [src, "-o", exes["plain", name], "-lm"])
        exes["native", name] = os.path.join(d, name + "_native")
        sh(base + ["-DQARM_RUNTIME", "-DQARM_NO_CURL", src] + LIB + ["-o", exes["native", name], "-lm"])
        if have_qemu:
            exes["qemu", name] = os.path.join(d, name + ".a64")
            sh(["aarch64-linux-gnu-gcc", "-O2", "-iquote", INC, "-iquote", os.path.join(BENCH, "qarm"), src, "-o",
                exes["qemu", name], "-lm"])
    return exes


def qemu_cmd(d):
    """The plugin built for QARM_QEMU's QEMU, or None."""
    q, inc = os.environ.get("QARM_QEMU"), os.environ.get("QARM_QEMU_INCLUDE")
    if not (q and inc and os.path.exists(q) and shutil.which("aarch64-linux-gnu-gcc") and shutil.which("cmake")):
        return None
    qb = os.path.join(d, "qemu")
    sh(["cmake", "-S", os.path.join(ROOT, "runtime", "qemu"), "-B", qb, f"-DQEMU_PLUGIN_INCLUDE={inc}"])
    sh(["cmake", "--build", qb])
    sysroot = [] if platform.machine() == "aarch64" else ["-L", "/usr/aarch64-linux-gnu"]
    return [q] + sysroot + ["-plugin", os.path.join(qb, "libqarm-qemu.so")]


def cpu_name():
    try:
        for l in open("/proc/cpuinfo"):
            if l.startswith("model name"):
                return l.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--quick", action="store_true", help="the small sizes only (a test)")
    ap.add_argument("--out", default=os.path.join(BENCH, "results"), help="where results.md and results.json go")
    a = ap.parse_args()
    import cudaq
    env = dict(os.environ, QARM_CONFIG=os.path.join(tempfile.gettempdir(), "qarm-bench-none.json"),
               PYTHONWARNINGS="ignore")
    rows, info = [], {"cpu": cpu_name(), "cores": os.cpu_count(), "cudaq": cudaq.__version__.split()[2]
                      if cudaq.__version__.startswith("CUDA-Q Version") else cudaq.__version__,
                      "target": cudaq.get_target().name, "python": platform.python_version(),
                      "cc": subprocess.run([os.environ.get("CC", "gcc"), "--version"], capture_output=True,
                                           text=True).stdout.splitlines()[0]}
    with tempfile.TemporaryDirectory() as d:
        qemu = qemu_cmd(d)
        exes = build(d, qemu is not None)
        impls = ["plain", "native"] + (["qemu"] if qemu else []) + ["cudaq"]
        for name, what, sizes, quick, unit, cudaq_max in WORKLOADS:
            for size in (quick if a.quick else sizes):
                results, row = {}, {"workload": name, "what": what, "size": size, "unit": unit}
                for impl in impls:
                    if impl == "cudaq":
                        cmd = [sys.executable, os.path.join(BENCH, "cudaq", name + ".py"), str(size)]
                    elif impl == "qemu":
                        cmd = qemu + [exes["qemu", name], str(size)]
                    else:
                        cmd = [exes[impl, name], str(size)]
                    if impl == "cudaq" and size > cudaq_max:
                        row[impl] = None
                        row["skipped"] = True
                        continue
                    runs = []
                    try:
                        for _ in range(REPEAT):
                            out, wall = sh(cmd, env, declinable=impl == "plain" and size > 12)
                            res, cold, warm = parse(out)
                            runs.append((cold, warm, wall))
                            if wall > SLOW:
                                break
                    except Declined:
                        row[impl] = None
                        continue
                    except subprocess.TimeoutExpired:
                        row[impl] = None
                        row["timeout"] = True
                        print(f"{name} {size}: {impl} over {LIMIT} s", flush=True)
                        continue
                    results[impl] = res
                    row[impl] = {k: statistics.median(r[i] for r in runs) for i, k in enumerate(("cold", "warm", "wall"))}
                    row[impl]["result"] = res
                    row[impl]["runs"] = len(runs)
                agree(name, size, results)
                rows.append(row)
                print(f"{name} {size} {unit}: " + ", ".join(
                    f"{k} {row[k]['warm']:.4g}s" for k in impls if row.get(k)), flush=True)
    loc = {name: {"qarm": lines_of_code(os.path.join(BENCH, "qarm", name + ".c")),
                  "cudaq": lines_of_code(os.path.join(BENCH, "cudaq", name + ".py"))} for name, *_ in WORKLOADS}
    os.makedirs(a.out, exist_ok=True)
    json.dump({"info": info, "rows": rows, "lines": loc}, open(os.path.join(a.out, "results.json"), "w"), indent=1)
    write_md(os.path.join(a.out, "results.md"), info, rows, loc, impls)
    print("wrote", os.path.join(a.out, "results.md"))


def fmt(t):
    if t is None:
        return "—"
    return f"{t * 1e3:.3g} ms" if t < 1 else f"{t:.3g} s"


def write_md(path, info, rows, loc, impls):
    out = [f"# Results: Q-ARM and CUDA-Q on one CPU", "",
           f"{info['cpu']}, {info['cores']} cores; {info['cc']}; CUDA-Q {info['cudaq']} (target {info['target']}), "
           f"Python {info['python']}. Produced by `python3 bench/run.py`; every implementation's result agrees with "
           "the others (exact values to 1e-8, shots within statistics).", ""]
    names = {"plain": "Q-ARM plain", "native": "Q-ARM + libqarm", "qemu": "Q-ARM under QEMU", "cudaq": "CUDA-Q"}
    for kind, title in (("warm", "The quantum part, warm (a second call in the same process)"),
                        ("cold", "The quantum part, first call (CUDA-Q compiles its kernel here)"),
                        ("wall", "The whole process: start-up, imports, the work twice")):
        out += [f"## {title}", "", "| workload | size | " + " | ".join(names[i] for i in impls) + " | CUDA-Q / Q-ARM + libqarm |",
                "|---|---|" + "---|" * (len(impls) + 1)]
        for r in rows:
            cells = [fmt(r[i][kind]) if r.get(i) else "—" for i in impls]
            ratio = r["cudaq"][kind] / r["native"][kind] if r.get("cudaq") and r.get("native") and r["native"][kind] > 0 else None
            note = " (not run)" if r.get("skipped") else " (over the limit)" if r.get("timeout") else ""
            out.append(f"| {r['what']} | {r['size']} {r['unit']} | " + " | ".join(cells) + " | "
                       + (f"{ratio:.3g}×" if ratio else "—" + note) + " |")
        out.append("")
    out += ["Q-ARM plain is the program built without a runtime: its packets are not executed and the classical "
            "path in `qarm.h` simulates up to 12 qubits, then refuses (—). Q-ARM + libqarm is the same source "
            "linked with the native runtime; Q-ARM under QEMU is the AArch64 binary of the same source, its packets "
            "executed by the QEMU plugin.", "",
            f"Each time is the median of {REPEAT} processes, or of one process when it ran over {SLOW} s. "
            "\"Not run\": CUDA-Q at 20 qubits would need 40 (QAOA) or 402 (VQE gradient) expectation values "
            "of about 10 s each, so those cells were left out; the whole run takes about 1.5 hours on 2 cores.", ""]
    out += ["## Lines of code (not blank, not a comment)", "", "| workload | Q-ARM C | CUDA-Q Python |", "|---|---|---|"]
    for name, *_ in WORKLOADS:
        out.append(f"| {name} | {loc[name]['qarm']} | {loc[name]['cudaq']} |")
    open(path, "w").write("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
