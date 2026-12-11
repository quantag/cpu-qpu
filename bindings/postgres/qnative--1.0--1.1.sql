-- SPDX-License-Identifier: Apache-2.0
-- Copyright 2026 Quantag IT Solutions GmbH
--
-- QNative for PostgreSQL, from 1.0 to 1.1: qaoa, as a function and as an aggregate over rows. CREATE EXTENSION
-- runs it after qnative--1.0.sql; in a database that has 1.0: ALTER EXTENSION qnative UPDATE;
\echo Use "CREATE EXTENSION qnative" or "ALTER EXTENSION qnative UPDATE" to load this file. \quit

CREATE TYPE qaoa_result AS (bits text, cost double precision, share double precision, mean double precision, ones integer[]);
COMMENT ON TYPE qaoa_result IS
'What qaoa found: the best x as bits (x0 is the last character), its cost, its share of the shots, the mean cost of '
'the shots, and the variables that are 1.';

CREATE FUNCTION qaoa(cost text, layers integer DEFAULT NULL, shots integer DEFAULT NULL, backend text DEFAULT NULL,
                     iterations integer DEFAULT NULL) RETURNS qaoa_result
AS 'MODULE_PATHNAME', 'qaoa' LANGUAGE C VOLATILE COST 100000;
COMMENT ON FUNCTION qaoa(text, integer, integer, text, integer) IS
'Looks for the bits x that make a cost small (QAOA). The cost: rows "i j w" for w x_i x_j and "i w" for w x_i (a QUBO), '
'or rows of a string of I and Z and its coefficient. On ibm and qdmi the angles are trained on the server and one '
'job measures the circuit, unless iterations are given: then each is a job.';

CREATE FUNCTION qaoa_row(state text, i integer, j integer, w double precision) RETURNS text
AS 'MODULE_PATHNAME', 'qaoa_row' LANGUAGE C IMMUTABLE;
CREATE FUNCTION qaoa_rows(state text) RETURNS qaoa_result
AS 'MODULE_PATHNAME', 'qaoa' LANGUAGE C VOLATILE STRICT COST 100000;
CREATE AGGREGATE qaoa(i integer, j integer, w double precision) (SFUNC = qaoa_row, STYPE = text, FINALFUNC = qaoa_rows);
COMMENT ON AGGREGATE qaoa(integer, integer, double precision) IS
'QAOA over the rows of a query: each row (i, j, w) is the term w x_i x_j of the cost (i = j: w x_i). With GROUP BY, '
'a problem for each group; no rows: NULL. The backend is the setting qnative.backend.';
