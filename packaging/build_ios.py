#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""The ready-made package of libqarm for iOS: QNative.xcframework, the static library for the device and for the
simulator, with the QNative functions in it.

    python packaging/build_ios.py [--out DIR] [--work DIR] [--version V] [--ios 13.0]

On a Mac with Xcode and CMake. In DIR (default dist):

    qnative-ios.zip         QNative.xcframework (libqarm.a and Headers/QNative for ios-arm64 and for
                            ios-arm64_x86_64-simulator), README.txt

The name has no release version, so that .../releases/latest/download/qnative-ios.zip is always the latest; the
version is in the package's README.txt.

Each slice (the device's arm64; the simulator's arm64 and x86_64) is built with CMake from bindings/ios. Then every
object of the library is linked into one (ld -r) in which only the interface stays visible: the QARM_API functions
of qarm_rt.h and the core's qn_* (bindings/core/qnative_core.h). An app that links the library therefore sees none
of libqarm's insides, and cannot clash with them. --work (default: a temporary directory) keeps what was built,
for tests/test_ios.py: QNative.xcframework, and exports.txt."""
import argparse, hashlib, os, re, shutil, subprocess, sys, tempfile, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "bindings", "ios")
PARTS = os.path.join(ROOT, "packaging", "ios")
HEADERS = [os.path.join("bindings", "core", "qnative_core.h")] + \
          [os.path.join("include", h) for h in ("qarm_lib.h", "qarm_rt.h", "qarm_isa.h")]
MODULE = "module QNative {\n" + "".join(f'    header "{os.path.basename(h)}"\n' for h in HEADERS) + "    export *\n}\n"
SLICES = [("iphoneos", "arm64"), ("iphonesimulator", "arm64"), ("iphonesimulator", "x86_64")]
CORE = ["qn_init", "qn_config", "qn_config_path", "qn_config_error", "qn_call", "qn_free"]
CORE_DATA = ["qn_functions", "qn_function_count"]


def run(cmd, **kw):
    p = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if p.returncode:
        sys.exit(f"{' '.join(cmd)}: exit {p.returncode}\n{p.stdout[-3000:]}\n{p.stderr[-3000:]}")
    return p.stdout


def xcode():
    """Xcode's version, or None when there is no Xcode with an iOS SDK."""
    if sys.platform != "darwin" or not shutil.which("xcrun"):
        return None
    p = subprocess.run(["xcrun", "--sdk", "iphoneos", "--show-sdk-path"], capture_output=True, text=True)
    if p.returncode or not p.stdout.strip():
        return None
    v = subprocess.run(["xcodebuild", "-version"], capture_output=True, text=True).stdout.split("\n")
    return ", ".join(l.strip() for l in v if l.strip()) or "Xcode"


def interface():
    """The functions and the data of the library's interface, as C names."""
    text = open(os.path.join(ROOT, "include", "qarm_rt.h"), encoding="utf-8").read()
    return sorted(set(re.findall(r"QARM_API\s+[\w\s\*]*?\b(qarm_\w+)\s*\(", text))) + CORE + CORE_DATA


def target(sdk, arch, ios):
    return f"{arch}-apple-ios{ios}" + ("-simulator" if sdk == "iphonesimulator" else "")


def build(sdk, arch, ios, work, exports):
    """One slice: libqarm.a with only the interface visible."""
    b = os.path.join(work, f"{sdk}-{arch}")
    log = run(["cmake", "-S", SRC, "-B", b, "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_SYSTEM_NAME=iOS", "-DCMAKE_OSX_SYSROOT=" + sdk,
               "-DCMAKE_OSX_ARCHITECTURES=" + arch, "-DCMAKE_OSX_DEPLOYMENT_TARGET=" + ios])
    for line in log.splitlines():
        if "libqarm:" in line:
            print(f"  {sdk} {arch}: {line.strip().lstrip('- ')}", flush=True)
    run(["cmake", "--build", b, "--target", "qarm"])
    whole = os.path.join(b, "libqarm", "libqarm.a")
    assert os.path.exists(whole), whole
    # every object into one, with the interface's symbols global and the rest local
    one = os.path.join(b, "qarm.o")
    run(["xcrun", "--sdk", sdk, "clang", "-target", target(sdk, arch, ios), "-r", "-nostdlib", "-Wl,-all_load",
         "-Wl,-exported_symbols_list," + exports, "-o", one, whole])
    lib = os.path.join(b, "libqarm.a")
    if os.path.exists(lib):
        os.remove(lib)
    run(["xcrun", "libtool", "-static", "-o", lib, one])
    return lib


def framework(ios, work):
    """QNative.xcframework in work, and the list of its interface (exports.txt)."""
    exports = os.path.join(work, "exports.txt")
    os.makedirs(work, exist_ok=True)
    open(exports, "w").write("".join(f"_{name}\n" for name in interface()))
    libs = {(sdk, arch): build(sdk, arch, ios, work, exports) for sdk, arch in SLICES}
    sim = os.path.join(work, "simulator", "libqarm.a")
    os.makedirs(os.path.dirname(sim), exist_ok=True)
    run(["xcrun", "lipo", "-create", libs[("iphonesimulator", "arm64")], libs[("iphonesimulator", "x86_64")], "-output", sim])
    headers = os.path.join(work, "Headers")
    shutil.rmtree(headers, ignore_errors=True)
    os.makedirs(os.path.join(headers, "QNative"))
    for h in HEADERS:
        shutil.copy(os.path.join(ROOT, h), os.path.join(headers, "QNative"))
    open(os.path.join(headers, "QNative", "module.modulemap"), "w").write(MODULE)
    out = os.path.join(work, "QNative.xcframework")
    shutil.rmtree(out, ignore_errors=True)
    run(["xcodebuild", "-create-xcframework", "-library", libs[("iphoneos", "arm64")], "-headers", headers,
         "-library", sim, "-headers", headers, "-output", out])
    return out


def package(xcframework, version, ios, tools, outdir):
    text = open(os.path.join(PARTS, "README.txt"), encoding="utf-8").read().replace("\r\n", "\n")
    for k, v in {"VERSION": version, "IOS": ios, "XCODE": tools}.items():
        text = text.replace(f"__{k}__", v)
    assert not re.search(r"__[A-Z]+__", text), re.findall(r"__[A-Z]+__", text)    # __Internal is Unity's
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, "qnative-ios.zip")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("README.txt", text)
        for f in ("LICENSE", "NOTICE"):
            z.write(os.path.join(ROOT, f), f)
        base = os.path.dirname(xcframework)
        for d, _, files in sorted(os.walk(xcframework)):
            for f in sorted(files):
                full = os.path.join(d, f)
                z.write(full, os.path.relpath(full, base).replace(os.sep, "/"))
    return path


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default="dist")
    ap.add_argument("--work")
    ap.add_argument("--version", default="dev")
    ap.add_argument("--ios", default="13.0")
    a = ap.parse_args()
    tools = xcode()
    if not tools:
        sys.exit("no Xcode with an iOS SDK (xcrun --sdk iphoneos): the package is built on a Mac")
    print(f"{tools}; iOS {a.ios} and newer: {', '.join(f'{s} {r}' for s, r in SLICES)}", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = os.path.abspath(a.work) if a.work else tmp
        path = package(framework(a.ios, work), a.version, a.ios, tools, os.path.abspath(a.out))
    names = zipfile.ZipFile(path).namelist()
    digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
    print(f"{path}: {os.path.getsize(path)} bytes, {len(names)} files; sha256 {digest}", flush=True)


if __name__ == "__main__":
    main()
