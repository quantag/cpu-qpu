# Time evolution: `QEVOLVE` and `QLINDBLAD`

Two instructions simulate dynamics with an error bound that the runtime proves:

- **`QEVOLVE`** (ISA 1.1, the Dynamics profile): a closed system, ⟨init| e^{iHt} O e^{−iHt} |init⟩.
- **`QLINDBLAD`** (ISA 1.2, the Open profile): an open system, Tr(O ρ(t)) under the Lindblad equation.

The program says how accurate the answer must be (`eps`). The runtime chooses how to get there, or the program
names the method and the steps itself.

## `QEVOLVE`

```c
enum { QARM_EV_AUTO = 0, QARM_EV_EXACT, QARM_EV_PRODUCT, QARM_EV_QDRIFT };
typedef struct {
    const qarm_hamiltonian *h, *o;   /* H, the generator; O, the observable */
    const double *t;                 /* the k times */
    uint32_t k, method;              /* 1 <= k <= 4096; QARM_EV_* */
    uint32_t order, shots;
    uint64_t init;                   /* the initial basis state */
    double eps;                      /* the accuracy asked for; 0: 1e-3 */
    uint32_t steps, reserved;
} qarm_evolution;                                                                       /* 64 bytes */

qarm_evolution e = {&h, &m, t, K, QARM_EV_AUTO, 0, 0, 0, 1e-6, 0, 0};
qarm_evolve_info info;              /* bound, err, method, order, steps */
int where = qarm_evolve(&e, out, &info);    /* 1 coprocessor, 0 this CPU, -1 refused */
```

| Field | Meaning |
| --- | --- |
| `h`, `o` | Hamiltonian tables ([VQE tables](vqe.md#the-tables)) with the same `qubits` |
| `method` | `AUTO`: the runtime's choice. `EXACT`: exact to double precision. `PRODUCT`: a product formula. `QDRIFT`: Campbell's randomized compiler |
| `order` | `PRODUCT` only: 1 (Lie–Trotter), 2 (Strang), 4 or 6 (Suzuki), or 0 for the runtime's choice |
| `shots` | per time on a measured backend; for `QDRIFT`, the number of random sequences. 0: the runtime's default |
| `eps` | the accuracy asked for; 0 means 1e-3 |
| `steps` | 0: the fewest steps that meet `eps`. Otherwise exactly this many steps (`PRODUCT`) or samples per sequence (`QDRIFT`), and `eps` is not used |

The output: the k values, `D0` = the bound ε, `D1` = the standard error σ, `W3` = method | order << 8, `X4` = steps
(`qarm_evolve_info` holds them all).

### The methods and their bounds

| Method | What the runtime runs | The bound |
| --- | --- | --- |
| `EXACT` | the Taylor series of e^{−iHΔ}, 40 terms, λΔ ≤ 2 | about 10⁻³⁰ and below |
| `PRODUCT`, order 1, 2, 4, 6 | Lie–Trotter, Strang, Suzuki; r steps of t/r, as one table with dt as its parameter | the smaller of a norm bound and, for orders 1 and 2, the commutator bound of Childs, Su, Tran, Wiebe and Zhu (2021) |
| `QDRIFT` | N random terms per sequence, `shots` sequences | twice Campbell's diamond-norm bound, 2λ²t²/N·e^{2λ\|t\|/N}, times ‖O‖ |
| `AUTO` | exact on a simulator; on a QPU, the product formula with the fewest rotations whose bound meets `eps` | |

λ = Σ|cⱼ| over the non-identity terms of H; the observable's norm is bounded by Σ|oⱼ|.

### The guarantee

- `EXACT` and `PRODUCT`: |vᵢ − v(tᵢ)| ≤ ε for every time, apart from rounding and, on a measured backend, shot
  noise. `QDRIFT`: the mean over the random sequences is within ε.
- **With `steps = 0`, a runtime meets `eps` or refuses** (`W0 = 2`). It never returns a weaker answer.
- With `steps ≠ 0`, it uses exactly those steps and reports the bound they give, however large.
- σ is the largest standard error of the k values: from shots on a measured backend, and from the random
  sequences for `QDRIFT`. A device's own errors are not included.

`tests/test_qarm_evolve.py` checks the bounds against the exact e^{−iHt} on random Hamiltonians: in 540 plans the
worst actual error is 0.84 of its bound, and no bound is exceeded.

### Where it runs

Every implementation plans with the same code: `include/qarm_sv.h` for C (libqarm and the classical path), and
`qarm_evolve.py` for `qarm_exec.py`.

- On libqarm's `exact` backend, the plan runs on the state vector.
- On `simulator` and `ibm`, the product formula is one ansatz table and all k times are one `QEXPECTN` batch, so a
  QPU queue is waited for once.
- qDRIFT on a QPU (since 1.2): each of the `shots` random sequences (16 by default) is one circuit with t/N as its
  parameter, covering every time. The mean over the sequences is the value; their spread, shot noise included,
  is `info.err`.
- A QPU backend refuses `EXACT`.

### Example: `examples/qarm/quench.c`

| Request | Plan | Bound | Largest error, measured |
| --- | --- | --- | --- |
| the runtime's choice, eps 10⁻⁶ | exact | 1.3·10⁻³⁶ | — |
| a product formula, eps 10⁻² | Strang, 273 steps | 0.0099 | 4.6·10⁻⁶ |
| Strang, 4 steps | as asked | 2 (no useful bound) | 0.023 |

## Open systems: `QLINDBLAD`

`QLINDBLAD` evolves a density matrix under the Lindblad equation with Pauli jump operators:

  dρ/dt = −i[H, ρ] + Σₖ γₖ (Pₖ ρ Pₖ − ρ),  ρ(0) = |init⟩⟨init|.

It returns Tr(O ρ(tᵢ)) for up to 4096 times, with a proven bound, as `QEVOLVE` does. Dephasing is Z jumps, bit
flips are X jumps, and depolarizing noise is X, Y and Z at one rate.

```c
typedef struct {
    qarm_evolution e;                /* as for QEVOLVE */
    const qarm_hamiltonian *jumps;   /* the jump operators P_k, with c = the rate gamma_k */
} qarm_lindblad;                                                                        /* 72 bytes */

qarm_pauli dephase[N];                      /* Z on each spin, rate gamma */
for (int i = 0; i < N; i++) dephase[i] = (qarm_pauli){0, 1ULL << i, 0.05};
qarm_hamiltonian jumps = {N, N, 0, dephase};
qarm_lindblad l = {{&h, &m, t, K, QARM_EV_AUTO, 0, 0, 0, 1e-6, 0, 0}, &jumps};
qarm_evolve_info info;
qarm_evolve_open(&l, out, &info);           /* 1 coprocessor, 0 this CPU, -1 refused */
```

| Method | What runs | The bound |
| --- | --- | --- |
| exact | the Taylor series of e^{ΔL} on the density matrix, up to 10 qubits | about 10⁻³⁶ |
| Lie–Trotter, Strang | the unitary factors, then the jump channels (1 − q)·ρ + q·PρP on the density matrix; above 10 qubits, trajectories that apply P with probability q (`shots` of them) | 2r·Σ_{n>p}(Λt/r)ⁿ/n!, Λ = 2λ + 2Σγ (diamond norm); for Lie–Trotter also a commutator bound |

Refused, besides what `QEVOLVE` refuses:

- a null `jumps`, a qubit count different from H's, a negative or non-finite rate, a nonzero `constant` in `jumps`;
- `QDRIFT`, and orders 4 and 6: their negative stages are not channels;
- negative times: an open system evolves forward only.

The reference runtimes run `QLINDBLAD` on their exact simulators; on a QPU it is refused for now.

`tests/test_qarm_lindblad.py` checks every method against e^{tL} of the full Liouvillian on 30 random equations:
no bound is exceeded. `examples/qarm/decoherence.c` runs the quench on 6 spins, closed and with dephasing at two
rates:

| | Bound | Largest error, measured |
| --- | --- | --- |
| closed (`QEVOLVE`), γ = 0.05 and γ = 0.5 (`QLINDBLAD`), exact | 10⁻³⁶ | — |
| γ = 0.5, Strang for eps 5·10⁻² (1090 steps) | 0.05 | 4.8·10⁻⁷ |

## Without the 1.1 instructions: `qarm_evolve_n`

Hamiltonian simulation also works on the 1.0 Variational instructions. `qarm_trotter` writes exp(−iHt) as an
ansatz table of second-order Trotter steps: each Pauli term of H becomes a `QARM_PAULI_ROT`, and adjacent equal
terms are merged. The angles are scale × θ₀ with θ₀ = t / steps, so one table serves every t, and k times are k
parameter vectors of one `QEXPECTN` batch: one job on a QPU.

```c
/* <O(t)> for k times from the basis state init; ops: room for about 2 * steps * terms operations */
int qarm_evolve_n(const qarm_hamiltonian *h, const qarm_hamiltonian *o, uint64_t init, const double *t, int k,
                  int steps, qarm_op *ops, uint32_t cap, double *out);
```

`examples/qarm/spin_chain.c` quenches the transverse-field Ising chain at its critical point (8 spins,
H = −Σ ZᵢZᵢ₊₁ − Σ Xᵢ, all spins up at t = 0) and prints the magnetization for 13 times:

| Backend | M(0) | M(1.0) | Note |
| --- | --- | --- | --- |
| plain CPU, `qarm_exec.py`, libqarm, QEMU (exact), 32 steps | 1.0000 | 0.2388 | ≤ 3.4·10⁻⁴ from exp(−iHt) |
| noise model of Fez, 4 steps (53 two-qubit rotations) | 0.8177 | 0.1784 | |
| noise model of Fez, 32 steps (834 two-qubit gates) | 0.2647 | 0.0437 | decoherence takes most of the signal |

Fewer, longer steps are the better trade on today's devices. `QEVOLVE` makes that trade with a bound attached.
