# QISA overview

QISA puts quantum instructions into ordinary AArch64 and x86-64 programs. A program compiled once runs
everywhere:

- on any AArch64 or x86-64 CPU, where every quantum instruction is skipped and the program computes the answer
  classically;
- under a **QISA runtime**, where the same instructions run on a simulator or a quantum computer.

The program's own C functions and tables are the operands. No OpenQASM or other circuit language appears in the
program. The instruction set is specified, vendor-neutrally, in the [QISA 1.5 reference](../reference/isa.md);
this part of the documentation describes how to use it from C.

```c
#include "qarm.h"

static int consistent(int secret) { ... }        /* the predicate: ordinary C */

int secret;
if (qarm_search(consistent, 8, &secret))         /* QSEARCH under a QISA runtime; a loop on a plain CPU */
    printf("the secret code: ...", ...);
```

```
$ clang -O1 -iquote include examples/qarm/codebreaker_search.c -o codebreaker_search
$ ./codebreaker_search                       # a plain arm64 CPU
searching classically on this CPU
the secret code: BYRG
$ python3 qarm_exec.py codebreaker_search    # the same file under the QISA runtime
searching with Grover's search on the quantum coprocessor (Q-ARM)
[qarm: QSEARCH consistent, 8 bits: Grover's search with a 1066-qubit, 4349-gate oracle from consistent's machine code: x = 78 after 31 oracle calls in 15 rounds, checked by running consistent]
the secret code: BYRG
```

## The packet

A QISA instruction is a **packet** of eight 32-bit little-endian words inside executable code:

| Word | Value | Meaning |
| --- | --- | --- |
| 0 | `0x14000008` | `B .+32`: an unconditional branch over the packet |
| 1 | `0x4d524151` | the magic, "QARM" |
| 2 | `V << 24 \| OP << 16` | V = 2, the packet format; OP = the opcode |
| 3–7 | 0 | reserved |

On a plain CPU the branch skips the packet, so it is a no-op on every AArch64 processor. On x86-64 word 0 is
`eb 1e 00 00` (`JMP .+32`), and the ISA's registers map to RAX, RDI, RSI, RDX, RCX, R8 and XMM0, XMM1
([x86-64](x86-64.md)).

A runtime recognizes a packet only where that branch executes and the magic follows. It reads the operands from
registers (`X1`–`X5`, `D0`, `D1`) and memory, runs the instruction, writes the outputs, and continues after the
packet.

## The status register and the classical path

The library, `include/qarm.h`, sets `W0 = 0` before every packet. A runtime that executes the packet sets it:

| W0 | Meaning | The library |
| --- | --- | --- |
| 0 | not executed: no runtime, an unknown opcode, or a runtime that declines | takes the **classical path** |
| 1 | executed; the outputs are valid | checks the answer where a check is defined, then returns it |
| 2 | executed; the defined negative result ("none found"), or refused | returns the negative result, or reports the refusal |
| 3 | `QRAND` only: filled, but from a simulator | returns the bytes, marked pseudo-random |

Every instruction has a classical path with the same contract in `qarm.h`: an exhaustive search, a state vector,
a direct sum. A conforming program therefore gives correct results on every CPU, only slower. On a plain CPU the
classical paths are exhaustive, so there a 0 from `qarm_search` means that no answer exists.

A runtime **declines** (`W0 = 0`) what it cannot do exactly, for example an oracle it cannot translate, and the
program continues classically. It **refuses** (`W0 = 2`) an invalid operand, such as a table with a qubit out of
range.

## Instruction families

| Family | Instructions | `qarm.h` | Page |
| --- | --- | --- | --- |
| Discovery | `QAVAIL`, `QCAPS` | `qarm_available`, `qarm_features`, `qarm_caps` | [Circuits](circuits.md#qcaps-what-the-coprocessor-is) |
| Oracle | `QSEARCH`, `QMIN`, `QCOUNT`, `QAMPEST`, `QPERIOD`, `QSIMON`, `QBV`, `QCOLLISION` | `qarm_search`, `qarm_min`, `qarm_count`, `qarm_mean`, `qarm_period`, `qarm_simon`, `qarm_bv`, `qarm_collision` | [Oracle instructions](oracles.md) |
| Variational | `QVLOAD`, `QEXPECT`, `QEXPECTN`, `QGRAD`, `QSESSION`, `QVSAMPLE`, `QVFREE` | `qarm_vqe_load`, `qarm_expect`, `qarm_expect_n`, `qarm_grad`, `qarm_session`, `qarm_vsample`, `qarm_vqe_free` | [VQE and QAOA](vqe.md) |
| Circuit | `QCIRC`, `QRAND` | `qarm_run`, `qarm_rand` | [Circuits](circuits.md) |
| Async | `QSUBMIT`, `QPOLL`, `QWAIT` | `qarm_submit`, `qarm_poll`, `qarm_wait`, `qarm_expect_n_async` | [Asynchronous execution](async.md) |
| Dynamics (1.1) | `QEVOLVE` | `qarm_evolve` | [Time evolution](evolution.md) |
| Open (1.2) | `QLINDBLAD` | `qarm_evolve_open` | [Time evolution](evolution.md#open-systems-qlindblad) |
| Dynamic (1.3) | `QDCIRC` | `qarm_drun` | [Dynamic circuits](dynamic-circuits.md) |
| Parity (1.4) | `PARITY` gates in `QDCIRC` tables | `QARM_PARITY` | [Dynamic circuits](dynamic-circuits.md#parity-inside-the-shot) |
| Table (1.5) | `ORACLE` and `PHASE` gates in `QCIRC` and `QDCIRC` tables | `qarm_table_gate` | [Circuits](circuits.md#table-oracles-oracle-and-phase) |

`qarm_features()` returns the runtime's feature bits, so a program can tell which instructions run on the
coprocessor. QAOA, Trotter evolution on the 1.0 instructions and the optimizers are library functions on top of
the instructions, not instructions.

## Three builds of one source

```bash
cc -O1 -iquote include prog.c -o prog -lm                       # plain: classical paths, any CPU and compiler
clang -O1 -iquote include prog.c -o prog -lm                    # on arm64 or x86-64: packets, skipped on a CPU
cc -O2 -DQARM_RUNTIME -iquote include -iquote runtime/libqarm/qdmi prog.c runtime/libqarm/*.c -o prog -lcurl -lm -ldl
                                                                # native libqarm: exact, simulator, IBM, QDMI
```

| Build | Quantum calls | Where |
| --- | --- | --- |
| plain, any compiler | the classical paths in `qarm.h` | any CPU |
| AArch64 or x86-64, GCC or clang | QISA packets: classical on a CPU, quantum under a runtime | a CPU, `qarm-run`, `qarm_exec.py`, QEMU with the plugin |
| `-DQARM_RUNTIME` + libqarm | direct calls into libqarm | any CPU, natively |

Use `-iquote include`, not `-I include`: the repository's `include/stdio.h` is the quantum CPU's minimal stdio
and must not replace the system's.

**Oracle functions must be leaf functions without vector code:** build with `-O1`, and mark their helpers
`static inline __attribute__((always_inline))`. At `-O2` both GCC and clang vectorize such loops. `qarm-cc` adds
`-O1` for you.

## Runtimes

| Runtime | What it is | Use it for |
| --- | --- | --- |
| `qarm-run` | the installed launcher: QEMU with the QISA plugin | everyday use |
| QEMU plugin (`runtime/qemu`) | runs the ordinary binary under `qemu-aarch64` or `qemu-x86_64` with the real C library | real programs, x86-64, speed |
| `qarm_exec.py` | Unicorn and Python, AArch64 Linux ELF and macOS Mach-O | development, macOS, IBM via Qiskit, CUDA-Q |
| libqarm (`runtime/libqarm`) | a C library linked into a native build | no emulator, no Python, IBM over REST, QDMI |
| `runtime/minimal` | a 200-line QEMU plugin, Core and Circuit | learning, a template for new runtimes |

See [Runtimes](../runtimes/overview.md).

## What this is and is not

It does not make programs faster today: the classical part runs as fast as before, but a quantum instruction is
simulated, and on hardware Grover's search pays off only for large searches. What it shows is a way for quantum
computing to enter ordinary software, the way earlier processor features did: one binary, a quantum path where a
coprocessor exists, a classical path elsewhere, and an oracle that is the program's own code, so that both paths
compute the same function and each quantum answer can be checked against it.

QISA is not an official Arm extension.
