# Oracle instructions

Eight instructions take an ordinary C function of the program, `int f(int x)`, and run a quantum algorithm on it.
The runtime builds the oracle from the function's **machine code**, with no source code and no second program.
Each instruction has a classical path in `qarm.h`, and a check of the answer where a cheap one exists.

| Instruction | `qarm.h` | Algorithm | Answer |
| --- | --- | --- | --- |
| `QSEARCH` | `qarm_search(f, bits, &x)` | Grover's search, unknown number of solutions (BBHT 1998) | an x with f(x) = 1 |
| `QMIN` | `qarm_min(cost, bits, &x, &v)` | Dürr–Høyer 1996 | an x with the least `cost(x)` (signed), and v |
| `QCOUNT` | `qarm_count(f, bits, &err)` | quantum counting (Brassard–Høyer–Tapp 1998) | the number of x with f(x) = 1, and an error bound |
| `QAMPEST` | `qarm_mean(g, bits, k, &err)` | amplitude estimation (Brassard–Høyer–Mosca–Tapp) | the mean of g(x) ∈ [0, 2ᵏ), and an error bound |
| `QPERIOD` | `qarm_period(f, bits, &r)` | Shor's period finding | the least r > 0 with f(x + r) = f(x) |
| `QSIMON` | `qarm_simon(f, bits, &s)` | Simon's algorithm | s ≠ 0 with f(x) = f(x ⊕ s) |
| `QBV` | `qarm_bv(f, bits, &s)` | Bernstein–Vazirani | s with f(x) = s·x mod 2 (+ a constant) |
| `QCOLLISION` | `qarm_collision(f, bits, &x, &y)` | Brassard–Høyer–Tapp | x ≠ y with f(x) = f(y) |

`bits` is the width of the input: x runs over 0 … 2^bits − 1 (1 to 31 bits in the ISA; the reference runtimes
simulate up to about 16 to 24 bits).

## What the function may contain

The oracle is built by [qoracle](https://github.com/quantag/qoracle), which executes `f`'s instructions
symbolically for an argument of `bits` bits, at the program's own addresses, and checks the circuit against
`f`'s machine code on every input. The function must be:

- **a leaf:** no calls, no system calls. Mark helpers `static inline __attribute__((always_inline))`;
- **free of stores** outside its own stack frame;
- **free of SIMD and floating point:** build with `-O1`. At `-O2` GCC and clang vectorize such loops;
- **pure:** its result depends only on x and on memory that does not change during the instruction. It may read
  constant tables and global arrays the program set before the call; the oracle is built from memory as it is
  when the instruction is issued.

It may use its own stack frame (callee-saved registers, spills, locals at constant offsets) and local arrays
read at an index computed from x. On x86-64 it must not use a jump table.

A runtime that cannot build the oracle exactly **declines** (`W0 = 0`): the program takes its classical path, and
the runtime names the first instruction it could not translate. `qarm_exec.py --strict` stops the program
instead (exit code 70), for a developer who wants to know. A runtime never runs an approximate oracle.

Two kinds of oracle are built:

- **phase oracles**, f(x) ∈ {0, 1}, |x⟩ → (−1)^f(x) |x⟩: `QSEARCH`, `QCOUNT`, `QBV`;
- **compute oracles**, |x⟩|0⟩ → |x⟩|f(x)⟩ on the low 32 bits of the result: `QMIN`, `QPERIOD`, `QSIMON`,
  `QAMPEST`, `QCOLLISION`.

## What the checks establish

Before returning a quantum answer, `qarm.h` checks it by calling the program's own function. When the check fails,
the library takes the classical path. A check establishes only what it tests:

| Instruction | The library's check | Established by the check | Left to the runtime's guarantee | `W0 = 2`, the library returns 0 |
| --- | --- | --- | --- | --- |
| `QSEARCH` | f(x) = 1 | x is a solution | — | none found **within the search budget** (about 4.5·√N oracle calls); a solution may still exist |
| `QMIN` | cost(x) = the reported cost | the cost is x's own | that no x costs less: probability ≥ 1/2 per Dürr–Høyer run | — |
| `QCOLLISION` | x ≠ y, f(x) = f(y) | a collision | — | none found in three tries; likely f is one-to-one |
| `QPERIOD` | f(i) = f(i + r), i = 0…3 | r agrees with f on four inputs | that r is a period everywhere, and the least | none found |
| `QSIMON` | f(i) = f(i ⊕ s), i = 0…3 | s agrees on four inputs | that f(x) = f(x ⊕ s) for every x (the reference runtimes verify every input) | no shift found |
| `QBV` | f agrees with s·x ⊕ c at four inputs | s agrees there | that f has that form everywhere | — |
| `QCOUNT`, `QAMPEST` | none | — | the error bound, with probability ≥ 8/π² | — |

On a plain CPU, each classical path is exhaustive: a 0 from `qarm_search`, `qarm_collision`, `qarm_period` or
`qarm_simon` means that no answer exists, and `qarm_min` returns the true minimum. Under a runtime, the same 0 means
only that none was found. A program that needs a definite "none" searches classically itself;
`qarm_features()` tells which instructions the runtime executes.

## `QSEARCH`: Grover's search

```c
int x;
if (qarm_search(is_key, 12, &x)) use(x);        /* 1: x with is_key(x) = 1;  0: none */
```

The runtime:

1. **builds the phase oracle** from `f`'s machine code, checked on every input. That `f` returns only 0 or 1 is
   proven, or checked on every input;
2. **runs Grover's search** for an unknown number of solutions: rounds of a random number of iterations, each
   ending in a measurement;
3. **checks each measured answer by running `f` itself.** Only a checked answer is returned. After about 4.5·√N
   oracle calls without one, `W0 = 2`.

`qarm_search_how(f, bits, &x, &how)` also says which path answered:

| `how` | Meaning |
| --- | --- |
| `QARM_HOW_COPROCESSOR` | QSEARCH found x |
| `QARM_HOW_BUDGET` | QSEARCH found none within its budget |
| `QARM_HOW_CLASSICAL` | no runtime, or it declined: every x in turn |
| `QARM_HOW_RECHECKED` | the coprocessor's x failed the check, so every x in turn |

A classical answer is never reported as quantum.

**Oracle cache.** `qarm_exec.py` keeps every oracle it builds, keyed by a hash of everything the build reads
(f's code, the code segment, every data segment, the width): a second `QSEARCH` on the same function and memory
skips qoracle. With `QARM_ORACLE_CACHE=<directory>` the oracles persist across runs. The QEMU plugin caches per
function and the hash of the data segments.

**On a QPU** `QSEARCH` sends one job holding Grover's circuit for every iteration count j = 0 … ⌊π/4·√(2^bits)⌋,
because adaptive rounds would queue once per round. The measured answers of all circuits are pooled and checked,
most frequent first. Noise changes which answers are measured, never what `QSEARCH` returns. An oracle larger
than the device is refused before anything is submitted. See [Backends](../runtimes/backends.md).

## `QMIN` and `QCOUNT`

**`QMIN`** takes `int cost(int x)` and returns an x with the least cost.

- qoracle builds a compute oracle |x⟩|0⟩ → |x⟩|cost(x)⟩. Its result register is 32 bits and signed; when the
  top bits are always 0, they are dropped and the value is unsigned.
- From a random x, Grover searches (BBHT) look for an x cheaper than the best so far. This stops when a search
  fails, or after 22.5·√N + 1.4·log₂²N oracle calls.
- On a QPU each search's oracle is "cost(x) < t" for a threshold t: the compute oracle, a comparator with a
  constant, and uncomputation. The runtimes simulate it today.

**`QCOUNT`** estimates the number of solutions M of a predicate:

- phase estimation of the Grover operator, whose eigenphases are ±2θ with sin²θ = M/N;
- t = ⌈bits/2⌉ + 3 precision qubits and 2ᵗ − 1 controlled Grover iterations per run;
- one run's error bound, 2π√(M(N−M))/2ᵗ + π²N/4ᵗ, holds with probability at least 8/π² ≈ 0.81. The runtimes return
  the median of 5 runs, for which it holds with probability about 0.98.

`examples/qarm/partition.c` is number partitioning, a classic NP-hard QUBO, as ordinary C:

```
$ python3 qarm_exec.py partition
[qarm: QMIN imbalance, 8 bits: Durr-Hoyer with a 997-qubit, 4589-gate compute oracle (31 result bits) from imbalance's machine code: x = 195, imbalance(x) = 1, ...]
best split: {13 7 3 8} vs {9 4 11 6}: difference 1
[qarm: QCOUNT nearly_balanced, 8 bits: quantum counting with 7 precision qubits, 127 controlled Grover iterations, ...]
splits within 3 of balance: about 33 (+- 4.4; QCOUNT)
```

The plain CPU tries all 256 splits: difference 1, and 32 nearly balanced splits.

## `QAMPEST`: the quantum replacement for Monte Carlo

`qarm_mean(g, bits, k, &err)` takes `int g(int x)` with values in [0, 2ᵏ) and estimates their mean over all x.

- The mean a = E[g]/2ᵏ is the amplitude of a marked state, and phase estimation reads it with error about
  π/2ᵗ, t = ⌈bits/2⌉ + 3, the median of 5 runs.
- Monte Carlo needs about a(1−a)/ε² samples for the same error; the report gives both numbers.

`examples/qarm/pi.c` estimates π from the share of a 64 × 64 grid inside a quarter circle: 3.17 ± 0.05 from 2,555
queries, where Monte Carlo would need about 6,600 samples. The grid's exact value, which the plain CPU computes,
is 3.1475.

## `QPERIOD`, `QSIMON` and `QBV`

These find hidden structure in a function of the program.

- **`QPERIOD`** finds the least r > 0 with f(x + r) = f(x): the core of Shor's factoring and of discrete
  logarithms. Measuring f's register leaves the inputs with one value; their quantum Fourier transform is
  measured; the continued fractions of y/2^bits give candidate periods (the convergents' denominators and small
  multiples), each checked against the oracle's values and reduced to its least periodic divisor.
- **`QSIMON`** finds s ≠ 0 with f(x) = f(x ⊕ s). Walsh–Hadamard samples y satisfy y·s = 0; when n − 1 of them are
  independent over GF(2), s is in their null space. The result is `W0 = 2` when f is one-to-one.
- **`QBV`** finds s with f(x) = s·x mod 2, with one query: H, the phase oracle, then H.

`examples/qarm/shor.c` factors 15 and 21. The period of x ↦ aˣ mod N comes from the oracle of an ordinary C
`modexp`: 6,750 qubits for 15, and 16,626 qubits for 21 (9 bits). The factors follow from gcd(a^(r/2) − 1, N).

```
$ python3 qarm_exec.py shor
[qarm: QPERIOD f21, 9 bits: the 16626-qubit, 59942-gate compute oracle from f21's machine code, 1 quantum query (simulated): period r = 6]
N = 21, a = 2: the period of a^x mod N is 6 -> 21 = 7 x 3
```

`examples/qarm/hidden.c` finds the hidden shift 0x2d (`QSIMON`) and the hidden string 0x35 (`QBV`).

## `QCOLLISION`

`qarm_collision(f, bits, &x, &y)` finds x ≠ y with f(x) = f(y) (Brassard–Høyer–Tapp):

- f is evaluated classically on a random set K of N^1/3 inputs;
- Grover's search then looks for an x outside K whose f(x) is in f(K). For a two-to-one f that takes O(N^1/3)
  oracle calls, where a classical birthday search needs O(√N);
- the classical path sorts f's values (up to 16 bits).

`examples/qarm/collision.c` finds two 14-bit messages with the same 10-bit tag (a truncated FNV-1a hash in C) in
about 26 oracle calls, with a 413-qubit oracle. A classical birthday search would also find a pair after about 40
tags: the example shows the instruction, not a speedup, which needs functions whose collisions are rare.

## How the runtimes simulate them

Between oracle calls only the argument register is in superposition, so the state is 2^bits amplitudes, however
many qubits the oracle has. The oracle's phases (or values) come from running its gates on all basis inputs at
once (bit planes), checking that every work qubit returns to 0. So a 1,120-qubit oracle costs no more than its
2^bits inputs. `QCPU_SEED=n` makes the measurements repeatable under `qarm_exec.py`.

Measured outcomes of `QCOUNT` and `QAMPEST` are drawn from their exact distributions.

| Runtime | Oracle instructions |
| --- | --- |
| `qarm_exec.py` | all eight, oracles from qoracle in-process |
| QEMU plugin with the oracle helper | all eight; the plugin runs `tools/qarm_oracle.py` (qoracle) once per function, libqarm runs the search |
| QEMU plugin without the helper | declined: the classical paths run |
| native libqarm build (`-DQARM_RUNTIME`) | classical: the oracle builder, qoracle, is Python. A native `QSEARCH` would need the oracle compiled at build time into a file next to the binary |

## Examples

| File | Instruction |
| --- | --- |
| `examples/qarm/codebreaker_search.c` | `QSEARCH`: the Code Breaker secret, 8 bits |
| `examples/qarm/tiny_search.c` | `QSEARCH` for x = 3 in 2 bits: a 9-qubit oracle, small enough for a real QPU |
| `examples/qarm/partition.c` | `QMIN` and `QCOUNT` on number partitioning |
| `examples/qarm/pi.c` | `QAMPEST`: π by amplitude estimation |
| `examples/qarm/shor.c` | `QPERIOD`: factoring 15 and 21 |
| `examples/qarm/hidden.c` | `QSIMON` and `QBV` |
| `examples/qarm/collision.c` | `QCOLLISION` on a truncated hash |
