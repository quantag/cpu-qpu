# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""libqarm as a shared library (include/qarm_lib.h): qarm.dll, libqarm.so, libqarm.dylib, and its bindings.

  1. CMake builds it beside the static library; it exports exactly the functions qarm_rt.h marks QARM_API
     (qarm_rt_*, qarm_lib_*) and nothing of libqarm's insides.
  2. C: examples/qarm/ghz.c (-DQARM_RUNTIME -DQARM_DLL) linked to the shared library: GHZ, Toffoli's table.
  3. Python (bindings/python/libqarm.py, ctypes): the version and ISA of the headers; a Bell pair only 00 and 11;
     settings without the environment (QARM_BACKEND simulator, QARM_SEED: the same shots twice; refused while a
     problem is loaded); reports to a callback; H2 by VQE to -1.137306 Ha, its gradient 0 there, QVSAMPLE;
     teleportation-style feed-forward (QDCIRC); QSEARCH, QMIN on hand-written oracles; QEVOLVE <Z(t)> = cos 2t
     under X; a refused circuit raises QarmError with the reason.
  4. C# (bindings/csharp, .NET 8) and 5. Rust (bindings/rust): their demos give the Bell pair and -1.137306 Ha;
     each when its toolchain (dotnet, cargo) is here.
Run: python3 -m tests.test_libqarm_shared"""
import os, re, shutil, subprocess, sys, tempfile, textwrap

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INC = os.path.join(ROOT, "include")
WIN = os.name == "nt"
MAC = sys.platform == "darwin"
LIBNAME = "qarm.dll" if WIN else "libqarm.dylib" if MAC else "libqarm.so"


def sh(cmd, env=None, check=True, cwd=None, timeout=1800):
    p = subprocess.run(cmd, capture_output=True, text=True, env=dict(os.environ, **(env or {})), cwd=cwd,
                       timeout=timeout)
    if check and p.returncode:
        raise AssertionError(f"{' '.join(cmd)}: exit {p.returncode}\n{p.stdout}\n{p.stderr}")
    return p


def find(d, name):
    for base, _, files in os.walk(d):
        if name in files:
            return os.path.join(base, name)
    return None


def declared():
    """The functions qarm_rt.h marks QARM_API."""
    text = open(os.path.join(INC, "qarm_rt.h"), encoding="utf-8").read()
    return sorted(set(re.findall(r"QARM_API\s+[\w\s\*]*?\b(qarm_\w+)\s*\(", text)))


PY = r"""
import math, sys
sys.path.insert(0, sys.argv[1])
import libqarm
q = libqarm.Library()
print("version", q.version, q.isa, q.backend)
msgs = []
q.on_message(msgs.append)
c = q.counts(2, [("h", 0), ("cx", 0, 1)], shots=2000)
assert set(c) == {"00", "11"} and abs(c["00"] - 1000) < 150, c
assert msgs and msgs[-1].startswith("QCIRC: 2 qubits"), msgs
print("bell", c["00"], c["11"])
q.set("QARM_BACKEND", "simulator"); q.set("QARM_SEED", "11")
assert q.backend == "simulator" and q.get("QARM_SEED") == "11"
a = q.circuit(3, [("h", 0), ("h", 1), ("h", 2)], 50)
q.set("QARM_SEED", "11")
b = q.circuit(3, [("h", 0), ("h", 1), ("h", 2)], 50)
assert a == b and len(set(a)) > 4, (a, b)
q.set("QARM_BACKEND", None); q.set("QARM_SEED", None)
assert q.backend == "exact"
h2 = libqarm.Hamiltonian(2, [("II", -1.052373245772859), ("IZ", 0.39793742484318045), ("ZI", -0.39793742484318045),
                             ("ZZ", -0.01128010425623538), ("XX", 0.18093119978423156)], constant=0.7199689944489797)
ans = libqarm.Ansatz(2, 1, [("ry", 0, 0), ("x", 1), ("cx", 0, 1)])
with q.vqe(h2, ans) as v:
    try:
        q.set("QARM_BACKEND", "simulator")
        raise SystemExit("set during a loaded problem was accepted")
    except libqarm.QarmError as e:
        assert "free it first" in str(e), e
    thetas = [[-math.pi + 2 * math.pi * i / 2000] for i in range(2001)]
    es = v.energies(thetas)
    m = min(range(len(es)), key=lambda i: es[i][0])
    e0, g = v.gradient(thetas[m])
    s = v.sample(thetas[m], 400)
    assert abs(es[m][0] + 1.137306) < 2e-5 and abs(g[0]) < 0.01 and set(s) <= {1, 2}, (es[m], g, set(s))
    print("vqe", round(es[m][0], 6), v.where)
ff = q.counts(2, [("h", 0), ("measure", 0, 0), ("x", 1, {"if": (0, 1, 1)}), ("measure", 1, 1)], shots=400, clbits=2)
assert set(ff) == {"00", "11"}, ff
o = q.oracle("qarm-oracle 1 is_three 3 0 2 3\nccx 0 1 2\nz 2\nccx 0 1 2\n")
assert o.search() == 3 and o.qubits == 3, o.report
m = q.oracle("qarm-oracle 2 xor5 6 0 3 3 3 5\ncx 0 3\ncx 1 4\ncx 2 5\nx 3\nx 5\n").min()
assert m == (5, 0), m
X, Z = libqarm.Hamiltonian(1, [("X", 1.0)]), libqarm.Hamiltonian(1, [("Z", 1.0)])
ts = [0.1 * i for i in range(8)]
vals, info = q.evolve(X, Z, ts)
assert max(abs(v - math.cos(2 * t)) for v, t in zip(vals, ts)) <= max(info["bound"], 1e-9) + 1e-9, (vals, info)
try:
    q.circuit(2, [("cx", 0, 0)], 10)
    raise SystemExit("a CX on one qubit was accepted")
except libqarm.QarmError as e:
    assert "QCIRC refused" in str(e), e
q.on_message(None)
r, quantum = q.rand(16)
assert len(r) == 16 and not quantum
print("ok")
"""


def main():
    if not shutil.which("cmake"):
        print("skipped: no cmake")
        return
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=WIN) as d:
        b = os.path.join(d, "build")
        sh(["cmake", "-S", os.path.join(ROOT, "runtime", "libqarm"), "-B", b, "-DCMAKE_BUILD_TYPE=Release",
            "-DQARM_EXAMPLES=OFF"])
        sh(["cmake", "--build", b, "--config", "Release"])
        lib = find(b, LIBNAME)
        assert lib, f"no {LIBNAME} in {b}"
        libdir = os.path.dirname(lib)
        import lief
        exported = sorted({f.name.lstrip("_") if MAC else f.name for f in lief.parse(lib).exported_functions})
        want = declared()
        assert exported == want, (sorted(set(exported) - set(want)), sorted(set(want) - set(exported)))
        print(f"1) {os.path.basename(lib)}: exports exactly the {len(want)} QARM_API functions of qarm_rt.h "
              f"({sum(n.startswith('qarm_lib_') for n in want)} qarm_lib_*), nothing of libqarm's insides")

        cc = os.environ.get("CC") or ("clang" if WIN else "cc")
        exe = os.path.join(libdir, "ghz" + (".exe" if WIN else ""))
        src = os.path.join(ROOT, "examples", "qarm", "ghz.c")
        if WIN:
            implib = find(b, "qarm_imp.lib")
            sh([cc, "-O2", "-DQARM_RUNTIME", "-DQARM_DLL", "-iquote", INC, src, implib, "-o", exe])
        else:
            sh([cc, "-O2", "-DQARM_RUNTIME", "-DQARM_DLL", "-iquote", INC, src, "-L", libdir, "-lqarm",
                "-Wl,-rpath," + libdir, "-o", exe, "-lm"])
        p = sh([exe], cwd=libdir)
        assert re.search(r"GHZ\(5\): 00000 \d+, 11111 \d+, other 0 of 2000", p.stdout) and "11->1 100%" in p.stdout, p.stdout
        print("2) C: ghz.c against the shared library: GHZ, Toffoli's table")

        env = {"QARM_LIB": lib, "QARM_QUIET": "1"}
        py = os.path.join(d, "check.py")
        open(py, "w", encoding="utf-8").write(PY)
        out = sh([sys.executable, py, os.path.join(ROOT, "bindings", "python")], env).stdout
        hdr = open(os.path.join(INC, "qarm_isa.h")).read()
        isa = ".".join(re.search(rf"#define QARM_ISA_VERSION_{k} (\d+)", hdr).group(1) for k in ("MAJOR", "MINOR"))
        rt = open(os.path.join(INC, "qarm_rt.h")).read()
        ver = ".".join(re.search(rf"#define QARM_LIB_VERSION_{k} (\d+)", rt).group(1) for k in ("MAJOR", "MINOR", "PATCH"))
        assert f"version {ver} {isa} exact" in out and out.rstrip().endswith("ok"), out
        print(f"3) Python (ctypes): libqarm {ver}, QISA {isa}; Bell pair; settings without the environment (backend, "
              "seed; refused while a problem is loaded); reports to a callback; H2 VQE "
              + re.search(r"vqe (\S+)", out).group(1) + " Ha with gradient and QVSAMPLE; QDCIRC feed-forward; "
              "QSEARCH, QMIN; QEVOLVE within its bound; a refused circuit raises QarmError")

        demo_ok = lambda o: re.search(r"Bell: 00 \d+, 11 \d+", o) and "E = -1.137306 Ha" in o
        dotnet = shutil.which("dotnet")
        if dotnet:
            proj = os.path.join(ROOT, "bindings", "csharp")
            outdir = os.path.join(d, "cs")
            denv = dict(env, DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1")
            p = sh([dotnet, "build", proj, "-o", outdir, "-c", "Release", "-p:BaseIntermediateOutputPath=" +
                    os.path.join(d, "csobj") + os.sep], denv, check=False)
            if p.returncode:                       # no NuGet feed here: the SDK's own packs suffice
                empty = os.path.join(d, "emptyfeed")
                os.makedirs(empty, exist_ok=True)
                sh([dotnet, "build", proj, "-o", outdir, "-c", "Release", "--source", empty,
                    "-p:BaseIntermediateOutputPath=" + os.path.join(d, "csobj2") + os.sep], denv)
            o = sh([dotnet, os.path.join(outdir, "Qarm.Demo.dll")], denv).stdout
            assert demo_ok(o), o
            print("4) C# (.NET, P/Invoke): the Bell pair; H2 VQE -1.137306 Ha")
        else:
            print("4) C#: skipped (no dotnet)")
        cargo = shutil.which("cargo")
        if cargo:
            renv = dict(env, QARM_LIB_DIR=os.path.dirname(find(b, "qarm_imp.lib")) if WIN else libdir,
                        CARGO_TARGET_DIR=os.path.join(d, "rust"))
            if WIN:
                renv["PATH"] = libdir + os.pathsep + os.environ.get("PATH", "")
            o = sh([cargo, "run", "--offline", "-q", "--example", "demo"], renv,
                   cwd=os.path.join(ROOT, "bindings", "rust")).stdout
            assert demo_ok(o), o
            print("5) Rust: the Bell pair; H2 VQE -1.137306 Ha")
        else:
            print("5) Rust: skipped (no cargo)")
    print("PASS")


if __name__ == "__main__":
    main()
