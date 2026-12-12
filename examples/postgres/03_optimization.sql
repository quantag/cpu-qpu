-- SPDX-License-Identifier: Apache-2.0
-- Copyright 2026 Quantag IT Solutions GmbH
--
-- QNative for PostgreSQL: optimization from tables, with QAOA. Which projects to do, how to seat guests, which
-- assets to hold, what to pack, how to load two vans: each is a choice of yes/no bits, and the data is rows.
--
-- qaoa looks for the bits x0, x1, ... (each 0 or 1) that make a cost as small as possible. The cost is rows
-- (i, j, w): a row adds w when bits i and j are both 1; a row (i, i, w) adds w when bit i is 1. The aggregate
-- qaoa(i, j, w) takes such rows from any query, and gives the best bits it found:
-- bits (the choice as text, with bit 0 last), cost (its cost), share (how many of the shots gave it), mean (the
-- mean cost of all shots) and ones (the numbers of the bits that are 1, to join with).
-- The comment after a query shows its result.
--
-- Once in the database, as a superuser:  CREATE EXTENSION qnative;      (PostgreSQL 15 or later)

CREATE SCHEMA IF NOT EXISTS quantum;
SET search_path TO quantum, public;


-- ## Wishes as rows
-- Each wish about the bits is a few cost rows. These functions write them; a cost is their UNION ALL.
-- P is a penalty: the cost of breaking a rule. It must be larger than what breaking the rule could earn.

-- exactly k of the bits in ids are 1:  P (sum - k)^2
CREATE OR REPLACE FUNCTION exactly(k int, ids int[], p float8) RETURNS TABLE (i int, j int, w float8)
LANGUAGE sql IMMUTABLE AS $$
  SELECT a, a, p * (1 - 2 * k) FROM unnest(ids) AS a
  UNION ALL
  SELECT a, b, 2 * p FROM unnest(ids) AS a, unnest(ids) AS b WHERE a < b
$$;

-- not both a and b
CREATE OR REPLACE FUNCTION not_both(a int, b int, p float8) RETURNS TABLE (i int, j int, w float8)
LANGUAGE sql IMMUTABLE AS $$ SELECT least(a, b), greatest(a, b), p $$;

-- if a, then b too
CREATE OR REPLACE FUNCTION implies(a int, b int, p float8) RETURNS TABLE (i int, j int, w float8)
LANGUAGE sql IMMUTABLE AS $$ SELECT a, a, p UNION ALL SELECT least(a, b), greatest(a, b), -p $$;

-- Every choice of n bits with its cost, the cheapest first: for checking qaoa's answer on small problems. The cost
-- is a query that gives rows (i, j, w).
CREATE OR REPLACE FUNCTION every_choice(n int, cost_query text) RETURNS TABLE (bits text, cost float8)
LANGUAGE plpgsql AS $$
BEGIN
  RETURN QUERY EXECUTE format(
    'SELECT x::bit(%s)::text, sum(CASE WHEN (x >> c.i) & 1 = 1 AND (x >> c.j) & 1 = 1 THEN c.w ELSE 0 END)::float8
     FROM generate_series(0, (1 << %s) - 1) AS x, (%s) AS c GROUP BY x ORDER BY 2, 1', n, n, cost_query);
END $$;

SELECT * FROM exactly(2, ARRAY[0, 1, 2], 10);
--  i | j | w
--  0 | 0 | -30
--  1 | 1 | -30
--  2 | 2 | -30
--  0 | 1 |  20
--  0 | 2 |  20
--  1 | 2 |  20


-- ## Which projects?
-- Four projects, and the team can do exactly two. Which two are worth the most?
DROP TABLE IF EXISTS projects CASCADE;
CREATE TABLE projects (id int PRIMARY KEY, name text, value float8);
INSERT INTO projects VALUES (0, 'Website', 5), (1, 'App', 4), (2, 'Training', 3), (3, 'Shop', 6);

-- the cost: minus the value of each project chosen, and "exactly two"
CREATE OR REPLACE VIEW project_cost AS
  SELECT id AS i, id AS j, -value AS w FROM projects
  UNION ALL
  SELECT * FROM exactly(2, (SELECT array_agg(id) FROM projects), 10);

SELECT bits, cost, ones FROM (SELECT (qaoa(i, j, w)).* FROM project_cost) AS best;
--  bits | cost | ones
--  1001 |  -51 | {0,3}

-- The answer, joined back to the table.
WITH best AS (SELECT qaoa(i, j, w) AS r FROM project_cost)
SELECT p.name, p.value FROM best JOIN projects p ON p.id = ANY ((best.r).ones) ORDER BY p.id;
--  name    | value
--  Website |     5
--  Shop    |     6

-- Change the question, and the answer follows: Website and Shop need the same people.
WITH best AS (
  SELECT qaoa(i, j, w) AS r
  FROM (SELECT * FROM project_cost UNION ALL SELECT * FROM not_both(0, 3, 10)) AS cost)
SELECT p.name, p.value FROM best JOIN projects p ON p.id = ANY ((best.r).ones) ORDER BY p.id;
--  name | value
--  App  |     4
--  Shop |     6

-- Is that the best? For a small problem SQL can try every choice. The cheapest three of the 16:
SELECT * FROM every_choice(4, 'SELECT * FROM project_cost') LIMIT 3;
--  bits | cost
--  1001 |  -51
--  1010 |  -50
--  0011 |  -49


-- ## Seating guests: the largest cut of a graph
-- Six guests, two tables. Some pairs should not sit together; the larger the number, the more so. Seating a pair
-- at different tables "cuts" their edge, and the best seating cuts the most weight: the Max-Cut problem.
-- For an edge (a, b) of weight w the rows (a, b, 2w), (a, a, -w), (b, b, -w) add -w exactly when it is cut.
DROP TABLE IF EXISTS guests, rivalries CASCADE;
CREATE TABLE guests (id int PRIMARY KEY, name text);
CREATE TABLE rivalries (a int, b int, strength float8);
INSERT INTO guests VALUES (0, 'Ada'), (1, 'Bela'), (2, 'Chen'), (3, 'Dana'), (4, 'Emil'), (5, 'Fay');
INSERT INTO rivalries VALUES (0, 1, 3), (0, 2, 3), (1, 2, 2), (1, 3, 2), (2, 4, 3), (3, 4, 1), (3, 5, 2), (4, 5, 2);

CREATE OR REPLACE VIEW seating_cost AS
  SELECT a AS i, b AS j, 2 * strength AS w FROM rivalries
  UNION ALL SELECT a, a, -strength FROM rivalries
  UNION ALL SELECT b, b, -strength FROM rivalries
  UNION ALL SELECT 0, 0, 0.5;         -- Ada stays at table A: without this each seating has a mirror image

DROP TABLE IF EXISTS seating;
CREATE TABLE seating AS SELECT (qaoa(i, j, w)).* FROM seating_cost;
SELECT bits, cost FROM seating;
--  bits   | cost
--  100110 |  -15

SELECT CASE WHEN g.id = ANY (s.ones) THEN 'B' ELSE 'A' END AS "table", string_agg(g.name, ', ' ORDER BY g.id) AS guests
FROM seating s, guests g GROUP BY 1 ORDER BY 1;
--  table | guests
--  A     | Ada, Dana, Emil
--  B     | Bela, Chen, Fay

-- The rivalries that still share a table, and the weight that was cut.
SELECT sum(strength) FILTER (WHERE (r.a = ANY (s.ones)) <> (r.b = ANY (s.ones))) AS cut,
       sum(strength) AS total,
       string_agg(ga.name || ' and ' || gb.name, '; ') FILTER (WHERE (r.a = ANY (s.ones)) = (r.b = ANY (s.ones))) AS together
FROM seating s, rivalries r JOIN guests ga ON ga.id = r.a JOIN guests gb ON gb.id = r.b;
--  cut | total | together
--   15 |    18 | Bela and Chen; Dana and Emil

SELECT * FROM every_choice(6, 'SELECT * FROM seating_cost') LIMIT 1;
--  bits   | cost
--  100110 |  -15


-- ## A portfolio, for each appetite for risk
-- Six assets, two tables: the expected returns, and the covariances of the returns (for i <= j). Hold exactly
-- three. The cost is  q x risk - return + P (count - 3)^2,  where q says how much risk hurts.
-- One query solves the problem for several q: the aggregate with GROUP BY runs QAOA once for each group.
DROP TABLE IF EXISTS assets, covariance CASCADE;
CREATE TABLE assets (id int PRIMARY KEY, name text, ret float8);
CREATE TABLE covariance (i int, j int, c float8);
INSERT INTO assets VALUES (0, 'Bonds', 0.03), (1, 'Gold', 0.05), (2, 'Bank', 0.07), (3, 'Tech', 0.12), (4, 'Pharma', 0.10), (5, 'Retail', 0.06);
INSERT INTO covariance VALUES
  (0, 0, 0.002), (1, 1, 0.012), (2, 2, 0.030), (3, 3, 0.070), (4, 4, 0.025), (5, 5, 0.020),
  (0, 1, 0.001), (0, 2, 0.000), (0, 3, -0.002), (0, 4, 0.000), (0, 5, 0.001),
  (1, 2, -0.004), (1, 3, -0.006), (1, 4, 0.001), (1, 5, 0.000),
  (2, 3, 0.022), (2, 4, 0.008), (2, 5, 0.012), (3, 4, 0.010), (3, 5, 0.014), (4, 5, 0.006);

CREATE OR REPLACE VIEW portfolio_cost AS
  SELECT q, a.id AS i, a.id AS j, q * c.c - a.ret AS w                -- an asset alone: its risk and its return
  FROM unnest(ARRAY[0.5, 2.5, 8]) AS q, assets a JOIN covariance c ON c.i = a.id AND c.j = a.id
  UNION ALL
  SELECT q, c.i, c.j, 2 * q * c.c FROM unnest(ARRAY[0.5, 2.5, 8]) AS q, covariance c WHERE c.i < c.j
  UNION ALL
  SELECT q, e.* FROM unnest(ARRAY[0.5, 2.5, 8]) AS q, exactly(3, (SELECT array_agg(id) FROM assets), 1) AS e;

WITH best AS (SELECT q, qaoa(i, j, w) AS r FROM portfolio_cost GROUP BY q)
SELECT b.q AS risk_aversion, (b.r).bits,
       string_agg(a.name, ', ' ORDER BY a.id) AS hold,
       round(sum(a.ret)::numeric, 2) AS return,
       round((SELECT sum(CASE WHEN c.i = c.j THEN c.c ELSE 2 * c.c END) FROM covariance c
              WHERE c.i = ANY ((b.r).ones) AND c.j = ANY ((b.r).ones))::numeric, 3) AS risk
FROM best b JOIN assets a ON a.id = ANY ((b.r).ones)
GROUP BY b.q, b.r ORDER BY b.q;
--  risk_aversion | bits   | hold                | return | risk
--            0.5 | 011010 | Gold, Tech, Pharma  |   0.27 | 0.117
--            2.5 | 010011 | Bonds, Gold, Pharma |   0.18 | 0.043
--              8 | 000111 | Bonds, Gold, Bank   |   0.15 | 0.038
-- The more risk hurts, the safer the three: from the highest return to the lowest variance.


-- ## A knapsack: "at most" with slack bits
-- Five items with a value and a weight; the bag holds 7 kg. Which items are worth the most?
-- "At most 7" becomes "exactly 7" with three more bits that stand for 1, 2 and 4 kg of room left:
-- P (weight + slack - 7)^2. Bits 0-4 are the items, bits 5-7 the slack.
DROP TABLE IF EXISTS items CASCADE;
CREATE TABLE items (id int PRIMARY KEY, name text, value float8, kg float8);
INSERT INTO items VALUES (0, 'Laptop', 7, 4), (1, 'Camera', 5, 3), (2, 'Book', 3, 1), (3, 'Jacket', 4, 3), (4, 'Snacks', 3, 2);

CREATE OR REPLACE VIEW knapsack_cost AS
  WITH bits AS (SELECT id, value, kg FROM items
                UNION ALL SELECT 5 + k, 0, 1 << k FROM generate_series(0, 2) AS k),
       p AS (SELECT 1 + max(value) AS p FROM items)                     -- a kilogram too many costs more than any item
  SELECT id AS i, id AS j, p * (kg * kg - 2 * 7 * kg) - value AS w FROM bits, p
  UNION ALL
  SELECT a.id, b.id, 2 * p * a.kg * b.kg FROM bits a JOIN bits b ON a.id < b.id, p;

WITH best AS (SELECT qaoa(i, j, w) AS r FROM knapsack_cost)
SELECT string_agg(name, ', ' ORDER BY id) AS pack, sum(value) AS value, sum(kg) AS kg
FROM best JOIN items ON id = ANY ((best.r).ones);
--  pack                 | value | kg
--  Laptop, Book, Snacks |    13 |  7


-- ## Two vans, equal loads
-- Eight consignments on two vans, the loads as equal as they can be. Bit i says that consignment i goes on van B.
-- With s = +1 for van A and -1 for van B the difference of the loads is sum(kg x s), and its square is the cost.
DROP TABLE IF EXISTS consignments CASCADE;
CREATE TABLE consignments (id int PRIMARY KEY, customer text, kg float8);
INSERT INTO consignments VALUES (0, 'Alder', 400), (1, 'Birch', 390), (2, 'Cedar', 350), (3, 'Elm', 270),
                                (4, 'Fir', 270), (5, 'Larch', 240), (6, 'Oak', 130), (7, 'Pine', 110);

CREATE OR REPLACE VIEW loading_cost AS                                 -- in units of 100 kg, to keep the numbers small
  SELECT a.id AS i, b.id AS j, 8 * a.kg * b.kg / 1e4 AS w FROM consignments a JOIN consignments b ON a.id < b.id
  UNION ALL
  SELECT a.id, a.id, -4 * a.kg * (SELECT sum(kg) - a.kg FROM consignments) / 1e4 FROM consignments a
  UNION ALL SELECT 0, 0, 1;           -- Alder goes on van A: without this each loading has a mirror image

WITH best AS (SELECT qaoa(i, j, w) AS r FROM loading_cost)
SELECT CASE WHEN c.id = ANY ((best.r).ones) THEN 'B' ELSE 'A' END AS van,
       string_agg(c.customer, ', ' ORDER BY c.id) AS consignments, sum(c.kg) AS kg
FROM best, consignments c GROUP BY 1 ORDER BY 1;
--  van | consignments              | kg
--  A   | Alder, Elm, Fir, Oak      | 1070
--  B   | Birch, Cedar, Larch, Pine | 1090


-- ## More layers, more shots, another backend
-- The aggregate uses 3 layers and 1000 shots. The function qaoa(cost text, layers, shots, backend) takes the cost
-- as text and the rest as arguments; string_agg makes the text. Call it in FROM.
SELECT bits, cost, round(share::numeric, 2) AS share
FROM qaoa((SELECT string_agg(format('%s %s %s', i, j, w), '; ') FROM project_cost), layers => 4, shots => 4000);
--  bits | cost | share
--  1001 |  -51 |  0.58
--  (the numbers vary a little from run to run)
