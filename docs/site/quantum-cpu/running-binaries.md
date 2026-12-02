# Running binaries on the quantum CPU

`cpu_qpu.py` runs a compiled program on the quantum stored-program processor. `arm_qpu.py` is the same tool
under its original name. The program's output appears as if it had run locally, and every run is compared
with a CPU emulator (Unicorn) running the same bytes.

```bash
python3 cpu_qpu.py hello.o                          # runs main(); prints the program's output
python3 cpu_qpu.py hello.o -v                       # + the CPU/QPU comparison, resources and a report
python3 cpu_qpu.py factor.o --entry factorize --args 84 '&0'
python3 cpu_qpu.py examples/hello.c --arch riscv64  # compile a C file for an architecture, then run it
```

The exit code is `main`'s return value, as in a local run.

## Options

| Option | Meaning |
| --- | --- |
| `binary` | an ELF or Mach-O object file or executable, a raw `.bin`, or a `.c` file (compiled first) |
| `--arch ARCH` | `arm64` (default), `riscv64` (RV64IM), `riscv32` (RV32IM), `x86_64`. Object files carry their own architecture in the header; `--arch` is for `.c` files and raw binaries (or `"arch"` in `config.json`) |
| `--entry FUNC` | the function to run (default `main`, else the first function) |
| `--args ...` | initial values of X0, X1, ... (`a0`, `a1`, ... on RISC-V; `rdi`, `rsi`, ... on x86-64). `&k` is a pointer to user data cell k |
| `--mem=1,2,3` | initial values of the user data cells (32-bit integers) |
| `-v`, `--verbose` | print the comparison and resources, and write a report |
| `--report PREFIX` | write the report to `PREFIX.md` and `PREFIX.json` without printing the analysis |
| `--cc CC` | the compiler for `.c` input: `clang`, `gcc` or a command (overrides `config.json`) |
| `-O 0\|1\|2\|s` | the optimization level for `.c` input (overrides `cflags`) |
| `--config FILE` | another configuration file (see [Configuration](../reference/configuration.md)) |

**A single function.** `--entry factorize --args 84 '&0'` calls `factorize(84, &cell0)`; the function writes
its results to the user data cells, and the tool prints the return value. Use `--mem` to fill cells first.

## The report

With `-v` or `--report`, the tool writes `PROGRAM.FUNCTION.report.md` and `.json`. They contain:

- the program output from both machines;
- registers, flags, data memory and the step-by-step PC trace, compared between CPU and QPU after **every**
  machine cycle;
- the disassembly, with every instruction marked supported or not, and how often it ran;
- the circuit's resources (qubits, gates, Toffoli gates, cycles, W) and the model check.

Every run falls into one class:

| Class | Meaning |
| --- | --- |
| match | identical results |
| match-flagged | identical, but the model check reported values outside the W-bit model |
| flagged | different, and the model check explains why |
| unflagged mismatch | different without an explanation: a bug. The test suites require that there are none |

`examples/hello.main.report.md` is a sample report.

## Compiling for the quantum CPU

Programs use no libc beyond `printf`, `puts` and `putchar`; there is no `malloc` or file I/O. Compile to an
object file with `-c`. Recommended flags: `-O1 -fno-stack-protector -Iinclude` (Ubuntu's gcc enables a stack
protector by default, which needs a libc symbol). `-Iinclude` uses the repository's minimal `include/stdio.h`.

### AArch64

| Compiler | Command | Output |
| --- | --- | --- |
| clang, any OS (cross-compiles) | `clang --target=aarch64-linux-gnu -O1 -fno-stack-protector -Iinclude -c prog.c -o prog.o` | ELF |
| clang on macOS, Apple Silicon | `clang -O1 -fno-stack-protector -Iinclude -c prog.c -o prog.o` | Mach-O |
| gcc, Linux cross toolchain | `aarch64-linux-gnu-gcc -O1 -fno-stack-protector -Iinclude -c prog.c -o prog.o` | ELF |
| gcc, Arm GNU Toolchain (Windows, macOS, Linux) | `aarch64-none-elf-gcc -O1 -fno-stack-protector -Iinclude -c prog.c -o prog.o` | ELF |
| gcc on an ARM64 Linux machine | `gcc -O1 -fno-stack-protector -Iinclude -c prog.c -o prog.o` | ELF |

clang and gcc are both supported and tested, and give the same results.

### RISC-V

```bash
clang --target=riscv64-unknown-linux-gnu -march=rv64im -mabi=lp64  -mno-relax -fno-pic -O1 -fno-stack-protector -Iinclude -c prog.c -o prog_rv.o
clang --target=riscv32-unknown-elf       -march=rv32im -mabi=ilp32 -mno-relax -fno-pic -O1 -fno-stack-protector -Iinclude -c prog.c -o prog_rv32.o
```

`-march=rv64im` / `rv32im` selects the base integer instructions with multiply and divide, without the 16-bit
compressed instructions; `-mno-relax -fno-pic` gives plain relocations.

### x86-64

```bash
clang --target=x86_64-linux-gnu -fno-pic -mno-sse -fno-asynchronous-unwind-tables -ffunction-sections -falign-loops=1 -O1 -fno-stack-protector -Iinclude -c prog.c -o prog_x86.o
gcc -fno-pic -mno-sse -fno-asynchronous-unwind-tables -ffunction-sections -falign-loops=1 -falign-functions=1 -falign-jumps=1 -falign-labels=1 -fcf-protection=none -O1 -fno-stack-protector -Iinclude -c prog.c -o prog_x86.o
```

- `-mno-sse` keeps the code to integer instructions;
- `-fno-pic` gives absolute addresses;
- `-ffunction-sections` and the `-falign-...=1` flags keep alignment padding out, because assemblers pad with
  prefixed multi-byte NOPs, which the machine does not implement;
- `-fcf-protection=none` stops gcc from starting every function with `ENDBR64`.

`cpu_qpu.py file.c --arch ARCH` uses these flags for you.

## Architectures

| | AArch64 | RV64IM | RV32IM | x86-64 |
| --- | --- | --- | --- | --- |
| Registers | X0..X30, SP | x1..x31 (x0 reads as zero) | x1..x31 | 16 general-purpose |
| Flags | NZCV | none | none | CF, ZF, SF, OF |
| Program memory | 32-bit words | 32-bit words | 32-bit words | bytes; the PC is a byte offset |
| Writes per cycle | up to 4 memory cells (pair instructions) | one register, up to 2 cells | one register, up to 2 cells | up to 3 registers (result, RDX, RSP), 2 cells |

### Size of the same programs (clang -O1, W = 12)

| Program | | AArch64 | RV64IM | RV32IM | x86-64 |
| --- | --- | --- | --- | --- | --- |
| `hello.c` | cycles | 228 | 236 | 236 | 258 |
| | qubits | 525,162 | 271,670 | 147,492 | 301,029 |
| | gates | 28.3 million | 13.7 million | 11.6 million | 15.8 million |
| `factor.c` | cycles | 606 | 610 | 607 | 701 |
| | qubits | 1,372,896 | 683,551 | 361,702 | 803,886 |
| | gates | 81.6 million | 40.9 million | 35.2 million | 57.7 million |

The supported instructions of each architecture are listed in [The machine](machine.md#implemented-instructions).
An instruction outside them is reported before the run, and the circuit itself traps on it.

## macOS executables

A complete macOS executable, as Xcode's clang builds it on an M-series Mac, runs unchanged:

```bash
clang -O1 examples/hello.c -o hello     # an ordinary arm64 macOS program; ./hello runs it on the Mac
python3 cpu_qpu.py hello                # the same file on the quantum machine
```

The loader takes the executable apart the way `dyld` would put it together:

- it finds `main`, and turns calls through the `__stubs` table into calls to the machine's own `printf`, `puts`
  and `putchar`;
- `exit()`, `abort()` and a failed stack check halt the machine, keeping the exit status;
- the stack-protector guard points at a zero word;
- PC-relative references and data pointers are rebuilt for the machine's address space (classic dyld info or
  chained fixups).

`-O0` to `-O2` work. Two common limits for real programs: byte and halfword loads and stores (string handling,
`char` arrays) are not implemented on AArch64 yet, and calls to other library functions are reported as
unresolved. `tests/test_macos.py` builds such executables off a Mac (`ld64.lld` and a stub `libSystem`, both
dyld-info and chained-fixup formats) and checks that each run prints the same text and exit status as the native
program.

## How `printf` works

All computation, including every printed value, happens on the QPU. Text formatting happens on the host:

1. The linker step binds `printf`, `puts` and `putchar` to a small **output stub**, about 20 instructions that
   run on the QPU like any other code (`docs/output_stub.s`, `output_stub_riscv.s`, `output_stub_x86.s`).
2. Each call appends a record to an **output log** in data memory: the kind of call, the format string's
   address, and the integer or pointer arguments.
3. After the run, the log is read from the measured data memory and formatted with C `printf` rules. The
   format strings come from the program's `.rodata`.
4. The CPU reference runs the same stub, and the two outputs are compared.

This keeps the circuit coherent to the end, because everything is measured once, after the run.

Limits:

- integers and pointers only (no `%f`), up to 6 arguments per call;
- `%s` works for string constants, not for text built in memory at run time;
- 32 output calls per run by default (`output_records`);
- `printf` returns 0, not the number of characters, because the text is formatted after the run. `putchar`
  returns its character and `puts` returns 0, as in C. `printf("text\n")` is often turned into `puts` by the
  compiler, which is supported.

## Examples

| File | What it prints |
| --- | --- |
| `examples/hello.c` | a greeting and the factorization of 84 |
| `examples/factor.c` | prime factorizations of 84, 91 and 97 |
| `examples/algorithms.c` | gcd, Fibonacci, primality, popcount, integer square root, modular power, max |

```
$ python3 cpu_qpu.py algorithms.o
Classic algorithms on a quantum von Neumann machine
  gcd(84, 36)      = 12
  fib(10)          = 55
  is_prime(89)     = yes
  popcount(109)    = 5
  isqrt(70)        = 8
  3^5 mod 13       = 9
  max3(-7, 12, 5)  = 12
```

The inputs go through a `volatile` variable, so the compiler cannot compute the answers in advance. Each of these
programs takes a few seconds to simulate on a laptop.

## Backends

`"backend"` in `config.json` decides where the circuit runs:

| Backend | What it does |
| --- | --- |
| `simulator` (default) | exact simulation on the basis-state input; fast at any size |
| `aer` | Qiskit Aer (matrix product state), sampled with `shots`; practical only for tiny circuits |
| `ibm` | IBM Quantum hardware through Qiskit Runtime. The circuit's width is checked against the device first; a run that does not fit is reported as not submitted, with the reason |

Whole programs are far larger than any device, so `ibm` is for very small machine profiles only (see
[Status and limits](../reference/status.md)).
