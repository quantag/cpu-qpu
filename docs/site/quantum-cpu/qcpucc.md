# `__qcpu__` functions and qcpucc

Mark a function with `__qcpu__` and build with `qcpucc` (or CMake). The rest of the program stays on the CPU:
input, output, the C library. Every call to a marked function runs on the quantum CPU (the circuit of a whole
processor, simulated by a small C engine inside the executable), or as a small circuit of its own, and is
checked against the same function compiled for this computer. The full design is `docs/qcpu_spec.md`.

```c
#include <qcpu.h>
__qcpu__ int score(int guess, int secret) { ... }    /* pure: no I/O, no library calls */
int main(void) { ... fgets(...); r = score(guess, secret); printf(...); }
```

```
$ python3 qcpucc.py examples/codebreaker/codebreaker.c -o codebreaker
qcpucc: codebreaker: qcpu: 1 __qcpu__ function(s) on the quantum CPU (AArch64, W = 16, 34 instructions, 23342 qubits, 143899 gates per cycle): score
$ ./codebreaker
Code Breaker: guess the 4-peg code, colours R G B Y (for example RGBY).
turn 1>   RRGG  black 2  white 0    [qcpu: 245 cycles, 35.3M gates on 565k qubits, checked]
turn 2>   RGBY  black 0  white 2    [qcpu: 245 cycles, 35.3M gates on 565k qubits, checked]
turn 3>   YYGG  black 4  white 0    [qcpu: 245 cycles, 35.3M gates on 565k qubits, checked]
Cracked in 3 turns!
```

The program needs no Python at run time. `qcpucc` is optional: the same source builds with any C compiler
(`clang -I runtime codebreaker.c`, gcc, MSVC). Then `__qcpu__` means nothing, everything runs on the CPU, and
`qcpu_last_call()` reports backend `none`.

## Rules for `__qcpu__` functions

Checked by the build; each violation is an error naming the function and the reason.

1. **External linkage**, defined in a file passed to the build. A `static` marked function is an error.
2. **Parameters:** up to 8 integers (`int`, `long`, `unsigned`, fixed-width types), and pointers to `int` buffers
   with their direction and length:
   ```c
   __qcpu__ int  sum (const int *QCPU_IN(n) v, int n);
   __qcpu__ void fill(int *QCPU_OUT(n) v, int n, int x);
   __qcpu__ void sort(int *QCPU_INOUT(n) v, int n);
   ```
3. **Result:** one integer, or `void`.
4. **Pure:** no I/O and no system or library calls, in the function or anything it calls. Helpers it calls and
   constants it reads are included automatically.
5. **No state between calls:** globals are read with their initial values; writes do not persist.
6. **Machine limits:** the supported instruction subset of the quantum CPU's ISA, and the W-bit model (W ≤ 16).
7. **Semantics:** a call returns what the function returns as C code, or fails. Undefined behaviour (signed
   overflow, oversized shifts, out-of-bounds reads) has no defined result on any backend.

Any number of files may contain `__qcpu__` functions, and marked functions may call each other.

## How it works

![Build time](../images/qcpu_build.svg)

**Build.** `qcpucc` compiles the sources twice.

- **For the quantum CPU** (AArch64 by default; `--qcpu-isa riscv64|riscv32|x86_64`): with
  `-ffunction-sections -fdata-sections`, keeping only the marked functions and what they reach. Here that is 34
  instructions; `main`, `fgets` and `printf` are left out. Then it builds the circuit for that code.
- **For the host:** each marked body is renamed `qpu__native_<name>` (renamed in the source, so a compiler cannot
  bind a call past it; `#line` directives keep messages pointing at your file), and calls go to a generated
  wrapper. Host and quantum-CPU data models (`sizeof(long)`, the sign of `char`) are compared, and
  `-fsigned-char` / `-funsigned-char` is added to match the host.
- **Link:** the host objects, the wrapper and the C engine (`runtime/qpu_engine.c`) become one executable or
  library.

![Run time](../images/qcpu_run.svg)

**Run.** A call goes to the wrapper. It builds the initial state (program bits, arguments in the argument
registers, input buffers in data memory, the return address at the halt slot), runs the circuit until the
machine halts or the cycle limit is reached, reads the return register, output buffers and guard flags, compares
with the native body, sets the call status and returns the value, or fails.

## Two modes: `qcpu` or `qoracle`

| `--qcpu-mode` | What runs each `__qcpu__` function | `score()` per call | Runs |
| --- | --- | --- | --- |
| `qcpu` (default) | a quantum CPU executing the function's machine code, one instruction per cycle | 35.3 million gates on 565,000 qubits (245 cycles) | any supported code, on AArch64, RISC-V or x86-64 |
| `qoracle` | a circuit of the function alone, built by [qoracle](https://github.com/quantag/qoracle): no processor, just its logic as reversible X, CNOT and Toffoli gates whose work qubits return to 0 | 1,844 gates on 544 qubits (614 Toffoli) | functions that qualify (below); one that does not is a build error |

qoracle reads the function's AArch64 machine code (the same object file the `qcpu` mode uses), executes it
symbolically on all paths, reduces it to logic, and maps the logic to gates.

A program contains only the circuits of the modes it was built with: a `qoracle` build of Code Breaker is 50 KB,
a `qcpu` build 1.8 MB. `--qcpu-mode qcpu,qoracle` embeds both. At run time:

| `QCPU_MODE` | Runs | Available |
| --- | --- | --- |
| `qcpu` | the quantum CPU | when built with `qcpu` |
| `qoracle` | the function's own circuit | when built with `qoracle` |
| `native` | the function on the CPU, no circuit | always |
| (not set) | the mode it was built with (the first if both) | |

A mode the program was not built with stops with a message naming the build option.

```bash
python3 -m pip install "qoracle @ git+https://github.com/quantag/qoracle.git"   # also in requirements.txt
python3 qcpucc.py --qcpu-mode qoracle examples/codebreaker/codebreaker.c -o codebreaker
```

```
qcpucc: codebreaker: qoracle: 1 __qcpu__ function(s) as circuits of their own: score
qcpucc:   score: qoracle circuit, 544 qubits (16 in, 6 out), 1844 gates (614 Toffoli); checked on all 65536 inputs
```

The build takes longer than `qcpu`: qoracle checks each circuit, about 20 s for `score()`.

### Telling qoracle the widths

A qoracle circuit has one qubit per input bit and per result bit, so it is smaller when it knows how many bits a
value really uses. A plain compiler and the `qcpu` mode ignore these annotations.

| Annotation | Meaning | Without it |
| --- | --- | --- |
| `QCPU_BITS(n)` on a parameter | the argument is 0 .. 2^n − 1 | the C type: `int` is 32 bits, signed |
| `QCPU_SBITS(n)` on a parameter | the argument is −2^(n−1) .. 2^(n−1) − 1 | |
| `QCPU_RESULT_BITS(n)` before the name | the result is always 0 .. 2^n − 1 | the C type |

```c
/* Code Breaker: codes are 8 bits, the answer is at most 4 * 8 = 32 */
__qcpu__ int QCPU_RESULT_BITS(6) score(int QCPU_BITS(8) guess, int QCPU_BITS(8) secret) { ... }
```

Each one is enforced:

- **An argument outside its bits** is refused at the call, before the circuit runs: `QCPU_BAD_ARGS` ("argument 1
  = 200 is outside its declared signed 8 bits (-128 .. 127)").
- **`QCPU_RESULT_BITS`** is a claim, so the build proves it or fails. When every input is tested, the machine code
  runs on all of them; otherwise the higher result bits must be constant 0 in the logic. A false claim gives a
  counterexample: "`f`: QCPU_RESULT_BITS(4) is wrong: for a = 15 the result is 16".

### Which functions qualify for qoracle

| | qoracle circuit | Build error: use `qcpu` |
| --- | --- | --- |
| arguments and result | integers | buffers (`QCPU_IN/OUT/INOUT`), a `void` result, no arguments |
| code | arithmetic, branches, loops, read-only tables; the stack frame (callee-saved registers, spills, `-O0` code) and local arrays read at an index from x | writing memory at an index from x, calls the compiler does not inline, floating point and SIMD |
| checked on | every input, when the inputs total at most 16 bits | |
| or | no tables, and no loops or only loops whose bound is derived for every input (then the translation is exact; qoracle tests 4,096 inputs) | tables, or loops whose exit depends on the input, with more than 16 input bits: needs run-time guards, not implemented yet |
| quantum-CPU ISA | AArch64 (the default) | RISC-V, x86-64 |

```c
__qcpu__ unsigned QCPU_RESULT_BITS(4) popcount(unsigned QCPU_BITS(12) x) {
    unsigned n = 0;
    while (x) { n += x & 1; x >>= 1; }
    return n;
}
__qcpu__ int triple(int QCPU_SBITS(8) a) { return 3 * a; }
```

```
qcpucc:   popcount: qoracle circuit, 479 qubits (12 in, 4 out), 1760 gates (578 Toffoli); checked on all 4096 inputs
qcpucc:   triple: qoracle circuit, 72 qubits (8 in, 32 out), 134 gates (26 Toffoli); checked on all 256 inputs
```

A function that writes a buffer fails with: "`bump`: no qoracle circuit: it takes buffers (qoracle circuits
cannot write memory yet). Build with --qcpu-mode qcpu".

## What a call guarantees

By default a call returns exactly the value the function returns as C code on the host, with the same output
buffers, or it fails with a status. It never returns an approximate value silently. A reduced-width machine can
be wrong even when input and result fit (`(x << 8) >> 8` at a narrow width), so every call needs one guarantee:

| Guarantee | How | Available for |
| --- | --- | --- |
| E1, per-call check | the native body is run and the results compared | every backend (`QCPU_VERIFY=1`, the default) |
| E2, per-call model check | every executed instruction checked against the W-bit model | specified, `qcpu` mode on the simulator |
| E3, build-time proof | the circuit equals the machine code on the whole declared domain | specified, `qoracle` mode |

E1 is what the current runtime implements; E2 and E3 are part of the design (`docs/qcpu_spec.md`, 5.6).

**Data models.** E2 and E3 compare with the *target* machine code, while the contract promises the *host*
result. `long` is 4 bytes on Windows and 8 on the quantum CPU; `char` is signed on x86-64 and unsigned on
AArch64 Linux. The build compiles the quantum side for the closest target (AArch64 macOS for a macOS host,
AArch64 Linux elsewhere), matches `char` with a flag, and compares the remaining facts. A function whose result
depends on a differing fact is stopped by E1 with `QCPU_MISMATCH`, never returned wrong.

**Buffers under verification.** E1 runs the function twice. Each run gets its own snapshot of the caller's
buffers; on success the outputs are copied back exactly once; on failure the caller's buffers are left untouched
(with `QCPU_ON_FAIL=native`, the native snapshot is copied back). Two buffer parameters may overlap only if they
are the same buffer with the same length; any other overlap is `QCPU_BAD_ARGS`.

**A qoracle call is checked twice:** the circuit against the machine code at build time, and the result against
the native function at every call.

### Call status

`qcpu_last_call(&info)` describes the last call: `info.status`, `function`, `backend`, `guarantee`, `mode`
(`"qcpu"`, `"qoracle"`, `"none"`, or for `qcpu_search` `"grover"`/`"classical"`), `cycles`, `qubits`, `gates` and a
message. `qcpu_status_name()` gives the name.

| Status | Meaning | The call |
| --- | --- | --- |
| `QCPU_OK` | exact result | returns the value |
| `QCPU_MISMATCH` | E1 found a difference | fails |
| `QCPU_INEXACT` | E2 found a value outside the W-bit model | fails |
| `QCPU_INCOMPLETE` | a guard flag was set (loop bound, table range), or the cycle limit was reached | fails |
| `QCPU_TRAP` | the machine reached an instruction it does not implement | fails |
| `QCPU_TIE`, `QCPU_INSUFFICIENT` | a hardware call without enough evidence | fails |
| `QCPU_UNVERIFIED` | `QCPU_EXACT=1` and no guarantee applies, for example a hardware result with `QCPU_VERIFY=0` | fails |
| `QCPU_BAD_ARGS` | an argument outside its `QCPU_BITS`, or overlapping buffers | fails |
| `QCPU_PROBABLE` | only with `QCPU_EXACT=0`: a hardware result meeting the evidence thresholds | returns the value |
| `QCPU_UNCHECKED` | `QCPU_EXACT=0` and no guarantee applied | returns the value |

"Fails" depends on `QCPU_ON_FAIL`: `abort` (default) stops the program with a message and exit code 70;
`native` returns the native result and keeps the status; `status` returns 0 and lets the program decide.

## Settings

Environment variables read at every call:

| Setting | Values | Default |
| --- | --- | --- |
| `QCPU_MODE` | `qcpu`, `qoracle`, `native` | the built mode (the first if both) |
| `QCPU_VERIFY` | `0`, `1`: compare every call with the native body (E1) | `1` |
| `QCPU_EXACT` | `1`: a call needs a guarantee; `0`: unchecked results allowed | `1` |
| `QCPU_ON_FAIL` | `abort`, `native`, `status` | `abort` |
| `QCPU_MAX_STEPS` | cycles per call | the build value |
| `QCPU_SEED` | an integer: the measurements of `qcpu_search` | from the clock |
| `QCPU_QUIET` | `0`, `1` | `0` |
| `QCPU_BACKEND` | `sim`; `native` is the older name of `QCPU_MODE=native` | `sim` |

`QPU_*` names (from the earlier `qpu-dll` tool) still work as aliases. Hardware drivers (`QCPU_SHOTS`,
`QCPU_MIN_ACCEPTED`, `QCPU_MIN_MARGIN`, `QCPU_MIN_SHARE`, `QCPU_DRIVER_PATH`) are specified but not implemented
yet.

## `qcpucc` options

```
qcpucc game.c -o game                         an executable for this computer
qcpucc lib.c --shared -o libgame.dylib        a library (.dylib / .so)
qcpucc --qcpu-mode qoracle game.c -o game     each function as a small circuit of its own
```

| Option | Meaning |
| --- | --- |
| `-o OUTPUT` | output file |
| `--shared` | a shared library |
| `--qcpu-isa` | `arm64` (default), `riscv64`, `riscv32`, `x86_64` |
| `--qcpu-width` | register width, 8..16 (default 16) |
| `--qcpu-memory` | data memory in ints, a power of two (default 512) |
| `--qcpu-max-steps` | the default cycle limit per call |
| `--qcpu-opt` | optimisation level of the quantum-CPU code (default 1) |
| `--qcpu-mode` | `qcpu`, `qoracle` or `qcpu,qoracle` |
| `--qcpu-export DIR` | with qoracle: write each circuit for other toolkits ([export](export-and-search.md)) |
| `--cc CC` | the host compiler (default `$CC`, else `cc`) |
| `--keep` | keep the generated wrapper source |

Other options go to the host compiler (`-I`, `-D`, `-O`, `-W...`, `-std=...`) or linker (`-l`, `-L`, `-Wl,...`,
`-framework`).

## CMake

```cmake
include(cmake/QCPU.cmake)
add_qcpu_executable(codebreaker SOURCES codebreaker.c
                    [QCPU_ISA arm64] [QCPU_WIDTH 16] [QCPU_MEMORY 512] [QCPU_MAX_STEPS 1000000]
                    [QCPU_MODE qcpu|qoracle] [QCPU_EXPORT dir])
add_qcpu_library(mylib SOURCES lib.c ...)
```

See `examples/codebreaker/CMakeLists.txt`: `cmake -B build -DQCPU=OFF` builds the plain program,
`-DQCPU_MODE=qoracle` the qoracle one.

## Platforms

| Host | Output | Status |
| --- | --- | --- |
| Linux x86-64, ARM64 | executable, `.so` | tested in CI |
| macOS (Apple Silicon) | executable, `.dylib` | tested in CI (Apple clang does both sides) |
| Windows x86-64 | executable, `.dll` (clang with MSVC, MinGW) | tested in CI (clang, MSVC linker); MinGW cross-built |

`tests/test_qcpucc.py` runs on all four in GitHub Actions (`.github/workflows/qcpucc.yml`).

## Not yet

- run-time guards for loop bounds measured on samples (a loop whose exit depends on the input needs inputs of at
  most 16 bits; a loop whose bound qoracle derives takes any width);
- qoracle circuits that write memory;
- hardware drivers, and the E2 and E3 guarantees.
