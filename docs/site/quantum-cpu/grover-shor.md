# Grover and Shor with compiled C

The quantum CPU can run a C function with its input in superposition. Run forwards, then backwards, it is a
clean oracle: the classical part of a quantum algorithm comes straight from compiled code.

## Grover's search: `grover.py`

The predicate is ordinary C, `int f(int x)` returning 0 or 1, run as machine code on the quantum CPU:

```c
/* examples/grover_divisor.c */
int divides91(int x)
{
    return x > 1 && 91 % x == 0;
}
```

```bash
python3 grover.py examples/grover_divisor.c --entry divides91 --bits 4 --iterations 0,1,2,3
```

```
predicate divides91: 10 instructions, solutions over 0..15: [7, 13] (M = 2 of N = 16); cycles per input 5..9, common bound T = 9
machine: W = 8, 9 instruction classes, 16 program slots, 9 cycles: 1792 qubits, 81000 gates (47052 Toffoli) per run of U
basis check: the quantum machine computes f(x) correctly for all 16 inputs
simulator: exact sparse state vector; optimal number of iterations for M/N = 2/16: 2
k = 0: P(solution) exact 0.1250, theory 0.1250; measured 142/1000 = 0.142 [95% CI 0.122..0.165]; workspace restored with probability 1.0000
k = 1: P(solution) exact 0.7812, theory 0.7813; measured 796/1000 = 0.796 [95% CI 0.770..0.820]; workspace restored with probability 1.0000
k = 2: P(solution) exact 0.9453, theory 0.9453; measured 950/1000 = 0.950 [95% CI 0.935..0.962]; workspace restored with probability 1.0000
k = 3: P(solution) exact 0.3301, theory 0.3301; measured 344/1000 = 0.344 [95% CI 0.315..0.374]; workspace restored with probability 1.0000
PASS: amplitudes amplified as Grover's algorithm predicts, workspace restored in every shot
```

`x` is the low `--bits` bits of X0, put into superposition with Hadamard gates. One iteration is:

1. **U**: run the machine for T cycles. X0 becomes f(x); the history stays in per-cycle registers.
2. **Z** on bit 0 of X0: phase −1 where f(x) = 1.
3. **U⁻¹**: run the machine backwards. X0 is x again; every work register and the history are back to 0.
4. **Diffusion** on the input qubits.

Different inputs take different paths through the code (5 to 9 cycles here); T is the largest cycle count over
the whole domain, so every branch halts.

**Checks before the quantum run.** Every input runs on the CPU (it must halt, return 0 or 1, and stay inside the
W-bit model) and on the quantum machine gate by gate. `--no-uncompute` drops step 3: the input then stays
entangled with the result and the history, and the success probability falls from 95% to 5%.

| Option | Meaning |
| --- | --- |
| `--entry ENTRY` | the predicate (required) |
| `--bits N` | search over x = 0 .. 2^N − 1 (default 4) |
| `--iterations` | a count, a list such as `0,1,2`, or `auto` (optimal) |
| `--shots`, `--seed` | sampling |
| `--backend exact\|aer` | exact sparse state vector (default), or Qiskit Aer MPS (slow; tiny examples only) |
| `--no-uncompute` | omit U⁻¹ |
| `--cc`, `-O`, `--config`, `--json FILE` | compiler, level, configuration, a JSON result file |

**The simulator.** The machine is a permutation circuit, so with k input qubits in superposition the state has at
most 2^k nonzero amplitudes, however many qubits the machine has. `qcpu/sparsesim.py` stores exactly those.
It is an exact simulation including the interference, and runs in about a second. `tests/test_grover.py` checks
it against Qiskit's dense state vector on random circuits, and against Aer on the interpreter.

More: `examples/grover_square.c` (x² ≡ 9 mod 16: 4 solutions of 16, found with certainty in one iteration), and
`--bits 6` with `divides91` (2 of 64, P = 0.999 after 4 iterations). `examples/grover_tiny.c` is small enough for
Aer.

## Shor's algorithm: `shor.py`

The classical core of Shor's algorithm, `a^x mod N`, is an ordinary C function, run with the exponent in
superposition:

```c
/* examples/shor_modexp.c */
unsigned modexp(unsigned a, unsigned x, unsigned n)
{
    unsigned r = 1;
    while (x) {
        if (x & 1)
            r = r * a % n;
        a = a * a % n;
        x >>= 1;
    }
    return r;
}
```

```bash
python3 shor.py --N 15 --a 7
```

```
modexp: 18 instructions; a = 7, N = 15; exponent register: t = 8 qubits (x = 0..255)
CPU check: a^x mod N correct for all 256 exponents, 4..101 machine cycles, all inside the 9-bit model
machine: W = 9, 12 instruction classes, 32 program slots, 101 cycles: 6588 qubits, 2445210 gates (1145340 Toffoli) per run of U
circuit: H on x, U, copy, U^-1, inverse QFT: 6592 qubits, 4890480 gates
after U: X0 = a^x mod N in all 256 branches, every branch halted, no trap
after U^-1: exponent register restored: True; all 6580 work and history qubits back in their initial state: True
measurement of x, exact probabilities (textbook value in brackets):
    y =     0  P = 0.2500 (0.2500)  y/2^t = 0.0000  no order found
    y =    64  P = 0.2500 (0.2500)  y/2^t = 0.2500  r = 4 -> 15 = 3 x 5
    y =   128  P = 0.2500 (0.2500)  y/2^t = 0.5000  r = 4 -> 15 = 3 x 5
    y =   192  P = 0.2500 (0.2500)  y/2^t = 0.7500  r = 4 -> 15 = 3 x 5
largest difference from the textbook distribution: 6.1e-16
RESULT: 15 = 3 x 5   (order of 7 modulo 15: r = 4)
```

One run is:

1. **H** on the exponent qubits: all 2^t exponents at once.
2. **U**: the machine runs `modexp`. The loop runs once per bit of x, so the branches take different numbers of
   cycles (4 to 101 here); the machine runs for the largest.
3. **Copy** the result into a fresh register (CNOT gates).
4. **U⁻¹**: the machine runs backwards; the exponent and every work and history qubit are restored.
5. **Inverse QFT** on the exponent qubits, then measure.
6. **Classical:** continued fractions turn y into the order r; gcd(a^(r/2) ± 1, N) gives the factors.

| N | a | exponent qubits | cycles | qubits | gates | P(factors) per shot | for a random y |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 15 = 3 × 5 | 7 | 8 | 4–101 | 6,592 | 4.9 million | 0.750 | 0.059 |
| 21 = 3 × 7 | 2 | 9 | 4–113 | 7,496 | 6.0 million | 0.623 | 0.045 |
| 33 = 3 × 11 | 5 | 11 | 4–137 | 9,480 | 8.6 million | 0.679 | 0.018 |
| 35 = 5 × 7 | 2 | 11 | 4–137 | 9,480 | 8.6 million | 0.706 | 0.011 |

Without `--a` the tool tries bases 2, 3, 4, ... as Shor's algorithm does: for N = 33, bases 2 and 4 find the order
but no factor, and base 5 gives 3 × 11. `--cc gcc` and `-O 2` work; `-O0` does not, because it keeps locals in
memory.

| Option | Meaning |
| --- | --- |
| `binary` | a C file or object with `unsigned modexp(unsigned a, unsigned x, unsigned n)` (default: `examples/shor_modexp.c`) |
| `--N`, `--a` | the number (odd, composite, not a prime power) and the base |
| `--bits` | exponent qubits t (default: the smallest t with 2^t ≥ N²) |
| `--shots`, `--seed` | sampling |
| `--no-uncompute` | omit U⁻¹: the outcome becomes uniform, and the success rate drops to the last column above |
| `--full-state` | apply the inverse QFT to the whole state (slow; a cross-check) |
| `--entry`, `--cc`, `-O`, `--config`, `--json` | as for `grover.py` |

**Checked on every run:** the CPU runs `modexp` for every exponent (correct, halts, inside the W-bit model);
after U every branch holds the right value and has halted; after U⁻¹ every work qubit is back in its initial
state; the exact outcome distribution equals the textbook distribution of order finding, computed independently
with a classical FFT (`tests/test_shor.py`).

## What this shows, and what it does not

- The oracle is the general square-and-multiply routine, compiled by an ordinary C compiler. Nothing in it uses
  the order or the factors; the same binary serves every a and N that fit the register width.
- The numbers are tiny and everything is simulated exactly (`qcpu/sparsesim.py`); the circuits are far too large
  for Qiskit Aer.
- It is not an efficient way to factor. A hand-built modular exponentiation for N = 15 needs about a dozen qubits;
  the interpreter needs 6,592, almost all of them history. The speedup belongs to Shor's algorithm. What the
  machine adds is that the classical part comes straight from compiled code.
- For circuits thousands of times smaller, build the function as its own circuit with qoracle:
  [`__qcpu__` in qoracle mode](qcpucc.md#two-modes-qcpu-or-qoracle), and Q-ARM's `QPERIOD`
  ([Oracle instructions](../qarm/oracles.md#qperiod-qsimon-and-qbv)).
