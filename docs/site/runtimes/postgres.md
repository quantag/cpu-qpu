# PostgreSQL extension

QNative for PostgreSQL puts quantum computing into SQL. The extension, `qnative`, has libqarm built into it. A query
such as `SELECT * FROM qcounts('h 0; cx 0 1', 1000)` runs a circuit and returns a row for each outcome with its
count. The functions are the same as in the [Excel add-in](excel.md) and in [JavaScript](webassembly.md), with the same names, arguments and results,
because both are adapters of one core (`bindings/core`).

```sql
SELECT qrand();                                          -- a random number from 0 to 1
SELECT * FROM qcounts('h 0; cx 0 1', 1000);              -- a circuit run 1000 times: each outcome and its count
SELECT qenergy('ZZ 0.5; XI 0.2', 'ry 0 p0; cx 0 1', ARRAY[0.4]);        -- the energy of a Hamiltonian
SELECT * FROM qvqe('ZZ 1; XI 0.5; IX 0.5', 'ry 0 p0; ry 1 p1; cx 0 1'); -- the lowest energy (VQE) and its parameters
SELECT * FROM qevolve('X 1', 'Z', ARRAY[0, 0.25, 0.5]);  -- an observable at each time
SELECT (qaoa(i, j, w)).* FROM cost;                      -- the bits that make a cost smallest (QAOA), from rows
SELECT qnative();                                        -- what is loaded
```

SQL does not mind the case of a name, so `SELECT QRAND()` works as in Excel.

For people new to quantum computing there is a separate page, [Quantum in SQL](https://quantag.github.io/cpu-qpu/postgres/):
a first answer from your own tables, and [examples and algorithms](#examples-and-algorithms) as SQL files.

**A real quantum computer from a query.** The backend is the last argument of each function, so the same query runs
on an IBM quantum computer when it says `ibm`:

```sql
SELECT * FROM qcounts('h 0; cx 0 1', 1000, 'ibm');       -- a Bell pair measured on IBM hardware
SELECT * FROM qrand(16, 'ibm');                          -- random numbers from measured qubits
```

The database server talks to IBM Quantum's REST API itself. There is no Python, no Qiskit and no service in
between. The data a quantum algorithm works on is often in a database already: a Hamiltonian can be a table, and a
result is rows that join with the rest. Every function runs on the server's own processor by default. A quantum
computer is used only after a superuser has allowed it and a call says `ibm` or `qdmi`.

## Download and install

Ready-made packages from the latest release, for a PostgreSQL server you run yourself (managed PostgreSQL services
do not take extensions of your own). A package is for one major version of PostgreSQL: `SELECT version();` shows
yours.

| PostgreSQL | Linux (`.tar.gz`) | Windows (`.zip`) |
| --- | --- | --- |
| 19 | [x86-64](https://github.com/quantag/cpu-qpu/releases/latest/download/qnative-postgres-pg19-linux-x86_64.tar.gz) · [ARM64](https://github.com/quantag/cpu-qpu/releases/latest/download/qnative-postgres-pg19-linux-aarch64.tar.gz) | [x64](https://github.com/quantag/cpu-qpu/releases/latest/download/qnative-postgres-pg19-windows-x64.zip) |
| 18 | [x86-64](https://github.com/quantag/cpu-qpu/releases/latest/download/qnative-postgres-pg18-linux-x86_64.tar.gz) · [ARM64](https://github.com/quantag/cpu-qpu/releases/latest/download/qnative-postgres-pg18-linux-aarch64.tar.gz) | [x64](https://github.com/quantag/cpu-qpu/releases/latest/download/qnative-postgres-pg18-windows-x64.zip) |
| 17 | [x86-64](https://github.com/quantag/cpu-qpu/releases/latest/download/qnative-postgres-pg17-linux-x86_64.tar.gz) · [ARM64](https://github.com/quantag/cpu-qpu/releases/latest/download/qnative-postgres-pg17-linux-aarch64.tar.gz) | [x64](https://github.com/quantag/cpu-qpu/releases/latest/download/qnative-postgres-pg17-windows-x64.zip) |
| 16 | [x86-64](https://github.com/quantag/cpu-qpu/releases/latest/download/qnative-postgres-pg16-linux-x86_64.tar.gz) · [ARM64](https://github.com/quantag/cpu-qpu/releases/latest/download/qnative-postgres-pg16-linux-aarch64.tar.gz) | [x64](https://github.com/quantag/cpu-qpu/releases/latest/download/qnative-postgres-pg16-windows-x64.zip) |
| 15 | [x86-64](https://github.com/quantag/cpu-qpu/releases/latest/download/qnative-postgres-pg15-linux-x86_64.tar.gz) · [ARM64](https://github.com/quantag/cpu-qpu/releases/latest/download/qnative-postgres-pg15-linux-aarch64.tar.gz) | [x64](https://github.com/quantag/cpu-qpu/releases/latest/download/qnative-postgres-pg15-windows-x64.zip) |

Earlier versions are on the [releases page](https://github.com/quantag/cpu-qpu/releases), and you can also build the
extension yourself ([Build it](#build-it)).

**From an earlier release.** Install the new package in the same way. Then, in each database that has the
extension, `ALTER EXTENSION qnative UPDATE;` adds the new functions (`qaoa` is new in version 1.1 of the extension,
release v1.7.0). `SELECT extversion FROM pg_extension WHERE extname = 'qnative';` shows the version a database has.
On Windows, restart PostgreSQL before installing if sessions have used the functions: a loaded library cannot be
replaced.

### On Linux

The packages are built on Ubuntu 22.04: for Ubuntu 22.04 or later, Debian 12 or later, and the official Docker
image. On other systems, [build it](#build-it).

1. **Download and unpack** the package for your PostgreSQL (16 here) and your processor:

   ```
   curl -fsSLO https://github.com/quantag/cpu-qpu/releases/latest/download/qnative-postgres-pg16-linux-$(uname -m).tar.gz
   tar xzf qnative-postgres-pg16-linux-$(uname -m).tar.gz
   ```

2. **Install it.** The installer copies the extension's files into PostgreSQL's directories: `qnative.so`,
   `qnative.control` and the SQL scripts `qnative--*.sql`.

   ```
   sudo qnative-postgres-pg16-linux-$(uname -m)/install.sh
   ```

   It needs libcurl, which most systems have (`sudo apt install libcurl4` if the installer says it is missing).

3. **Create the extension**, once in each database that should have the functions, as a superuser:

   ```
   sudo -u postgres psql -c "CREATE EXTENSION qnative"
   ```

4. **Try it**, from any client and as any user:

   ```sql
   SELECT qnative();
   -- QNative for PostgreSQL 1.1 (libqarm 1.0.0, QISA 1.4); backend exact: exact results on this computer; config: none
   SELECT * FROM qcounts('h 0; cx 0 1', 1000);
   --  outcome | count
   --  00      |   507
   --  11      |   493
   ```

In the official Docker image (`postgres:16`), do steps 1 and 2 inside the container, as root:
`docker cp` the unpacked folder into it, then `docker exec <container> sh -c "apt-get update && apt-get install -y
libcurl4 && /path/to/install.sh"`. A new container made from the image needs it again.

### On Windows

For the PostgreSQL of the installer from postgresql.org (64-bit).

1. **Download the zip** for your PostgreSQL's version from the table, and unzip it.
2. **Install it**: right-click `install.cmd` and choose **Run as administrator**. It copies the extension's files into
   `C:\Program Files\PostgreSQL\<version>`: `qnative.dll` into `lib`, and `qnative.control` and the SQL scripts
   `qnative--*.sql` into `share\extension`. If your PostgreSQL is in another folder, run `install.cmd "that folder"` in a command
   prompt, or copy the zip's `lib` and `share` folders into it yourself.
3. **Create the extension**, once in each database that should have the functions. It asks for the password of
   the user `postgres` that you chose in the installer:

   ```
   "C:\Program Files\PostgreSQL\17\bin\psql" -U postgres -c "CREATE EXTENSION qnative"
   ```

4. **Try it**, in psql, pgAdmin or any other client:

   ```sql
   SELECT qnative();
   SELECT * FROM qcounts('h 0; cx 0 1', 1000);
   ```

`qnative.dll` needs only PostgreSQL itself and DLLs that are part of Windows.

After an upgrade of PostgreSQL to a new major version, install the package for that version.

## Quick start: IBM Quantum from SQL

1. **Install the extension** as in [Download and install](#download-and-install).
2. **Get an API key.** On IBM Quantum Platform (quantum.cloud.ibm.com), create an API key, and copy your instance's
   CRN or name.
3. **Write it into a `config.json` on the server**, readable by the server's user only, since it holds the key:

   ```
   sudo mkdir -p /etc/qnative
   sudo nano /etc/qnative/config.json
   sudo chown postgres /etc/qnative/config.json
   sudo chmod 600 /etc/qnative/config.json
   ```

   ```json
   {
     "shots": 1024,
     "ibm": {
       "ibm_token": "your API key",
       "instance": "your instance (CRN or name)",
       "device": "ibm_fez"
     }
   }
   ```

   On Windows, put the file where the account of the PostgreSQL service can read it and other users cannot,
   such as `C:\ProgramData\qnative\config.json`, and use that path in the next step.

4. **Name the file and allow the backend**, as a superuser. `ibm` is refused until it is in `qnative.backends`:

   ```sql
   LOAD 'qnative';
   ALTER SYSTEM SET qnative.config = '/etc/qnative/config.json';
   ALTER SYSTEM SET qnative.backends = 'exact,simulator,ibm';
   SELECT pg_reload_conf();
   ```

5. **Check, then run.** In a new connection, `SELECT qnative('ibm')` shows `backend ibm: ibm ibm_fez, quantum
   hardware`, and no job is sent yet. Then:

   ```sql
   SELECT * FROM qcounts('h 0; cx 0 1', 100, 'ibm');
   ```

   The server sends the circuit to IBM, waits for the job, and returns the counts measured on real qubits. Next to
   `00` and `11` a few other outcomes appear: the device's noise. On Windows the request goes through WinHTTP, which
   is part of Windows, so Windows' proxy settings apply.

Each call is a job that uses your account's time on the device, and from now on every role that may call the
functions can send one. [Backends and settings](#backends-and-settings) shows how to allow it for some roles only.

## The functions

Each function has a page of its own, with its arguments, its defaults and its call on every platform:
[QNative functions](../functions/overview.md).

| function | returns |
| --- | --- |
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
- `qaoa` has a fifth column, `ones`: the numbers of the bits that are 1, to join with. And it is also an aggregate,
  for a cost that is rows; see [Optimization from tables](#optimization-from-tables-qaoa).

## Circuits and Hamiltonians, from text and from tables

They are written as in Excel; see [Writing circuits and Hamiltonians](excel.md#writing-circuits-and-hamiltonians). A
statement ends at a semicolon or a new line. The last character of a Pauli string, and of an outcome, is qubit 0.

```sql
SELECT * FROM qcounts('h 0; cx 0 1; ry 1 pi/2');
SELECT qenergy('II -1.0524; IZ 0.3979; ZI -0.3979; ZZ -0.0113; XX 0.1809; II 0.7200',   -- H2
               'ry 0 p0; x 1; cx 0 1', ARRAY[-2.9184]);
```

A Hamiltonian that is a table becomes that text with `string_agg`, which is plain SQL:

```sql
CREATE TABLE h2 (pauli text, coeff float8);              -- one term in each row
SELECT * FROM qvqe((SELECT string_agg(pauli || ' ' || coeff, '; ') FROM h2), 'ry 0 p0; x 1; cx 0 1');
--        energy        |      parameters
--  -1.1373060357534008 | {-2.9180556553221355}

SELECT theta, qenergy((SELECT string_agg(pauli || ' ' || coeff, '; ') FROM h2), 'ry 0 p0; x 1; cx 0 1', ARRAY[theta])
FROM generate_series(-3.2, -2.6, 0.1) AS theta;          -- the energy curve, a row for each angle
```

## Optimization from tables: QAOA

`qaoa` looks for the bits x0, x1, … (each 0 or 1) that make a cost as small as possible. The cost, the result, the
limits and how well it does are described on the Excel page, under
[Optimization with QAOA](excel.md#optimization-with-qaoa). It is in releases from v1.7.0 on.

```sql
SELECT * FROM qaoa('0 1 2; 1 2 2; 2 3 2; 3 0 2; 0 2 2;  0 -3; 1 -2; 2 -3; 3 -2');   -- the largest cut of a graph
--  bits | cost | share |        mean         | ones
--  0101 |   -4 | 0.512 | -3.9839999999999995 | {0,2}
```

In a database the cost is usually rows already. The aggregate `qaoa(i, j, w)` takes them as they are: a row
`(i, j, w)` adds `w` when bits `i` and `j` are both 1, and a row `(i, i, w)` adds `w` when bit `i` is 1. Here the
bits are assets, and the cost is low for a high return, a low risk and exactly three assets:

```sql
CREATE TABLE assets (id int PRIMARY KEY, name text, ret float8);      -- the expected return
CREATE TABLE covariance (i int, j int, c float8);                     -- of the returns, for i <= j

-- cost = 2 x risk - return + (count - 3)^2, as rows (i, j, w)
CREATE VIEW cost AS
  SELECT a.id AS i, a.id AS j, 2 * c.c - a.ret + (1 - 2 * 3) AS w
  FROM assets a JOIN covariance c ON c.i = a.id AND c.j = a.id
  UNION ALL
  SELECT c.i, c.j, 2 * 2 * c.c + 2 FROM covariance c WHERE c.i < c.j;

SELECT (qaoa(i, j, w)).* FROM cost;
--   bits  |        cost        | share |    mean     |  ones
--  100011 | -9.050199999999997 | 0.112 | -8.01663464 | {0,1,5}

WITH best AS (SELECT qaoa(i, j, w) AS r FROM cost)                    -- the answer, joined back to the names
SELECT a.name, a.ret FROM best JOIN assets a ON a.id = ANY((best.r).ones) ORDER BY a.id;
--   name  | ret
--  Bonds  | 0.03
--  Gold   | 0.05
--  Retail | 0.06
```

The data is that of the demo workbook's Portfolio sheet (six assets), and the answer is the best of the 64 choices.
`share` and `mean` change a little from run to run, as the shots do. In the first example the mirror image `1010`
is as good, and comes as often.

- With `GROUP BY`, the aggregate solves a problem for each group. Over no rows it gives `NULL`.
- The aggregate takes the cost only: 3 layers, 1000 shots, and the backend of `qnative.backend`. For other values,
  call the function with the cost as text:
  `SELECT * FROM qaoa((SELECT string_agg(i || ' ' || j || ' ' || w, ';') FROM cost), layers => 4, shots => 2000);`
- Call the function in `FROM`, as above. `SELECT (qaoa('...')).*` makes PostgreSQL call a function once for each
  column, which is five runs whose columns do not belong together. The aggregate runs once in either form.
- A cost of 18 to 20 bits keeps the server's processor busy for half a minute to two minutes, in the session's
  process. On `ibm` a call is one job, as the angles are found on the server; with `iterations` each one is a job.

## Examples and algorithms

Six files of SQL to learn from, in [`examples/postgres`](https://github.com/quantag/cpu-qpu/tree/main/examples/postgres)
and in the folder `examples` of each package after v1.9.0. Each example is a query with its result in a comment after it.

| file | what is in it |
| --- | --- |
| [`01_first_steps.sql`](https://github.com/quantag/cpu-qpu/blob/main/examples/postgres/01_first_steps.sql) | qubits, superposition, interference, entanglement; a circuit that a query writes, and one in a table; quantum random numbers |
| [`02_algorithms.sql`](https://github.com/quantag/cpu-qpu/blob/main/examples/postgres/02_algorithms.sql) | Deutsch-Jozsa, Bernstein-Vazirani, Simon, Grover's search over a table, phase estimation, Shor's factoring of 15, quantum counting, a quantum walk |
| [`03_optimization.sql`](https://github.com/quantag/cpu-qpu/blob/main/examples/postgres/03_optimization.sql) | QAOA from tables: projects with rules, Max-Cut, a portfolio for each risk aversion with `GROUP BY`, a knapsack, equal loads |
| [`04_chemistry.sql`](https://github.com/quantag/cpu-qpu/blob/main/examples/postgres/04_chemistry.sql) | the hydrogen molecule as a table, VQE and its energy curve, spin dynamics, Trotter-Suzuki, QITE with a recursive query |
| [`05_finance.sql`](https://github.com/quantag/cpu-qpu/blob/main/examples/postgres/05_finance.sql) | Monte Carlo with quantum random numbers, VaR and CVaR of a loan book, amplitude estimation, Bayesian inference |
| [`06_machine_learning.sql`](https://github.com/quantag/cpu-qpu/blob/main/examples/postgres/06_machine_learning.sql) | a quantum kernel between rows, a nearest-neighbour classifier, clustering with QAOA |

```
psql -d mydb -f 02_algorithms.sql
```

runs a file; any client can run one example at a time. The files keep their tables and functions in a schema
`quantum`, and each runs alone. Because a circuit is text, SQL writes it: the files define functions that return the
gates of a building block, and put blocks together with `string_agg` and `generate_series`. This finds a row of a
table with Grover's algorithm, and joins the answer back to the table:

```sql
SELECT s.id, s.name, s.origin
FROM qcounts(grover(4, (SELECT array_agg(id) FROM spices WHERE name = 'saffron'), 3), 1) AS c
JOIN spices s ON s.id = low_bits(c.outcome, 4);
--  id |  name   | origin
--  13 | saffron | Iran
```

`tests/test_postgres_examples.py` runs every file, and the SQL of the page Quantum in SQL, on a real server and
compares each result with the one shown.

## Backends and settings

The backend is the last argument of each function: `exact` (the default), `simulator`, `ibm` or `qdmi`, as in
[Excel](excel.md#configuration). Three settings decide the rest. They are ordinary PostgreSQL settings.

| setting | who sets it | |
| --- | --- | --- |
| `qnative.backend` | anyone | the backend of a call that names none; `exact` by default |
| `qnative.backends` | a superuser | the backends this server allows; `exact,simulator` by default |
| `qnative.config` | a superuser | the `config.json` with the devices and their API keys, a file on the server |

**Nothing goes to a quantum computer by default.** `ibm` and `qdmi` are refused until a superuser adds them to
`qnative.backends`, for the whole server as in the quick start, or for one session with `SET`. Another role cannot
change that setting, nor `qnative.config`.

Once a backend is allowed for the server, every role that may call the functions may use the device, and each call
is a job on the account of the API key. To allow it for some roles only, leave the server's list as it is and set
it for a role (`ALTER ROLE alice SET qnative.backends = 'exact,simulator,ibm'`, tested on PostgreSQL 16), or take
the functions away from `PUBLIC` with `REVOKE EXECUTE`.

`config.json` is the file of the Excel add-in; see [what goes in the file](excel.md#3-what-goes-in-the-file). Its
own `"backend"` is not used: a call's argument or `qnative.backend` chooses.

## What to know

- **The functions run inside the server**, in the process of your connection, like every C function. A fault in
  them would end the server's sessions.
- **A call waits for its result.** A job on a quantum computer can wait in a queue for minutes, and the connection
  and its transaction wait with it. A cancel, or `statement_timeout`, takes effect when the call returns.
- **A function in a query runs for each row.** On `ibm` that is a job for each row. `qrand(n)` gets `n` numbers
  with one job.
- **`qvqe` needs its `iterations`** on `ibm` and `qdmi`, where each step of the optimizer is a job.
- On `exact` and `simulator`, a circuit has up to 24 qubits.
- PostgreSQL 15 to 19, on Linux and on Windows (64-bit). The build file has what macOS needs, but that is not
  tested.

## How it works

1. A client sends `SELECT * FROM qcounts('h 0; cx 0 1', 1000)`. PostgreSQL has one process for each connection. At
   the first call of a `qnative` function, that process loads `qnative.so` (`qnative.dll` on Windows) and calls the
   C function in it directly.
2. The adapter (`qnative_pg.c`) turns the SQL values into the core's values and calls the core.
3. The core (`qnative_core.c`) reads the text as a circuit, chooses the backend and calls libqarm, which computes on
   the server's processor or, on `ibm`, compiles the circuit for the device, sends it to IBM Quantum's REST API over
   HTTPS and waits for the measurements. The [Excel page](excel.md#how-it-works) describes these steps.
4. The adapter turns the result into rows, and PostgreSQL sends them to the client. What cannot run is an ordinary
   SQL error with the core's message, such as `circuit: unknown gate "hh"`.

## Build it

For a system or a PostgreSQL that has no package. You need CMake, a C compiler and the server's headers.

**Linux** (Debian and Ubuntu; elsewhere the packages have other names):

```
sudo apt install git gcc cmake libcurl4-openssl-dev postgresql-server-dev-16
git clone https://github.com/quantag/cpu-qpu
cd cpu-qpu
cmake -S bindings/postgres -B build/postgres -DCMAKE_BUILD_TYPE=Release
cmake --build build/postgres
sudo cmake --install build/postgres
```

With several PostgreSQL versions on the machine, add `-DPG_CONFIG=/usr/lib/postgresql/16/bin/pg_config` to the first
`cmake` line.

**Windows**, for the PostgreSQL of the installer (it has the headers and `postgres.lib`): install Visual Studio or
the Build Tools for Visual Studio with **Desktop development with C++**, and Git. Then, in an "x64 Native Tools
Command Prompt for VS" run as an administrator:

```
git clone https://github.com/quantag/cpu-qpu
cd cpu-qpu
cmake -S bindings\postgres -B build\postgres -DPG_CONFIG="C:\Program Files\PostgreSQL\17\bin\pg_config.exe"
cmake --build build\postgres --config Release
cmake --install build\postgres --config Release
```

The last command copies the extension's files into PostgreSQL's directories. Then `CREATE EXTENSION qnative`, as above.
`packaging/build_postgres.py` makes the packages of the releases.

## Files

| file in `bindings/postgres` | |
| --- | --- |
| `qnative_pg.c` | the adapter: SQL values to the core's, results to rows, the settings |
| `qnative--1.0.sql` | the SQL functions of version 1.0 |
| `qnative--1.0--1.1.sql` | what version 1.1 adds: `qaoa`. `CREATE EXTENSION` runs both scripts; `ALTER EXTENSION qnative UPDATE` runs this one |
| `qnative.control` | the extension's description for PostgreSQL |
| `bindings/core/qnative_core.c` | the functions themselves, the same for every host |

`tests/test_postgres.py` builds the extension, starts a server of its own and calls every function, on Linux and on
Windows. It runs the same calls through the Excel add-in and checks that both give the same numbers, and it sends a
job from SQL to a stand-in for IBM's REST API. Each package of a release is installed with its own installer and
passes the same test on its PostgreSQL before it is published.
