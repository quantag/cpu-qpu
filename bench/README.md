# Benchmarks: Q-ARM and CUDA-Q on a CPU

The same five workloads, written once as Q-ARM C programs (`qarm/`) and once as CUDA-Q Python programs
(`cudaq/`), timed on the same machine. `run.py` builds and runs them all, checks that they agree, and
writes `results/results.md` and `results/results.json`. What the numbers mean is in
[docs/qarm_vs_cudaq.md](../docs/qarm_vs_cudaq.md).

```sh
pip install cudaq            # CUDA-Q's Python package; its CPU target is qpp-cpu
python3 bench/run.py --quick # the small sizes, a minute or two
python3 bench/run.py         # every size, about 1.5 hours on 2 cores
```

With `QARM_QEMU` (a `qemu-aarch64` built with plugins) and `QARM_QEMU_INCLUDE` (its include directory)
set, and `aarch64-linux-gnu-gcc` and `cmake` installed, the AArch64 binaries also run under the QEMU
plugin.

## The workloads

| program | what it does | Q-ARM instructions | CUDA-Q calls |
|---|---|---|---|
| `ghz` | GHZ on n qubits, 1000 shots | `QCIRC` | `sample` |
| `qaoa` | MaxCut on a ring with chords, 3 layers, 20 energies at 20 angle settings | `QVLOAD`, 20 × `QEXPECT` | 20 × `observe` |
| `vqe_grad` | transverse-field Ising energy and its gradient, 5n parameters | `QVLOAD`, `QGRAD` | 2·5n + 1 × `observe` (parameter shift) |
| `trotter` | ⟨Z₀⟩ after evolving under ZZ + 0.7 X, order 2, 50 steps | `QEVOLVE` | one kernel of 50 steps, `observe` |
| `dynamic` | a 3-qubit repetition code with mid-circuit measurement, feed-forward correction and reset, 2000 shots | `QDCIRC` | `run` |

Each pair computes the same mathematics. QAOA, VQE and Trotter agree to 1e-8 (in practice to 10 digits);
GHZ must give all-0 or all-1 in every shot; the dynamic circuit's success counts must agree within five
standard deviations.

## How it is measured

- Every program does its work **twice in one process** and prints both times. The first call ("cold")
  includes CUDA-Q's JIT compilation of the kernel; the second ("warm") is the steady state that a
  loop in an optimizer sees. The process's whole run time ("wall") includes Python's start-up and
  `import cudaq`.
- Each time is the median of three processes, or one process when it runs over a minute.
- Three Q-ARM builds of the same C file:
  - **plain**: `gcc -O2 -fopenmp`, no runtime. The packets are skipped and `qarm.h`'s classical path
    simulates the circuit itself, up to 12 qubits.
  - **+ libqarm**: the same file linked with the native runtime (`-DQARM_RUNTIME`), configured with no
    QPU, so the exact state-vector backend answers.
  - **under QEMU**: the AArch64 binary, its packets executed by the QEMU plugin.
- CUDA-Q is the Python package (no `nvq++` was available), on its default CPU target `qpp-cpu`.

## What this does not measure

- **GPUs.** CUDA-Q's fast simulators (`nvidia`, `nvidia-mgpu`, `tensornet`) need an NVIDIA GPU. On a
  GPU, CUDA-Q is in a different class from any CPU simulator, Q-ARM's included.
- **`nvq++`.** Compiled C++ kernels avoid Python's per-call cost, which matters at small sizes; the
  simulation itself is the same `qpp-cpu`.
- **Hardware.** Neither side ran on a QPU here.

Both simulators use every core (OpenMP); the reference machine has two.
