# PostgreSQL: examples and algorithms in SQL

SQL to learn quantum computing with QNative for PostgreSQL ([bindings/postgres](../../bindings/postgres/README.md)).
Each example is a query with its result in a comment after it, and a few lines on what it shows. An introduction
for newcomers is at [quantag.github.io/cpu-qpu/postgres](https://quantag.github.io/cpu-qpu/postgres/).

| file | what is in it |
| --- | --- |
| `01_first_steps.sql` | one qubit, superposition, interference, entanglement; a circuit that a query writes, and one in a table (teleportation); quantum random numbers: dice, a random sample of rows, pi |
| `02_algorithms.sql` | Deutsch-Jozsa, Bernstein-Vazirani, Simon, Grover's search over a table, the quantum Fourier transform and phase estimation, Shor's factoring of 15, quantum counting, a quantum walk |
| `03_optimization.sql` | QAOA from tables: which projects (with rules), seating guests (Max-Cut), a portfolio for each risk aversion (`GROUP BY`), a knapsack, two vans with equal loads; wishes as SQL functions, and every choice tried for a check |
| `04_chemistry.sql` | the hydrogen molecule as a table, VQE, its energy curve; spins after a field is switched on; Trotter-Suzuki steps; cooling in imaginary time (QITE) with a recursive query |
| `05_finance.sql` | an option priced by Monte Carlo with quantum random numbers; a loan book's losses, VaR and CVaR with window functions; amplitude estimation; Bayesian inference with amplified sampling |
| `06_machine_learning.sql` | a quantum kernel between the rows of a table, a nearest-neighbour classifier on it, clustering with QAOA |

To use them: install the extension ([how](https://quantag.github.io/cpu-qpu/runtimes/postgres.html)), run
`CREATE EXTENSION qnative` once in the database, then run a file with `psql -f 02_algorithms.sql`, or paste one
example at a time into pgAdmin or any other client. The files create their tables and functions in a schema of
their own, `quantum`, and each runs alone. They need PostgreSQL 15 or later and run on the server's own processor.

A circuit is text, so SQL writes it: the files' functions return the gates of a building block (`iqft`, `grover`,
`flip_all_ones`, `inverse`, ...), `string_agg` and `generate_series` put blocks together, and the outcomes are
rows to group, join and filter.

A comment block after a query (lines that start with `--` and two blanks) is its result as psql shows it.
`tests/test_postgres_examples.py` runs every file on a real server and compares each result with its block; where
a block says that the numbers vary, measured values are compared loosely. `python3 -m
tests.test_postgres_examples --write` puts the results of a run into the blocks, after an example was changed.
