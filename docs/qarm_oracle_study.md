# Reusing compiled functions as quantum oracles: the study

**Status:** WP0 to WP6 are done, as of 30 November 2026: the baseline audit, the benchmark family, the comparison
paths, correctness and semantic boundaries, the complete cost, one improvement, and the same-executable
demonstration. Section 9 answers the plan's presentation checklist. Nothing here claims a speedup. The numbers come from `bench/qarm_oracles`
([README](../bench/qarm_oracles/README.md)); the raw output is in `bench/qarm_oracles/results/` (`results.md`,
`results.json`).

**The question:** can a compiled classical function be reused as a quantum oracle at an acceptable
engineering and circuit-resource cost? **The secondary question:** what does putting quantum operations in a
binary add, beyond an ordinary library interface?

## 1. Baseline (WP0)

**Pinned revisions.**
- cpu-qpu `8a459a8` for the audit: ISA 1.4, with no change to QSEARCH since 1.0. The measurements were taken at
  `8790ca9`, which adds the benchmark and changes only QSEARCH's "none found" note.
- qoracle `8b5475e`.

**The environment, recorded in each run's manifest (`results/results.json`):**

| | |
|---|---|
| machine | Intel Xeon at 2.1 GHz, 2 cores, Linux 6.18 |
| C compilers | gcc 13.3, aarch64-linux-gnu-gcc 13.3, clang 18.1 |
| emulation | QEMU 10.2.4 user mode |
| Python packages | Python 3.13, Qiskit 2.6.2, NumPy 2.5.3, Unicorn 2.1.4, Capstone 5.0.9, LIEF 1.0.0 |
| seeds | instances 20261130, Grover `QCPU_SEED=1` |

**The smallest example reproduces.**
- `examples/qarm/tiny_search.c` (2 bits) gives x = 3 on a plain CPU, through its classical path.
- Under `qarm_exec.py` it gives x = 3 through QSEARCH, with a 9-qubit, 21-gate oracle.
- Executable SHA-256: `a0d12b3c…fbd02c8c31`.

**A defect found and fixed.** The build line in the comments of `tiny_search.c` and `codebreaker_search.c`
said `-I include`. That puts `include/stdio.h` on the system include path. That file is the quantum machine's
minimal stdio, and the build failed with it. The comments now say `-iquote include`, as the tests always
did.

## 2. What actually runs (the execution path, with the classical work)

**On a plain CPU.** `qarm_search(f, n, &x)`'s packet is skipped, and the classical path tries x = 0, 1, 2, … in
order. It returns the **first** x with f(x) = 1.

**Under `qarm_exec.py` (QSEARCH)**, in order, with the classical work of each step:

| step | what | classical work |
|---|---|---|
| 1 | read f's machine code and the program's memory as it is when the instruction is issued | — |
| 2 | qoracle builds a **compute** oracle of f (32-bit result) to find whether the result is only 0 or 1. The loop bound is derived from the code (every loop's exit folds to a constant); only where an exit depends on x is it measured by running f on every input | none when derived; else O(N) emulated runs of f |
| 3 | qoracle verifies that oracle: on every input when N ≤ 2¹⁶, it compares the circuit with f run in Unicorn | O(N) emulated runs, plus O(N·G) gate evaluations |
| 4 | if step 2 did not prove a 1-bit result, f is run on every input | O(N) emulated runs |
| 5 | qoracle builds the **phase** oracle (a second build) and verifies it as in step 3 | O(N) + O(N·G) |
| 6 | `oracle_signs`: the phase oracle's gates are run on all N basis inputs at once (bit planes), and every work qubit must return to 0. **This is a gate-level simulation of the generated circuit, not a call to f** | O(N·G) |
| 7 | BBHT (Boyer, Brassard, Høyer, Tapp) on the resulting sign vector: amplitude-level Grover, with random iteration counts and a measurement after each round | O(N) per iteration |
| 8 | each measured x is checked by running f itself. Only a checked x is returned. After about 4.5·√N oracle calls, "none found" (`W0 = 2`) | O(1) per candidate |

**What that means:**
- **No step evaluates the predicate in place of the circuit.** The signs Grover uses come from the generated
  gates (step 6).
- **Every simulated QSEARCH does Θ(N·G) classical work before Grover starts.** That is a property of
  simulating, and also of the verification in steps 3 and 5.
  - On a QPU, step 6 would not exist. Steps 2–5 would, because the oracle has to be built and should be
    checked.
  - Exhaustive verification is O(N), the same order as the classical search it would replace. Above 16 bits it
    becomes sampled (4,096 random inputs plus edge values), and only for functions without loops or tables.
  - **This alone rules out any speedup claim for the current toolchain**, independently of the quantum part.
- **The quantum circuit runs as a circuit only on the QPU path** (`--qpu`, `--backend preview`). There the
  Grover circuits are transpiled and sampled. Only very small oracles fit: `tiny_search` at 2 bits does;
  the 12-bit key check, at 92 qubits, does not.
- **The QEMU plugin builds oracles the same way**, through a Python helper (`tools/qarm_oracle.py` runs
  qoracle). So the "native" runtime path is native only for the simulation, not for building the oracle.

**Labels used in every result:**
- *CPU classical path*;
- *gate-level oracle simulation*;
- *amplitude-level Grover simulation*;
- *QPU or noise model* (none in this study yet).

## 3. Correctness: what the existing check establishes

The generated oracles use only X, CNOT, Toffoli and Z. Such a circuit maps every basis state |x, 0⟩ to
±|π(x)⟩ for some permutation π. So the per-input check of step 6 determines the oracle's whole action on the
work-zero subspace, by linearity, superpositions included: inputs unchanged, work qubits back to 0, and sign
(−1)^f(x). An extra interference test would add nothing for this gate set.

It becomes necessary once the circuit is decomposed (Clifford+T, relative-phase Toffolis) or routed to a
device. That is a different circuit, and it needs its own equivalence check. WP3 (section 7b) runs it on the
uniform superposition of the inputs. `bench/qarm_oracles/run.py` repeats step 6 itself
for every oracle it measures, against an independent reference predicate. It does not rely on qoracle's own
verification.

## 4. Capabilities and limits

| | supported | refused, with the reason named; the program's classical path answers |
|---|---|---|
| input | `int f(int x)` returning 0 or 1; 1–16 bits | more than 16 bits for QSEARCH; for qoracle, tables, or loops whose exit depends on x, beyond 16 input bits (a derived loop bound holds at any width) |
| code | integer arithmetic, comparisons, branches, loops (unrolled to a bound derived from the code, or else measured), read-only tables, the stack frame, local arrays | a store at an address that depends on x; calls the compiler does not inline; floating point and SIMD |
| ISA | AArch64; x86-64 through the QEMU plugin | others |
| when refused | `qarm_exec.py`: `W0 = 0` with the reason, and the classical path runs (`--strict` stops with exit 70) | |

**Semantic findings from WP0 and WP1.** All are observed, and all are documented now:

1. **First match against any match.** With several solutions, the classical path and QSEARCH can return
   different, correct answers (`bss4_several`: 1 against 8; `bss12_several`: 2108 against 3204). This is an
   opt-in change of semantics. QArmAuto rewrites a loop only when it is marked (docs/qarm_auto.md).
2. **"None found" is not "none exists".** QSEARCH stops after its budget. For the five no-solution instances
   it used 24 to 327 oracle calls. `qarm_exec.py`'s note now says "none found within the search budget, not
   proven none", and it names the oracle's size in that case too.
3. **Refusal is decided on the machine code, not on the C source.** A store into a `static` array that nothing
   reads is removed by the compiler, and then the function translates. `predicates/unsupported.c` therefore
   uses an array the compiler must keep.
4. **The instance becomes part of the oracle.** qoracle reads the program's memory as it is when the
   instruction is issued, so the weights and target appear as constants in the circuit. Each instance gets its
   own oracle. Any cache must be keyed by the code and the memory it reads (WP4).

## 5. The benchmark family (WP1)

**Bounded subset sum** (`bench/qarm_oracles/README.md` has the contract). The predicate has a loop, a branch,
an accumulation and two comparisons:

```c
int feasible(int x)
{
    int sum = 0, count = 0;
    for (int i = 0; i < N; i++)
        if (x >> i & 1) { sum += W[i]; count++; }
    return sum == T && count <= K;
}
```

- **Instances:** 15 of them. Widths 4, 6, 8, 10 and 12; for each, no solution, exactly one, and several.
- **Seed:** fixed.
- **Reference counts:** enumeration and a dynamic program, which agree.
- **Other predicates:** a one-line equality predicate for debugging circuits, and three refusal cases.
- **The application** (`app/bss_search.c`) reads the instance at run time. The compiler therefore cannot fold
  it, and the oracle is built from memory, as in a real program.

## 6. First measurements

Two phase oracles for each instance:
- **generated:** qoracle, from the C function (clang -O1, the instance compiled in);
- **library:** `manual.py`, assembled from Qiskit's `WeightedAdder` and `IntegerComparator`, flattened to the
  same gate set. Its multi-controlled X gates become Toffoli V-chains.

Both are counted the same way, and both are checked on every input by `run.py`. All 30 oracles pass. Unrouted,
T count at 7 per Toffoli. The "one solution" instance at each width:

| width | generated: qubits | Toffoli | depth | library: qubits | Toffoli | depth | qubits gen/lib | Toffoli gen/lib |
|---|---|---|---|---|---|---|---|---|
| 4 | 101 | 116 | 160 | 31 | 342 | 326 | 3.3 | 0.34 |
| 6 | 218 | 252 | 238 | 36 | 598 | 555 | 6.1 | 0.42 |
| 8 | 456 | 522 | 388 | 47 | 1,134 | 1,024 | 9.7 | 0.46 |
| 10 | 646 | 748 | 412 | 52 | 1,538 | 1,364 | 12.4 | 0.49 |
| 12 | 1,076 | 1,236 | 586 | 57 | 2,014 | 1,924 | 18.9 | 0.61 |

**What it shows:**
- **Qubits are where reuse costs.** The generated oracle uses 3 to 19 times the qubits of the library one, and
  the ratio grows with the width: from 101 to 1,076 qubits, against 31 to 57.
  - The reason is in the construction: every AND node gets a fresh qubit and keeps it until the final
    uncomputation, so the qubit count follows the logic size rather than the data.
  - The library oracle keeps an 11-bit sum and a 3-bit count in place.
- **Toffolis and depth favour the generated oracle**, so far. It has 0.34 to 0.61 times the Toffolis and a
  third to a half of the depth. The advantage shrinks as the width grows.
  - The library construction is not a tuned one: `WeightedAdder` with V-chains is Toffoli-heavy. A
    hand-optimized oracle (WP2) may beat both, and must be added before any conclusion about Toffolis is
    drawn.
- **The whole-application oracle is the same size.** In the application, the instance is read at run time
  and built from memory: 96–1,067 qubits, within 7% of the compiled-in instance (within 2% from 8 bits up). The compiler differs (gcc
  for the application, clang for qoracle's direct build), and the weights are loads rather than immediates.
- **WP5's likely target is visible already:** qubit reuse (freeing intermediate values as soon as they are
  dead) and narrower registers for the sum. The planned twofold reduction would be in qubits. Section 7a
  compares against a hand design: it confirms qubits as the target, and shows Toffolis are not, as this table
  suggests, an advantage.

**The application**, as one executable (SHA-256 recorded per run):
- **CPU classical path:** every answer is right, and no-solution instances report none.
- **QSEARCH under `qarm_exec.py`:** every answer is checked by a test written separately from `feasible()`.
  For no-solution instances it reports none found within the budget.
- **Time:** 0.5 to 2.2 s per run, almost all of it building and verifying the two oracles. This is software
  simulation time, not a hardware estimate.

**Refusals:**
- a store at an index from x, a call, and floating point are each declined with the instruction that caused
  it;
- each program then prints the same answer as on the CPU.

## 7. Prior work (draft matrix, to be completed in WP0.7)

| work | source of the oracle | verified against | where this study differs, if it does |
|---|---|---|---|
| ReVerC (Amy, Roetteler, Svore, CAV 2017) | Revs, a subset of F# | formal proof (F*): the circuit computes the program, and ancillas are cleaned | ReVerC is proved for all inputs; qoracle is tested, exhaustively only up to 16 bits |
| XAG-based oracle synthesis (Meuli, Soeken, De Micheli et al., ICCAD 2019, npj QI 2022) | Boolean logic networks | — | qoracle builds an XAG too, but from machine code; their T-count optimizations are not applied |
| Automatic oracle generation in Q#'s QDK (Soeken, Mykhailova 2022) | LLVM IR of Q# functions (QIR passes) | — | the closest at the IR level. The difference is machine code against compiler IR: binaries without sources, any language that compiles to AArch64 or x86-64 |
| staq with Verilog oracles (Amy, Gheorghiu 2020) | Verilog in OpenQASM | — | a hardware description language, not existing software |
| Unqomp (Paradis et al., PLDI 2021), Qrisp, Silq | quantum programs with temporaries | — | automatic uncomputation: relevant to qubit reuse (WP5), not to the source of the oracle |
| Assembly to Quantum Compiler (Haverly, Rahimi, Novotny, arXiv 2601.07706) | hand-simplified ARM assembly; loops unrolled by hand | not against a CPU | the closest at the machine-code level. qoracle takes real compiler output (branches, loops, tables, the stack) and checks it against a CPU emulator |
| Quipper's `build_circuit` (Valiron et al.) | Haskell functions | — | language level |

The contribution that may remain distinct is **real compiled machine code, verified against a CPU emulator,
reached from inside the running binary** (QSEARCH builds the oracle from the program's memory at the moment
the instruction is issued). WP0.7 still has to establish whether that claim holds. Every row above needs to be
read in full before the matrix is final.

## 7a. WP2: the comparison paths

`run.py` now also measures:
- **a hand-written oracle** (`hand.py`): in-place ripple-carry additions of constants, with carries reused
  between items and adders only as wide as the running sum needs; an equality V-chain; a borrow-chain comparison
  for count ≤ K;
- **two classical baselines** (`native/solve.c`, -O2): the original loop, and a dynamic program over (sum, items
  taken);
- **the direct-library path**: qoracle and the same simulator called from Python on the C function, with no
  binary and no packet.

All 45 oracles (three per instance) pass the independent check on every input. Every answer of every path is
checked by the reference predicate.

**Resources, the "one solution" instance at each width** (unrouted; X, CNOT, Toffoli, Z):

| width | generated: qubits | Toffoli | depth | library: qubits | Toffoli | depth | hand: qubits | Toffoli | depth | gen/hand qubits | gen/hand Toffoli |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 4 | 101 | 116 | 160 | 31 | 342 | 326 | 27 | 88 | 205 | 3.7 | 1.32 |
| 6 | 218 | 252 | 238 | 36 | 598 | 555 | 32 | 148 | 400 | 6.8 | 1.70 |
| 8 | 456 | 522 | 388 | 47 | 1,134 | 1,024 | 42 | 258 | 673 | 10.9 | 2.02 |
| 10 | 646 | 748 | 412 | 52 | 1,538 | 1,364 | 47 | 344 | 737 | 13.7 | 2.17 |
| 12 | 1,076 | 1,236 | 586 | 57 | 2,014 | 1,924 | 52 | 518 | 1,483 | 20.7 | 2.39 |

**The cost of reuse, against a competent hand design:**
- **Qubits:** 3.7× at 4 bits, growing to 20.7× at 12. This is the dominant cost, and it grows with the size of the
  logic.
- **Toffolis:** 1.3× growing to 2.4×. The earlier "fewer Toffolis than the library" result was an artefact of
  a weak baseline: Qiskit's `WeightedAdder` takes 3.9× the hand design's Toffolis.
- **Depth:** the generated oracle is the shallowest of the three (586 against 1,483 at 12 bits). It spends qubits
  to keep values side by side instead of adding into one register in sequence.
- **The trend matters more than the ratio:** both ratios grow with the width, so the gap is not a constant
  factor that tuning removes.

**Time to an answer** (software only, 12 bits; the recorded run in `results/results.md`, times vary by
about 20% between runs):

| path | time |
|---|---|
| enumeration (the original loop) | 81–207 µs |
| dynamic program | 231–236 µs |
| direct-library: oracle build and check | 0.68–0.96 s |
| direct-library: simulation and Grover | under 15 ms |
| QSEARCH: oracle builds | 1.78–2.11 s |
| QSEARCH: whole process | 2.31–2.59 s |

*(These are with the loop bound measured. qoracle now derives it, which takes one build at 12 bits from
about 0.8 s to 0.15 s, and QSEARCH's two to about 0.27 s: section 7c.)*

At these sizes enumeration beats the dynamic program, because the sums reach about 1,800. The quantum paths are
four orders of magnitude slower in software, as expected: they simulate a circuit on every input. This is not a
speed comparison and none is claimed.

**What the binary interface adds, measured against the direct-library path.** Both use the same oracle builder
and the same simulator. They give the same answers wherever there is one solution. With several solutions both
give right answers, though not always the same ones, as the random choices differ.

The packet path costs:
- **about 0.4–0.5 s per process:** Python, Unicorn and loading the ELF;
- **a second oracle build:** the runtime cannot know that f returns only 0 or 1, so it builds a 32-bit compute
  oracle first. That makes building 1.3 to 2.8 times as long as the direct path's single build;
- **NumPy's import:** about 40 ms, counted in the first simulation.

What it gives in return:
- **one artifact:** the same executable (SHA-256 recorded) runs unchanged on a plain CPU;
- **the instance from live memory:** no source file to regenerate per instance;
- **refusal falls back by itself:** an unsupported predicate takes the program's own classical path without any
  code in the caller.

The direct path needs the C source, a Python harness, and its own fallback code.

So the interface's measured contribution is deployment, not performance, as the plan anticipated. Whether that
is worth 0.4–0.5 s and a second build per call is the question WP6 answers with the same-executable demonstration.

## 7b. WP3: correctness and semantic boundaries

`bench/qarm_oracles/check.py` writes `results/wp3.md`. Every check passes.

**Semantics: machine code against meaning.** qoracle checks circuit = machine code. This checks the other link,
machine code = what the C source means.
- Eight predicates (`predicates/semantics.c`) each exercise one area:
  - the conversion to `signed char`;
  - unsigned wrap-around;
  - `/` and `%` on negative values;
  - an arithmetic right shift;
  - a switch and branches;
  - a constant table;
  - a stack array read at an index from x;
  - a product.
- Each has a Python reference written from the C standard, not from the compiler's output.
- All eight generated oracles equal their references on all 256 inputs.
- They cost 34 to 1,030 qubits. Signed division is the most expensive.
- None has undefined behaviour. The two implementation-defined operations (the conversion and the shift) are
  labelled as such.

**Equivalence after decomposition, superpositions included.** The three oracles of each "one solution" instance
(4 to 10 bits) are rewritten:
- into Clifford+T, with the standard 7-T Toffoli;
- by Qiskit into an IBM basis (rz, sx, x, cx) at optimization levels 0 and 1.

Each rewritten circuit is run on the uniform superposition of its inputs, with work qubits at 0. Its final state
must overlap the ideal phase state Σ(−1)^f(x)|x⟩|0⟩/√N to 1e-9. A global phase is allowed.

The simulation is sparse, so its size follows the inputs (2ⁿ entries), not the 1,076 qubits. Two things keep it
small:
- **Gate order.** Qiskit writes its result in an order that interleaves independent Toffolis, and the state then
  explodes. `equiv.reorder` runs the same circuit in another valid order that closes each superposition first.
- **Windows.** Up to 6 bits every whole circuit is checked. From 8 bits some whole circuits still outgrow the
  limit (2^(n+10) entries) and are reported as not checked. Every circuit is also transpiled in windows of 12
  gates and checked that way. That checks every gate's translation and every optimization inside a window,
  though not those across windows.

**The result:** of the 60 forms at 4 to 10 bits, 50 were checked, and all 50 equal the phase oracle (overlap
≥ 1 − 2·10⁻¹³). The other ten are whole circuits at 8 and 10 bits, too large to check.

**The check catches errors.** Four deliberately broken circuits are all caught:
- a T gate removed (overlap 0.924);
- one rz on a superposed qubit off by 0.001 rad (overlap 1 − 1.25·10⁻⁷);
- an sx removed (0.707);
- a CNOT removed in the windowed form (0.5).

An rz error on a qubit in a basis state changes only the global phase. That is undetectable, and it is no error.

**A note on method.** For any circuit, checking every basis input with complex amplitudes and one common phase is
equivalent to the superposition check, by linearity. The superposition form is used because it is one run and
one number.

**Behaviour of the application.** One finding was fixed.

- **The finding.** `qarm_search` could not tell its caller which path answered. When the runtime declined (an
  unsupported predicate, an unavailable backend), the program saw "QSEARCH claimed" and got a classical answer.
  The plan's rule that a CPU fallback must not count as a quantum execution was not enforceable from the
  program.
- **The fix.** `qarm_search_how(f, bits, &x, &how)` reports the path that gave the answer:
  - `QARM_HOW_COPROCESSOR`;
  - `QARM_HOW_BUDGET`: none found within the budget;
  - `QARM_HOW_CLASSICAL`: no runtime, or it declined;
  - `QARM_HOW_RECHECKED`: the coprocessor's answer failed f, so every x in turn.

  It is library-level: no new instruction, and the same packet. `qarm_search` is unchanged. Both applications
  print the reported path.
- **Checked:**
  - first match against any match (`bss4_several`: 1 on the CPU, 8 under QSEARCH; `bss12_several`: 2108 and
    3204; all feasible);
  - no solution: "QSEARCH (budget)";
  - three unsupported predicates: "by the classical path";
  - an unavailable backend (a device model that does not exist): declined, and the classical path answers.
    `--strict` exits with 70.

The `QARM_HOW_RECHECKED` path cannot be reached with a correct runtime, because the oracle is verified. It is
not yet tested.

## 7c. WP4: the complete cost

`bench/qarm_oracles/cost.py` writes `results/wp4.md`. Software and resource counts only: no hardware, so the
submission, queue and device-execution terms of the cost model are not measured.

**Building the generated oracle**, its parts timed inside qoracle (median of 5; 12 bits, one solution), with the
loop bound measured (first run) and derived from the code (qoracle now):

| part | measured bound | | derived bound | |
|---|---|---|---|---|
| compiling the C file | 34 ms | 4% | 29 ms | 19% |
| the loop bound | 640 ms: f run on all 4,096 inputs in the CPU emulator | 80% | part of translation | — |
| translation: symbolic execution, the logic network, the circuit | 21 ms | 3% | 10 ms | 7% |
| verification: the circuit against the emulator on all 4,096 inputs | 108 ms | 13% | 110 ms | 74% |
| total | 805 ms | | 149 ms | |

- **The loop bound comes from the code.** qoracle unrolls until every path has returned. This loop runs N
  times, N a constant, so every exit folds to a constant and the bound (11 jumps back) holds for every input.
  The O(N) measurement is gone; the circuit is the same (1,076 qubits, 1,255 Toffolis). Where an exit depends
  on x, qoracle still measures.
- **What remains is one pass over every input**, the verification: 74% of the build at 12 bits. It grows
  fourfold per two bits (2.0 ms at 4 bits, 110 ms at 12). Above 16 bits it samples 4,096 inputs, and with a
  derived bound the translation is exact for every input (spec 5.5.2), so qoracle and `qcpucc` now accept
  such loops at any width: a 20-bit instance (random weights 1–100, K = 7) builds in 0.2 s: bound 19, derived; 1,383 qubits with reuse,
  2,738 Toffolis; 4,096 sampled inputs checked.
- **QSEARCH builds twice** (section 2, step 2): 0.27–0.28 s at 12 bits (1.6–1.8 s with the measured bound).
- **Memory is small.** Peak resident memory is 107 MB, of which 83 MB is the Python process with qoracle loaded.

**A complete search.**
- One iteration is the oracle plus a diffuser: an n-input multi-controlled Z, built as a Toffoli V-chain on work
  qubits the oracle already has.
- **Known M is a separate condition.** It uses the true number of solutions, which the runtime does not know:
  k = ⌊π/4θ⌋ iterations, and enough runs to reach 95%.
- **Unknown M is BBHT as the runtime runs it**, over 400 seeds.
- 12 bits, one solution:

| | known M | BBHT (unknown M) |
|---|---|---|
| oracle calls | 50, one run (success 1.000) | mean 78, median 72, 95th percentile 161 |
| classical checks of a candidate | 1 | mean 19 |
| success | 1.000 | 1.000 within the budget (400 of 400) |
| Toffolis in all: hand oracle | 26,850 | 41,783 (mean) |
| Toffolis in all: generated | 62,750 | 97,648 |
| Toffolis in all: library | 101,650 | 158,183 |

- **Solution instances:** every one, at every width, found its answer within the budget in all 400 runs.
- **No-solution instances:** every run spent the whole budget, 313 oracle calls on average at 12 bits, and
  reported none found.
- **Not knowing M costs about 1.6× the oracle calls** of the textbook schedule. Its 95th percentile is 3.2×.

**On a device.** One Grover iteration of each oracle was routed onto IBM Fez's model: 156 qubits, heavy hex, CZ.
Qiskit, level 1, seed 1.

- **The generated oracle does not fit from 6 bits:** 218 qubits against the device's 156. At 4 bits it fits,
  and routing multiplies its two-qubit gates by 5.15. The compact oracles' factor is 2.7–3.0, because spreading
  over 106 qubits of a heavy-hex lattice costs SWAPs.
- **The hand oracle at 12 bits:** 15,025 CZ gates and depth 27,275 per iteration. The 50 iterations of a known-M
  search come to about 750,000 CZ. That is far beyond what runs reliably on present devices. These widths are a
  resource study, not a hardware proposal.
- Transpiling one iteration takes 0.04–0.6 s.

**Executing the application, cold and cached.** `qarm_exec.py` now caches oracles: in the process, and across
processes when `QARM_ORACLE_CACHE` names a directory.
- **The key** is a SHA-256 hash of everything the build reads: f's code, the code segment, every data segment
  as it is when the instruction is issued, and the width.
- **The key is conservative.** A change to any of those bytes, even to a global f never reads, builds anew. A
  finer key needs qoracle to report which addresses f reads.

| 12 bits, one solution | cold | warm (cached) |
|---|---|---|
| oracle | 0.28 s, built and verified (1.79 s with the measured bound) | 2.9 ms, from the cache |
| simulation on every input | 45 ms | 48 ms |
| Grover | 6.0 ms | 6.9 ms |
| the whole process | 0.70 s (2.27 s with the measured bound) | 0.45 s |

The warm process is mostly Python, Unicorn and loading the ELF (about 0.4 s). Answers are the same cold and warm.
A cached oracle is valid only while every byte in its key is unchanged. A new instance at the same addresses is a
different key, and it builds.

**The cost model**, per term, for the application at 12 bits (one solution) under `qarm_exec.py`:

| term | here | notes |
|---|---|---|
| T_prepare | about 3 ms | reading and hashing the program's memory |
| T_translate | about 40 ms | two builds' symbolic execution and circuits; no compiling: the machine code is already in memory |
| T_verify_oracle | about 0.22 s | two builds' verification, O(N) (1.5 s when the loop bound was measured too); 0 with the cache |
| T_compile | 0.2 s per iteration on Fez's model (hand oracle) | only for a device; the generated oracle does not fit |
| T_submit_and_transfer, T_queue | not measured | no hardware |
| T_execute | 45 ms + 6 ms | software: every input simulated, then Grover. A device would run about 78 iterations' circuits instead |
| T_check_result | about 19 runs of f | microseconds |
| T_fallback | 0 here | when declined: the classical path, 81–207 µs at 12 bits |

**Fallback and refusal frequency.**
- None of the 15 benchmark instances was declined.
- The three unsupported predicates were declined three times out of three (WP2, WP3).

## 7d. WP5: one improvement, qubit reuse

**The bottleneck.** Qubits were the dominant cost:
- WP2: 3.7× to 20.7× a hand design;
- WP4: the generated oracle stops fitting a 156-qubit device at 6 bits.

The cause was the construction: every AND and XOR node of the logic network got a qubit of its own and kept it
until the final uncomputation.

**The mechanism** (qoracle `build(..., reuse=True)`, qoracle 1f7e794). Two rewrites, neither of which adds a
Toffoli:
- **An XOR in place.** An XOR node is computed into the qubit of one of its operands, when nothing reads that
  operand afterwards. Input qubits qualify too: the uncomputation restores them.
- **An AND folded into its XOR.** An AND node read only by one XOR node sends its Toffoli straight into that XOR's
  qubit, and needs no qubit of its own.

The circuit returned is verified itself, not only the plain construction it came from (`check_reuse`):
- after its compute gates, each output's qubit holds the CPU-verified value;
- after all its gates, every work qubit is 0 and every input is unchanged.

qoracle's tests check this on 172 oracles per architecture, and confirm that a deliberately broken circuit is
caught.

**Before and after, the same settings** (`bench/qarm_oracles/improve.py`, `results/wp5.md`):
- the 15 instances the study was developed on;
- **15 held-out instances** from a second seed (`instances_heldout.json`), which were not looked at while the
  change was made;
- the eight semantic predicates of WP3.

| | before | after |
|---|---|---|
| qubits, main instances | 91–1,081 | 57–636: **36–41% fewer** |
| qubits, held-out instances | 103–1,007 | 65–591: **35–41% fewer** |
| qubits, semantic predicates | 34–1,030 | 32–697: 6–35% fewer |
| Toffolis | — | **unchanged**, on every oracle |
| depth | — | 5–11% lower |
| qubits / hand design, one-solution instances | 3.7–20.7 | **2.4–12.2** (held out: 2.4–11.4) |
| fits IBM Fez (156 qubits) | up to 4 bits | **up to 6 bits** |
| one Grover iteration on Fez at 4 bits | 4,449 CZ | 3,369 CZ (24% fewer) |
| checks | | every oracle right on every input; rewritten forms (Clifford+T, Qiskit's IBM basis in windows) equal on a superposition at 4 and 6 bits |

**The result against the plan's target.**
- **It falls short of the 2× target:** 1.6–1.7× fewer qubits on this family. On qoracle's general test functions
  the saving is larger: 57% fewer qubits from AArch64 code and 71% from x86-64.
- **It holds on held-out instances,** within a point of the main set, because it depends on the shape of the
  logic, not on the instance.
- **It costs nothing in Toffolis.**
- **The gap to the hand design still grows with the width:** 12.2× at 12 bits. What remains is values that are
  still live: adder carries and the comparison chain.
- Closing that gap needs real pebbling: uncomputing intermediate values early and recomputing them later. That
  trades Toffolis for qubits, and it is the next step if qubits remain the target.

**Routing.** Routing still adds SWAPs: the routing factor is 4.1–5.0 against 2.7–3.0 for the hand design. The
generated oracle's values are spread out, so each Toffoli's operands are often far apart on the heavy-hex lattice.

**Adopted on the runtime's QPU path** (WP6): `qarm_exec.py --qpu` builds with reuse and says so in its report.
- **Simulation keeps the plain construction:** it runs every input as bit planes, and its cost follows the gate
  count, not the qubits.
- **The QEMU helper is unchanged.** It only simulates.

## 7e. WP6: one executable, every path

`bench/qarm_oracles/demo.py` writes `results/wp6.md`: a transcript to show when a live run is not possible.
- **The executable.** One AArch64 Linux executable, `app/bss_search.c`, built once. Its SHA-256 is recorded and
  checked before every run.
- **The instance.** `bss4_one`, read by the program from its command line. The answer must be 4, and the program
  checks every answer with code written separately from the predicate.

| path | what runs | the program reports | answer |
|---|---|---|---|
| 1. a CPU, no runtime | QEMU without a plugin (on an AArch64 machine, natively) | classical | 4, checked |
| 2. `qarm_exec.py` | QSEARCH: a 96-qubit, 377-gate oracle from the machine code in memory, simulated exactly | QSEARCH | 4, checked |
| 3. QEMU with the Q-ARM plugin | the native runtime, the same oracle (96 qubits, 377 gates) from the same helper | QSEARCH | 4, checked |
| 4a. `--qpu` on IBM Fez's noise model | the QPU path with qubit reuse: Grover circuits on 65 qubits, too large to simulate with noise on this machine. The runtime declines, naming the failure | classical | 4, checked |
| 4b. `--qpu`, the 2-bit example | the same path, end to end: 9 qubits, two circuits, 1,000 shots each | — | x = 3, measured in 988 of 2,000 shots |
| 5a. three unsupported predicates | declined with the instruction that caused it | "by the classical path" | each right |
| 5b. a backend that does not exist | declined | classical | 4, checked |
| 6. the direct-library path | qoracle and the same simulator from Python, no binary | — | 4, checked |

**A defect was found and fixed while building it.** On the QPU path, a backend that could not run the circuits
(here: out of memory) stopped the program with a traceback. It is now a refusal: `W0 = 0`, and the classical path
answers, as was done for QDCIRC in ISA 1.4. Path 4a is that case: a successful CPU fallback after the QPU path
failed. Thanks to `qarm_search_how` (WP3) the program reports it as classical, not as QSEARCH.

**What the packet interface adds** over the direct-library path:
- **the same file works without a runtime**, and its classical path is unchanged;
- **the instance is the program's own memory**, with no source file to generate for each instance;
- **an unsupported predicate is declined, and the program says so**, rather than raising an error in a harness.

**What it costs:** 0.64 s per answer at 4 bits against 0.10 s. The difference is a process (Python, Unicorn,
loading the ELF) and a second oracle build. A runtime that stays resident, or the oracle cache across runs
(WP4: 0.48 s at 12 bits), takes most of that back. **Same executable** means the same architecture and a
compatible OS and ABI, as the plan says: this file runs on AArch64 Linux, natively or under QEMU, and not on
x86-64.

**No physical hardware was used** (the plan makes it optional, and IBM is out of scope here). Path 4b is a noise
model, not a device.

## 8. Next

- **WP2:** done (section 7a).
- **WP3:** done (section 7b). Open: whole-circuit checks above 6 bits need a stronger method (a decision
  diagram, or a per-Toffoli proof of Qiskit's rewriting); routed circuits are WP4's.
- **WP4:** done (section 7c).
- **WP5:** done (section 7d), with qubit reuse. Still open from the candidates:
  - **more qubits:** pebbling (uncompute live values early, recompute later; costs Toffolis) and narrower
    registers for values whose range is known, such as the sum;
  - **build time:** done. qoracle derives the loop bound from the code; a build at 12 bits is 149 ms instead of
    805 ms, and loops whose bound is derived are accepted above 16 bits. What remains O(N) is verification;
    above 16 bits it samples, which is sound for the translation only when there are no tables and the bound is
    derived. Next on this line: a proof (SAT) of table ranges and of input-dependent bounds, or the run-time
    guards of spec 5.5.2.
- **WP6:** done (section 7e).
- **For a talk:** a hardware feasibility run of the 2-bit example (plan, WP6 optional), and the prior-work matrix
  read in full (section 7).
- **Effort records** are meaningful only if a person records them. The manual oracles here are written by an
  AI assistant, so the study reports their resources but makes no claim about the effort they took.

## 9. The plan's presentation checklist

| | status |
|---|---|
| One research question has a measured answer | **Yes.** Reusing a compiled predicate as an oracle works, and is verified on every input. On the main benchmark the cost against a hand design is, at 12 bits, 12.2× the qubits (20.7× before WP5) and 2.4× the Toffolis. Both ratios grow with the width, with lower depth. |
| A nontrivial compiled predicate end to end | **Yes.** Bounded subset sum (a loop, a branch, an accumulation, two comparisons) from an executable that reads its instance at run time, through four runtime paths (7e) |
| A fair resource comparison of generated and manual oracles | **Yes.** A hand design and a Qiskit-library design, the same gate set, the same counting, every oracle checked on every input (7a). The hand oracles were written by an AI assistant, so no effort claim is made. |
| Correctness includes cleanup and phase behaviour | **Yes.** Work qubits back to 0 and signs equal to an independent reference on every input; rewritten forms equal on a superposition; broken gates caught (7b) |
| Classical baselines include a problem-specific method | **Yes.** Enumeration and a dynamic program (7a). Both are 10⁴× faster than any simulated path, and no speed claim is made. |
| Preprocessing and verification costs are visible | **Yes.** Verification, one O(N) pass, is 74% of a build at 12 bits; a second pass, the measured loop bound, was 80% until the bound was derived from the code; cold and cached (7c) |
| Interface contribution separated from the oracle builder | **Yes.** The direct-library path uses the same builder and simulator. The interface adds deployment and fallback, not speed (7a, 7e). |
| Raw data and reproduction instructions | **Yes.** `bench/qarm_oracles/results/*.json`, the manifests, and a command per work package |
| Where the method fails or becomes impractical | **Yes.** It does not fit a 156-qubit device above 6 bits, even with reuse. Routing multiplies two-qubit gates by 4–5. Exhaustive verification stops at 16 bits. Stores at computed addresses, calls and floating point are refused (4, 7c, 7d). |

**The plan's conclusion that applies** (its section 5): *reuse of compiled predicates has a measured convenience
and resource trade-off*, with *a specific compiler improvement* (qubit reuse, 36–41% fewer qubits at no Toffoli
cost) making a defined subset more tractable. Neither is an acceleration claim. A keynote would need a broader
argument than one benchmark family.

