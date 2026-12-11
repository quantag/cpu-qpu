# QNative for PostgreSQL

The extension `qnative` adds quantum functions to SQL. They are the same functions as in the
[Excel add-in](../excel/README.md), with the same names, arguments and defaults, because both are adapters of one
core (`bindings/core`). libqarm is linked into the extension's library, so the server needs nothing else.

```sql
CREATE EXTENSION qnative;

SELECT qnative();                                        -- what is loaded
SELECT qrand();                                          -- a random number from 0 to 1
SELECT * FROM qcounts('h 0; cx 0 1', 1000);              -- a circuit run 1000 times: outcome, count
SELECT qenergy('ZZ 0.5; XI 0.2', 'ry 0 p0; cx 0 1', ARRAY[0.4]);        -- an energy
SELECT * FROM qvqe('ZZ 1; XI 0.5; IX 0.5', 'ry 0 p0; ry 1 p1; cx 0 1'); -- the lowest energy and its parameters
SELECT * FROM qevolve('X 1', 'Z', ARRAY[0, 0.25, 0.5]);  -- an observable at each time
SELECT * FROM qaoa('0 1 2; 0 -1; 1 -1');                 -- the bits that make a cost smallest (QAOA)
SELECT (qaoa(i, j, w)).* FROM cost;                      -- the same, the cost from the rows of a query
```

SQL does not mind the case of a name, so `SELECT QRAND()` works as in Excel.

## Install

Each release has ready-made packages for PostgreSQL 15 to 19, on Linux (x86-64, ARM64) and Windows, with an
installer inside: see [Download and install](https://quantag.github.io/cpu-qpu/runtimes/postgres.html#download-and-install).
`packaging/build_postgres.py` makes them.

To build it yourself, for the PostgreSQL that runs on the server: on Linux you need CMake, a C compiler and the
server's headers (Debian and Ubuntu: `postgresql-server-dev-NN`).

```
cmake -S bindings/postgres -B build/postgres -DCMAKE_BUILD_TYPE=Release
cmake --build build/postgres
sudo cmake --install build/postgres
```

That puts `qnative.so` into PostgreSQL's library directory, and `qnative.control` and the scripts `qnative--*.sql` into its
`extension` directory (`pg_config` says where; `-DPG_CONFIG=/path/to/pg_config` chooses another PostgreSQL).

On Windows, for the PostgreSQL of the installer (it has the headers and `postgres.lib`), in an "x64 Native Tools
Command Prompt for VS" run as an administrator:

```
cmake -S bindings\postgres -B build\postgres -DPG_CONFIG="C:\Program Files\PostgreSQL\17\bin\pg_config.exe"
cmake --build build\postgres --config Release
cmake --install build\postgres --config Release
```

Then, once in each database, as a superuser:

```sql
CREATE EXTENSION qnative;
SELECT qnative();
-- QNative for PostgreSQL 1.1 (libqarm 1.0.0, QISA 1.4); backend exact: exact results on this computer; config: none
```

A library built for one major version of PostgreSQL is not loaded by another. Managed PostgreSQL services do not
take extensions of your own, so this is for a server you run yourself.

## The functions

| function | returns |
|---|---|
| `qnative([backend])` | text: the version, the backend, the config file in use |
| `qrand([backend])` | one number from 0 to 1 |
| `qrand(n, [backend])` | `n` numbers, as rows, from one call of the backend |
| `qcounts(circuit, [shots], [backend], [outcomes])` | rows `(outcome text, count bigint)`; `shots` is 1000 |
| `qenergy(hamiltonian, ansatz, [parameters], [shots], [backend])` | one energy |
| `qvqe(hamiltonian, ansatz, [start], [backend], [iterations])` | one row `(energy, parameters float8[])` |
| `qevolve(hamiltonian, observable, times, [initial], [accuracy], [backend])` | rows `(t, value)` |
| `qaoa(cost, [layers], [shots], [backend], [iterations])` | one row `(bits text, cost, share, mean, ones integer[])` |
| `qaoa(i, j, w)`, an aggregate | the same row, for the cost whose terms are the rows of a query |

An argument left out, or `NULL`, takes its default. Arguments can be given by name:
`qcounts('h 0', backend => 'simulator')`.

What differs from Excel is only what a sheet has and SQL has not:

- A range of cells is text here (`'h 0; cx 0 1'`), and a list of numbers is an array (`ARRAY[0, 0.5, 1]`).
- A result that fills cells is rows here: `SELECT * FROM qcounts(...)`.
- `qrand` has no rows and columns: it gives one number, or `n` rows.
- `qenergy` gives one energy for one set of parameters. Call it for each row of a query to get many.
- With `outcomes`, `qcounts` gives a row for each outcome asked for, with the count 0 when it did not come.

## Circuits and Hamiltonians

They are written as in Excel; see [the add-in's README](../excel/README.md#the-functions). A statement
ends at a semicolon or a new line. The last character of a Pauli string, and of an outcome, is qubit 0.

```sql
SELECT * FROM qcounts('h 0; cx 0 1; ry 1 pi/2');
SELECT qenergy('II -1.0524; IZ 0.3979; ZI -0.3979; ZZ -0.0113; XX 0.1809; II 0.7200',   -- H2
               'ry 0 p0; x 1; cx 0 1', ARRAY[-2.9184]);
```

A Hamiltonian that is a table becomes that text with `string_agg`, which is plain SQL:

```sql
CREATE TABLE h2 (pauli text, coeff float8);
SELECT * FROM qvqe((SELECT string_agg(pauli || ' ' || coeff, '; ') FROM h2), 'ry 0 p0; x 1; cx 0 1');
--        energy        |      parameters
--  -1.1373060357534008 | {-2.9180556553221355}

SELECT theta, qenergy((SELECT string_agg(pauli || ' ' || coeff, '; ') FROM h2), 'ry 0 p0; x 1; cx 0 1', ARRAY[theta])
FROM generate_series(-3.2, -2.6, 0.1) AS theta;                     -- the energy curve, a row for each angle
```

## Backends and settings

The backend is the last argument of each function: `exact` (the default), `simulator`, `ibm` or `qdmi`. Three
settings decide the rest. They are ordinary PostgreSQL settings.

| setting | who sets it | |
|---|---|---|
| `qnative.backend` | anyone | the backend of a call that names none; `exact` by default |
| `qnative.backends` | a superuser | the backends this server allows; `exact,simulator` by default |
| `qnative.config` | a superuser | the `config.json` with the devices and their API keys, a file on the server |

**Nothing goes to a quantum computer by default.** `ibm` and `qdmi` are refused until a superuser adds them to
`qnative.backends`:

```sql
LOAD 'qnative';                 -- ALTER SYSTEM knows the settings once the library is loaded
ALTER SYSTEM SET qnative.backends = 'exact,simulator,ibm';
ALTER SYSTEM SET qnative.config = '/etc/qnative/config.json';
SELECT pg_reload_conf();
```

After that, every role that may call the functions may use the device, and each call is a job on the account of
the API key. To allow it for some roles only, leave the server's list as it is and set it for a role
(`ALTER ROLE alice SET qnative.backends = 'exact,simulator,ibm'`, tested on PostgreSQL 16), or take the functions
away from `PUBLIC` with `REVOKE EXECUTE`.

`config.json` is the file of the Excel add-in ([config.example.json](../excel/config.example.json)). Its own
`"backend"` is not used: a call's argument or `qnative.backend` chooses. Keep it readable by the server's
operating-system user only, since it holds the API key.

## What to know

- **The functions run inside the server**, in the process of your connection, like every C function. A fault in
  them would end the server's sessions. The same code is tested under Excel's stand-in and on a real server.
- **A call waits for its result.** A job on a quantum computer can wait in a queue for minutes, and the connection
  and its transaction wait with it. A cancel, or `statement_timeout`, takes effect when the call returns.
- **A function in a query runs for each row.** On `ibm` that is a job for each row. `qrand(n)` gets `n` numbers
  with one job.
- **`qvqe` needs its `iterations`** on `ibm` and `qdmi`, where each step of the optimizer is a job.
- On `exact` and `simulator`, a circuit has up to 24 qubits.
- Linux, and Windows (64-bit, built with Visual Studio). The build file has what macOS needs, but that is not
  tested.

## Files

| file | |
|---|---|
| `qnative_pg.c` | the adapter: SQL values to the core's, results to rows, the settings |
| `qnative--1.0.sql` | the SQL functions of version 1.0 |
| `qnative--1.0--1.1.sql` | what version 1.1 adds: `qaoa` (a database that has 1.0: `ALTER EXTENSION qnative UPDATE`) |
| `qnative.control` | the extension's description for PostgreSQL |
| `../core/qnative_core.c` | the functions themselves, the same for every host |

`tests/test_postgres.py` builds the extension, starts a server of its own and calls every function. It runs the same
calls through the Excel add-in and checks that both give the same numbers, and it sends a job from SQL to a
stand-in for IBM's REST API.

The documentation has quick starts, for the extension and for IBM Quantum from SQL:
[PostgreSQL extension](https://quantag.github.io/cpu-qpu/runtimes/postgres.html).
