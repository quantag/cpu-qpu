# Oracle study: first measurements (WP1)

cpu-qpu 8790ca9, qoracle 8b5475e; Intel(R) Xeon(R) Processor @ 2.10GHz, 2 cores. Produced by `python3 bench/qarm_oracles/run.py`. Every oracle below was checked by this script on every input (signs equal the reference predicate, work qubits back to 0), independently of qoracle's own check.

## Phase oracles: generated from the C function vs assembled from Qiskit's library

Both in X, CNOT, Toffoli, Z; T count at 7 per Toffoli; depth over that gate set, unrouted.

| instance | width | solutions | generated: qubits | Toffoli | depth | library: qubits | Toffoli | depth | qubits gen/lib | Toffoli gen/lib | checks |
|---|---|---|---|---|---|---|---|---|---|---|---|
| bss4_none | 4 | 0 | 91 | 108 | 156 | 31 | 342 | 326 | 2.9 | 0.32 | ok, ok |
| bss4_one | 4 | 1 | 101 | 116 | 160 | 31 | 342 | 326 | 3.3 | 0.34 | ok, ok |
| bss4_several | 4 | 3 | 99 | 114 | 162 | 31 | 342 | 326 | 3.2 | 0.33 | ok, ok |
| bss6_none | 6 | 0 | 218 | 252 | 238 | 36 | 598 | 555 | 6.1 | 0.42 | ok, ok |
| bss6_one | 6 | 1 | 218 | 252 | 238 | 36 | 598 | 555 | 6.1 | 0.42 | ok, ok |
| bss6_several | 6 | 3 | 217 | 252 | 234 | 36 | 598 | 555 | 6.0 | 0.42 | ok, ok |
| bss8_none | 8 | 0 | 453 | 520 | 384 | 47 | 1134 | 1024 | 9.6 | 0.46 | ok, ok |
| bss8_one | 8 | 1 | 456 | 522 | 388 | 47 | 1134 | 1024 | 9.7 | 0.46 | ok, ok |
| bss8_several | 8 | 4 | 460 | 526 | 382 | 47 | 1134 | 1024 | 9.8 | 0.46 | ok, ok |
| bss10_none | 10 | 0 | 643 | 744 | 418 | 52 | 1538 | 1364 | 12.4 | 0.48 | ok, ok |
| bss10_one | 10 | 1 | 646 | 748 | 412 | 52 | 1538 | 1364 | 12.4 | 0.49 | ok, ok |
| bss10_several | 10 | 5 | 647 | 748 | 412 | 52 | 1538 | 1364 | 12.4 | 0.49 | ok, ok |
| bss12_none | 12 | 0 | 1081 | 1240 | 588 | 57 | 2014 | 1924 | 19.0 | 0.62 | ok, ok |
| bss12_one | 12 | 1 | 1076 | 1236 | 586 | 57 | 2014 | 1924 | 18.9 | 0.61 | ok, ok |
| bss12_several | 12 | 6 | 1076 | 1238 | 580 | 57 | 2014 | 1924 | 18.9 | 0.61 | ok, ok |

## The application: one executable, instance read at run time

| instance | CPU path | answer | QSEARCH oracle (runtime instance) | answer | oracle calls | check | qarm_exec wall |
|---|---|---|---|---|---|---|---|
| bss4_none | classical | none | 97 qubits, 391 gates | none | 24 | none, none | 0.487 s |
| bss4_one | classical | 4 | 96 qubits, 377 gates | 4 | 2 | ok, ok | 0.697 s |
| bss4_several | classical | 1 | 98 qubits, 395 gates | 8 | 3 | ok, ok | 0.653 s |
| bss6_none | classical | none | 209 qubits, 833 gates | none | 43 | none, none | 0.455 s |
| bss6_one | classical | 48 | 209 qubits, 833 gates | 48 | 2 | ok, ok | 0.698 s |
| bss6_several | classical | 19 | 207 qubits, 823 gates | 20 | 2 | ok, ok | 0.612 s |
| bss8_none | classical | none | 450 qubits, 1771 gates | none | 79 | none, none | 0.811 s |
| bss8_one | classical | 65 | 450 qubits, 1771 gates | 65 | 24 | ok, ok | 0.646 s |
| bss8_several | classical | 82 | 446 qubits, 1743 gates | 82 | 4 | ok, ok | 0.785 s |
| bss10_none | classical | none | 632 qubits, 2449 gates | none | 167 | none, none | 1.08 s |
| bss10_one | classical | 65 | 632 qubits, 2439 gates | 65 | 31 | ok, ok | 1.055 s |
| bss10_several | classical | 57 | 628 qubits, 2421 gates | 368 | 13 | ok, ok | 1.183 s |
| bss12_none | classical | none | 1059 qubits, 4171 gates | none | 327 | none, none | 2.886 s |
| bss12_one | classical | 2328 | 1064 qubits, 4195 gates | 2328 | 164 | ok, ok | 2.069 s |
| bss12_several | classical | 2108 | 1067 qubits, 4191 gates | 3204 | 7 | ok, ok | 2.637 s |

## Refusals (predicates/unsupported.c through QSEARCH)

| function | runtime | program output | as on the CPU |
|---|---|---|---|
| marks | qoracle: a memory write at 0x100008e8 'str w3, [x1, x2, lsl #2]' (a store to an address that depends on the input, or outside the stack); declined (W0 = 0): the program's classical path runs (--strict to stop here) | marks found 3 | yes |
| calls | qoracle: a function call at 0x1000092c 'bl #0x10000914'; declined (W0 = 0): the program's classical path runs (--strict to stop here) | calls found 7 | yes |
| floats | qoracle: a floating-point or SIMD register at 0x10000900 'ldr d0, [x1, #0xb40]'; declined (W0 = 0): the program's classical path runs (--strict to stop here) | floats found 7 | yes |
