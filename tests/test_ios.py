# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""libqarm for iOS: QNative.xcframework, the static library for the device and for the simulator with the QNative
functions in it, as packaging/build_ios.py builds and packages it with Xcode.

  1. The build: the package qnative-ios.zip with QNative.xcframework: libqarm.a, the headers and the module map for
     ios-arm64 (the device) and for ios-arm64_x86_64-simulator.
  2. Each library is one an app can link: its architectures; built for iOS or for the simulator, from the lowest iOS
     of the package on; only the interface is visible in it (the QARM_API functions of qarm_rt.h, the core's qn_* and
     its table), so nothing of libqarm's insides can clash with an app's own names; what it needs from outside is
     the system's (libc, libm), nothing else.
  3. The check program (bindings/core/check.c: every QNative function with the result it must give), compiled against
     the package's headers and library, links for the device, and runs in the simulator.
  4. Swift: bindings/ios/check.swift, with "import QNative" from the package's module map, built against the package
     and run in the simulator.

On a Mac with Xcode; elsewhere the test is skipped. QNATIVE_IOS_BUILD and QNATIVE_IOS_PACKAGE name a build (--work) and
a package that build_ios.py has already made, which are then the ones tested. QNATIVE_IOS_SIMULATOR=1: a simulator
is required (without it, 3 and 4 only build when none can be started).
Run: python3 -m tests.test_ios"""
import json, os, platform, plistlib, re, shutil, subprocess, sys, tempfile, zipfile

from tests.test_libqarm_shared import ROOT

sys.path.insert(0, os.path.join(ROOT, "packaging"))
import build_ios as B                                       # noqa: E402

LINES = ["the library", "QNATIVE", "QRAND", "QCOUNTS", "QCOUNTS on the simulator", "QENERGY", "QVQE", "QEVOLVE", "QAOA",
         "a wrong circuit is refused", "the ibm backend is refused"]
SWIFT = ["QCOUNTS from Swift", "QVQE from Swift", "a wrong circuit is refused, from Swift"]
# a slice of the framework: its platform in LC_BUILD_VERSION (as a number or as a name, by otool's version), its architectures
PLATFORM = {"ios-arm64": (("2", "ios"), ["arm64"]), "ios-arm64_x86_64-simulator": (("7", "iossimulator"), ["arm64", "x86_64"])}


def sh(cmd, check=True, timeout=1800):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if check and p.returncode:
        raise AssertionError(f"{' '.join(cmd)}: exit {p.returncode}\n{p.stdout[-3000:]}\n{p.stderr[-3000:]}")
    return p


def passed(out, want, where):
    """A check's output: a line 'ok' for each of want, then PASS."""
    lines = out.replace("\r", "").strip().splitlines()
    assert lines and lines[-1] == "PASS", f"{where}:\n{out[-3000:]}"
    oks = [l[5:].split(":")[0] for l in lines if l.startswith("ok   ")]
    assert oks == want, f"{where}: {oks}"
    return lines


def simulator():
    """The UDID and name of an iPhone simulator, booted for the test; or None with the reason."""
    p = sh(["xcrun", "simctl", "list", "devices", "available", "--json"], check=False)
    if p.returncode:
        return None, "simctl: " + p.stderr.strip()[-200:]
    found = []
    for runtime, devices in json.loads(p.stdout).get("devices", {}).items():
        m = re.search(r"iOS-(\d+)-(\d+)", runtime)
        for dev in devices:
            if m and dev.get("isAvailable", True) and dev["name"].startswith("iPhone"):
                found.append(((int(m.group(1)), int(m.group(2))), dev["state"] == "Booted", dev["name"], dev["udid"]))
    if not found:
        return None, "no iPhone simulator is installed"
    version, booted, name, udid = max(found)
    if not booted:
        p = sh(["xcrun", "simctl", "boot", udid], check=False)
        if p.returncode and "current state: Booted" not in p.stderr:
            return None, "the simulator does not boot: " + p.stderr.strip()[-200:]
        sh(["xcrun", "simctl", "bootstatus", udid, "-b"], check=False, timeout=900)
    return (udid, f"{name}, iOS {version[0]}.{version[1]}"), None


def main():
    tools = B.xcode()
    if not tools:
        print("skipped: no Xcode with an iOS SDK (the package is built on a Mac)")
        return
    if not shutil.which("cmake"):
        print("skipped: no cmake")
        return
    with tempfile.TemporaryDirectory() as d:
        work, pkg = os.environ.get("QNATIVE_IOS_BUILD"), os.environ.get("QNATIVE_IOS_PACKAGE")
        if not (work and pkg):
            work = os.path.join(d, "build")
            sh([sys.executable, os.path.join(ROOT, "packaging", "build_ios.py"), "--work", work, "--out", os.path.join(d, "dist"),
                "--version", "test"])
            pkg = os.path.join(d, "dist", "qnative-ios.zip")
        ios = re.search(r"iOS (\S+) and newer", zipfile.ZipFile(pkg).read("README.txt").decode()).group(1)

        # 1. the package
        x = os.path.join(d, "x")
        zipfile.ZipFile(pkg).extractall(x)
        names = sorted(zipfile.ZipFile(pkg).namelist())
        fw = "QNative.xcframework/"
        want = sorted(["README.txt", "LICENSE", "NOTICE", fw + "Info.plist"] +
                      [f"{fw}{s}/libqarm.a" for s in PLATFORM] +
                      [f"{fw}{s}/Headers/QNative/{os.path.basename(h)}" for s in PLATFORM for h in B.HEADERS] +
                      [f"{fw}{s}/Headers/QNative/module.modulemap" for s in PLATFORM])
        assert names == want, (sorted(set(names) - set(want)), sorted(set(want) - set(names)))
        info = plistlib.load(open(os.path.join(x, fw, "Info.plist"), "rb"))
        ids = sorted(l["LibraryIdentifier"] for l in info["AvailableLibraries"])
        assert ids == sorted(PLATFORM), ids
        readme = zipfile.ZipFile(pkg).read("README.txt").decode()
        assert not re.search(r"__[A-Z]+__", readme) and "QNative.xcframework" in readme, readme[:300]
        sizes = {s: os.path.getsize(os.path.join(x, fw, s, "libqarm.a")) // 1024 for s in PLATFORM}
        print(f"1) {tools}: QNative.xcframework with libqarm.a for {', '.join(f'{s} ({k} KB)' for s, k in sizes.items())}; "
              f"qnative-ios.zip: {os.path.getsize(pkg) // 1024} KB, {len(names)} files")

        # 2. each library
        interface = sorted("_" + n for n in B.interface())
        for s, (plat, archs) in PLATFORM.items():
            lib = os.path.join(x, fw, s, "libqarm.a")
            have = sh(["xcrun", "lipo", "-archs", lib]).stdout.split()
            assert sorted(have) == archs, f"{s}: architectures {have}"
            for arch in archs:
                load = sh(["xcrun", "otool", "-arch", arch, "-l", lib]).stdout
                builds = re.findall(r"cmd LC_BUILD_VERSION\s+cmdsize \d+\s+platform (\S+)\s+minos (\S+)", load)
                # the simulator on Apple silicon begins with iOS 14, so its arm64 library cannot be for an earlier one
                lowest = "14.0" if s.endswith("simulator") and arch == "arm64" and float(ios) < 14 else ios
                assert builds and all(b[0].lower() in plat and b[1] == lowest for b in builds), \
                    f"{s} {arch}: built for {builds}, not platform {plat[1]}, iOS {lowest}"
                defined = sorted(l.split()[-1] for l in sh(["xcrun", "nm", "-arch", arch, "-gU", lib]).stdout.splitlines()
                                 if len(l.split()) == 3)
                assert defined == interface, (s, arch, sorted(set(defined) - set(interface)), sorted(set(interface) - set(defined)))
                needs = sorted(set(l.split()[-1] for l in sh(["xcrun", "nm", "-arch", arch, "-gu", lib]).stdout.splitlines()
                                   if l.strip().startswith("_") or " U " in l or l.strip().startswith("U ")))
                odd = [n for n in needs if re.match(r"_(curl|omp|GOMP|kmp|qarm|qn_|qj_|qt_|qibm|qq)", n)]
                assert not odd, f"{s} {arch}: needs {odd}"
        print(f"2) each libqarm.a: for iOS {ios} and newer (the device: arm64; the simulator: arm64 and x86_64); only the "
              f"interface is visible, {len(interface)} names (QARM_API's, qn_*); it needs only the system's libraries")

        # 3 and 4. the check programs, built against the package
        host = "arm64" if platform.machine() == "arm64" else "x86_64"
        sim_dir, dev_dir = os.path.join(x, fw, "ios-arm64_x86_64-simulator"), os.path.join(x, fw, "ios-arm64")
        check_c = os.path.join(ROOT, "bindings", "core", "check.c")
        cc = lambda sdk, arch, slice_dir, out: sh(
            ["xcrun", "--sdk", sdk, "clang", "-target", B.target(sdk, arch, ios), "-O2", '-DQN_HOST="iOS"',
             "-I", os.path.join(slice_dir, "Headers", "QNative"), check_c, os.path.join(slice_dir, "libqarm.a"), "-lm", "-o", out])
        cc("iphoneos", "arm64", dev_dir, os.path.join(d, "check_device"))
        exe = os.path.join(d, "qnative_check")
        cc("iphonesimulator", host, sim_dir, exe)
        swift = os.path.join(d, "check_swift")
        main_swift = os.path.join(d, "main.swift")
        shutil.copy(os.path.join(ROOT, "bindings", "ios", "check.swift"), main_swift)
        sh(["xcrun", "--sdk", "iphonesimulator", "swiftc", "-target", B.target("iphonesimulator", host, ios), "-O",
            "-I", os.path.join(sim_dir, "Headers"), main_swift, "-L", sim_dir, "-lqarm", "-o", swift])

        must = os.environ.get("QNATIVE_IOS_SIMULATOR") == "1"
        sim, why = simulator()
        if not sim:
            assert not must, f"QNATIVE_IOS_SIMULATOR=1, but {why}"
            print(f"3) the check program links for the device and for the simulator ({host}); not run: {why}")
            print("4) check.swift builds with 'import QNative' against the package; not run")
        else:
            udid, name = sim
            p = sh(["xcrun", "simctl", "spawn", udid, exe], check=False)
            lines = passed(p.stdout, LINES, f"the simulator ({name})\n{p.stderr[-800:]}")
            print(f"3) the check program, against the package's headers and library: links for the device (arm64); in the "
                  f"simulator ({name}, {host}) it passes:")
            for l in lines[:-1]:
                print("     " + l)
            p = sh(["xcrun", "simctl", "spawn", udid, swift], check=False)
            lines = passed(p.stdout, SWIFT, f"check.swift in the simulator\n{p.stderr[-800:]}")
            print("4) Swift, 'import QNative' from the package's module map, in the simulator:")
            for l in lines[:-1]:
                print("     " + l)
    print("PASS")


if __name__ == "__main__":
    main()
