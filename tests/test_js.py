# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""libqarm in JavaScript (bindings/js): libqarm.wasm in Node.js.

  1. bindings/js/build.sh builds libqarm.wasm from runtime/libqarm and bindings/core with wasi-sdk (downloaded once into
     ~/.cache/qarm, or WASI_SDK): the result must equal the committed bindings/js/libqarm.wasm, so the module the
     playground and npm use is the current C code. Skipped when wasi-sdk cannot be had (no network).
  2. node bindings/js/test.mjs: the checks of the Python binding (tests/test_libqarm_shared.py) on the module:
     version, settings, Bell pair, seeds, H2 VQE with gradient and QVSAMPLE, feed-forward, QSEARCH and QMIN,
     QEVOLVE within its bound, a refused circuit; and the QNative functions of Excel and PostgreSQL (bindings/core):
     QCOUNTS, QENERGY (H2), QVQE, QEVOLVE, QRAND, QNATIVE, QAOA (a graph's largest cut, the true minimum of a cost of
     10 bits), an unknown gate, the ibm backend refused.
  3. node bindings/js/examples/demo.mjs: the Bell pair and H2 at -1.137306 Ha.

    python3 -m tests.test_js"""
import os
import shutil
import subprocess
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = os.path.join(ROOT, "bindings", "js")


def main():
    node = shutil.which("node")
    if not node:
        print("skipped: no node")
        return
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "libqarm.wasm")
        p = subprocess.run(["sh", os.path.join(JS, "build.sh")], env=dict(os.environ, OUT=out),
                           capture_output=True, text=True)
        if p.returncode == 0:
            same = open(out, "rb").read() == open(os.path.join(JS, "libqarm.wasm"), "rb").read()
            assert same, "bindings/js/libqarm.wasm is not the build of the current runtime/libqarm: run bindings/js/build.sh"
            print(f"1) libqarm.wasm rebuilt with wasi-sdk: identical to the committed module ({os.path.getsize(out)} bytes)")
        else:
            print("1) libqarm.wasm not rebuilt (no wasi-sdk): " + (p.stderr.strip().splitlines() or ["?"])[-1])
    t = subprocess.run([node, os.path.join(JS, "test.mjs")], capture_output=True, text=True, cwd=JS)
    assert t.returncode == 0 and t.stdout.rstrip().endswith("ok"), t.stdout + t.stderr
    print("2) Node.js " + subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip()
          + ": " + " ".join(t.stdout.split()[:4]) + "; Bell pair, seeds, H2 VQE " + t.stdout.split("vqe ")[1].split()[0]
          + " Ha with gradient and samples, feed-forward, QSEARCH, QMIN, QEVOLVE, a refused circuit; the QNative "
          "functions QCOUNTS, QENERGY, QVQE, QEVOLVE, QRAND, QNATIVE, QAOA")
    demo = subprocess.run([node, os.path.join(JS, "examples", "demo.mjs")], capture_output=True, text=True)
    assert demo.returncode == 0 and "E = -1.137306 Ha" in demo.stdout, demo.stdout + demo.stderr
    print("3) examples/demo.mjs: " + demo.stdout.strip().splitlines()[-1])
    print("PASS")


if __name__ == "__main__":
    main()
