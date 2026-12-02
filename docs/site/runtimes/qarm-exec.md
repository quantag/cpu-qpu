# `qarm_exec.py`: the Python runtime

`python3 qarm_exec.py PROGRAM [ARGS]` runs an ordinary arm64 executable, macOS (Mach-O, as built on an Apple
Silicon Mac) or Linux (ELF, dynamically linked, PIE or not), and executes its Q-ARM packets. It implements every
profile of ISA 1.4 and is the reference for the Qiskit and CUDA-Q backends.

## Options

| Option | Meaning |
| --- | --- |
| `-q` | no reports of quantum instructions on stderr |
| `--strict` | stop the program (exit code 70) when an oracle is declined, instead of taking the classical path |
| `--qpu` | use `config.json`'s backend |
| `--config FILE` | another config file |
| `--backend NAME` | `simulator`, `aer`, `preview`, `ibm` or `cudaq`; overrides the config's `"backend"` |
| `--cudaq-target NAME` | the CUDA-Q target (for example `nvidia`) |

With none of `--qpu`, `--config` or `--backend`, the exact simulator is used, so no run spends QPU time unless
asked. `QCPU_SEED=n` makes the simulator's measurements repeatable. Built oracles are cached per process, keyed by a
hash of the function's code and the data segments; `QARM_ORACLE_CACHE=DIR` keeps them across runs.

```
$ python3 qarm_exec.py tiny_search                     # the exact simulator
$ python3 qarm_exec.py --backend preview tiny_search   # IBM's noise model of Fez, no account
$ python3 qarm_exec.py --qpu tiny_search               # config.json: "ibm" is a real device
$ python3 qarm_exec.py --backend cudaq --cudaq-target nvidia h2_vqe
```

## How it runs a program

- **The program** is loaded at its own addresses; pointers are rebased (chained fixups, `R_AARCH64_RELATIVE`) and
  its imports bound. `main(argc, argv)` runs in Unicorn, a full 64-bit ARM emulator.
- **The C library** is served by the runtime: `printf` (macOS and Linux variadic conventions, and glibc's
  `__printf_chk`), `puts`, `putchar`, `putc`, `fputs`, `fwrite`, `fflush`, `exit`, `strlen`, `memset`, `memcpy`,
  `stdout`, `stderr`, `__stack_chk_guard`. Any other import stops the program with its name (exit code 70). For
  programs that use more of the C library (`fopen`, `malloc`, `qsort` ...), use the [QEMU plugin](qemu.md).
- **Packets** are found by scanning every executable segment, so binaries patched by `tools/qarm_patch.py` run too.
  Each quantum instruction is reported on stderr.

## The coprocessor

- **Oracle instructions.** The oracle is built from the function's machine code by qoracle and run on the exact
  simulator. Between oracle calls only the argument register is in superposition, so the state is 2^bits
  amplitudes; the oracle's phases come from running its gates on all basis inputs at once (bit planes). A
  1066-qubit oracle therefore costs no more than its 2^bits inputs.
- **On a QPU,** `QSEARCH` sends **one job** holding Grover's circuit for every iteration count
  `j = 0 .. floor(π/4 · sqrt(2^bits))`, since round-by-round adaptivity would queue once per round. The job id is
  printed as soon as the job is sent. The measured answers of all circuits are pooled and checked by running `f`,
  most frequent first.
- **Variational, Circuit, Dynamics, Dynamic:** NumPy state vectors on the exact backend; Qiskit circuits on `aer`,
  `preview` and `ibm`; CUDA-Q kernels on `cudaq` ([Backends](backends.md)).
- **Async:** every request completes at `QSUBMIT`.

## Declines and refusals

- An oracle that cannot be built exactly is **declined** (`W0 = 0`) with the reason on stderr: a function that calls
  another, vector code, or a circuit larger than the device. The program's classical path runs (for QArmAuto, the
  loop as written). `--strict` stops instead.
- A table or buffer that cannot be read or written (null, unmapped) is **refused** (`W0 = 2`). The program goes on.
- An oracle larger than the device is refused before anything is submitted, with the numbers
  (`needs 1120 qubits, fake_fez has 156: not run`).

## Noise and checks

Noise changes which answers are measured, never what `QSEARCH` returns: `W3` is always an answer for which the
program's own `f` returned 1. If noise hides every solution, the result is `W0 = 2` (none found), the same as for a
search with no solution.

In practice the limit on hardware today is depth, not width: `is_three` already has 155 two-qubit gates after
transpiling to Fez, where one CZ would do.

## Requirements

`pip install -r requirements.txt`: Qiskit, qiskit-aer, qiskit-ibm-runtime, Unicorn, lief, capstone and qoracle (the
oracle builder). The CUDA-Q backend also needs the `cudaq` package.
