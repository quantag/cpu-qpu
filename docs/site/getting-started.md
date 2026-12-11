# Getting started

There are two ways in:

- **QISA only:** install the release tarball or the container image. You get `qarm-cc` and `qarm-run`, QEMU with
  the QISA plugin, and the examples. Nothing to build.
- **Everything:** clone the repository. You get the quantum CPU (`cpu_qpu.py`, `qcpucc`, `grover.py`, `shor.py`,
  ...) and every QISA runtime, including `qarm_exec.py` and libqarm.

## Install QISA from a release

Each release (tag `v*`) has a tarball for Linux on x86-64 and ARM64, and a container image.

**The tarball** holds QEMU 10.2.4's user-mode emulators with plugins, the QISA plugin with libqarm, the
headers, the tools and the examples. It runs on Ubuntu 22.04+ and Debian 12+, and needs `libglib2.0-0`,
`libcurl4` and `libgomp1`.

```bash
curl -fsSL https://github.com/quantag/cpu-qpu/releases/download/v1.4.1/qarm-v1.4.1-linux-$(uname -m).tar.gz | tar xz
export PATH=$PWD/qarm-v1.4.1-linux-$(uname -m)/bin:$PATH
qarm-run --info          # what it found: QEMU, the plugins, the oracle helper, the ISA version
```

**The image**, `ghcr.io/quantag/qarm`, adds both cross compilers (AArch64 and x86-64), clang with the
QArmAuto pass, and the oracle helper (qoracle). It runs wherever Docker does, macOS and Windows included.

```bash
docker run --rm -v "$PWD:/work" ghcr.io/quantag/qarm qarm-cc hello.c -o hello
docker run --rm -v "$PWD:/work" ghcr.io/quantag/qarm qarm-run ./hello
```

The oracle instructions (`QSEARCH`, `QMIN` and the rest of the Oracle profile) build their oracles with
qoracle, which is Python: `python3 -m pip install qoracle lief capstone numpy`. Without it, `qarm-run` does
not claim those instructions, and programs take their classical paths. The image has it.

## First QISA program

`examples/qarm/codebreaker_search.c` solves a Code Breaker game with `qarm_search()`: Grover's search where a
runtime exists, a loop where it does not.

```bash
qarm-cc examples/qarm/codebreaker_search.c -o codebreaker_search   # -O1, qarm.h's headers, -lm; AArch64 by default
qarm-run --cpu ./codebreaker_search     # QEMU alone, as a plain CPU: the classical loop
qarm-run ./codebreaker_search           # with the QISA plugin: QSEARCH on the exact simulator
```

```
searching classically on this CPU
the secret code: BYRG
...
searching with Grover's search on the quantum coprocessor (Q-ARM)
[qarm: QSEARCH consistent, 8 bits: Grover's search with a ...-qubit oracle from consistent's machine code ...]
the secret code: BYRG
```

On an arm64 Mac or Linux machine the same file also runs directly: `./codebreaker_search`.

More to try, all in `examples/qarm/`:

```bash
qarm-cc examples/qarm/h2_vqe.c -o h2_vqe && qarm-run ./h2_vqe       # VQE: the H2 ground state, -1.137306 Ha
qarm-cc examples/qarm/shor.c -o shor && qarm-run ./shor             # QPERIOD: 15 and 21 factored
qarm-cc examples/qarm/ghz.c -o ghz && qarm-run ./ghz                # QCIRC, QRAND, QCAPS
qarm-cc --auto examples/qarm/auto.c -o auto && qarm-run ./auto      # QArmAuto: plain loops become QSEARCH and QMIN
```

## Install from source

Requirements: Python 3.10+, git, and a C compiler (clang, or gcc for AArch64, or both).

**Linux (Ubuntu / Debian)**

```bash
sudo apt update
sudo apt install -y python3 python3-venv git clang llvm gcc-aarch64-linux-gnu
git clone https://github.com/quantag/cpu-qpu.git && cd cpu-qpu
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

On Fedora: `sudo dnf install clang llvm gcc-aarch64-linux-gnu python3 git`. On Arch Linux:
`sudo pacman -S clang llvm aarch64-linux-gnu-gcc python git`.

**macOS (Apple Silicon)**

```bash
xcode-select --install                                   # Apple clang compiles natively for arm64
git clone https://github.com/quantag/cpu-qpu.git && cd cpu-qpu
python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
```

For gcc: `brew install aarch64-elf-gcc`.

**Windows (PowerShell)**

```powershell
winget install -e --id Python.Python.3.12
winget install -e --id Git.Git
winget install -e --id LLVM.LLVM
$env:Path += ";C:\Program Files\LLVM\bin"                # the LLVM installer does not add itself to PATH
[Environment]::SetEnvironmentVariable("Path", [Environment]::GetEnvironmentVariable("Path", "User") + ";C:\Program Files\LLVM\bin", "User")
git clone https://github.com/quantag/cpu-qpu.git; cd cpu-qpu
py -m venv .venv; .venv\Scripts\Activate.ps1             # if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -r requirements.txt
```

For gcc on Windows, use the Arm GNU Toolchain, "AArch64 bare-metal (aarch64-none-elf)", from
developer.arm.com, and add its `bin` folder to `PATH`. For QISA programs under `qarm_exec.py`, which link the C
library, take its "AArch64 GNU/Linux (aarch64-none-linux-gnu)" package instead: its glibc sysroot is built in. In
PowerShell, quote a pointer argument as `'&0'`; in `cmd.exe` as `"&0"`.

Natively on Windows (all of it in CI): the quantum CPU on all four architectures, `qcpucc`, QPU libraries as `.dll`
files, QISA programs under `qarm_exec.py`, and libqarm (MSVC or clang) with its `exact`, `simulator`, `ibm` (over
WinHTTP, nothing to install) and `qdmi` backends and OpenMP. QEMU's user mode, and with it x86-64 QISA programs and
the QArmAuto pass, needs Linux: `wsl --install -d Ubuntu` and follow the Linux steps, or use the container image.

`requirements.txt` installs Qiskit 2, Qiskit Aer, qiskit-ibm-runtime, Unicorn (the CPU reference and
`qarm_exec.py`'s emulator), LIEF, Capstone, and qoracle from GitHub. Optional extras: PySCF for
`tools/qarm_molecule.py`, CUDA-Q for the `cudaq` backend.

## First quantum-CPU program

`examples/hello.c` is plain C: it prints a greeting and the prime factors of 84.

**1. Compile it to an ARM64 object file.**

```bash
clang --target=aarch64-linux-gnu -O1 -fno-stack-protector -Iinclude -c examples/hello.c -o hello.o
# or: aarch64-linux-gnu-gcc -O1 -fno-stack-protector -Iinclude -c examples/hello.c -o hello.o
```

`-Iinclude` picks up the repository's small `include/stdio.h`: no system headers or libc are needed. Look at
the machine code with `llvm-objdump -d hello.o`.

**2. Run the binary on the quantum CPU.**

```bash
python3 cpu_qpu.py hello.o
```

```
Hello from the QPU!
84 = 2 2 3 7
```

**3. See what happened.**

```bash
python3 cpu_qpu.py hello.o -v
```

```
Hello from the QPU!
84 = 2 2 3 7
------------------------------------------------------------
MATCH: the QPU produced the same result as the CPU
return value X0: CPU = 0, QPU = 0
program output: CPU and QPU identical
quantum machine: 525162 qubits, 28273824 gates (13643064 Toffoli), 228 steps, W = 12
report: hello.main.report.md
```

`cpu_qpu.py` also takes a `.c` file and compiles it itself: `python3 cpu_qpu.py examples/hello.c --arch riscv64`.

## Next steps

- The quantum CPU in depth: [Running binaries](quantum-cpu/running-binaries.md), [The machine](quantum-cpu/machine.md).
- A program with some functions on the quantum CPU: [`__qcpu__` and qcpucc](quantum-cpu/qcpucc.md).
- QISA in depth: [Overview](qarm/overview.md), then the instruction families.
- A real IBM device: copy `config.example.json` to `config.json`, add your API key
  ([Configuration](reference/configuration.md)), then `qarm-run -c config.json ./h2_vqe` or
  `python3 qarm_exec.py --qpu tiny_search`.
