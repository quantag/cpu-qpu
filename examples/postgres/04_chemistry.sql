-- SPDX-License-Identifier: Apache-2.0
-- Copyright 2026 Quantag IT Solutions GmbH
--
-- QNative for PostgreSQL: molecules and quantum dynamics. The energy of the hydrogen molecule with the variational
-- quantum eigensolver (VQE), its energy curve as the atoms move apart, spins after a field is switched on, time
-- evolution in small steps (Trotter-Suzuki), and cooling to the ground state in imaginary time (QITE).
--
-- A Hamiltonian (the energy of a system) is a sum of terms, each a string of I, X, Y, Z (one letter for each
-- qubit, the last letter is qubit 0) with a coefficient. It is a table here, one term in each row, and
-- string_agg makes it the text the functions take. The comment after a query shows its result.
--
-- Once in the database, as a superuser:  CREATE EXTENSION qnative;      (PostgreSQL 15 or later)

CREATE SCHEMA IF NOT EXISTS quantum;
SET search_path TO quantum, public;


-- ## The hydrogen molecule as a table
-- H2 in the smallest basis set (STO-3G): 4 qubits, one for each spin orbital, 15 terms. The coefficients come from
-- the molecule's integrals, computed with PySCF for 8 distances between the atoms (in Angstrom). Energies are in
-- Hartree (Ha). h2_reference has two classical answers to compare with: Hartree-Fock (the best single
-- configuration) and the exact energy in this basis.
DROP TABLE IF EXISTS h2_terms, h2_reference CASCADE;
CREATE TABLE h2_terms (bond float8, pauli text, coeff float8);
CREATE TABLE h2_reference (bond float8 PRIMARY KEY, hartree_fock float8, exact float8);
INSERT INTO h2_terms VALUES
  (0.5, 'IIII', 0.3798313518), (0.5, 'IIIZ', 0.2139353102), (0.5, 'IIZI', -0.3691443152), (0.5, 'IIZZ', 0.1345924035),
  (0.5, 'IZII', 0.2139353102), (0.5, 'IZIZ', 0.1799265098), (0.5, 'IZZI', 0.1768099604), (0.5, 'ZIII', -0.3691443152),
  (0.5, 'ZIIZ', 0.1768099604), (0.5, 'ZIZI', 0.1862098426), (0.5, 'ZZII', 0.1345924035), (0.5, 'XXXX', 0.0422175569),
  (0.5, 'XXYY', 0.0422175569), (0.5, 'YYXX', 0.0422175569), (0.5, 'YYYY', 0.0422175569),
  (0.6, 'IIII', 0.1323661680), (0.6, 'IIIZ', 0.1948086774), (0.6, 'IIZI', -0.2992051092), (0.6, 'IIZZ', 0.1287656134),
  (0.6, 'IZII', 0.1948086774), (0.6, 'IZIZ', 0.1753344323), (0.6, 'IZZI', 0.1721982744), (0.6, 'ZIII', -0.2992051092),
  (0.6, 'ZIIZ', 0.1721982744), (0.6, 'ZIZI', 0.1811265061), (0.6, 'ZZII', 0.1287656134), (0.6, 'XXXX', 0.0434326609),
  (0.6, 'XXYY', 0.0434326609), (0.6, 'YYXX', 0.0434326609), (0.6, 'YYYY', 0.0434326609),
  (0.735, 'IIII', -0.0905789861), (0.735, 'IIIZ', 0.1721839326), (0.735, 'IIZI', -0.2257534922), (0.735, 'IIZZ', 0.1209126326),
  (0.735, 'IZII', 0.1721839326), (0.735, 'IZIZ', 0.1689275387), (0.735, 'IZZI', 0.1661454326), (0.735, 'ZIII', -0.2257534922),
  (0.735, 'ZIIZ', 0.1661454326), (0.735, 'ZIZI', 0.1746434307), (0.735, 'ZZII', 0.1209126326), (0.735, 'XXXX', 0.0452327999),
  (0.735, 'XXYY', 0.0452327999), (0.735, 'YYXX', 0.0452327999), (0.735, 'YYYY', 0.0452327999),
  (0.9, 'IIII', -0.2590541222), (0.9, 'IIIZ', 0.1490747884), (0.9, 'IIZI', -0.1607124911), (0.9, 'IIZZ', 0.1116272340),
  (0.9, 'IZII', 0.1490747884), (0.9, 'IZIZ', 0.1611381638), (0.9, 'IZZI', 0.1592701575), (0.9, 'ZIII', -0.1607124911),
  (0.9, 'ZIIZ', 0.1592701575), (0.9, 'ZIZI', 0.1673712595), (0.9, 'ZZII', 0.1116272340), (0.9, 'XXXX', 0.0476429234),
  (0.9, 'XXYY', 0.0476429234), (0.9, 'YYXX', 0.0476429234), (0.9, 'YYYY', 0.0476429234),
  (1.1, 'IIII', -0.3796856953), (1.1, 'IIIZ', 0.1265401095), (1.1, 'IIZI', -0.1048557677), (1.1, 'IIZZ', 0.1010283003),
  (1.1, 'IZII', 0.1265401095), (1.1, 'IZIZ', 0.1522929196), (1.1, 'IZZI', 0.1518338569), (1.1, 'ZIII', -0.1048557677),
  (1.1, 'ZIIZ', 0.1518338569), (1.1, 'ZIZI', 0.1593699693), (1.1, 'ZZII', 0.1010283003), (1.1, 'XXXX', 0.0508055567),
  (1.1, 'XXYY', 0.0508055567), (1.1, 'YYXX', 0.0508055567), (1.1, 'YYYY', 0.0508055567),
  (1.4, 'IIII', -0.4738003160), (1.4, 'IIIZ', 0.1005355744), (1.4, 'IIZI', -0.0490323644), (1.4, 'IIZZ', 0.0867874988),
  (1.4, 'IZII', 0.1005355744), (1.4, 'IZIZ', 0.1412046815), (1.4, 'IZZI', 0.1425430211), (1.4, 'ZIII', -0.0490323644),
  (1.4, 'ZIIZ', 0.1425430211), (1.4, 'ZIZI', 0.1489118970), (1.4, 'ZZII', 0.0867874988), (1.4, 'XXXX', 0.0557555223),
  (1.4, 'XXYY', 0.0557555223), (1.4, 'YYXX', 0.0557555223), (1.4, 'YYYY', 0.0557555223),
  (1.8, 'IIII', -0.5236765964), (1.8, 'IIIZ', 0.0760879810), (1.8, 'IIZI', -0.0063218106), (1.8, 'IIZZ', 0.0713083212),
  (1.8, 'IZII', 0.0760879810), (1.8, 'IZIZ', 0.1309272611), (1.8, 'IZZI', 0.1333125696), (1.8, 'ZIII', -0.0063218106),
  (1.8, 'ZIIZ', 0.1333125696), (1.8, 'ZIZI', 0.1379625522), (1.8, 'ZZII', 0.0713083212), (1.8, 'XXXX', 0.0620042484),
  (1.8, 'XXYY', 0.0620042484), (1.8, 'YYXX', 0.0620042484), (1.8, 'YYYY', 0.0620042484),
  (2.3, 'IIII', -0.5413707094), (2.3, 'IIIZ', 0.0574218431), (2.3, 'IIZI', 0.0197178354), (2.3, 'IIZZ', 0.0571201179),
  (2.3, 'IZII', 0.0574218431), (2.3, 'IZIZ', 0.1234014874), (2.3, 'IZZI', 0.1255656314), (2.3, 'ZIII', 0.0197178354),
  (2.3, 'ZIIZ', 0.1255656314), (2.3, 'ZIZI', 0.1283954147), (2.3, 'ZZII', 0.0571201179), (2.3, 'XXXX', 0.0684455135),
  (2.3, 'XXYY', 0.0684455135), (2.3, 'YYXX', 0.0684455135), (2.3, 'YYYY', 0.0684455135);
INSERT INTO h2_reference VALUES
  (0.5, -1.042996, -1.055160), (0.6, -1.101128, -1.116286), (0.735, -1.116999, -1.137306), (0.9, -1.091914, -1.120560),
  (1.1, -1.036539, -1.079193), (1.4, -0.941481, -1.015468), (1.8, -0.828848, -0.961817), (2.3, -0.730353, -0.938922);

CREATE OR REPLACE FUNCTION h2(at_bond float8) RETURNS text LANGUAGE sql STABLE AS $$
  SELECT string_agg(pauli || ' ' || coeff, '; ') FROM h2_terms WHERE bond = at_bond
$$;

SELECT pauli, coeff FROM h2_terms WHERE bond = 0.735 ORDER BY pauli LIMIT 5;
--  pauli | coeff
--  IIII  | -0.0905789861
--  IIIZ  |  0.1721839326
--  IIZI  | -0.2257534922
--  IIZZ  |  0.1209126326
--  IZII  |  0.1721839326


-- ## The energy of a state
-- qenergy gives the energy of the state a circuit prepares. "x 0; x 2" puts one electron of each spin into the
-- lower orbital: the Hartree-Fock state, whose energy the reference table has too.
SELECT round(qenergy(h2(0.735), 'x 0; x 2')::numeric, 6) AS energy,
       (SELECT hartree_fock FROM h2_reference WHERE bond = 0.735) AS hartree_fock;
--  energy    | hartree_fock
--  -1.116999 |    -1.116999


-- ## An ansatz, and the energy for each angle
-- An ansatz is a circuit with parameters. "rot XXXY p0" turns the state by the angle p0 towards the configuration
-- where both electrons are in the upper orbital: that mixture is what Hartree-Fock lacks. A row for each angle
-- shows the energy's valley.
SELECT round(theta, 2) AS theta,
       round(e::numeric, 5) AS energy,
       repeat('#', ((e + 1.14) * 400)::int) AS above_the_minimum
FROM generate_series(-0.10, 0.34, 0.04) AS theta,
     LATERAL qenergy(h2(0.735), 'x 0; x 2; rot XXXY p0', ARRAY[theta]) AS e;
--  theta | energy   | above_the_minimum
--  -0.10 | -1.06519 | ##############################
--  -0.06 | -1.08962 | ####################
--  -0.02 | -1.10913 | ############
--   0.02 | -1.12360 | #######
--   0.06 | -1.13294 | ###
--   0.10 | -1.13708 | #
--   0.14 | -1.13601 | ##
--   0.18 | -1.12972 | ####
--   0.22 | -1.11826 | #########
--   0.26 | -1.10170 | ###############
--   0.30 | -1.08015 | ########################
--   0.34 | -1.05374 | ###################################


-- ## VQE: the lowest energy
-- qvqe looks for the parameters with the lowest energy: the variational quantum eigensolver. It finds the bottom
-- of the valley above, which is the exact energy of the molecule in this basis.
SELECT round(energy::numeric, 6) AS vqe, round(parameters[1]::numeric, 4) AS theta,
       (SELECT exact FROM h2_reference WHERE bond = 0.735) AS exact
FROM qvqe(h2(0.735), 'x 0; x 2; rot XXXY p0');
--  vqe       | theta  | exact
--  -1.137306 | 0.1118 | -1.137306


-- ## The energy curve of the molecule
-- One VQE for each distance: a row of the reference table, and LATERAL runs qvqe for it. The lowest point is the
-- bond length of the molecule (0.74 Angstrom in experiment). Far apart, Hartree-Fock is badly wrong, and VQE
-- stays exact: the difference is the "correlation energy".
SELECT r.bond,
       round(v.energy::numeric, 6) AS vqe,
       r.exact,
       r.hartree_fock,
       round(((r.hartree_fock - v.energy) * 1000)::numeric, 1) AS correlation_mha,
       repeat('#', ((v.energy + 1.15) * 150)::int) AS curve
FROM h2_reference r, LATERAL qvqe(h2(r.bond), 'x 0; x 2; rot XXXY p0') AS v
ORDER BY r.bond;
--  bond  | vqe       | exact     | hartree_fock | correlation_mha | curve
--    0.5 | -1.055160 |  -1.05516 |    -1.042996 |            12.2 | ##############
--    0.6 | -1.116286 | -1.116286 |    -1.101128 |            15.2 | #####
--  0.735 | -1.137306 | -1.137306 |    -1.116999 |            20.3 | ##
--    0.9 | -1.120560 |  -1.12056 |    -1.091914 |            28.6 | ####
--    1.1 | -1.079193 | -1.079193 |    -1.036539 |            42.7 | ###########
--    1.4 | -1.015468 | -1.015468 |    -0.941481 |            74.0 | ####################
--    1.8 | -0.961817 | -0.961817 |    -0.828848 |           133.0 | ############################
--    2.3 | -0.938922 | -0.938922 |    -0.730353 |           208.6 | ################################

SELECT bond AS bond_length_found
FROM h2_reference r, LATERAL qvqe(h2(r.bond), 'x 0; x 2; rot XXXY p0') AS v
ORDER BY v.energy LIMIT 1;
--  bond_length_found
--              0.735
-- On a quantum computer, measure the energy at the angle found: qenergy(h2(0.735), 'x 0; x 2; rot XXXY p0',
-- ARRAY[0.1118], shots => 4000, backend => 'ibm') is one job on IBM hardware, once a superuser has allowed it.


-- ## Spins after a field is switched on
-- A chain of four spins (tiny magnets), all pointing up. Neighbours are coupled (ZZ), and at time 0 a field
-- across them (X) is switched on. qevolve gives an observable at each time: here the mean direction of the four.
DROP TABLE IF EXISTS chain_terms CASCADE;
CREATE TABLE chain_terms (pauli text, coeff float8, what text);
INSERT INTO chain_terms VALUES
  ('IIZZ', -1.0, 'coupling of spins 0 and 1'), ('IZZI', -1.0, 'coupling of spins 1 and 2'),
  ('ZZII', -1.0, 'coupling of spins 2 and 3'),
  ('IIIX', -0.9, 'the field on spin 0'), ('IIXI', -0.9, 'the field on spin 1'),
  ('IXII', -0.9, 'the field on spin 2'), ('XIII', -0.9, 'the field on spin 3');

SELECT t, round(value::numeric, 3) AS magnetization,
       repeat('.', greatest(0, (20 + 20 * value)::int)) || '*' AS "chart, from -1 to 1"
FROM qevolve((SELECT string_agg(pauli || ' ' || coeff, '; ') FROM chain_terms),
             'IIIZ 0.25; IIZI 0.25; IZII 0.25; ZIII 0.25',
             ARRAY(SELECT generate_series(0, 4.0, 0.25)::float8));
--  t    | magnetization | chart, from -1 to 1
--     0 |         1.000 | ........................................*
--  0.25 |         0.905 | ......................................*
--   0.5 |         0.686 | ..................................*
--  0.75 |         0.457 | .............................*
--     1 |         0.277 | ..........................*
--  1.25 |         0.154 | .......................*
--   1.5 |         0.089 | ......................*
--  1.75 |         0.081 | ......................*
--     2 |         0.108 | ......................*
--  2.25 |         0.133 | .......................*
--   2.5 |         0.131 | .......................*
--  2.75 |         0.111 | ......................*
--     3 |         0.090 | ......................*
--  3.25 |         0.066 | .....................*
--   3.5 |         0.024 | ....................*
--  3.75 |        -0.048 | ...................*
--     4 |        -0.149 | .................*


-- ## Evolution in small steps (Trotter-Suzuki)
-- A circuit cannot apply e^(-i H t) for a sum of terms at once, but it can apply each term for a short time, again
-- and again. With n steps the error falls like 1/n; ordering the terms symmetrically (half of the field, the
-- coupling, half of the field) makes it fall like 1/n^2.
-- Three spins: H = (Z0 Z1 + Z1 Z2) + 0.8 (X0 + X1 + X2), the time t = 1, and Y of spin 0 as the observable.
-- "rot P p0 c" applies the term c P for the time p0, so a circuit of n steps takes the step t / n as its parameter.
CREATE OR REPLACE FUNCTION trotter(n int, second_order boolean) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT string_agg(CASE WHEN second_order
           THEN 'rot IIX p0 0.4; rot IXI p0 0.4; rot XII p0 0.4; rot IZZ p0 1; rot ZZI p0 1; rot IIX p0 0.4; rot IXI p0 0.4; rot XII p0 0.4'
           ELSE 'rot IIX p0 0.8; rot IXI p0 0.8; rot XII p0 0.8; rot IZZ p0 1; rot ZZI p0 1' END, '; ')
  FROM generate_series(1, n)
$$;

WITH exact AS (
  SELECT value FROM qevolve('IZZ 1; ZZI 1; IIX 0.8; IXI 0.8; XII 0.8', 'IIY', ARRAY[1.0]))
SELECT n AS steps,
       round(abs(qenergy('IIY', trotter(n, false), ARRAY[1.0 / n]) - value)::numeric, 5) AS error_first_order,
       round(abs(qenergy('IIY', trotter(n, true), ARRAY[1.0 / n]) - value)::numeric, 5) AS error_second_order
FROM exact, unnest(ARRAY[1, 2, 4, 8, 16]) AS n;
--  steps | error_first_order | error_second_order
--      1 |           0.84232 |            0.13455
--      2 |           0.36430 |            0.01041
--      4 |           0.17913 |            0.00200
--      8 |           0.08903 |            0.00047
--     16 |           0.04440 |            0.00012


-- ## Cooling in imaginary time (QITE), with a recursive query
-- e^(-tau H) damps every state but the lowest, so "evolving in imaginary time" cools a system to its ground
-- state. It is not a gate; QITE replaces each small step by a rotation, computed from a measured mean value.
-- One qubit, H = Z + 0.5 X, the state ry(theta)|0>. Each step measures a = <X - 0.5 Z> and turns on by
-- 2 dtau a. A recursive query does the steps: each row takes the angle of the row before.
WITH RECURSIVE qite(step, theta) AS (
  SELECT 0, 0.0::float8
  UNION ALL
  SELECT step + 1, theta + 2 * 0.2 * qenergy('X 1; Z -0.5', 'ry 0 p0', ARRAY[theta])
  FROM qite WHERE step < 12)
SELECT step, round(theta::numeric, 4) AS theta,
       round(qenergy('Z 1; X 0.5', 'ry 0 p0', ARRAY[theta])::numeric, 5) AS energy
FROM qite ORDER BY step;
--  step | theta   | energy
--     0 |  0.0000 |  1.00000
--     1 | -0.2000 |  0.88073
--     2 | -0.4755 |  0.66019
--     3 | -0.8364 |  0.29902
--     4 | -1.2673 | -0.17832
--     5 | -1.7088 | -0.63282
--     6 | -2.0775 | -0.92247
--     7 | -2.3302 | -1.05110
--     8 | -2.4826 | -1.09677
--     9 | -2.5694 | -1.11145
--    10 | -2.6178 | -1.11602
--    11 | -2.6447 | -1.11742
--    12 | -2.6596 | -1.11785
-- The energy falls to the ground state's, -sqrt(1 + 0.25):
SELECT round(-sqrt(1.25)::numeric, 5) AS exact_ground_energy;
--  exact_ground_energy
--             -1.11803
