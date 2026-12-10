# QPU libraries: calling quantum-CPU functions like a DLL

A host program can call functions that run on the quantum machine as ordinary C functions, through a shared
library (Linux `.so`, Windows `.dll`). `qpu_dll.py` compiles the library for the quantum CPU, builds the machine's
circuit for that code, and puts the circuit into the library as data, with a small C engine that runs it. At run
time there is only the program and the library: no Python, no server, no network.

```
main.c (host program)                 libmathlib_qpu.so / mathlib_qpu.dll
---------------------                 ------------------------------------
printf("%d", gcd(84, 36));   ──>      gcd(a, b):
                                        set the machine's qubits: program, X0 = 84, X1 = 36, PC = gcd
                                        run the cycle's gates until the machine halts
                                        read the result qubits: X0 = 12
                                        check: the host build of gcd also gives 12
                             <──      return 12
```

> For a program whose own functions should run on the quantum CPU, [`__qcpu__` and qcpucc](qcpucc.md) is the
> newer, more complete tool. `qpu_dll.py` is for building a separate library behind an ordinary header.

## Example

```c
// mathlib.h                                 // main.c, the host program: plain C
#include "qpu_dll.h"                         #include <stdio.h>
int gcd(int a, int b);                       #include "mathlib.h"
int sum(const int *QPU_IN(n) v, int n);      int main(void) {
void sort(int *QPU_INOUT(n) v, int n);           int v[] = {9, -3, 7, 1, 0, 4};
                                                 printf("%d\n", gcd(84, 36));   // runs on the QPU
                                                 sort(v, 6);                    // so does this
                                             }
```

**Linux**

```bash
cd examples/dll
make run                           # QPU code for AArch64
make clean; make ARCH=x86_64 run   # or riscv64, riscv32

# by hand:
python3 ../../qpu_dll.py mathlib.c --header mathlib.h -o libmathlib_qpu.so
cc -I ../../runtime main.c -L. -lmathlib_qpu -Wl,-rpath,'$ORIGIN' -o main_qpu
./main_qpu
cc -I ../../runtime main.c mathlib.c -o main_cpu       # the same program, mathlib on the CPU
```

Both print the same:

```
gcd(84, 36)       = 12
modexp(7, 4, 15)  = 1
primes below 30  : 2 3 5 7 11 13 17 19 23 29
sum               = 18
sorted            = -3 0 1 4 7 9
squares           = 0 1 4 9 16 25 36 49
```

`main_qpu` makes 35 calls to the quantum machine in about 0.2 seconds. The library is about 1.8 MB: for AArch64
code, 148,000 gates per cycle on 25,504 qubits.

**Windows** (tested natively in CI: `tests/test_dll.py`)

```powershell
.\build.ps1 -Run                   # mathlib_qpu.dll, main_qpu.exe, main_cpu.exe, and run (-Arch x86_64, -Clean)
python ..\..\qpu_dll.py mathlib.c --header mathlib.h -o mathlib_qpu.dll    # also writes mathlib_qpu.lib
clang -I ..\..\runtime main.c mathlib_qpu.lib -o main.exe                   # or gcc ... mathlib_qpu.dll, or cl
.\main.exe
```

From Linux, MinGW builds the Windows files:

```bash
python3 ../../qpu_dll.py mathlib.c --header mathlib.h --target windows -o mathlib_qpu.dll
x86_64-w64-mingw32-gcc -I ../../runtime main.c mathlib_qpu.lib -o main.exe
```

The DLL depends only on `KERNEL32.dll` and the C runtime.

## How the library is made

`qpu_dll.py` runs at build time only, like a compiler:

1. compiles the library for the quantum CPU (AArch64, RISC-V or x86-64);
2. builds the machine's circuit: the gate list of one machine cycle, the initial state (program, data, entry
   state), and the qubits that hold the arguments, the result, data memory and the PC;
3. writes all of it into a C file as data, with the engine (`runtime/qpu_engine.c`) and a wrapper per exported
   function;
4. compiles that file, and the library source once more for the host (to check each call), into a shared
   library.

The engine runs the same gates in the same order as the Python simulator; `tests/test_dll.py` compares the two
on every qubit.

## Writing the header

```c
#include "qpu_dll.h"

int gcd(int a, int b);                       // integers in, integer out
int sum(const int *QPU_IN(n) v, int n);      // buffer copied into the machine's data memory
void squares(int *QPU_OUT(n) v, int n);      // buffer copied back to the host
void sort(int *QPU_INOUT(n) v, int n);       // both
```

- Parameters and return values: integer types (`char` to `long long`, `intN_t`) or `void`.
- Pointers: only to `int` buffers with `QPU_IN`, `QPU_OUT` or `QPU_INOUT`. The count is a C expression over the
  other parameters (`n`, `2*n`, `16`). The machine cannot read host memory, so buffers are copied. The macros
  expand to nothing, so the header compiles unchanged on both sides.
- The library cannot print: building stops with an error.
- No structs, floating point or callbacks. Nothing is kept between calls.

## Values, checks and errors

- Registers are W bits (`--width`, default 16). Data memory holds 512 ints by default (`--memory`); buffers,
  data and stack share it, and buffers that do not fit stop the call.
- Each call is checked against the host build: the return value and output buffers must be equal, and arguments
  must fit W bits. Otherwise the call prints a warning and returns the machine's value. With `QPU_STRICT=1` it
  stops instead (exit status 70).
- A call that reaches an unimplemented instruction, or does not return within `QPU_MAX_STEPS` cycles, prints a
  message and exits with status 70. `qpu_dll.py` warns at build time about unimplemented instructions.
- `int qpu_last_status(void)` (0 exact, 1 not exact) and `const char *qpu_last_message(void)` give the details.
- A library built from an object file has no host build, so its calls are not checked.

## Options

| Option | Meaning |
| --- | --- |
| `source` | the library's C file (an object file also works, without the host check) |
| `--header` | the header that declares the exported functions (required) |
| `-o` | the library (default `libNAME_qpu.so` / `NAME_qpu.dll`) |
| `--arch` | `arm64` (default), `riscv64`, `riscv32`, `x86_64` |
| `--cc`, `-O` | the compiler and level for the QPU code (default `-O1`) |
| `--width` | 8..16 (default 16) |
| `--memory` | data memory in ints, a power of two (default 512) |
| `--max-steps` | cycles before a call is stopped (default 1,000,000) |
| `--target linux\|windows`, `--host-cc` | the system and compiler of the library (MinGW cross-builds Windows from Linux) |
| `--keep` | keep the generated C file |

Known limit: on RV64 at `-O1`, clang turns an `int` array index into `slli 32 / srli 32`, which the W-bit model
cannot hold. `mathlib.c` writes `sort` with pointers for that reason.
