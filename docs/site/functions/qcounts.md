# QCOUNTS: run a circuit

Runs a quantum circuit many times and measures every qubit: a table of the outcomes and how often each came.

```
QCOUNTS(circuit, [shots], [backend], [outcomes])
```

## Arguments

| argument | what it is | when left out |
| --- | --- | --- |
| `circuit` | the gates, such as `h 0; cx 0 1`: see [Circuits](language.md#circuits) | it is needed |
| `shots` | how many times the circuit is run: 1 to 1,000,000 | 1000 |
| `backend` | where it runs: `exact`, `simulator`, `ibm` or `qdmi` | `exact` |
| `outcomes` | outcomes such as `00` and `11`: the result is then the counts of these | every outcome that came |

## Result

Each run starts with every qubit at 0, applies the gates, and measures every qubit. A run gives one **outcome**:
its bits, with qubit 0 last.

- **Without `outcomes`**, the result is a table with a row for each outcome that came at least once: the outcome,
  then its count. The rows are in the order of the outcomes (`00`, `01`, `10`, `11`), and the counts add up to
  `shots`.
- **With `outcomes`**, the result is the count of each outcome you asked for, with 0 for one that did not come.
  The result then has the same size whatever was measured, which suits a chart or a fixed layout.

The counts are samples, so they change from call to call: a Bell pair gives about half `00` and half `11`, not
exactly 500 each. On `exact` and `simulator` the circuit has up to 24 qubits. On `ibm` and `qdmi` the circuit is
compiled for the device and run there as one job, and a few other outcomes appear: the device's noise.

## On each platform

| platform | the call | the result |
| --- | --- | --- |
| Excel | `=QCOUNTS(circuit, shots, backend, outcomes)` | two columns of cells: outcome, count. With `outcomes`: the counts, in the shape of those cells |
| PostgreSQL | `SELECT * FROM qcounts(circuit, shots, backend, outcomes)` | rows `(outcome text, count bigint)`. With `outcomes`: a row for each outcome asked for |
| JavaScript | `q.QCOUNTS(circuit, shots, backend, outcomes)` | an array of `[outcome, count]`. With `outcomes`: the counts, in the shape of that array |

### Excel

```
=QCOUNTS("h 0; cx 0 1", 1000)                   the circuit as text
=QCOUNTS(A2:C4, 1000)                           the circuit in cells: one gate in each row
=QCOUNTS(A2:C4, 1000, "simulator")
=QCOUNTS(A2:C4, 1000, , E2:E5)                  the counts of the outcomes in E2:E5
```

The first formula fills two columns:

| | |
| --- | --- |
| `00` | 545 |
| `11` | 455 |

With `outcomes`, the result has the shape of those cells: for outcomes in a column, put the formula in the cell
beside the first one, and the counts fill the column beside them.

Excel turns `011` typed into a cell into the number 11. `QCOUNTS` reads such a number as the outcome it was, with
its zeros in front. An empty cell gives an empty cell, and a cell that is not an outcome of this circuit gives
`#VALUE!`.

### PostgreSQL

```sql
SELECT * FROM qcounts('h 0; cx 0 1', 1000);
--  outcome | count
-- ---------+-------
--  00      |   542
--  11      |   458

SELECT * FROM qcounts('h 0; cx 0 1', 1000, 'simulator');
SELECT * FROM qcounts('h 0; cx 0 1', backend => 'simulator');     -- arguments by name; shots is 1000
SELECT * FROM qcounts('h 0; cx 0 1', 1000, outcomes => ARRAY['00', '01', '10', '11']);
--  00 | 542,  01 | 0,  10 | 0,  11 | 458: a row for each outcome asked for
```

The result is rows, so it joins, filters and aggregates like a table:

```sql
SELECT outcome, count, round(100.0 * count / sum(count) OVER (), 1) AS percent
FROM qcounts('h 0; cx 0 1', 1000);
```

### JavaScript

```js
q.QCOUNTS("h 0; cx 0 1", 1000)                  // such as [["00", 545], ["11", 455]]
q.QCOUNTS([["h", 0], ["cx", 0, 1]], 1000)       // the circuit as an array of rows
q.QCOUNTS("h 0; cx 0 1", 1000, "simulator")
q.QCOUNTS("h 0; cx 0 1", 1000, null, ["00", "01", "10", "11"])    // the counts, in one row: such as [[526, 0, 0, 474]]
```

With `outcomes`, the result has the shape of that array: `["00", "11"]` is one row and gives one row of counts,
and `[["00"], ["11"]]` is two rows and gives two.

## What can go wrong

```
circuit: unknown gate "hh" (x y z h s sdg t tdg sx rx ry rz cx cz swap ccx)
circuit: rx takes 1 qubit and an angle
circuit: 31 qubits; the exact backend takes up to 24
QCOUNTS: shots, 1 to 1000000
```
