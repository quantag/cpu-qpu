# C API

All headers are in `include/`. They are header-only C (C99), usable from C++ as well.

| Header | For |
| --- | --- |
| `qarm.h` | the Q-ARM instructions with their classical paths |
| `qarm_isa.h` | the ISA's constants and table layouts (normative, self-contained) |
| `qarm_sv.h` | the exact state vector: the classical path of VQE, circuits, dynamic circuits, evolution |
| `qarm_opt.h` | optimizers: L-BFGS and SPSA |
| `qarm_auto.h` | `QARM_AUTO`, `QARM_ESTIMATE`, `qarm_auto_error()` for the QArmAuto pass |
| `qarm_rt.h` | libqarm's entry points (used by `qarm.h` with `-DQARM_RUNTIME`) |
| `qarm.inc` | assembler macros for [Q-ARM v1](../qarm/v1.md) |
| `runtime/qcpu.h` | `__qcpu__` functions for qcpucc ([qcpucc](../quantum-cpu/qcpucc.md)) |
| `runtime/qpu_dll.h` | the quantum CPU as a library ([DLL](../quantum-cpu/dll.md)) |

## `qarm.h`: discovery

| Function | Returns |
| --- | --- |
| `int qarm_available(void)` | 1 under a runtime, 0 on a plain CPU (`QAVAIL`) |
| `int qarm_features(void)` | the runtime's feature bits; 0 on a plain CPU |
| `int qarm_caps(qarm_capabilities *caps)` | `QCAPS`: version, features, qubits, flags, backend name |

## `qarm.h`: oracle instructions

The function argument `f` / `cost` / `g` is an `int (*)(int)` that meets the
[function-operand rules](isa.md#operands). On a plain CPU each call takes its classical path.

| Function | Instruction | Returns |
| --- | --- | --- |
| `int qarm_search(f, bits, int *x)` | `QSEARCH` | 1 and x with f(x) = 1 (checked); 0: none found (on a CPU: none exists; on the coprocessor: within the budget of about 4.5·√N calls) |
| `int qarm_search_how(f, bits, int *x, int *how)` | `QSEARCH` | as `qarm_search`, and which path answered: `QARM_HOW_COPROCESSOR`, `QARM_HOW_BUDGET`, `QARM_HOW_CLASSICAL`, `QARM_HOW_RECHECKED` |
| `int qarm_min(cost, bits, int *x, int *value)` | `QMIN` | an x with the least signed cost, and its cost (checked); least with probability ≥ 1/2 on the coprocessor |
| `long qarm_count(f, bits, double *err)` | `QCOUNT` | the number of x with f(x) = 1, and its error bound (0 when counted classically) |
| `double qarm_mean(g, bits, int k, double *err)` | `QAMPEST` | the mean of g(x) ∈ 0 … 2^k − 1 over all x, and its error bound |
| `int qarm_period(f, bits, int *r)` | `QPERIOD` | 1 and the least period r (probed on f(0..3)); 0: none found |
| `int qarm_simon(f, bits, int *s)` | `QSIMON` | 1 and s ≠ 0 with f(x) = f(x ⊕ s) (probed); 0: none |
| `int qarm_bv(f, bits, int *s)` | `QBV` | 1 and s with f(x) = s·x mod 2 (+ c), one query (probed) |
| `int qarm_collision(f, bits, int *x, int *y)` | `QCOLLISION` | 1 and x ≠ y with f(x) = f(y) (checked); 0: none found |

## `qarm.h`: circuits and randomness

| Function | Instruction | Returns |
| --- | --- | --- |
| `int qarm_run(const qarm_circuit *c, int shots, uint64_t *samples)` | `QCIRC` | 1 coprocessor, 0 simulated here, −1 refused; `samples[i]` bit q = qubit q |
| `int qarm_drun(const qarm_dcircuit *c, int shots, uint64_t *out)` | `QDCIRC` | 1, 0 or −1; `out[i]` = shot i's classical register |
| `int qarm_rand(void *buf, int n)` | `QRAND` | 1: bytes measured on quantum hardware; 0: pseudo-random |

Helpers: `QARM_IF(lo, n, v)`, `QARM_IF_BIT(b, v)` (conditions), `QARM_PARITY(dst, shift, mask, cond)` (a parity gate).

## `qarm.h`: variational and evolution

| Function | Instruction | Returns |
| --- | --- | --- |
| `int qarm_vqe_load(const qarm_hamiltonian *h, const qarm_ansatz *a, qarm_vqe *v)` | `QVLOAD` | 1 coprocessor, 0 classical, −1 refused (reason on stderr) |
| `double qarm_expect(qarm_vqe *v, const double *theta, double *err)` | `QEXPECT` | E(θ) and its standard error |
| `int qarm_expect_n(qarm_vqe *v, const double *thetas, int k, double *e)` | `QEXPECTN` | k energies, one job on a QPU |
| `double qarm_grad(qarm_vqe *v, const double *theta, double *grad)` | `QGRAD` | E(θ), and the gradient in `grad` |
| `int qarm_vsample(qarm_vqe *v, const double *theta, int shots, uint64_t *s)` | `QVSAMPLE` | 1, 0 or −1; bitstrings of \|ψ(θ)⟩ |
| `int qarm_session(int open)` | `QSESSION` | reserve a QPU for a loop (1), release it (0) |
| `void qarm_vqe_free(qarm_vqe *v)` | `QVFREE` | |
| `int qarm_evolve(const qarm_evolution *e, double *out, qarm_evolve_info *info)` | `QEVOLVE` | 1, 0 or −1; `info`: bound, err, method, order, steps |
| `int qarm_evolve_open(const qarm_lindblad *l, double *out, qarm_evolve_info *info)` | `QLINDBLAD` | as `qarm_evolve` |
| `int qarm_evolve_n(h, o, init, t, k, steps, ops, cap, out)` | `QVLOAD` + `QEXPECTN` | Trotter evolution on the 1.0 instructions, no bound |
| `uint32_t qarm_trotter(h, steps, init, ops, cap, qarm_ansatz *a)` | — | exp(−iHt) as an ansatz table, θ₀ = t / steps |

`QARM_VQE_MAX_QUBITS` (default 12) sizes the classical path's static buffers.

## `qarm.h`: asynchronous

| Function | Returns |
| --- | --- |
| `qarm_job *qarm_expect_n_async(qarm_vqe *v, const double *thetas, int k)` | a job; on a QPU now in the queue (`thetas` must stay valid until the wait) |
| `int qarm_job_ready(qarm_job *j)` | 1 done, 0 not yet, −1 failed; never waits |
| `int qarm_job_wait(qarm_job *j, double *e, double *err)` | the k energies (`err` may be NULL); frees the job; 1 or −1 |
| `int qarm_submit(qarm_request *r)`, `int qarm_poll(qarm_request *r)`, `void qarm_wait(qarm_request *r)` | any instruction as a request (packet builds; `QARM_HAVE_SUBMIT`) |

## `qarm_opt.h`

```c
double qarm_minimize(qarm_vqe *v, double *theta, int max_iterations, double gradient_tolerance,
                     qarm_report_fn report, void *user);            /* L-BFGS, for exact energies */
qarm_spsa_options o = QARM_SPSA_DEFAULTS;
double qarm_spsa(qarm_vqe *v, double *theta, const qarm_spsa_options *o,
                 qarm_report_fn report, void *user);                /* SPSA, for measured energies */
typedef void (*qarm_report_fn)(int iteration, double energy, double gradient_norm, void *user);
```

| `qarm_spsa_options` field | Default | Meaning |
| --- | --- | --- |
| `iterations` | 150 | gradient steps |
| `resamplings` | 2 | random directions per step (2 × this energies per job) |
| `a`, `c` | 0 (calibrated), 0.05 | step sizes a/(k+1+A)^α and c/(k+1)^γ |
| `A`, `alpha`, `gamma` | −1 (10% of the iterations), 0.602, 0.101 | |
| `target_step` | 0.02 | the calibration's first step per parameter |
| `calibration` | 8 | random directions for the calibration batch |
| `average_last` | 25 | the result is the mean of the last iterates, measured once more |
| `seed` | 1 | the random directions: the same run on every runtime |

Up to `QARM_OPT_MAX_PARAMS` (256) parameters. Static arrays, no `malloc`, so both run under `qarm_exec.py`.

## `qarm_auto.h`

| Name | Meaning |
| --- | --- |
| `QARM_AUTO` | a function whose search and minimum loops may go to the coprocessor |
| `QARM_ESTIMATE` | the same, and counts and sums as estimates |
| `double qarm_auto_error(void)` | the error bound of the last count or sum; 0 when the loop ran exactly |

With GCC the marks are empty. See [QArmAuto](../qarm/auto.md).

## `qarm_sv.h`

The reference implementation of the classical paths, reused by libqarm and by runtimes:

| Function | Does |
| --- | --- |
| `qarm_sv_gate_ok`, `qarm_sv_circuit`, `qarm_sv_lower` | check, run and lower `QCIRC` tables |
| `qarm_sv_dcheck`, `qarm_sv_dynamic`, `qarm_sv_dwork`, `qarm_sv_parity_mask` | `QDCIRC` refusals, trajectories, cost, parity |
| `qarm_sv_prepare`, `qarm_sv_energy`, `qarm_sv_grad` | ansatz state, energy, adjoint gradient |
| `qarm_ev_check`, `qarm_ev_plan`, `qarm_sv_evolve`, `qarm_ev_steps_table` | `QEVOLVE`: refusals, plan with bound, run, product formula as a table |

`QARM_SV_CACHE_MB` (default 1024) and OpenMP (`-fopenmp`) are described in
[VQE](../qarm/vqe.md#the-state-vector-includeqarm_svh).

## Quantum CPU (`qcpu.h`)

| Name | Meaning |
| --- | --- |
| `__qcpu__` | marks a function that runs on the quantum CPU or as a qoracle circuit |
| `QCPU_IN(n)`, `QCPU_OUT(n)`, `QCPU_INOUT(n)` | buffer parameters |
| `QCPU_BITS(n)`, `QCPU_SBITS(n)`, `QCPU_RESULT_BITS(n)` | widths for qoracle |
| `int qcpu_search(f, bits, int *x)` | Grover's search with a `__qcpu__` predicate |
| `qcpu_status_name()` and the `QCPU_*` statuses | call status |

See [qcpucc](../quantum-cpu/qcpucc.md) and [Export and search](../quantum-cpu/export-and-search.md).
