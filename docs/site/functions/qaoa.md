# QAOA: the bits with the lowest cost

Looks for the bits x that make a cost small (QAOA): the best x found, its cost, its share of the shots, and the
mean cost.

```
QAOA(cost, [layers], [shots], [backend], [iterations])
```

It is for problems of yes-or-no choices: which side of a cut each vertex goes to, which items go into a selection.
Each choice is a bit, x0, x1 and so on, and the **cost** is a number for each combination of bits. QAOA, the
quantum approximate optimization algorithm, builds a circuit whose measurements favour the combinations with a low
cost. The circuit has `layers` layers with two angles each. The angles are trained so that the measurements give
x with a low cost, and then the trained circuit is measured `shots` times.

`QAOA` is in releases from v1.7.0 on.

## Arguments

| argument | what it is | when left out |
| --- | --- | --- |
| `cost` | the cost to make small: rows `i j w` for w·x_i·x_j and `i w` for w·x_i, or rows of a string of `I` and `Z` and its coefficient: see [Costs](language.md#costs) | it is needed |
| `layers` | the layers of the circuit: 1 to 32 | 3 |
| `shots` | how many times the trained circuit is measured: 1 to 1,000,000 | 1000 |
| `backend` | where it runs: `exact`, `simulator`, `ibm` or `qdmi` | `exact` |
| `iterations` | steps that train the angles on the backend's own measurements: up to 100,000 | none: the angles are trained on this computer |

## Result

One row of four values:

| value | what it is |
| --- | --- |
| `bits` | the best x found, as bits with x0 last: `0101` is x0 = 1, x1 = 0, x2 = 1, x3 = 0 |
| `cost` | the cost of that x |
| `share` | the share of the shots that gave that x, from 0 to 1 |
| `mean` | the mean cost of all the shots |

`share` and `mean` say how well the circuit was trained. A `mean` close to `cost` means that most shots gave an x
as good as the best. When several x have the same lowest cost they share the shots: with two of them, a `share`
near 0.5 is as good as it gets. The shots are samples, so `share` and `mean` change a little from call to call,
and so does which of several equally good x is reported.

**The angles are trained in one of two ways:**

- **Without `iterations`**, on this computer, with an exact simulation, whatever the backend. The simulation
  starts from four sets of angles and keeps the trained angles whose best tenth of the outcomes has the lowest
  mean cost. Only the trained circuit goes to the backend, to be measured. On `ibm` and `qdmi` that is one job.
  The cost has up to 20 variables.
- **With `iterations`**, on `simulator`, `ibm` and `qdmi`: on the backend's own measurements, with SPSA, a method
  that tolerates shot noise. On a device each step is a job, and there are three more jobs. The cost has up to 24
  variables. On `exact`, `iterations` changes nothing.

So a call on a device needs no `iterations`, and without them it spends one job. Training on measurements is the
noisier of the two. For the example below on `simulator`, 30 to 300 steps found the best x each time, with a mean
cost of −3.0 to −3.8; the training on this computer gives −3.99.

**Training on this computer takes longer with every variable.** As a guide, for a cost with a term for every pair
of variables and 3 layers, one computer took 0.4 seconds for 12 variables, 5 seconds for 16, 35 seconds for 18,
and a little over 2 minutes for 20.

**QAOA is a heuristic.** The result is the best of the x that were measured, and it does not prove that there is
no better one. Measured on `exact` with 3 layers, against a search of every x, it gave the true minimum for 47 of
48 costs of 6 to 12 variables, and for all 34 graph cuts and random costs of 14 to 16 variables. For portfolio
costs of 14 to 16 variables with a constraint on the count, it gave it for 10 of 17; in the other 7 a few of the
16,000 to 65,000 choices were better. More `layers` can help a hard problem, at the price of a longer training. On
real hardware, noise lowers the share of good outcomes; that has not been measured here.

[VQE, QAOA and molecules](../qarm/vqe.md#example-qaoa-examplesqarmmaxcut_qaoac) shows QAOA at the level of the
instruction set.

## On each platform

| platform | the call | the result |
| --- | --- | --- |
| Excel | `=QAOA(cost, layers, shots, backend, iterations)` | four cells in a row: bits, cost, share, mean |
| PostgreSQL | `SELECT * FROM qaoa(cost, layers, shots, backend, iterations)` | one row `(bits text, cost double precision, share double precision, mean double precision, ones integer[])` |
| JavaScript | `q.QAOA(cost, layers, shots, backend, iterations)` | one row in an array: `[[bits, cost, share, mean]]` |

The examples solve MaxCut on a graph of 4 vertices and 5 edges: 0–1, 1–2, 2–3, 3–0 and 0–2. A cut puts each
vertex on one of two sides, x = 0 or x = 1, and its value is the number of edges between the sides. An edge between
i and j gives the cost three rows, `i j 2; i -1; j -1`, so the cost of an x is minus the number of edges it cuts:

```
0 1 2; 1 2 2; 2 3 2; 3 0 2; 0 2 2;  0 -3; 1 -2; 2 -3; 3 -2
```

The best cut has 4 edges, with vertices 0 and 2 on one side: x = `0101`, or `1010`, which is the same cut.

### Excel

```
=QAOA("0 1 2; 1 2 2; 2 3 2; 3 0 2; 0 2 2;  0 -3; 1 -2; 2 -3; 3 -2")       fills four cells, such as 0101, -4, 0.536, -3.989
=QAOA(A2:C10)                                the cost in cells: i, j and w in each row
=QAOA(A2:C10, 5)                             5 layers
=QAOA(A2:C10, , 4000, "simulator")
=QAOA(A2:C10, , 1000, "ibm")                 trained on this computer, measured on IBM hardware: one job
=QAOA(A2:C10, , 1000, "ibm", 30)             trained on the device: 30 steps, 33 jobs
```

In a table of three columns, a term of one variable can be written with the variable twice: `0`, `0`, `-3` is
−3·x0, the same as `0`, `-3` and an empty cell. Rows of headings above the first term are skipped.
[Optimization with QAOA](../runtimes/excel.md#optimization-with-qaoa) on the Excel page has more: a constraint as
a penalty, and the Portfolio sheet of the demo workbook.
[The use-case workbook](../runtimes/excel.md#the-use-case-workbook) answers six questions this way: a portfolio, a
delivery round, the loads of two vans, depot sites, a timetable and power units.

### PostgreSQL

```sql
SELECT * FROM qaoa('0 1 2; 1 2 2; 2 3 2; 3 0 2; 0 2 2;  0 -3; 1 -2; 2 -3; 3 -2');
--  bits | cost | share |        mean         | ones
-- ------+------+-------+---------------------+-------
--  0101 |   -4 | 0.536 | -3.9890000000000003 | {0,2}

SELECT * FROM qaoa('0 1 2; 1 2 2; 2 3 2; 3 0 2; 0 2 2;  0 -3; 1 -2; 2 -3; 3 -2', layers => 5, backend => 'simulator');
```

SQL has one column more, `ones`: the numbers of the variables that are 1. It joins with a table of the vertices or
the items they stand for.

A cost that is kept in a table, with a term in each row, needs no text. `qaoa(i, j, w)` is also an aggregate, and
the rows of the query are the cost. With `GROUP BY` there is a problem, and an answer, for each group:

```sql
CREATE TABLE terms (problem text, i int, j int, w float8);          -- a term of one variable: i = j

SELECT (qaoa(i, j, w)).* FROM terms WHERE problem = 'cut';
SELECT problem, (qaoa(i, j, w)).* FROM terms GROUP BY problem;
```

- The aggregate takes the cost only: it runs with 3 layers and 1000 shots, on the backend of the setting
  `qnative.backend`. Over no rows it gives `NULL`.
- Call the function in `FROM`, as above. Written as `SELECT (qaoa('...')).*`, PostgreSQL calls it once for each
  column. The aggregate runs once in either form.
- `qaoa` is new in version 1.1 of the extension: in a database that has 1.0, `ALTER EXTENSION qnative UPDATE;`
  adds it.

[Optimization from tables](../runtimes/postgres.md#optimization-from-tables-qaoa) on the PostgreSQL page has a
whole example: a portfolio chosen from tables of assets, with the answer joined back to their names.

### JavaScript

```js
q.QAOA("0 1 2; 1 2 2; 2 3 2; 3 0 2; 0 2 2;  0 -3; 1 -2; 2 -3; 3 -2")
// such as [["0101", -4, 0.495, -3.99]]

const [[bits, cost, share, mean]] = q.QAOA("0 1 2; 1 2 2; 2 3 2; 3 0 2; 0 2 2;  0 -3; 1 -2; 2 -3; 3 -2");

q.QAOA([[0, 1, 2], [1, 2, 2], [2, 3, 2], [3, 0, 2], [0, 2, 2], [0, 0, -3], [1, 1, -2], [2, 2, -3], [3, 3, -2]], 5)
// the cost as an array of rows; 5 layers
```

The module has the backends `exact` and `simulator`.

## What can go wrong

```
cost, row 1: i j w (w x_i x_j), i w (w x_i), or a string of I and Z and its coefficient
cost, row 1: "xz": a cost has only I and Z
cost: strings of 2 and 3 characters
cost: it is the same for every x (3)
cost: 22 variables; QAOA trains up to 20 on this computer (with iterations, the backend trains: up to 24)
cost: 26 variables; QAOA takes up to 24
cost, row 1: a variable above 63
QAOA: layers, 1 to 32
QAOA: shots, 1 to 1000000
QAOA: iterations, a whole number
```
