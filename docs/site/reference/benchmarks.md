# Benchmarks

## Q-ARM and CUDA-Q on a CPU

`bench/` holds five workloads written once as Q-ARM C programs (`bench/qarm/`) and once as CUDA-Q Python programs
(`bench/cudaq/`):

| Program | What it does | Q-ARM | CUDA-Q |
| --- | --- | --- | --- |
| `ghz` | GHZ on n qubits, 1000 shots | `QCIRC` | `sample` |
| `qaoa` | MaxCut, 3 layers, 20 energies | `QVLOAD`, 20 × `QEXPECT` | 20 × `observe` |
| `vqe_grad` | transverse-field Ising energy and gradient, 5n parameters | `QVLOAD`, `QGRAD` | 2·5n + 1 × `observe` (parameter shift) |
| `trotter` | ⟨Z₀⟩ under ZZ + 0.7 X, order 2, 50 steps | `QEVOLVE` | one 50-step kernel, `observe` |
| `dynamic` | 3-qubit repetition code with feed-forward and reset, 2000 shots | `QDCIRC` | `run` |

```sh
pip install cudaq
python3 bench/run.py --quick    # the small sizes, a minute or two
python3 bench/run.py            # every size, about 1.5 hours on 2 cores
```

`run.py` builds and runs everything, checks that the results agree (exact values to 1e-8, shots within statistics),
and writes `bench/results/results.md` and `.json`.

**Warm times** (the second call in a process), 2-core Xeon at 2.1 GHz, gcc 13, CUDA-Q 0.17.0 on `qpp-cpu`:

| Workload | Qubits | Q-ARM + libqarm | Q-ARM under QEMU | CUDA-Q | CUDA-Q slower by |
| --- | --- | --- | --- | --- | --- |
| GHZ, 1000 shots | 12 | 0.074 ms | 0.197 ms | 8.78 ms | 119× |
| GHZ, 1000 shots | 20 | 27.1 ms | 62.3 ms | 3.61 s | 133× |
| QAOA, 3 layers, 20 energies | 12 | 15.2 ms | 40.3 ms | 1.99 s | 131× |
| QAOA, 3 layers, 20 energies | 16 | 264 ms | 645 ms | 44.7 s | 169× |
| VQE energy and gradient | 12 | 2.03 ms | 4.22 ms | 6.41 s | 3,160× |
| VQE energy and gradient | 16 | 24.6 ms | 88.5 ms | 234 s | 9,500× |
| Trotter, order 2, 50 steps | 16 | 193 ms | 647 ms | 53.4 s | 277× |
| Trotter, order 2, 50 steps | 20 | 4.76 s | 10.1 s | over 15 min | — |
| repetition code, 16 rounds | 5 | 96 ms | 188 ms | 3.63 s | 38× |

What the numbers say:

- **Same circuits, same answers: 120 to 280 times faster from 12 qubits up.** The gap grows with the qubit count, so
  it is the simulation itself, not Python.
- **The gradient gap is mostly the algorithm:** `QGRAD` on a simulator uses adjoint differentiation; the CUDA-Q
  program uses parameter shifts. On hardware both need shifted circuits.
- **Small programs pay CUDA-Q's fixed costs:** about 0.6 s for Python and the import, and 70–300 ms to compile a
  kernel on its first call. A Q-ARM program starts in about 2 ms natively and 35 ms under QEMU.
- **QEMU costs 2–3×** over the native runtime on the same source.

What they do not show: CUDA-Q on a GPU (where it is built to be fast and no CPU simulator competes at 30 qubits and
more), `nvq++`-compiled kernels, CUDA-Q's `stim` target for Clifford circuits, or any QPU. The full tables are in
`bench/results/results.md`; the comparison of the two systems beyond speed is in `docs/qarm_vs_cudaq.md`.

### Where each is ahead

| Q-ARM | CUDA-Q |
| --- | --- |
| the program barely changes: oracles come from the machine code, with QArmAuto no quantum code at all | GPU, multi-node and tensor-network simulation |
| one binary for every machine: packets are no-ops on a plain CPU | many hardware vendors |
| answers checked by the program's own code where a check exists | a kernel language for circuits with no classical function behind them |
| an open binary ISA with a conformance program | a mature compiler (MLIR), libraries and community |
| binary rewriting of programs whose sources are gone | |

## The state vector

`tools/qarm_sv_bench.c` times one energy and its gradient on molecule headers; the table is in
[VQE](../qarm/vqe.md#the-state-vector-includeqarm_svh). An 18-qubit LiH (6-31G) energy and gradient takes 0.57 s on
2 cores; libqarm takes up to 24 qubits.

## Oracles from compiled code: the study

`docs/qarm_oracle_study.md` and `bench/qarm_oracles/` ask whether a compiled classical function can be reused as a
quantum oracle at an acceptable cost. Nothing in it claims a speedup. Main results:

- **Correctness.** Every generated oracle is right on every input; rewritten forms (Clifford+T, Qiskit's IBM basis)
  were checked equal on superpositions at 4 and 6 bits.
- **Qubit reuse** (qoracle: XORs in place, ANDs folded into their XOR): 36–41% fewer qubits on the subset-sum
  family, the same on held-out instances, with no extra Toffolis and 5–11% less depth. Against a hand design the
  generated oracle uses 2.4–12.2× the qubits. It fits IBM Fez (156 qubits) up to 6 input bits; one Grover iteration
  at 4 bits is 3,369 CZ.
- **Build time.** qoracle derives loop bounds from the code: a 12-bit build takes 149 ms instead of 805 ms.
- **One executable, every path.** One AArch64 executable, built once, answers the same instance on a plain CPU,
  under `qarm_exec.py`, under QEMU with the plugin, and on the QPU path with a noise model, and declines unsupported
  predicates with the reason.

## The quantum CPU

Resources of whole programs on the quantum CPU (clang -O1, W = 12):

| Program | | AArch64 | RV64IM | RV32IM | x86-64 |
| --- | --- | --- | --- | --- | --- |
| `hello.c` | cycles | 228 | 236 | 236 | 258 |
| | qubits | 525,162 | 271,670 | 147,492 | 301,029 |
| | gates | 28.3 million | 13.7 million | 11.6 million | 15.8 million |
| `factor.c` | cycles | 606 | 610 | 607 | 701 |
| | qubits | 1,372,896 | 683,551 | 361,702 | 803,886 |
| | gates | 81.6 million | 40.9 million | 35.2 million | 57.7 million |

`tools/compare_specialized.py` compares the interpreter with a specialised reversible circuit for one function. See
[The machine](../quantum-cpu/machine.md).
