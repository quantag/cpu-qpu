# cpu-qpu documentation

cpu-qpu connects ordinary compiled programs to quantum computers. It has two halves:

1. **A quantum CPU.** Ordinary AArch64, RISC-V or x86-64 machine code runs on a stored-program (von Neumann)
   processor built entirely from reversible quantum gates. The binary is not compiled into the circuit: its
   instruction words are loaded as the initial state of the program-memory qubits, and one fixed circuit
   fetches, decodes and executes them. Every run is checked against a CPU emulator.
2. **Q-ARM.** Quantum instructions inside an ordinary ARM64 or x86-64 binary, with a classical fallback. On a
   plain CPU every quantum instruction is skipped and the program computes its answer classically. Under a
   Q-ARM runtime the same bytes run their quantum instructions on a simulator or a quantum computer. The
   operands are the program's own C functions and tables: an oracle is built from the function's machine
   code.

Both are by Quantag IT Solutions GmbH, under the Apache License 2.0
([github.com/quantag/cpu-qpu](https://github.com/quantag/cpu-qpu)). The current release is **v1.4.1**, with
the **Q-ARM ISA 1.4**.

```
$ python3 cpu_qpu.py hello.o                 # the quantum CPU: an ARM64 binary on a circuit of gates
Hello from the QPU!
84 = 2 2 3 7

$ ./codebreaker_search                       # Q-ARM: the same binary on a plain arm64 CPU ...
searching classically on this CPU
the secret code: BYRG
$ qarm-run ./codebreaker_search              # ... and under a Q-ARM runtime: Grover's search
[qarm: QSEARCH consistent, 8 bits: Grover's search with a 1066-qubit, 4349-gate oracle from consistent's machine code ...]
the secret code: BYRG
```

## What you can do

| Goal | Tool | Page |
| --- | --- | --- |
| Run a whole C program's binary on a quantum CPU (AArch64, RISC-V, x86-64, macOS executables) | `cpu_qpu.py` | [Running binaries](quantum-cpu/running-binaries.md) |
| Understand the circuit: fetch, decode, ALU, memory, the W-bit model | | [The machine](quantum-cpu/machine.md) |
| Use a compiled C function as the oracle of Grover's search or Shor's algorithm | `grover.py`, `shor.py` | [Grover and Shor](quantum-cpu/grover-shor.md) |
| Run single marked functions of a program on the quantum CPU, or as their own small circuit | `__qcpu__`, `qcpucc` | [`__qcpu__` and qcpucc](quantum-cpu/qcpucc.md) |
| Export those circuits as OpenQASM 3 and CUDA-Q kernels; Grover's search from C | `--qcpu-export`, `qcpu_search()` | [Oracles for quantum programs](quantum-cpu/export-and-search.md) |
| Run an exported oracle on an IBM quantum computer | `qcpu_run.py` | [On a real quantum computer](quantum-cpu/qcpu-run.md) |
| Call quantum-CPU functions from a host program, like a DLL | `qpu_dll.py` | [QPU libraries](quantum-cpu/dll.md) |
| Put quantum instructions into an ARM64 or x86-64 program, with a classical fallback | `include/qarm.h` | [Q-ARM overview](qarm/overview.md) |
| Search, minimum, counting, mean, period, hidden shift and string, collisions, from C functions | `qarm_search`, `qarm_min`, ... | [Oracle instructions](qarm/oracles.md) |
| Any circuit, random bytes, the device's capabilities | `qarm_run`, `qarm_rand`, `qarm_caps` | [Circuits](qarm/circuits.md) |
| Mid-circuit measurement, reset, feed-forward, parities | `qarm_drun` | [Dynamic circuits](qarm/dynamic-circuits.md) |
| VQE, QAOA, gradients, molecules, optimizers | `qarm_expect_n`, `qarm_grad`, `qarm_vsample` | [VQE and QAOA](qarm/vqe.md) |
| Hamiltonian and Lindblad time evolution with a proven error bound | `qarm_evolve`, `qarm_evolve_open` | [Time evolution](qarm/evolution.md) |
| Keep working while a QPU job is queued | `qarm_expect_n_async`, `QSUBMIT` | [Asynchronous execution](qarm/async.md) |
| Quantum speedups for loops already written, without quantum code | `qarm-cc --auto` | [QArmAuto](qarm/auto.md) |
| Quantum search in a binary built without Q-ARM | `tools/qarm_patch.py` | [Patching binaries](qarm/patch.md) |
| Run Q-ARM programs | `qarm-run`, `qarm_exec.py`, QEMU plugin, libqarm | [Runtimes](runtimes/overview.md) |
| Send the work to IBM Quantum, a QDMI device, CUDA-Q | | [Backends](runtimes/backends.md) |
| Implement your own runtime from the specification | | [The ISA](reference/isa.md), [Writing a runtime](runtimes/writing-a-runtime.md) |

## Documentation map

**Start here**
- [Getting started](getting-started.md): install, then run both halves in ten minutes.
- [Concepts](concepts.md): the ideas behind the project, and the terms used everywhere.

**Part 1: the quantum CPU**
- [Running binaries](quantum-cpu/running-binaries.md): `cpu_qpu.py`, its options, reports, architectures,
  compiling, macOS executables, `printf`.
- [The machine](quantum-cpu/machine.md): one machine cycle, memory selection, the W-bit model, implemented
  instructions, resources.
- [Grover and Shor](quantum-cpu/grover-shor.md): compiled C as the oracle.
- [`__qcpu__` and qcpucc](quantum-cpu/qcpucc.md): marked functions, two modes, widths, exactness, statuses,
  settings.
- [Oracles for quantum programs](quantum-cpu/export-and-search.md): `--qcpu-export`, `qcpu_search()`.
- [On a real quantum computer](quantum-cpu/qcpu-run.md): `qcpu_run.py`.
- [QPU libraries](quantum-cpu/dll.md): `qpu_dll.py`.

**Part 2: Q-ARM**
- [Overview](qarm/overview.md): packets, the status register, profiles, three builds of one source.
- [Oracle instructions](qarm/oracles.md), [Circuits](qarm/circuits.md),
  [Dynamic circuits](qarm/dynamic-circuits.md), [VQE and QAOA](qarm/vqe.md),
  [Time evolution](qarm/evolution.md), [Asynchronous execution](qarm/async.md).
- [QArmAuto](qarm/auto.md) and [Patching binaries](qarm/patch.md).
- [x86-64](qarm/x86-64.md).
- [Q-ARM v1: gate packets](qarm/v1.md).

**Part 3: runtimes and backends**
- [Runtimes](runtimes/overview.md): which runtime to use.
- [`qarm-run` and `qarm-cc`](runtimes/qarm-run.md): the installed tools.
- [`qarm_exec.py`](runtimes/qarm-exec.md), [the QEMU plugin](runtimes/qemu.md),
  [libqarm](runtimes/libqarm.md).
- [Backends](runtimes/backends.md): exact, simulator, IBM Quantum, QDMI, CUDA-Q.
- [The device compiler](runtimes/transpiler.md): placement, routing and resynthesis in C.
- [Writing a runtime](runtimes/writing-a-runtime.md).

**Reference**
- [The Q-ARM ISA 1.4](reference/isa.md): every instruction, operand table, status and feature bit.
- [The C API](reference/c-api.md): `qarm.h`, `qarm_opt.h`, `qarm_sv.h`, `qcpu.h`.
- [Command-line tools](reference/cli.md): every tool and its options.
- [Configuration](reference/configuration.md): `config.json` and the environment variables.
- [Examples](reference/examples.md): every example program.
- [Testing](reference/testing.md): the test suites and CI.
- [Benchmarks and studies](reference/benchmarks.md): Q-ARM against CUDA-Q, the oracle study.
- [Status and limits](reference/status.md): what is verified, what is not, prior work.
- [Releases](reference/releases.md) and [Glossary](reference/glossary.md).

## Honest status in one paragraph

Everything runs in simulation, verified as described on each page. The quantum CPU's circuits are far larger
than any quantum computer (`hello.c` needs about 525,000 qubits); its value is a verified bridge from ordinary
binaries to quantum circuits, not speed. Q-ARM's quantum instructions are simulated too, or sent to IBM devices
and their noise models; the quantum speedups they name are asymptotic, and at the sizes that fit a simulator a
classical loop is faster. What the project shows is a way for quantum computing to enter ordinary software:
one binary, a quantum path where a coprocessor exists, a classical path elsewhere, and answers checked against
the program's own code. See [Status and limits](reference/status.md).
