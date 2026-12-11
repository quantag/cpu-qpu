# Q-ARM v2: quantum instructions with a classical fallback, in one ARM binary

> The instruction set is specified, vendor-neutrally, in [`docs/qarm_isa.md`](qarm_isa.md) (version 1.4,
> constants in `include/qarm_isa.h`), with a conformance program in `tests/conformance` and a guide to writing
> a runtime in [`docs/qarm_runtime_guide.md`](qarm_runtime_guide.md). This document is the reference
> implementation's.

Status: *proof of concept*. Two instructions, a runtime with the exact simulator as the quantum
coprocessor, tested on Linux (arm64, and x86 with qemu) and macOS on Apple Silicon. Not an official Arm
extension, and no claim of a speedup today (section 11).

## 1. The idea

Processors gain new instructions with a fallback: a program asks whether the feature is there and
otherwise takes a classical path. One binary runs on old and new machines. Q-ARM v2 applies this to a
quantum coprocessor:

- the ordinary instructions of an arm64 program run on the CPU, at full speed;
- a few **algorithm-level quantum instructions**, like `QSEARCH` (Grover's search), go to a quantum
  coprocessor;
- the classical function inside such an instruction, the oracle, is taken from **the program's own
  machine code**: no source code, no second program;
- on a plain ARM CPU the quantum instructions are skipped, and the program takes its classical path.

```c
#include "qarm.h"

static int consistent(int secret) { ... }        // the predicate: ordinary C

int secret;
if (qarm_search(consistent, 8, &secret))         // QSEARCH under Q-ARM; a loop on a plain CPU
    printf("the secret code: ...", ...);
```

```
$ clang -O1 -iquote include examples/qarm/codebreaker_search.c -o codebreaker_search
$ ./codebreaker_search                                    # a plain arm64 CPU
searching classically on this CPU
the secret code: BYRG
$ python3 qarm_exec.py codebreaker_search                 # the same file, Q-ARM runtime
searching with Grover's search on the quantum coprocessor (Q-ARM)
[qarm: QSEARCH consistent, 8 bits: Grover's search with a 1066-qubit, 4349-gate oracle from consistent's machine code: x = 78 after 31 oracle calls in 15 rounds, checked by running consistent]
the secret code: BYRG
```

## 2. Packets

A v2 instruction is a Q-ARM packet, as in v1 (`docs/qarm.md`): eight 32-bit words that begin with
`B .+32`, so that a plain CPU continues after them.

| word | contents |
|---|---|
| 0 | `0x14000008`: `B .+32` |
| 1 | `0x4d524151`: "QARM" |
| 2 | `[31:24]` version = 2, `[23:16]` opcode, `[15:0]` 0 |
| 3–7 | 0 (reserved) |

The operands are in fixed registers, so the packet itself has none:

| opcode | name | in | out |
|---|---|---|---|
| `0x10` | `QAVAIL` | — | `W0 = 1`, `W1` = features: 1 `QSEARCH`, 2 VQE, 4 `QMIN`, 8 `QCOUNT`, 16 `QPERIOD`, 32 `QSIMON`, 64 `QBV`, 128 `QAMPEST`, 256 `QCIRC`, 512 `QRAND`, 1024 `QCAPS`, 2048 `QVSAMPLE`, 4096 `QSUBMIT`/`QPOLL`/`QWAIT`, 8192 `QCOLLISION` (`qarm_features()`) |
| `0x11` | `QSEARCH` | `X1` = address of `f`, `W2` = bits (1 to 16) | `W0 = 1` and `W3 = x` with `f(x) = 1`; or `W0 = 2`: none |
| `0x15` | `QMIN` | `X1` = address of `cost`, `W2` = bits | `W0 = 1`, `W3 = x` with the least `cost(x)`, `W4 = cost(x)` (signed) |
| `0x16` | `QCOUNT` | `X1` = address of `f`, `W2` = bits | `W0 = 1`, `X3` = the number of `x` with `f(x) = 1`, `D0` = its error bound |
| `0x17` | `QAMPEST` | `X1` = address of `g`, `W2` = bits, `W3` = value bits k | `W0 = 1`, `D0` = the mean of g(x) ∈ [0, 2ᵏ), `D1` = its error bound |
| `0x18` | `QPERIOD` | `X1` = address of `f`, `W2` = bits | `W0 = 1`, `W3` = the least r > 0 with f(x + r) = f(x); or `W0 = 2`: none |
| `0x19` | `QSIMON` | `X1` = address of `f`, `W2` = bits | `W0 = 1`, `W3` = s ≠ 0 with f(x) = f(x ⊕ s); or `W0 = 2`: none |
| `0x1A` | `QBV` | `X1` = address of `f`, `W2` = bits | `W0 = 1`, `W3` = s with f(x) = s·x mod 2 (+ a constant) |
| `0x1B` | `QCOLLISION` | `X1` = address of `f`, `W2` = bits | `W0 = 1`, `W3` = x, `W4` = y with x ≠ y and f(x) = f(y); or `W0 = 2`: none |
| `0x12`–`0x14` | `QSUBMIT`, `QPOLL`, `QWAIT` | `X1` = `qarm_request` (an instruction and its registers) | the instruction, asynchronously: `qarm_expect_n_async` under QEMU leaves the IBM job running while the program works (docs/qarm_isa.md 6.5) |
| `0x1C` | `QRAND` | `X1` = buffer, `W2` = n bytes | `W0 = 1`: measurements on quantum hardware; `W0 = 3`: a simulator's (pseudo-random) |
| `0x30` | `QCIRC` | `X1` = `qarm_circuit`, `W2` = shots, `X3` = `uint64_t` samples | `W0 = 1`: samples written; `W0 = 2`: refused |
| `0x31` | `QCAPS` | `X1` = `qarm_capabilities` | `W0 = 1`: version, features, qubits, flags (1 hardware, 2 measured, 4 async), backend name |
| `0x20`–`0x26` | VQE | section 6 | |
| `0x27` | `QEVOLVE` | `X1` = `qarm_evolution`, `X2` = k doubles out (ISA 1.1) | `W0 = 1`, the k values ⟨O(t)⟩ within `D0`, the guaranteed error bound; `D1` its standard error; `W3` = method \| order << 8, `X4` = steps (section 6, `QEVOLVE`) |
| `0x29` | `QDCIRC` | `X1` = `qarm_dcircuit`, `W2` = shots, `X3` = `uint64_t` registers (ISA 1.3) | `W0 = 1`: each shot's classical register; `W0 = 2`: refused. `PARITY` (1.4): a classical bit = the XOR of others. Mid-circuit `MEASURE`, `RESET`, gates conditioned on classical bits |
| `0x28` | `QLINDBLAD` | `X1` = `qarm_lindblad`, `X2` = k doubles out (ISA 1.2) | as `QEVOLVE`, for Tr(O ρ(t)) under a Lindblad equation (section 6, `QLINDBLAD`) |

Programs reach the instructions through `qarm.h`'s calls. For search and minimum loops, there is also the
QArmAuto compiler pass (docs/qarm_auto.md), which rewrites a plain loop into QSEARCH or QMIN.

Each algorithm family is one instruction. Its input is an ordinary C function or table. Each has a
classical path in `qarm.h`, a check of the answer where one exists, and a `QAVAIL` feature bit.

### What the checks establish

Before returning a quantum answer, `qarm.h` checks it by calling the program's own function. When the check
fails, the library takes the classical path. A check establishes only what it tests. The rest of an answer
rests on the runtime's guarantee (docs/qarm_isa.md 6.2), which holds with the probability stated there.

| instruction | the library's check | established by the check | left to the runtime's guarantee | `W0 = 2`, the library returns 0 |
|---|---|---|---|---|
| `QSEARCH` | f(x) = 1 | x is a solution | — | none found **within the search budget** (about 4.5·√N oracle calls). A solution may still exist; with small probability one does |
| `QMIN` | cost(x) = the reported cost | the cost is x's own | that no x costs less: probability ≥ 1/2 per Dürr–Høyer run | — |
| `QCOLLISION` | x ≠ y, f(x) = f(y) | a collision | — | none found in three tries. Likely f is one-to-one, but a collision may exist |
| `QPERIOD` | f(i) = f(i + r) for i = 0…3 | r agrees with f on four inputs | that r is a period on the whole domain, and the least | none found |
| `QSIMON` | f(i) = f(i ⊕ s) for i = 0…3 | s agrees with f on four inputs | that f(x) = f(x ⊕ s) for every x (the reference runtimes verify every input) | no shift found |
| `QBV` | f agrees with s·x ⊕ c at four inputs | s agrees with f there | that f has that form everywhere | — |
| `QCOUNT`, `QAMPEST` | none | — | the error bound, with probability ≥ 8/π² | — |
| `QEVOLVE` | none | — | the error bound, which is proven (6.6) | refused |

On a plain CPU, each classical path is exhaustive. There, a 0 from `qarm_search`, `qarm_collision`,
`qarm_period` or `qarm_simon` means that no answer exists, and `qarm_min` returns the true minimum. Under a
runtime, the same 0 means only that none was found. Programs that need a definite "none" should say so or
search classically themselves: `qarm_features()` tells which instructions the runtime executes.

QAOA and quantum kernels are generators of tables for `QEXPECT` and `QCIRC` in the C library, not
instructions.

The C functions in `include/qarm.h` set `W0 = 0` before the packet. A plain CPU leaves it at 0, which
means "not executed", and the function takes the classical path. Version 1 packets (gates on a
separate quantum bank, `qarm.py`) and version 2 packets use the same frame; the runtime of each rejects
the other's.

## 3. `QSEARCH`

`f` is a function of the program: `int f(int x)`, returning 0 or 1. The runtime:

1. **builds the oracle from the machine code:** qoracle executes `f`'s instructions symbolically for an
   argument of `bits` bits, at the program's own addresses, and makes the phase oracle
   `|x⟩|0⟩ → (−1)^f(x) |x⟩|0⟩`. It is checked against `f`'s machine code on every input; that `f`
   returns only 0 or 1 is proven, or checked on every input;
2. **runs Grover's search** for an unknown number of solutions (Boyer, Brassard, Høyer, Tapp 1998):
   rounds of a random number of Grover iterations, each ending in a measurement;
3. **checks each measured answer by running `f` itself**, the same machine code, in the program. Only
   a checked answer is returned. After about 4.5·√N oracle calls without one: `W0 = 2`.

`qarm_search_how(f, bits, &x, &how)` also says which path answered: `QARM_HOW_COPROCESSOR`, `QARM_HOW_BUDGET`
(none found within the budget), `QARM_HOW_CLASSICAL` (no runtime, or it declined), or `QARM_HOW_RECHECKED`.
A program that must not count a classical answer as a quantum one uses it; `qarm_features()` only says that a
runtime is there.

`qarm_exec.py` keeps every oracle it builds, keyed by a hash of everything the build reads (f's code, the code
segment, every data segment, the width): a second QSEARCH on the same function and memory skips qoracle. With
`QARM_ORACLE_CACHE=<directory>` the oracles persist across runs (docs/qarm_oracle_study.md, section 7c).

What `f` may contain is what qoracle translates: integer arithmetic, comparisons, branches, loops,
reading constant tables. It must not call other functions or write memory, so its helpers must be
inlined (`static inline __attribute__((always_inline))`), and the build must not use vector (NEON)
instructions: build with `-O1`. At `-O2` both GCC and clang vectorize such loops. The runtime names the
first instruction it cannot translate.

### `QMIN` and `QCOUNT`

Both build their oracle from the program's own functions, as `QSEARCH` does. Both have a classical path
in the same binary: every input in turn.

- **`QMIN`** (Dürr–Høyer 1996) takes `int cost(int x)` and returns an x with the least cost.
  - qoracle builds a **compute oracle** |x⟩|0⟩ → |x⟩|cost(x)⟩ from `cost`'s machine code. Its result
    register is 32 bits and signed; when the top bits are always 0, they are dropped and the value is
    unsigned.
  - From a random x, Grover searches (BBHT) look for an x cheaper than the best so far. This stops when
    a search fails, or after 22.5·√N + 1.4·log₂²N oracle calls.
  - `qarm.h` checks the answer's cost by calling `cost`: the returned cost is x's own. That it is the least
    cannot be checked cheaply. It holds with probability at least 1/2 per Dürr–Høyer run (docs/qarm_isa.md
    6.2), not with certainty.
  - On a QPU each search's oracle is "cost(x) < t", for a threshold t: the compute oracle, a comparator
    with a constant, and uncomputation. The runtimes simulate it today.
- **`QCOUNT`** (Brassard–Høyer–Tapp 1998) takes a predicate and estimates its number of solutions M:
  - phase estimation of the Grover operator, whose eigenphases are ±2θ with sin²θ = M/N;
  - t = ⌈bits/2⌉ + 3 precision qubits, and 2ᵗ − 1 controlled Grover iterations per run;
  - one run's error bound, 2π√(M(N−M))/2ᵗ + π²N/4ᵗ, holds with probability at least 8/π² ≈ 0.81. The
    runtimes return the median of 5 runs, for which it holds with probability about 0.98.
  - The runtimes draw the outcome from its exact distribution.
- **`QAMPEST`** (amplitude estimation; Brassard, Høyer, Mosca, Tapp) takes `int g(int x)` with values in
  [0, 2ᵏ) and estimates their mean over all x, the quantum replacement for Monte Carlo sampling.
  - The mean a = E[g]/2ᵏ is the amplitude of a marked state, and phase estimation reads it with error
    about π/2ᵗ.
  - t = ⌈bits/2⌉ + 3, again the median of 5 runs. Monte Carlo needs about a(1−a)/ε² samples for the
    same error; the report gives both numbers.
  - `examples/qarm/pi.c` estimates π from the share of a 64 × 64 grid inside a quarter circle. Its result
    is 3.17 ± 0.05 from 2,555 queries, where Monte Carlo would need about 6,600 samples. The grid's
    exact value, which the plain CPU computes, is 3.1475.

`examples/qarm/partition.c` is number partitioning, the classic NP-hard QUBO, as ordinary C:

```
$ python3 qarm_exec.py partition
[qarm: QMIN imbalance, 8 bits: Durr-Hoyer with a 997-qubit, 4589-gate compute oracle (31 result bits) from imbalance's machine code: x = 195, imbalance(x) = 1, ...]
best split: {13 7 3 8} vs {9 4 11 6}: difference 1
[qarm: QCOUNT nearly_balanced, 8 bits: quantum counting with 7 precision qubits, 127 controlled Grover iterations, ...]
splits within 3 of balance: about 33 (+- 4.4; QCOUNT)
```

The plain CPU tries all 256 splits: difference 1, and 32 nearly balanced splits. Under QEMU the plugin
asks the helper for a compute oracle (`tools/qarm_oracle.py --kind compute`), and libqarm runs
Dürr–Høyer and the counting (`qarm_rt_min`, `qarm_rt_count`).

### `QPERIOD`, `QSIMON` and `QBV`

These find hidden structure in a function of the program. The oracles come from its machine code; each
answer is checked in the guest by `qarm.h`, and each has a classical path.

- **`QPERIOD`** finds the least r > 0 with f(x + r) = f(x): the core of Shor's factoring and of discrete
  logarithms.
  - Measuring f's register leaves the inputs with one value. Their quantum Fourier transform is measured.
  - The continued fractions of y/2ᵇⁱᵗˢ give candidate periods (the convergents' denominators, and small
    multiples of them). Each is checked against the oracle's values, then reduced to its least periodic
    divisor.
  - `qarm.h` checks f(i) = f(i + r) for i = 0..3.
- **`QSIMON`** finds s ≠ 0 with f(x) = f(x ⊕ s).
  - Walsh–Hadamard samples y satisfy y·s = 0. When n − 1 of them are independent over GF(2), s is in
    their null space.
  - The result is `W0 = 2` when f is one-to-one.
- **`QBV`** finds s with f(x) = s·x mod 2, with one query: H, the phase oracle, then H.

- **`QCOLLISION`** finds x ≠ y with f(x) = f(y) (Brassard–Høyer–Tapp).
  - f is evaluated classically on a random set K of N^1/3 inputs.
  - Grover's search then looks for an x outside K whose f(x) is in f(K). For a two-to-one f, that takes
    O(N^1/3) oracle calls in all, where a classical birthday search needs O(√N).
  - `qarm.h` checks x ≠ y and f(x) = f(y) by calling f. Its classical path sorts f's values.

`examples/qarm/collision.c` finds two 14-bit messages with the same 10-bit tag, a truncated FNV-1a hash
written in C, in about 26 oracle calls (413-qubit oracle).

The tag has only 10 bits, so a classical birthday search would also find a pair, after about 40 tags. The
example shows the instruction, not a speedup. The advantage needs functions whose collisions are rare,
such as two-to-one functions.

`examples/qarm/shor.c` factors 15 and 21. The period of x ↦ aˣ mod N is found from the oracle of an
ordinary C `modexp`: 6,750 qubits for 15, and 16,626 qubits for 21 (9 bits). The factors then follow
from gcd(a^(r/2) − 1, N). `examples/qarm/hidden.c` finds the shift 0x2d and the string 0x35:

```
$ python3 qarm_exec.py shor
[qarm: QPERIOD f21, 9 bits: the 16626-qubit, 59942-gate compute oracle from f21's machine code, 1 quantum query (simulated): period r = 6]
N = 21, a = 2: the period of a^x mod N is 6 -> 21 = 7 x 3
```

### `QCIRC`, `QRAND` and `QCAPS`

The algorithm instructions above take a C function. `QCIRC` is the escape hatch for everything else:
any circuit, given as data. It is still not OpenQASM. The circuit is a C table in the program's
memory, and the runtime reads it from there.

```c
typedef struct { uint8_t kind, q0, q1, q2; uint32_t reserved; double angle; } qarm_gate;   /* 16 bytes */
typedef struct { uint32_t qubits, gates; const qarm_gate *g; } qarm_circuit;

static const qarm_gate g[] = {{QARM_G_H, 0}, {QARM_G_CX, 0, 1}, {QARM_G_CX, 1, 2}};
static const qarm_circuit ghz = {3, 3, g};
uint64_t samples[1000];
qarm_run(&ghz, 1000, samples);        /* samples[s] bit q = qubit q, every qubit measured at the end */
```

- **Gates:** `X Y Z H S SDG T TDG SX RX RY RZ CX CZ SWAP CCX`, with `angle` for the rotations. For CX
  and CCX, `q0` (and `q1`) are the controls and the last qubit is the target.
- **Refused** (`W0 = 2`, `qarm_run` returns −1): an unknown kind, a qubit outside the register, or a
  multi-qubit gate that uses one qubit twice.
- **Return value of `qarm_run`:** 1 when the coprocessor ran it, 0 when the plain CPU simulated it.
  The plain CPU uses `qarm_sv.h`'s state vector, up to `QARM_VQE_MAX_QUBITS` qubits. `qarm_caps` says
  whether the coprocessor is hardware.
- **Where it runs:**
  - libqarm (and so the QEMU plugin) lowers each gate to X, H, RY, RZ, CX and CZ (`qarm_sv_lower`; CCX
    is the 15-gate Clifford+T circuit). It samples the state vector, or sends the circuit to IBM as one
    Sampler job, placed and routed on the device's lattice.
  - `qarm_exec.py` simulates with numpy, or with `--qpu` sends the circuit to the config's backend.

`QRAND` fills a buffer with bytes from 8 qubits in H, one shot per byte. `qarm_rand` returns 1 only
when the bytes are measurements on quantum hardware. A simulator's measurements are pseudo-random, and
the function says so by returning 0.

`QCAPS` describes the coprocessor: the ISA version, the feature bits, the qubits it simulates or has,
flags, and a backend name.

`examples/qarm/ghz.c` prepares a 5-qubit GHZ state and a Toffoli truth table, and draws 16 random
bytes. Each build runs it differently:

```
$ python3 qarm_exec.py -q ghz                          # the arm64 binary; the exact simulator
device: qarm_exec.py: exact simulator, 20 qubits, flags 0
GHZ(5): 00000 983, 11111 1017, other 0 of 2000 shots (on the coprocessor)
Toffoli: 00->0 100% 10->0 100% 01->0 100% 11->1 100%
$ python3 qarm_exec.py --backend preview -q ghz        # the noise model of Fez
GHZ(5): 00000 953, 11111 927, other 120 of 2000 shots (on the coprocessor)
Toffoli: 00->0 96% 10->0 98% 01->0 94% 11->1 94%
```

## 4. The runtime: `qarm_exec.py`

`python3 qarm_exec.py PROGRAM [ARGS]` runs an ordinary arm64 executable: macOS (Mach-O, as built on an
Apple Silicon Mac) or Linux (ELF, dynamically linked, PIE or not).

- **The program** is loaded at its own addresses; pointers are rebased (chained fixups, `R_AARCH64_RELATIVE`)
  and its imports bound. `main(argc, argv)` runs in Unicorn, a full 64-bit ARM emulator.
- **The C library** is served by the runtime: `printf` (the macOS and Linux variadic conventions, and
  glibc's `__printf_chk`), `puts`, `putchar`, `putc`, `fputs`, `fwrite`, `fflush`, `exit`, `strlen`,
  `memset`, `memcpy`, `stdout`, `stderr`, `__stack_chk_guard`. Any other import stops the program with its
  name (exit code 70).
- **Packets** are found by scanning the code: each v2 packet runs on the coprocessor and execution
  continues after it. A report of each quantum instruction goes to stderr (`-q`: none).
- **The coprocessor** is the runtime's exact simulator. Between oracle calls only the argument register
  is in superposition, so the state is 2^bits amplitudes; the oracle's phases come from running its
  gates on all basis inputs at once (bit planes). `QCPU_SEED=n` makes the measurements repeatable.
- **What it declines or refuses** (`docs/qarm_isa.md` 6.2, 5.4):
  - An oracle that cannot be built exactly is declined (`W0 = 0`) with the reason on stderr. Examples are
    a function that calls another, or a circuit larger than the device. The program's classical path then
    runs, which for QArmAuto is the loop as written. `--strict` stops the program instead (exit code 70),
    for a developer who wants to know.
  - An instruction whose table or buffer cannot be read or written (null, unmapped) is refused (`W0 = 2`).
    The program goes on.

## 5. On a real QPU

`QSEARCH` can run on the backends of `qcpu_run.py`, configured in `config.json` (your own file, ignored
by git; see `config.example.json`):

```
$ clang -O1 -iquote include examples/qarm/tiny_search.c -o tiny_search
$ python3 qarm_exec.py tiny_search                     # the exact simulator
$ python3 qarm_exec.py --backend preview tiny_search   # IBM's noise model of Fez, no account
[qarm: QSEARCH is_three, 2 bits on preview: noise model of fake_fez (156 qubits): 9 qubits, 2 circuits (1024 shots each, up to 155 two-qubit gates), job 5597ba3d-..., 9.9 s: x = 3, measured 1029 times of 2048 (1. most frequent answer), checked by running is_three]
Q-ARM QSEARCH: x = 3
$ python3 qarm_exec.py --qpu tiny_search               # config.json's backend: "ibm" is a real device
```

`--qpu` uses `config.json` (`--config FILE`: another one); `--backend simulator|aer|preview|ibm` overrides
its `"backend"`. With none of these, the exact simulator is used, so no run spends QPU time unless asked.

**Synchronous and asynchronous.** The simulator answers at once, so `QSEARCH` there is adaptive: BBHT
picks each round's iteration count after the previous round's answer failed the check. A QPU is
asynchronous. Each job waits in a queue, from seconds to hours, and the free plan has 10 minutes of QPU time
per 28 days. Round-by-round adaptivity would queue once per round, so on a QPU `QSEARCH` is not adaptive.
It sends **one job** holding Grover's circuit for every iteration count `j = 0 .. floor(pi/4 sqrt(2^bits))`.
The job id is reported as soon as the job is sent, so you can follow it on the IBM Quantum dashboard. The
emulated CPU waits at the packet until the job is done, as a CPU waits on a slow device. Then the measured
answers of all the circuits are pooled and checked by running `f`, most frequent first.

**Noise.** It changes which answers are measured, never what `QSEARCH` returns. `W3` is always an answer
for which the program's own `f` returned 1. If noise hides every solution, the result is `W0 = 2` (none
found), the same as for a search with no solution. A program that must tell those two cases apart can call
it again or search classically.

**Size.** The oracle is built from the function's machine code, so its qubit count is the function's
register footprint: `is_three` takes 9 qubits, Code Breaker's `consistent()` takes 1066–1120. The backend
refuses an oracle larger than the device, with the numbers (`needs 1120 qubits, fake_fez has 156: not
run`, exit code 70), before anything is submitted. In practice the limit today is depth, not width:
`is_three` already has 155 two-qubit gates after transpiling to Fez, where one CZ would do.

**Async instructions.** A program that should keep working while the QPU runs needs the asynchrony in
the instruction set, rather than hidden in the runtime.
- `QSUBMIT` takes any instruction as a `qarm_request`: the opcode, and its input registers.
- `QPOLL` reports whether the request is done. `QWAIT` waits for it.
- When the request is done, it holds the output registers, and the memory outputs are written
  (`docs/qarm_isa.md`, section 6.5).

Under QEMU with libqarm on `ibm`, `QEXPECTN` stays on the QPU while the program runs. Every other
instruction, and every instruction under `qarm_exec.py`, completes at `QSUBMIT`. On a plain CPU `W0 = 0`,
and `qarm.h` computes the batch itself. This is how CUDA-Q's `cudaq::sample_async` and Qiskit's
`job.result()` work, but at the instruction level.

## 6. VQE

The variational quantum eigensolver finds the ground-state energy of a molecule. It fits Q-ARM's split
directly. The optimizer is ordinary C on the CPU. The coprocessor prepares a parameterized state
|ψ(θ)⟩ and measures ⟨ψ(θ)|H|ψ(θ)⟩. The quantum part is data, not code: a Hamiltonian and an ansatz,
held in two tables in the program's memory.

### Instructions

| opcode | name | in | out |
|---|---|---|---|
| `0x20` | `QVLOAD` | `X1` = Hamiltonian, `X2` = ansatz | `W0` = 1 and `X3` = handle, or 2 (refused) |
| `0x21` | `QEXPECT` | `X3` = handle, `X1` = θ (doubles), `W2` = shots (0: config.json's) | `W0` = 1, `D0` = E(θ), `D1` = standard error |
| `0x22` | `QEXPECTN` | `X3` = handle, `X1` = k parameter vectors, `W2` = k, `X4` = k doubles | `W0` = 1, the k energies at `X4` |
| `0x23` | `QGRAD` | `X3` = handle, `X1` = θ, `X4` = one double per parameter | `W0` = 1, `D0` = E(θ), the gradient at `X4` |
| `0x24` | `QSESSION` | `W1` = 1 open, 0 close | `W0` = 1 |
| `0x25` | `QVSAMPLE` | `X3` = handle, `X1` = θ, `W2` = shots, `X4` = shots `uint64_t` | `W0` = 1: the outcomes of \|ψ(θ)⟩ in the Z basis at `X4` (bit q = qubit q); 2: refused |
| `0x26` | `QVFREE` | `X3` = handle | `W0` = 1 |

On a plain CPU every packet leaves `W0` = 0, and `include/qarm.h` takes the classical path. That path is
`include/qarm_sv.h`, an exact state vector in C, up to `QARM_VQE_MAX_QUBITS` qubits (default 12; link
with `-lm`). libqarm's exact backend uses the same code.

**`QVSAMPLE`** measures the prepared state itself, not an energy. It gives the answer of a QAOA or VQE run
as bitstrings. On a measured backend the ansatz circuit is transpiled once, measured in the Z basis, and
sent as one job.

`examples/qarm/maxcut_qaoa.c` is QAOA for MaxCut on the Wagner graph (8 vertices, 12 edges, largest
cut 10).
- The cost and the QAOA layers are ordinary `qarm_hamiltonian` and `qarm_ansatz` tables: ZZ terms, and
  Pauli rotations that share γ and β.
- L-BFGS optimizes ⟨C⟩ with `QGRAD`. `QVSAMPLE` then draws 1000 cuts, and the program keeps the best
  one, counting its edges in C:

```
$ python3 qarm_exec.py -q maxcut_qaoa
QAOA, 3 layers, on the quantum coprocessor: <C> = -7.6515, the expected cut 7.651
QVSAMPLE (the coprocessor's measurements): best cut 10 (11010010), in 38.1% of 1000 shots; the largest cut is 10
```

**`QGRAD`** returns the energy and its gradient, computed two ways:
- **Exact backends:** adjoint differentiation, one forward and one backward pass over the state vector,
  whatever the number of parameters. Used by the plain CPU path, libqarm and `qarm_exec.py`.
- **Measured backends:** the parameter-shift rule.
  - Each rotation is shifted on its own: by ±π/4 for a Pauli rotation, where dE/da = E(a+π/4) − E(a−π/4);
    by ±π/2 for RY and RZ, where dE/da = (E(a+π/2) − E(a−π/2))/2.
  - All the shifted energies go out in **one job**: 2R+1 energies for R rotations, so one wait in the
    queue per gradient.
  - The gradient is then summed per parameter, weighted by each rotation's `scale`.

### Time evolution: `QEVOLVE` (ISA 1.1)

`QEVOLVE` gives ⟨init| e^{iHt} O e^{−iHt} |init⟩ for up to 4096 times, with an error bound that the runtime
proves: |value − exact| ≤ `D0` for every t. The program says how accurate it needs the answer to be
(`eps`). The runtime chooses how to get there, or the program names the method and the steps itself:

```c
qarm_evolution e = {&h, &m, t, K, QARM_EV_AUTO, 0, 0, 0, 1e-6, 0, 0};   /* H, O, times, method, ..., eps */
qarm_evolve_info info;
int where = qarm_evolve(&e, out, &info);    /* 1 coprocessor, 0 this CPU, -1 refused; info.bound, .err, .steps */
```

| method | what the runtime runs | the bound `D0` |
|---|---|---|
| `QARM_EV_EXACT` | the Taylor series of e^{−iHΔ}, 40 terms, λΔ ≤ 2 | about 10⁻³⁰ and below |
| `QARM_EV_PRODUCT`, order 1, 2, 4, 6 | Lie–Trotter, Strang, Suzuki; r steps of t/r, as one table with dt as its parameter | the smaller of a norm bound and, for orders 1 and 2, the commutator bound of Childs et al. 2021 |
| `QARM_EV_QDRIFT` | N random terms per sequence, `shots` sequences | twice Campbell's diamond-norm bound, times ‖O‖ |
| `QARM_EV_AUTO` | exact on a simulator; on a QPU, the product formula with the fewest rotations whose bound meets `eps` | |

Every implementation plans with the same code: `include/qarm_sv.h` for C (libqarm, the library's classical
path), and `qarm_evolve.py` for `qarm_exec.py`.
- On libqarm's `exact` backend, the plan runs on the state vector.
- On `simulator` and `ibm`, the product formula is one ansatz table and all k times are one `QEXPECTN`
  batch, so a QPU queue is waited for once.
- With `steps = 0`, the runtime meets `eps` or refuses (`W0 = 2`). It never returns a weaker answer.

`tests/test_qarm_evolve.py` checks the bounds against the exact e^{−iHt} on random Hamiltonians. In 540 plans
the worst actual error is 0.84 of its bound, and no bound is exceeded.

`examples/qarm/quench.c` is the quench below, by `QEVOLVE`:

| request | plan | bound | the largest error, measured |
|---|---|---|---|
| the runtime's choice, eps 10⁻⁶ | exact | 1.3·10⁻³⁶ | — |
| a product formula, eps 10⁻² | Strang, 273 steps | 0.0099 | 4.6·10⁻⁶ |
| Strang, 4 steps | as asked | 2 (no useful bound) | 0.023 |

On a QPU, `QEVOLVE` runs product formulas as one circuit for all the times. Since 1.2, it also runs qDRIFT
there. qDRIFT draws `shots` random sequences (16 by default), and each sequence is one circuit with t/N as its
parameter, covering every time in its batch. The mean over the sequences is the value, and their spread,
shot noise included, is `info.err`.

### Open systems: `QLINDBLAD` (ISA 1.2)

`QLINDBLAD` evolves a density matrix under the Lindblad equation with Pauli jump operators:

  dρ/dt = −i[H, ρ] + Σₖ γₖ (Pₖ ρ Pₖ − ρ).

It returns Tr(O ρ(t)) for up to 4096 times, with a proven bound, as `QEVOLVE` does. Dephasing is Z jumps,
bit flips are X jumps, and depolarizing noise is X, Y and Z at one rate.

```c
qarm_pauli dephase[N];                      /* Z on each spin, rate gamma */
for (int i = 0; i < N; i++) dephase[i] = (qarm_pauli){0, 1ULL << i, 0.05};
qarm_hamiltonian jumps = {N, N, 0, dephase};
qarm_lindblad l = {{&h, &m, t, K, QARM_EV_AUTO, 0, 0, 0, 1e-6, 0, 0}, &jumps};
qarm_evolve_info info;
qarm_evolve_open(&l, out, &info);           /* 1 coprocessor, 0 this CPU, -1 refused */
```

| method | what runs | the bound `D0` |
|---|---|---|
| exact | the Taylor series of e^{ΔL} on the density matrix, up to 10 qubits | about 10⁻³⁶ |
| Lie–Trotter, Strang | the unitary factors, then the jump channels (1 − q)·ρ + q·PρP, on the density matrix; above 10 qubits, by trajectories that apply P with probability q | 2r·Σ_{n>p}(Λt/r)ⁿ/n!, Λ = 2λ + 2Σγ (diamond norm); for Lie–Trotter also a commutator bound |

Orders 4 and 6 are refused: their negative stages are not channels. So are negative times, since an open
system evolves forward only.

`tests/test_qarm_lindblad.py` checks every method against e^{tL} of the full Liouvillian on 30 random
equations: no bound is exceeded. `examples/qarm/decoherence.c` runs the quench from the section above on 6
spins, closed and with dephasing at two rates:

| | bound | the largest error, measured |
|---|---|---|
| closed (`QEVOLVE`), γ = 0.05 and γ = 0.5 (`QLINDBLAD`), exact | 10⁻³⁶ | — |
| γ = 0.5, Strang for eps 5·10⁻² (1090 steps) | 0.05 | 4.8·10⁻⁷ |

The reference runtimes run `QLINDBLAD` on their exact simulators. On a QPU it is refused for now.

### Dynamic circuits: `QDCIRC` (ISA 1.3)

A dynamic circuit measures qubits in the middle of the circuit and acts on the outcomes within the same shot.
The table is QCIRC's gates plus two kinds, and a condition on any gate:

```c
qarm_gate g[] = {
    {QARM_G_RY, 0, 0, 0, 0, theta},                             /* teleport qubit 0's state to qubit 2 */
    {QARM_G_H, 1}, {QARM_G_CX, 1, 2}, {QARM_G_CX, 0, 1}, {QARM_G_H, 0},
    {QARM_G_MEASURE, 0, 0}, {QARM_G_MEASURE, 1, 1},             /* qubit -> classical bit */
    {QARM_G_X, 2, 0, 0, QARM_IF_BIT(1, 1)},                     /* if c1 == 1 */
    {QARM_G_Z, 2, 0, 0, QARM_IF_BIT(0, 1)},                     /* if c0 == 1 */
};
qarm_dcircuit c = {3, 9, 2, 0, g};                              /* qubits, gates, classical bits, flags */
qarm_drun(&c, shots, registers);
```

`QARM_IF(lo, n, v)` conditions a gate on n ≤ 8 classical bits at once. A repetition code's correction is
`QARM_IF(0, 2, 3)`, for syndrome 11. `RESET` returns a qubit to |0⟩ for reuse.
[examples/qarm/feedforward.c](../examples/qarm/feedforward.c) teleports a state and runs a three-qubit
repetition code with syndrome measurements and corrections.

The runtimes:
- **On a simulator** (qarm.h's classical path, `qarm_exec.py`, libqarm's exact and simulator backends), each
  shot is one trajectory. The state vector collapses at each measurement, and the gates before the first one
  run once.
- **On IBM** (libqarm), the table becomes an OpenQASM 3 dynamic circuit: `c[k] = measure $p;`, `reset $p;`,
  and nested `if (c[k] == true) { … }` for a condition. Routing SWAPs are placed before an `if`, so they run
  in every shot. `qarm_exec.py --qpu` builds the same circuit in Qiskit (`if_test`).
- **On CUDA-Q**, the instruction is refused, so the program simulates the table itself.

#### Parity inside the shot: `PARITY` (ISA 1.4)

A condition compares a contiguous slice of classical bits with a value. Parity is not a slice: correcting on the
XOR of 3 bits takes 4 conditioned gates, of 8 bits 128, and bits that are not within 8 of each other cannot be
combined at all. `PARITY` writes the XOR of up to 53 classical bits into one classical bit, inside the shot, and
a one-bit condition reads it:

```c
qarm_gate p = QARM_PARITY(6, 0, 0x7, 0);                        /* c6 = c0 ^ c1 ^ c2 */
qarm_gate x = {QARM_G_X, 3, 0, 0, QARM_IF_BIT(6, 1), 0};        /* if c6 == 1: X on qubit 3 */
```

The mask m is the gate's `angle` (a whole number, so the table stays a constant initializer) and is shifted
left by `q1`. A program checks `QARM_F_PARITY` first: a 1.3 runtime refuses the gate kind.

[examples/qarm/ghz_dynamic.c](../examples/qarm/ghz_dynamic.c) prepares a GHZ state in constant depth: the
ancillas between neighbouring data qubits are measured at once, and data qubit j is flipped when the parity of
the first j outcomes is 1. On 5 qubits that is 4 `PARITY` gates and 4 conditioned X, against 15 conditioned X with
slices; both give all 0 or all 1 in every shot. On the Fez noise model it is 92% of the shots either way.

- **Simulators** XOR the bits of the shot's register.
- **IBM** (libqarm) gets `c[6] = c[0] ^ c[1] ^ c[2];`, OpenQASM 3's classical assignment; `qarm_exec.py --qpu`
  uses Qiskit's `store` of a bit XOR. Whether a given device runs it within the shot is the device's to say; a
  runtime that cannot MUST refuse.

### Time evolution on the 1.0 instructions: `qarm_evolve_n`

Hamiltonian simulation also works without the new instruction. `qarm_trotter` writes exp(−iHt) as an ansatz table of
second-order (symmetric) Trotter steps. Each Pauli term of H becomes a `QARM_PAULI_ROT`, and adjacent
equal terms are merged.

The rotation angles are scale × θ₀ with θ₀ = t / steps. So one table serves every time t, and k times are
k parameter vectors of one `QEXPECTN` batch: one job on a QPU.

```c
/* <O(t)> for k times from the basis state init; ops: room for about 2 * steps * terms operations */
int qarm_evolve_n(const qarm_hamiltonian *h, const qarm_hamiltonian *o, uint64_t init, const double *t, int k,
                  int steps, qarm_op *ops, uint32_t cap, double *out);
```

`examples/qarm/spin_chain.c` quenches the transverse-field Ising chain at its critical point: 8 spins,
H = −Σ ZᵢZᵢ₊₁ − Σ Xᵢ, all spins up at t = 0. It prints the magnetization for 13 times, with 4 Trotter steps
and with 32.

| backend | M(0) | M(1.0) | the error at 32 steps |
|---|---|---|---|
| plain CPU, `qarm_exec.py`, libqarm, QEMU (exact) | 1.0000 | 0.2388 | ≤ 3.4·10⁻⁴ from exp(−iHt) |
| noise model of Fez, 4 steps (53 two-qubit rotations) | 0.8177 | 0.1784 | — |
| noise model of Fez, 32 steps (834 two-qubit gates) | 0.2647 | 0.0437 | — |

The last row is the hardware's limit. At t = 0 the angles are zero, but the transpiled circuit is still
834 CZ deep, and decoherence takes most of the signal. Fewer, longer steps are the better trade on
today's devices.

### Tables (include/qarm.h)

```c
typedef struct { uint64_t x, z; double c; } qarm_pauli;   // c · P, P on qubit q: I X Z Y for (x_q, z_q) = 00 10 01 11
typedef struct { uint32_t qubits, terms; double constant; const qarm_pauli *t; } qarm_hamiltonian;
typedef struct { uint8_t kind, q0, q1, param; uint32_t reserved; double scale; uint64_t x, z; } qarm_op;
typedef struct { uint32_t qubits, params, ops, reserved; uint64_t init; const qarm_op *op; } qarm_ansatz;
```

The ansatz starts from the basis state `init` (Hartree–Fock, say) and applies `QARM_X`, `QARM_H`,
`QARM_CX`, `QARM_CZ`, `QARM_RY` and `QARM_RZ` (angle = `scale · θ[param]`). It can also apply
`QARM_PAULI_ROT`, exp(−i · scale · θ[param] · P(x, z)), which is how UCC excitations are written. Up to 64
qubits and 255 parameters.

### The C API

```c
qarm_vqe v;
qarm_vqe_load(&h, &ansatz, &v);          // 1: coprocessor, 0: classical, -1: refused
qarm_session(1);                          // reserve a QPU for the loop (no-op elsewhere)
qarm_expect_n(&v, thetas, k, energies);   // a batch: one job
double e = qarm_expect(&v, theta, &err);  // one energy and its standard error
e = qarm_grad(&v, theta, gradient);       // the energy and its gradient (QGRAD)
qarm_session(0);
qarm_vqe_free(&v);
```

### The demo: `examples/qarm/h2_vqe.c`

H₂ at 0.735 Å (STO-3G) uses the parity mapping, reduced to 2 qubits with 5 Pauli terms; the nuclear
repulsion goes in the constant. The ansatz has one parameter and one CNOT. The optimizer does four rounds
of a 17-point grid, each round finer around the lowest point. Each round is one `QEXPECTN`, so on a QPU the
whole optimization is 5 jobs: 4 batches and a final `QEXPECT`. The final energy is measured again, because
the lowest of 17 noisy values is biased low.

```
$ clang -O1 -iquote include examples/qarm/h2_vqe.c -o h2_vqe -lm
$ ./h2_vqe                                    # a plain CPU
E(-2.918398) = -1.137306 Ha; exact ground state -1.137306 Ha, difference 0.0 mHa
$ python3 qarm_exec.py h2_vqe                 # the same, from the runtime's exact simulator
$ python3 qarm_exec.py --backend preview h2_vqe
[qarm: QVLOAD: 2 qubits, 5 Pauli terms, an ansatz of 3 operations (1 two-qubit gates, 0 multi-qubit Pauli rotations) with 1 parameter; on preview: noise model of fake_fez (156 qubits): 2 measurement bases, readout correction, up to 1 two-qubit gates after transpiling]
...
$ python3 qarm_exec.py --qpu h2_vqe           # config.json: a real IBM device
```

### How energies are measured

- **Exact simulator** (the default): a state vector, synchronous, standard error 0.
- **Backends from config.json** (`simulator`, `aer`, `preview`, `ibm`):
  - At `QVLOAD` the terms are grouped greedily into qubit-wise commuting measurement bases. H₂ needs
    two: Z for `IZ`, `ZI` and `ZZ`, and X for `XX`. The circuits are transpiled once.
  - Each `QEXPECTN` is **one Sampler job**: one circuit per basis, each with all k parameter vectors.
  - On `preview` and `ibm` the job also measures all-0 and all-1 on the same physical qubits. Each
    distribution is then corrected with the per-qubit readout matrices: **readout correction** in the
    same job, at no extra trip through the queue. Turn it off with `"options": {"readout_mitigation": false}`.
  - The Sampler is used rather than the Estimator because it runs on every backend, the Open Plan
    included. The local Estimator of the noise models simulates every qubit of the device. IBM's own
    error mitigation (resilience levels, ZNE) is not used yet.
- **`QSESSION`** opens an IBM Session on `ibm`, so the optimizer's jobs skip the queue after the first.
  The Open Plan has no sessions; then each job queues on its own, and the report says so.

Measured on H₂ (`tests/test_qarm_vqe.py`):

| where | energy | from the exact value |
|---|---|---|
| plain CPU, exact simulator | −1.137306 Ha | 0 |
| noise model of Fez, 1024–4000 shots | about −1.10 to −1.13 Ha | 10–35 mHa |
| noise model of Torino, without / with readout correction | −0.967 / −1.127 Ha | 170 / 11 mHa |

Chemical accuracy is 1.6 mHa. Reaching it on hardware needs more shots and the mitigation above.

### Molecules: `tools/qarm_molecule.py` and `examples/qarm/molecule_vqe.c`

A molecule's tables come from a build-time tool. The program needs no Python:

```
$ python3 tools/qarm_molecule.py --name lih --atom "Li 0 0 0; H 0 0 1.5949" --basis sto-3g \
      --active 2,5 -o examples/qarm/lih.h
lih: 10 qubits, 275 terms, 24 parameters; E(HF) = -7.862027, E(CASCI) = -7.882176 Ha
$ clang -O1 -iquote include -iquote examples/qarm examples/qarm/molecule_vqe.c -o molecule_vqe -lm
$ ./molecule_vqe
...
VQE:           -7.882175991 Ha
exact (CASCI): -7.882175991 Ha
VQE - exact:   0.000000 mHa (chemical accuracy: 1.6 mHa)
correlation energy recovered: 100.00%
```

**The generator, step by step:**
- **Integrals.** PySCF computes them: RHF, then the active space, with `--active ELECTRONS,ORBITALS`
  and the other orbitals frozen.
- **Qubits.** The electronic Hamiltonian is mapped with Jordan–Wigner, on the same `(x, z)` bit masks
  as `qarm.h`, with alpha spin orbitals first, then beta.
- **Ansatz.** UCCSD from the Hartree–Fock state. Each excitation's T − T† is a sum of commuting Pauli
  strings, so its exponential is exactly a product of `QARM_PAULI_ROT`s, one parameter per excitation.
- **Self-checks before writing.** The qubit Hamiltonian's lowest energy, among states with the molecule's
  electron counts, must equal CASCI's to 1e-8. The Hartree–Fock state's energy must equal RHF's. The
  Pauli strings of each excitation must commute.
- **Output.** The header holds `molecule_h`, `molecule_ansatz`, `QARM_MOLECULE_E_HF` and
  `QARM_MOLECULE_E_REF`. `examples/qarm/h2.h` and `examples/qarm/lih.h` are committed.

**The optimizer.** `include/qarm_opt.h`, `qarm_minimize()`: L-BFGS on `qarm_expect` and `qarm_grad`, with
an Armijo line search. It is ordinary C with static arrays, so it also runs under `qarm_exec.py`.

| LiH at 1.5949 Å, STO-3G, (2e, 5o): 10 qubits, 24 parameters | time | VQE − CASCI |
|---|---|---|
| plain CPU (`qarm_sv.h`) | 0.05 s | 0.000000 mHa |
| libqarm, native | 0.05 s | the same output |
| QEMU with the plugin | 0.2 s | the same output |
| `qarm_exec.py` (QGRAD by adjoint differentiation in numpy) | 0.8 s | the same output |

L-BFGS converges in 9 iterations from the Hartree–Fock energy, −7.862027 Ha, recovering all of the
correlation energy in the active space. With two active electrons UCCSD is exact, so CASCI is
reachable. More electrons, as in N₂, would leave UCCSD's own small error.

**Measured energies: SPSA.** L-BFGS needs exact energies, because shot noise breaks its line search.
For measured energies `qarm_opt.h` has `qarm_spsa()`.
- **Each iteration** estimates the gradient from E(θ + c·d) − E(θ − c·d) along random directions d of ±1.
  All of an iteration's evaluations go in one `qarm_expect_n` batch, so on a QPU one iteration is one job.
- **Step size:** calibrated from a first batch, so the first step moves each parameter about 0.02.
- **Result:** the mean of the last 25 iterates, measured once more.
- **Defaults** (`QARM_SPSA_DEFAULTS`): 150 iterations, 2 directions each, probe c = 0.05. A sweep on LiH
  showed that UCCSD amplitudes need small steps: a first step of 0.05 lands 26–55 mHa away.
- **Seeded:** the random directions come from a seed, so a run is repeatable.

`molecule_vqe` picks the optimizer itself: SPSA when the first energy comes with a standard error (a
measured backend), L-BFGS otherwise. `molecule_vqe spsa N` or `lbfgs` overrides that.

| SPSA, 150 iterations | H₂ | LiH (24 parameters) |
|---|---|---|
| exact energies (plain CPU, `qarm_exec.py`) | | +0.074 mHa |
| libqarm's simulator, 4096 shots | −0.62 mHa, 0.3 s | +1.55 mHa, 7 s |
| libqarm's simulator, 65,536 shots | | −0.44 mHa, 97 s |

All are within chemical accuracy (1.6 mHa). The reported energy is itself one measurement, which is how
it can fall slightly below the exact value.

**Device noise is another matter.** On the noise model of IBM Fez, H₂'s UCCSD (4 qubits, Jordan–Wigner)
ended 315 mHa from exact after 30 SPSA iterations. The optimizer is not the problem: after Jordan–Wigner
and routing, UCCSD's Pauli rotations take dozens of CNOTs, and two-qubit errors dominate. On today's
hardware, VQE needs shallow ansätze, such as `h2_vqe`'s single-CNOT circuit (10–35 mHa on the same noise
model). The UCCSD path is for exact and shot-noise runs, and for error-corrected machines later.

`QGRAD` works on measured backends too: on H₂ (12 rotations, 25 energies in one batch), the
parameter-shift gradient from libqarm's simulator and from Aer matched the exact gradient to within 0.002
at 200,000 shots.

### Speed of the state vector, and threads

`include/qarm_sv.h` is the exact backend of the plain CPU, of libqarm and of the QEMU plugin. Five
changes make it fast:

- **Every kernel works in place, one pass over the vector.** A Pauli rotation pairs |b⟩ with
  |b ⊕ x⟩, with no copy of the state.
- **Terms of H that share an X mask share one pass.** For such a group, H's action is X^x times a
  diagonal f(b), and f does not depend on the state.
  - When the group's z masks span at most 10 dimensions over GF(2), f is a table of 2^r values indexed
    by r parities of b.
  - Otherwise f is computed once and kept, the largest groups first, within `QARM_SV_CACHE_MB`
    (default 1024).
- **A UCC excitation is one pass.** Its Pauli rotations share a parameter and an X mask, and they
  commute: a double is 8 rotations. On each pair (b, b ⊕ x) their sum is a 2×2 block, so
  exp(−iθA) is exact there. A 2^k-entry table holds the block's values, cosines and sines included.
- **The adjoint gradient** walks the same blocks backwards.
- **OpenMP.** With `-fopenmp` (libqarm's CMake turns it on when the compiler has it), every pass of
  at least `QARM_SV_PAR_MIN` = 2^15 amplitudes runs on all cores, and the sums are OpenMP reductions.
  Without it the code is the same, serial.

`tools/qarm_sv_bench.c` measures it. The times below are for one energy and its gradient, on a 2-core
cloud machine (gcc -O2 -march=native; the energies are the same to 10 digits before and after):

| molecule (tools/qarm_molecule.py) | qubits | terms, parameters | before | after, 1 core | after, 2 cores |
|---|---|---|---|---|---|
| H₂O, sto-3g, (8e, 6o) | 12 | 550, 92 | 36 ms | 6.4 ms | |
| H₂O, sto-3g, all orbitals | 14 | 1085, 140 | 245 ms | 35 ms | |
| BeH₂, sto-3g, all orbitals | 14 | 665, 204 | 317 ms | 47 ms | |
| LiH, 6-31G, (2e, 9o) | 18 | 3771, 80 | 6.5 s | 0.77 s | 0.57 s |
| LiH, 6-31G, (2e, 10o) | 20 | 5850, 99 | 41.6 s | 5.5 s | 2.8 s |

Whole VQE runs with `molecule_vqe.c` (L-BFGS on `QGRAD`, natively with libqarm):
- H₂O (14 qubits) took 32 s before and 7.7 s after on one core, 5.6 s on two. It ended 0.10 mHa from
  CASCI.
- LiH in 6-31G (18 qubits, 80 parameters) reached CASCI exactly in 18 s on two cores.

Below 2^15 amplitudes (14 qubits and fewer) a pass is too short for threads, so it stays on one core. From
there on the passes scale with the cores: 1.9× on two at 18 and 20 qubits. The speedup grows with the
core count on larger machines.

libqarm now takes up to 24 qubits: six vectors of 2^24 doubles, 768 MB. The plain-CPU path of `qarm.h`
keeps its static buffers of `QARM_VQE_MAX_QUBITS` (default 12) qubits.

Practical notes:
- **Compilers without OpenMP 3.0 run on one core.** Apple's clang has no OpenMP; with Homebrew's
  `libomp`, use `-Xpreprocessor -fopenmp -lomp`. MSVC's default OpenMP is 2.0; libqarm's CMake gives MSVC
  (Visual Studio 2019 16.9 and newer) `/openmp:llvm` instead, LLVM's OpenMP runtime, which needs
  `libomp140.x86_64.dll` (Visual Studio and its C++ redistributable have it). For other compilers it checks
  the version and falls back to serial code.
- **Threads:** `OMP_NUM_THREADS` sets them.
- **Popcount:** build with `-march=native` (or at least `-mpopcnt` on x86-64) for the hardware parity
  instruction. Without it, the 18-qubit energy takes 0.73 s instead of 0.44 s.
- **Memory:** the kept Hamiltonian factors use up to `QARM_SV_CACHE_MB` (default 1024 MB, also an
  environment variable). Groups that do not fit are computed on the fly.
- **Parameters:** an ansatz has at most 255, since the table's `param` field is one byte. N₂'s full
  valence space (315 excitations) does not fit yet.

### Checks

Noise can push an energy below the true ground state, so a measured energy cannot be checked by
re-running something, the way `QSEARCH` checks its answer. The checks are instead:
- three independent implementations of the same tables must agree: the C state vector, the runtime's
  numpy state vector, and the Qiskit circuits on Aer;
- on noisy backends, the result must fall within a tolerance of the exact value.

The exact value is available on the plain-CPU path of the same binary, for molecules small enough.

## 7. The native runtime: libqarm

(libqarm is also a shared library, `qarm.dll` / `libqarm.so` / `libqarm.dylib`, for programs in any language:
`include/qarm_lib.h` and `bindings/`. See [bindings/README.md](../bindings/README.md).)

`qarm_exec.py` emulates the ARM CPU, so a program under it runs at the speed of Unicorn plus Python.
**libqarm** (`runtime/libqarm`, C) is the other way to run the same source. The program runs natively,
at full speed, on any CPU: Apple Silicon, x86-64, ARM Linux. Its VQE calls go to a C runtime that talks
to the QPU itself, with no Python at run time.

```
$ cc -O2 -DQARM_RUNTIME -iquote include -iquote runtime/libqarm/qdmi examples/qarm/h2_vqe.c runtime/libqarm/*.c \
     -o h2_vqe -lcurl -lm -ldl
$ ./h2_vqe                                              # exact, native
$ QARM_CONFIG=config.json ./h2_vqe                      # config.json's backend: an IBM device, or one behind QDMI
$ QARM_CONFIG=config.json QARM_BACKEND=simulator ./h2_vqe
```

With CMake: `cmake -S runtime/libqarm -B build/libqarm && cmake --build build/libqarm`, then link
`qarm` (it defines `QARM_RUNTIME`). Without libcurl, add `-DQARM_NO_CURL`; the `ibm` backend is then
absent, and `qdmi` still works: it needs nothing at build time (`-ldl` on Linux before glibc 2.34).

On Windows the `ibm` backend uses WinHTTP, which is part of Windows, so nothing is installed: link `winhttp`
(CMake does; MSVC finds it by itself). `-DQARM_USE_CURL` (CMake: `-DQARM_USE_CURL=ON`) uses libcurl there instead.
WinHTTP takes the system's proxy settings.

```
> clang -O2 -DQARM_RUNTIME -iquote include -iquote runtime\libqarm\qdmi examples\qarm\h2_vqe.c runtime\libqarm\*.c -o h2_vqe.exe -lwinhttp
> .\h2_vqe.exe
```

**Three builds of one source** (`include/qarm.h`):

| build | VQE calls | where |
|---|---|---|
| plain, any compiler | the classical path: an exact state vector in the header | any CPU |
| arm64, GCC or clang | Q-ARM packets: classical on a CPU, quantum under `qarm_exec.py` | ARM, or emulated |
| `-DQARM_RUNTIME` + libqarm | libqarm: exact, simulator, ibm, qdmi or qrmi | any CPU, native |

**Backends.** libqarm reads a config file only when `QARM_CONFIG` names one, in `config.json`'s format,
so no run spends QPU time unless asked. `QARM_BACKEND` overrides the file's `"backend"`.
- `exact`, the default: a state vector, synchronous, standard error 0.
- `simulator`: the same state vector, with shots sampled in each measurement basis. `QARM_SEED` makes
  a run repeatable.
- `ibm`: IBM Quantum's REST API, over libcurl.
- `qdmi`: any device behind QDMI, the device interface of the Munich Quantum Software Stack (below).
- `qrmi`: a QPU scheduled by QRMI, the resource interface HPC centres use with Slurm (below).
- `aer` and `preview` are Qiskit and need Python: use `qarm_exec.py`.

**The `ibm` backend, step by step:**
1. **Sign in.** Exchange `ibm_token` (or `env:VAR`) for a bearer token at IBM Cloud IAM, and find the
   CRN of `instance` by name with IBM Cloud Global Search; a CRN can also be given directly. The CRN's
   region picks the API: `eu-de.quantum.cloud.ibm.com` for European devices such as Aachen.
2. **Read the device.** Its configuration and properties. Only the CZ gate set is supported: Heron
   devices such as Fez, Torino, Aachen, Marrakesh and Kingston.
3. **Transpile in C.** IBM's service runs only ISA circuits: the device's own gates, on connected
   qubits. libqarm therefore:
   - reads the device's coupling graph and errors; couplers and qubits with an error of 0.5 or more are
     left out;
   - places the circuit's qubits so that qubits which interact are neighbours, trying two kinds of
     placement and keeping the one with the fewest two-qubit gates after routing (then the lowest sum of
     CZ and readout errors):
     - on the chain of n connected qubits with the lowest errors: every order for up to 6 qubits, else
       orders grown from the circuit's interactions;
     - anywhere on the lattice: grown from the 16 best qubits (each next qubit on the free qubit nearest
       its partners), each refined by routing forwards and back three times (SABRE's placement: where
       the reversed circuit ends suits the circuit's start);
     - the best then improved by exchanging two qubits or moving one to a free neighbour.

     The placement is kept for the next circuit with the same two-qubit gates (a batch's circuits differ
     only in one-qubit gates). A circuit without two-qubit gates stays on the chain;
   - moves qubits along couplers with SWAPs when a two-qubit gate's qubits are not neighbours, choosing
     the step by the cost of the next 12 two-qubit gates. A step into a qubit no circuit qubit is on
     (still |0⟩) is a move, two CX instead of three;
   - removes pairs of equal two-qubit gates with nothing between them on their qubits (a CX followed by
     a SWAP of the same qubits leaves two CX, not four);
   - rewrites each run of gates on one pair of qubits (nothing else touching them in between) with the
     fewest CZ its 4×4 unitary needs (`qarm_resynth.c`). The count, 0 to 3, comes from the invariants of
     Shende, Bullock and Markov (2004); one-qubit rotations between that many CZ are then fitted to the
     unitary (Levenberg–Marquardt with exact derivatives), and the run is replaced only when the fit
     matches it to 1e-9. So a SWAP next to a gate on the same pair costs at most 3 CZ together. Placements
     are scored after this step;
   - writes CX as H CZ H;
   - fuses the one-qubit gates between two CZs into `rz sx rz sx rz`.

   Readout calibration measures the physical qubits the batch's circuits end on.

   The result, in CZ gates on the IBM mock (`tests/test_libqarm.py`), against Qiskit's transpiler
   (`transpile`, seed 1) on the same device:

   | circuit | CX/CZ in the circuit | libqarm: line, qubits in order (before) | line, placed | lattice | + blocks resynthesized (now) | Qiskit, level 1 | level 3 |
   |---|---|---|---|---|---|---|---|
   | `ghz_dynamic.c`, 5 qubits (9 with ancillas) | 8 | 95 | 8 | 8 | 8 | 8 | 8 |
   | `feedforward.c`, repetition code | 4 | 28 | 4 | 4 | 4 | 4 | 4 |
   | Toffoli (`ghz.c`) | 6 | 15 | 9 | 9 | 7 | 9 | 7 |
   | random U then U⁻¹, 7 qubits, any pairs | 44 | 215 | 114 | 100 | 86 | 102 | 82 |
   | `maxcut_qaoa.c`, Wagner graph, 3 layers | 72 | 297 | 199 | 186 | 180 | 138–210 | 171 |
   | `spin_chain.c`, 4 Trotter steps | 106 | 106 | 106 | 106 | 98 | 106 | 98 |

   libqarm now matches Qiskit's level 3 on four of the six circuits and is within 6% on the other two;
   level 3 also optimizes across more than two qubits and tries more routings. Resynthesis takes about
   0.1 ms per circuit of this size; more seeds (48) or passes (4) did not change the counts.
4. **Send one job per batch.** Each `QEXPECTN` batch is one Sampler job: OpenQASM 3 on physical qubits
   (`cz $12, $13;`), with every parameter vector and measurement basis, plus the two readout calibration
   circuits.
5. **Wait asynchronously.** The job's state is polled (`poll_seconds`, default 5). The samples are read
   from `data.c.samples` and readout corrected as in section 6.
6. **Sessions.** `qarm_session(1)` opens an IBM session. The Open Plan refuses sessions; then each job
   queues on its own, and the report says so.

**The `qdmi` backend.** QDMI, the Quantum Device Management Interface
([github.com/Munich-Quantum-Software-Stack/QDMI](https://github.com/Munich-Quantum-Software-Stack/QDMI)),
is the C interface between quantum software and devices in the Munich Quantum Software Stack: a driver
loads device libraries, and a client queries devices and submits jobs through one set of calls. libqarm
is a QDMI client:

1. **Load the driver.** The driver library named in `config.json` is loaded at run time (`dlopen`,
   `LoadLibrary` on Windows) and its client ABI checked (1.x). libqarm vendors QDMI's headers
   (`runtime/libqarm/qdmi`, Apache-2.0 with LLVM exception) and needs nothing else at build time.
2. **Open a session.** Set the token, if one is given, and pick the device by name or ID. With one
   device in the session, that one.
3. **Read the device.** Its sites (zones of neutral-atom devices left out), the coupling map (none
   means every pair), the operations, their fidelities per coupler and per site's measurement, and its
   program formats.
4. **Compile.** The same compiler as for IBM (`qarm_target.c`): placement, routing, two-qubit blocks
   rewritten. It emits the device's native gates, CZ or CX with rz and one of sx, ry or rx. Output is
   OpenQASM 3 on physical qubits (`$index`, the sites' QDMI indices), or OpenQASM 2 on `q[n]` when
   the device takes only that. Dynamic circuits (`QDCIRC`, `PARITY`) need OpenQASM 3; on an
   OpenQASM-2-only device they are refused with the reason.
5. **Submit.** A `QEXPECTN` batch, with its two readout calibrations, is one job of several programs,
   polled asynchronously as for IBM. Shots come back as strings.

```json
{ "backend": "qdmi",
  "options": { "driver": "/opt/mqss/lib/libqdmi_driver.so", "device": "...", "token": "env:QDMI_TOKEN" } }
```

| option | |
|---|---|
| `driver` | the QDMI driver library (required) |
| `device` | the device's name or ID; needed when the session has more than one |
| `token` | `QDMI_SESSION_PARAMETER_TOKEN`, or `env:VAR` |
| `format` | `qasm3` or `qasm2`, when the device takes both (default `qasm3`) |
| `bit_order` | how a shot's string lists the classical bits: `msb_first` (the default: c[n-1] first, as OpenQASM and Qiskit print a register) or `lsb_first`. QDMI does not say. |
| `hardware` | `true` when the device is quantum hardware; `QCAPS` reports it and `QRAND` vouches for its bytes. Default `false`. |
| `poll_seconds`, `readout_mitigation` | as for `ibm` |

**How it is tested.** `tests/test_qdmi.py` builds QDMI's own example driver from QDMI's source at the
vendored commit. The driver loads `tests/qdmi_test_device.c`, an ideal simulator behind the QDMI device
interface. Like a real device, it refuses operations it lacks, two-qubit gates on uncoupled sites, and
its one broken coupler (fidelity 0.3). Its site indices start at 100 in steps of 3, so confusing
positions with indices fails.

The tests run five device variants:
- a 4×4 grid in cz, rz and sx;
- the same grid in cx and ry;
- a line in cz and rx;
- an OpenQASM-2-only grid;
- every pair coupled.

On every variant, all 400 shots of a 7-qubit U then U⁻¹ read back the input. On top of that:
- `ghz.c` gives GHZ and Toffoli's table;
- `feedforward.c` and `ghz_dynamic.c` are right in every shot;
- `h2_vqe.c` comes within 1 mHa of the exact energy;
- an unmodified AArch64 binary runs under `qemu-aarch64` with the plugin.

It has not run on a production QDMI device yet.

**The `qrmi` backend.** QRMI, the Quantum Resource Management Interface
([github.com/qiskit-community/qrmi](https://github.com/qiskit-community/qrmi)), makes QPUs schedulable
resources on HPC systems: a Slurm job asks for a QPU, and QRMI's plugin gives the job the resource and its
session. libqarm is a QRMI client. It loads QRMI's C library (`libqrmi.so`) at run time, so nothing is
needed at build time, and:

1. **Finds the resource**: `resource` and `type` in `config.json`, or the job's (`QRMI_JOB_QPU_RESOURCES`,
   `QRMI_JOB_QPU_TYPES`). Its settings come from `settings` in `config.json` or, as QRMI reads them, from
   `<resource>_QRMI_*` in the environment.
2. **Reads the device** with `qrmi_resource_target` (IBM's configuration and properties) and compiles for
   it with the same compiler as `ibm` and `qdmi`.
3. **Acquires it once per program** (an IBM session), unless the job holds one already
   (`QRMI_JOB_ACQUISITION_TOKEN`); then the job's session is used and left open.
4. **Runs each batch as one QRMI task**, a Qiskit Sampler V2 payload of OpenQASM 3 circuits, polled
   asynchronously; dynamic circuits included.

Only QRMI's IBM resource types are taken, since they accept Sampler payloads; others are refused with the
reason. `tests/test_qrmi.py` runs QRMI's real library against the mock of IBM's API: GHZ, Toffoli's table,
dynamic circuits, routing on ibm_fez, `h2_vqe.c` within 5 mHa on ibm_fez's noise, a Slurm job's environment
with and without its session, and the AArch64 binary under QEMU. It has not run on a real QPU through QRMI
yet. Details: [README-qrmi.md](../README-qrmi.md).

**Async in C.** `qarm.h` now has an asynchronous form of `QEXPECTN` in all three builds:

```c
qarm_job *j = qarm_expect_n_async(&v, thetas, k);   // sent; on a QPU it is now in the queue
while (qarm_job_ready(j) == 0)
    do_other_work();                                 // the CPU keeps working
qarm_job_wait(j, energies, errors);                  // the results; frees the job
```

With libqarm on `ibm`, `qarm_job_ready` polls IBM once and never waits. The arm64 packet build sends the
batch with `QSUBMIT` and polls with `QPOLL`. Under QEMU on `ibm` the job is then really asynchronous; in
the other builds the batch is computed when it is sent, so the job is ready at once.

**What is not native yet.** `qarm_search` is classical in a libqarm build. Its oracle is built from the
function's machine code by qoracle, which is Python. A native `QSEARCH` needs that oracle compiled at
build time into a file next to the binary.

**Tested without an account.** `tests/ibm_mock.py` is a local stand-in for IBM's REST API. It has the
same paths, headers and JSON; the real configuration and properties of `ibm_fez` (from
qiskit-ibm-runtime's files); jobs that are Queued, then Running, then Completed. It rejects any circuit
that is not ISA for the device, and runs the rest on Aer, ideal or with Fez's calibrated gate and readout
errors. It is no proof that IBM's service accepts the same requests: that takes a run on a real device.

| `tests/test_libqarm.py` | result |
|---|---|
| native exact vs the plain build | the same output; every operation on 3 qubits to 1e-9 |
| simulator, 20000 shots | within 2 standard errors of exact |
| `ibm` via the mock, ideal, 3 qubits | ISA circuits with a SWAP (12 CZ), within 1 standard error |
| `ibm` via the mock, Fez's errors, H₂ | −1.1330 Ha (+4.3 mHa), 5 jobs in a session |
| the async program on the mock | polls the job while it is queued and running |

## 8. Q-ARM under QEMU

The third way to run a Q-ARM program, after `qarm_exec.py` (section 4) and a libqarm build (section 7):
`runtime/qemu` is a plugin for QEMU's user-mode emulator. It runs **the ordinary arm64 build**, the same
bytes that run on a plain ARM CPU and under `qarm_exec.py`, with Linux's real C library and libqarm as the
coprocessor:

```
$ aarch64-linux-gnu-gcc -O1 -iquote include examples/qarm/h2_vqe.c -o h2_vqe -lm
$ cmake -S runtime/qemu -B build/qemu -DQEMU_PLUGIN_INCLUDE=$HOME/qemu/include && cmake --build build/qemu
$ qemu-aarch64 -L /usr/aarch64-linux-gnu -plugin build/qemu/libqarm-qemu.so ./h2_vqe
$ qemu-aarch64 -plugin build/qemu/libqarm-qemu.so,config=config.json ./h2_vqe     # a real IBM device
```

`-L` points QEMU at the arm64 libraries on an x86-64 host; on an arm64 Linux host it is not needed.
The plugin's options are `config=FILE` (as `QARM_CONFIG`), `backend=exact|simulator|ibm` (as
`QARM_BACKEND`) and `quiet=on`.

**How it works.** QEMU translates the program into host code a block at a time and tells the plugin
about each block.
- The plugin instruments every `B .+32`, the first word of a packet.
- When one executes and the next word is the `QARM` magic, the plugin reads X1–X4 with
  `qemu_plugin_read_register` and the Hamiltonian and ansatz tables with `qemu_plugin_read_memory_vaddr`.
- It calls libqarm, then writes W0, X3, D0/D1 (`v0`/`v1`, or `z0`/`z1` on a CPU with SVE) and the output
  arrays back.
- The branch then skips the packet, as it does on a plain CPU.

An ordinary `B .+32` without the magic is left alone. Writing registers needs QEMU 10.1 or newer, whose
plugin API has `qemu_plugin_write_register`.

**What it adds over `qarm_exec.py`:**
- **The real C library.** `examples/qarm/vqe_from_file.c` reads its Hamiltonian with `fopen`, `fgets` and
  `sscanf`, and uses `malloc`, `qsort` and `snprintf`. It runs under QEMU; `qarm_exec.py`, with its small
  C library, stops at `fopen`.
- **Speed.** QEMU compiles the guest code instead of hooking it from Python: `h2_vqe` takes 0.04 s against
  0.47 s, and the gap grows with the program's own work.

**`QSEARCH` under QEMU** works from the guest program's own machine code. When a `QSEARCH` packet runs:
1. The plugin reads the first 32 bytes of the predicate `f` from guest memory. It runs
   `tools/qarm_oracle.py` with the program's path (`qemu_plugin_path_to_binary`), `f`'s address and those
   bytes.
2. The helper finds the load base: the one at which a function of the file has exactly these bytes. It
   lays the file's segments out there, with the program's data as it is now over them, and has qoracle
   build the phase oracle from `f`'s machine code, as `qarm_exec.py` does. It prints the gates (x, cx,
   ccx, z). The data: once per run, the helper lists the data segments (`--ranges`), and before each
   oracle the plugin reads their bytes from guest memory and hands them over (`--memory`). So `f`'s tables
   and the values it reads are those of the moment of the call, not the file's initial ones.
3. libqarm (`qarm_search.c`) runs every basis input through the reversible gates to get the oracle's
   sign, checking that each work qubit returns to 0. It then simulates Grover's search (BBHT, for an
   unknown number of answers) on the 2^bits amplitudes of the search register alone. So a 1120-qubit
   oracle costs no more than its 2^bits inputs.
4. `qarm.h` checks every answer by calling `f` in the guest: f(x) = 1. A wrong answer leads to the
   classical search. "None found" (`W0 = 2`) is returned as 0 after the search budget, without a classical
   search, so a solution may still exist.

Oracles are cached per function and the hash of the data segments' bytes: when the data change, the next
call builds a new oracle. The helper is spawned with `posix_spawn`: a `fork` from a vCPU callback
deadlocks on QEMU's RCU lock.
- `tiny_search` finds `x = 3` from a 9-qubit, 21-gate oracle.
- Code Breaker finds BYRG from `consistent()`'s 1120-qubit, 4543-gate oracle, in 0.75 s. That matches
  `qarm_exec.py`, which also takes 0.75 s.

`QAVAIL` returns the runtime's features in `W1`, read by `qarm_features()`: `QARM_F_SEARCH` (1) and
`QARM_F_VQE` (2). The plugin reports `QSEARCH` only when the helper is there (option `helper=PATH`,
default the repository's `tools/qarm_oracle.py`; option `python=` for the interpreter). Without the helper,
`tiny_search` prints `classical search`.

The helper is Python: qoracle builds the oracle once per predicate, and the program itself stays native.
The search is simulated. Sending it to an IBM device from libqarm needs Toffoli decomposition and a
multi-controlled diffusion in its transpiler; `qarm_exec.py --qpu` does that today.

**Limits.** QEMU's user mode runs Linux programs on a Linux host. On a Mac, use a Linux VM or container,
or build the program natively against libqarm (section 7).

`tests/test_qarm_qemu.py` covers:
- `h2_vqe` gives the same output as under `qarm_exec.py`, on `-cpu cortex-a57` and on `-cpu max` (SVE);
- every ansatz operation agrees to 1e-9;
- `vqe_from_file` runs under QEMU, while `qarm_exec.py` refuses it;
- `QAVAIL`'s features, and `backend=simulator`;
- without the plugin, the classical path;
- with Qiskit and libcurl, the `ibm` backend through the mock of IBM's API.

CI builds QEMU 10.2.4 once and caches it.

### Binaries built without qarm.h: `tools/qarm_patch.py`

A program does not need to be written for Q-ARM. Many programs already contain a brute-force search: a
loop that tries every candidate until a predicate accepts one, or keeps the cheapest. `tools/qarm_patch.py`
rewrites such a binary, ELF for AArch64, after it was built:

```
$ aarch64-linux-gnu-gcc -O1 examples/qarm/legacy_search.c -o legacy_search        # no qarm.h in it
$ python3 tools/qarm_patch.py legacy_search --search find_key=valid_key:12 \
                                            --min cheapest_route=route_cost:12 -o legacy_search.qarm
qarm_patch: find_key (0x17c4): QSEARCH on valid_key (0x1798), 12 bits; the instruction at 0x17c4 (stp x29, x30, [sp, #-0x20]!) moved to the trampoline at 0x22000
qarm_patch: cheapest_route (0x1818): QMIN on route_cost (0x1800), 12 bits; ...
$ qemu-aarch64 -plugin libqarm-qemu.so legacy_search.qarm
[qarm-qemu: QSEARCH valid_key, 12 bits: oracle of 92 qubits and 345 gates from the machine code; Grover (BBHT) found x = 90 with 161 oracle calls in 23 rounds (simulated: ...)]
[qarm-qemu: QMIN route_cost, 12 bits: compute oracle of 193 qubits and 758 gates (32 result bits) from the machine code; Durr-Hoyer found x = 1381, value 0, with 626 oracle calls in 8 Grover searches (simulated)]
key: 90 (valid)
cheapest route: 1381 (cost 0)
```

`--search FUNC=PRED:BITS` states that `FUNC` returns some x < 2^BITS with `PRED(x) = 1`.
`--min FUNC=COST:BITS` states that it returns an x with the least `COST(x)`. The statement is the
user's; the tool cannot prove it.

The patch adds an executable segment with one trampoline per function. `FUNC`'s first instruction
becomes a `B` to the trampoline, which:
1. saves the arguments;
2. emits the `QSEARCH` or `QMIN` packet on `PRED`;
3. checks the runtime's answer by calling `PRED`, the program's own code;
4. returns the answer.

When the packet is not executed (a plain CPU), declined, finds nothing, or the check fails, the
trampoline restores the arguments. It then runs the moved instruction and branches back into `FUNC`'s
own loop. The patched binary behaves as before on every AArch64 CPU.

The patch is careful about the prologue:
- A `BTI` or `PACIASP` landing pad stays in place. With `PACIASP` the trampoline authenticates the
  return address before it returns.
- Every branch is direct, so BTI-guarded pages need no new landing pads.
- A PC-relative first instruction is refused.

`--scan` looks for such loops in the machine code and prints the options to patch them. It looks for a
counter from 0 to 2^BITS that is passed to a leaf function, whose result either leaves the loop (a search)
or is compared with the best so far (a minimum). `--auto` patches what it finds:

```
$ python3 tools/qarm_patch.py legacy_search --scan
cheapest_route: QMIN on route_cost, 12 bits (a counter to 4096 passed to route_cost, its result compared with the best so far): --min cheapest_route=route_cost:12
find_key: QSEARCH on valid_key, 12 bits (a counter to 4096 passed to valid_key, the loop left when it returns nonzero (cbnz)): --search find_key=valid_key:12
```

The scan is a heuristic. What the function promises is still for the user to confirm: for example, that
it may return any key that matches, not only the first one.

On macOS the tool patches Mach-O. It adds a `__QARM` segment and re-signs the output ad hoc
(`codesign -s -`).

`qarm_exec.py` finds packets in every executable segment, so it runs patched binaries too.

### x86-64

The same programs build for x86-64 with gcc or clang, unchanged. `qarm.h` emits the packet behind
`JMP .+32`, with X0..X5 in RAX RDI RSI RDX RCX R8 (`docs/qarm_isa.md`, section 2.1):
- **Natively on an x86-64 PC**, every packet is jumped over and the classical paths run.
- **Under `qemu-x86_64`** with the same plugin, the instructions run. qoracle's x86-64 front end builds
  the oracles from the x86-64 machine code. Shor factors 15 and 21 from the x86-64 build's
  modular-exponentiation code, and the conformance program passes 15 of 15.
- **`tools/qarm_patch.py`** patches x86-64 ELF binaries too. After `ENDBR64` the first instructions become
  a `JMP` to the trampoline and are moved there. `--scan` finds the loops in x86-64 code.

```
$ gcc -O1 examples/qarm/legacy_search.c -o legacy_search && python3 tools/qarm_patch.py legacy_search --auto -o ls.qarm
$ ./ls.qarm                                   # natively: the original loops
$ qemu-x86_64 -plugin libqarm-qemu.so ls.qarm # QSEARCH and QMIN on the x86-64 code's oracles
```

`qarm_exec.py` stays AArch64 only.

### CUDA-Q as the coprocessor

`qarm_exec.py --backend cudaq [--cudaq-target nvidia]` (or `"backend": "cudaq"` and `"options":
{"target": …}` in the config) runs the VQE, circuit and randomness instructions on NVIDIA CUDA-Q:
- the ansatz table becomes a parameterized kernel (`make_kernel`, `exp_pauli` for Pauli rotations);
- the Hamiltonian becomes a spin operator;
- `QEXPECT`/`QEXPECTN` call `observe`, and `QVSAMPLE`/`QCIRC`/`QRAND` call `sample`. `QGRAD` uses
  parameter shifts.

The oracle instructions keep Q-ARM's own simulation. `docs/qarm_vs_cudaq.md` compares the two systems.

## 9. What is checked

`tests/test_qarm_exec.py`, in CI on Linux x86-64 (GCC cross compiler, qemu), Linux arm64 and macOS:

- the Code Breaker binary on the plain CPU (classical, `BYRG`) and under the runtime (Grover, `BYRG`);
- a second program: `printf` formats, `puts`, `putchar`, the exit code, `QAVAIL`; `QSEARCH` with several
  solutions, none, and 12 bits; the same output on the plain CPU, except `QAVAIL`;
- errors: a predicate that calls a function, a C library function the runtime lacks;
- `QMIN`, `QCOUNT`, `QPERIOD`, `QSIMON`, `QBV`, `QAMPEST` on the examples; `QCIRC`, `QRAND`, `QCAPS` on
  `ghz.c` (and, with Qiskit, on the noise model of Fez);
- with Qiskit (the export job, Linux x86-64): `tiny_search` on the noise model of Fez and through the
  `ibm` backend's local channel (the code path of a real device: one job, without the login); Code
  Breaker's oracle refused as larger than the device.

`tests/test_qarm_vqe.py`, in the same places:

- `h2_vqe` on the plain CPU and under the runtime gives the same output, with the ground state to 1e-6;
- every ansatz operation and Y terms, 3 qubits: the C path and the runtime agree to 1e-9. With Qiskit,
  the Aer energies agree with them within 5 standard errors;
- refused tables: an operation outside the register, too many qubits for the exact simulator;
- with Qiskit: `h2_vqe` on the noise model of Fez within 0.1 Ha, and through the local channel of the
  `ibm` backend (a session, 5 jobs).

`tests/test_libqarm.py`, with the host's own compiler (Linux, macOS, Windows without libcurl): the cases
in section 7. Its `ibm` part runs in the export job, which has Qiskit and libcurl.

## 10. Next

- `QEVOLVE` on a QPU with qDRIFT, as random circuits in one job; Lindblad dynamics.
- `QSEARCH` on an IBM device from libqarm, and natively without the Python helper;
- the QEMU plugin in system mode: Q-ARM as a coprocessor of a whole ARM Linux machine;
- libqarm: a first run on a real IBM device, recorded here;
  devices with the ECR gate set.
- VQE: IBM's error mitigation; more than 255 parameters per ansatz (the table's `param` field is one
  byte), for molecules such as N₂'s full valence space.
- Smaller oracles for hardware: qoracle's circuits keep the CPU's register widths, and a 2-bit compare
  becomes 12 Toffolis.
- Vector instructions in qoracle, so that `-O2` builds work.

## 11. What this is and is not

It does not make programs faster today: the classical part runs as fast as before, but a quantum
instruction is simulated, and on hardware Grover's search pays off only for large searches. What it
shows is a way for quantum computing to enter ordinary software, the way earlier processor features did:
one binary, a quantum path where a coprocessor exists, a classical path elsewhere, and an oracle that is
the program's own code, so that both paths compute the same function and each quantum answer can be
checked against it.
