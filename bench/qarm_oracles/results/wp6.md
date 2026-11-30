# Oracle study: one executable, every path (WP6)

cpu-qpu 2d72048, qoracle 1f7e794. Produced by `python3 bench/qarm_oracles/demo.py`: a recorded run, to show if a live one is not possible.

The instance: `bss4_one`, W = [10, 10, 13, 10], T = 13, K = 2: 1 solution (x = 4).

The executable: `bss_search`, built once by `aarch64-linux-gnu-gcc -O1 -iquote include bench/qarm_oracles/app/bss_search.c`, AArch64 Linux, SHA-256 `73edf568887622d292784ceafddce003955b88ea10e2290cb27a399b9d679278`, checked before every run. Commands are shown from the repository's root; `fez.json` selects the noise model of IBM Fez, `nowhere.json` a device model that does not exist.

## 1. On a CPU, no runtime: the classical path

```
$ qemu-aarch64 -L /usr/aarch64-linux-gnu bss_search 4 13 2 10 10 13 10
path classical
found 4 check ok
```

path reported by the program: **classical**; answer 4, independent check: ok; 0.033 s

## 2. Under qarm_exec.py: QSEARCH, simulated exactly

```
$ python3 qarm_exec.py bss_search 4 13 2 10 10 13 10
path QSEARCH
found 4 check ok
[qarm: QSEARCH feasible, 4 bits: Grover's search with a 96-qubit, 377-gate oracle from feasible's machine code: x = 4 after 2 oracle calls in 5 rounds, checked by running feasible; times: oracle built and verified 0.0523 s, simulated on every input 0.0428 s, Grover 0.0013 s]
```

path reported by the program: **QSEARCH**; answer 4, independent check: ok; oracle: 96-qubit, 377-gate oracle; 0.526 s

## 3. Under QEMU with the Q-ARM plugin: the native runtime

```
$ qemu-aarch64 -L /usr/aarch64-linux-gnu -plugin libqarm-qemu.so bss_search 4 13 2 10 10 13 10
path QSEARCH
found 4 check ok
[qarm-qemu: the phase oracle of feasible from its machine code: 96 qubits, 377 gates (0.5 s)]
[qarm-qemu: QSEARCH feasible, 4 bits: oracle of 96 qubits and 377 gates from the machine code; Grover (BBHT) found x = 4 with 8 oracle calls in 6 rounds (simulated: the search register's 16 amplitudes)]
```

path reported by the program: **QSEARCH**; answer 4, independent check: ok; oracle: oracle of feasible from its machine code: 96 qubits, 377 gates; 0.857 s

## 4a. The QPU path on IBM Fez's noise model: 4 bits are too large to simulate with noise here

```
$ python3 qarm_exec.py --qpu --config fez.json bss_search 4 13 2 10 10 13 10
path classical
found 4 check ok
[qarm: --qpu: the backend failed: 'Aer simulation failed: ERROR: Insufficient memory to run circuit grover using the statevector simulator. Required memory: 140737488355328M, max memory: 8023M'; declined (W0 = 0): the program's classical path runs (--strict to stop here)]
```

path reported by the program: **classical**; answer 4, independent check: ok; 14.262 s

## 4b. The QPU path on IBM Fez's noise model, end to end: the 2-bit example

```
$ python3 qarm_exec.py --qpu --config fez.json tiny_search
Q-ARM QSEARCH: x = 3
[qarm: QSEARCH is_three, 2 bits on preview: noise model of fake_fez (156 qubits): 9 qubits (qubit reuse), 2 circuits (1000 shots each, up to 155 two-qubit gates), job ed8c2bd6-31d3-4997-808a-73a1368920c0, 10.1 s: x = 3, measured 993 times of 2000 (1. most frequent answer), checked by running is_three]
```

oracle: 9 qubits (qubit reuse); 12.61 s

## 5a. A predicate qoracle does not translate: declined, the classical path answers

```
$ python3 qarm_exec.py unsupported_search
marks found 3 by the classical path
calls found 7 by the classical path
floats found 7 by the classical path
[qarm: QSEARCH marks: qoracle: a memory write at 0x100008e8 'str w3, [x1, x2, lsl #2]' (a store to an address that depends on the input, or outside the stack); declined (W0 = 0): the program's classical path runs (--strict to stop here)]
[qarm: QSEARCH calls: qoracle: a function call at 0x1000092c 'bl #0x10000914'; declined (W0 = 0): the program's classical path runs (--strict to stop here)]
[qarm: QSEARCH floats: qoracle: a floating-point or SIMD register at 0x10000900 'ldr d0, [x1, #0xb88]'; declined (W0 = 0): the program's classical path runs (--strict to stop here)]
```

0.415 s

## 5b. An unavailable backend: declined, the classical path answers

```
$ python3 qarm_exec.py --config nowhere.json bss_search 4 13 2 10 10 13 10
path classical
found 4 check ok
[qarm: --qpu: preview device 'nowhere' is not a known IBM device (for example fez, torino); declined (W0 = 0): the program's classical path runs (--strict to stop here)]
```

path reported by the program: **classical**; answer 4, independent check: ok; 1.776 s

## 6. the direct-library path: qoracle and the simulator from Python, no binary

```
$ python3 -c 'import run; run.direct(bss4_one)'   # bench/qarm_oracles
```

path reported by the program: **library**; answer 4, independent check: ok; 0.094 s

## What the packet interface adds, and what it costs

| | the executable (packet path) | the direct-library path |
|---|---|---|
| what it needs | the executable, and a runtime when one is wanted | the C source, qoracle, a Python harness |
| the instance | read by the program at run time; the oracle is built from its memory | compiled into a source file per instance |
| without a runtime | the same file runs on the CPU: the classical path, unchanged | no answer unless the harness has its own fallback |
| an unsupported predicate | declined; the program's classical path answers and says so | an error in the harness |
| time to an answer, 4 bits | 0.526 s (a process: Python, Unicorn, the ELF, two oracle builds) | 0.094 s (in a running Python, one build) |
