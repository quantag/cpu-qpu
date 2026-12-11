# VQE, QAOA and molecules

The variational quantum eigensolver finds the ground-state energy of a molecule, and it fits the QISA split
directly:

- **The optimizer** is ordinary C on the CPU.
- **The coprocessor** prepares a parameterized state |ψ(θ)⟩ and measures ⟨ψ(θ)|H|ψ(θ)⟩.

The quantum part is data, not code: a Hamiltonian and an ansatz, held in two tables in the program's memory.
This page covers the Variational profile (opcodes 0x20–0x26), the optimizers in `qarm_opt.h`, the molecule
generator and the state-vector simulator behind the classical path.

## The instructions

| Opcode | Name | In | Out |
| --- | --- | --- | --- |
| `0x20` | `QVLOAD` | `X1` = Hamiltonian, `X2` = ansatz | `W0 = 1` and `X3` = handle, or 2 (refused) |
| `0x21` | `QEXPECT` | `X3` = handle, `X1` = θ (doubles), `W2` = shots (0: the configured default) | `W0 = 1`, `D0` = E(θ), `D1` = standard error |
| `0x22` | `QEXPECTN` | `X3` = handle, `X1` = k parameter vectors, `W2` = k, `X4` = k doubles | `W0 = 1`, the k energies at `X4` |
| `0x23` | `QGRAD` | `X3` = handle, `X1` = θ, `X4` = one double per parameter | `W0 = 1`, `D0` = E(θ), the gradient at `X4` |
| `0x24` | `QSESSION` | `W1` = 1 open, 0 close | `W0 = 1` |
| `0x25` | `QVSAMPLE` | `X3` = handle, `X1` = θ, `W2` = shots, `X4` = shots `uint64_t` | `W0 = 1`: outcomes of \|ψ(θ)⟩ in the Z basis (bit q = qubit q); 2: refused |
| `0x26` | `QVFREE` | `X3` = handle | `W0 = 1` |

On a plain CPU every packet leaves `W0 = 0`, and `qarm.h` takes the classical path: `include/qarm_sv.h`, an
exact state vector in C, up to `QARM_VQE_MAX_QUBITS` qubits (default 12; link with `-lm`). libqarm's exact
backend uses the same code with up to 24 qubits.

## The tables

```c
typedef struct { uint64_t x, z; double c; } qarm_pauli;   /* c · P; P on qubit q: I X Z Y for (x_q, z_q) = 00 10 01 11 */
typedef struct { uint32_t qubits, terms; double constant; const qarm_pauli *t; } qarm_hamiltonian;
typedef struct { uint8_t kind, q0, q1, param; uint32_t reserved; double scale; uint64_t x, z; } qarm_op;
typedef struct { uint32_t qubits, params, ops, reserved; uint64_t init; const qarm_op *op; } qarm_ansatz;
```

- **The Hamiltonian** is a sum of Pauli strings with real coefficients, plus a constant (for a molecule, the
  nuclear repulsion).
- **The ansatz** starts from the basis state `init` (Hartree–Fock, say) and applies `QARM_X`, `QARM_H`,
  `QARM_CX`, `QARM_CZ`, `QARM_RY` and `QARM_RZ` with angle = `scale · θ[param]`.
- **`QARM_PAULI_ROT`** applies exp(−i · scale · θ[param] · P(x, z)). This is how UCC excitations are written.
- Up to 64 qubits and 255 parameters (`param` is one byte).

## The C API

```c
qarm_vqe v;
qarm_vqe_load(&h, &ansatz, &v);          /* 1: coprocessor, 0: classical, -1: refused */
qarm_session(1);                          /* reserve a QPU for the loop (no-op elsewhere) */
qarm_expect_n(&v, thetas, k, energies);   /* a batch: one job */
double e = qarm_expect(&v, theta, &err);  /* one energy and its standard error */
e = qarm_grad(&v, theta, gradient);       /* the energy and its gradient (QGRAD) */
qarm_vsample(&v, theta, shots, samples);  /* bitstrings of |psi(theta)> (QVSAMPLE) */
qarm_session(0);
qarm_vqe_free(&v);
```

`qarm_expect_n_async` sends a batch and lets the program keep working: see [Asynchronous execution](async.md).

## Gradients: `QGRAD`

`QGRAD` returns the energy and its gradient, computed in one of two ways:

- **Exact backends** (the plain-CPU path, libqarm, `qarm_exec.py`): adjoint differentiation, one forward and one
  backward pass over the state vector, whatever the number of parameters.
- **Measured backends:** the parameter-shift rule.
  - Each rotation is shifted on its own: by ±π/4 for a Pauli rotation, where dE/da = E(a+π/4) − E(a−π/4); by
    ±π/2 for RY and RZ, where dE/da = (E(a+π/2) − E(a−π/2))/2.
  - All the shifted energies go out in **one job**: 2R+1 energies for R rotations, so one wait in the queue per
    gradient.
  - The gradient is summed per parameter, weighted by each rotation's `scale`.

On H₂ (12 rotations, 25 energies in one batch), the parameter-shift gradient from libqarm's simulator and from
Aer matched the exact gradient within 0.002 at 200,000 shots.

## How energies are measured

| Backend | How |
| --- | --- |
| exact simulator (the default) | a state vector, synchronous, standard error 0 |
| `simulator`, `aer`, `preview`, `ibm` | at `QVLOAD` the terms are grouped greedily into qubit-wise commuting measurement bases, and the circuits are transpiled once. Each `QEXPECTN` is **one Sampler job**: one circuit per basis, each with all k parameter vectors |

- **Readout correction.** On `preview` and `ibm` the same job also measures all-0 and all-1 on the same physical
  qubits, and each distribution is corrected with the per-qubit readout matrices, at no extra trip through the
  queue. Turn it off with `"options": {"readout_mitigation": false}`.
- **Sampler rather than Estimator:** it runs on every backend, the Open Plan included. IBM's own error mitigation
  (resilience levels, ZNE) is not used yet.
- **`QSESSION`** opens an IBM Session on `ibm`, so the optimizer's jobs skip the queue after the first. The Open
  Plan has no sessions; then each job queues on its own, and the report says so.

Measured on H₂ (`tests/test_qarm_vqe.py`):

| Where | Energy | From the exact value |
| --- | --- | --- |
| plain CPU, exact simulator | −1.137306 Ha | 0 |
| noise model of Fez, 1024–4000 shots | about −1.10 to −1.13 Ha | 10–35 mHa |
| noise model of Torino, without / with readout correction | −0.967 / −1.127 Ha | 170 / 11 mHa |

Chemical accuracy is 1.6 mHa. Reaching it on hardware needs more shots and mitigation.

## Example: H₂, `examples/qarm/h2_vqe.c`

H₂ at 0.735 Å (STO-3G), parity mapping, reduced to 2 qubits with 5 Pauli terms. The ansatz has one parameter and
one CNOT. The optimizer runs four rounds of a 17-point grid, each round finer around the lowest point. Each round
is one `QEXPECTN`, so on a QPU the whole optimization is 5 jobs. The final energy is measured again, because the
lowest of 17 noisy values is biased low.

```
$ clang -O1 -iquote include examples/qarm/h2_vqe.c -o h2_vqe -lm
$ ./h2_vqe                                    # a plain CPU
E(-2.918398) = -1.137306 Ha; exact ground state -1.137306 Ha, difference 0.0 mHa
$ python3 qarm_exec.py h2_vqe                 # the same, from the runtime's exact simulator
$ python3 qarm_exec.py --backend preview h2_vqe
[qarm: QVLOAD: 2 qubits, 5 Pauli terms, an ansatz of 3 operations (1 two-qubit gates, ...) with 1 parameter;
 on preview: noise model of fake_fez (156 qubits): 2 measurement bases, readout correction, ...]
$ python3 qarm_exec.py --qpu h2_vqe           # config.json: a real IBM device
```

`examples/qarm/vqe_from_file.c` reads the Hamiltonian from a text file (`examples/qarm/h2_terms.txt`) at run time.

## Example: QAOA, `examples/qarm/maxcut_qaoa.c`

MaxCut on the Wagner graph (8 vertices, 12 edges, largest cut 10):

- The cost and the QAOA layers are ordinary `qarm_hamiltonian` and `qarm_ansatz` tables: ZZ terms, and Pauli
  rotations that share γ and β.
- L-BFGS optimizes ⟨C⟩ with `QGRAD`. `QVSAMPLE` then draws 1000 cuts, and the program keeps the best one,
  counting its edges in C.

```
$ python3 qarm_exec.py -q maxcut_qaoa
QAOA, 3 layers, on the quantum coprocessor: <C> = -7.6515, the expected cut 7.651
QVSAMPLE (the coprocessor's measurements): best cut 10 (11010010), in 38.1% of 1000 shots; the largest cut is 10
```

The same algorithm is one call in a worksheet cell, an SQL query and JavaScript: `QAOA(cost)`, with the cost as rows
of a table. See [Optimization with QAOA](../runtimes/excel.md#optimization-with-qaoa).

## Molecules: `tools/qarm_molecule.py`

A molecule's tables come from a build-time tool, so the program itself needs no Python:

```
$ python3 tools/qarm_molecule.py --name lih --atom "Li 0 0 0; H 0 0 1.5949" --basis sto-3g \
      --active 2,5 -o examples/qarm/lih.h
lih: 10 qubits, 275 terms, 24 parameters; E(HF) = -7.862027, E(CASCI) = -7.882176 Ha
$ clang -O1 -iquote include -iquote examples/qarm examples/qarm/molecule_vqe.c -o molecule_vqe -lm
$ ./molecule_vqe
VQE:           -7.882175991 Ha
exact (CASCI): -7.882175991 Ha
VQE - exact:   0.000000 mHa (chemical accuracy: 1.6 mHa)
correlation energy recovered: 100.00%
```

What the generator does:

1. **Integrals.** PySCF computes them: RHF, then the active space given by `--active ELECTRONS,ORBITALS`, with
   the other orbitals frozen.
2. **Qubits.** Jordan–Wigner, on the same `(x, z)` bit masks as `qarm.h`, alpha spin orbitals first, then beta.
3. **Ansatz.** UCCSD from the Hartree–Fock state. Each excitation's T − T† is a sum of commuting Pauli strings,
   so its exponential is exactly a product of `QARM_PAULI_ROT`s, one parameter per excitation.
4. **Self-checks before writing.** The qubit Hamiltonian's lowest energy with the molecule's electron counts
   must equal CASCI's to 1e-8; the Hartree–Fock state's energy must equal RHF's; the Pauli strings of each
   excitation must commute.
5. **Output.** A header with `molecule_h`, `molecule_ansatz`, `QARM_MOLECULE_E_HF` and `QARM_MOLECULE_E_REF`.
   `examples/qarm/h2.h` and `examples/qarm/lih.h` are committed.

PySCF is needed only to run the generator (`pip install pyscf`).

## Optimizers: `include/qarm_opt.h`

| Function | For | How |
| --- | --- | --- |
| `qarm_minimize()` | exact energies | L-BFGS on `qarm_expect` and `qarm_grad`, with an Armijo line search |
| `qarm_spsa()` | measured energies | each iteration estimates the gradient from E(θ + c·d) − E(θ − c·d) along random ±1 directions d; all of an iteration's evaluations are one `qarm_expect_n` batch, so one job per iteration on a QPU |

Both are ordinary C with static arrays, so they also run under `qarm_exec.py`. Details of SPSA:

- **Step size:** calibrated from a first batch, so the first step moves each parameter about 0.02.
- **Result:** the mean of the last 25 iterates, measured once more.
- **Defaults** (`QARM_SPSA_DEFAULTS`): 150 iterations, 2 directions each, probe c = 0.05.
- **Seeded:** the random directions come from a seed, so a run is repeatable.

`molecule_vqe` picks the optimizer itself: SPSA when the first energy comes with a standard error, L-BFGS
otherwise. `molecule_vqe spsa N` or `molecule_vqe lbfgs` overrides that.

| LiH, STO-3G, (2e, 5o): 10 qubits, 24 parameters | Time | VQE − CASCI |
| --- | --- | --- |
| plain CPU (`qarm_sv.h`), L-BFGS | 0.05 s | 0.000000 mHa |
| libqarm, native | 0.05 s | the same |
| QEMU with the plugin | 0.2 s | the same |
| `qarm_exec.py` (adjoint gradient in NumPy) | 0.8 s | the same |
| libqarm's simulator, 4096 shots, SPSA | 7 s | +1.55 mHa |
| libqarm's simulator, 65,536 shots, SPSA | 97 s | −0.44 mHa |

**Device noise is another matter.** On the noise model of IBM Fez, H₂'s UCCSD (4 qubits, Jordan–Wigner) ended
315 mHa from exact after 30 SPSA iterations: after routing, UCCSD's Pauli rotations take dozens of CNOTs. On
today's hardware VQE needs shallow ansätze, such as `h2_vqe`'s single-CNOT circuit. The UCCSD path is for exact
and shot-noise runs, and for error-corrected machines later.

## The state vector, `include/qarm_sv.h`

It is the exact backend of the plain-CPU path, of libqarm and of the QEMU plugin.

- **In place, one pass per kernel.** A Pauli rotation pairs |b⟩ with |b ⊕ x⟩, with no copy of the state.
- **Terms of H that share an X mask share one pass.** Their diagonal factor is a small parity table when the z
  masks span at most 10 dimensions, or is computed once and kept within `QARM_SV_CACHE_MB` (default 1024).
- **A UCC excitation is one pass**, exact on each 2×2 block; the adjoint gradient walks the same blocks backwards.
- **OpenMP.** With `-fopenmp` (libqarm's CMake turns it on when the compiler has OpenMP 3.0), every pass of at
  least 2¹⁵ amplitudes runs on all cores. `OMP_NUM_THREADS` sets the threads.

One energy and its gradient (`tools/qarm_sv_bench.c`, 2-core machine, gcc -O2 -march=native):

| Molecule | Qubits | Terms, parameters | 1 core | 2 cores |
| --- | --- | --- | --- | --- |
| H₂O, sto-3g, (8e, 6o) | 12 | 550, 92 | 6.4 ms | |
| H₂O, sto-3g, all orbitals | 14 | 1085, 140 | 35 ms | |
| BeH₂, sto-3g, all orbitals | 14 | 665, 204 | 47 ms | |
| LiH, 6-31G, (2e, 9o) | 18 | 3771, 80 | 0.77 s | 0.57 s |
| LiH, 6-31G, (2e, 10o) | 20 | 5850, 99 | 5.5 s | 2.8 s |

Practical notes:

- Apple's clang has no OpenMP; with Homebrew's `libomp`, use `-Xpreprocessor -fopenmp -lomp`. MSVC has only
  OpenMP 2.0, so libqarm falls back to serial code there.
- Build with `-march=native` (or at least `-mpopcnt` on x86-64) for the hardware parity instruction.
- libqarm takes up to 24 qubits (six vectors of 2²⁴ doubles, 768 MB). The plain-CPU path of `qarm.h` keeps static
  buffers of `QARM_VQE_MAX_QUBITS` qubits.

## How results are checked

Noise can push an energy below the true ground state, so a measured energy cannot be checked by re-running
something, the way `QSEARCH` checks its answer. The checks are instead:

- three independent implementations of the same tables must agree: the C state vector, the runtime's NumPy state
  vector, and the Qiskit circuits on Aer;
- on noisy backends, the result must fall within a tolerance of the exact value, which the plain-CPU path of the
  same binary gives for molecules small enough.
