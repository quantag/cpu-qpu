# QVQE: the lowest energy

Finds the parameters with the lowest energy (VQE, the variational quantum eigensolver): the energy, then the
parameters, in a row.

```
QVQE(hamiltonian, ansatz, [start], [backend], [iterations])
```

It is the whole variational loop in one call. An optimizer changes the parameters of the ansatz step by step, each
time asking for the energy as [`QENERGY`](qenergy.md) computes it, until the energy stops going down.

## Arguments

| argument | what it is | when left out |
| --- | --- | --- |
| `hamiltonian` | rows of a Pauli string and its coefficient: see [Hamiltonians](language.md#hamiltonians-and-observables) | it is needed |
| `ansatz` | the circuit, its rotations naming a parameter: see [Ansatz circuits](language.md#ansatz-circuits) | it is needed |
| `start` | where the optimizer starts: one number for each parameter | zeros |
| `backend` | where it runs: `exact`, `simulator`, `ibm` or `qdmi` | `exact` |
| `iterations` | the steps of the optimizer, up to 100,000 | 300 on `exact`, 200 on `simulator`; it is needed on `ibm` and `qdmi` |

## Result

One row: the lowest energy found, then the value of each parameter, `p0` first. The ansatz has up to 256
parameters.

The optimizer depends on the backend:

- On **`exact`** it is L-BFGS with exact gradients. It stops when the energy has converged, or after `iterations`
  steps. When `start` is left out and the energy is flat at zeros, where a gradient method cannot begin, it starts
  a little away from them.
- On **`simulator`**, **`ibm`** and **`qdmi`** the energies are measured, and it is SPSA, a method that tolerates
  shot noise. It takes all its `iterations`, and the result is near the minimum, not at it.

**On a device, each iteration is a job.** That is why `iterations` must be given on `ibm` and `qdmi`: the call
does not choose for you how much device time to spend.

A VQE finds a minimum near where it starts. With another `start` it can find another one, and the lowest energy
of an ansatz is at best the lowest energy of the Hamiltonian.

## On each platform

| platform | the call | the result |
| --- | --- | --- |
| Excel | `=QVQE(hamiltonian, ansatz, start, backend, iterations)` | one row of cells: the energy, then a cell for each parameter |
| PostgreSQL | `SELECT * FROM qvqe(hamiltonian, ansatz, start, backend, iterations)` | one row `(energy double precision, parameters double precision[])` |
| JavaScript | `q.QVQE(hamiltonian, ansatz, start, backend, iterations)` | one row in an array: `[[energy, p0, p1, ...]]` |

### Excel

```
=QVQE("ZZ 1; XI 0.5; IX 0.5", "ry 0 p0; ry 1 p1; cx 0 1")                  fills three cells: -1.414214, 1.570796, -2.356194
=QVQE(A2:B7, D2:F4)                                                        Hamiltonian and ansatz in cells
=QVQE(A2:B7, D2:F4, H2:I2)                                                 starting from the two numbers in H2:I2
=QVQE(A2:B7, D2:F4, , "simulator", 100)                                    measured, 100 steps of SPSA
=QVQE(A2:B7, D2:F4, , "ibm", 30)                                           on IBM hardware: 30 jobs
```

### PostgreSQL

```sql
SELECT * FROM qvqe('ZZ 1; XI 0.5; IX 0.5', 'ry 0 p0; ry 1 p1; cx 0 1');
--        energy       |               parameters
-- --------------------+-----------------------------------------
--  -1.414213562373095 | {1.5707963240794478,-2.3561944932503835}

SELECT energy, parameters[1] AS p0 FROM qvqe('ZZ 1; XI 0.5; IX 0.5', 'ry 0 p0; ry 1 p1; cx 0 1');

SELECT * FROM qvqe('ZZ 1; XI 0.5; IX 0.5', 'ry 0 p0; ry 1 p1; cx 0 1', start => ARRAY[1, -2]);
SELECT * FROM qvqe('ZZ 1; XI 0.5; IX 0.5', 'ry 0 p0; ry 1 p1; cx 0 1', backend => 'simulator', iterations => 100);
```

The parameters are one array, whose first element, `parameters[1]`, is `p0`. A Hamiltonian that is a table
becomes its text with `string_agg`, as on the [PostgreSQL page](../runtimes/postgres.md#circuits-and-hamiltonians-from-text-and-from-tables).

### JavaScript

```js
q.QVQE("ZZ 1; XI 0.5; IX 0.5", "ry 0 p0; ry 1 p1; cx 0 1")
// [[-1.414213562373095, 1.5707963240794478, -2.3561944932503835]]

const [[energy, ...parameters]] = q.QVQE("ZZ 1; XI 0.5; IX 0.5", "ry 0 p0; ry 1 p1; cx 0 1");

q.QVQE("ZZ 1; XI 0.5; IX 0.5", "ry 0 p0; ry 1 p1; cx 0 1", [1, -2])                    // from another start
q.QVQE("ZZ 1; XI 0.5; IX 0.5", "ry 0 p0; ry 1 p1; cx 0 1", null, "simulator", 100)     // measured: near -1.41
```

## What can go wrong

```
QVQE on ibm sends one job for each iteration: give the iterations (the 5th argument)
QVQE: start: 2 numbers, one for each parameter
QVQE: iterations, a whole number
```
