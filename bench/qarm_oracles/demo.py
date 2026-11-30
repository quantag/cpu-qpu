# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""WP6: one executable, every path (docs/qarm_oracle_study.md, section 7e). Writes results/wp6.md, a transcript to
show when a live run is not possible, and results/wp6.json.

One AArch64 executable, app/bss_search.c built once, its SHA-256 recorded and checked before every run:
  1. on a CPU, no runtime            QEMU user mode without a plugin (on an AArch64 machine it would run natively):
                                     qarm_search's classical path
  2. under qarm_exec.py              the Python runtime (Unicorn): QSEARCH, the oracle built from the machine code
                                     and the instance in memory, simulated exactly
  3. under QEMU with the plugin      the native runtime (libqarm), the oracle built by the same helper; only if
                                     QARM_QEMU and QARM_QEMU_INCLUDE are set
  4. on IBM Fez's noise model        qarm_exec.py --qpu: the QPU path, with qubit reuse. The 4-bit instance's Grover
                                     circuits (65 qubits, thousands of two-qubit gates) cannot be simulated with
                                     noise on this machine: the runtime must decline and the classical path answer.
                                     The 2-bit example (examples/qarm/tiny_search.c) shows the path working end to end.
  5. an unsupported predicate and an unavailable backend: declined, the classical path answers, and the program
     says so (qarm_search_how)
  6. the direct-library path: the same predicate through qoracle and the simulator from Python, no binary
For each: the path the program reports, the oracle's resources, the answer and its independent check, the time.

    python3 bench/qarm_oracles/demo.py [--out bench/qarm_oracles/results]"""
import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import instances  # noqa: E402
import run  # noqa: E402

CC = ["aarch64-linux-gnu-gcc", "-O1"]


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def plugin(d):
    q, inc = os.environ.get("QARM_QEMU"), os.environ.get("QARM_QEMU_INCLUDE")
    if not (q and inc):
        return None
    qb = os.path.join(d, "qemu")
    for cmd in (["cmake", "-S", os.path.join(run.ROOT, "runtime", "qemu"), "-B", qb, f"-DQEMU_PLUGIN_INCLUDE={inc}"],
                ["cmake", "--build", qb]):
        p = run.sh(cmd)
        if p.returncode:
            return None
    return run.qemu_cmd() + ["-plugin", os.path.join(qb, "libqarm-qemu.so")]


def shown(cmd):
    """The command as a reader would type it: no temporary or installation directories."""
    out = []
    for c in cmd:
        if c == sys.executable:
            c = "python3"
        elif c.startswith(run.ROOT + os.sep):
            c = os.path.relpath(c, run.ROOT)
        elif c.endswith("libqarm-qemu.so"):
            c = "libqarm-qemu.so"
        elif c.endswith(".json") or os.path.isabs(c) and os.path.basename(c) in ("bss_search", "unsupported_search",
                                                                                 "tiny_search"):
            c = os.path.basename(c)
        elif os.path.basename(c).startswith("qemu-aarch64"):
            c = "qemu-aarch64"
        out.append(c)
    return " ".join(out)


def step(title, cmd, exe, digest, env=None):
    assert sha(exe) == digest, "the executable changed"
    t0 = time.perf_counter()
    p = run.sh(cmd, env=dict(os.environ, **(env or {})))
    wall = time.perf_counter() - t0
    notes = re.findall(r"^\[(qarm(?:-qemu)?: .*?)\]$", p.stderr, re.M)
    path = re.search(r"path (.+)", p.stdout)
    found = re.search(r"found (\d+) check (\w+)", p.stdout)
    size = (re.search(r"(\d+)-qubit, (\d+)-gate oracle", p.stderr) or re.search(r"(\d+) qubits \(qubit reuse\)", p.stderr)
            or re.search(r"oracle of feasible from its machine code: (\d+) qubits, (\d+) gates", p.stderr))
    return {"title": title, "command": shown(cmd),
            "exit": p.returncode, "stdout": p.stdout.strip(), "notes": notes, "wall": round(wall, 3),
            "path": path[1] if path else None, "answer": int(found[1]) if found else None,
            "check": found[2] if found else ("none" if "none" in p.stdout else None),
            "oracle": size.group(0) if size else None}


def direct(inst, d):
    t0 = time.perf_counter()
    r = run.direct(inst, d)
    return {"title": "6. the direct-library path: qoracle and the simulator from Python, no binary",
            "command": "python3 -c 'import run; run.direct(bss4_one)'   # bench/qarm_oracles", "exit": 0, "stdout": "", "notes": [],
            "wall": round(time.perf_counter() - t0, 3), "path": "library", "answer": r["answer"],
            "check": r["answer_check"], "oracle": None}


def write_md(path, res):
    m = res["manifest"]
    i = res["instance"]
    L = ["# Oracle study: one executable, every path (WP6)", "",
         f"cpu-qpu {(m['cpu_qpu_revision'] or 'unknown')[:7]}, qoracle {(m['qoracle_revision'] or 'unknown')[:7]}. "
         "Produced by `python3 bench/qarm_oracles/demo.py`: a recorded run, to show if a live one is not possible.", "",
         f"The instance: `{i['name']}`, W = {i['W']}, T = {i['T']}, K = {i['K']}: {i['solutions']} solution "
         f"(x = {i['first_solution']}).", "",
         f"The executable: `bss_search`, built once by `{' '.join(CC)} -iquote include "
         "bench/qarm_oracles/app/bss_search.c`, AArch64 Linux, SHA-256 "
         f"`{res['sha256']}`, checked before every run. Commands are shown from the repository's root; "
         "`fez.json` selects the noise model of IBM Fez, `nowhere.json` a device model that does not exist.", ""]
    for s in res["steps"]:
        L += [f"## {s['title']}", "", "```", f"$ {s['command']}"] + ([s["stdout"]] if s["stdout"] else []) + \
             [f"[{n}]" for n in s["notes"]] + ["```", ""]
        facts = []
        if s["path"]:
            facts.append(f"path reported by the program: **{s['path']}**")
        if s["answer"] is not None:
            facts.append(f"answer {s['answer']}, independent check: {s['check']}")
        if s["oracle"]:
            facts.append(f"oracle: {s['oracle']}")
        facts.append(f"{s['wall']} s")
        L += ["; ".join(facts), ""]
    L += ["## What the packet interface adds, and what it costs", "",
          "| | the executable (packet path) | the direct-library path |", "|---|---|---|"]
    for k, a, b in res["comparison"]:
        L.append(f"| {k} | {a} | {b} |")
    open(path, "w").write("\n".join(L) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default=os.path.join(HERE, "results"))
    a = ap.parse_args()
    data = {x["name"]: x for x in json.load(open(os.path.join(HERE, "instances.json")))["instances"]}
    inst = data["bss4_one"]
    args = [str(inst["width"]), str(inst["T"]), str(inst["K"])] + [str(w) for w in inst["W"]]
    ex = [sys.executable, os.path.join(run.ROOT, "qarm_exec.py")]
    qemu = run.qemu_cmd()
    res = {"manifest": run.manifest(), "instance": inst, "steps": []}
    with tempfile.TemporaryDirectory() as d:
        exe, uns, tiny = (os.path.join(d, n) for n in ("bss_search", "unsupported_search", "tiny_search"))
        for src, out in ((os.path.join(HERE, "app", "bss_search.c"), exe),
                         (os.path.join(HERE, "app", "unsupported_search.c"), uns),
                         (os.path.join(run.ROOT, "examples", "qarm", "tiny_search.c"), tiny)):
            p = run.sh(CC + ["-iquote", os.path.join(run.ROOT, "include"), src, "-o", out])
            if p.returncode:
                raise SystemExit(p.stderr)
        digest = res["sha256"] = sha(exe)
        S = res["steps"]
        S.append(step("1. On a CPU, no runtime: the classical path", qemu + [exe] + args, exe, digest))
        S.append(step("2. Under qarm_exec.py: QSEARCH, simulated exactly", ex + [exe] + args, exe, digest,
                      {"QCPU_SEED": "1"}))
        plug = plugin(d)
        if plug:
            S.append(step("3. Under QEMU with the Q-ARM plugin: the native runtime", plug + [exe] + args, exe, digest,
                          {"QARM_SEED": "1"}))
        fez = os.path.join(d, "fez.json")
        json.dump({"mode": "sampler", "backend": "preview", "shots": 1000, "options": {"device": "fez"}}, open(fez, "w"))
        S.append(step("4a. The QPU path on IBM Fez's noise model: 4 bits are too large to simulate with noise here",
                      ex + ["--qpu", "--config", fez, exe] + args, exe, digest))
        r = step("4b. The QPU path on IBM Fez's noise model, end to end: the 2-bit example",
                 ex + ["--qpu", "--config", fez, tiny], tiny, sha(tiny))
        S.append(r)
        S.append(step("5a. A predicate qoracle does not translate: declined, the classical path answers",
                      ex + [uns], uns, sha(uns)))
        nowhere = os.path.join(d, "nowhere.json")
        json.dump({"mode": "sampler", "backend": "preview", "shots": 100, "options": {"device": "nowhere"}},
                  open(nowhere, "w"))
        r = step("5b. An unavailable backend: declined, the classical path answers",
                 ex + ["--config", nowhere, exe] + args, exe, digest)
        S.append(r)
        S.append(direct(inst, d))
    by = {s["title"][:2]: s for s in S}
    res["comparison"] = [
        ("what it needs", "the executable, and a runtime when one is wanted", "the C source, qoracle, a Python harness"),
        ("the instance", "read by the program at run time; the oracle is built from its memory",
         "compiled into a source file per instance"),
        ("without a runtime", "the same file runs on the CPU: the classical path, unchanged",
         "no answer unless the harness has its own fallback"),
        ("an unsupported predicate", "declined; the program's classical path answers and says so",
         "an error in the harness"),
        ("time to an answer, 4 bits", f"{by['2.']['wall']} s (a process: Python, Unicorn, the ELF, two oracle builds)",
         f"{by['6.']['wall']} s (in a running Python, one build)"),
    ]
    os.makedirs(a.out, exist_ok=True)
    for s in S:
        for k in ("stdout",):
            s[k] = s[k].replace(d, "")
        s["notes"] = [n.replace(d + "/", "") for n in s["notes"]]
    json.dump(res, open(os.path.join(a.out, "wp6.json"), "w"), indent=1,
              default=lambda o: o.item() if hasattr(o, "item") else str(o))
    write_md(os.path.join(a.out, "wp6.md"), res)
    want = {"1.": "classical", "2.": "QSEARCH", "3.": "QSEARCH", "4a": "classical", "5b": "classical"}
    ok = all(by[k]["path"] == v and by[k]["check"] == "ok" for k, v in want.items() if k in by)
    ok &= by["4b"]["exit"] == 0 and "Q-ARM QSEARCH: x = 3" in by["4b"]["stdout"]
    ok &= by["5a"]["stdout"].count("by the classical path") == 3 and by["6."]["check"] == "ok"
    print("wrote", os.path.join(a.out, "wp6.md"), "- every path as expected" if ok else "- SOMETHING UNEXPECTED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
