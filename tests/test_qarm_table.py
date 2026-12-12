# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""Table oracles, the ORACLE and PHASE gates of ISA 1.5 (docs/qarm_isa.md 5.10). Host compiler, no emulator.

  1. tests/qarm_table_driver.c in the plain build (include/qarm.h's state vector) and the native build (libqarm),
     each check in both:
       - ORACLE on every basis input of 40 random tables, on random registers in either order: one outcome,
         y XOR f(x);
       - ORACLE and PHASE on a superposition: the state vector equals the reference permutation, signs included;
       - Grover's search in 5 qubits with the oracle and the diffusion both PHASE tables: the marked item, p > 0.99;
       - Shor's period finding for 15 (8 counting qubits, f(x) = 7^x mod 15 as an ORACLE, the inverse QFT): every
         outcome on a peak, the period 4, the factors 3 and 5;
       - native only (21 qubits): 4369 = 17 x 257 with a = 3 (period 256) and a = 15 (period 32), and 771 = 3 x 257;
       - every refusal of 5.10; QDCIRC with a conditional ORACLE after a measurement.
  2. The native build again with OpenMP (the swaps of a table gate split across threads): the same results.
  3. On the ibm backend (no network: refused before anything is sent) a circuit with a table oracle is refused with
     the reason, and QCAPS drops QARM_F_TABLE there.
Run: python3 -m tests.test_qarm_table"""
import os, subprocess, tempfile
from tests.test_libqarm import ROOT, INC, LIB, HTTP_FLAGS, compiler, sh

DRIVER = os.path.join(ROOT, "tests", "qarm_table_driver.c")
IBM = r"""
#include <stdio.h>
#include "qarm.h"
static const uint64_t f[2] = {0, 1};
int main(void)
{
    static uint64_t s[4];
    qarm_table t = {1, 1, f};
    qarm_gate g = qarm_table_gate(QARM_G_ORACLE, 0, 1, &t);
    qarm_circuit c = {2, 1, &g};
    qarm_capabilities caps;
    int rc = qarm_run(&c, 4, s), have = qarm_caps(&caps) >= 0 && (caps.features & QARM_F_TABLE);
    printf("%d %d\n", rc, have);
    return 0;
}
"""


def build(cc, src, exe, native, extra=()):
    cmd = cc + ["-O2", "-iquote", INC] + list(extra)
    if native:
        cflags, libs = HTTP_FLAGS[None]
        cmd += ["-DQARM_RUNTIME"] + cflags + [src] + LIB + libs
    else:
        cmd += [src]
    cmd += ["-o", exe]
    if os.name != "nt":
        cmd.append("-lm")
    sh(cmd)


def run(exe, env=None):
    p = subprocess.run([exe], capture_output=True, text=True, env=env)
    return p.returncode, p.stdout, p.stderr


def main():
    cc = compiler()
    if cc is None:
        print("skipped: no C compiler")
        return
    exe = ".exe" if os.name == "nt" else ""
    with tempfile.TemporaryDirectory() as d:
        results = {}
        for name, native, extra in (("plain", False, ()), ("native", True, ()),
                                    ("native+OpenMP", True, ("-fopenmp",) if os.name != "nt" else ())):
            out = os.path.join(d, name.replace("+", "_") + exe)
            try:
                build(cc, DRIVER, out, native, extra)
            except (subprocess.CalledProcessError, AssertionError):
                if "OpenMP" in name:
                    print(f"{name}: skipped (no OpenMP)")
                    continue
                raise
            rc, text, err = run(out, dict(os.environ, QARM_BACKEND="exact") if native else None)
            print(f"--- {name}\n{text.rstrip()}")
            assert rc == 0 and "FAIL" not in text, (name, text, err[-2000:])
            results[name] = [line for line in text.splitlines() if line.startswith("ok ")]
        assert len(results["plain"]) == 6 and len(results["native"]) == 9, results
        assert "table oracle" in run(os.path.join(d, "native" + exe), dict(os.environ, QARM_BACKEND="exact"))[2]
        print("1-2) the driver passes in the plain, native and OpenMP builds")

        src, out = os.path.join(d, "ibm.c"), os.path.join(d, "ibm" + exe)
        open(src, "w").write(IBM)
        build(cc, src, out, True)
        rc, text, err = run(out, dict(os.environ, QARM_BACKEND="ibm", QARM_CONFIG=os.path.join(d, "none.json")))
        assert text.split() == ["-1", "0"], (text, err)
        assert "table oracle" in err and "exact and simulator do" in err, err
        print("3) ibm: refused before sending, with the reason; QCAPS does not claim table oracles there")
    print("PASS")


if __name__ == "__main__":
    main()
