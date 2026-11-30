# Oracle study: the complete cost (WP4)

cpu-qpu 24dbab9, qoracle 6ae3ca1; Intel(R) Xeon(R) Processor @ 2.10GHz, 2 cores. Produced by `python3 bench/qarm_oracles/cost.py`. Software simulation and resource counts; no quantum hardware.

## Construction of the generated oracle (qoracle, the instance compiled in)

Median of 5 builds in one process. Peak memory: the whole build in its own process, and in brackets that process with qoracle imported and nothing built.

| instance | compile | loop bound: how, time | translate | verify (every input) | total | inputs verified | peak memory |
|---|---|---|---|---|---|---|---|
| bss4_none | 24.8 ms | derived, in translate | 2.9 ms | 1.9 ms | 30.0 ms | 16 (all) | 90 MB (83) |
| bss4_one | 24.5 ms | derived, in translate | 3.3 ms | 2.0 ms | 29.9 ms | 16 (all) | 90 MB (83) |
| bss4_several | 28.5 ms | derived, in translate | 4.6 ms | 2.7 ms | 33.4 ms | 16 (all) | 90 MB (83) |
| bss6_none | 30.0 ms | derived, in translate | 6.4 ms | 4.4 ms | 40.8 ms | 64 (all) | 90 MB (83) |
| bss6_one | 32.7 ms | derived, in translate | 5.4 ms | 4.2 ms | 42.3 ms | 64 (all) | 90 MB (83) |
| bss8_none | 32.8 ms | derived, in translate | 5.9 ms | 7.8 ms | 46.2 ms | 256 (all) | 90 MB (83) |
| bss8_one | 25.7 ms | derived, in translate | 6.0 ms | 8.5 ms | 40.0 ms | 256 (all) | 90 MB (83) |
| bss10_none | 27.3 ms | derived, in translate | 7.4 ms | 29.4 ms | 63.8 ms | 1024 (all) | 91 MB (83) |
| bss10_one | 28.1 ms | derived, in translate | 7.3 ms | 28.1 ms | 64.5 ms | 1024 (all) | 91 MB (83) |
| bss12_none | 25.4 ms | derived, in translate | 10.0 ms | 113.7 ms | 156.6 ms | 4096 (all) | 92 MB (83) |
| bss12_one | 28.6 ms | derived, in translate | 9.7 ms | 110.2 ms | 148.5 ms | 4096 (all) | 92 MB (83) |
| bss12_several | 29.0 ms | derived, in translate | 9.9 ms | 111.7 ms | 152.2 ms | 4096 (all) | 92 MB (83) |

## Search

Known M is a separate condition: it uses the true number of solutions, which the runtime does not have. Unknown M is BBHT as the runtime runs it (400 seeds).

| instance | M | known M: iterations | success | runs for 95% | oracle calls | BBHT: success in budget | calls mean | median | 95th pct | classical checks |
|---|---|---|---|---|---|---|---|---|---|---|
| bss4_none | 0 | — | — | — | — | 0.000 | 23.7 | 23 | 25 | 20.8 |
| bss4_one | 1 | 3 | 0.961 | 1 | 3 | 1.000 | 1.8 | 1 | 5 | 4.7 |
| bss4_several | 3 | 1 | 0.949 | 2 | 2 | 1.000 | 0.6 | 1 | 1 | 2.9 |
| bss6_none | 0 | — | — | — | — | 0.000 | 43.0 | 43 | 46 | 20.3 |
| bss6_one | 1 | 6 | 0.997 | 1 | 6 | 1.000 | 5.4 | 4 | 13 | 7.6 |
| bss8_none | 0 | — | — | — | — | 0.000 | 81.6 | 81 | 88 | 22.1 |
| bss8_one | 1 | 12 | 1.000 | 1 | 12 | 1.000 | 15.8 | 15 | 34 | 11.4 |
| bss10_none | 0 | — | — | — | — | 0.000 | 159.0 | 158 | 172 | 24.9 |
| bss10_one | 1 | 25 | 0.999 | 1 | 25 | 1.000 | 37.1 | 35 | 77 | 15.2 |
| bss12_none | 0 | — | — | — | — | 0.000 | 312.9 | 310 | 340 | 28.1 |
| bss12_one | 1 | 50 | 1.000 | 1 | 50 | 1.000 | 77.8 | 72 | 161 | 18.7 |
| bss12_several | 6 | 20 | 1.000 | 1 | 20 | 1.000 | 29.1 | 26 | 61 | 14.0 |

Per oracle: one iteration is the oracle and the diffuser.

| instance | oracle | qubits | Toffoli per iteration | depth per iteration | known M: Toffoli in all | BBHT: Toffoli, mean |
|---|---|---|---|---|---|---|
| bss4_none | generated | 91 | 111 | 163 | — | 2627 |
| bss4_none | library | 31 | 345 | 332 | — | 8164 |
| bss4_none | hand | 27 | 91 | 212 | — | 2154 |
| bss4_one | generated | 101 | 119 | 167 | 357 | 211 |
| bss4_one | library | 31 | 345 | 332 | 1035 | 611 |
| bss4_one | hand | 27 | 91 | 212 | 273 | 161 |
| bss4_several | generated | 99 | 117 | 169 | 234 | 76 |
| bss4_several | library | 31 | 345 | 332 | 690 | 223 |
| bss4_several | hand | 27 | 91 | 212 | 182 | 59 |
| bss6_none | generated | 218 | 259 | 249 | — | 11135 |
| bss6_none | library | 36 | 605 | 566 | — | 26010 |
| bss6_none | hand | 32 | 155 | 411 | — | 6664 |
| bss6_one | generated | 218 | 259 | 249 | 1554 | 1405 |
| bss6_one | library | 36 | 605 | 566 | 3630 | 3282 |
| bss6_one | hand | 32 | 155 | 411 | 930 | 841 |
| bss8_none | generated | 453 | 531 | 399 | — | 43346 |
| bss8_none | library | 47 | 1145 | 1039 | — | 93466 |
| bss8_none | hand | 42 | 269 | 688 | — | 21958 |
| bss8_one | generated | 456 | 533 | 403 | 6396 | 8416 |
| bss8_one | library | 47 | 1145 | 1039 | 13740 | 18080 |
| bss8_one | hand | 42 | 269 | 688 | 3228 | 4248 |
| bss10_none | generated | 643 | 759 | 437 | — | 120651 |
| bss10_none | library | 52 | 1553 | 1382 | — | 246865 |
| bss10_none | hand | 47 | 359 | 756 | — | 57067 |
| bss10_one | generated | 646 | 763 | 431 | 19075 | 28296 |
| bss10_one | library | 52 | 1553 | 1382 | 38825 | 57593 |
| bss10_one | hand | 47 | 359 | 756 | 8975 | 13314 |
| bss12_none | generated | 1081 | 1259 | 611 | — | 393963 |
| bss12_none | library | 57 | 2033 | 1947 | — | 636161 |
| bss12_none | hand | 52 | 537 | 1506 | — | 168037 |
| bss12_one | generated | 1076 | 1255 | 609 | 62750 | 97648 |
| bss12_one | library | 57 | 2033 | 1947 | 101650 | 158183 |
| bss12_one | hand | 52 | 537 | 1506 | 26850 | 41783 |
| bss12_several | generated | 1076 | 1257 | 603 | 25140 | 36544 |
| bss12_several | library | 57 | 2033 | 1947 | 40660 | 59104 |
| bss12_several | hand | 52 | 537 | 1506 | 10740 | 15612 |

## One iteration on IBM Fez's model (156 qubits, heavy hex)

| instance | oracle | qubits | fits | two-qubit gates routed | unrouted (6 per Toffoli) | routing factor | depth | transpile |
|---|---|---|---|---|---|---|---|---|
| bss4_one | generated | 101 | yes (106 used) | 4449 | 864 | 5.15 | 4204 | 0.1 s |
| bss4_one | library | 31 | yes (36 used) | 5747 | 2132 | 2.70 | 11224 | 0.11 s |
| bss4_one | hand | 27 | yes (29 used) | 2048 | 766 | 2.67 | 3858 | 0.04 s |
| bss6_one | generated | 218 | no: 218 > 156 | — | — | — | — | — |
| bss6_one | library | 36 | yes (40 used) | 10509 | 3716 | 2.83 | 21092 | 0.19 s |
| bss6_one | hand | 32 | yes (30 used) | 3592 | 1352 | 2.66 | 7670 | 0.06 s |
| bss8_one | generated | 456 | no: 456 > 156 | — | — | — | — | — |
| bss8_one | library | 47 | yes (53 used) | 20294 | 7032 | 2.89 | 38182 | 0.31 s |
| bss8_one | hand | 42 | yes (48 used) | 7072 | 2424 | 2.92 | 12026 | 0.12 s |
| bss10_one | generated | 646 | no: 646 > 156 | — | — | — | — | — |
| bss10_one | library | 52 | yes (54 used) | 27912 | 9494 | 2.94 | 51719 | 0.42 s |
| bss10_one | hand | 47 | yes (54 used) | 8803 | 3072 | 2.87 | 16109 | 0.13 s |
| bss12_one | generated | 1076 | no: 1076 > 156 | — | — | — | — | — |
| bss12_one | library | 57 | yes (57 used) | 36641 | 12536 | 2.92 | 69621 | 0.61 s |
| bss12_one | hand | 52 | yes (52 used) | 15025 | 4954 | 3.03 | 27275 | 0.17 s |

## Execution: the application under qarm_exec.py, cold and with the oracle cache

| instance | cold: oracle | simulate | Grover | process | warm: oracle | simulate | Grover | process | answers |
|---|---|---|---|---|---|---|---|---|---|
| bss4_none | 55.3 ms | 39.4 ms | 3.6 ms | 506.5 ms | 1.6 ms (from the cache) | 36.9 ms | 4.7 ms | 453.8 ms | none, none |
| bss4_one | 56.7 ms | 49.3 ms | 1.8 ms | 581.0 ms | 2.0 ms (from the cache) | 42.5 ms | 1.4 ms | 506.5 ms | ok, ok |
| bss4_several | 61.2 ms | 54.6 ms | 2.4 ms | 587.0 ms | 1.6 ms (from the cache) | 38.3 ms | 1.4 ms | 466.4 ms | ok, ok |
| bss6_none | 72.6 ms | 53.6 ms | 5.2 ms | 586.6 ms | 1.7 ms (from the cache) | 37.7 ms | 4.9 ms | 445.9 ms | none, none |
| bss6_one | 53.8 ms | 41.3 ms | 1.2 ms | 513.9 ms | 1.9 ms (from the cache) | 37.0 ms | 1.3 ms | 471.1 ms | ok, ok |
| bss8_none | 79.5 ms | 40.6 ms | 4.1 ms | 538.4 ms | 2.2 ms (from the cache) | 50.3 ms | 4.5 ms | 459.5 ms | none, none |
| bss8_one | 78.8 ms | 45.4 ms | 2.8 ms | 572.0 ms | 1.9 ms (from the cache) | 41.5 ms | 2.8 ms | 418.9 ms | ok, ok |
| bss10_none | 120.4 ms | 44.3 ms | 5.2 ms | 595.5 ms | 2.6 ms (from the cache) | 41.1 ms | 5.3 ms | 444.9 ms | none, none |
| bss10_one | 115.1 ms | 40.4 ms | 2.9 ms | 585.8 ms | 2.2 ms (from the cache) | 37.7 ms | 3.0 ms | 398.1 ms | ok, ok |
| bss12_none | 266.2 ms | 39.2 ms | 6.8 ms | 693.3 ms | 3.2 ms (from the cache) | 45.7 ms | 7.7 ms | 492.9 ms | none, none |
| bss12_one | 276.2 ms | 46.0 ms | 5.7 ms | 700.7 ms | 2.9 ms (from the cache) | 56.1 ms | 8.9 ms | 453.1 ms | ok, ok |
| bss12_several | 266.5 ms | 37.7 ms | 1.8 ms | 713.4 ms | 3.3 ms (from the cache) | 48.7 ms | 2.2 ms | 442.4 ms | ok, ok |
