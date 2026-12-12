-- SPDX-License-Identifier: Apache-2.0
-- Copyright 2026 Quantag IT Solutions GmbH
--
-- QNative for PostgreSQL: quantum machine learning on the rows of a table. A quantum kernel (how alike two rows
-- are, measured as the overlap of two quantum states), a nearest-neighbour classifier on it, and clustering as
-- the largest cut of a graph, with QAOA.
--
-- The comment after a query shows its result.
-- Once in the database, as a superuser:  CREATE EXTENSION qnative;      (PostgreSQL 15 or later)

CREATE SCHEMA IF NOT EXISTS quantum;
SET search_path TO quantum, public;


-- ## The data
-- Iris flowers: the length and width of a petal in cm, and the species, for eight flowers that are labelled and
-- three that are not.
DROP TABLE IF EXISTS flowers CASCADE;
CREATE TABLE flowers (id int PRIMARY KEY, petal_length float8, petal_width float8, species text);
INSERT INTO flowers VALUES
  (0, 1.4, 0.2, 'setosa'), (1, 1.3, 0.2, 'setosa'), (2, 1.5, 0.4, 'setosa'), (3, 1.7, 0.3, 'setosa'),
  (4, 4.7, 1.4, 'versicolor'), (5, 4.5, 1.5, 'versicolor'), (6, 3.9, 1.1, 'versicolor'), (7, 4.0, 1.3, 'versicolor'),
  (8, 1.6, 0.2, NULL), (9, 4.4, 1.4, NULL), (10, 3.3, 1.0, NULL);

-- A flower becomes two angles between 0 and pi: its features, scaled.
CREATE OR REPLACE VIEW flower_angles AS
  SELECT id, species, pi() * petal_length / 5 AS a1, pi() * petal_width / 2 AS a2 FROM flowers;


-- ## A quantum kernel
-- The feature map U(x) turns a row into a state of two qubits: rotations by its angles and an entangling gate.
-- The kernel of two rows is the overlap of their states, |<U(a)|U(b)>|^2: 1 for equal rows, near 0 for very
-- different ones. A circuit measures it: U(a), then U(b) backwards, and the probability that both qubits are
-- back at 0. Here qenergy computes that probability, as the mean of (1 + Z0)(1 + Z1) / 4.
CREATE OR REPLACE FUNCTION quantum_kernel(a1 float8, a2 float8, b1 float8, b2 float8) RETURNS float8
LANGUAGE sql STABLE AS $$
  SELECT qenergy('II 0.25; IZ 0.25; ZI 0.25; ZZ 0.25',
                 'ry 0 p0; ry 1 p1; cx 0 1; ry 1 p0;' ||                     -- U(a)
                 'ry 1 p2 -1; cx 0 1; ry 1 p3 -1; ry 0 p2 -1',               -- U(b), backwards
                 ARRAY[a1, a2, b1, b2])
$$;

-- The kernel matrix of the labelled flowers: one species is alike within itself and unlike the other.
SELECT a.id, a.species,
       string_agg(to_char(quantum_kernel(a.a1, a.a2, b.a1, b.a2), 'FM0.00'), '  ' ORDER BY b.id) AS "kernel with flowers 0 to 7"
FROM flower_angles a, flower_angles b
WHERE a.species IS NOT NULL AND b.species IS NOT NULL
GROUP BY a.id, a.species ORDER BY a.id;
--  id | species    | kernel with flowers 0 to 7
--   0 | setosa     | 1.00  1.00  0.97  0.97  0.15  0.13  0.18  0.14
--   1 | setosa     | 1.00  1.00  0.96  0.95  0.13  0.11  0.15  0.11
--   2 | setosa     | 0.97  0.96  1.00  0.99  0.18  0.17  0.25  0.20
--   3 | setosa     | 0.97  0.95  0.99  1.00  0.24  0.22  0.30  0.25
--   4 | versicolor | 0.15  0.13  0.18  0.24  1.00  0.98  0.93  0.93
--   5 | versicolor | 0.13  0.11  0.17  0.22  0.98  1.00  0.94  0.97
--   6 | versicolor | 0.18  0.15  0.25  0.30  0.93  0.94  1.00  0.98
--   7 | versicolor | 0.14  0.11  0.20  0.25  0.93  0.97  0.98  1.00


-- ## Classification: the nearest neighbours in the quantum feature space
-- A flower without a label gets the species of most of the three labelled flowers it is most alike.
WITH alike AS (
  SELECT n.id, t.species, quantum_kernel(n.a1, n.a2, t.a1, t.a2) AS k,
         row_number() OVER (PARTITION BY n.id ORDER BY quantum_kernel(n.a1, n.a2, t.a1, t.a2) DESC) AS rank
  FROM flower_angles n, flower_angles t
  WHERE n.species IS NULL AND t.species IS NOT NULL)
SELECT f.id, f.petal_length, f.petal_width,
       mode() WITHIN GROUP (ORDER BY a.species) AS predicted,
       round(avg(a.k)::numeric, 2) AS mean_kernel_of_the_three
FROM alike a JOIN flowers f USING (id)
WHERE a.rank <= 3
GROUP BY f.id ORDER BY f.id;
--  id | petal_length | petal_width | predicted  | mean_kernel_of_the_three
--   8 |          1.6 |         0.2 | setosa     |                     0.99
--   9 |          4.4 |         1.4 | versicolor |                     0.99
--  10 |          3.3 |           1 | versicolor |                     0.90


-- ## Clustering without labels, with QAOA
-- Forget the species. Two groups are good when flowers that are far apart are in different groups: each pair is
-- an edge whose weight is the distance, and the best split cuts the most weight (Max-Cut). Bit i says that flower
-- i is in group B. For an edge (a, b) of weight w the rows (a, b, 2w), (a, a, -w), (b, b, -w) add -w when it is cut.
CREATE OR REPLACE VIEW cluster_cost AS
  WITH edges AS (
    SELECT a.id AS a, b.id AS b, sqrt((a.petal_length - b.petal_length) ^ 2 + (a.petal_width - b.petal_width) ^ 2) AS w
    FROM flowers a JOIN flowers b ON a.id < b.id WHERE a.id < 8 AND b.id < 8)
  SELECT a AS i, b AS j, 2 * w AS w FROM edges
  UNION ALL SELECT a, a, -w FROM edges
  UNION ALL SELECT b, b, -w FROM edges
  UNION ALL SELECT 0, 0, 0.01;        -- flower 0 is in group A: without this each split has a mirror image

WITH best AS (SELECT qaoa(i, j, w) AS r FROM cluster_cost)
SELECT CASE WHEN f.id = ANY ((best.r).ones) THEN 'B' ELSE 'A' END AS cluster,
       string_agg(f.id::text, ', ' ORDER BY f.id) AS flowers,
       string_agg(DISTINCT f.species, ', ') AS species_in_it
FROM best, flowers f WHERE f.id < 8 GROUP BY 1 ORDER BY 1;
--  cluster | flowers    | species_in_it
--  A       | 0, 1, 2, 3 | setosa
--  B       | 4, 5, 6, 7 | versicolor
-- The clusters are the two species, which the query never saw.
