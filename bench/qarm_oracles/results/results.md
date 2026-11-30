# Oracle study: measurements (WP1, WP2)

cpu-qpu 7a390fa, qoracle 8b5475e; Intel(R) Xeon(R) Processor @ 2.10GHz, 2 cores. Produced by `python3 bench/qarm_oracles/run.py`. Every oracle below was checked by this script on every input (signs equal the reference predicate, work qubits back to 0), independently of qoracle's own check. Every answer below was checked by the reference predicate.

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
| bss4_none | 103 ns | 673 ns | 36.1 ms | 367.0 µs | 456.0 µs | 63.3 ms | 50.7 ms | 4.8 ms | 510.0 ms |
| bss4_one | 40 ns | 546 ns | 35.6 ms | 417.0 µs | 211.0 µs | 54.4 ms | 43.4 ms | 1.4 ms | 551.0 ms |
| bss4_several | 39 ns | 548 ns | 41.3 ms | 484.0 µs | 336.0 µs | 52.0 ms | 38.8 ms | 1.2 ms | 479.0 ms |
| bss6_none | 313 ns | 2.1 µs | 46.9 ms | 845.0 µs | 492.0 µs | 67.9 ms | 37.7 ms | 3.8 ms | 519.0 ms |
| bss6_one | 254 ns | 2.1 µs | 47.9 ms | 915.0 µs | 302.0 µs | 67.9 ms | 36.7 ms | 1.2 ms | 493.0 ms |
| bss6_several | 128 ns | 2.4 µs | 42.1 ms | 672.0 µs | 206.0 µs | 76.5 ms | 40.6 ms | 1.4 ms | 537.0 ms |
| bss8_none | 2.1 µs | 15.5 µs | 89.6 ms | 2.1 ms | 639.0 µs | 166.2 ms | 37.1 ms | 4.6 ms | 646.0 ms |
| bss8_one | 526 ns | 15.6 µs | 81.0 ms | 1.4 ms | 286.0 µs | 150.9 ms | 41.0 ms | 2.9 ms | 604.0 ms |
| bss8_several | 687 ns | 15.5 µs | 111.2 ms | 1.6 ms | 268.0 µs | 155.9 ms | 38.3 ms | 1.8 ms | 621.0 ms |
| bss10_none | 29.1 µs | 37.8 µs | 202.5 ms | 2.2 ms | 963.0 µs | 459.0 ms | 56.4 ms | 9.3 ms | 1.01 s |
| bss10_one | 537 ns | 33.7 µs | 199.9 ms | 2.5 ms | 544.0 µs | 556.6 ms | 31.9 ms | 2.3 ms | 1.01 s |
| bss10_several | 529 ns | 41.5 µs | 249.0 ms | 3.9 ms | 504.0 µs | 475.9 ms | 46.0 ms | 2.6 ms | 1.01 s |
| bss12_none | 207.4 µs | 235.9 µs | 679.5 ms | 7.4 ms | 3.2 ms | 1.78 s | 55.4 ms | 10.2 ms | 2.31 s |
| bss12_one | 91.8 µs | 230.8 µs | 957.1 ms | 11.5 ms | 2.6 ms | 1.93 s | 51.6 ms | 6.7 ms | 2.53 s |
| bss12_several | 81.2 µs | 234.5 µs | 929.1 ms | 9.3 ms | 1.1 ms | 2.11 s | 48.7 ms | 2.5 ms | 2.59 s |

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
| marks | qoracle: a memory write at 0x100008e8 'str w3, [x1, x2, lsl #2]' (a store to an address that depends on the input, or outside the stack); declined (W0 = 0): the program's classical path runs (--strict to stop here) | marks found 3 | yes |
| calls | qoracle: a function call at 0x1000092c 'bl #0x10000914'; declined (W0 = 0): the program's classical path runs (--strict to stop here) | calls found 7 | yes |
| floats | qoracle: a floating-point or SIMD register at 0x10000900 'ldr d0, [x1, #0xb40]'; declined (W0 = 0): the program's classical path runs (--strict to stop here) | floats found 7 | yes |
