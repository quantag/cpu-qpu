# QNative: ordinary software on quantum computers

<div class="hero">
<p class="lead">QNative is a platform that brings quantum computing into the software people already write: C and C++
programs, compiled with clang or gcc, for AArch64 and x86-64. The program stays one ordinary binary. Where a quantum
runtime is present, its quantum instructions run on a simulator or a quantum computer; on every other CPU it computes
the same answers classically.</p>
<p class="cta"><a class="btn" href="getting-started.md">Get started</a>
<a class="btn alt" href="playground.md">Try it in your browser</a>
<a class="btn alt" href="https://github.com/quantag/cpu-qpu">GitHub</a>
<span class="ver">Release v1.4.1 · QISA 1.4 · Apache-2.0 · Quantag IT Solutions GmbH</span></p>
</div>

![The QNative platform: your software, the toolchain, one binary, the runtimes and the quantum backends](../images/platform.svg)

## The idea

Quantum computers are reached today through separate quantum programs: a circuit, a kernel or a quantum language,
written by specialists and wired to the rest of the software by hand. QNative starts from the other end, from code
that already exists:

- **The quantum part comes from the program itself.** An oracle for Grover's search, for minimum finding or for period
  finding is built from the machine code of an ordinary C function, and verified against it on every input. A
  Hamiltonian, an ansatz or a circuit is a C table in the program's memory. Nobody writes the circuit by hand.
- **One binary for every machine.** A quantum instruction is a short packet that an ordinary CPU jumps over. The same
  file runs on a laptop, in CI, under an emulator with a simulator, and on a runtime backed by a QPU.
- **Answers are checked by the program's own code.** A search answer is confirmed by calling the original function;
  when a check fails, or no quantum runtime is there, the classical path answers.
- **An open, vendor-neutral standard.** QISA, the QNative instruction set, is a published specification with a conformance
  program. Anyone can write a runtime for it: an emulator, an HPC service, a hypervisor, or a future CPU with a quantum
  coprocessor.

## What the platform consists of

<div class="cards">
<a class="card" href="qarm/overview.md"><b>QISA, the instruction set</b><span>25 quantum instructions in nine profiles: search, optimization, counting, period finding, circuits, dynamic circuits, VQE, time evolution, asynchronous jobs. ISA 1.4.</span></a>
<a class="card" href="quantum-cpu/running-binaries.md"><b>Quantum CPU</b><span>A complete von Neumann processor made of reversible gates. Runs compiled AArch64, RISC-V and x86-64 binaries in superposition, checked against a CPU.</span></a>
<a class="card" href="quantum-cpu/qcpucc.md"><b>qcpucc and qoracle</b><span>Mark C functions <code>__qcpu__</code>; the compiler turns them into circuits and exports OpenQASM 3 and CUDA-Q kernels.</span></a>
<a class="card" href="qarm/auto.md"><b>QArmAuto</b><span>An LLVM pass: search, minimum, count and sum loops in plain C become quantum instructions, with no quantum code.</span></a>
<a class="card" href="qarm/patch.md"><b>Binary patching</b><span>Adds quantum search to binaries that were built without the platform, ELF and Mach-O, without the source.</span></a>
<a class="card" href="runtimes/overview.md"><b>Runtimes</b><span><code>qarm-run</code> and the QEMU plugin, <code>qarm_exec.py</code>, the native C runtime libqarm, a 200-line reference runtime.</span></a>
<a class="card" href="quantum-in-excel.md"><b>Quantum in Excel</b><span>Learn quantum computing in a spreadsheet: nine lessons, from one qubit to entanglement, Grover's search, a molecule's energy and QAOA, each a few formulas.</span></a>
<a class="card" href="functions/overview.md"><b>QNative functions</b><span>The same quantum functions in Excel, PostgreSQL and JavaScript, with the same names, arguments and results: one core, and an adapter for each platform.</span></a>
<a class="card" href="runtimes/backends.md"><b>Backends</b><span>Exact and sampled simulators, Qiskit Aer with IBM noise models, IBM Quantum hardware, any QDMI device, NVIDIA CUDA-Q.</span></a>
<a class="card" href="runtimes/transpiler.md"><b>Device compiler in C</b><span>Placement, routing and two-qubit resynthesis for real devices, on par with Qiskit's highest level on most circuits.</span></a>
</div>

## How it works

**1. Write ordinary C.** Call a quantum instruction where it helps, or just mark a loop:

```c
#include "qarm.h"

static int consistent(int code) { /* ordinary C: does this code fit every clue? */ }

int main(void)
{
    int code;
    if (qarm_search(consistent, 8, &code))           /* Grover's search where a QPU exists */
        printf("the secret code: %s\n", colours(code));
}
```

**2. Build it once,** with the usual compilers: `qarm-cc game.c -o game`.

**3. Run it anywhere.**

```
$ ./game                     # an ordinary CPU: the classical search
searching classically on this CPU
the secret code: BYRG
$ qarm-run ./game            # a quantum runtime: Grover's search, the oracle built from consistent()
[qarm: QSEARCH consistent, 8 bits: a 1066-qubit, 4349-gate oracle from the machine code ...]
the secret code: BYRG
$ qarm-run -b ibm -c config.json ./game   # the same binary, sent to IBM Quantum
```

## What you can do with it

| Workload | How | Page |
| --- | --- | --- |
| Search, minimum, counting, averages, period finding, hidden shifts, collisions over C functions | `qarm_search`, `qarm_min`, `qarm_count`, `qarm_mean`, `qarm_period` ... | [Oracle instructions](qarm/oracles.md) |
| Chemistry and optimization: VQE, QAOA, gradients, molecules from PySCF | `qarm_expect_n`, `qarm_grad`, `qarm_vsample` | [VQE and QAOA](qarm/vqe.md) |
| Hamiltonian and open-system dynamics with a proven error bound | `qarm_evolve`, `qarm_evolve_open` | [Time evolution](qarm/evolution.md) |
| Any circuit, mid-circuit measurement, feed-forward, quantum random numbers | `qarm_run`, `qarm_drun`, `qarm_rand` | [Circuits](qarm/circuits.md), [Dynamic circuits](qarm/dynamic-circuits.md) |
| Keep the CPU working while a QPU job is queued | `qarm_expect_n_async`, `QSUBMIT` | [Asynchronous execution](qarm/async.md) |
| Quantum speedups for loops already written, or for binaries without source | `qarm-cc --auto`, `qarm_patch.py` | [QArmAuto](qarm/auto.md), [Patching](qarm/patch.md) |
| Run whole compiled programs on a quantum processor; estimate resources | `cpu_qpu.py` | [Quantum CPU](quantum-cpu/running-binaries.md) |
| Turn C functions into oracles for Grover and Shor, OpenQASM 3 and CUDA-Q | `grover.py`, `shor.py`, `qcpucc --qcpu-export` | [Grover and Shor](quantum-cpu/grover-shor.md), [Export](quantum-cpu/export-and-search.md) |
| Ship quantum functions as a library that ordinary programs call | `qpu_dll.py` | [QPU libraries](quantum-cpu/dll.md) |
| Implement QISA in your own emulator, service or hardware | the specification and conformance program | [ISA](reference/isa.md), [Writing a runtime](runtimes/writing-a-runtime.md) |

## Who it is for

- **Software teams with existing C/C++ code** who want quantum algorithms where they pay off, without rewriting the
  program or maintaining a second, quantum code base.
- **Quantum algorithm developers** who want their algorithms usable from ordinary programs, with the classical
  fallback and checks built in.
- **HPC centres and platform providers** who integrate quantum devices: a runtime and the device's QDMI or IBM
  interface are all the platform needs.
- **Hardware and system vendors** who can implement the open QISA and prove conformance.
- **Researchers** in reversible computing, oracle synthesis and resource estimation, with a verified path from
  binaries to circuits.

## Platforms

| Area | Supported |
| --- | --- |
| Program architectures | AArch64 and x86-64 (QISA); AArch64, RISC-V RV64IM/RV32IM and x86-64 (quantum CPU) |
| Host systems | Linux (x86-64, ARM64), macOS on Apple Silicon, Windows; a container image for any OS |
| Compilers | clang and gcc; LLVM for QArmAuto |
| Quantum targets | exact and sampled simulators, Qiskit Aer and IBM noise models, IBM Quantum, QDMI devices, CUDA-Q |
| Install | a release tarball with QEMU bundled, or `docker run ghcr.io/quantag/qarm` ([Getting started](getting-started.md)) |

## Status

Every result in this documentation comes from simulation or a device's noise model; the IBM and QDMI backends are
implemented and tested against faithful local stand-ins. The quantum speedups the instructions name are asymptotic:
at the sizes that fit a simulator today, a classical loop is faster. What the platform delivers now is the path:
ordinary programs that are ready for quantum hardware, run correctly without it, and check what it returns. See
[Status and limits](reference/status.md).

## Documentation

- **Start:** [Getting started](getting-started.md) · [Concepts](concepts.md)
- **QISA:** [Overview](qarm/overview.md) · [Oracles](qarm/oracles.md) · [Circuits](qarm/circuits.md) ·
  [Dynamic circuits](qarm/dynamic-circuits.md) · [VQE and QAOA](qarm/vqe.md) · [Time evolution](qarm/evolution.md) ·
  [Async](qarm/async.md) · [QArmAuto](qarm/auto.md) · [Patching](qarm/patch.md) · [x86-64](qarm/x86-64.md) ·
  [v1](qarm/v1.md)
- **Quantum CPU:** [Running binaries](quantum-cpu/running-binaries.md) · [The machine](quantum-cpu/machine.md) ·
  [Grover and Shor](quantum-cpu/grover-shor.md) · [qcpucc](quantum-cpu/qcpucc.md) ·
  [Export and search](quantum-cpu/export-and-search.md) · [qcpu_run.py](quantum-cpu/qcpu-run.md) ·
  [QPU libraries](quantum-cpu/dll.md)
- **Functions:** [Overview](functions/overview.md) · [Circuits and Hamiltonians](functions/language.md) ·
  [QRAND](functions/qrand.md) · [QCOUNTS](functions/qcounts.md) · [QENERGY](functions/qenergy.md) ·
  [QVQE](functions/qvqe.md) · [QEVOLVE](functions/qevolve.md) · [QAOA](functions/qaoa.md) ·
  [QNATIVE](functions/qnative.md)
- **Runtimes:** [Overview](runtimes/overview.md) · [qarm-run](runtimes/qarm-run.md) ·
  [qarm_exec.py](runtimes/qarm-exec.md) · [QEMU](runtimes/qemu.md) · [libqarm](runtimes/libqarm.md) · [Excel add-in](runtimes/excel.md) · [PostgreSQL extension](runtimes/postgres.md) · [WebAssembly](runtimes/webassembly.md) · [Android](runtimes/android.md) · [iOS](runtimes/ios.md) ·
  [Backends](runtimes/backends.md) · [Device compiler](runtimes/transpiler.md) ·
  [Writing a runtime](runtimes/writing-a-runtime.md)
- **Reference:** [ISA 1.4](reference/isa.md) · [C API](reference/c-api.md) · [CLI](reference/cli.md) ·
  [Configuration](reference/configuration.md) · [Examples](reference/examples.md) · [Testing](reference/testing.md) ·
  [Benchmarks](reference/benchmarks.md) · [Status](reference/status.md) · [Releases](reference/releases.md) · [Prior work](reference/prior-work.md) ·
  [Glossary](reference/glossary.md)
