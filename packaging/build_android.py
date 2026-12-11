#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""The ready-made package of libqarm for Android: the shared library for each ABI, with the QNative functions in it.

    python packaging/build_android.py [--ndk DIR] [--out DIR] [--work DIR] [--version V] [--api N] [ABI...]

The NDK is --ndk, or ANDROID_NDK_HOME, ANDROID_NDK_LATEST_HOME or ANDROID_NDK_ROOT. The ABIs are arm64-v8a,
armeabi-v7a and x86_64 unless some are named. In DIR (default dist):

    qnative-android.zip     jniLibs/<abi>/libqarm.so, include/*.h, check/<abi>/qnative_check, README.txt

The name has no release version, so that .../releases/latest/download/qnative-android.zip is always the latest; the
version is in the package's README.txt.

Each ABI is built with CMake from bindings/android (libqarm with -DQARM_QNATIVE=ON, and the check program) into
--work/<abi> (default: a temporary directory), which tests/test_android.py reads: libqarm/libqarm.so, qnative_check
and qnative_check_static. Needs CMake and the NDK; Ninja is used when it is there."""
import argparse, hashlib, os, re, shutil, subprocess, sys, tempfile, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "bindings", "android")
PARTS = os.path.join(ROOT, "packaging", "android")
ABIS = ["arm64-v8a", "armeabi-v7a", "x86_64"]
HEADERS = [os.path.join("include", h) for h in ("qarm.h", "qarm_isa.h", "qarm_rt.h", "qarm_sv.h", "qarm_opt.h", "qarm_lib.h")] + \
          [os.path.join("bindings", "core", "qnative_core.h")]
ANDROID = {21: "5.0", 22: "5.1", 23: "6.0", 24: "7.0", 25: "7.1", 26: "8.0", 27: "8.1", 28: "9", 29: "10", 30: "11"}


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode:
        sys.exit(f"{' '.join(cmd)}: exit {p.returncode}\n{p.stdout[-3000:]}\n{p.stderr[-3000:]}")
    return p.stdout


def find_ndk(given=None):
    """The NDK's directory, or None."""
    for d in [given] + [os.environ.get(v) for v in ("ANDROID_NDK_HOME", "ANDROID_NDK_LATEST_HOME", "ANDROID_NDK_ROOT")]:
        if d and os.path.exists(os.path.join(d, "build", "cmake", "android.toolchain.cmake")):
            return d
    return None


def ndk_version(ndk):
    m = re.search(r"Pkg\.Revision\s*=\s*(\S+)", open(os.path.join(ndk, "source.properties")).read())
    return m.group(1) if m else "?"


def ndk_tool(ndk, name):
    """A tool of the NDK's LLVM (llvm-strip, llvm-readelf, llvm-nm)."""
    base = os.path.join(ndk, "toolchains", "llvm", "prebuilt")
    for host in sorted(os.listdir(base)):
        for exe in (name, name + ".exe"):
            if os.path.exists(os.path.join(base, host, "bin", exe)):
                return os.path.join(base, host, "bin", exe)
    sys.exit(f"no {name} in {base}")


def build(ndk, abi, api, work):
    """One ABI, in work/<abi>: the paths of libqarm.so, the check and the static check."""
    b = os.path.join(work, abi)
    cmd = ["cmake", "-S", SRC, "-B", b, "-DCMAKE_BUILD_TYPE=Release",
           "-DCMAKE_TOOLCHAIN_FILE=" + os.path.join(ndk, "build", "cmake", "android.toolchain.cmake"),
           "-DANDROID_ABI=" + abi, f"-DANDROID_PLATFORM=android-{api}", "-DANDROID_SUPPORT_FLEXIBLE_PAGE_SIZES=ON"]
    if shutil.which("ninja"):
        cmd += ["-G", "Ninja"]
    log = run(cmd)
    for line in log.splitlines():
        if "libqarm:" in line:
            print(f"  {abi}: {line.strip().lstrip('- ')}", flush=True)
    run(["cmake", "--build", b])
    paths = [os.path.join(b, "libqarm", "libqarm.so"), os.path.join(b, "qnative_check"), os.path.join(b, "qnative_check_static")]
    for p in paths:
        assert os.path.exists(p), p
    return paths


def package(ndk, built, version, api, outdir):
    """qnative-android.zip from the built ABIs: the libraries and the checks stripped."""
    strip = ndk_tool(ndk, "llvm-strip")
    text = open(os.path.join(PARTS, "README.txt"), encoding="utf-8").read().replace("\r\n", "\n")
    for k, v in {"VERSION": version, "API": ANDROID.get(api, f"API {api}"), "LEVEL": str(api), "NDK": ndk_version(ndk)}.items():
        text = text.replace(f"__{k}__", v)
    assert "__" not in text, re.findall(r"__\w+__", text)
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, "qnative-android.zip")
    with tempfile.TemporaryDirectory() as d, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("README.txt", text)
        for f in ("LICENSE", "NOTICE"):
            z.write(os.path.join(ROOT, f), f)
        for h in HEADERS:
            z.write(os.path.join(ROOT, h), "include/" + os.path.basename(h))
        for abi, (so, check, _) in sorted(built.items()):
            for src, name, how in ((so, f"jniLibs/{abi}/libqarm.so", "--strip-unneeded"), (check, f"check/{abi}/qnative_check", "--strip-all")):
                tmp = os.path.join(d, abi + "-" + os.path.basename(name))
                run([strip, how, "-o", tmp, src])
                info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
                info.external_attr = 0o755 << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, open(tmp, "rb").read())
    return path


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ndk")
    ap.add_argument("--out", default="dist")
    ap.add_argument("--work")
    ap.add_argument("--version", default="dev")
    ap.add_argument("--api", type=int, default=21)
    ap.add_argument("abi", nargs="*")
    a = ap.parse_args()
    ndk = find_ndk(a.ndk)
    if not ndk:
        sys.exit("no Android NDK: --ndk DIR, or ANDROID_NDK_HOME")
    abis = a.abi or ABIS
    print(f"Android NDK {ndk_version(ndk)} ({ndk}), API level {a.api}: {', '.join(abis)}", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = os.path.abspath(a.work) if a.work else tmp
        built = {abi: build(ndk, abi, a.api, work) for abi in abis}
        path = package(ndk, built, a.version, a.api, os.path.abspath(a.out))
    names = zipfile.ZipFile(path).namelist()
    digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
    print(f"{path}: {os.path.getsize(path)} bytes, {len(names)} files for {', '.join(abis)}; sha256 {digest}", flush=True)


if __name__ == "__main__":
    main()
