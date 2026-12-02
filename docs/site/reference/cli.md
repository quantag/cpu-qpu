# Command-line tools

Every tool prints its full help with `--help`. Python tools run from the repository root after
`pip install -r requirements.txt`.

## Quantum CPU

### `cpu_qpu.py`: run a binary on the quantum CPU

```
python3 cpu_qpu.py [options] binary
```

`binary` is an ELF or Mach-O object or executable, a raw `.bin`, or a `.c` file (compiled first). `arm_qpu.py` is the
same tool under its older name. See [Running binaries](../quantum-cpu/running-binaries.md).

| Option | Meaning |
| --- | --- |
| `--arch ARCH` | `arm64`, `riscv64`, `riscv32`, `x86_64` (default: from the file header, else the config's `arch`) |
| `--entry ENTRY` | function to run (default `main`, else the first function) |
| `--args A ...` | X0, X1, ... initial values; `&k` = pointer to user data cell k |
| `--mem 1,2,3` | user data cells (32-bit ints) |
| `--config FILE` | configuration file |
| `-v`, `--verbose` | CPU/QPU comparison, resources, and a report |
| `--report PREFIX` | write the report to PREFIX.md and PREFIX.json |
| `--cc CC` | compiler for `.c` input: `clang`, `gcc` or a command |
| `-O OPT` | optimization level for `.c` input: 0, 1, 2, s |

### `grover.py`: Grover's search with a C predicate

```
python3 grover.py examples/grover_square.c --entry is_root --bits 4
```

| Option | Meaning |
| --- | --- |
| `--entry ENTRY` | the predicate `int f(int x)`, returning 0 or 1 (required) |
| `--bits BITS` | search over x = 0 … 2^bits − 1 (default 4) |
| `--iterations N` | Grover iterations, `auto` (optimal) or a list `0,1,2` |
| `--shots`, `--seed` | measurements; Aer's seed |
| `--backend exact\|aer` | sparse state vector (default) or Qiskit Aer MPS |
| `--no-uncompute` | omit U⁻¹ (shows that amplification then fails) |
| `--config`, `--cc`, `-O` | as for `cpu_qpu.py` |
| `--json FILE` | write the results |

### `shor.py`: Shor's algorithm with C modular exponentiation

```
python3 shor.py --N 15 --a 7
python3 shor.py examples/shor_modexp.c --entry modexp --N 35 --a 2 --shots 2000
```

| Option | Meaning |
| --- | --- |
| `binary` | C file or object with `unsigned modexp(unsigned a, unsigned x, unsigned n)` (default: the built-in example) |
| `--entry`, `--N`, `--a` | the function; the number to factor; the base (default: try 2, 3, 4 ...) |
| `--bits t` | exponent qubits (default: smallest t with 2^t ≥ N²) |
| `--shots`, `--seed` | |
| `--no-uncompute` | omit U⁻¹ (order finding then fails) |
| `--full-state` | apply the inverse QFT to the whole state (slow cross-check) |
| `--config`, `--cc`, `-O`, `--json` | as above |

See [Grover and Shor](../quantum-cpu/grover-shor.md).

### `qcpucc`: build programs with `__qcpu__` functions

```
qcpucc game.c -o game                      # an executable
qcpucc lib.c --shared -o libgame.so        # a library
qcpucc --qcpu-mode qoracle --qcpu-export out game.c -o game
```

| Option | Meaning |
| --- | --- |
| `-o OUTPUT` | output file |
| `--shared` | build a shared library (`.dylib` / `.so`) |
| `--qcpu-isa ISA` | the quantum CPU's instruction set: `arm64` (default), `riscv64`, `riscv32`, `x86_64` |
| `--qcpu-width W` | register width, 8..16 (default 16) |
| `--qcpu-memory N` | data memory in ints, a power of two (default 512) |
| `--qcpu-max-steps N` | default cycle limit per call |
| `--qcpu-opt N` | optimization level of the quantum-CPU code (default 1) |
| `--qcpu-mode M` | `qcpu` (default), `qoracle`, or `qcpu,qoracle` (chosen at run time by `QCPU_MODE`) |
| `--qcpu-export DIR` | with `qoracle`: write each circuit as OpenQASM 3, CUDA-Q (Python and C++) and JSON |
| `--cc CC` | host C compiler (default `$CC`, else `cc`) |
| `--keep` | keep the generated wrapper source |

Other options go to the host compiler or linker. CMake: `add_qcpu_executable`. See [qcpucc](../quantum-cpu/qcpucc.md).

### `qcpu_run.py`: algorithms around an exported oracle

```
python3 qcpu_run.py grover out/consistent_phase.qasm --expect 78
python3 qcpu_run.py bv out/parity_phase.qasm --backend preview
```

| Option | Meaning |
| --- | --- |
| `bv` \| `grover` | Bernstein–Vazirani or Grover's search |
| `oracle` | `NAME_phase.qasm` written by `qcpucc --qcpu-export` |
| `--config FILE` | default: the repository's `config.json` |
| `--backend` | `simulator`, `aer`, `preview`, `ibm` |
| `--iterations N` | Grover iterations (default: for one solution) |
| `--expect X` | the right answer, to report how often it was measured |
| `--shots N` | overrides the config |
| `--save FILE` | also write the result as JSON |

See [qcpu_run.py](../quantum-cpu/qcpu-run.md).

### `qpu_dll.py`: a shared library that runs on the quantum CPU

```
python3 qpu_dll.py mathlib.c --header mathlib.h -o libmathlib_qpu.so
```

| Option | Meaning |
| --- | --- |
| `--header H` | the header that declares the functions to export (required) |
| `-o OUTPUT` | default `libNAME_qpu.so` / `NAME_qpu.dll` |
| `--arch`, `--cc`, `-O` | the QPU code's architecture, compiler and optimization |
| `--width`, `--memory`, `--max-steps` | the machine: 8..16 bits (16), ints (512), cycles per call (1000000) |
| `--target linux\|windows`, `--host-cc CC` | the library's system and compiler (MinGW for Windows from Linux) |
| `--keep` | keep the generated C file |

See [The quantum CPU as a library](../quantum-cpu/dll.md).

## Q-ARM

### `qarm-run`, `qarm-cc`

See [qarm-run and qarm-cc](../runtimes/qarm-run.md).

### `qarm_exec.py`

```
python3 qarm_exec.py [-q] [--strict] [--qpu] [--config FILE] [--backend NAME] [--cudaq-target T] PROGRAM [ARGS]
```

See [qarm_exec.py](../runtimes/qarm-exec.md).

### `tools/qarm_patch.py`

```
python3 tools/qarm_patch.py PROGRAM [--scan] [--auto] [--search FUNC=PRED:BITS] [--min FUNC=COST:BITS] [-o OUT]
```

See [Patching built binaries](../qarm/patch.md).

### `tools/qarm_molecule.py`

```
python3 tools/qarm_molecule.py --name lih --atom "Li 0 0 0; H 0 0 1.5949" --basis sto-3g --active 2,5 -o lih.h
```

| Option | Meaning |
| --- | --- |
| `--name` | the molecule's name in the header |
| `--atom` | PySCF geometry in Å |
| `--basis` | basis set (e.g. `sto-3g`, `6-31g`) |
| `--active E,O` | electrons and orbitals of the active space (default: all) |
| `--charge`, `--spin` | charge; 2S, the unpaired electrons |
| `--check-max-qubits N` | run the CASCI check up to this many qubits |
| `-o FILE` | the header (default: stdout) |

See [VQE](../qarm/vqe.md#molecules-toolsqarm_moleculepy).

### `tools/qarm_oracle.py`

The oracle helper of the QEMU plugin: builds the phase or compute oracle of a function in a running Linux program.

| Option | Meaning |
| --- | --- |
| `--elf FILE` | the program |
| `--function ADDR` | the function's address in the running program |
| `--code HEX` | its first bytes there (finds the load base) |
| `--base ADDR` | the load base, instead of `--code` |
| `--bits N` | input bits |
| `--kind phase\|compute` | phase oracle (`QSEARCH`, `QCOUNT`) or compute oracle (`QMIN` ...) |
| `--ranges` | print the data segments to pass with `--memory`, and exit |
| `--memory FILE` | the data segments' current bytes |

Output: a header line (`qarm-oracle 1 ...` or `qarm-oracle 2 ...`), then one gate per line: `x q`, `cx c t`,
`ccx c1 c2 t`, `z q`.

### `qarm.py`: Q-ARM v1

```
python3 qarm.py compile SOURCE.qasm -o PREFIX [--symbol NAME]
python3 qarm.py run IMAGE.bin [--qubits N] [--steps N] [--width 6..16] [--shots N] [--seed N]
```

See [Q-ARM v1](../qarm/v1.md).

### Other tools

| Tool | Does |
| --- | --- |
| `tools/qarm_sv_bench.c` | benchmarks the state vector on a molecule header |
| `tools/qcpu_diagrams.py` | draws the quantum-CPU diagrams in `docs/images` |
| `tools/compare_specialized.py` | compares the quantum CPU with specialized circuits |
| `tools/test_report.py` | writes `docs/test_results.md` from the test runs |
