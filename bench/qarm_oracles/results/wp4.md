# Oracle study: the complete cost (WP4)

cpu-qpu 934159f, qoracle 8b5475e; Intel(R) Xeon(R) Processor @ 2.10GHz, 2 cores. Produced by `python3 bench/qarm_oracles/cost.py`. Software simulation and resource counts; no quantum hardware.

## Construction of the generated oracle (qoracle, the instance compiled in)

Median of 5 builds in one process. Peak memory: the whole build in its own process, and in brackets that process with qoracle imported and nothing built.

| instance | compile | loop bound (f on every input) | translate | verify (every input) | total | inputs verified | peak memory |
|---|---|---|---|---|---|---|---|
| bss4_none | 26.7 ms | 2.5 ms | 6.6 ms | 2.9 ms | 39.1 ms | 16 (all) | 93 MB (83) |
| bss4_one | 24.4 ms | 1.9 ms | 5.8 ms | 1.9 ms | 33.0 ms | 16 (all) | 93 MB (83) |
| bss4_several | 32.9 ms | 2.0 ms | 4.3 ms | 2.2 ms | 43.1 ms | 16 (all) | 93 MB (83) |
| bss6_none | 27.7 ms | 11.5 ms | 7.7 ms | 4.7 ms | 51.5 ms | 64 (all) | 93 MB (83) |
| bss6_one | 29.5 ms | 8.9 ms | 5.8 ms | 3.3 ms | 49.8 ms | 64 (all) | 93 MB (83) |
| bss8_none | 30.9 ms | 32.8 ms | 7.8 ms | 8.7 ms | 82.3 ms | 256 (all) | 94 MB (83) |
| bss8_one | 36.5 ms | 38.9 ms | 8.1 ms | 8.7 ms | 95.5 ms | 256 (all) | 94 MB (83) |
| bss10_none | 37.5 ms | 167.8 ms | 13.9 ms | 38.5 ms | 260.6 ms | 1024 (all) | 97 MB (83) |
| bss10_one | 28.6 ms | 157.1 ms | 11.7 ms | 28.9 ms | 240.1 ms | 1024 (all) | 96 MB (83) |
| bss12_none | 37.1 ms | 672.9 ms | 21.5 ms | 110.3 ms | 839.0 ms | 4096 (all) | 107 MB (83) |
| bss12_one | 34.1 ms | 640.0 ms | 20.5 ms | 108.1 ms | 804.9 ms | 4096 (all) | 107 MB (83) |
| bss12_several | 37.5 ms | 586.3 ms | 19.6 ms | 106.6 ms | 756.1 ms | 4096 (all) | 107 MB (83) |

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
| bss4_one | library | 31 | yes (36 used) | 5747 | 2132 | 2.70 | 11224 | 0.12 s |
| bss4_one | hand | 27 | yes (29 used) | 2048 | 766 | 2.67 | 3858 | 0.04 s |
| bss6_one | generated | 218 | no: 218 > 156 | — | — | — | — | — |
| bss6_one | library | 36 | yes (40 used) | 10509 | 3716 | 2.83 | 21092 | 0.19 s |
| bss6_one | hand | 32 | yes (30 used) | 3592 | 1352 | 2.66 | 7670 | 0.06 s |
| bss8_one | generated | 456 | no: 456 > 156 | — | — | — | — | — |
| bss8_one | library | 47 | yes (53 used) | 20294 | 7032 | 2.89 | 38182 | 0.37 s |
| bss8_one | hand | 42 | yes (48 used) | 7072 | 2424 | 2.92 | 12026 | 0.11 s |
| bss10_one | generated | 646 | no: 646 > 156 | — | — | — | — | — |
| bss10_one | library | 52 | yes (54 used) | 27912 | 9494 | 2.94 | 51719 | 0.52 s |
| bss10_one | hand | 47 | yes (54 used) | 8803 | 3072 | 2.87 | 16109 | 0.13 s |
| bss12_one | generated | 1076 | no: 1076 > 156 | — | — | — | — | — |
| bss12_one | library | 57 | yes (57 used) | 36641 | 12536 | 2.92 | 69621 | 0.59 s |
| bss12_one | hand | 52 | yes (52 used) | 15025 | 4954 | 3.03 | 27275 | 0.23 s |

## Execution: the application under qarm_exec.py, cold and with the oracle cache

| instance | cold: oracle | simulate | Grover | process | warm: oracle | simulate | Grover | process | answers |
|---|---|---|---|---|---|---|---|---|---|
| bss4_none | 71.4 ms | 49.4 ms | 3.8 ms | 564.5 ms | 1.6 ms (from the cache) | 36.2 ms | 3.8 ms | 409.3 ms | none, none |
| bss4_one | 58.7 ms | 46.4 ms | 1.7 ms | 542.4 ms | 1.7 ms (from the cache) | 36.3 ms | 1.3 ms | 431.8 ms | ok, ok |
| bss4_several | 65.0 ms | 52.7 ms | 1.4 ms | 510.8 ms | 1.6 ms (from the cache) | 34.2 ms | 1.4 ms | 406.5 ms | ok, ok |
| bss6_none | 121.6 ms | 57.4 ms | 6.3 ms | 625.7 ms | 2.0 ms (from the cache) | 39.5 ms | 3.7 ms | 447.0 ms | none, none |
| bss6_one | 78.9 ms | 39.7 ms | 1.3 ms | 538.3 ms | 1.8 ms (from the cache) | 38.3 ms | 1.3 ms | 403.2 ms | ok, ok |
| bss8_none | 177.3 ms | 38.4 ms | 4.7 ms | 675.5 ms | 2.3 ms (from the cache) | 41.4 ms | 4.6 ms | 458.1 ms | none, none |
| bss8_one | 174.8 ms | 37.6 ms | 2.7 ms | 752.4 ms | 3.1 ms (from the cache) | 49.0 ms | 4.5 ms | 543.2 ms | ok, ok |
| bss10_none | 473.9 ms | 36.2 ms | 4.7 ms | 961.3 ms | 2.4 ms (from the cache) | 37.1 ms | 4.8 ms | 409.2 ms | none, none |
| bss10_one | 345.3 ms | 32.0 ms | 2.3 ms | 798.8 ms | 2.8 ms (from the cache) | 42.8 ms | 3.1 ms | 458.7 ms | ok, ok |
| bss12_none | 1.78 s | 43.2 ms | 7.6 ms | 2.25 s | 3.8 ms (from the cache) | 48.5 ms | 7.8 ms | 484.1 ms | none, none |
| bss12_one | 1.79 s | 45.2 ms | 6.0 ms | 2.27 s | 3.2 ms (from the cache) | 48.2 ms | 6.9 ms | 482.3 ms | ok, ok |
| bss12_several | 1.73 s | 37.1 ms | 1.9 ms | 2.15 s | 3.0 ms (from the cache) | 44.9 ms | 2.0 ms | 420.7 ms | ok, ok |
