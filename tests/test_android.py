# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""libqarm for Android: the shared library of each ABI, with the QNative functions in it, as packaging/build_android.py
builds and packages it with the Android NDK.

  1. The build: libqarm.so for arm64-v8a, armeabi-v7a and x86_64, and the package qnative-android.zip with its files.
  2. Each libqarm.so is one an app can ship: its name inside is libqarm.so (no version); it needs only Android's own
     libc, libm and libdl (OpenMP is inside); it exports exactly the QARM_API functions of qarm_rt.h and the six of
     the core (qn_init, qn_call, ...); the 64-bit ones are aligned for 16 KB pages.
  3. The check program (bindings/android/check.c: every QNative function with the result it must give), built static,
     runs for each ABI on this machine: x86_64 as it is, arm64-v8a under qemu-aarch64, armeabi-v7a under qemu-arm.
  4. (adb with a device or an emulator; required when QNATIVE_ANDROID_DEVICE=1) libqarm.so and the check program of
     the device's ABI, pushed to the device: the check passes there, on Android's own loader and libc.

The NDK is ANDROID_NDK_HOME, ANDROID_NDK_LATEST_HOME or ANDROID_NDK_ROOT; without one the test is skipped.
QNATIVE_ANDROID_BUILD and QNATIVE_ANDROID_PACKAGE name a build (--work) and a package that build_android.py has
already made, which are then the ones tested.
Run: python3 -m tests.test_android"""
import os, platform, re, shutil, subprocess, sys, tempfile, zipfile

from tests.test_libqarm_shared import ROOT, declared

sys.path.insert(0, os.path.join(ROOT, "packaging"))
import build_android as B                                   # noqa: E402

CORE = ["qn_call", "qn_config", "qn_config_error", "qn_config_path", "qn_free", "qn_init"]
SYSTEM = {"libc.so", "libm.so", "libdl.so"}
EMULATORS = {"arm64-v8a": ("aarch64", ["qemu-aarch64", "qemu-aarch64-static"]),
             "armeabi-v7a": ("armv7l", ["qemu-arm", "qemu-arm-static"]),
             "x86_64": ("x86_64", ["qemu-x86_64", "qemu-x86_64-static"])}
LINES = ["the library", "QNATIVE", "QRAND", "QCOUNTS", "QCOUNTS on the simulator", "QENERGY", "QVQE", "QEVOLVE", "QAOA",
         "a wrong circuit is refused", "the ibm backend is refused"]


def sh(cmd, check=True, timeout=900):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if check and p.returncode:
        raise AssertionError(f"{' '.join(cmd)}: exit {p.returncode}\n{p.stdout[-3000:]}\n{p.stderr[-3000:]}")
    return p


def passed(out, where):
    """The check's output: a line 'ok' for each function, then PASS."""
    lines = out.replace("\r", "").strip().splitlines()
    assert lines and lines[-1] == "PASS", f"{where}:\n{out[-3000:]}"
    oks = [l[5:].split(":")[0] for l in lines if l.startswith("ok   ")]
    assert oks == LINES, f"{where}: {oks}"
    return lines


def main():
    ndk = B.find_ndk()
    if not ndk:
        print("skipped: no Android NDK (ANDROID_NDK_HOME)")
        return
    if not shutil.which("cmake"):
        print("skipped: no cmake")
        return
    readelf, nm = B.ndk_tool(ndk, "llvm-readelf"), B.ndk_tool(ndk, "llvm-nm")
    with tempfile.TemporaryDirectory() as d:
        work, pkg = os.environ.get("QNATIVE_ANDROID_BUILD"), os.environ.get("QNATIVE_ANDROID_PACKAGE")
        if not (work and pkg):
            work = os.path.join(d, "build")
            sh([sys.executable, os.path.join(ROOT, "packaging", "build_android.py"), "--ndk", ndk, "--work", work,
                "--out", os.path.join(d, "dist"), "--version", "test"])
            pkg = os.path.join(d, "dist", "qnative-android.zip")
        built = {abi: [os.path.join(work, abi, "libqarm", "libqarm.so"), os.path.join(work, abi, "qnative_check"),
                       os.path.join(work, abi, "qnative_check_static")] for abi in B.ABIS}

        # 1. the package
        names = sorted(zipfile.ZipFile(pkg).namelist())
        want = sorted(["README.txt", "LICENSE", "NOTICE"] + ["include/" + os.path.basename(h) for h in B.HEADERS] +
                      [f"jniLibs/{abi}/libqarm.so" for abi in B.ABIS] + [f"check/{abi}/qnative_check" for abi in B.ABIS])
        assert names == want, (names, want)
        readme = zipfile.ZipFile(pkg).read("README.txt").decode()
        assert "__" not in readme and "jniLibs/arm64-v8a/libqarm.so" in readme, readme[:300]
        sizes = {abi: zipfile.ZipFile(pkg).getinfo(f"jniLibs/{abi}/libqarm.so").file_size for abi in B.ABIS}
        print(f"1) NDK {B.ndk_version(ndk)}: libqarm.so for {', '.join(f'{a} ({s // 1024} KB)' for a, s in sizes.items())}; "
              f"qnative-android.zip: {os.path.getsize(pkg) // 1024} KB, {len(names)} files")

        # 2. each library, as the package has it
        api = declared()
        x = os.path.join(d, "x")
        zipfile.ZipFile(pkg).extractall(x)
        for abi in B.ABIS:
            so = os.path.join(x, "jniLibs", abi, "libqarm.so")
            dyn = sh([readelf, "-d", so]).stdout
            soname = re.findall(r"\(SONAME\).*\[(.*?)\]", dyn)
            needed = set(re.findall(r"\(NEEDED\).*\[(.*?)\]", dyn))
            assert soname == ["libqarm.so"], f"{abi}: SONAME {soname}"
            assert needed <= SYSTEM, f"{abi}: needs {sorted(needed - SYSTEM)} beside Android's libc, libm and libdl"
            exported = sorted(l.split()[-1] for l in sh([nm, "-D", "--defined-only", so]).stdout.splitlines()
                              if len(l.split()) == 3 and l.split()[1] in "TW")
            assert exported == sorted(api + CORE), (abi, sorted(set(exported) - set(api + CORE)), sorted(set(api + CORE) - set(exported)))
            aligns = [int(a, 16) for a in re.findall(r"^\s*LOAD\s.*\s(0x[0-9a-f]+)\s*$", sh([readelf, "-lW", so]).stdout, re.M)]
            assert aligns and (abi == "armeabi-v7a" or all(a >= 0x4000 for a in aligns)), f"{abi}: LOAD segments aligned to {aligns}"
        print(f"2) each libqarm.so: SONAME libqarm.so, needs only {', '.join(sorted(SYSTEM))}; exports the {len(api)} "
              f"QARM_API functions and the core's {len(CORE)} (qn_*), nothing else; 64-bit segments aligned to 16 KB")

        # 3. the static check of each ABI, on this machine
        host = platform.machine().lower()
        ran = []
        for abi in B.ABIS:
            machine, emulators = EMULATORS[abi]
            exe = built[abi][2]
            native = sys.platform.startswith("linux") and host in (machine, "amd64" if machine == "x86_64" else machine,
                                                                    "arm64" if machine == "aarch64" else machine)
            emu = next((e for e in emulators if shutil.which(e)), None)
            if not native and not emu:
                ran.append(f"{abi} not run (no {emulators[0]})")
                continue
            p = sh(([] if native else [emu]) + [exe], check=False)
            lines = passed(p.stdout, f"{abi} ({'this machine' if native else emu})\n{p.stderr[-800:]}")
            ran.append(f"{abi} {'on this machine' if native else 'under ' + emu} ({lines[0].split(', ')[2]})")
        assert any("not run" not in r for r in ran) or os.name == "nt", ran
        print(f"3) the check program, static, passes for {'; '.join(ran)}: QNATIVE, QRAND, QCOUNTS (also GHZ on 18 qubits on the "
              f"simulator), QENERGY (H2 -1.137306 Ha), QVQE, QEVOLVE, QAOA, and what is refused says why")

        # 4. on a device or an emulator
        must = os.environ.get("QNATIVE_ANDROID_DEVICE") == "1"
        adb = shutil.which("adb")
        state = sh([adb, "get-state"], check=False).stdout.strip() if adb else ""
        if state != "device":
            assert not must, f"QNATIVE_ANDROID_DEVICE=1, but adb has no device ({'no adb' if not adb else state or 'none'})"
            print("4) skipped: no device or emulator on adb")
        else:
            prop = lambda name: sh([adb, "shell", "getprop", name]).stdout.strip()
            abi = prop("ro.product.cpu.abi")
            assert abi in B.ABIS, f"the device's ABI is {abi}"
            dest = "/data/local/tmp/qnative"
            sh([adb, "shell", f"rm -rf {dest} && mkdir -p {dest}"])
            sh([adb, "push", os.path.join(x, "jniLibs", abi, "libqarm.so"), os.path.join(x, "check", abi, "qnative_check"), dest + "/"])
            p = sh([adb, "shell", f"cd {dest} && chmod 755 qnative_check && LD_LIBRARY_PATH=. ./qnative_check"], check=False)
            lines = passed(p.stdout, f"the device ({abi})\n{p.stderr[-800:]}")
            page = sh([adb, "shell", "getconf", "PAGE_SIZE"], check=False).stdout.strip()
            page = page if page.isdigit() else ""                    # Android 5 has no getconf
            sh([adb, "shell", f"rm -rf {dest}"])
            print(f"4) on the device (Android {prop('ro.build.version.release')}, API {prop('ro.build.version.sdk')}, {abi}, "
                  f"pages of {page or '?'} bytes): the package's libqarm.so, loaded by its check program, passes:")
            for l in lines[:-1]:
                print("     " + l)
    print("PASS")


if __name__ == "__main__":
    main()
