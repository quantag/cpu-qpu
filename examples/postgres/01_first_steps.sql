-- SPDX-License-Identifier: Apache-2.0
-- Copyright 2026 Quantag IT Solutions GmbH
--
-- QNative for PostgreSQL: first steps. Qubits, superposition, entanglement and quantum random numbers, each as a
-- query. Run the file in psql (psql -f 01_first_steps.sql), or paste one example at a time into pgAdmin or any
-- other client. The comment after a query shows its result.
--
-- Once in the database, as a superuser:  CREATE EXTENSION qnative;
-- Everything here runs on the server's own processor (the backend "exact"). Nothing is sent anywhere.

CREATE SCHEMA IF NOT EXISTS quantum;
SET search_path TO quantum, public;


-- ## Is the extension there?
SELECT qnative();
--  qnative
--  QNative for PostgreSQL 1.1 (libqarm 1.0.0, QISA 1.4); backend exact: exact results on this computer; config: none
--  (yours will differ)


-- ## One qubit, measured
-- A circuit is text: one gate after another, with semicolons between them. Every qubit starts at 0, and all of
-- them are measured at the end. qcounts runs the circuit 1000 times and gives a row for each outcome.
-- "x 0" flips qubit 0, so it is always measured as 1.
SELECT * FROM qcounts('x 0');
--  outcome | count
--        1 |  1000


-- ## Superposition
-- "h 0" (a Hadamard gate) puts the qubit halfway between 0 and 1: each measurement gives one of them, at random.
SELECT * FROM qcounts('h 0') ORDER BY outcome;
--  outcome | count
--        0 |   476
--        1 |   524
--  (the numbers vary a little from run to run)


-- ## Interference
-- A second Hadamard does not make it "more random": the two ways to reach 1 cancel, and the qubit is back at 0,
-- every time. This is what a coin cannot do.
SELECT * FROM qcounts('h 0; h 0');
--  outcome | count
--        0 |  1000


-- ## Turning by an angle
-- "ry 0 angle" turns the qubit by an angle (in radians): it is then 1 with probability sin^2(angle / 2). A row for
-- each angle: SQL builds the circuit's text, and the measured share follows the formula.
SELECT round(angle, 2) AS angle,
       round((SELECT count FROM qcounts('ry 0 ' || angle, 2000, outcomes => ARRAY['1'])) / 2000.0, 3) AS measured,
       round(sin(angle / 2)::numeric ^ 2, 3) AS sin2
FROM generate_series(0, pi()::numeric, pi()::numeric / 6) AS angle;
--  angle | measured | sin2
--   0.00 |    0.000 | 0.000
--   0.52 |    0.067 | 0.067
--   1.05 |    0.243 | 0.250
--   1.57 |    0.510 | 0.500
--   2.09 |    0.756 | 0.750
--   2.62 |    0.929 | 0.933
--   3.14 |    1.000 | 1.000
--  (the numbers vary a little from run to run)


-- ## Entanglement: a Bell pair
-- "cx 0 1" flips qubit 1 when qubit 0 is 1. After a Hadamard on qubit 0, the two qubits are 00 or 11, never 01 or
-- 10: each is random, and they always agree. An outcome is written with qubit 0 last.
SELECT * FROM qcounts('h 0; cx 0 1', 1000, outcomes => ARRAY['00', '01', '10', '11']);
--  outcome | count
--  00      |   509
--  01      |     0
--  10      |     0
--  11      |   491
--  (the numbers vary a little from run to run)


-- ## A circuit that a query writes: n entangled qubits
-- A GHZ state: one Hadamard, then a chain of cx. The gates are rows, and string_agg makes them the circuit.
CREATE OR REPLACE FUNCTION ghz(n int) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT 'h 0; ' || string_agg(format('cx %s %s', q - 1, q), '; ' ORDER BY q) FROM generate_series(1, n - 1) AS q
$$;
SELECT ghz(5);
--  ghz
--  h 0; cx 0 1; cx 1 2; cx 2 3; cx 3 4
SELECT * FROM qcounts(ghz(5)) ORDER BY outcome;
--  outcome | count
--  00000   |   495
--  11111   |   505
--  (the numbers vary a little from run to run)


-- ## A circuit in a table
-- One gate in each row. The table is the program: change a row and run the query again.
DROP TABLE IF EXISTS teleport_gates;
CREATE TABLE teleport_gates (step int PRIMARY KEY, gate text, what text);
INSERT INTO teleport_gates VALUES
  (1, 'ry 0 1.2',  'the state to send: qubit 0 is 1 with probability sin^2(0.6) = 0.319'),
  (2, 'h 1',       'a Bell pair of qubits 1 and 2, shared by the sender and the receiver'),
  (3, 'cx 1 2',    ''),
  (4, 'cx 0 1',    'the sender entangles its qubit with its half of the pair'),
  (5, 'h 0',       ''),
  (6, 'cx 1 2',    'the corrections, which depend on the sender''s two bits'),
  (7, 'cz 0 2',    '');
-- Quantum teleportation: afterwards qubit 2 (the first character of an outcome) is 1 as often as qubit 0 was
-- going to be, although nothing was copied.
SELECT left(outcome, 1) AS qubit_2, sum(count) AS shots, round(sum(count) / 4000.0, 3) AS share
FROM qcounts((SELECT string_agg(gate, '; ' ORDER BY step) FROM teleport_gates), 4000)
GROUP BY 1 ORDER BY 1;
--  qubit_2 | shots | share
--        0 |  2718 | 0.680
--        1 |  1282 | 0.321
--  (the numbers vary a little from run to run)


-- ## Measuring in another direction
-- qenergy gives the mean value of an observable in the state a circuit prepares. For the Bell pair, Z on both
-- qubits always agree (ZZ = 1) and so do X on both (XX = 1), while one qubit alone is random (mean 0). No pair of
-- coins has both correlations: this is what makes the pair entangled.
SELECT obs, round(qenergy(obs, 'h 0; cx 0 1')::numeric, 6) AS mean
FROM unnest(ARRAY['ZZ', 'XX', 'IZ', 'ZI']) AS obs;
--  obs | mean
--  ZZ  | 1.000000
--  XX  | 1.000000
--  IZ  | 0.000000
--  ZI  | 0.000000


-- ## Quantum random numbers
-- qrand() is a random number from 0 to 1 that comes from measuring qubits; qrand(n) gives n of them as rows.
SELECT qrand();
--  qrand
--  0.7543056919988095
--  (yours will differ)
SELECT * FROM qrand(3);
--  qrand
--   0.9870151052232207
--   0.2791167020066688
--  0.20832798797114738
--  (yours will differ)


-- ## Dice, and a random sample of a table
SELECT 1 + floor(6 * r)::int AS die FROM qrand(5) AS r;
--  die
--    6
--    1
--    5
--    6
--    5
--  (yours will differ)
-- Three rows of a table, drawn by qubits: number the rows, and order them by a quantum random number.
DROP TABLE IF EXISTS customers;
CREATE TABLE customers (id int PRIMARY KEY, name text);
INSERT INTO customers VALUES (1, 'Ada'), (2, 'Bela'), (3, 'Chen'), (4, 'Dana'), (5, 'Emil'), (6, 'Fay'), (7, 'Gus'), (8, 'Hana');
SELECT c.id, c.name
FROM (SELECT id, name, row_number() OVER (ORDER BY id) AS n FROM customers) c
JOIN (SELECT r, row_number() OVER () AS n FROM qrand((SELECT count(*)::int FROM customers)) AS r) q USING (n)
ORDER BY q.r LIMIT 3;
--  id | name
--   5 | Emil
--   8 | Hana
--   4 | Dana
--  (yours will differ)


-- ## Monte Carlo: pi from random points
-- 2000 random points in a square; the share inside the quarter circle is pi / 4.
SELECT round(4.0 * count(*) FILTER (WHERE x * x + y * y <= 1) / count(*), 2) AS pi
FROM (SELECT r AS x, lead(r) OVER (ORDER BY n) AS y, n
      FROM (SELECT r, row_number() OVER () AS n FROM qrand(4000) AS r) t) p
WHERE n % 2 = 1;
--  pi
--  3.14
--  (the numbers vary a little from run to run)
