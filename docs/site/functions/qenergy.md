# QENERGY: the energy of a state

The energy of a Hamiltonian in the state an ansatz circuit prepares, for one or many sets of parameters.

```
QENERGY(hamiltonian, ansatz, parameters, [shots], [backend])
```

It is the expectation value ⟨ψ(θ)|H|ψ(θ)⟩: the ansatz with the parameters θ prepares the state ψ(θ) from all
qubits at 0, and the function gives the energy of the Hamiltonian H in that state. It is the building block of a
variational algorithm, and [`QVQE`](qvqe.md) is the function that searches for the lowest energy.

## Arguments

| argument | what it is | when left out |
| --- | --- | --- |
| `hamiltonian` | rows of a Pauli string and its coefficient, such as `ZZ 1; XI 0.5`: see [Hamiltonians](language.md#hamiltonians-and-observables) | it is needed |
| `ansatz` | the circuit, its rotations naming a parameter, such as `ry 0 p0; cx 0 1`: see [Ansatz circuits](language.md#ansatz-circuits) | it is needed |
| `parameters` | the values of the parameters: one row for each energy, with a number for each parameter | it is needed, unless the ansatz has no parameters |
| `shots` | how many shots each measurement takes, up to 1,000,000 | the backend's own number: 1024, or the configuration file's |
| `backend` | where it runs: `exact`, `simulator`, `ibm` or `qdmi` | `exact` |

## Result

One energy for each set of parameters.

- **One set** of parameters gives one number.
- **Several sets** are several rows, with a column for each parameter, and give an energy for each row. One call
  takes up to 4096 sets.
- With **one parameter**, the values can have any shape, and the energies come in that shape: a column of angles
  gives a column of energies.

On `exact` the energy is exact and `shots` is not used. On `simulator`, `ibm` and `qdmi` it is measured, so it
has shot noise: more shots give less of it. When `shots` is left out there, it is 1024, or the `"shots"` of the
configuration file. On a device, all the sets of one call go in one job.

## On each platform

| platform | the call | the result |
| --- | --- | --- |
| Excel | `=QENERGY(hamiltonian, ansatz, parameters, shots, backend)` | one cell, or a cell for each set of parameters |
| PostgreSQL | `qenergy(hamiltonian, ansatz, parameters, shots, backend)` | one number: a call takes one set of parameters |
| JavaScript | `q.QENERGY(hamiltonian, ansatz, parameters, shots, backend)` | a number, or an array of rows for several sets |

The examples use a Hamiltonian of two qubits, `ZZ 1; XI 0.5; IX 0.5`, and an ansatz with two parameters. Its
lowest energy is −√2, at the angles π/2 and −3π/4.

### Excel

```
=QENERGY("ZZ 1; XI 0.5; IX 0.5", "ry 0 p0; ry 1 p1; cx 0 1", A2:B2)        one energy, for the two angles in A2:B2
=QENERGY("ZZ 1; XI 0.5; IX 0.5", "ry 0 p0; ry 1 p1; cx 0 1", A2:B20)       19 energies: one for each row of angles
=QENERGY(A2:B7, D2:F4, H2:H40)                                             Hamiltonian and ansatz in cells; a column of angles
=QENERGY(A2:B7, D2:F4, H2, 4000, "simulator")                              measured with 4000 shots
```

With `1.5708` in A2 and `-2.3562` in B2, the first formula gives −1.414214.

In the third formula the ansatz has one parameter, and H2:H40 is a column of its values. The result is a column of
energies beside them, ready for a chart: the energy against the angle.

### PostgreSQL

```sql
SELECT qenergy('ZZ 1; XI 0.5; IX 0.5', 'ry 0 p0; ry 1 p1; cx 0 1', ARRAY[1.5708, -2.3562]);
--  -1.4142135623492436

SELECT qenergy('ZZ 1; XI 0.5; IX 0.5', 'ry 0 p0; ry 1 p1; cx 0 1', ARRAY[1.5708, -2.3562],
               shots => 4000, backend => 'simulator');                -- measured: near -1.41
```

A call gives one energy. For many sets of parameters, call it for each row of a query:

```sql
SELECT theta, qenergy('ZZ 1; XI 0.5; IX 0.5', 'ry 0 p0; ry 1 p1; cx 0 1', ARRAY[1.5708, theta])
FROM generate_series(-3.0, -2.0, 0.1) AS theta;                       -- the energy against the second angle
```

On `ibm` and `qdmi` that is a job for each row.

### JavaScript

```js
q.QENERGY("ZZ 1; XI 0.5; IX 0.5", "ry 0 p0; ry 1 p1; cx 0 1", [1.5708, -2.3562])
// -1.4142135623492436

q.QENERGY("ZZ 1; XI 0.5; IX 0.5", "ry 0 p0; ry 1 p1; cx 0 1", [[0, 0], [1.5708, -2.3562]])
// [[1], [-1.4142135623492436]]: two sets of parameters, an energy for each

q.QENERGY("ZZ 1; XI 0.5; IX 0.5", "ry 0 p0; ry 1 p1; cx 0 1", [1.5708, -2.3562], 4000, "simulator")
// measured: near -1.41
```

An array of numbers is one row, and so one set of parameters. An array of arrays is several sets.

## What can go wrong

```
parameters: missing (1 for each energy)
parameters: 1 columns, the ansatz has 2 parameters (one row for each energy)
hamiltonian: Pauli strings of 2 and 1 qubits
QENERGY: shots, up to 1000000 (0: the backend's)
```
