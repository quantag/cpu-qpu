# Results: Q-ARM and CUDA-Q on one CPU

Intel(R) Xeon(R) Processor @ 2.10GHz, 2 cores; gcc (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0; CUDA-Q 0.17.0 (target qpp-cpu), Python 3.13.18. Produced by `python3 bench/run.py`; every implementation's result agrees with the others (exact values to 1e-8, shots within statistics).

## The quantum part, warm (a second call in the same process)

| workload | size | Q-ARM plain | Q-ARM + libqarm | Q-ARM under QEMU | CUDA-Q | CUDA-Q / Q-ARM + libqarm |
|---|---|---|---|---|---|---|
| GHZ state, 1000 shots | 8 qubits | 0.024 ms | 0.035 ms | 0.052 ms | 0.932 ms | 26.6× |
| GHZ state, 1000 shots | 12 qubits | 0.065 ms | 0.074 ms | 0.197 ms | 8.78 ms | 119× |
| GHZ state, 1000 shots | 16 qubits | — | 0.937 ms | 3.45 ms | 141 ms | 150× |
| GHZ state, 1000 shots | 20 qubits | — | 27.1 ms | 62.3 ms | 3.61 s | 133× |
| QAOA MaxCut, 3 layers, 20 energies | 8 qubits | 1.01 ms | 1.21 ms | 2.54 ms | 99.8 ms | 82.4× |
| QAOA MaxCut, 3 layers, 20 energies | 12 qubits | 12.8 ms | 15.2 ms | 40.3 ms | 1.99 s | 131× |
| QAOA MaxCut, 3 layers, 20 energies | 16 qubits | — | 264 ms | 645 ms | 44.7 s | 169× |
| QAOA MaxCut, 3 layers, 20 energies | 20 qubits | — | 4.03 s | 8.53 s | — | — (not run) |
| VQE energy and gradient, 5n parameters | 8 qubits | 0.115 ms | 0.141 ms | 0.345 ms | 205 ms | 1.45e+03× |
| VQE energy and gradient, 5n parameters | 12 qubits | 1.49 ms | 2.03 ms | 4.22 ms | 6.41 s | 3.16e+03× |
| VQE energy and gradient, 5n parameters | 16 qubits | — | 24.6 ms | 88.5 ms | 234 s | 9.5e+03× |
| VQE energy and gradient, 5n parameters | 20 qubits | — | 621 ms | 1.33 s | — | — (not run) |
| Trotter evolution, order 2, 50 steps | 8 qubits | 0.91 ms | 0.911 ms | 2 ms | 81.5 ms | 89.4× |
| Trotter evolution, order 2, 50 steps | 12 qubits | 23.6 ms | 16.8 ms | 40.5 ms | 2.02 s | 120× |
| Trotter evolution, order 2, 50 steps | 16 qubits | — | 193 ms | 647 ms | 53.4 s | 277× |
| Trotter evolution, order 2, 50 steps | 20 qubits | — | 4.76 s | 10.1 s | — | — (over the limit) |
| repetition code with feed-forward, 2000 shots, 5 qubits | 1 rounds | 1.39 ms | 0.977 ms | 2.84 ms | 451 ms | 461× |
| repetition code with feed-forward, 2000 shots, 5 qubits | 4 rounds | 18.7 ms | 18.7 ms | 36.6 ms | 1.13 s | 60.3× |
| repetition code with feed-forward, 2000 shots, 5 qubits | 16 rounds | 108 ms | 96 ms | 188 ms | 3.63 s | 37.8× |

## The quantum part, first call (CUDA-Q compiles its kernel here)

| workload | size | Q-ARM plain | Q-ARM + libqarm | Q-ARM under QEMU | CUDA-Q | CUDA-Q / Q-ARM + libqarm |
|---|---|---|---|---|---|---|
| GHZ state, 1000 shots | 8 qubits | 0.039 ms | 0.068 ms | 0.179 ms | 72.4 ms | 1.06e+03× |
| GHZ state, 1000 shots | 12 qubits | 0.111 ms | 0.144 ms | 0.397 ms | 120 ms | 830× |
| GHZ state, 1000 shots | 16 qubits | — | 1.75 ms | 4.58 ms | 236 ms | 135× |
| GHZ state, 1000 shots | 20 qubits | — | 41.6 ms | 81.2 ms | 3.51 s | 84.5× |
| QAOA MaxCut, 3 layers, 20 energies | 8 qubits | 0.963 ms | 1.23 ms | 3.41 ms | 210 ms | 171× |
| QAOA MaxCut, 3 layers, 20 energies | 12 qubits | 13.1 ms | 12.1 ms | 42.3 ms | 1.94 s | 160× |
| QAOA MaxCut, 3 layers, 20 energies | 16 qubits | — | 184 ms | 637 ms | 47.9 s | 261× |
| QAOA MaxCut, 3 layers, 20 energies | 20 qubits | — | 4 s | 8.8 s | — | — (not run) |
| VQE energy and gradient, 5n parameters | 8 qubits | 0.165 ms | 0.171 ms | 0.499 ms | 297 ms | 1.74e+03× |
| VQE energy and gradient, 5n parameters | 12 qubits | 1.98 ms | 2.13 ms | 4.42 ms | 6.47 s | 3.04e+03× |
| VQE energy and gradient, 5n parameters | 16 qubits | — | 30.1 ms | 94.7 ms | 225 s | 7.48e+03× |
| VQE energy and gradient, 5n parameters | 20 qubits | — | 596 ms | 1.38 s | — | — (not run) |
| Trotter evolution, order 2, 50 steps | 8 qubits | 0.936 ms | 0.992 ms | 2.16 ms | 146 ms | 147× |
| Trotter evolution, order 2, 50 steps | 12 qubits | 21.2 ms | 18.1 ms | 40.9 ms | 2.01 s | 111× |
| Trotter evolution, order 2, 50 steps | 16 qubits | — | 242 ms | 570 ms | 52.4 s | 217× |
| Trotter evolution, order 2, 50 steps | 20 qubits | — | 5.66 s | 10.2 s | — | — (over the limit) |
| repetition code with feed-forward, 2000 shots, 5 qubits | 1 rounds | 1.4 ms | 1.37 ms | 2.91 ms | 490 ms | 358× |
| repetition code with feed-forward, 2000 shots, 5 qubits | 4 rounds | 18.7 ms | 19.2 ms | 35.8 ms | 1.25 s | 64.9× |
| repetition code with feed-forward, 2000 shots, 5 qubits | 16 rounds | 131 ms | 109 ms | 191 ms | 3.95 s | 36.2× |

## The whole process: start-up, imports, the work twice

| workload | size | Q-ARM plain | Q-ARM + libqarm | Q-ARM under QEMU | CUDA-Q | CUDA-Q / Q-ARM + libqarm |
|---|---|---|---|---|---|---|
| GHZ state, 1000 shots | 8 qubits | 2.11 ms | 2.02 ms | 34.9 ms | 697 ms | 346× |
| GHZ state, 1000 shots | 12 qubits | 1.65 ms | 1.79 ms | 33.6 ms | 954 ms | 532× |
| GHZ state, 1000 shots | 16 qubits | — | 4.61 ms | 46.6 ms | 1 s | 217× |
| GHZ state, 1000 shots | 20 qubits | — | 72.2 ms | 197 ms | 7.65 s | 106× |
| QAOA MaxCut, 3 layers, 20 energies | 8 qubits | 3.88 ms | 4.1 ms | 40.9 ms | 865 ms | 211× |
| QAOA MaxCut, 3 layers, 20 energies | 12 qubits | 27.6 ms | 29.9 ms | 116 ms | 4.47 s | 150× |
| QAOA MaxCut, 3 layers, 20 energies | 16 qubits | — | 477 ms | 1.32 s | 93.3 s | 195× |
| QAOA MaxCut, 3 layers, 20 energies | 20 qubits | — | 8.03 s | 17.3 s | — | — (not run) |
| VQE energy and gradient, 5n parameters | 8 qubits | 2.03 ms | 1.84 ms | 35.1 ms | 1.13 s | 615× |
| VQE energy and gradient, 5n parameters | 12 qubits | 5.1 ms | 5.86 ms | 35 ms | 13.5 s | 2.31e+03× |
| VQE energy and gradient, 5n parameters | 16 qubits | — | 56.6 ms | 214 ms | 460 s | 8.11e+03× |
| VQE energy and gradient, 5n parameters | 20 qubits | — | 1.15 s | 2.75 s | — | — (not run) |
| Trotter evolution, order 2, 50 steps | 8 qubits | 3.53 ms | 3.52 ms | 34.4 ms | 874 ms | 248× |
| Trotter evolution, order 2, 50 steps | 12 qubits | 45.5 ms | 36.6 ms | 114 ms | 4.56 s | 125× |
| Trotter evolution, order 2, 50 steps | 16 qubits | — | 480 ms | 1.2 s | 106 s | 222× |
| Trotter evolution, order 2, 50 steps | 20 qubits | — | 10.6 s | 20.7 s | — | — (over the limit) |
| repetition code with feed-forward, 2000 shots, 5 qubits | 1 rounds | 5.06 ms | 4.58 ms | 40.8 ms | 1.54 s | 337× |
| repetition code with feed-forward, 2000 shots, 5 qubits | 4 rounds | 39.4 ms | 40.6 ms | 110 ms | 3.1 s | 76.4× |
| repetition code with feed-forward, 2000 shots, 5 qubits | 16 rounds | 242 ms | 202 ms | 420 ms | 8.08 s | 40× |

Q-ARM plain is the program built without a runtime: its packets are not executed and the classical path in `qarm.h` simulates up to 12 qubits, then refuses (—). Q-ARM + libqarm is the same source linked with the native runtime; Q-ARM under QEMU is the AArch64 binary of the same source, its packets executed by the QEMU plugin.

Each time is the median of 3 processes, or of one process when it ran over 60 s. "Not run": CUDA-Q at 20 qubits would need 40 (QAOA) or 402 (VQE gradient) expectation values of about 10 s each, so those cells were left out; the whole run takes about 1.5 hours on 2 cores.

## Lines of code (not blank, not a comment)

| workload | Q-ARM C | CUDA-Q Python |
|---|---|---|
| ghz | 24 | 18 |
| qaoa | 43 | 35 |
| vqe_grad | 36 | 36 |
| trotter | 23 | 28 |
| dynamic | 37 | 34 |
