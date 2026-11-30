# Oracle study: one improvement, before and after (WP5)

cpu-qpu 387ce54, qoracle 1f7e794. Produced by `python3 bench/qarm_oracles/improve.py`. The improvement: qoracle's qubit reuse (`reuse=True`). Every oracle checked on every input by this script.

## The instances the study was developed on

| instance | qubits before | after | reduction | Toffoli before | after | depth before | after | qubits / hand, before | after | fits Fez (156) before | after | checks |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| bss4_none | 91 | 57 | 37% | 108 | 108 | 156 | 144 | 3.4 | 2.1 | yes | yes | ok, ok |
| bss4_one | 101 | 65 | 36% | 116 | 116 | 160 | 146 | 3.7 | 2.4 | yes | yes | ok, ok |
| bss4_several | 99 | 63 | 36% | 114 | 114 | 162 | 146 | 3.7 | 2.3 | yes | yes | ok, ok |
| bss6_none | 218 | 132 | 39% | 252 | 252 | 238 | 212 | 6.8 | 4.1 | no | yes | ok, ok |
| bss6_one | 218 | 132 | 39% | 252 | 252 | 238 | 212 | 6.8 | 4.1 | no | yes | ok, ok |
| bss6_several | 217 | 132 | 39% | 252 | 252 | 234 | 210 | 6.8 | 4.1 | no | yes | ok, ok |
| bss8_none | 453 | 271 | 40% | 520 | 520 | 384 | 346 | 10.8 | 6.5 | no | no | ok, ok |
| bss8_one | 456 | 273 | 40% | 522 | 522 | 388 | 348 | 10.9 | 6.5 | no | no | ok, ok |
| bss8_several | 460 | 277 | 40% | 526 | 526 | 382 | 346 | 11.0 | 6.6 | no | no | ok, ok |
| bss10_none | 643 | 382 | 41% | 744 | 744 | 418 | 384 | 13.7 | 8.1 | no | no | ok, ok |
| bss10_one | 646 | 386 | 40% | 748 | 748 | 412 | 382 | 13.7 | 8.2 | no | no | ok, ok |
| bss10_several | 647 | 386 | 40% | 748 | 748 | 412 | 380 | 13.8 | 8.2 | no | no | ok, ok |
| bss12_none | 1081 | 636 | 41% | 1240 | 1240 | 588 | 534 | 20.8 | 12.2 | no | no | ok, ok |
| bss12_one | 1076 | 632 | 41% | 1236 | 1236 | 586 | 534 | 20.7 | 12.2 | no | no | ok, ok |
| bss12_several | 1076 | 634 | 41% | 1238 | 1238 | 580 | 532 | 20.7 | 12.2 | no | no | ok, ok |

## Held-out instances

| instance | qubits before | after | reduction | Toffoli before | after | depth before | after | qubits / hand, before | after | fits Fez (156) before | after | checks |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| held4_none | 114 | 73 | 36% | 130 | 130 | 166 | 152 | 4.2 | 2.7 | yes | yes | ok, ok |
| held4_one | 103 | 65 | 37% | 122 | 122 | 156 | 148 | 3.8 | 2.4 | yes | yes | ok, ok |
| held4_several | 112 | 73 | 35% | 130 | 130 | 160 | 150 | 4.1 | 2.7 | yes | yes | ok, ok |
| held6_none | 240 | 147 | 39% | 276 | 276 | 284 | 258 | 7.5 | 4.6 | no | yes | ok, ok |
| held6_one | 245 | 149 | 39% | 278 | 278 | 296 | 264 | 7.7 | 4.7 | no | yes | ok, ok |
| held6_several | 242 | 149 | 38% | 278 | 278 | 284 | 258 | 7.6 | 4.7 | no | yes | ok, ok |
| held8_none | 458 | 269 | 41% | 522 | 522 | 374 | 338 | 11.7 | 6.9 | no | no | ok, ok |
| held8_one | 462 | 273 | 41% | 526 | 526 | 372 | 336 | 11.8 | 7.0 | no | no | ok, ok |
| held8_several | 456 | 269 | 41% | 522 | 522 | 368 | 336 | 11.7 | 6.9 | no | no | ok, ok |
| held10_none | 690 | 407 | 41% | 790 | 790 | 452 | 412 | 14.7 | 8.7 | no | no | ok, ok |
| held10_one | 683 | 401 | 41% | 784 | 784 | 450 | 412 | 14.5 | 8.5 | no | no | ok, ok |
| held10_several | 686 | 405 | 41% | 788 | 788 | 446 | 408 | 14.6 | 8.6 | no | no | ok, ok |
| held12_none | 998 | 585 | 41% | 1152 | 1152 | 556 | 508 | 19.2 | 11.2 | no | no | ok, ok |
| held12_one | 1007 | 591 | 41% | 1158 | 1158 | 568 | 512 | 19.4 | 11.4 | no | no | ok, ok |
| held12_several | 1004 | 589 | 41% | 1156 | 1156 | 564 | 510 | 19.3 | 11.3 | no | no | ok, ok |

## The semantic predicates (WP3), against their references

| predicate | qubits before | after | reduction | Toffoli before | after | check after |
|---|---|---|---|---|---|---|
| `signed_cmp` | 128 | 98 | 23% | 120 | 120 | ok |
| `wrap` | 330 | 213 | 35% | 282 | 282 | ok |
| `signed_div` | 1030 | 697 | 32% | 930 | 930 | ok |
| `arith_shift` | 34 | 32 | 6% | 36 | 36 | ok |
| `branches` | 604 | 423 | 30% | 606 | 606 | ok |
| `lookup` | 54 | 43 | 20% | 72 | 72 | ok |
| `stack_array` | 50 | 34 | 32% | 54 | 54 | ok |
| `multiply` | 151 | 100 | 34% | 146 | 146 | ok |

## On IBM Fez's model: one Grover iteration of the reused oracle (one-solution instances that fit)

| instance | qubits | two-qubit gates routed | unrouted | routing factor | depth |
|---|---|---|---|---|---|
| bss4_one | 65 | 3369 | 792 | 4.25 | 3821 |
| bss6_one | 132 | 7638 | 1716 | 4.45 | 6119 |
| bss8_one | 273 | does not fit | | | |
| bss10_one | 386 | does not fit | | | |
| bss12_one | 632 | does not fit | | | |
| held4_one | 65 | 3334 | 820 | 4.07 | 3930 |
| held6_one | 149 | 9489 | 1908 | 4.97 | 7462 |
| held8_one | 273 | does not fit | | | |
| held10_one | 401 | does not fit | | | |
| held12_one | 591 | does not fit | | | |

## Rewritten forms of the reused oracles, on a superposition

| instance | form | overlap | |
|---|---|---|---|
| bss4_one | Clifford+T | 1.000000000000 | ok |
| bss4_one | IBM basis, level 0, windows of 12 gates | 1.000000000000 | ok |
| bss4_one | IBM basis, level 1, windows of 12 gates | 1.000000000000 | ok |
| bss6_one | Clifford+T | 1.000000000000 | ok |
| bss6_one | IBM basis, level 0, windows of 12 gates | 1.000000000000 | ok |
| bss6_one | IBM basis, level 1, windows of 12 gates | 1.000000000000 | ok |
| held4_one | Clifford+T | 1.000000000000 | ok |
| held4_one | IBM basis, level 0, windows of 12 gates | 1.000000000000 | ok |
| held4_one | IBM basis, level 1, windows of 12 gates | 1.000000000000 | ok |
| held6_one | Clifford+T | 1.000000000000 | ok |
| held6_one | IBM basis, level 0, windows of 12 gates | 1.000000000000 | ok |
| held6_one | IBM basis, level 1, windows of 12 gates | 1.000000000000 | ok |
