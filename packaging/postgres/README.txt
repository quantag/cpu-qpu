QNative for PostgreSQL __MAJOR__ (__VERSION__, __SYSTEM__)
=====================================================================

The extension "qnative": quantum functions in SQL, with libqarm built in.

    SELECT qrand();
    SELECT * FROM qcounts('h 0; cx 0 1', 1000);
    SELECT * FROM qvqe('ZZ 1; XI 0.5; IX 0.5', 'ry 0 p0; ry 1 p1; cx 0 1');
    SELECT * FROM qaoa('0 1 2; 0 -1; 1 -1');

This package is for PostgreSQL __MAJOR__ only (a library built for one major version of PostgreSQL is not
loaded by another), on __SYSTEM__, for a server you run yourself.

Install
-------
__INSTALL__

Then, once in each database that should have the functions, as a superuser:

    CREATE EXTENSION qnative;
    SELECT qnative();

A database that already has an earlier version of the extension gets the new functions with:

    ALTER EXTENSION qnative UPDATE;

Everything runs on the server's own processor. A quantum computer (IBM Quantum) is used only after a
superuser has allowed it and a call says 'ibm'. Quick starts, the functions and the settings:

    https://quantag.github.io/cpu-qpu/runtimes/postgres.html

The folder examples has SQL to learn from, each query with its result in a comment: first steps, the textbook
algorithms (Grover over a table, Shor, ...), optimization from tables, molecules, finance, machine learning.
An introduction: https://quantag.github.io/cpu-qpu/postgres/

Files
-----
__FILES__

Source: https://github.com/quantag/cpu-qpu (bindings/postgres, bindings/core, runtime/libqarm). Apache-2.0.
