#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""Writes molecules.json for the chemistry sheets: H2 in STO-3G at several bond lengths (4 qubits, Jordan-Wigner),
with its UCCSD ansatz, Hartree-Fock and exact energies, and the exact low-lying energies. Uses
tools/qarm_molecule.py, so it needs PySCF; the workbook generator reads only the JSON.

    python3 bindings/excel/algorithms/make_molecules.py"""
import json
import os
import sys
import types

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "tools"))
import qarm_molecule as Q  # noqa: E402

LENGTHS = (0.5, 0.6, 0.735, 0.9, 1.1, 1.4, 1.8, 2.3)


def pstring(x, z, n):
    return "".join("Y" if x >> q & 1 and z >> q & 1 else "X" if x >> q & 1 else "Z" if z >> q & 1 else "I"
                   for q in reversed(range(n)))


def sector_levels(H, n, m, na, nb):
    pc = Q.pc
    amask = (1 << m) - 1
    basis = [b for b in range(1 << n) if pc(b & amask) == na and pc(b >> m) == nb]
    index = {b: i for i, b in enumerate(basis)}
    M = np.zeros((len(basis), len(basis)), complex)
    for (x, z), c in H.items():
        ph = 1j ** (pc(x & z) & 3)
        for b in basis:
            t = b ^ x
            if t in index:
                M[index[t], index[b]] += c * ph * (-1 if pc(b & z) & 1 else 1)
    return sorted(float(v) for v in np.linalg.eigvalsh(M))


def main():
    out = []
    for L in LENGTHS:
        args = types.SimpleNamespace(atom=f"H 0 0 0; H 0 0 {L}", basis="sto-3g", active=None, charge=0, spin=0,
                                     check_max_qubits=20)
        r = Q.build(args)
        n = r["n"]
        const = r["H"].get((0, 0), 0.0)
        terms = [[pstring(x, z, n), c] for (x, z), c in sorted(r["H"].items()) if x or z]
        exc = [[[pstring(x, z, n), s] for x, z, s in rots] for rots, _ in r["exc"]]
        names = [name for _, name in r["exc"]]
        out.append(dict(length=L, qubits=n, const=const, terms=terms, init=r["init"], e_hf=r["e_hf"],
                        e_ref=r["e_ref"], excitations=exc, names=names,
                        levels=sector_levels(r["H"], n, r["m"], r["na"], r["nb"])))
    with open(os.path.join(HERE, "molecules.json"), "w") as f:
        json.dump(dict(molecule="H2", basis="sto-3g", mapping="Jordan-Wigner", data=out), f, indent=1)
    print(os.path.join(HERE, "molecules.json"))


if __name__ == "__main__":
    main()
