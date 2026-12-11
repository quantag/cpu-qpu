# Oracles for quantum programs: `--qcpu-export` and `qcpu_search()`

A `__qcpu__` function built in `qoracle` mode is a clean reversible circuit of the C function alone. That is
exactly what a quantum algorithm needs as an *oracle*: a classical function applied to all inputs at once in
superposition. There are two ways to use it.

## Exporting circuits: `--qcpu-export`

`--qcpu-export DIR` writes each qoracle circuit for other quantum toolkits:

| File | For | Contents |
| --- | --- | --- |
| `f.qasm` | Qiskit (`qiskit.qasm3.load`), other OpenQASM 3 tools | the compute oracle \|x⟩\|y⟩\|0⟩ → \|x⟩\|y ⊕ f(x)⟩\|0⟩ |
| `f_phase.qasm` | Grover's search | for a one-bit result, the phase oracle \|x⟩\|0⟩ → (−1)^f(x) \|x⟩\|0⟩ |
| `f_cudaq.py` | CUDA-Q (Python) | the same circuits as `@cudaq.kernel` functions `f_oracle(q)` and `f_phase(q)` |
| `f.cudaq.h` | CUDA-Q (C++) | the same as `__qpu__` functions, for `nvq++` |
| `f.json` | any | which qubits hold each argument, the result and the work; gate counts |

Every file holds the circuit embedded in the program, checked against the function's machine code. The work
qubits start and end in 0, so the oracle can be used coherently. With CMake:
`add_qcpu_executable(... QCPU_MODE qoracle QCPU_EXPORT oracle)`.

```c
__qcpu__ int QCPU_RESULT_BITS(1) is_five(unsigned QCPU_BITS(4) x) { return x == 5; }
```

```bash
python3 qcpucc.py --qcpu-mode qoracle --qcpu-export oracle is_five.c -o is_five
```

```python
import cudaq
from is_five_cudaq import is_five_phase      # written by qcpucc --qcpu-export

@cudaq.kernel
def grover(iterations: int):
    q = cudaq.qvector(18)                     # 4 for x, 14 work qubits (IS_FIVE_PHASE_QUBITS)
    for b in range(4): h(q[b])
    for _ in range(iterations):
        is_five_phase(q)                      # the C function as the oracle
        for b in range(4): h(q[b]); x(q[b])   # diffusion
        z.ctrl(q[0], q[1], q[2], q[3])
        for b in range(4): x(q[b]); h(q[b])
    for b in range(4): mz(q[b])

cudaq.sample(grover, 3)    # about 96% of the shots: '1010' (q[0] first), x = 5
```

Run it from a `.py` file or Jupyter: `@cudaq.kernel` reads the kernel's source.

**The Code Breaker solver from the exported file.** `examples/codebreaker/grover_solver.py
oracle/consistent_phase.qasm` reads the 1,044-qubit phase oracle and finds the secret with probability 0.9999 in
12 oracle calls. 1,044 qubits is far beyond a state-vector simulator, but Grover puts only the 8 qubits of the
secret in superposition, so the script runs it exactly on 256 amplitudes.

**What is checked** (`tests/test_qcpu_export.py`, in CI):

- the exported compute oracles give the C function's result for every input;
- Qiskit loads every file;
- in CUDA-Q 0.17 the exported Python kernels run, are right for every input, and Grover with the phase oracle
  finds the marked value;
- the C++ header type-checks against CUDA-Q's own `cudaq.h` (running it needs `nvq++`, not part of the pip
  package, and has not been tried);
- the Code Breaker solver finds BYRG.

## Quantum search from C: `qcpu_search()`

A C program can run Grover's search itself. `qcpu_search(f, bits, &x)` looks for an x with f(x) = 1, where `f` is a
`__qcpu__` predicate with one argument of `QCPU_BITS(bits)` and `QCPU_RESULT_BITS(1)`. Built with
`--qcpu-mode qoracle`, it is Grover's search with f's phase oracle in the simulator built into the program. Any
answer is checked with an ordinary call of `f` before it is returned.

```c
/* examples/codebreaker/solver.c: does a secret fit the answers of the game so far? */
__qcpu__ int QCPU_RESULT_BITS(1) consistent(int QCPU_BITS(8) secret)
{
    return answer(RRGG, secret) == 1 * 8 + 1 && answer(RGBY, secret) == 0 * 8 + 4 && answer(YRGB, secret) == 0 * 8 + 4;
}

int main(void)
{
    int secret;
    if (qcpu_search(consistent, 8, &secret))
        printf("the secret code: ...", ...);
}
```

```
$ python3 qcpucc.py --qcpu-mode qoracle examples/codebreaker/solver.c -o solver
qcpucc:   consistent: qoracle circuit, 1045 qubits (8 in, 1 out), 4255 gates (1074 Toffoli); checked on all 256 inputs
qcpucc:   consistent: phase oracle for qcpu_search(), 1044 qubits, 4255 gates
$ ./solver
the game so far: RRGG black 1 white 1, RGBY black 0 white 4, YRGB black 0 white 4
the secret code: BYRG
[Grover's search: 6 oracle call(s) in 9 round(s) over 256 inputs; consistent(78) = 1 checked]
```

| Build or setting | How `qcpu_search` searches | Calls of `consistent` for this game |
| --- | --- | --- |
| `--qcpu-mode qoracle` | Grover's search with the phase oracle | 23.9 on average (40 runs: oracle calls plus checks), at most 61 |
| `QCPU_MODE=native`, `--qcpu-mode qcpu`, or a plain C compiler | a classical search, every code in turn | 79 here; 128.5 on average for one code in 256 |

- **Unknown number of solutions.** This is the randomized form of Grover's search (Boyer, Brassard, Høyer and
  Tapp, 1998): rounds with a random, growing number of iterations, each ending in a checked measurement.
- **Several solutions:** any one is returned. **None:** `qcpu_search` returns 0 after about 4.5·√N oracle calls.
- **Repeatable runs:** `QCPU_SEED=n`.
- **Report:** `qcpu_last_call(&info)` gives `info.mode` (`"grover"` or `"classical"`), the oracle calls in
  `info.cycles`, and a message.

**How the simulation works.** Between oracle calls only the 8 qubits of the argument are in superposition, so the
state is 256 amplitudes, updated exactly. To get the oracle's effect, the simulator runs its 4,255 gates on each
of the 256 basis inputs once, which a simulator cannot avoid; a quantum computer would apply them to all inputs
at once. Up to 24 bits.

`tests/test_qcpu_search.py` covers it.
