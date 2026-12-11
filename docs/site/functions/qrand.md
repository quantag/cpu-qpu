# QRAND: random numbers

Random numbers from 0 to 1. With the backend `ibm` or `qdmi` they are measured on a quantum computer.

```
QRAND([rows], [columns], [backend])
```

## Arguments

| argument | what it is | when left out |
| --- | --- | --- |
| `rows` | how many rows of numbers | 1 |
| `columns` | how many columns | 1 |
| `backend` | where the numbers come from: `exact`, `simulator`, `ibm` or `qdmi` | `exact` |

## Result

`rows` × `columns` numbers. Each is at least 0 and less than 1, and is made from 53 random bits, which is all the
precision a number of this kind has.

- On `exact` and `simulator` the numbers are pseudo-random: they come from this computer's generator.
- On `ibm` and `qdmi` the bits are measurements of qubits. One call is one job for all its numbers, so ask for
  the numbers you need in one call.
- One call gives at most 4096 numbers.

## On each platform

| platform | the call | the result |
| --- | --- | --- |
| Excel | `=QRAND(rows, columns, backend)` | one cell, or `rows` × `columns` cells |
| PostgreSQL | `qrand(backend)` and `qrand(n, backend)` | one number, or `n` rows of one number |
| JavaScript | `q.QRAND(rows, columns, backend)` | a number, or an array of `rows` arrays |

### Excel

```
=QRAND()                        one number
=QRAND(5, 3)                    5 rows and 3 columns of numbers
=INT(QRAND() * 6) + 1           a die
=QRAND(1, 1, "ibm")             one number from measured qubits
```

### PostgreSQL

SQL has rows and no columns, so the function has two forms: `qrand()` for one number and `qrand(n)` for `n` of
them.

```sql
SELECT qrand();                          -- one number
SELECT * FROM qrand(15);                 -- 15 numbers, a row for each
SELECT floor(qrand() * 6) + 1;           -- a die
SELECT * FROM qrand(16, 'ibm');          -- 16 numbers from measured qubits, in one job
```

`qrand()` in a query runs for each row of the query. On `ibm` that would be a job for each row, and `qrand(n)`
gets the same numbers with one job.

### JavaScript

```js
q.QRAND()                                // one number, such as 0.5206572654664843
q.QRAND(5, 3)                            // an array of 5 rows, each an array of 3 numbers
q.QRAND(3)                               // 3 rows of one number: [[0.53], [0.82], [0.11]], with other numbers
Math.floor(q.QRAND() * 6) + 1            // a die
```

The module has the backends `exact` and `simulator`, so its numbers are pseudo-random.

## What can go wrong

```
QRAND: rows and columns, at most 4096 numbers
backend "cloud": exact, simulator, ibm or qdmi
```
