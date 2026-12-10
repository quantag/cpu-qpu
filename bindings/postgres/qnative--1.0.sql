-- SPDX-License-Identifier: Apache-2.0
-- Copyright 2026 Quantag IT Solutions GmbH
--
-- QNative for PostgreSQL 1.0: the SQL side of the extension. Each function is a C function of the extension's
-- library (qnative_pg.c), with the names, the arguments and the defaults of QNative's functions in every host.
-- An argument left out, or NULL, takes its default. The backend is the last argument of a function, or the setting
-- qnative.backend; a server allows the backends of qnative.backends ('exact,simulator' unless a superuser adds
-- ibm or qdmi).
\echo Use "CREATE EXTENSION qnative" to load this file. \quit

CREATE FUNCTION qnative(backend text DEFAULT NULL) RETURNS text
AS 'MODULE_PATHNAME', 'qnative' LANGUAGE C STABLE COST 1000;
COMMENT ON FUNCTION qnative(text) IS
'QNative: its version, the backend of a call (exact, simulator, ibm or qdmi) and the config.json in use.';

CREATE FUNCTION qrand(backend text DEFAULT NULL) RETURNS double precision
AS 'MODULE_PATHNAME', 'qrand' LANGUAGE C VOLATILE COST 1000;
COMMENT ON FUNCTION qrand(text) IS
'A random number from 0 to 1. With the backend ibm or qdmi it is measured on a quantum computer.';

CREATE FUNCTION qrand(n integer, backend text DEFAULT NULL) RETURNS SETOF double precision
AS 'MODULE_PATHNAME', 'qrand_n' LANGUAGE C VOLATILE COST 1000 ROWS 100;
COMMENT ON FUNCTION qrand(integer, text) IS
'n random numbers from 0 to 1, as rows, from one call of the backend (one job on a quantum computer).';

CREATE FUNCTION qcounts(circuit text, shots integer DEFAULT NULL, backend text DEFAULT NULL, outcomes text[] DEFAULT NULL)
RETURNS TABLE(outcome text, count bigint)
AS 'MODULE_PATHNAME', 'qcounts' LANGUAGE C VOLATILE COST 10000 ROWS 16;
COMMENT ON FUNCTION qcounts(text, integer, text, text[]) IS
'Runs a quantum circuit ("h 0; cx 0 1") and measures every qubit: each outcome and how often it came (shots: 1000). '
'With outcomes, a row for each of those, its count 0 when it did not come.';

CREATE FUNCTION qenergy(hamiltonian text, ansatz text, parameters double precision[] DEFAULT NULL,
                        shots integer DEFAULT NULL, backend text DEFAULT NULL) RETURNS double precision
AS 'MODULE_PATHNAME', 'qenergy' LANGUAGE C VOLATILE COST 10000;
COMMENT ON FUNCTION qenergy(text, text, double precision[], integer, text) IS
'The energy of a Hamiltonian ("ZZ 0.5; XI 0.2") in the state an ansatz circuit prepares ("ry 0 p0; x 1; cx 0 1"), '
'for one set of parameters.';

CREATE FUNCTION qvqe(hamiltonian text, ansatz text, start double precision[] DEFAULT NULL, backend text DEFAULT NULL,
                     iterations integer DEFAULT NULL, OUT energy double precision, OUT parameters double precision[])
AS 'MODULE_PATHNAME', 'qvqe' LANGUAGE C VOLATILE COST 100000;
COMMENT ON FUNCTION qvqe(text, text, double precision[], text, integer) IS
'Finds the parameters with the lowest energy (VQE): the energy and the parameters. On ibm and qdmi each iteration '
'is a job, so the iterations must be given.';

CREATE FUNCTION qevolve(hamiltonian text, observable text, times double precision[], initial text DEFAULT NULL,
                        accuracy double precision DEFAULT NULL, backend text DEFAULT NULL)
RETURNS TABLE(t double precision, value double precision)
AS 'MODULE_PATHNAME', 'qevolve' LANGUAGE C VOLATILE COST 10000 ROWS 100;
COMMENT ON FUNCTION qevolve(text, text, double precision[], text, double precision, text) IS
'Time evolution under a Hamiltonian: the value of an observable ("ZIII", or terms as for the Hamiltonian) at each '
'time, from the state initial (bits such as 0101; all 0).';
