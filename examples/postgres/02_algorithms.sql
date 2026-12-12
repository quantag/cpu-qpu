-- SPDX-License-Identifier: Apache-2.0
-- Copyright 2026 Quantag IT Solutions GmbH
--
-- QNative for PostgreSQL: the textbook quantum algorithms, in SQL. Deutsch-Jozsa, Bernstein-Vazirani, Simon,
-- Grover's search over a table, the quantum Fourier transform and phase estimation, Shor's factoring of 15,
-- quantum counting, and a quantum walk.
--
-- A circuit is text, so SQL writes it: a function returns the gates of a building block, string_agg and
-- generate_series put blocks together, and the measured outcomes are rows to group, join and filter.
-- The comment after a query shows its result. An outcome is the measured bits with qubit 0 last.
--
-- Once in the database, as a superuser:  CREATE EXTENSION qnative;      (PostgreSQL 15 or later)

CREATE SCHEMA IF NOT EXISTS quantum;
SET search_path TO quantum, public;


-- ## Building blocks
-- Gates the language does not have, made from those it has. They are ordinary SQL functions that return text.

-- h (or any one-qubit gate) on qubits first .. first + n - 1
CREATE OR REPLACE FUNCTION on_all(gate text, n int, first int DEFAULT 0) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT string_agg(gate || ' ' || q, '; ' ORDER BY q) FROM generate_series(first, first + n - 1) AS q
$$;

-- a controlled phase: the state where both qubits are 1 gets the phase e^(i theta)
CREATE OR REPLACE FUNCTION cphase(theta float8, c int, t int) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT format('rz %1$s %3$s; cx %1$s %2$s; rz %2$s %4$s; cx %1$s %2$s; rz %2$s %3$s', c, t, theta / 2, -theta / 2)
$$;

-- a sign flip of the state where all the given qubits are 1 (a multi-controlled Z). From four qubits on it needs
-- helper qubits, which start and end at 0: helper, helper + 1, ...
CREATE OR REPLACE FUNCTION flip_all_ones(q int[], helper int) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE cardinality(q)
    WHEN 1 THEN format('z %s', q[1])
    WHEN 2 THEN format('cz %s %s', q[1], q[2])
    WHEN 3 THEN format('h %3$s; ccx %1$s %2$s %3$s; h %3$s', q[1], q[2], q[3])
    ELSE (
      WITH ladder AS (
        SELECT 0 AS i, format('ccx %s %s %s', q[1], q[2], helper) AS gate
        UNION ALL
        SELECT i, format('ccx %s %s %s', q[i + 2], helper + i - 1, helper + i)
        FROM generate_series(1, cardinality(q) - 3) AS i)
      SELECT string_agg(gate, '; ' ORDER BY i)
             || format('; cz %s %s; ', helper + cardinality(q) - 3, q[cardinality(q)])
             || string_agg(gate, '; ' ORDER BY i DESC)
      FROM ladder)
  END
$$;

-- the inverse quantum Fourier transform on n qubits (qubit "first" is the lowest bit)
CREATE OR REPLACE FUNCTION iqft(n int, first int DEFAULT 0) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT concat_ws('; ',
    (SELECT string_agg(format('swap %s %s', first + q, first + n - 1 - q), '; ' ORDER BY q)
     FROM generate_series(0, n / 2 - 1) AS q),
    (SELECT string_agg(concat_ws('; ',
              (SELECT string_agg(cphase(-pi() / (1 << (j - m)), first + m, first + j), '; ' ORDER BY m)
               FROM generate_series(0, j - 1) AS m),
              format('h %s', first + j)), '; ' ORDER BY j)
     FROM generate_series(0, n - 1) AS j))
$$;

-- an outcome's last n bits as a number (the qubits 0 .. n - 1)
CREATE OR REPLACE FUNCTION low_bits(outcome text, n int) RETURNS int LANGUAGE sql IMMUTABLE AS $$
  SELECT (SELECT coalesce(sum((substr(right(outcome, n), n - b, 1) = '1')::int << b), 0) FROM generate_series(0, n - 1) AS b)::int
$$;

SELECT flip_all_ones(ARRAY[0, 1, 2, 3], 4) AS four_qubits;
--  four_qubits
--  ccx 0 1 4; ccx 2 4 5; cz 5 3; ccx 2 4 5; ccx 0 1 4
SELECT iqft(2) AS inverse_qft_on_2_qubits;
--  inverse_qft_on_2_qubits
--  swap 0 1; h 0; rz 0 -0.7853981633974483; cx 0 1; rz 1 0.7853981633974483; cx 0 1; rz 1 -0.7853981633974483; h 1


-- ## Deutsch-Jozsa: constant or balanced, with one look
-- A function of 3 bits is promised to be constant (the same for every input) or balanced (1 for exactly half of
-- them). Classically up to 5 of the 8 inputs must be tried. The quantum circuit asks once, for all inputs in
-- superposition: the inputs come back as 000 exactly when the function is constant.
-- The function is a circuit (the "oracle") that flips qubit 3 where f(x) = 1.
DROP TABLE IF EXISTS dj_functions;
CREATE TABLE dj_functions (name text PRIMARY KEY, oracle text);
INSERT INTO dj_functions VALUES
  ('f(x) = 0',              'x 3; x 3'),
  ('f(x) = 1',              'x 3'),
  ('f(x) = x0',             'cx 0 3'),
  ('f(x) = x0 xor x1 xor x2', 'cx 0 3; cx 1 3; cx 2 3');

SELECT f.name, c.outcome, c.count,
       CASE WHEN right(c.outcome, 3) = '000' THEN 'constant' ELSE 'balanced' END AS verdict
FROM dj_functions f,
     LATERAL qcounts(concat_ws('; ', 'x 3', on_all('h', 4), f.oracle, on_all('h', 3), 'h 3; x 3'), 100) AS c
ORDER BY f.name;
--  name                    | outcome | count | verdict
--  f(x) = 0                | 0000    |   100 | constant
--  f(x) = 1                | 0000    |   100 | constant
--  f(x) = x0               | 0001    |   100 | balanced
--  f(x) = x0 xor x1 xor x2 | 0111    |   100 | balanced


-- ## Bernstein-Vazirani: a hidden bit string, with one look
-- A function f(x) = s.x (the parity of the bits of x picked by a secret s). Classically the n bits of s take n
-- questions; the quantum circuit reads all of s in one. Here the secrets are rows, and one shot reads each.
CREATE OR REPLACE FUNCTION bernstein_vazirani(secret text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT concat_ws('; ', format('x %s', n), on_all('h', n + 1),
           (SELECT string_agg(format('cx %s %s', b, n), '; ' ORDER BY b)          -- the oracle: f(x) = s.x into qubit n
            FROM generate_series(0, n - 1) AS b WHERE substr(secret, n - b, 1) = '1'),
           on_all('h', n), format('h %s; x %s', n, n))
  FROM (SELECT length(secret) AS n) AS t
$$;

DROP TABLE IF EXISTS vault;
CREATE TABLE vault (door int PRIMARY KEY, secret text);
INSERT INTO vault VALUES (1, '1011'), (2, '0110'), (3, '110101'), (4, '10000001');

SELECT v.door, v.secret, right(c.outcome, length(v.secret)) AS read_in_one_shot
FROM vault v, LATERAL qcounts(bernstein_vazirani(v.secret), 1) AS c ORDER BY v.door;
--  door | secret   | read_in_one_shot
--     1 | 1011     | 1011
--     2 | 0110     | 0110
--     3 | 110101   | 110101
--     4 | 10000001 | 10000001


-- ## Simon: a hidden period, exponentially faster
-- f(x) = f(x xor s) for a hidden s. Classically finding s takes about 2^(n/2) questions. Each run of the quantum
-- circuit gives a random y with y.s = 0 (an even number of common 1s); a few of them pin s down.
-- Here n = 3 and s = 110. Qubits 0-2 hold x, qubits 3-5 hold f(x): a copy of x, with s added where the lowest
-- bit of x that s has is 1.
CREATE OR REPLACE FUNCTION simon(s text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT concat_ws('; ', on_all('h', n),
           (SELECT string_agg(format('cx %s %s', b, n + b), '; ' ORDER BY b) FROM generate_series(0, n - 1) AS b),
           (SELECT string_agg(format('cx %s %s', strpos(reverse(s), '1') - 1, n + b), '; ' ORDER BY b)
            FROM generate_series(0, n - 1) AS b WHERE substr(s, n - b, 1) = '1'),
           on_all('h', n))
  FROM (SELECT length(s) AS n) AS t
$$;

DROP TABLE IF EXISTS simon_runs;
CREATE TABLE simon_runs AS
  SELECT right(outcome, 3) AS y, sum(count) AS count FROM qcounts(simon('110'), 200) GROUP BY 1;
SELECT y, count > 0 AS seen FROM simon_runs ORDER BY y;
--  y   | seen
--  000 | t
--  001 | t
--  110 | t
--  111 | t
-- The classical part, in SQL: the s (not 000) that has an even overlap with every y that was measured.
SELECT s::bit(3)::text AS hidden_s
FROM generate_series(1, 7) AS s
WHERE NOT EXISTS (SELECT 1 FROM simon_runs WHERE bit_count(y::bit(3) & s::bit(3)) % 2 = 1);
--  hidden_s
--       110


-- ## Grover: searching a table without an index
-- 16 rows, one of them wanted. Asking "is it this one?" row by row takes 8 questions on average. Grover's
-- algorithm asks about all rows at once and needs 3 rounds: about (pi / 4) sqrt(16).
-- A round is the oracle (a sign flip of the wanted row's number) and the diffusion (a reflection about the mean).
CREATE OR REPLACE FUNCTION grover(n int, wanted int[], rounds int) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT concat_ws('; ', on_all('h', n), (
    SELECT string_agg(concat_ws('; ',
             (SELECT string_agg(concat_ws('; ',                                -- the oracle, for each wanted number
                       (SELECT string_agg(format('x %s', b), '; ') FROM generate_series(0, n - 1) AS b WHERE (w >> b) & 1 = 0),
                       flip_all_ones(ARRAY(SELECT generate_series(0, n - 1)), n),
                       (SELECT string_agg(format('x %s', b), '; ') FROM generate_series(0, n - 1) AS b WHERE (w >> b) & 1 = 0)),
                     '; ') FROM unnest(wanted) AS w),
             on_all('h', n), on_all('x', n),                                   -- the diffusion
             flip_all_ones(ARRAY(SELECT generate_series(0, n - 1)), n),
             on_all('x', n), on_all('h', n)), '; ')
    FROM generate_series(1, rounds)))
$$;

DROP TABLE IF EXISTS spices;
CREATE TABLE spices (id int PRIMARY KEY, name text, origin text);
INSERT INTO spices VALUES
  (0, 'anise', 'Egypt'), (1, 'basil', 'India'), (2, 'cardamom', 'India'), (3, 'cinnamon', 'Sri Lanka'),
  (4, 'clove', 'Indonesia'), (5, 'cumin', 'Iran'), (6, 'dill', 'Russia'), (7, 'fennel', 'Italy'),
  (8, 'ginger', 'China'), (9, 'mace', 'Indonesia'), (10, 'nutmeg', 'Indonesia'), (11, 'paprika', 'Hungary'),
  (12, 'pepper', 'India'), (13, 'saffron', 'Iran'), (14, 'thyme', 'Spain'), (15, 'vanilla', 'Mexico');

-- The probability of measuring the wanted row (saffron, 13) after each number of rounds: it rises, then falls.
SELECT rounds,
       (SELECT round(sum(count) / 1000.0, 2) FROM qcounts(grover(4, ARRAY[13], rounds))
        WHERE low_bits(outcome, 4) = 13) AS found,
       round(sin((2 * rounds + 1) * asin(1 / 4.0))::numeric ^ 2, 2) AS theory
FROM generate_series(0, 5) AS rounds;
--  rounds | found | theory
--       0 |  0.06 |   0.06
--       1 |  0.46 |   0.47
--       2 |  0.91 |   0.91
--       3 |  0.96 |   0.96
--       4 |  0.58 |   0.58
--       5 |  0.13 |   0.13
--  (the numbers vary a little from run to run)

-- The search itself: one shot after 3 rounds, joined back to the table.
SELECT s.id, s.name, s.origin
FROM qcounts(grover(4, (SELECT array_agg(id) FROM spices WHERE name = 'saffron'), 3), 1) AS c
JOIN spices s ON s.id = low_bits(c.outcome, 4);
--  id | name    | origin
--  13 | saffron | Iran

-- Several rows can be wanted: M of N need about (pi / 4) sqrt(N / M) rounds. The oracle is built from the rows a
-- condition picks. (Here PostgreSQL evaluates the condition to write the oracle. On a quantum computer that
-- searches data it cannot read, the oracle is a circuit that computes the condition.)
WITH wanted AS (SELECT array_agg(id) AS ids FROM spices WHERE origin = 'Indonesia')
SELECT s.name, c.count
FROM wanted, LATERAL qcounts(grover(4, ids, round(pi() / 4 * sqrt(16.0 / cardinality(ids)) - 0.5)::int), 6000) AS c
JOIN spices s ON s.id = low_bits(c.outcome, 4)
WHERE c.count > 600 ORDER BY s.name;
--  name   | count
--  clove  |  1905
--  mace   |  1889
--  nutmeg |  1883
--  (the numbers vary a little from run to run)


-- ## Phase estimation, with the quantum Fourier transform
-- A gate U multiplies its eigenstate by e^(2 pi i phase). The phase cannot be measured directly; phase estimation
-- writes it into counting qubits. Counting qubit k controls U 2^k times, and the inverse Fourier transform turns
-- the phases into the binary digits of the phase. Here U is a phase gate on qubit 4, which is set to 1; four
-- counting qubits read the phase to 1/16.
CREATE OR REPLACE FUNCTION phase_estimation(phase float8, n int DEFAULT 4) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT concat_ws('; ', format('x %s', n), on_all('h', n),
           (SELECT string_agg(cphase(2 * pi() * phase * (1 << k), k, n), '; ' ORDER BY k) FROM generate_series(0, n - 1) AS k),
           iqft(n))
$$;

SELECT low_bits(outcome, 4) AS y, round(low_bits(outcome, 4) / 16.0, 4) AS phase_read, count
FROM qcounts(phase_estimation(5 / 16.0)) ORDER BY count DESC;
--  y | phase_read | count
--  5 |     0.3125 |  1000
-- A phase between two grid points spreads over its neighbours; the nearest ones come most often.
SELECT y, round(y / 16.0, 4) AS phase_read, coalesce(sum(count), 0) AS count
FROM generate_series(3, 7) AS y LEFT JOIN qcounts(phase_estimation(0.3)) ON low_bits(outcome, 4) = y
GROUP BY y ORDER BY y;
--  y | phase_read | count
--  3 |     0.1875 |    12
--  4 |     0.2500 |    58
--  5 |     0.3125 |   881
--  6 |     0.3750 |    23
--  7 |     0.4375 |     6
--  (the numbers vary a little from run to run)


-- ## Shor: factoring 15
-- The factors of N follow from the period r of a^x mod N: the smallest r with a^r = 1. A quantum computer finds r
-- by phase estimation of "multiply by a mod N". Qubits 0-7 count, qubits 8-11 hold the product, which starts at 1.
-- Modulo 15, multiplying by 2 moves the 4 bits round by one place and multiplying by -1 flips them all, and
-- every a is 2^shift or -2^shift: so each multiplication is a few controlled swaps and controlled X.
CREATE OR REPLACE FUNCTION times_mod_15(m int, control int) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT concat_ws('; ',
    (SELECT string_agg(format('cx 10 11; ccx %1$s 11 10; cx 10 11; cx 9 10; ccx %1$s 10 9; cx 9 10; cx 8 9; ccx %1$s 9 8; cx 8 9',
                              control), '; ')
     FROM generate_series(1, CASE WHEN m IN (2, 13) THEN 1 WHEN m IN (4, 11) THEN 2 WHEN m IN (8, 7) THEN 3 ELSE 0 END)),
    CASE WHEN m IN (7, 11, 13, 14) THEN format('cx %1$s 8; cx %1$s 9; cx %1$s 10; cx %1$s 11', control) END)
$$;

CREATE OR REPLACE FUNCTION shor_15(a int) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT concat_ws('; ', on_all('h', 8), 'x 8',
           (SELECT string_agg(times_mod_15(CASE k WHEN 0 THEN a WHEN 1 THEN a * a % 15 ELSE (a * a % 15) * (a * a % 15) % 15 END, k),
                              '; ' ORDER BY k)
            FROM generate_series(0, 7) AS k
            WHERE CASE k WHEN 0 THEN a WHEN 1 THEN a * a % 15 ELSE (a * a % 15) * (a * a % 15) % 15 END <> 1),
           iqft(8))
$$;

-- The measured y is near a multiple of 256 / r. For each outcome: the fraction y / 256 with the smallest
-- denominator r, and the factors gcd(a^(r/2) - 1, 15) and gcd(a^(r/2) + 1, 15) it gives.
WITH runs AS (
  SELECT low_bits(outcome, 8) AS y, sum(count) AS count FROM qcounts(shor_15(7), 2000) GROUP BY 1),
periods AS (
  SELECT y, count, (SELECT min(r) FROM generate_series(1, 14) AS r WHERE abs(y * r / 256.0 - round(y * r / 256.0)) < 0.01) AS r
  FROM runs)
SELECT y, count, round(y / 256.0, 4) AS phase, r,
       CASE WHEN r % 2 = 0 THEN nullif(gcd((7 ^ (r / 2))::int - 1, 15), 1) END AS factor,
       CASE WHEN r % 2 = 0 THEN nullif(gcd((7 ^ (r / 2))::int + 1, 15), 1) END AS other_factor
FROM periods ORDER BY y;
--  y   | count | phase  | r | factor | other_factor
--    0 |   498 | 0.0000 | 1 |        |
--   64 |   521 | 0.2500 | 4 |      3 |            5
--  128 |   467 | 0.5000 | 2 |      3 |
--  192 |   514 | 0.7500 | 4 |      3 |            5
--  (the numbers vary a little from run to run)
-- y = 64 and y = 192 give the period 4 and both factors: 15 = 3 x 5. y = 0 says nothing, and the run is repeated.


-- ## Quantum counting: COUNT(*) without reading every row
-- How many rows satisfy a condition? Grover's rounds turn the state by an angle that depends on that number:
-- after k rounds a measured row satisfies the condition with probability sin^2((2k + 1) theta), where
-- sin^2(theta) = M / N. Runs with k = 0, 1, 2 and 3 rounds, 400 shots each, and the theta that explains all of
-- them best (maximum likelihood) give M. Each shot checks one measured row against the condition.
DROP TABLE IF EXISTS counting_runs;
CREATE TABLE counting_runs AS
  SELECT k, sum(c.count) FILTER (WHERE s.origin = 'India') AS hits, sum(c.count) AS shots
  FROM generate_series(0, 3) AS k,
       LATERAL qcounts(grover(4, (SELECT array_agg(id) FROM spices WHERE origin = 'India'), k), 400) AS c
       JOIN spices s ON s.id = low_bits(c.outcome, 4)
  GROUP BY k;
SELECT k, coalesce(hits, 0) AS hits, shots FROM counting_runs ORDER BY k;
--  k | hits | shots
--  0 |   71 |   400
--  1 |  368 |   400
--  2 |  243 |   400
--  3 |    0 |   400
--  (the numbers vary a little from run to run)

WITH grid AS (SELECT (i + 0.5) / 400 * pi() / 2 AS theta FROM generate_series(0, 399) AS i),
likelihood AS (
  SELECT theta, sum(coalesce(hits, 0) * ln(sin((2 * k + 1) * theta) ^ 2 + 1e-12)
                    + (shots - coalesce(hits, 0)) * ln(cos((2 * k + 1) * theta) ^ 2 + 1e-12)) AS log_l
  FROM grid, counting_runs GROUP BY theta)
SELECT round((16 * sin(theta) ^ 2)::numeric, 1) AS estimated_rows,
       (SELECT count(*) FROM spices WHERE origin = 'India') AS true_rows
FROM likelihood ORDER BY log_l DESC LIMIT 1;
--  estimated_rows | true_rows
--             3.0 |         3
--  (the numbers vary a little from run to run)


-- ## A quantum walk
-- A walker on a line of 16 places. A step: toss a coin, then move right on heads and left on tails. With a
-- quantum coin (a Hadamard) the walker takes both ways at once and the paths interfere: after k steps it is
-- about k places from the start, where a random walker is about sqrt(k) away.
-- Qubits 0-3 hold the place, qubit 4 is the coin, qubits 5 and 6 help to add and subtract 1.
CREATE OR REPLACE FUNCTION walk_step() RETURNS text LANGUAGE sql IMMUTABLE AS $$
  WITH plus_1 AS (SELECT g, n FROM regexp_split_to_table(
         'ccx 4 0 5; ccx 5 1 6; ccx 6 2 3; ccx 5 1 6; ccx 5 1 2; ccx 4 0 5; ccx 4 0 1; cx 4 0', '; ') WITH ORDINALITY AS t(g, n))
  SELECT concat_ws('; ', 'h 4',                                                -- toss the coin
           (SELECT string_agg(g, '; ' ORDER BY n) FROM plus_1), 'x 4',         -- heads: one place up
           (SELECT string_agg(g, '; ' ORDER BY n DESC) FROM plus_1), 'x 4')    -- tails: one place down (the same gates, backwards)
$$;
CREATE OR REPLACE FUNCTION quantum_walk(steps int) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT concat_ws('; ', 'x 3',                                                -- start at place 8
           'h 4; s 4',                                                         -- a coin that favours neither side
           (SELECT string_agg(walk_step(), '; ') FROM generate_series(1, steps)))
$$;

WITH walk AS (
  SELECT low_bits(outcome, 4) AS place, sum(count) AS count FROM qcounts(quantum_walk(6), 2000) GROUP BY 1)
SELECT p AS place, coalesce(count, 0) AS count, repeat('#', (coalesce(count, 0) / 20)::int) AS chart
FROM generate_series(2, 14) AS p LEFT JOIN walk ON place = p ORDER BY p;
--  place | count | chart
--      2 |    28 | #
--      3 |     0 |
--      4 |   537 | ###########################
--      5 |     0 |
--      6 |   320 | ################
--      7 |     0 |
--      8 |   280 | ##############
--      9 |     0 |
--     10 |   269 | #############
--     11 |     0 |
--     12 |   535 | ###########################
--     13 |     0 |
--     14 |    31 | ##
--  (the numbers vary a little from run to run)

-- How far from the start, on average (the standard deviation of the place), against a random walk's sqrt(k).
SELECT k AS steps,
       (SELECT round(sqrt(sum(count * (low_bits(outcome, 4) - 8) ^ 2) / sum(count))::numeric, 2)
        FROM qcounts(quantum_walk(k), 2000)) AS quantum_walk,
       round(sqrt(k)::numeric, 2) AS random_walk
FROM generate_series(1, 7) AS k;
--  steps | quantum_walk | random_walk
--      1 |         1.00 |        1.00
--      2 |         1.43 |        1.41
--      3 |         1.75 |        1.73
--      4 |         2.26 |        2.00
--      5 |         2.83 |        2.24
--      6 |         3.34 |        2.45
--      7 |         3.87 |        2.65
--  (the numbers vary a little from run to run)
