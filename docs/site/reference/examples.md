# Examples

Every example is ordinary C. The quantum-CPU examples run with `cpu_qpu.py`, `grover.py`, `shor.py` or `qcpucc`;
the QISA examples build with `qarm-cc` (or `clang -O1 -iquote include ... -lm`) and run natively, under
`qarm-run`, or under `qarm_exec.py`.

## Quantum CPU: `examples/`

| File | What it shows | Run |
| --- | --- | --- |
| `hello.c` | `printf` from the quantum CPU's output log | `python3 cpu_qpu.py examples/hello.c` |
| `algorithms.c` | small classic algorithms on the quantum machine | `python3 cpu_qpu.py examples/algorithms.c --entry gcd --args 84 36` |
| `factor.c` | prime factorization by trial division | `python3 cpu_qpu.py examples/factor.c --entry factorize --args 84 '&0'` |
| `grover_tiny.c` | the smallest Grover example, small enough for Qiskit Aer | `python3 grover.py examples/grover_tiny.c --entry is_two --bits 2 --backend aer` |
| `grover_square.c` | square roots of 9 modulo 16 | `python3 grover.py examples/grover_square.c --entry is_root --bits 4` |
| `grover_divisor.c` | which 4-bit numbers divide 91 | `python3 grover.py examples/grover_divisor.c --entry divides91 --bits 4 --iterations 2` |
| `small_oracles.c` | `hidden` and `is_three`: oracles small enough for today's devices | `python3 qcpucc.py --qcpu-mode qoracle --qcpu-export oracle examples/small_oracles.c -o small_oracles`, then `qcpu_run.py` |
| `shor_modexp.c` | a^x mod n by square-and-multiply, Shor's oracle | `python3 shor.py examples/shor_modexp.c --entry modexp --N 35 --a 2` |
| `codebreaker/` | Code Breaker (Mastermind): a game whose `__qcpu__` scoring runs on the quantum CPU, and a Grover solver | `qcpucc` / CMake, see [qcpucc](../quantum-cpu/qcpucc.md) |
| `dll/` | a library whose functions run on the quantum CPU, called from an ordinary program | `make -C examples/dll run`, see [DLL](../quantum-cpu/dll.md) |

`hello.main.report.md` and `.json` are the report `cpu_qpu.py -v` writes for `hello.c`.

## QISA: `examples/qarm/`

### Oracle instructions

| File | Instruction | What it shows |
| --- | --- | --- |
| `tiny_search.c` | `QSEARCH` | the smallest search, small enough for a real QPU today |
| `codebreaker_search.c` | `QSEARCH` | one binary, two ways to break the Code Breaker code: classical on a CPU, Grover on the coprocessor |
| `partition.c` | `QMIN` | number partitioning (NP-hard) as ordinary C |
| `collision.c` | `QCOLLISION` | two 14-bit messages with the same 10-bit tag |
| `hidden.c` | `QSIMON`, `QBV` | the hidden XOR shift and the hidden parity string of ordinary C functions |
| `shor.c` | `QPERIOD` | Shor's factoring: the period of x → a^x mod N |
| `pi.c` | `QAMPEST` | estimating π by amplitude estimation, the quantum replacement for Monte Carlo |

### Without quantum calls

| File | Tool | What it shows |
| --- | --- | --- |
| `auto.c` | QArmAuto (`qarm-cc --auto`) | a search and a minimum written as plain loops |
| `estimate.c` | QArmAuto | a count and an average as plain loops, `QARM_ESTIMATE` |
| `tables.c` | QArmAuto | loops that read arrays directly, all four kinds |
| `legacy_search.c` | `tools/qarm_patch.py` | a program with no QISA in it, patched after it was built |

### Circuits

| File | Instruction | What it shows |
| --- | --- | --- |
| `ghz.c` | `QCIRC`, `QRAND`, `QCAPS` | GHZ, Toffoli's truth table, random bytes |
| `feedforward.c` | `QDCIRC` | teleportation and a three-qubit repetition code with corrections |
| `ghz_dynamic.c` | `QDCIRC` + `PARITY` | GHZ in constant depth |

### Variational and dynamics

| File | Instructions | What it shows |
| --- | --- | --- |
| `h2_vqe.c` | `QVLOAD`, `QEXPECTN`, `QEXPECT` | VQE for H₂ in one binary, 5 jobs on a QPU |
| `vqe_from_file.c` | the same | the Hamiltonian read from `h2_terms.txt` with `fopen` (QEMU, libqarm) |
| `molecule_vqe.c` | `QGRAD`, `QEXPECTN` | UCCSD for a molecule header from `qarm_molecule.py` (`h2.h`, `lih.h`), L-BFGS or SPSA |
| `maxcut_qaoa.c` | `QGRAD`, `QVSAMPLE` | QAOA for MaxCut on the Wagner graph |
| `spin_chain.c` | `QEXPECTN` | Trotter evolution on the 1.0 instructions |
| `quench.c` | `QEVOLVE` | the same quench with a proven error bound |
| `decoherence.c` | `QLINDBLAD` | the quench with dephasing |

### QISA v1

| File | What it shows |
| --- | --- |
| `bell.qasm`, `phase.qasm` | OpenQASM 2 compiled to v1 packets (`qarm.py compile`) |
| `mixed.s` | ARM arithmetic and v1 gates in one function |

## Running one example everywhere

```
$ qarm-cc examples/qarm/ghz.c -o ghz
$ qarm-run --cpu ./ghz                     # a plain CPU
$ qarm-run ./ghz                           # the coprocessor, exact
$ qarm-run -b simulator ./ghz              # shots sampled
$ python3 qarm_exec.py --backend preview ghz   # IBM Fez's noise model (AArch64 build)
$ qarm-cc --x86-64 examples/qarm/ghz.c -o ghz_x86 && qarm-run ./ghz_x86
```
