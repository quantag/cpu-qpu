#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""The Windows release zip: qarm-V-windows-x86_64.zip, relocatable (every path is found from bin\\ itself).

    python packaging/build_windows.py [--out DIR] [--version V] [--no-lib]

    bin\\qarm-cc.cmd, qarm-cc.ps1       compile with qarm.h: an AArch64 Linux program (the Arm GNU Toolchain), or
                                        with --native a Windows program linked to libqarm
    bin\\qarm-run.cmd, qarm-run.ps1     run an AArch64 program under qarm_exec.py (Unicorn): needs Python and
                                        share\\qarm\\requirements.txt
    lib\\qarm\\qarm.lib                  libqarm (MSVC, static C runtime /MT, WinHTTP for the ibm backend; OpenMP
                                        when the compiler has it)
    lib\\qarm\\qarm.dll, qarm_imp.lib     libqarm as a shared library (include\\qarm_lib.h), for Python, C#, Rust,
                                        ...: share\\qarm\\bindings
    excel\\qnative.xll, QNative-demo.xlsx  the Excel add-in (libqarm inside) and its demo workbook (bindings\\excel)
    excel\\QNative-usecases.xlsx           its workbook of use cases: QAOA on a portfolio, a round, loads, depots, ...
                                        (examples\\excel)
    excel\\algorithms\\*.xlsx              workbooks to learn quantum algorithms, a lesson sheet per algorithm
                                        (examples\\excel\\algorithms)
    include\\qarm\\                      qarm.h and the headers it includes
    share\\qarm\\                        qarm_exec.py and its modules, tools\\, examples\\, the conformance program
    share\\doc\\qarm\\                   the specification, the runtime guide, LICENSE, NOTICE

With libqarm it also writes qnative-excel-V.zip: the Excel add-in (qnative.xll), its workbooks (algorithms\\ holds
the learning workbooks), README.md and config.example.json, for Excel users who need nothing else.

Runs on Windows with CMake and Visual Studio's C compiler (cl). --no-lib leaves libqarm out (any OS: for checking
the layout). QEMU, and so x86-64 programs, --minimal, --cpu and the QArmAuto pass, are Linux-only: on Windows
those run in WSL2 or the container image."""
import argparse, hashlib, os, re, shutil, subprocess, sys, tempfile, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WIN = os.path.join(ROOT, "packaging", "windows")
HEADERS = ("qarm.h", "qarm_isa.h", "qarm_sv.h", "qarm_rt.h", "qarm_opt.h", "qarm.inc", "qarm_auto.h", "qarm_lib.h")


def isa_version():
    h = open(os.path.join(ROOT, "include", "qarm_isa.h"), encoding="utf-8").read()
    return ".".join(re.search(rf"#define QARM_ISA_VERSION_{k} (\d+)", h).group(1) for k in ("MAJOR", "MINOR"))


def build_lib(work):
    """libqarm with CMake, Release, the static C runtime (/MT, as clang and cl link by default): the static library
    qarm.lib, and the shared one, qarm.dll with its import library qarm_imp.lib. Their paths."""
    b = os.path.join(work, "libqarm")
    subprocess.run(["cmake", "-S", os.path.join(ROOT, "runtime", "libqarm"), "-B", b, "-DQARM_EXAMPLES=OFF",
                    "-DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded", "-DCMAKE_POLICY_DEFAULT_CMP0091=NEW"], check=True)
    subprocess.run(["cmake", "--build", b, "--config", "Release"], check=True)
    found = []
    for name in ("qarm.lib", "qarm.dll", "qarm_imp.lib"):
        path = next((os.path.join(d, name) for d in (os.path.join(b, "Release"), b)
                     if os.path.exists(os.path.join(d, name))), None)
        if not path:
            sys.exit(f"build_windows.py: libqarm was built, but no {name} in {b}")
        found.append(path)
    return found


def build_xll(work, version):
    """The Excel add-in (bindings/excel) with CMake, Release, for this release: qnative.xll's path."""
    b = os.path.join(work, "excel")
    subprocess.run(["cmake", "-S", os.path.join(ROOT, "bindings", "excel"), "-B", b, "-DQNATIVE_RELEASE=" + version],
                   check=True)
    subprocess.run(["cmake", "--build", b, "--config", "Release", "--target", "qnative_xll"], check=True)
    path = next((os.path.join(d, "qnative.xll") for d in (os.path.join(b, "Release"), b)
                 if os.path.exists(os.path.join(d, "qnative.xll"))), None)
    if not path:
        sys.exit("build_windows.py: the add-in was built, but no qnative.xll in " + b)
    return path


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default=os.path.join(ROOT, "dist"))
    ap.add_argument("--version")
    ap.add_argument("--no-lib", action="store_true", help="leave libqarm out (for checking the layout anywhere)")
    a = ap.parse_args()
    version = a.version
    if not version:
        rev = subprocess.run(["git", "-C", ROOT, "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
        version = "1.1-" + (rev.stdout.strip() or "src")
    os.makedirs(a.out, exist_ok=True)
    name = f"qarm-{version}-windows-x86_64"
    with tempfile.TemporaryDirectory() as work:
        p = os.path.join(work, name)
        dirs = {k: os.path.join(p, *k.split("/")) for k in ("bin", "lib/qarm", "include/qarm", "share/qarm/tools",
                "share/qarm/examples", "share/qarm/conformance", "share/doc/qarm")}
        for d in dirs.values():
            os.makedirs(d)
        isa = isa_version()
        for f in ("qarm-cc.ps1", "qarm-run.ps1"):
            text = open(os.path.join(WIN, f), encoding="utf-8").read()
            text = text.replace("@QARM_VERSION@", version).replace("@QARM_ISA@", isa)
            with open(os.path.join(dirs["bin"], f), "w", encoding="utf-8-sig", newline="\r\n") as o:
                o.write(text)                         # with a BOM: Windows PowerShell 5.1 reads it as UTF-8
        for f in ("qarm-cc.cmd", "qarm-run.cmd"):
            text = open(os.path.join(WIN, f), encoding="utf-8").read().replace("\r\n", "\n")
            with open(os.path.join(dirs["bin"], f), "w", encoding="ascii", newline="\r\n") as o:
                o.write(text)
        if not a.no_lib:
            for f in build_lib(work):
                shutil.copy(f, dirs["lib/qarm"])
        excel = os.path.join(p, "excel")              # the Excel add-in, its workbooks, how to load it
        os.makedirs(excel)
        if not a.no_lib:
            shutil.copy(build_xll(work, version), excel)
        for f in ("QNative-demo.xlsx", "README.md"):
            shutil.copy(os.path.join(ROOT, "bindings", "excel", f), excel)
        shutil.copy(os.path.join(ROOT, "examples", "excel", "QNative-usecases.xlsx"), excel)
        alg = os.path.join(ROOT, "examples", "excel", "algorithms")
        os.makedirs(os.path.join(excel, "algorithms"))
        for f in sorted(os.listdir(alg)):
            if f.endswith(".xlsx"):
                shutil.copy(os.path.join(alg, f), os.path.join(excel, "algorithms"))
        shutil.copy(os.path.join(ROOT, "bindings", "excel", "config.example.json"), excel)   # ibm and qdmi sections
        bind = os.path.join(p, "share", "qarm", "bindings")
        for sub in ("python", "csharp", "rust", "core", "excel", "postgres"):
            shutil.copytree(os.path.join(ROOT, "bindings", sub), os.path.join(bind, sub),
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "bin", "obj", "target", "Cargo.lock"))
        shutil.copy(os.path.join(ROOT, "bindings", "README.md"), bind)
        for h in HEADERS:
            shutil.copy(os.path.join(ROOT, "include", h), dirs["include/qarm"])
        for f in ("qarm_exec.py", "qarm_vqe.py", "qarm_evolve.py", "config.example.json"):
            shutil.copy(os.path.join(ROOT, f), os.path.join(p, "share", "qarm"))
        for f in ("qarm_oracle.py", "qarm_patch.py", "qarm_patch_x86.py"):
            shutil.copy(os.path.join(ROOT, "tools", f), dirs["share/qarm/tools"])
        ex = os.path.join(ROOT, "examples", "qarm")
        for f in sorted(os.listdir(ex)):
            if f.endswith((".c", ".h")):
                shutil.copy(os.path.join(ex, f), dirs["share/qarm/examples"])
        for f in ("qarm_conformance.c", "README.md"):
            shutil.copy(os.path.join(ROOT, "tests", "conformance", f), dirs["share/qarm/conformance"])
        with open(os.path.join(p, "share", "qarm", "requirements.txt"), "w", newline="\r\n") as o:
            o.write("# qarm-run's Python packages: pip install -r requirements.txt\n"
                    "unicorn>=2.1\nnumpy\nlief>=0.15\ncapstone>=5.0\n"
                    "qoracle @ git+https://github.com/quantag/qoracle.git    # the oracle instructions (QSEARCH, QMIN, ...)\n"
                    "# for --backend aer, preview and ibm (qarm_exec.py --qpu): qiskit qiskit-aer qiskit-ibm-runtime\n")
        for f in ("docs/qarm_isa.md", "docs/qarm_runtime_guide.md", "docs/qarm_v2.md", "LICENSE", "NOTICE"):
            shutil.copy(os.path.join(ROOT, *f.split("/")), dirs["share/doc/qarm"])
        lib = "" if a.no_lib else ("  bin\\qarm-cc --native hello.c -o hello.exe   # or a Windows program with libqarm\r\n"
                                   "  .\\hello.exe\r\n")
        with open(os.path.join(p, "README.txt"), "w", newline="\r\n") as o:
            o.write(f"Q-ARM {version} for Windows x86-64: programs with quantum instructions (Q-ARM ISA {isa}).\n\n"
                    "  bin\\qarm-cc hello.c -o hello              # an AArch64 Linux program with qarm.h\n"
                    "  bin\\qarm-run hello                        # run it on the Q-ARM runtime (exact by default)\n"
                    + lib.replace("\r\n", "\n") +
                    "  bin\\qarm-run --info                       # what was found\n\n"
                    "qarm-cc needs the Arm GNU Toolchain for Windows, target AArch64 GNU/Linux (aarch64-none-linux-gnu),\n"
                    "on PATH: https://developer.arm.com/downloads/-/arm-gnu-toolchain-downloads.\n"
                    "qarm-run needs Python 3.10+ with: pip install -r share\\qarm\\requirements.txt\n"
                    "qarm-cc --native needs clang (winget install -e --id LLVM.LLVM) or Visual Studio's cl.\n"
                    "lib\\qarm\\qarm.dll is libqarm for other languages: share\\qarm\\bindings (Python, C#, Rust).\n"
                    "excel\\qnative.xll adds quantum functions to Excel cells (64-bit Excel): excel\\README.md, and\n"
                    "excel\\QNative-demo.xlsx to try them; excel\\QNative-usecases.xlsx has business questions for QAOA;\n"
                    "excel\\algorithms has workbooks to learn quantum algorithms, a sheet per algorithm.\n"
                    "x86-64 programs, --minimal, --cpu and --auto run under QEMU, on Linux: use WSL2 or the container\n"
                    "image (ghcr.io/quantag/qarm). Specification: share\\doc\\qarm\\qarm_isa.md.\n")
        zpath = os.path.join(a.out, name + ".zip")
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
            for base, subdirs, files in os.walk(p):
                subdirs[:] = sorted(s for s in subdirs if s != "__pycache__")
                for f in sorted(files):
                    full = os.path.join(base, f)
                    z.write(full, os.path.relpath(full, work).replace(os.sep, "/"))
        outputs = [zpath]
        if not a.no_lib:                          # the Excel add-in alone: what an Excel user downloads
            ename = f"qnative-excel-{version}"
            epath = os.path.join(a.out, ename + ".zip")
            with zipfile.ZipFile(epath, "w", zipfile.ZIP_DEFLATED) as z:
                for base, subdirs, files in os.walk(excel):
                    subdirs.sort()
                    for f in sorted(files):
                        full = os.path.join(base, f)
                        z.write(full, f"{ename}/" + os.path.relpath(full, excel).replace(os.sep, "/"))
            outputs.append(epath)
    for path in outputs:
        digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
        with open(path + ".sha256", "w", newline="\n") as o:
            o.write(f"{digest}  {os.path.basename(path)}\n")
    print("\n".join(outputs))


if __name__ == "__main__":
    main()
