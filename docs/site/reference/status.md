# Status and limits

What works, what is simulated, and what is not claimed, as of release v1.4.1 (ISA 1.4).

## What is verified

| Area | Status |
| --- | --- |
| Quantum CPU: AArch64, RV64IM, RV32IM, x86-64 | the circuit reproduces the CPU's result exactly whenever every value fits the W-bit model; values that do not are detected and reported, never returned as exact |
| `__qcpu__` functions (qcpucc) | every call checked against the native body (E1) by default |
| Q-ARM ISA 1.4 | specification, header, conformance program; all nine profiles in `qarm_exec.py` and the QEMU plugin |
| Runtimes | `qarm_exec.py`, QEMU plugin (AArch64, x86-64), libqarm native, `runtime/minimal` |
| Backends | exact, simulator, Aer, IBM noise models, CUDA-Q; IBM and QDMI tested against local stand-ins |
| Platforms | Linux (x86-64, ARM64), macOS on Apple Silicon, Windows |

## What is simulated

- **Every result in the documentation comes from simulation or a noise model,** unless it says otherwise.
- The IBM backends are implemented and tested against a mock of IBM's API with Fez's real configuration and errors.
  The QDMI backend is tested against QDMI's example driver. Neither has been run on a production device here.
- Oracle searches under QEMU and `qarm_exec.py` are simulated on the 2^bits search register, with the oracle
  evaluated classically; that is why a 1,120-qubit oracle runs in under a second.

## Limits

**Quantum CPU.**

- The circuits are far larger than today's devices: the smallest real program needs 416 qubits and about 5,000
  Toffoli gates; `hello.c` needs about 525,000 qubits and 14 million Toffoli gates. Running on a QPU means a much
  smaller machine profile, or fault-tolerant hardware.
- Registers are W bits (8–16). `n / 10` compiled as a multiply by `0xCCCCCCCD` and a 35-bit shift does not fit, and
  is reported.
- x86-64 covers the integer instructions that clang and gcc emit for C without SSE. Byte and 16-bit memory operands,
  prefixes, ADC/SBB, rotates, string instructions, x87/SSE/AVX and system instructions are not implemented (reported
  before the run).
- There is no speed-up: a classical program on a QPU is a very expensive reversible computer. The value is a
  verified bridge from binaries to circuits: reversible oracles, resource estimation, and a test bed for quantum
  control flow.

**Q-ARM.**

- **Oracle size.** Oracles built from machine code keep the CPU's register widths: a 12-bit key check takes 92
  qubits, Code Breaker's predicate about 1,100. Only small oracles fit today's devices, and even those are deep after
  routing (`x == 3` is 12 Toffoli gates where one controlled-Z would do).
- **The speedups are asymptotic.** At the sizes that fit a simulator, a classical loop is faster. The examples show
  that the same binary is ready for hardware that does not exist yet.
- **Oracle functions** must be leaf functions at `-O1` without vector code.
- **A native libqarm build** has no `QSEARCH`: the oracle builder is Python. Under QEMU it works.
- **IBM from libqarm** handles circuits and VQE; oracle circuits (multi-controlled gates) go through
  `qarm_exec.py --qpu`.
- **`QLINDBLAD` on a QPU** is refused for now; it runs on the exact simulators.
- **`qarm_exec.py`** emulates AArch64 only, with a small C library; use QEMU for x86-64 or a fuller C library.
- **QEMU user mode** runs Linux programs on a Linux host; on a Mac, use a VM, the container image, `qarm_exec.py` or
  libqarm.
- **Hardware reach.** IBM Quantum and QDMI devices.

## In progress

- A QRMI backend for libqarm (IBM's Quantum Resource Management Interface, for HPC centres) is on the
  `qrmi-backend` branch and not yet merged.
- Smaller oracles for small functions; pebbling to trade Toffolis for qubits.
- Optimization across more than two qubits in libqarm's device compiler.

## Not claimed

- No quantum speed-up for any example at its size.
- No result from physical quantum hardware is reported in this documentation.
- Q-ARM is not an Arm architecture extension: packets are ordinary branches over data, and the name refers to the
  AArch64 packet form.
