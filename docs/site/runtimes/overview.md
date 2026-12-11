# Runtimes: where QISA instructions run

A QISA program is an ordinary binary. What happens at its packets depends on what runs it. On a plain CPU every
packet is skipped and the program's classical paths run. A **runtime** stops at each packet, does the instruction's
work on a quantum backend, and lets the program continue.

## The runtimes

| Runtime | What it is | Runs | Profiles | Page |
| --- | --- | --- | --- | --- |
| a plain CPU | no runtime | any build, natively | none: every packet is skipped | |
| `qarm-run` | one command over the QEMU plugin, with fallbacks | AArch64 and x86-64 Linux ELF; on macOS, AArch64 via `qarm_exec.py` | all (Oracle needs qoracle) | [qarm-run and qarm-cc](qarm-run.md) |
| QEMU plugin, `runtime/qemu` | `libqarm-qemu.so` for `qemu-aarch64` / `qemu-x86_64` 10.1+ | the ordinary build, with Linux's real C library | all | [QEMU plugin](qemu.md) |
| `qarm_exec.py` | a Python runtime on Unicorn | AArch64 Mach-O and ELF | all | [qarm_exec.py](qarm-exec.md) |
| libqarm, native | a C library linked in with `-DQARM_RUNTIME` | any CPU, natively, at full speed | all but a native `QSEARCH` | [libqarm](libqarm.md) |
| `runtime/minimal` | a 200-line QEMU plugin | AArch64 and x86-64 Linux | Core, Circuit | [Writing a runtime](writing-a-runtime.md) |

## Three builds of one source

`include/qarm.h` compiles the same source three ways:

| Build | The quantum calls | Where |
| --- | --- | --- |
| plain, any compiler | the classical paths: exact state vector, classical loops, all in the header | any CPU |
| AArch64 or x86-64, GCC or clang | QISA packets: classical on a CPU, quantum under a runtime | ARM or x86-64, natively or emulated |
| `-DQARM_RUNTIME` + libqarm | direct calls into libqarm | any CPU, native |

## Backends

Each runtime sends the work to a backend ([Backends](backends.md)):

| Backend | What | Available in |
| --- | --- | --- |
| `exact` | an exact state vector, standard error 0 (the default everywhere) | all runtimes |
| `simulator` | the same state vector, with shots sampled | libqarm, QEMU plugin, `qarm-run`, `qarm_exec.py` |
| `aer` | Qiskit Aer | `qarm_exec.py` |
| `preview` | the noise model of an IBM device, no account | `qarm_exec.py` |
| `ibm` | IBM Quantum hardware | libqarm (REST, in C) and `qarm_exec.py` (Qiskit) |
| `qdmi` | any device behind QDMI (Munich Quantum Software Stack) | libqarm |
| `qrmi` | a QPU that an HPC centre schedules with QRMI and Slurm | libqarm |
| `cudaq` | NVIDIA CUDA-Q | `qarm_exec.py` |

No run spends QPU time unless asked: a config file is read only when given (`-c`, `--qpu`, `config=`,
`QARM_CONFIG`).

## Which one to use

- **To try a program:** `qarm-run ./program` (or the container image).
- **For a real C library, speed, or x86-64:** the QEMU plugin (what `qarm-run` uses on Linux).
- **On a Mac without Linux, or with Qiskit's backends (`aer`, `preview`, `cudaq`):** `qarm_exec.py`.
- **For production speed, any OS, no emulation:** a libqarm build.
- **To build your own runtime:** start from `runtime/minimal` and the [conformance program](writing-a-runtime.md).

## What every runtime guarantees

- A packet it does not implement leaves `W0 = 0`, so the program takes its classical path.
- A table it cannot accept is refused with `W0 = 2`; the program goes on.
- An oracle it cannot build exactly is declined (`W0 = 0`), never approximated.
- It changes no register outside the instruction's outputs and no memory outside its output buffers.

The conformance program checks these on every runtime ([Testing](../reference/testing.md)).
