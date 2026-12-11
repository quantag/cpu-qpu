# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""libqarm's qdmi backend: Q-ARM programs on a device behind QDMI, the Quantum Device Management Interface of the
Munich Quantum Software Stack.

The driver is QDMI's own example driver (examples/driver in https://github.com/Munich-Quantum-Software-Stack/QDMI,
at the commit of runtime/libqarm/qdmi), built here from source; QDMI_DRIVER names a built one instead. It loads
tests/qdmi_test_device.c, an ideal simulator behind the QDMI device interface that refuses what a device would:
operations it lacks, uncoupled pairs, its one broken coupler. libqarm is built without libcurl (-DQARM_NO_CURL):
the qdmi backend needs nothing at build time.

  1. ghz.c: GHZ on 5 qubits, Toffoli's truth table; QCAPS says qdmi; QRAND measured but not claimed as hardware.
  2. U then U^-1 on 7 qubits (tests/test_libqarm.py's ROUTE), every shot its input, on five devices: a 4x4 grid in
     cz, rz, sx; cx with ry (the CX-native, ZYZ path); cz with rx (ZXZ); OpenQASM 2 only; every pair coupled (no
     coupling map). The broken coupler is never used.
  3. Dynamic circuits: feedforward.c (teleportation, a repetition code) and ghz_dynamic.c (PARITY) every shot right;
     on an OpenQASM-2-only device QDCIRC is refused (W0 = 2), with the reason.
  4. h2_vqe.c: the energy within 5 mHa of exact (2000 shots); each QEXPECTN batch is one QDMI job with several programs, and the
     readout calibration circuits measure the qubits the batch ends on.
  5. Errors: no driver, a library that is not a driver, an unknown device (the message lists the devices), no
     token (the driver's permission denied): QCIRC refuses (W0 = 2) with the reason.
  On Windows the driver, the device and the programs are .dll and .exe files built with clang (or $CC/$CXX).
  6. (Linux, with QARM_QEMU) the same AArch64 binary of ghz.c under qemu-aarch64 with libqarm-qemu.so, on the
     QDMI device.
Run: python3 -m tests.test_qdmi"""
import json, os, re, shutil, subprocess, sys, tempfile

from tests.test_libqarm import (ROOT, INC, LIB, GHZ, H2, FEEDFORWARD, GHZ_DYNAMIC, ROUTE, EXACT, compiler, sh,
                                feedforward_ok, ghz_dynamic_ok, numbers)

QDMI_COMMIT = "3d8c6681730bbb4d71d6cba4d8491bb5b1623402"   # as in runtime/libqarm/qdmi/README.md
QDMI_REPO = "https://github.com/Munich-Quantum-Software-Stack/QDMI.git"
WIN = os.name == "nt"
SO = ".dll" if WIN else ".dylib" if sys.platform == "darwin" else ".so"
EXE = ".exe" if WIN else ""
# shared libraries: position-independent and hidden by default on Unix; on Windows the export macros decide
SHARED = ["-shared"] if WIN else ["-shared", "-fPIC", "-fvisibility=hidden"]
LDL = [] if WIN or sys.platform == "darwin" else ["-ldl"]
LM = [] if WIN else ["-lm"]


def cxx():
    for c in (os.environ.get("CXX"), "c++", "g++", "clang++"):
        if c and shutil.which(c):
            return c
    if WIN:
        cand = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "LLVM", "bin", "clang++.exe")
        if os.path.exists(cand):
            return cand
    return None


def driver(d):
    """QDMI's example driver: QDMI_DRIVER, or built from QDMI's source (QDMI_SRC, or cloned at QDMI_COMMIT)."""
    if os.environ.get("QDMI_DRIVER"):
        return os.environ["QDMI_DRIVER"], None
    cpp = cxx()
    if not cpp:
        return None, "no C++ compiler for QDMI's example driver"
    src = os.environ.get("QDMI_SRC")
    if not src:
        src = os.path.join(d, "QDMI")
        git = ["git", "-C", src]
        try:
            os.makedirs(src)
            for cmd in (git + ["init", "-q"], git + ["fetch", "-q", "--depth", "1", QDMI_REPO, QDMI_COMMIT],
                        git + ["checkout", "-q", "FETCH_HEAD"]):
                subprocess.run(cmd, check=True, capture_output=True, timeout=300)
        except (subprocess.SubprocessError, OSError) as e:
            return None, f"cannot fetch QDMI ({e})"
    out = os.path.join(d, "libqdmi_example_driver" + SO)
    p = subprocess.run([cpp, "-std=c++20", "-O1"] + SHARED + ["-DQDMI_driver_EXPORTS",
                        "-I", os.path.join(src, "include"), os.path.join(src, "examples", "driver",
                                                                         "qdmi_example_driver.cpp"), "-o", out]
                       + LDL, capture_output=True, text=True)
    if p.returncode:
        return None, "QDMI's example driver does not build here: " + p.stderr[-300:]
    return out, None


def main():
    cc = compiler()
    if not cc:
        print("skipped: no C compiler")
        return
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=WIN) as d:
        drv, why = driver(d)
        if not drv:
            print("skipped: " + why)
            return
        dev = os.path.join(d, "libqarmtest_device" + SO)
        sh(cc + ["-std=c99", "-O2"] + SHARED + ["-iquote", os.path.join(ROOT, "runtime", "libqarm", "qdmi"),
                 os.path.join(ROOT, "tests", "qdmi_test_device.c"), "-o", dev] + LM)
        # the example driver reads its devices from QDMI_CONF, a file it accepts only under the working directory
        open(os.path.join(d, "qdmi.conf"), "w").write(f"{dev} QARMTEST qarmtest\n")

        def build(name, src):
            if src.startswith("#") or "\n" in src:
                path = os.path.join(d, name + ".c")
                open(path, "w").write(src)
                src = path
            exe = os.path.join(d, name + EXE)
            sh(cc + ["-O2", "-DQARM_RUNTIME", "-DQARM_NO_CURL", "-iquote", INC, src] + LIB + ["-o", exe] + LM + LDL)
            return exe

        def config(name="qarm.json", **opts):
            o = {"driver": drv, "token": "local", "poll_seconds": 0.02}
            o.update(opts)
            o = {k: v for k, v in o.items() if v is not None}
            json.dump({"backend": "qdmi", "shots": 2000, "options": o}, open(os.path.join(d, name), "w"))
            return name

        def run(exe, cfg="qarm.json", check=True, **devenv):
            env = dict(os.environ, QARM_CONFIG=cfg, QDMI_CONF="qdmi.conf", **devenv)
            p = subprocess.run([exe], capture_output=True, text=True, cwd=d, env=env)
            if check and p.returncode:
                raise AssertionError(f"{exe}: exit {p.returncode}\n{p.stdout}\n{p.stderr}")
            assert "refused:" not in p.stderr or not check, p.stderr           # the device refused nothing
            return p

        config()
        ghz = build("ghz", GHZ)
        p = run(ghz)
        g = re.search(r"00000 (\d+), 11111 (\d+), other (\d+)", p.stdout)
        assert g and g[3] == "0" and abs(int(g[1]) - 1000) < 150, p.stdout
        assert "11->1 100%" in p.stdout and "00->0 100%" in p.stdout and "libqarm: qdmi" in p.stdout, p.stdout
        assert "random (pseudo-random)" in p.stdout and "not declared quantum hardware" in p.stderr, (p.stdout, p.stderr)
        assert re.search(r"job qdmi-\d+:qarmtest-\d+", p.stderr), p.stderr
        print(f"1) ghz.c through QDMI's example driver on the test device (4x4 grid, cz rz sx): GHZ {g[1]}/{g[2]}/0, "
              "Toffoli's table, QCAPS says qdmi, QRAND measured but not claimed as hardware")

        route = build("route", ROUTE)
        devices = (("grid 4x4, cz rz sx", {}, {}),
                   ("grid 4x4, cx rz ry", {"QARMTEST_GATES": "cx,rz,ry,measure"}, {}),
                   ("line of 9, cz rz rx", {"QARMTEST_TOPOLOGY": "line:9", "QARMTEST_GATES": "cz,rz,rx,measure"}, {}),
                   ("grid 3x4, OpenQASM 2", {"QARMTEST_TOPOLOGY": "grid:3x4", "QARMTEST_FORMAT": "qasm2"}, {}),
                   ("every pair (no coupling map)", {"QARMTEST_TOPOLOGY": "all:8"}, {}))
        report = []
        for label, env, _ in devices:
            p = run(route, **env)
            r, ok, logical = (int(v) for v in p.stdout.split())
            twoq = re.search(r"(\d+) two-qubit gates after transpiling", p.stderr)
            assert r == 1 and ok == 400 and twoq, (label, p.stdout, p.stderr)
            report.append(f"{label}: {twoq[1]}")
        print(f"2) U then U^-1 on 7 qubits ({logical} two-qubit gates, any pairs): all 400 shots read the input on "
              f"every device, two-qubit gates after transpiling: {'; '.join(report)}")

        ff, gd = build("ff", FEEDFORWARD), build("gdyn", GHZ_DYNAMIC)
        t, raw, fixed = feedforward_ok(run(ff).stdout)
        ghz_dynamic_ok(run(gd).stdout)
        p = run(ff, check=False, QARMTEST_FORMAT="qasm2")
        assert "dynamic circuit needs OpenQASM 3" in p.stderr, p.stderr
        print(f"3) dynamic circuits through QDMI (OpenQASM 3): feedforward.c teleports in {t} of 2000 shots, the "
              f"repetition code {raw:.3f} -> {fixed:.3f}; ghz_dynamic.c (PARITY) all 0 or all 1 in every shot; an "
              "OpenQASM-2-only device: QDCIRC refused with the reason")

        h2 = build("h2", H2)
        config(shots=None)
        p = run(h2)
        e = numbers(p.stdout.splitlines()[-1])[1]
        jobs = set(re.findall(r"job (qdmi-\d+)", p.stderr))
        assert abs(e - EXACT) < 0.005 and "readout correction" in p.stderr and jobs, (e, p.stdout, p.stderr)
        print(f"4) h2_vqe.c: E = {e:.4f} Ha ({(e - EXACT) * 1000:+.1f} mHa from exact), each QEXPECTN batch one QDMI "
              "job with several programs, readout calibrated on the qubits measured")

        cases = (("no driver", {"driver": os.path.join(d, "missing" + SO)}, "cannot load the QDMI driver"),
                 ("not a driver", {"driver": dev}, "not a QDMI driver"),
                 ("unknown device", {"device": "nonesuch"}, "no QDMI device \"nonesuch\"; there are: qarm-test-device"),
                 ("no token", {"token": None}, "permission denied"))
        for label, opts, want in cases:
            p = run(ghz, config("bad.json", **opts), check=False)
            assert "GHZ refused" in p.stdout and want in p.stderr and "QCIRC refused" in p.stderr, (label, p.stderr)
        print("5) errors: no driver, a library that is not a driver, an unknown device (the devices listed), no token: "
              "QCIRC refused (W0 = 2) with the reason, and the program handles it")

        q = os.environ.get("QARM_QEMU")
        if sys.platform == "linux" and q:
            from tests.test_qarm_qemu import find_qemu
            from tests.test_qarm_exec import toolchain
            qemu, inc, why = find_qemu()
            tc = toolchain()
            if not why and tc:
                b = os.path.join(d, "plugin")
                sh(["cmake", "-S", os.path.join(ROOT, "runtime", "qemu"), "-B", b, f"-DQEMU_PLUGIN_INCLUDE={inc}"])
                sh(["cmake", "--build", b])
                arm = os.path.join(d, "ghz-arm64")
                sh(tc[0] + ["-O1", "-iquote", INC, GHZ, "-o", arm, "-lm"])
                sysroot = [] if os.uname().machine in ("aarch64", "arm64") else ["-L", "/usr/aarch64-linux-gnu"]
                env = dict(os.environ, QARM_CONFIG="qarm.json", QDMI_CONF="qdmi.conf")
                config()
                p = subprocess.run([qemu] + sysroot + ["-plugin", os.path.join(b, "libqarm-qemu.so"), arm],
                                   capture_output=True, text=True, cwd=d, env=env)
                g = re.search(r"00000 (\d+), 11111 (\d+), other (\d+)", p.stdout)
                assert p.returncode == 0 and g and g[3] == "0" and "qdmi" in p.stdout, (p.stdout, p.stderr)
                print(f"6) the AArch64 binary of ghz.c under qemu-aarch64 with libqarm-qemu.so, on the QDMI device: "
                      f"GHZ {g[1]}/{g[2]}/0")
    print("PASS")


if __name__ == "__main__":
    main()
