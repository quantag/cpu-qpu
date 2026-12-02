# Circuits, random bytes and capabilities

The oracle and variational instructions take a C function or a Hamiltonian. `QCIRC` is the escape hatch for
everything else: any circuit, given as data. It is still not OpenQASM: the circuit is a C table in the program's
memory, and the runtime reads it from there.

## `QCIRC`: any circuit as a table

```c
typedef struct { uint8_t kind, q0, q1, q2; uint32_t reserved; double angle; } qarm_gate;   /* 16 bytes */
typedef struct { uint32_t qubits, gates; const qarm_gate *g; } qarm_circuit;                /* 16 bytes */

static const qarm_gate g[] = {{QARM_G_H, 0}, {QARM_G_CX, 0, 1}, {QARM_G_CX, 1, 2}};
static const qarm_circuit ghz = {3, 3, g};
uint64_t samples[1000];
int where = qarm_run(&ghz, 1000, samples);     /* samples[s] bit q = qubit q, every qubit measured at the end */
```

| Kind | Gate | Qubits |
| --- | --- | --- |
| `QARM_G_X`, `Y`, `Z`, `H`, `S`, `SDG`, `T`, `TDG`, `SX` | one-qubit gates | `q0` |
| `QARM_G_RX`, `RY`, `RZ` | exp(−i·angle·σ/2) | `q0`, `angle` |
| `QARM_G_CX`, `QARM_G_CZ` | controlled X and Z | control `q0`, target `q1` |
| `QARM_G_SWAP` | swap | `q0`, `q1` |
| `QARM_G_CCX` | Toffoli | controls `q0`, `q1`, target `q2` |

- The circuit starts in |0…0⟩, and every qubit is measured in the Z basis at the end. Global phases are not
  observable.
- **Refused** (`W0 = 2`, `qarm_run` returns −1): an unknown kind, a qubit outside the register, or a multi-qubit
  gate that uses one qubit twice. Up to 64 qubits in the ISA.
- **Return value of `qarm_run`:** 1 when the coprocessor ran it, 0 when the plain CPU simulated it (with
  `qarm_sv.h`'s state vector, up to `QARM_VQE_MAX_QUBITS` qubits), −1 refused.

Where it runs:

- **libqarm** (and so the QEMU plugin) lowers each gate to X, H, RY, RZ, CX and CZ (`qarm_sv_lower`; CCX is the
  15-gate Clifford+T circuit). It samples the state vector, or sends the circuit to IBM or a QDMI device as one
  job, placed and routed on the device ([The device compiler](../runtimes/transpiler.md)).
- **`qarm_exec.py`** simulates with NumPy, or with `--qpu` sends the circuit to the configured backend through
  Qiskit; `--backend cudaq` samples it with CUDA-Q.

For mid-circuit measurements, resets and feed-forward, use [`QDCIRC`](dynamic-circuits.md).

## `QRAND`: random bytes

`qarm_rand(buf, n)` fills a buffer with bytes from 8 qubits in H, one shot per byte.

- It returns 1 only when the bytes are measurements on quantum hardware (`W0 = 1`).
- A simulator's measurements are pseudo-random, and the function says so by returning 0 (`W0 = 3`, or the
  classical path).

## `QCAPS`: what the coprocessor is

`qarm_caps(&caps)` fills a `qarm_capabilities`:

```c
typedef struct { uint32_t version, features, qubits, flags; char backend[48]; } qarm_capabilities;   /* 64 bytes */
```

| Field | Contents |
| --- | --- |
| `version` | 1 for the ISA 1.x |
| `features` | the feature bits, equal to `qarm_features()` (`QAVAIL`'s W1) |
| `qubits` | the backend's qubits; for a simulator, the largest register it accepts |
| `flags` | `QARM_CAPS_HARDWARE` (1): results come from a physical device. `QARM_CAPS_MEASURED` (2): values are estimated from samples. `QARM_CAPS_ASYNC` (4): jobs are queued |
| `backend` | a name, for display |

`qarm_available()` says whether a runtime is there at all, and `qarm_features()` returns its feature bits
(`QARM_F_SEARCH`, `QARM_F_VQE`, `QARM_F_CIRC`, ...; full list in [the ISA](../reference/isa.md#feature-bits)).

## Example: `examples/qarm/ghz.c`

It prepares a 5-qubit GHZ state and a Toffoli truth table, and draws 16 random bytes. Each runtime runs it
differently:

```
$ python3 qarm_exec.py -q ghz                          # the exact simulator
device: qarm_exec.py: exact simulator, 20 qubits, flags 0
GHZ(5): 00000 983, 11111 1017, other 0 of 2000 shots (on the coprocessor)
Toffoli: 00->0 100% 10->0 100% 01->0 100% 11->1 100%
$ python3 qarm_exec.py --backend preview -q ghz        # the noise model of IBM Fez
GHZ(5): 00000 953, 11111 927, other 120 of 2000 shots (on the coprocessor)
Toffoli: 00->0 96% 10->0 98% 01->0 94% 11->1 94%
```

On a plain CPU it prints the same distributions, simulated by `qarm.h`, and says so.
