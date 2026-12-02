# The device compiler

IBM's service runs only ISA circuits: the device's own gates, on connected qubits. QDMI devices have their own gate
sets and couplings. libqarm therefore has its own compiler, in C (`qarm_target.c`, `qarm_resynth.c`), so that a
native program needs no Qiskit to reach a device.

## The steps

1. **Read the device.** The coupling graph, and the errors of each coupler and each qubit's readout. Couplers and
   qubits with an error of 0.5 or more are left out.
2. **Place** the circuit's qubits so that qubits which interact are neighbours. Two kinds of placement are tried,
   and the one with the fewest two-qubit gates after routing wins (then the lowest sum of CZ and readout errors):
   - **On a chain** of n connected qubits with the lowest errors: every order for up to 6 qubits, else orders grown
     from the circuit's interactions.
   - **Anywhere on the lattice:** grown from the 16 best qubits (each next qubit on the free qubit nearest its
     partners), each refined by routing forwards and back three times (SABRE's placement: where the reversed
     circuit ends suits the circuit's start).
   - The best is then improved by exchanging two qubits or moving one to a free neighbour.

   The placement is kept for the next circuit with the same two-qubit gates (a batch's circuits differ only in
   one-qubit gates). A circuit without two-qubit gates stays on the chain.
3. **Route.** When a two-qubit gate's qubits are not neighbours, SWAPs move qubits along couplers, choosing each
   step by the cost of the next 12 two-qubit gates. A step into a qubit no circuit qubit is on (still |0⟩) is a
   move: two CX instead of three.
4. **Cancel** pairs of equal two-qubit gates with nothing between them on their qubits.
5. **Resynthesize two-qubit blocks** (`qarm_resynth.c`). Each run of gates on one pair of qubits is rewritten with
   the fewest CZ its 4×4 unitary needs. The count, 0 to 3, comes from the invariants of Shende, Bullock and Markov
   (2004). One-qubit rotations between that many CZ are fitted to the unitary (Levenberg–Marquardt with exact
   derivatives), and the run is replaced only when the fit matches it to 1e-9. A SWAP next to a gate on the same
   pair costs at most 3 CZ together. Placements are scored after this step.
6. **Native gates.** CX becomes H CZ H (or stays CX on a CX device); the one-qubit gates between two-qubit gates are
   fused into `rz sx rz sx rz` (or the device's rz with ry or rx).
7. **Dynamic circuits.** Routing SWAPs are placed before an `if`, so they run in every shot. Measurements, resets,
   conditions and parities become OpenQASM 3.

## Results

CZ gates on the IBM mock of Fez (`tests/test_libqarm.py`), against Qiskit's transpiler (`transpile`, seed 1) on
the same device:

| Circuit | CX/CZ in the circuit | Line, qubits in order (first version) | Line, placed | Lattice | + blocks resynthesized (now) | Qiskit, level 1 | Qiskit, level 3 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `ghz_dynamic.c`, 5 qubits (9 with ancillas) | 8 | 95 | 8 | 8 | 8 | 8 | 8 |
| `feedforward.c`, repetition code | 4 | 28 | 4 | 4 | 4 | 4 | 4 |
| Toffoli (`ghz.c`) | 6 | 15 | 9 | 9 | 7 | 9 | 7 |
| random U then U⁻¹, 7 qubits, any pairs | 44 | 215 | 114 | 100 | 86 | 102 | 82 |
| `maxcut_qaoa.c`, Wagner graph, 3 layers | 72 | 297 | 199 | 186 | 180 | 138–210 | 171 |
| `spin_chain.c`, 4 Trotter steps | 106 | 106 | 106 | 106 | 98 | 106 | 98 |

libqarm matches Qiskit's level 3 on four of the six circuits and is within 6% on the other two; level 3 also
optimizes across more than two qubits and tries more routings. Resynthesis takes about 0.1 ms per circuit of this
size.

## Not yet

- Multi-controlled gates and Toffoli decomposition for oracles: the oracle instructions reach IBM through
  `qarm_exec.py --qpu` (Qiskit), not through libqarm.
- Optimization across more than two qubits.
