# Oracle study: correctness and semantic boundaries (WP3)

cpu-qpu 1248c46, qoracle 8b5475e. Produced by `python3 bench/qarm_oracles/check.py`.

## Semantics: generated oracles against independent references (all 256 inputs)

| predicate | what it exercises | solutions | qubits | Toffoli | check |
|---|---|---|---|---|---|
| `signed_cmp` | signed char conversion, signed comparison | 94 | 128 | 120 | ok |
| `wrap` | unsigned multiply and add, wrap-around | 1 | 330 | 282 | ok |
| `signed_div` | / and % on negative values (truncation) | 28 | 1030 | 930 | ok |
| `arith_shift` | arithmetic right shift | 36 | 34 | 36 | ok |
| `branches` | a switch and branches on x | 81 | 604 | 606 | ok |
| `lookup` | a constant table at an index from x | 16 | 54 | 72 | ok |
| `stack_array` | a stack array at an index from x | 36 | 50 | 54 | ok |
| `multiply` | a 4 x 4-bit product | 7 | 151 | 146 | ok |

## Equivalence after decomposition and transpiling (uniform superposition of the inputs)

Overlap |<ideal|out>| with the ideal phase state; 1 to 1e-9 passes. Logical circuits, no device routing.

| instance | oracle | form | gates | overlap | largest state | time | |
|---|---|---|---|---|---|---|---|
| bss4_one | generated | Clifford+T | 2007 | 1.000000000000 | 16 | 0.007 s | ok |
| bss4_one | generated | IBM basis, level 0, whole circuit | 2471 | 1.000000000000 | 16 | 0.027 s | ok |
| bss4_one | generated | IBM basis, level 0, windows of 12 gates | 2471 | 1.000000000000 | 16 | 0.011 s | ok |
| bss4_one | generated | IBM basis, level 1, whole circuit | 2332 | 1.000000000000 | 16 | 0.026 s | ok |
| bss4_one | generated | IBM basis, level 1, windows of 12 gates | 2354 | 1.000000000000 | 16 | 0.011 s | ok |
| bss4_one | library | Clifford+T | 5381 | 1.000000000000 | 16 | 0.019 s | ok |
| bss4_one | library | IBM basis, level 0, whole circuit | 6749 | 1.000000000000 | 16 | 0.598 s | ok |
| bss4_one | library | IBM basis, level 0, windows of 12 gates | 6749 | 1.000000000000 | 16 | 0.041 s | ok |
| bss4_one | library | IBM basis, level 1, whole circuit | 5629 | 1.000000000000 | 16 | 0.55 s | ok |
| bss4_one | library | IBM basis, level 1, windows of 12 gates | 6063 | 1.000000000000 | 16 | 0.052 s | ok |
| bss4_one | hand | Clifford+T | 1565 | 1.000000000000 | 16 | 0.007 s | ok |
| bss4_one | hand | IBM basis, level 0, whole circuit | 1917 | 1.000000000000 | 16 | 0.033 s | ok |
| bss4_one | hand | IBM basis, level 0, windows of 12 gates | 1917 | 1.000000000000 | 16 | 0.005 s | ok |
| bss4_one | hand | IBM basis, level 1, whole circuit | 1589 | 1.000000000000 | 16 | 0.029 s | ok |
| bss4_one | hand | IBM basis, level 1, windows of 12 gates | 1745 | 1.000000000000 | 16 | 0.005 s | ok |
| bss6_one | generated | Clifford+T | 4379 | 1.000000000000 | 64 | 0.051 s | ok |
| bss6_one | generated | IBM basis, level 0, whole circuit | 5387 | 1.000000000000 | 64 | 0.181 s | ok |
| bss6_one | generated | IBM basis, level 0, windows of 12 gates | 5387 | 1.000000000000 | 64 | 0.097 s | ok |
| bss6_one | generated | IBM basis, level 1, whole circuit | 5094 | 1.000000000000 | 64 | 0.178 s | ok |
| bss6_one | generated | IBM basis, level 1, windows of 12 gates | 5128 | 1.000000000000 | 64 | 0.099 s | ok |
| bss6_one | library | Clifford+T | 9357 | 1.000000000000 | 64 | 0.105 s | ok |
| bss6_one | library | IBM basis, level 0, whole circuit | 11749 | 1.000000000000 | 64 | 3.84 s | ok |
| bss6_one | library | IBM basis, level 0, windows of 12 gates | 11749 | 1.000000000000 | 64 | 0.327 s | ok |
| bss6_one | library | IBM basis, level 1, whole circuit | 9751 | 1.000000000000 | 64 | 4.072 s | ok |
| bss6_one | library | IBM basis, level 1, windows of 12 gates | 10539 | 1.000000000000 | 64 | 0.312 s | ok |
| bss6_one | hand | Clifford+T | 2661 | 1.000000000000 | 64 | 0.032 s | ok |
| bss6_one | hand | IBM basis, level 0, whole circuit | 3253 | 1.000000000000 | 64 | 0.054 s | ok |
| bss6_one | hand | IBM basis, level 0, windows of 12 gates | 3253 | 1.000000000000 | 64 | 0.037 s | ok |
| bss6_one | hand | IBM basis, level 1, whole circuit | 2646 | 1.000000000000 | 64 | 0.13 s | ok |
| bss6_one | hand | IBM basis, level 1, windows of 12 gates | 2933 | 1.000000000000 | 64 | 0.044 s | ok |
| bss8_one | generated | Clifford+T | 9075 | 1.000000000000 | 256 | 0.543 s | ok |
| bss8_one | generated | IBM basis, level 0, whole circuit | 11163 | too large for the sparse check | — | 10.697 s | not checked |
| bss8_one | generated | IBM basis, level 0, windows of 12 gates | 11163 | 1.000000000000 | 256 | 1.071 s | ok |
| bss8_one | generated | IBM basis, level 1, whole circuit | 10580 | too large for the sparse check | — | 9.499 s | not checked |
| bss8_one | generated | IBM basis, level 1, windows of 12 gates | 10634 | 1.000000000000 | 256 | 1.099 s | ok |
| bss8_one | library | Clifford+T | 17745 | 1.000000000000 | 256 | 0.965 s | ok |
| bss8_one | library | IBM basis, level 0, whole circuit | 22281 | too large for the sparse check | — | 32.402 s | not checked |
| bss8_one | library | IBM basis, level 0, windows of 12 gates | 22281 | 1.000000000000 | 256 | 1.964 s | ok |
| bss8_one | library | IBM basis, level 1, whole circuit | 18609 | too large for the sparse check | — | 28.701 s | not checked |
| bss8_one | library | IBM basis, level 1, windows of 12 gates | 19955 | 1.000000000000 | 256 | 1.812 s | ok |
| bss8_one | hand | Clifford+T | 4721 | 1.000000000000 | 256 | 0.212 s | ok |
| bss8_one | hand | IBM basis, level 0, whole circuit | 5753 | 1.000000000000 | 256 | 8.929 s | ok |
| bss8_one | hand | IBM basis, level 0, windows of 12 gates | 5753 | 1.000000000000 | 256 | 0.313 s | ok |
| bss8_one | hand | IBM basis, level 1, whole circuit | 4797 | too large for the sparse check | — | 6.593 s | not checked |
| bss8_one | hand | IBM basis, level 1, windows of 12 gates | 5213 | 1.000000000000 | 256 | 0.266 s | ok |
| bss10_one | generated | Clifford+T | 12945 | 1.000000000000 | 1024 | 3.535 s | ok |
| bss10_one | generated | IBM basis, level 0, whole circuit | 15937 | too large for the sparse check | — | 64.201 s | not checked |
| bss10_one | generated | IBM basis, level 0, windows of 12 gates | 15937 | 1.000000000000 | 1024 | 7.74 s | ok |
| bss10_one | generated | IBM basis, level 1, whole circuit | 15118 | too large for the sparse check | — | 57.797 s | not checked |
| bss10_one | generated | IBM basis, level 1, windows of 12 gates | 15188 | 1.000000000000 | 1024 | 6.366 s | ok |
| bss10_one | library | Clifford+T | 23951 | 1.000000000000 | 1024 | 4.374 s | ok |
| bss10_one | library | IBM basis, level 0, whole circuit | 30103 | too large for the sparse check | — | 83.128 s | not checked |
| bss10_one | library | IBM basis, level 0, windows of 12 gates | 30103 | 1.000000000000 | 1024 | 13.972 s | ok |
| bss10_one | library | IBM basis, level 1, whole circuit | 25073 | too large for the sparse check | — | 74.873 s | not checked |
| bss10_one | library | IBM basis, level 1, windows of 12 gates | 27013 | 1.000000000000 | 1024 | 12.648 s | ok |
| bss10_one | hand | Clifford+T | 6111 | 1.000000000000 | 1024 | 0.945 s | ok |
| bss10_one | hand | IBM basis, level 0, whole circuit | 7487 | 1.000000000000 | 1024 | 24.549 s | ok |
| bss10_one | hand | IBM basis, level 0, windows of 12 gates | 7487 | 1.000000000000 | 1024 | 1.367 s | ok |
| bss10_one | hand | IBM basis, level 1, whole circuit | 6113 | too large for the sparse check | — | 30.2 s | not checked |
| bss10_one | hand | IBM basis, level 1, windows of 12 gates | 6824 | 1.000000000000 | 1024 | 1.284 s | ok |

The harness itself: one gate broken must be caught.

| break | overlap | caught |
|---|---|---|
| Clifford+T without its T gate 7 | 0.923879533 | yes |
| IBM basis with rz 5 (after an sx) off by 0.001 rad | 0.999999875 | yes |
| IBM basis without sx 4 | 0.707106781 | yes |
| IBM basis in windows without cx 0 | 0.500000000 | yes |

## Behaviour of the application

| case | result | path and answer | |
|---|---|---|---|
| bss4_several: 3 solutions | different answers, both feasible | cpu: ('classical', 1, 'ok'); qsearch: ('QSEARCH', 8, 'ok') | ok |
| bss12_several: 6 solutions | different answers, both feasible | cpu: ('classical', 2108, 'ok'); qsearch: ('QSEARCH', 3204, 'ok') | ok |
| bss8_none: no solution | none found within the budget, reported as such | qsearch: ('QSEARCH (budget)', None, 'none') | ok |
| unsupported predicates | declined; the classical path answers | output: ['marks found 3 by the classical path', 'calls found 7 by the classical path', 'floats found 7 by the classical path'] | ok |
| an unavailable backend (a device model that does not exist) | declined; the classical path answers; --strict stops with exit 70 | qsearch: ('classical', 4, 'ok'); strict_exit: 70 | ok |
