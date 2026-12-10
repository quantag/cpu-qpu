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
SELECT qnative();                                        -- what is loaded
```

SQL does not mind the case of a name, so `SELECT QRAND()` works as in Excel.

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

## Quick start on Linux

For a PostgreSQL server you run yourself (managed PostgreSQL services do not take extensions of your own). The
commands are for Debian and Ubuntu; elsewhere the packages have other names.

1. **Find your PostgreSQL's version**: `psql --version`. The examples use 16.
2. **Install what the build needs**: a C compiler, CMake, libcurl, and the server's headers for that version.

   ```
   sudo apt install git gcc cmake libcurl4-openssl-dev postgresql-server-dev-16
   ```

3. **Build and install the extension.**

   ```
   git clone https://github.com/quantag/cpu-qpu
   cd cpu-qpu
   cmake -S bindings/postgres -B build/postgres -DCMAKE_BUILD_TYPE=Release
   cmake --build build/postgres
   sudo cmake --install build/postgres
   ```

   The last command copies three files: `qnative.so` into PostgreSQL's library directory, and `qnative.control` and
   `qnative--1.0.sql` into its `extension` directory. With several PostgreSQL versions on the machine, add
   `-DPG_CONFIG=/usr/lib/postgresql/16/bin/pg_config` to the first `cmake` line.

4. **Create the extension**, once in each database that should have the functions, as a superuser:

   ```
   sudo -u postgres psql -c "CREATE EXTENSION qnative"
   ```

5. **Try it**, from any client and as any user:

   ```sql
   SELECT qnative();
   -- QNative for PostgreSQL 1.0 (libqarm 1.0.0, QISA 1.4); backend exact: exact results on this computer; config: none
   SELECT * FROM qcounts('h 0; cx 0 1', 1000);
   --  outcome | count
   --  00      |   507
   --  11      |   493
   ```

A library built for one major version of PostgreSQL is not loaded by another: after an upgrade of PostgreSQL, build
and install again.

## Quick start on Windows

For the PostgreSQL of the installer from postgresql.org (64-bit). It comes with the headers and the `postgres.lib`
that the build needs.

1. **Install what the build needs**: Visual Studio, or the free Build Tools for Visual Studio, with the workload
   **Desktop development with C++** (it includes CMake), and Git for Windows.
2. **Open "x64 Native Tools Command Prompt for VS" as an administrator** (right-click, **Run as administrator**).
   The install step below copies files into `C:\Program Files\PostgreSQL`.
3. **Build and install the extension.** Put your PostgreSQL's version in place of 17:

   ```
   git clone https://github.com/quantag/cpu-qpu
   cd cpu-qpu
   cmake -S bindings\postgres -B build\postgres -DPG_CONFIG="C:\Program Files\PostgreSQL\17\bin\pg_config.exe"
   cmake --build build\postgres --config Release
   cmake --install build\postgres --config Release
   ```

   The last command copies three files: `qnative.dll` into PostgreSQL's `lib` folder, and `qnative.control` and
   `qnative--1.0.sql` into `share\extension`.

4. **Create the extension**, once in each database that should have the functions. It asks for the password of
   the user `postgres` that you chose in the installer:

   ```
   "C:\Program Files\PostgreSQL\17\bin\psql" -U postgres -c "CREATE EXTENSION qnative"
   ```

5. **Try it**, in psql, pgAdmin or any other client:

   ```sql
   SELECT qnative();
   SELECT * FROM qcounts('h 0; cx 0 1', 1000);
   ```

`qnative.dll` needs only PostgreSQL itself and DLLs that are part of Windows. A library built for one major version
of PostgreSQL is not loaded by another.

## Quick start: IBM Quantum from SQL

1. **Install the extension** as in the quick start for your system, above.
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

| function | returns |
| --- | --- |
| `qnative([backend])` | text: the version, the backend, the config file in use |
| `qrand([backend])` | one number from 0 to 1 |
| `qrand(n, [backend])` | `n` numbers, as rows, from one call of the backend |
| `qcounts(circuit, [shots], [backend], [outcomes])` | rows `(outcome text, count bigint)`; `shots` is 1000 |
| `qenergy(hamiltonian, ansatz, [parameters], [shots], [backend])` | one energy |
| `qvqe(hamiltonian, ansatz, [start], [backend], [iterations])` | one row `(energy, parameters float8[])` |
| `qevolve(hamiltonian, observable, times, [initial], [accuracy], [backend])` | rows `(t, value)` |

An argument left out, or `NULL`, takes its default. Arguments can be given by name:
`qcounts('h 0', backend => 'simulator')`.

What differs from Excel is only what a sheet has and SQL has not:

- A range of cells is text here (`'h 0; cx 0 1'`), and a list of numbers is an array (`ARRAY[0, 0.5, 1]`).
- A result that fills cells is rows here: `SELECT * FROM qcounts(...)`.
- `qrand` has no rows and columns: it gives one number, or `n` rows.
- `qenergy` gives one energy for one set of parameters. Call it for each row of a query to get many.
- With `outcomes`, `qcounts` gives a row for each outcome asked for, with the count 0 when it did not come.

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
- Linux, and Windows (64-bit, built with Visual Studio). The build file has what macOS needs, but that is not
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

## Files

| file in `bindings/postgres` | |
| --- | --- |
| `qnative_pg.c` | the adapter: SQL values to the core's, results to rows, the settings |
| `qnative--1.0.sql` | the SQL functions of version 1.0 |
| `qnative.control` | the extension's description for PostgreSQL |
| `bindings/core/qnative_core.c` | the functions themselves, the same for every host |

`tests/test_postgres.py` builds the extension, starts a server of its own and calls every function, on Linux and on
Windows. It runs the same calls through the Excel add-in and checks that both give the same numbers, and it sends a
job from SQL to a stand-in for IBM's REST API.
