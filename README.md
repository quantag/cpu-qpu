# QNative

**Hybrid quantum–classical programs in ordinary C and C++.**

QNative puts quantum operations inside ordinary AArch64 and x86-64 executables. A program is compiled once, with
clang or gcc. Under a QNative runtime its quantum operations run on a simulator or a quantum computer; on any other
CPU the same binary computes the answer classically. The quantum operations follow **QISA**, an open instruction set
with a specification and a conformance test suite. Oracles for Grover's search, minimum finding or period finding are
built from the machine code of ordinary C functions: there is no circuit to write.

The repository also contains a **quantum CPU**: a complete von Neumann processor made of reversible gates, which runs
compiled AArch64, RISC-V and x86-64 programs on a simulated quantum computer, checked instruction by instruction
against a real CPU.

**Documentation: [quantag.github.io/cpu-qpu](https://quantag.github.io/cpu-qpu/)** — concepts, every feature, the QISA reference, the C API and
the command-line tools. This README covers installing, building and running the examples.

![The QNative platform: your software, the toolchain, one binary, the runtimes and the quantum backends](docs/images/platform.svg)

## Contents

- [Install](#install)
- [Run the examples](#run-the-examples)
  - [1. QISA programs](#1-qisa-programs)
  - [2. QISA natively, and from other languages](#2-qisa-natively-and-from-other-languages)
  - [3. Quantum speedups without quantum code](#3-quantum-speedups-without-quantum-code)
  - [4. Whole programs on the quantum CPU](#4-whole-programs-on-the-quantum-cpu)
  - [5. Grover and Shor with C oracles](#5-grover-and-shor-with-c-oracles)
  - [6. C functions on the quantum CPU: `__qcpu__`](#6-c-functions-on-the-quantum-cpu-__qcpu__)
  - [7. A library whose functions run on the quantum CPU](#7-a-library-whose-functions-run-on-the-quantum-cpu)
- [Running on IBM Quantum](#running-on-ibm-quantum)
- [Tests](#tests)
- [Repository layout](#repository-layout)
- [License](#license)

## Install

### QISA tools from a release

Each [release](https://github.com/quantag/cpu-qpu/releases) has a tarball for Linux (x86-64, ARM64), a zip for
Windows (x86-64) and a container image. They contain `qarm-cc` (compile) and `qarm-run` (run), QEMU with the QNative
plugin on Linux, libqarm, the headers and the examples.

```bash
# Linux (Ubuntu 22.04+, Debian 12+; needs libglib2.0-0, libcurl4, libgomp1)
curl -fsSL https://github.com/quantag/cpu-qpu/releases/download/v1.4.1/qarm-v1.4.1-linux-$(uname -m).tar.gz | tar xz
export PATH=$PWD/qarm-v1.4.1-linux-$(uname -m)/bin:$PATH
qarm-run --info

# any OS with Docker: compilers, QEMU, clang with the QArmAuto pass and qoracle included
docker run --rm -v "$PWD:/work" ghcr.io/quantag/qarm qarm-cc hello.c -o hello
docker run --rm -v "$PWD:/work" ghcr.io/quantag/qarm qarm-run ./hello
```

The Windows zip and its use are described in [qarm-run and qarm-cc](https://quantag.github.io/cpu-qpu/runtimes/qarm-run.html).

### Everything, from source

You need Python 3.10+, git and clang (or gcc for AArch64).

```bash
git clone https://github.com/quantag/cpu-qpu.git && cd cpu-qpu
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

| System | Compilers |
| --- | --- |
| Ubuntu / Debian | `sudo apt install -y clang llvm gcc-aarch64-linux-gnu cmake` |
| macOS (Apple Silicon) | `xcode-select --install` (Apple clang builds arm64 natively); `brew install cmake` |
| Windows | `winget install -e --id LLVM.LLVM`, add `C:\Program Files\LLVM\bin` to `PATH`; activate the venv with `.venv\Scripts\Activate.ps1` |

`requirements.txt` installs Qiskit, Qiskit Aer, qiskit-ibm-runtime, Unicorn, LIEF, Capstone and qoracle. Optional:
PySCF for molecules, CUDA-Q for the `cudaq` backend. Everything runs natively on Linux, macOS and Windows, except
QEMU, which needs Linux (on Windows use WSL or the container image). Per-system details:
[Getting started](https://quantag.github.io/cpu-qpu/getting-started.html).

## Run the examples

### 1. QISA programs

The QISA examples are in `examples/qarm/`. Each one is ordinary C that includes `qarm.h`, and each runs three ways:
on a plain CPU, under `qarm-run` (QEMU with the plugin, Linux), or under `qarm_exec.py` (a Python runtime for arm64
programs on Linux and macOS).

```bash
qarm-cc examples/qarm/codebreaker_search.c -o codebreaker_search
qarm-run --cpu ./codebreaker_search      # a plain CPU: the classical search
qarm-run ./codebreaker_search            # the QISA runtime: Grover's search, the oracle built from the C function
```

Without the release tools, on an arm64 Mac or Linux machine:

```bash
clang -O1 -iquote include examples/qarm/codebreaker_search.c -o codebreaker_search -lm
./codebreaker_search                                # a plain CPU
python3 qarm_exec.py codebreaker_search             # the same file under the Python runtime

clang -O1 -iquote include examples/qarm/tiny_search.c -o tiny_search -lm
python3 qarm_exec.py --backend preview tiny_search  # small enough for a device: the noise model of IBM Fez
```

On an x86-64 Linux machine, cross-compile with `aarch64-linux-gnu-gcc` instead of `clang`, or build for x86-64 with
`qarm-cc --x86-64` and run under `qarm-run`.

| Example | What it does |
| --- | --- |
| `tiny_search.c` | `QSEARCH` for x = 3 in 2 bits: small enough for a real QPU |
| `codebreaker_search.c` | Code Breaker solved by Grover's search over a C predicate |
| `partition.c` | `QMIN`, `QCOUNT`: number partitioning as plain C |
| `shor.c` | `QPERIOD`: factoring 15 and 21 from a C `modexp` |
| `hidden.c` | `QSIMON`, `QBV`: the hidden shift and string of two C functions |
| `collision.c` | `QCOLLISION`: two messages with the same 10-bit hash |
| `pi.c` | `QAMPEST`: π by amplitude estimation |
| `ghz.c` | `QCIRC`, `QRAND`, `QCAPS`: circuits as C tables, quantum random bytes |
| `feedforward.c`, `ghz_dynamic.c` | `QDCIRC`: teleportation, error correction, constant-depth GHZ |
| `h2_vqe.c` | VQE: the ground-state energy of H₂, −1.137306 Ha |
| `molecule_vqe.c` | VQE with UCCSD: LiH to its exact active-space energy (`examples/qarm/lih.h`) |
| `maxcut_qaoa.c` | QAOA for MaxCut on an 8-vertex graph |
| `quench.c`, `decoherence.c`, `spin_chain.c` | time evolution with a proven error bound, closed and open systems |

Generate the tables for another molecule with `python3 tools/qarm_molecule.py --name lih --atom "Li 0 0 0; H 0 0
1.5949" --active 2,5 -o lih.h` (needs `pip install pyscf`). More in
[Examples](https://quantag.github.io/cpu-qpu/reference/examples.html).

### 2. QISA natively, and from other languages

libqarm is the QISA runtime as a C library. Linked into a program, it runs the same source natively on any CPU, with
no emulator and no Python:

```bash
cc -O2 -DQARM_RUNTIME -iquote include -iquote runtime/libqarm/qdmi examples/qarm/h2_vqe.c runtime/libqarm/*.c \
   -o h2_vqe -lcurl -lm -ldl
./h2_vqe
```

With CMake (`cmake -S runtime/libqarm -B build/libqarm && cmake --build build/libqarm`) it is also built as a shared
library, `libqarm.so`, `libqarm.dylib` or `qarm.dll`, with bindings for Python, C# and Rust:

```bash
QARM_LIB=build/libqarm/libqarm.so python3 -c "import sys; sys.path.insert(0, 'bindings/python'); import libqarm; \
  q = libqarm.Library(); print(q.counts(2, [('h', 0), ('cx', 0, 1)], shots=1000))"
dotnet run --project bindings/csharp
cd bindings/rust && QARM_LIB_DIR=../../build/libqarm cargo run --example demo
```

In JavaScript, libqarm compiled to WebAssembly runs in browsers and Node.js, with nothing to install:

```bash
node bindings/js/examples/demo.mjs     # a Bell pair and the H2 ground state in Node.js
```

Or try it in the browser on the [playground](https://quantag.github.io/cpu-qpu/playground.html). See
[libqarm](https://quantag.github.io/cpu-qpu/runtimes/libqarm.html) and [bindings/README.md](bindings/README.md).

On Android, libqarm is a native library for apps and games (`libqarm.so` for arm64-v8a, armeabi-v7a and x86_64),
built with the NDK: `python3 packaging/build_android.py`. See
[Android](https://quantag.github.io/cpu-qpu/runtimes/android.html).

On iOS, it is `QNative.xcframework`, a static library for the device and the simulator with a module map for Swift,
built with Xcode: `python3 packaging/build_ios.py`. See [iOS](https://quantag.github.io/cpu-qpu/runtimes/ios.html).

In Excel (64-bit, Windows), the add-in `qnative.xll` puts the same runtime in worksheet cells: `=QRAND()`,
`=QCOUNTS("h 0; cx 0 1", 1000)`, `=QVQE(...)`, also on IBM Quantum hardware from a cell:
`=QCOUNTS("h 0; cx 0 1", 1000, "ibm")`. [Download it](https://github.com/quantag/cpu-qpu/releases/latest/download/qnative-excel.zip) (`qnative-excel.zip`, from the latest release); it comes with a demo workbook. See
[Excel add-in](https://quantag.github.io/cpu-qpu/runtimes/excel.html). In Excel on the web and on Mac, an Office
add-in has the same functions in the browser, with the same formulas (`=QCOUNTS("h 0; cx 0 1", 1000)`), on this computer's simulator
(`bindings/excel-web`; see [Excel on the web and on Mac](https://quantag.github.io/cpu-qpu/runtimes/excel.html#excel-on-the-web-and-on-mac)).

In PostgreSQL, the extension `qnative` has the same functions in SQL: `SELECT * FROM qcounts('h 0; cx 0 1', 1000)`,
`SELECT * FROM qvqe(...)`. There are ready-made packages for PostgreSQL 15 to 19 on Linux and Windows; see
[PostgreSQL extension](https://quantag.github.io/cpu-qpu/runtimes/postgres.html) for the downloads,
[Quantum in SQL](https://quantag.github.io/cpu-qpu/postgres/) for an introduction, and `examples/postgres` for SQL
to learn from: Grover's search over a table, Shor, QAOA from tables, molecules, finance.

### 3. Quantum speedups without quantum code

**QArmAuto** finds search, minimum, count and sum loops in plain C and turns them into QISA instructions. Mark the
function with `QARM_AUTO` (or `QARM_ESTIMATE` for counts and sums) and compile with clang:

```bash
qarm-cc --auto --remarks examples/qarm/auto.c -o auto
qarm-run ./auto
```

**`tools/qarm_patch.py`** does the same for a binary that was built without QNative:

```bash
aarch64-linux-gnu-gcc -O1 examples/qarm/legacy_search.c -o legacy_search
python3 tools/qarm_patch.py legacy_search --scan                 # finds the loops
python3 tools/qarm_patch.py legacy_search --auto -o legacy_search.qarm
qarm-run ./legacy_search.qarm
```

On a plain CPU both binaries behave exactly as before. See [QArmAuto](https://quantag.github.io/cpu-qpu/qarm/auto.html)
and [Patching](https://quantag.github.io/cpu-qpu/qarm/patch.html).

### 4. Whole programs on the quantum CPU

`cpu_qpu.py` runs a compiled program on the quantum CPU and compares it with a real CPU. `examples/hello.c` prints a
greeting and the prime factors of 84:

```bash
clang --target=aarch64-linux-gnu -O1 -fno-stack-protector -Iinclude -c examples/hello.c -o hello.o
python3 cpu_qpu.py hello.o -v
```

```
Hello from the QPU!
84 = 2 2 3 7
------------------------------------------------------------
MATCH: the QPU produced the same result as the CPU
return value X0: CPU = 0, QPU = 0
program output: CPU and QPU identical
lockstep: identical to the CPU after every one of 228 cycles
quantum machine: 525162 qubits, 28273824 gates (13643064 Toffoli), 228 steps, W = 12
report: hello.main.report.md
```

```bash
python3 cpu_qpu.py examples/hello.c --arch riscv64              # compiles for RV64IM and runs (also riscv32)
python3 cpu_qpu.py examples/hello.c --arch x86_64               # x86-64
python3 cpu_qpu.py examples/algorithms.c                        # gcd, Fibonacci, primes, square roots, ...
python3 cpu_qpu.py examples/factor.c --entry factorize --args 84 '&0'   # one function, a pointer argument
```

See [Running binaries](https://quantag.github.io/cpu-qpu/quantum-cpu/running-binaries.html) and
[The machine](https://quantag.github.io/cpu-qpu/quantum-cpu/machine.html).

### 5. Grover and Shor with C oracles

The oracle is the C function itself, compiled and run on the quantum CPU in superposition:

```bash
python3 grover.py examples/grover_divisor.c --entry divides91 --bits 4 --iterations 0,1,2,3
python3 shor.py --N 15 --a 7
python3 shor.py examples/shor_modexp.c --entry modexp --N 35 --a 2
```

See [Grover and Shor](https://quantag.github.io/cpu-qpu/quantum-cpu/grover-shor.html).

### 6. C functions on the quantum CPU: `__qcpu__`

Mark a function `__qcpu__` and build with `qcpucc`: the rest of the program runs on the CPU, and every call of that
function runs on the quantum CPU, or as a circuit of its own (`--qcpu-mode qoracle`).

```bash
python3 qcpucc.py examples/codebreaker/codebreaker.c -o codebreaker && ./codebreaker
python3 qcpucc.py --qcpu-mode qoracle examples/codebreaker/codebreaker.c -o codebreaker && ./codebreaker
python3 qcpucc.py --qcpu-mode qoracle examples/codebreaker/solver.c -o solver && ./solver   # qcpu_search(): Grover from C
```

`--qcpu-export DIR` writes the circuits as OpenQASM 3 and CUDA-Q kernels, and `qcpu_run.py` runs Bernstein–Vazirani
or Grover's search around them. `examples/small_oracles.c` has two functions small enough for today's devices:

```bash
python3 qcpucc.py --qcpu-mode qoracle --qcpu-export oracle examples/small_oracles.c -o small_oracles
python3 qcpu_run.py bv oracle/hidden_phase.qasm --expect 0xB5 --backend preview     # 0xB5 in about 90% of shots
python3 qcpu_run.py grover oracle/is_three_phase.qasm --expect 3 --backend preview  # 3 in about 74% of shots
```

With CMake: `add_qcpu_executable` (see `examples/codebreaker/CMakeLists.txt`). See
[qcpucc](https://quantag.github.io/cpu-qpu/quantum-cpu/qcpucc.html).

### 7. A library whose functions run on the quantum CPU

`qpu_dll.py` builds a shared library (`.so`, `.dll`) from C: an ordinary program calls its functions, which run on
the quantum CPU.

```bash
cd examples/dll && make run          # Windows: .\build.ps1
```

See [QPU libraries](https://quantag.github.io/cpu-qpu/quantum-cpu/dll.html).

## Running on IBM Quantum

Copy `config.example.json` to `config.json` and add your IBM Quantum API key and instance. `config.json` is ignored
by git: never commit it.

```json
{ "backend": "ibm", "shots": 1024,
  "options": { "ibm_token": "your API key", "instance": "your instance", "device": "ibm_fez" } }
```

```bash
qarm-run -b ibm -c config.json ./h2_vqe             # a QISA program, from the release tools
python3 qarm_exec.py --qpu tiny_search              # the same with the Python runtime
QARM_CONFIG=config.json ./h2_vqe                    # a native libqarm build
python3 qcpu_run.py bv oracle/hidden_phase.qasm --expect 0xB5 --backend ibm
```

Without an account, `--backend preview` uses the noise model of an IBM device. QDMI devices, QRMI resources and CUDA-Q are
configured the same way: see [Configuration](https://quantag.github.io/cpu-qpu/reference/configuration.html).

## Tests

```bash
python3 -m tests.test_c_programs clang          # the quantum CPU on C programs (also: gcc, riscv64, x86_64)
python3 -m tests.test_qcpucc                    # __qcpu__ programs
python3 -m tests.test_qarm_exec                 # QISA programs on a CPU and under qarm_exec.py
python3 -m tests.test_libqarm                   # libqarm: exact, simulator, IBM against a local mock
python3 tools/test_report.py                    # everything, written to docs/test_results.md (about an hour)
```

The full list, and the conformance program for QISA runtimes, are in
[Testing](https://quantag.github.io/cpu-qpu/reference/testing.html).

## Repository layout

| Path | Contents |
| --- | --- |
| `include/` | `qarm.h` (QISA from C), `qarm_isa.h` (the specification's constants and tables), `qarm_sv.h`, `qarm_opt.h`, `qarm_auto.h`, `qarm_lib.h`, and the small `stdio.h` of the quantum CPU |
| `examples/`, `examples/qarm/` | quantum-CPU programs; QISA programs |
| `qarm_exec.py`, `runtime/qemu/`, `runtime/libqarm/`, `runtime/minimal/` | the QISA runtimes: Python, QEMU plugin, C library, a 200-line reference runtime |
| `compiler/` | QArmAuto, the LLVM pass |
| `bindings/` | libqarm for Python, C#, Rust, JavaScript (WebAssembly, `bindings/js`), Android (`bindings/android`) and iOS (`bindings/ios`); the QNative functions (`bindings/core`) in Excel (`bindings/excel`; on the web and Mac `bindings/excel-web`) and PostgreSQL (`bindings/postgres`) |
| `cpu_qpu.py`, `grover.py`, `shor.py`, `qcpucc.py`, `qcpu_run.py`, `qpu_dll.py`, `qcpu/` | the quantum CPU and its tools |
| `tools/` | `qarm_patch.py`, `qarm_molecule.py`, the oracle helper, the documentation builder |
| `docs/site/` | the documentation's sources; `docs/html/` is the built site |
| `docs/qarm_isa.md` | the QISA specification |
| `tests/`, `bench/`, `packaging/` | tests and the conformance program; benchmarks; release builds |

## License

Copyright 2026 Quantag IT Solutions GmbH. Licensed under the Apache License, Version 2.0 (`LICENSE`). You may use,
modify and redistribute the code, also commercially, provided you keep the copyright notices and include the
attribution in `NOTICE` with every copy or derivative work you distribute.
