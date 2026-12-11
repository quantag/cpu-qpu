# Dynamic circuits: `QDCIRC` and `PARITY`

A dynamic circuit measures qubits in the middle of the circuit and acts on the outcomes within the same shot:
teleportation, error correction, constant-depth state preparation. `QDCIRC` (ISA 1.3) takes a table like
[`QCIRC`](circuits.md)'s, with classical bits, measurements, resets and conditions. `PARITY` (ISA 1.4) adds the
XOR of classical bits inside the shot.

## The table

```c
enum { QARM_G_MEASURE = 17, QARM_G_RESET = 18, QARM_G_PARITY = 19 };
#define QARM_IF(lo, n, v) ...        /* condition: classical bits lo .. lo+n-1 equal v */
#define QARM_IF_BIT(b, v) QARM_IF(b, 1, v)
typedef struct { uint32_t qubits, gates, clbits, flags; const qarm_gate *g; } qarm_dcircuit;   /* 24 bytes */
```

A shot starts in |0…0⟩ with every classical bit 0 and runs the gates in order:

- `QCIRC`'s kinds act as in `QCIRC`.
- **`MEASURE`** measures qubit `q0` in the Z basis and writes the outcome into classical bit `q1`. The qubit keeps
  the state it collapsed to. A later `MEASURE` into the same bit overwrites it.
- **`RESET`** puts qubit `q0` into |0⟩, without writing any classical bit.
- **A condition** is the gate's `reserved` field. 0 means always. `QARM_IF(lo, n, v)`: the gate runs only when
  classical bits lo … lo+n−1, read as an n-bit number with bit lo lowest, equal v. 1 ≤ n ≤ 8. Any kind can be
  conditioned, `MEASURE` and `RESET` included.
- **Nothing is measured at the end.** The outcome of a shot is its classical register: bit k is classical bit k.

## Example: teleportation

```c
qarm_gate g[] = {
    {QARM_G_RY, 0, 0, 0, 0, theta},                             /* teleport qubit 0's state to qubit 2 */
    {QARM_G_H, 1}, {QARM_G_CX, 1, 2}, {QARM_G_CX, 0, 1}, {QARM_G_H, 0},
    {QARM_G_MEASURE, 0, 0}, {QARM_G_MEASURE, 1, 1},             /* qubit -> classical bit */
    {QARM_G_X, 2, 0, 0, QARM_IF_BIT(1, 1)},                     /* if c1 == 1 */
    {QARM_G_Z, 2, 0, 0, QARM_IF_BIT(0, 1)},                     /* if c0 == 1 */
};
qarm_dcircuit c = {3, 9, 2, 0, g};                              /* qubits, gates, classical bits, flags */
uint64_t registers[1000];
int where = qarm_drun(&c, 1000, registers);                     /* 1 coprocessor, 0 simulated here, -1 refused */
```

A repetition code's correction for syndrome 11 is `QARM_IF(0, 2, 3)`. `examples/qarm/feedforward.c` teleports a
state and runs a three-qubit repetition code with syndrome measurements and corrections.

## Parity inside the shot

A condition compares a contiguous slice of classical bits with a value. Parity is not a slice: correcting on the
XOR of 3 bits takes 4 conditioned gates, of 8 bits 128, and bits that are not within 8 of each other cannot be
combined at all. `PARITY` writes the XOR of up to 53 classical bits into one classical bit, and a one-bit
condition reads it:

```c
qarm_gate p = QARM_PARITY(6, 0, 0x7, 0);                        /* c6 = c0 ^ c1 ^ c2 */
qarm_gate x = {QARM_G_X, 3, 0, 0, QARM_IF_BIT(6, 1), 0};        /* if c6 == 1: X on qubit 3 */
```

`QARM_PARITY(dst, shift, mask, cond)`:

- the source bits are `mask << shift`;
- the mask is stored in the gate's `angle` as a whole number from 1 to 2⁵³ − 1, so the table stays a constant
  initializer;
- all source bits are read before `dst` is written, so `dst` may be one of them;
- a program checks `QARM_F_PARITY` in `qarm_features()` first, because a 1.3 runtime refuses the gate kind.

`examples/qarm/ghz_dynamic.c` prepares a GHZ state in constant depth: the ancillas between neighbouring data
qubits are measured at once, and data qubit j is flipped when the parity of the first j outcomes is 1. On 5 qubits
that is 4 `PARITY` gates and 4 conditioned X, against 15 conditioned X with slices. Both give all 0 or all 1 in
every shot; on the Fez noise model it is 92% of the shots either way.

## Refused tables

A runtime refuses (`W0 = 2`, `qarm_drun` returns −1):

- `qubits` or `clbits` of 0 or above 64, `flags` ≠ 0, a null table with gates;
- a kind outside 1 … 19 (1 … 18 without `QARM_F_PARITY`), or qubits out of range or not distinct;
- a `MEASURE` whose classical bit is out of range;
- a condition with lo + n > `clbits`, or v ≥ 2ⁿ;
- a `PARITY` whose mask is not a whole number from 1 to 2⁵³ − 1, whose bits are out of range, or whose `q2` ≠ 0.

## Where it runs

| Runtime or backend | How |
| --- | --- |
| a plain CPU (`qarm.h`), `qarm_exec.py`, libqarm `exact` and `simulator` | each shot is a trajectory: the state vector collapses at each measurement and reset; the gates before the first measurement run once |
| IBM (libqarm) | an OpenQASM 3 dynamic circuit: `c[k] = measure $p;`, `reset $p;`, nested `if (c[k] == true) { … }`; a parity is `c[6] = c[0] ^ c[1] ^ c[2];`. Routing SWAPs are placed before an `if`, so they run in every shot |
| IBM (`qarm_exec.py --qpu`) | the same circuit in Qiskit (`if_test`, `store` of a bit XOR) |
| QDMI | OpenQASM 3, as for IBM; refused with the reason on an OpenQASM-2-only device |
| CUDA-Q | refused, so the program simulates the table itself |

**On a device, feed-forward must be real.** Measurements, resets, conditions and parities must happen within the
shot, while the qubits are coherent. A runtime that cannot do that refuses; it never substitutes post-selection or
a deferred measurement, which change what the circuit does when it reuses a qubit. Whether a given device runs a
parity within the shot is the device's to say.

`qarm_sv.h` has the reference implementation: `qarm_sv_dcheck` (the refusals), `qarm_sv_dynamic` (the shots as
trajectories), `qarm_sv_dwork` (a cost estimate) and `qarm_sv_parity_mask`.
