# The oracle study: benchmarks

Measurements for [docs/qarm_oracle_study.md](../../docs/qarm_oracle_study.md). They answer one question: can a
compiled classical function be reused as a quantum oracle at an acceptable engineering and circuit-resource cost?

```sh
python3 bench/qarm_oracles/instances.py   # regenerates instances.json (fixed seed; run.py checks it is current)
python3 bench/qarm_oracles/run.py         # about a minute on 2 cores; writes results/results.md and .json
python3 bench/qarm_oracles/check.py       # WP3, a few minutes; writes results/wp3.md and .json
python3 bench/qarm_oracles/cost.py        # WP4, about a minute; writes results/wp4.md and .json
python3 bench/qarm_oracles/improve.py     # WP5, a few minutes; writes results/wp5.md and .json
python3 bench/qarm_oracles/demo.py        # WP6, under a minute; writes results/wp6.md (a transcript) and .json
```

It needs qoracle (importable, e.g. `PYTHONPATH=../qoracle`), clang with the AArch64 target,
`aarch64-linux-gnu-gcc`, QEMU user mode (`QARM_QEMU`, or `qemu-aarch64` on the path) and Qiskit.

## Contents

| path | what |
|---|---|
| `instances.py`, `instances.json` | the benchmark family and its fixed instances, with reference solution counts |
| `instances_heldout.json` | WP5: 15 more instances from another seed, for evaluating an optimization |
| `predicates/bounded_subset_sum.c` | the main predicate: arithmetic, a loop, a branch |
| `predicates/equal_key.c` | a one-line predicate, for debugging circuits only |
| `predicates/unsupported.c` | predicates outside what qoracle translates: a store at an index from x, a call, floating point |
| `manual.py` | a comparison oracle assembled from Qiskit's circuit library (`WeightedAdder`, `IntegerComparator`) |
| `hand.py` | a comparison oracle written gate by gate: in-place constant adders, reused carries, borrow-chain comparison |
| `native/solve.c` | the classical baselines: the original loop (enumeration) and a dynamic program over (sum, items) |
| `predicates/semantics.c`, `semantics.py` | WP3: eight predicates on C's integer semantics, with references from the C standard |
| `equiv.py` | WP3: rewritten oracles (Clifford+T, Qiskit's IBM basis) run on a superposition, against the ideal phase state |
| `check.py` | WP3: the semantic, equivalence and behaviour checks, and a self-test that breaks gates |
| `cost.py` | WP4: the build's parts, complete searches (known M and BBHT), routing on IBM Fez's model, cold and cached runs |
| `improve.py` | WP5: qoracle's qubit reuse, before and after, on the main and held-out instances |
| `demo.py` | WP6: one executable, its hash checked, through every path (CPU, qarm_exec.py, the QEMU plugin, Fez's noise model, declines, the library) |
| `app/bss_search.c` | the application: one AArch64 executable, the instance read at run time, `qarm_search` |
| `app/unsupported_search.c` | the refusal cases through `qarm_search` |
| `run.py` | builds, checks and measures everything; the manifest of the environment |
| `results/` | the recorded output |

## The contract

**Bounded subset sum.** n weights W, a target T and a cap K. A candidate x, with bit i meaning item i is
taken, is feasible when the weights it takes sum to exactly T and it takes at most K items.

- **The search:** find any feasible x, or report that none was found.
- **None found:** under QSEARCH, "none found" means the search budget (about 4.5·√N oracle calls) ran out. It
  does not prove that no feasible x exists.
- **Which solution:** the classical path returns the first feasible x in counting order. QSEARCH returns any
  feasible x. When there are several, the two paths may give different answers, and both answers are right.

**The instances.**
- Widths 4, 6, 8, 10 and 12 bits, with three instances each: no solution, exactly one, and several.
- K = n/2.
- Weights below 2^(n/2 + 2), so that a middle target can have no solution or exactly one.
- The seed is fixed.
- Solution counts come from two independent references, which must agree: enumeration, and a dynamic program
  over (sum, items taken). These counts are ground truth for checking the results. No search path is given
  them.

## What is measured, and how it is labelled

| measurement | kind of execution |
|---|---|
| oracle qubits, gates, Toffoli count, depth | counted on the gate list (X, CNOT, Toffoli, Z), unrouted, the same way for every oracle |
| oracle check | **gate-level simulation** of the oracle on every input, as bit planes: its signs against the reference, every work qubit back to 0. For these gates this determines the whole unitary on the work-zero subspace (docs/qarm_oracle_study.md, section 3) |
| application, CPU | **CPU classical path**: the executable under QEMU without a plugin, every x in turn |
| application, QSEARCH | **gate-level oracle simulation, then amplitude-level Grover**, in qarm_exec.py. No quantum hardware, and no speed claim |
| direct-library path | the same two simulations, called from Python on the C function (qoracle), without the binary |
| native | the CPU, -O2, median of 101 runs in one process |
