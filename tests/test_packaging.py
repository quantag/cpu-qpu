# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""The installation and its two commands, qarm-run and qarm-cc (packaging/).

  1. The shell scripts parse (sh -n; dash too when it is there).
  1w. The Windows zip (packaging/build_windows.py): its layout, the launchers with the version and the ISA filled in;
     on Windows, libqarm built (MSVC) and the zip unpacked elsewhere, then: qarm-run --info; qarm-cc --native
     ghz.c, a Windows program with libqarm, runs GHZ; the Python binding loads qarm.dll from the installation; with an AArch64 Linux compiler (the Arm GNU Toolchain),
     qarm-cc and qarm-run run ghz.c and the conformance program under qarm_exec.py; --print; a Windows program, an
     x86-64 option, a file that is not a program and an unknown option refused (exit 2) with the reason.
  2. (Linux, QEMU 10.1+ with plugins as for test_qarm_qemu) packaging/install.sh into a fresh prefix with that QEMU
     bundled, then from another directory: qarm-run --info finds the bundled QEMU, both plugins and the oracle
     helper; qarm-cc and qarm-run run ghz.c; the conformance program passes all 16 tests on AArch64, and on x86-64
     on an x86-64 host; --minimal gives Core and Circuit; --cpu runs it as a plain CPU; --exec under qarm_exec.py;
     --print shows the plugin's options; through a symbolic link to qarm-run too; a file that is not a program, and
     an unknown option, exit 2 with the reason; libqarm.so in lib/qarm, which the Python binding finds by itself.
Run: python3 -m tests.test_packaging"""
import os, re, shutil, subprocess, sys, tempfile
from tests.test_qarm_exec import ROOT, sh, toolchain

PK = os.path.join(ROOT, "packaging")


def windows_zip(d):
    """1w: the Windows zip; built with libqarm, unpacked and run on Windows."""
    win = os.name == "nt"
    hdr = open(os.path.join(ROOT, "include", "qarm_isa.h")).read()
    isa = ".".join(re.search(rf"#define QARM_ISA_VERSION_{k} (\d+)", hdr).group(1) for k in ("MAJOR", "MINOR"))
    out = os.path.join(d, "dist")
    lib = win and shutil.which("cmake") is not None
    built = sh([sys.executable, os.path.join(PK, "build_windows.py"), "--out", out, "--version", "test"]
               + ([] if lib else ["--no-lib"])).stdout.strip().splitlines()
    z = next(p for p in built if os.path.basename(p).startswith("qarm-"))
    import zipfile
    if lib:                                  # the Excel download: the add-in, the workbook, how to load it
        ez = next(p for p in built if os.path.basename(p).startswith("qnative-excel-"))
        got = sorted(zipfile.ZipFile(ez).namelist())
        alg = sorted("algorithms/" + f for f in os.listdir(os.path.join(ROOT, "examples", "excel", "algorithms"))
                     if f.endswith(".xlsx"))
        assert got == sorted("qnative-excel-test/" + f for f in ["QNative-demo.xlsx", "QNative-usecases.xlsx",
                                                                 "README.md", "config.example.json", "qnative.xll"]
                             + alg), got
        assert os.path.exists(ez + ".sha256")
    import zipfile
    names = zipfile.ZipFile(z).namelist()
    top = "qarm-test-windows-x86_64/"
    for f in (("bin/qarm-cc.cmd", "bin/qarm-cc.ps1", "bin/qarm-run.cmd", "bin/qarm-run.ps1", "include/qarm/qarm.h",
              "share/qarm/qarm_exec.py", "share/qarm/requirements.txt", "share/qarm/conformance/qarm_conformance.c",
              "share/doc/qarm/LICENSE", "README.txt", "include/qarm/qarm_lib.h", "share/qarm/bindings/README.md",
              "share/qarm/bindings/python/libqarm.py", "share/qarm/bindings/csharp/Qarm.cs",
              "share/qarm/bindings/rust/src/lib.rs", "share/qarm/bindings/excel/qnative_xll.c",
              "share/qarm/bindings/core/qnative_core.c", "share/qarm/bindings/postgres/qnative_pg.c",
              "excel/QNative-demo.xlsx", "excel/QNative-usecases.xlsx", "excel/README.md", "excel/config.example.json",
              "excel/algorithms/QNative-fundamental-algorithms.xlsx", "excel/algorithms/QNative-finance.xlsx")
              + (("lib/qarm/qarm.lib", "lib/qarm/qarm.dll", "lib/qarm/qarm_imp.lib", "excel/qnative.xll") if lib else ())):
        assert top + f in names, (f, names)
    assert not [n for n in names if "__pycache__" in n or n.endswith(".pyc")], names
    run_ps1 = zipfile.ZipFile(z).read(top + "bin/qarm-run.ps1").decode("utf-8-sig")
    assert '$Version = "test"' in run_ps1 and f'$Isa = "{isa}"' in run_ps1, run_ps1[:600]
    assert zipfile.ZipFile(z).read(top + "bin/qarm-run.cmd").count(b"\r\n") >= 3      # cmd.exe wants CRLF
    if not win:
        print("1w) the Windows zip: layout, launchers with the version and ISA " + isa + " (run on Windows)")
        return
    d = os.path.realpath(d)          # long names: PowerShell shows C:\Users\runneradmin, not RUNNER~1
    prefix = os.path.join(d, "unpacked")
    zipfile.ZipFile(z).extractall(prefix)
    prefix = os.path.join(prefix, top.rstrip("/"))
    work = os.path.join(d, "work w")                     # a space in the path, as under C:\Users\First Last
    os.makedirs(work)
    env = dict(os.environ, QARM_PYTHON=sys.executable)                     # this Python, with the packages
    run = lambda *a, **kw: sh([os.path.join(prefix, "bin", a[0] + ".cmd")] + list(a[1:]), cwd=work, env=env, **kw)
    info = run("qarm-run", "--info").stdout
    assert f"qarm-run test, Q-ARM ISA {isa}, in {prefix}".lower() in info.lower() and "Python:" in info, info
    assert run("qarm-run", "--version").stdout.strip() == f"qarm-run test (Q-ARM ISA {isa})"
    assert "Options:" in run("qarm-run", "--help").stdout and "--native" in run("qarm-cc", "--help").stdout
    share = os.path.join(prefix, "share", "qarm")
    ghz_c = os.path.join(share, "examples", "ghz.c")
    done = ["--info", "--help"]
    if lib and (shutil.which("clang") or shutil.which("cl")):
        run("qarm-cc", "--native", ghz_c, "-o", "ghz.exe")
        p = sh([os.path.join(work, "ghz.exe")], cwd=work, env=env)
        assert re.search(r"GHZ\(5\): 00000 \d+, 11111 \d+, other 0 of 2000", p.stdout), p.stdout
        assert "device: libqarm: exact" in p.stdout, p.stdout
        p = run("qarm-run", "ghz.exe", check=False)
        assert p.returncode == 2 and "is a Windows program: run it directly" in p.stderr, p.stderr
        done.append("qarm-cc --native (ghz.exe with libqarm: GHZ)")
    if lib:                              # the Python binding finds qarm.dll in the installation by itself
        pyb = os.path.join(share, "bindings", "python", "libqarm.py")
        p = sh([sys.executable, pyb], cwd=work, env=dict(env, QARM_LIB="", QARM_QUIET="1"))
        assert "libqarm 1.0.0" in p.stdout and "lib" in p.stdout and re.search(r"GHZ\(3\): \{'000': \d+, '111': \d+\}", p.stdout), p.stdout
        done.append("qarm.dll from the Python binding (found in lib\\qarm)")
    tc = toolchain()
    if tc and tc[0][0] != "cc":
        run("qarm-cc", ghz_c, "-o", "ghz")
        p = run("qarm-run", "-q", "ghz")
        assert re.search(r"GHZ\(5\): 00000 \d+, 11111 \d+, other 0 of 2000 shots \(on the coprocessor\)", p.stdout), \
            p.stdout + p.stderr
        run("qarm-cc", os.path.join(share, "conformance", "qarm_conformance.c"), "-o", "conf")
        p = run("qarm-run", "-q", "conf")
        assert "conformance: 19 passed, 0 failed, 0 skipped" in p.stdout, p.stdout + p.stderr
        cmd = run("qarm-run", "--print", "-b", "simulator", "conf").stdout
        assert os.path.join(share, "qarm_exec.py").lower() in cmd.lower() and "--backend simulator" in cmd, cmd
        done.append("qarm-cc and qarm-run: ghz.c and the conformance program, 19 of 19, under qarm_exec.py; --print")
    open(os.path.join(work, "notes.txt"), "w").write("not a program\n")
    for args, want in ((["qarm-run", "notes.txt"], "is not a program"), (["qarm-run", "--frobnicate", "x"], "unknown option"),
                       (["qarm-run", "--minimal", "x"], "needs Linux"), (["qarm-cc", "--x86-64", "x.c"], "needs Linux")):
        p = run(*args, check=False)
        assert p.returncode == 2 and want in p.stderr, (args, p.returncode, p.stderr)
    print(f"1w) the Windows zip ({'with' if lib else 'without'} libqarm), unpacked elsewhere: {'; '.join(done)}; "
          "a non-program, an unknown option, --minimal and --x86-64 refused with the reason")


def main():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=os.name == "nt") as d:
        windows_zip(d)
    if os.name == "nt":
        print("2) skipped: the POSIX launchers and QEMU's user mode are for Linux and macOS")
        print("PASS")
        return
    for f in ("qarm-run", "qarm-cc", "install.sh", "build.sh", "smoke.sh"):
        for shell in ("sh", "dash"):
            if shutil.which(shell):
                sh([shell, "-n", os.path.join(PK, f)])
    print("1) qarm-run, qarm-cc, install.sh, build.sh, smoke.sh parse")
    if sys.platform != "linux":
        print("2) skipped: QEMU's user mode runs on Linux")
        print("PASS")
        return
    from tests.test_qarm_qemu import find_qemu
    q, inc, why = find_qemu()
    if why or not toolchain():
        print("2) skipped: " + (why or "no arm64 C compiler"))
        print("PASS")
        return
    with tempfile.TemporaryDirectory() as d:
        prefix, work = os.path.join(d, "qarm"), os.path.join(d, "work")
        os.mkdir(work)
        sh(["sh", os.path.join(PK, "install.sh"), "--prefix", prefix, "--qemu-include", inc, "--bundle-qemu",
            os.path.dirname(os.path.dirname(os.path.realpath(q))), "--version", "test"])
        run = lambda *a, **kw: sh([os.path.join(prefix, "bin", a[0])] + list(a[1:]), cwd=work, **kw)
        info = run("qarm-run", "--info").stdout
        hdr = open(os.path.join(ROOT, "include", "qarm_isa.h")).read()
        isa = ".".join(re.search(rf"#define QARM_ISA_VERSION_{k} (\d+)", hdr).group(1) for k in ("MAJOR", "MINOR"))
        assert f"Q-ARM ISA {isa}," in info, info              # the header's version, not a copy in the launcher
        assert os.path.join(prefix, "libexec", "qarm", "qemu-aarch64") in info and "libqarm-minimal.so" in info, info
        oracle = "oracle helper: off" not in info
        share = os.path.join(prefix, "share", "qarm")
        assert os.path.exists(os.path.join(prefix, "lib", "qarm", "libqarm.so")), os.listdir(os.path.join(prefix, "lib", "qarm"))
        p = sh([sys.executable, os.path.join(share, "bindings", "python", "libqarm.py")], cwd=work,
               env=dict(os.environ, QARM_LIB="", QARM_QUIET="1"))
        assert re.search(r"GHZ\(3\): \{'000': \d+, '111': \d+\}", p.stdout), p.stdout
        run("qarm-cc", os.path.join(share, "examples", "ghz.c"), "-o", "ghz")
        assert "other 0 of 2000 shots (on the coprocessor)" in run("qarm-run", "-q", "./ghz").stdout
        conf = os.path.join(share, "conformance", "qarm_conformance.c")
        run("qarm-cc", conf, "-o", "conf")
        full = "19 passed, 0 failed, 0 skipped" if oracle else "11 passed, 0 failed, 8 skipped"
        assert full in run("qarm-run", "-q", "conf").stdout
        archs = ["AArch64"]
        if os.uname().machine == "x86_64" and os.path.exists(os.path.join(prefix, "libexec", "qarm", "qemu-x86_64")):
            run("qarm-cc", "--x86-64", conf, "-o", "conf86")
            assert full in run("qarm-run", "-q", "./conf86").stdout
            archs.append("x86-64")
        assert "5 passed, 0 failed, 14 skipped" in run("qarm-run", "--minimal", "./conf").stdout
        assert "no runtime" in run("qarm-run", "--cpu", "./conf").stdout
        how = ""
        try:
            import unicorn  # noqa: F401
            assert "0 failed" in run("qarm-run", "--exec", "-q", "./conf").stdout
            how = ", --exec (qarm_exec.py)"
        except ImportError:
            pass
        cmd = run("qarm-run", "--print", "-b", "simulator", "./conf").stdout
        assert "-plugin " + os.path.join(prefix, "lib", "qarm", "libqarm-qemu.so") + ",backend=simulator" in cmd, cmd
        os.symlink(os.path.join(prefix, "bin", "qarm-run"), os.path.join(work, "qr"))
        assert full in sh([os.path.join(work, "qr"), "-q", "./conf"], cwd=work).stdout
        open(os.path.join(work, "notes.txt"), "w").write("not a program\n")
        p = run("qarm-run", "notes.txt", check=False)
        assert p.returncode == 2 and "qarm-run:" in p.stderr, p.stderr
        p = run("qarm-run", "--frobnicate", "./conf", check=False)
        assert p.returncode == 2 and "unknown option" in p.stderr, p.stderr
        print(f"2) install.sh with QEMU bundled; qarm-run from elsewhere: conformance {full.split(',')[0]} on "
              f"{' and '.join(archs)}{'' if oracle else ' (no qoracle: the oracle profile not claimed)'}; --minimal, "
              f"--cpu{how}, --print, a symbolic link; a non-program and an unknown option refused")
    print("PASS")


if __name__ == "__main__":
    main()
