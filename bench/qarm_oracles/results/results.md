# Oracle study: measurements (WP1, WP2)

cpu-qpu 1248c46, qoracle 8b5475e; Intel(R) Xeon(R) Processor @ 2.10GHz, 2 cores. Produced by `python3 bench/qarm_oracles/run.py`. Every oracle below was checked by this script on every input (signs equal the reference predicate, work qubits back to 0), independently of qoracle's own check. Every answer below was checked by the reference predicate.

## Phase oracles: generated from the C function, assembled from Qiskit's library, written by hand

All in X, CNOT, Toffoli, Z; T count = 7 per Toffoli; depth over that gate set, unrouted.

| instance | width | solutions | generated: qubits | Toffoli | depth | library: qubits | Toffoli | depth | hand: qubits | Toffoli | depth | gen/hand qubits | gen/hand Toffoli | checks |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| bss4_none | 4 | 0 | 91 | 108 | 156 | 31 | 342 | 326 | 27 | 88 | 205 | 3.4 | 1.23 | ok, ok, ok |
| bss4_one | 4 | 1 | 101 | 116 | 160 | 31 | 342 | 326 | 27 | 88 | 205 | 3.7 | 1.32 | ok, ok, ok |
| bss4_several | 4 | 3 | 99 | 114 | 162 | 31 | 342 | 326 | 27 | 88 | 205 | 3.7 | 1.30 | ok, ok, ok |
| bss6_none | 6 | 0 | 218 | 252 | 238 | 36 | 598 | 555 | 32 | 148 | 400 | 6.8 | 1.70 | ok, ok, ok |
| bss6_one | 6 | 1 | 218 | 252 | 238 | 36 | 598 | 555 | 32 | 148 | 400 | 6.8 | 1.70 | ok, ok, ok |
| bss6_several | 6 | 3 | 217 | 252 | 234 | 36 | 598 | 555 | 32 | 148 | 398 | 6.8 | 1.70 | ok, ok, ok |
| bss8_none | 8 | 0 | 453 | 520 | 384 | 47 | 1134 | 1024 | 42 | 258 | 673 | 10.8 | 2.02 | ok, ok, ok |
| bss8_one | 8 | 1 | 456 | 522 | 388 | 47 | 1134 | 1024 | 42 | 258 | 673 | 10.9 | 2.02 | ok, ok, ok |
| bss8_several | 8 | 4 | 460 | 526 | 382 | 47 | 1134 | 1024 | 42 | 258 | 673 | 11.0 | 2.04 | ok, ok, ok |
| bss10_none | 10 | 0 | 643 | 744 | 418 | 52 | 1538 | 1364 | 47 | 344 | 737 | 13.7 | 2.16 | ok, ok, ok |
| bss10_one | 10 | 1 | 646 | 748 | 412 | 52 | 1538 | 1364 | 47 | 344 | 737 | 13.7 | 2.17 | ok, ok, ok |
| bss10_several | 10 | 5 | 647 | 748 | 412 | 52 | 1538 | 1364 | 47 | 344 | 737 | 13.8 | 2.17 | ok, ok, ok |
| bss12_none | 12 | 0 | 1081 | 1240 | 588 | 57 | 2014 | 1924 | 52 | 518 | 1483 | 20.8 | 2.39 | ok, ok, ok |
| bss12_one | 12 | 1 | 1076 | 1236 | 586 | 57 | 2014 | 1924 | 52 | 518 | 1483 | 20.7 | 2.39 | ok, ok, ok |
| bss12_several | 12 | 6 | 1076 | 1238 | 580 | 57 | 2014 | 1924 | 52 | 518 | 1483 | 20.7 | 2.39 | ok, ok, ok |

## Time to an answer (software; no quantum hardware)

Native: -O2, median of 101 runs in one process. Direct: qoracle and the simulator called from Python on the C function (one oracle build). QSEARCH: the application under qarm_exec.py (two oracle builds: one to prove the result is 0 or 1, then the phase oracle), its own timings, and the whole process. "Simulated" is the oracle's gates on every input; "Grover" is BBHT on the resulting signs.

| instance | enumerate | DP | direct: build | simulated | Grover | QSEARCH: build | simulated | Grover | process |
|---|---|---|---|---|---|---|---|---|---|
| bss4_none | 72 ns | 530 ns | 42.4 ms | 593.0 µs | 690.0 µs | 63.2 ms | 52.0 ms | 4.9 ms | 583.0 ms |
| bss4_one | 66 ns | 899 ns | 44.7 ms | 427.0 µs | 285.0 µs | 50.7 ms | 56.0 ms | 2.0 ms | 538.0 ms |
| bss4_several | 33 ns | 548 ns | 36.9 ms | 538.0 µs | 304.0 µs | 54.0 ms | 39.8 ms | 1.5 ms | 513.0 ms |
| bss6_none | 401 ns | 2.5 µs | 50.3 ms | 872.0 µs | 527.0 µs | 70.6 ms | 38.1 ms | 3.6 ms | 498.0 ms |
| bss6_one | 249 ns | 2.1 µs | 43.7 ms | 1.1 ms | 386.0 µs | 72.8 ms | 38.8 ms | 1.3 ms | 520.0 ms |
| bss6_several | 170 ns | 4.3 µs | 44.3 ms | 808.0 µs | 220.0 µs | 70.2 ms | 38.5 ms | 1.2 ms | 514.0 ms |
| bss8_none | 2.1 µs | 14.7 µs | 85.9 ms | 1.6 ms | 650.0 µs | 145.8 ms | 37.7 ms | 4.2 ms | 637.0 ms |
| bss8_one | 533 ns | 15.6 µs | 69.9 ms | 1.3 ms | 273.0 µs | 146.4 ms | 37.0 ms | 2.5 ms | 594.0 ms |
| bss8_several | 680 ns | 15.5 µs | 75.5 ms | 1.3 ms | 223.0 µs | 209.3 ms | 38.0 ms | 1.8 ms | 658.0 ms |
| bss10_none | 24.8 µs | 32.4 µs | 206.1 ms | 2.6 ms | 1.1 ms | 622.2 ms | 53.7 ms | 6.3 ms | 1.19 s |
| bss10_one | 635 ns | 41.5 µs | 202.8 ms | 2.7 ms | 550.0 µs | 587.9 ms | 37.8 ms | 2.9 ms | 1.10 s |
| bss10_several | 471 ns | 36.5 µs | 255.7 ms | 4.2 ms | 520.0 µs | 505.9 ms | 38.3 ms | 2.5 ms | 964.0 ms |
| bss12_none | 171.6 µs | 230.8 µs | 1.10 s | 10.6 ms | 3.5 ms | 1.90 s | 50.3 ms | 8.9 ms | 2.37 s |
| bss12_one | 110.1 µs | 244.3 µs | 627.5 ms | 6.6 ms | 1.3 ms | 1.62 s | 53.7 ms | 8.0 ms | 2.14 s |
| bss12_several | 78.2 µs | 226.4 µs | 749.5 ms | 7.6 ms | 1.0 ms | 1.72 s | 49.1 ms | 3.3 ms | 2.17 s |

## Answers

| instance | enumerate | DP | direct (Grover) | CPU path | QSEARCH | QSEARCH oracle (runtime instance) | oracle calls |
|---|---|---|---|---|---|---|---|
| bss4_none | none | none | none | none | none | 97 qubits, 391 gates | 24 |
| bss4_one | 4 (ok) | 4 (ok) | 4 (ok) | 4 (ok) | 4 (ok) | 96 qubits, 377 gates | 2 |
| bss4_several | 1 (ok) | 1 (ok) | 2 (ok) | 1 (ok) | 8 (ok) | 98 qubits, 395 gates | 3 |
| bss6_none | none | none | none | none | none | 209 qubits, 833 gates | 43 |
| bss6_one | 48 (ok) | 48 (ok) | 48 (ok) | 48 (ok) | 48 (ok) | 209 qubits, 833 gates | 2 |
| bss6_several | 19 (ok) | 20 (ok) | 20 (ok) | 19 (ok) | 20 (ok) | 207 qubits, 823 gates | 2 |
| bss8_none | none | none | none | none | none | 450 qubits, 1771 gates | 79 |
| bss8_one | 65 (ok) | 65 (ok) | 65 (ok) | 65 (ok) | 65 (ok) | 450 qubits, 1771 gates | 24 |
| bss8_several | 82 (ok) | 82 (ok) | 137 (ok) | 82 (ok) | 82 (ok) | 446 qubits, 1743 gates | 4 |
| bss10_none | none | none | none | none | none | 632 qubits, 2449 gates | 167 |
| bss10_one | 65 (ok) | 65 (ok) | 65 (ok) | 65 (ok) | 65 (ok) | 632 qubits, 2439 gates | 31 |
| bss10_several | 57 (ok) | 100 (ok) | 449 (ok) | 57 (ok) | 368 (ok) | 628 qubits, 2421 gates | 13 |
| bss12_none | none | none | none | none | none | 1059 qubits, 4171 gates | 327 |
| bss12_one | 2328 (ok) | 2328 (ok) | 2328 (ok) | 2328 (ok) | 2328 (ok) | 1064 qubits, 4195 gates | 164 |
| bss12_several | 2108 (ok) | 2577 (ok) | 3204 (ok) | 2108 (ok) | 3204 (ok) | 1067 qubits, 4191 gates | 7 |

## Refusals (predicates/unsupported.c through QSEARCH)

| function | runtime | program output | as on the CPU |
|---|---|---|---|
| marks | qoracle: a memory write at 0x100008e8 'str w3, [x1, x2, lsl #2]' (a store to an address that depends on the input, or outside the stack); declined (W0 = 0): the program's classical path runs (--strict to stop here) | marks found 3 by the classical path | yes |
| calls | qoracle: a function call at 0x1000092c 'bl #0x10000914'; declined (W0 = 0): the program's classical path runs (--strict to stop here) | calls found 7 by the classical path | yes |
| floats | qoracle: a floating-point or SIMD register at 0x10000900 'ldr d0, [x1, #0xb88]'; declined (W0 = 0): the program's classical path runs (--strict to stop here) | floats found 7 by the classical path | yes |
