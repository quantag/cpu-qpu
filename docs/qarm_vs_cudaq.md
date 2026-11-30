# Q-ARM and CUDA-Q

Both put quantum work into ordinary C/C++ programs, but they start from opposite ends. This note says
where each is ahead, as of November 2026. CUDA-Q facts are from NVIDIA's documentation
(nvidia.github.io/cuda-quantum).

## The difference in one line

- **CUDA-Q:** you write a quantum kernel, and a compiler lowers it to a target.
- **Q-ARM:** you write, or already have, classical code. An instruction names the algorithm, and the
  runtime builds the quantum part from the program's machine code.

## Side by side

| | CUDA-Q | Q-ARM |
|---|---|---|
| What the programmer writes | quantum kernels: gates, measurements, control flow (`__qpu__`, `@cudaq.kernel`) | a C function (`int f(int)`), or tables (Hamiltonian, ansatz, circuit), and one call: `qarm_search(f, …)`, `qarm_min`, `qarm_period`, `qarm_expect_n`, … |
| Oracles | written by hand as kernels | built from the function's compiled AArch64 or x86-64 code (qoracle) and verified on every input |
| Where the quantum part lives | MLIR (Quake) and QIR, produced by `nvq++` or the Python JIT | packets in the program's own machine code: 8 words that a plain CPU branches over |
| Without quantum hardware or a simulator | a kernel needs a target | the same binary runs on any AArch64 or x86-64 CPU, on its classical path |
| Answers | as returned by the target | checked in the program by calling the original function, where a check exists; otherwise the classical path |
| Binaries you cannot rebuild | — | `tools/qarm_patch.py` turns a brute-force search or minimum in a finished ELF or Mach-O into `QSEARCH` or `QMIN` |
| Specification | the CUDA-Q language specification (a C++ and Python API) | `docs/qarm_isa.md`: a binary ISA (packet, register ABI, tables, guarantees), a conformance program, profiles |
| Runtimes | NVIDIA's simulators and the hardware back ends of its targets | any program that executes packets: `qarm_exec.py` (Unicorn), a QEMU plugin, libqarm (native C); in future, a CPU extension or a hypervisor |
| Asynchrony | `sample_async`, `observe_async`, `run_async`, `get_state_async` | `QSUBMIT`, `QPOLL`, `QWAIT` on any instruction; QPU jobs stay queued while the program runs |
| Simulation scale | GPU state vectors and tensor networks, multi-GPU and multi-node | a CPU state vector on all cores (OpenMP), with UCC excitations and Hamiltonian groups fused into single passes: up to 24 qubits for VQE (an 18-qubit LiH energy and gradient in 0.6 s on 2 cores), and 2^bits amplitudes for oracle searches (the oracle itself is evaluated classically) |
| Hardware | many vendors through targets (IonQ, IQM, OQC, Quantinuum, …) | IBM Quantum (REST, from C or from Python) |
| Algorithms as library calls | VQE, optimizers, gradients, dynamics (CUDA-Q libraries) | Grover, Dürr–Høyer, counting, amplitude estimation, period finding, Simon, Bernstein–Vazirani, Brassard–Høyer–Tapp, VQE with QGRAD, QAOA, Trotter evolution |

## Where Q-ARM is ahead

1. **The program barely changes.** With the QArmAuto compiler pass (docs/qarm_auto.md), a plain C search
   or minimum loop becomes QSEARCH or QMIN, with one mark on the function and no quantum code. Without the
   pass, the change is one library call (`qarm_search`, `qarm_min`). No one writes the oracle: it comes
   from the same machine code that the CPU runs, and it is checked against that code.
2. **One binary for every machine.** The packets are no-ops on a plain CPU. A program built today runs
   unchanged on a laptop, under an emulator with a simulator, and on a QPU-backed runtime.
3. **Answers are checked by the program's own code.** What a check establishes depends on the
   instruction (docs/qarm_v2.md, "What the checks establish"):
   - **Fully verified:** a search answer (f(x) = 1) and a collision (x ≠ y, f(x) = f(y)). A wrong one
     cannot reach the caller.
   - **Cost verified, optimality probabilistic:** a minimum. The library confirms that the returned x has
     the reported cost. That no x costs less holds only with the probability of Dürr–Høyer.
   - **Probed on four inputs:** a period, a hidden shift and a hidden string. A probe rejects most wrong
     answers but proves nothing about the other inputs.
   - **Search exhaustion:** a search that finds nothing reports "none found within the search budget". A
     solution may still exist.
4. **An open binary standard.** Anyone can implement a runtime, and the conformance program says
   whether it is right. That runtime could be an emulator, a hypervisor, an OS service or a future CPU
   with a quantum coprocessor.
5. **Existing software.** Binary rewriting reaches code whose sources are gone.

## Where CUDA-Q is ahead

1. **Scale and speed of simulation on GPUs.** GPUs, multiple nodes, tensor networks. Q-ARM's simulators
   are CPU only. On a CPU it is the other way round (see "Measured on a CPU" below).
2. **Hardware reach.** Many vendors. Q-ARM speaks to IBM only.
3. **Hand-written kernels.** For algorithms that have no classical function to start from (error
   correction, dynamics, custom ansätze), the kernel language is the natural form. Q-ARM's `QCIRC` and
   `QDCIRC` (ISA 1.3: mid-circuit measurement, reset, gates conditioned on measured bits; 1.4: parities of
   measured bits inside the shot) take circuit tables that cover the same circuits, but a table is not a
   language: there are no loops or functions inside it, and its only classical arithmetic is the parity.
4. **Maturity.** CUDA-Q has a compiler (MLIR), optimizations, a community and libraries.

## What limits Q-ARM today, honestly

- **Oracle size.** Oracles built from machine code keep the CPU's register widths. A 12-bit key check
  takes 92 qubits; Code Breaker's predicate takes about 1,100. Searches therefore run on simulators,
  evaluated classically. Only small oracles fit today's devices, and even those are deep after routing.
- **The quantum speedups are asymptotic.** At the sizes that fit a simulator, a classical loop is
  faster. What the examples show is that the same binary is ready for hardware that does not exist yet.
- **AArch64 and x86-64** only, for oracles and packets. Oracle functions need `-O1` without vector
  instructions; on x86-64 the runtime is the QEMU plugin, since `qarm_exec.py` emulates AArch64.

## Measured on a CPU

`bench/` holds five workloads written in both: GHZ sampling, QAOA energies, a VQE energy and gradient,
Trotter evolution, and a repetition code with feed-forward. `python3 bench/run.py` builds, runs and
cross-checks them; every pair agrees (exact values to 1e-8). The full tables, with first-call and
whole-process times, are in [bench/results/results.md](../bench/results/results.md); the method is in
[bench/README.md](../bench/README.md).

The machine: a 2-core Xeon at 2.1 GHz, gcc 13, CUDA-Q 0.17.0 (Python) on its CPU target `qpp-cpu`.
Warm times (the second call in a process):

| workload | qubits | Q-ARM + libqarm | Q-ARM under QEMU | CUDA-Q | CUDA-Q slower by |
|---|---|---|---|---|---|
| GHZ, 1000 shots | 12 | 0.074 ms | 0.197 ms | 8.78 ms | 119× |
| GHZ, 1000 shots | 20 | 27.1 ms | 62.3 ms | 3.61 s | 133× |
| QAOA, 3 layers, 20 energies | 12 | 15.2 ms | 40.3 ms | 1.99 s | 131× |
| QAOA, 3 layers, 20 energies | 16 | 264 ms | 645 ms | 44.7 s | 169× |
| VQE energy and gradient (5n parameters) | 12 | 2.03 ms | 4.22 ms | 6.41 s | 3,160× |
| VQE energy and gradient (5n parameters) | 16 | 24.6 ms | 88.5 ms | 234 s | 9,500× |
| Trotter, order 2, 50 steps | 16 | 193 ms | 647 ms | 53.4 s | 277× |
| Trotter, order 2, 50 steps | 20 | 4.76 s | 10.1 s | over 15 min | — |
| repetition code, 16 rounds, 2000 shots | 5 | 96 ms | 188 ms | 3.63 s | 38× |

What the numbers say, and what they do not:

- **Same circuits, same answers: 120 to 280 times faster from 12 qubits up.** For GHZ, QAOA, Trotter and
  the dynamic circuit both sides simulate the same gates. Across all sizes the range is 27× (GHZ, 8
  qubits) to 460× (one round of the repetition code, where CUDA-Q's per-call cost dominates). At 12
  qubits and more the gap grows with the qubit count, so it is the simulation itself, not Python: one CUDA-Q `observe` takes 0.12 ms at 2 qubits and 9.8 s at 20, against
  0.006 ms and 55 ms for libqarm's `QEXPECT`, and it does not depend on the number of Hamiltonian terms.
  Both use both cores. We did not profile `qpp-cpu` further.
- **The gradient gap is mostly the algorithm.** `QGRAD` on a simulator uses adjoint differentiation:
  one forward and one backward pass for all parameters. The CUDA-Q program uses the parameter-shift
  rule, 2·5n + 1 `observe` calls (161 at 16 qubits), as its gradient helpers do. On hardware both need
  shifted circuits, so the 3,000–9,500× is a simulator advantage only; per circuit the gap is the
  120–280× above.
- **Small programs pay CUDA-Q's fixed costs.** Starting Python and importing CUDA-Q takes about 0.6 s,
  and a kernel's first call compiles it (70–300 ms). A Q-ARM program starts in about 2 ms natively and
  35 ms under QEMU.
- **QEMU costs 2–3×** over the native runtime on the same source, for an unmodified AArch64 binary.
- **Code size is a draw.** 18–43 lines per workload; CUDA-Q is shorter for GHZ and QAOA, Q-ARM for
  Trotter. Q-ARM's advantage is not brevity but that the same binary runs with or without a runtime.

What this does not show: CUDA-Q on a GPU (`nvidia`, `nvidia-mgpu`, `tensornet`), where it is built to be
fast and where no CPU simulator competes at 30 qubits and more; `nvq++`-compiled C++ kernels, which remove
Python's per-call cost but use the same `qpp-cpu`; CUDA-Q's `stim` target, which samples Clifford
circuits such as GHZ far beyond any state vector; and any QPU. On a laptop or a CI runner without a GPU,
Q-ARM's runtime is the faster simulator for these workloads by two orders of magnitude.

## Where they meet

The two are complementary rather than exclusive, and they already work together. With
`qarm_exec.py --backend cudaq` (`--cudaq-target nvidia` for a GPU), CUDA-Q is the coprocessor of a Q-ARM
binary:
- `QVLOAD` builds a CUDA-Q kernel from the ansatz table, with Pauli rotations as `exp_pauli`, and a spin
  operator from the Hamiltonian;
- `QEXPECT` and `QEXPECTN` are `observe`;
- `QVSAMPLE`, `QCIRC` and `QRAND` are `sample`.

`h2_vqe.c`, `maxcut_qaoa.c`, `spin_chain.c` and `ghz.c` run on it unchanged and give the exact
simulator's answers. The oracle instructions stay on Q-ARM's own simulation, because their circuits are
far too wide for a state vector.

That puts CUDA-Q's simulators and targets behind Q-ARM's binaries and fallbacks.
