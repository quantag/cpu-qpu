-- SPDX-License-Identifier: Apache-2.0
-- Copyright 2026 Quantag IT Solutions GmbH
--
-- QNative for PostgreSQL: quantum computing for finance. An option priced by Monte Carlo with quantum random
-- numbers, the loss distribution of a loan book with its value at risk (VaR) and expected shortfall (CVaR), a
-- probability estimated with fewer runs by amplitude estimation, and Bayesian inference on a market regime with
-- amplified sampling.
--
-- The comment after a query shows its result. An outcome is the measured bits with qubit 0 last.
-- Once in the database, as a superuser:  CREATE EXTENSION qnative;      (PostgreSQL 15 or later)

CREATE SCHEMA IF NOT EXISTS quantum;
SET search_path TO quantum, public;


-- ## Building blocks
-- (The same as in 02_algorithms.sql, so that this file runs alone.)
CREATE OR REPLACE FUNCTION on_all(gate text, n int, first int DEFAULT 0) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT string_agg(gate || ' ' || q, '; ' ORDER BY q) FROM generate_series(first, first + n - 1) AS q
$$;

-- ry by theta on t when c is 1
CREATE OR REPLACE FUNCTION controlled_ry(theta float8, c int, t int) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT format('ry %2$s %3$s; cx %1$s %2$s; ry %2$s %4$s; cx %1$s %2$s', c, t, theta / 2, -theta / 2)
$$;

-- the angle that makes a qubit 1 with probability p:  ry q angle_of(p)
CREATE OR REPLACE FUNCTION angle_of(p float8) RETURNS float8 LANGUAGE sql IMMUTABLE AS $$ SELECT 2 * asin(sqrt(p)) $$;

-- a circuit backwards: the gates in reverse order, with the angles of rotations negated
CREATE OR REPLACE FUNCTION inverse(circuit text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT string_agg(CASE WHEN w[1] IN ('rx', 'ry', 'rz') THEN format('%s %s %s', w[1], w[2], -(w[3]::float8)) ELSE g END,
                    '; ' ORDER BY n DESC)
  FROM regexp_split_to_table(circuit, '\s*;\s*') WITH ORDINALITY AS t(g, n),
       LATERAL regexp_split_to_array(trim(g), '\s+') AS w
  WHERE trim(g) <> ''
$$;

SELECT inverse('ry 0 0.5; cx 0 1; h 1') AS backwards;
--  backwards
--  h 1; cx 0 1; ry 0 -0.5


-- ## Monte Carlo with quantum random numbers: the price of an option
-- A European call option: the right to buy a share at the strike price K on the expiry date. Its price is the
-- mean payoff max(S - K, 0) over the possible prices S at expiry, discounted. Monte Carlo draws many prices;
-- here the random numbers behind them come from qubits (qrand), turned into normal numbers by Box-Muller.
DROP TABLE IF EXISTS option_terms;
CREATE TABLE option_terms (spot float8, strike float8, volatility float8, rate float8, years float8);
INSERT INTO option_terms VALUES (100, 105, 0.25, 0.03, 0.5);

WITH u AS (SELECT r, row_number() OVER () AS n FROM qrand(4096) AS r),
     normal AS (SELECT sqrt(-2 * ln(a.r + 1e-12)) * cos(2 * pi() * b.r) AS z      -- two uniform numbers make a normal one
                FROM u a JOIN u b ON b.n = a.n + 1 WHERE a.n % 2 = 1),
     prices AS (SELECT spot * exp((rate - volatility ^ 2 / 2) * years + volatility * sqrt(years) * z) AS s, o.*
                FROM normal, option_terms o)
SELECT count(*) AS paths,
       round(avg(exp(-rate * years) * greatest(s - strike, 0))::numeric, 2) AS option_price,
       round((stddev(exp(-rate * years) * greatest(s - strike, 0)) / sqrt(count(*)))::numeric, 2) AS standard_error
FROM prices;
--  paths | option_price | standard_error
--   2048 |         5.48 |           0.23
--  (the numbers vary a little from run to run)

-- The same integral on a fine grid of prices, to compare with.
SELECT round(sum(exp(-rate * years) * greatest(s - strike, 0)
                 * exp(-1 * (ln(s / spot) - (rate - volatility ^ 2 / 2) * years) ^ 2 / (2 * volatility ^ 2 * years))
                 / (s * volatility * sqrt(2 * pi() * years)) * 0.05)::numeric, 2) AS option_price_by_integration
FROM option_terms, generate_series(20, 400, 0.05) AS s;
--  option_price_by_integration
--                         5.58


-- ## The losses of a loan book: value at risk
-- Each loan defaults with its own probability, and then its exposure is lost. A qubit for each loan is 1 with the
-- loan's default probability, so one run of the circuit is one scenario: the outcome's bits say who defaulted.
DROP TABLE IF EXISTS loans CASCADE;
CREATE TABLE loans (id int PRIMARY KEY, borrower text, exposure float8, default_probability float8);
INSERT INTO loans VALUES (0, 'Aurora Ltd', 1.0, 0.30), (1, 'Borealis AG', 2.0, 0.20), (2, 'Cumulus SA', 4.0, 0.02),
                         (3, 'Delta GmbH', 1.5, 0.10), (4, 'Eos Inc', 3.0, 0.05);

DROP TABLE IF EXISTS scenarios;
CREATE TABLE scenarios AS
  SELECT c.outcome, c.count,
         (SELECT sum(exposure) FILTER (WHERE substr(c.outcome, length(c.outcome) - id, 1) = '1') FROM loans) AS loss
  FROM qcounts((SELECT string_agg(format('ry %s %s', id, angle_of(default_probability)), '; ' ORDER BY id) FROM loans), 4000) AS c;

-- The loss distribution: how often each loss came, and the share of scenarios up to it.
SELECT coalesce(loss, 0) AS loss, sum(count) AS scenarios,
       round(sum(sum(count)) OVER (ORDER BY coalesce(loss, 0)) / 4000.0, 3) AS up_to_here
FROM scenarios GROUP BY 1 ORDER BY 1 LIMIT 8;
--  loss | scenarios | up_to_here
--     0 |      1889 |      0.472
--     1 |       799 |      0.672
--   1.5 |       199 |      0.722
--     2 |       444 |      0.833
--   2.5 |       100 |      0.858
--     3 |       310 |      0.935
--   3.5 |        53 |      0.949
--     4 |        86 |      0.970
--  (the numbers vary a little from run to run)

-- VaR(90%): the loss that 90% of the scenarios do not exceed. CVaR: the mean loss of the scenarios from there up.
WITH d AS (
  SELECT coalesce(loss, 0) AS loss, sum(count) AS n,
         sum(sum(count)) OVER (ORDER BY coalesce(loss, 0)) / 4000.0 AS cdf
  FROM scenarios GROUP BY 1),
var AS (SELECT min(loss) AS var_90 FROM d WHERE cdf >= 0.90)
SELECT var_90,
       round((SELECT sum(loss * n) / sum(n) FROM d WHERE loss >= var_90)::numeric, 2) AS cvar_90,
       round((SELECT sum(loss * n) / 4000 FROM d)::numeric, 2) AS expected_loss
FROM var;
--  var_90 | cvar_90 | expected_loss
--       3 |    3.67 |          1.08
--  (the numbers vary a little from run to run)

-- The exact figures, from all 32 scenarios with their probabilities, in plain SQL.
WITH s AS (
  SELECT x, (SELECT sum(exposure) FILTER (WHERE (x >> id) & 1 = 1) FROM loans) AS loss,
         (SELECT exp(sum(ln(CASE WHEN (x >> id) & 1 = 1 THEN default_probability ELSE 1 - default_probability END))) FROM loans) AS p
  FROM generate_series(0, 31) AS x),
d AS (SELECT coalesce(loss, 0) AS loss, sum(p) AS p, sum(sum(p)) OVER (ORDER BY coalesce(loss, 0)) AS cdf FROM s GROUP BY 1),
var AS (SELECT min(loss) AS var_90 FROM d WHERE cdf >= 0.90)
SELECT var_90, round((SELECT sum(loss * p) / sum(p) FROM d WHERE loss >= var_90)::numeric, 2) AS cvar_90,
       round((SELECT sum(loss * p) FROM d)::numeric, 2) AS expected_loss
FROM var;
--  var_90 | cvar_90 | expected_loss
--       3 |    3.70 |          1.08


-- ## Amplitude estimation: a probability with fewer runs
-- How likely is it that at least two of the first three loans default together? Sampling scenarios finds a
-- probability to an error of about 1 / sqrt(runs). Amplitude estimation reaches about 1 / runs.
-- The circuit A sets qubits 0-2 by the default probabilities and makes qubit 3 the majority of them: qubit 3 is 1
-- with the probability asked for, a = sin^2(theta). A Grover step Q (flip the sign where qubit 3 is 1, then
-- reflect about A's state) turns theta into 3 theta, 5 theta, ...: after k steps qubit 3 is 1 with probability
-- sin^2((2k + 1) theta), which is very sensitive to theta. Qubit 4 helps the reflection.
CREATE OR REPLACE FUNCTION defaults_circuit() RETURNS text LANGUAGE sql STABLE AS $$
  SELECT string_agg(format('ry %s %s', id, angle_of(default_probability)), '; ' ORDER BY id) || '; ccx 0 1 3; ccx 0 2 3; ccx 1 2 3'
  FROM loans WHERE id < 3
$$;
CREATE OR REPLACE FUNCTION two_defaults(k int) RETURNS text LANGUAGE sql STABLE AS $$
  SELECT concat_ws('; ', defaults_circuit(),
           (SELECT string_agg(concat_ws('; ', 'z 3', inverse(defaults_circuit()),
                     on_all('x', 4), 'ccx 0 1 4; h 3; ccx 4 2 3; h 3; ccx 0 1 4', on_all('x', 4),   -- reflect about 0000
                     defaults_circuit()), '; ')
            FROM generate_series(1, k)))
$$;

DROP TABLE IF EXISTS estimation_runs;
CREATE TABLE estimation_runs AS
  SELECT k, (SELECT coalesce(sum(count), 0) FROM qcounts(two_defaults(k), 500) WHERE substr(outcome, length(outcome) - 3, 1) = '1') AS hits,
         500 AS shots
  FROM unnest(ARRAY[0, 1, 2, 4, 8]) AS k;
SELECT k, hits, shots FROM estimation_runs ORDER BY k;
--  k | hits | shots
--  0 |   39 |   500
--  1 |  272 |   500
--  2 |  473 |   500
--  4 |  259 |   500
--  8 |  466 |   500
--  (the numbers vary a little from run to run)

-- The theta that explains all the runs best (maximum likelihood), against sampling alone (the run with k = 0) and
-- the exact probability.
WITH grid AS (SELECT (i + 0.5) / 2000 * pi() / 2 AS theta FROM generate_series(0, 1999) AS i),
best AS (
  SELECT theta FROM grid, estimation_runs GROUP BY theta
  ORDER BY sum(hits * ln(sin((2 * k + 1) * theta) ^ 2 + 1e-12) + (shots - hits) * ln(cos((2 * k + 1) * theta) ^ 2 + 1e-12)) DESC
  LIMIT 1),
p AS (SELECT max(default_probability) FILTER (WHERE id = 0) AS a, max(default_probability) FILTER (WHERE id = 1) AS b,
             max(default_probability) FILTER (WHERE id = 2) AS c FROM loans)
SELECT round((sin(theta) ^ 2)::numeric, 4) AS amplitude_estimation,
       (SELECT round(hits / shots::numeric, 4) FROM estimation_runs WHERE k = 0) AS sampling_alone,
       round((a * b + a * c + b * c - 2 * a * b * c)::numeric, 4) AS exact
FROM best, p;
--  amplitude_estimation | sampling_alone | exact
--                0.0671 |         0.0780 | 0.0676
--  (the numbers vary from run to run)


-- ## Bayesian inference: what the market is doing, given what we saw
-- A small Bayesian network. The market is a bear market with probability 0.3 (qubit 0). In a bear market the
-- stock falls with probability 0.8 (else 0.3; qubit 1), and bonds rise with probability 0.7 (else 0.4; qubit 2).
-- We saw the stock fall and bonds rise. How likely is a bear market now?
-- Rejection sampling draws scenarios and keeps those that match what was seen. Amplitude amplification makes the
-- matching ones come far more often, and leaves the proportions among them as they are.
CREATE OR REPLACE FUNCTION market_circuit() RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT concat_ws('; ',
           format('ry 0 %s', angle_of(0.3)),
           format('ry 1 %s', angle_of(0.3)), controlled_ry(angle_of(0.8) - angle_of(0.3), 0, 1),
           format('ry 2 %s', angle_of(0.4)), controlled_ry(angle_of(0.7) - angle_of(0.4), 0, 2))
$$;
CREATE OR REPLACE FUNCTION market(grover_steps int) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT concat_ws('; ', market_circuit(),
           (SELECT string_agg(concat_ws('; ', 'cz 1 2',                               -- mark "stock fell and bonds rose"
                     inverse(market_circuit()), on_all('x', 3), 'h 2; ccx 0 1 2; h 2', on_all('x', 3), market_circuit()), '; ')
            FROM generate_series(1, grover_steps)))
$$;

SELECT steps,
       sum(count) FILTER (WHERE outcome LIKE '11_') AS matching_of_4000,
       round(sum(count) FILTER (WHERE outcome = '111') / sum(count) FILTER (WHERE outcome LIKE '11_'), 2) AS bear_market_given_evidence
FROM generate_series(0, 1) AS steps, LATERAL qcounts(market(steps), 4000) GROUP BY steps ORDER BY steps;
--  steps | matching_of_4000 | bear_market_given_evidence
--      0 |             1022 |                       0.66
--      1 |             4000 |                       0.67
--  (the numbers vary a little from run to run)

-- Bayes' rule, exactly: P(bear | evidence) = P(bear) P(evidence | bear) / P(evidence)
SELECT round((0.3 * 0.8 * 0.7 / (0.3 * 0.8 * 0.7 + 0.7 * 0.3 * 0.4))::numeric, 4) AS bear_market_given_evidence,
       round((0.3 * 0.8 * 0.7 + 0.7 * 0.3 * 0.4)::numeric, 3) AS probability_of_the_evidence;
--  bear_market_given_evidence | probability_of_the_evidence
--                      0.6667 |                       0.252
