# QISA 1.5 reference

The compact reference of QISA, the QNative instruction set, version 1.5 (2026-12-12). The normative text is
`docs/qarm_isa.md`; the constants and layouts are `include/qarm_isa.h` (C99, self-contained). The specification is
Apache-2.0.

## Roles

| Role | What it is | In this repository |
| --- | --- | --- |
| program | an AArch64 or x86-64 executable or library that contains QISA packets | `examples/qarm/*.c` |
| library | the code that emits packets and implements each instruction's classical path and checks | `include/qarm.h` |
| runtime | anything that executes packets | `qarm_exec.py`, `runtime/qemu`, `runtime/minimal` |
| backend | where a runtime sends quantum work | libqarm: exact, simulator, IBM, QDMI |

## The packet

Eight 32-bit little-endian words inside executable code:

| Word | AArch64 | x86-64 | Meaning |
| --- | --- | --- | --- |
| 0 | `0x14000008` (`B .+32`), 4-byte aligned | bytes `eb 1e 00 00` (`JMP .+32`), no alignment | jump over the packet |
| 1 | `0x4d524151` | the same | the magic, "QARM" |
| 2 | `V << 24 \| OP << 16` | the same | V = 2 (packet format), OP = opcode; bits 15..0 are 0 |
| 3–7 | 0 | the same | reserved |

- A runtime recognizes a packet only where word 0 executes and words 1 and 2 match. Packets with V ≠ 2 (format 1 is
  [QISA v1](../qarm/v1.md)) are left unexecuted.
- After a packet, execution continues after word 7, exactly as on a plain CPU.

## Registers

| ISA | AArch64 | x86-64 |
| --- | --- | --- |
| X0 (W0) | x0 | RAX (EAX) |
| X1, X2 | x1, x2 | RDI, RSI |
| X3 (W3), X4 (W4) | x3, x4 | RDX (EDX), RCX (ECX) |
| X5 | x5 | R8 |
| D0, D1 | low 64 bits of v0, v1 (z0, z1 with SVE) | low 64 bits of XMM0, XMM1 |

Data is little-endian, LP64. Memory operands are virtual addresses in the program.

## Status: `W0`

The library sets `X0 = 0` before every packet.

| W0 | Meaning | The library |
| --- | --- | --- |
| 0 | not executed: no runtime, an unassigned opcode, or a runtime that declines | takes the classical path |
| 1 | executed; the outputs are valid | runs the instruction's check, then returns the answer |
| 2 | the defined negative result ("none found") or a refusal | returns the negative result or reports the refusal |
| 3 | `QRAND` only: bytes from a simulator | returns the bytes, marked pseudo-random |

**A runtime must not** change any register but `X0` and the listed outputs, write memory outside the output buffers,
or change the flags, `SP` or the control flow. An unknown opcode leaves `W0 = 0`, so a program always runs on an
older runtime.

## Feature bits

`QAVAIL` returns them in `W1` (`qarm_features()`); `QCAPS` repeats them.

| Bit | Value | Instructions |
| --- | --- | --- |
| `QARM_F_SEARCH` | 1 | `QSEARCH` |
| `QARM_F_VQE` | 2 | `QVLOAD`, `QEXPECT`, `QEXPECTN`, `QGRAD`, `QSESSION`, `QVFREE` |
| `QARM_F_MIN` | 4 | `QMIN` |
| `QARM_F_COUNT` | 8 | `QCOUNT` |
| `QARM_F_PERIOD` | 16 | `QPERIOD` |
| `QARM_F_SIMON` | 32 | `QSIMON` |
| `QARM_F_BV` | 64 | `QBV` |
| `QARM_F_AMPEST` | 128 | `QAMPEST` |
| `QARM_F_CIRC` | 256 | `QCIRC` |
| `QARM_F_RAND` | 512 | `QRAND` |
| `QARM_F_CAPS` | 1024 | `QCAPS` |
| `QARM_F_VSAMPLE` | 2048 | `QVSAMPLE` |
| `QARM_F_ASYNC` | 4096 | `QSUBMIT`, `QPOLL`, `QWAIT` |
| `QARM_F_COLLISION` | 8192 | `QCOLLISION` |
| `QARM_F_EVOLVE` | 16384 | `QEVOLVE` (1.1) |
| `QARM_F_LINDBLAD` | 32768 | `QLINDBLAD` (1.2) |
| `QARM_F_DCIRC` | 65536 | `QDCIRC` (1.3) |
| `QARM_F_PARITY` | 131072 | `PARITY` in a `QDCIRC` table (1.4) |
| `QARM_F_TABLE` | 262144 | `ORACLE` and `PHASE` gates in `QCIRC` and `QDCIRC` tables (1.5) |

Bits 19–31 are reserved. A runtime that returns `W0 = 1` with `W1 = 0` predates feature bits and is treated as
`QARM_F_SEARCH` only.

## Instructions

| Opcode | Name | In | Out | Page |
| --- | --- | --- | --- | --- |
| 0x10 | `QAVAIL` | — | `W0 = 1`, `W1` = feature bits | [Circuits](../qarm/circuits.md#qcaps-what-the-coprocessor-is) |
| 0x11 | `QSEARCH` | `X1` = f, `W2` = bits | `W3` = x with f(x) = 1; `W0 = 2`: none found | [Oracles](../qarm/oracles.md) |
| 0x12 | `QSUBMIT` | `X1` = `qarm_request *` | `W0 = 1` taken; 2 refused | [Async](../qarm/async.md) |
| 0x13 | `QPOLL` | `X1` = request | `W1` = state (1 done) | [Async](../qarm/async.md) |
| 0x14 | `QWAIT` | `X1` = request | `W0 = 1` once done | [Async](../qarm/async.md) |
| 0x15 | `QMIN` | `X1` = cost, `W2` = bits | `W3` = x, `W4` = cost(x) | [Oracles](../qarm/oracles.md) |
| 0x16 | `QCOUNT` | `X1` = f, `W2` = bits | `X3` = M̃, `D0` = ε | [Oracles](../qarm/oracles.md) |
| 0x17 | `QAMPEST` | `X1` = f, `W2` = bits, `W3` = value bits k | `D0` = μ̃, `D1` = ε | [Oracles](../qarm/oracles.md) |
| 0x18 | `QPERIOD` | `X1` = f, `W2` = bits | `W3` = r; `W0 = 2`: none found | [Oracles](../qarm/oracles.md#qperiod-qsimon-and-qbv) |
| 0x19 | `QSIMON` | `X1` = f, `W2` = bits | `W3` = s ≠ 0; `W0 = 2`: none | [Oracles](../qarm/oracles.md#qperiod-qsimon-and-qbv) |
| 0x1A | `QBV` | `X1` = f, `W2` = bits | `W3` = s | [Oracles](../qarm/oracles.md#qperiod-qsimon-and-qbv) |
| 0x1B | `QCOLLISION` | `X1` = f, `W2` = bits | `W3` = x, `W4` = y; `W0 = 2`: none | [Oracles](../qarm/oracles.md) |
| 0x1C | `QRAND` | `X1` = buffer, `W2` = n | `W0 = 1` hardware, 3 simulator | [Circuits](../qarm/circuits.md) |
| 0x20 | `QVLOAD` | `X1` = Hamiltonian, `X2` = ansatz | `X3` = handle; `W0 = 2` refused | [VQE](../qarm/vqe.md) |
| 0x21 | `QEXPECT` | `X3` = handle, `X1` = θ, `W2` = shots | `D0` = E, `D1` = standard error | [VQE](../qarm/vqe.md) |
| 0x22 | `QEXPECTN` | `X3`, `X1` = k vectors, `W2` = k ≤ 4096, `X4` = out | the k energies | [VQE](../qarm/vqe.md) |
| 0x23 | `QGRAD` | `X3`, `X1` = θ, `X4` = out | `D0` = E, the gradient | [VQE](../qarm/vqe.md) |
| 0x24 | `QSESSION` | `W1` = 1 open, 0 close | `W0 = 1` (advisory) | [VQE](../qarm/vqe.md) |
| 0x25 | `QVSAMPLE` | `X3`, `X1` = θ, `W2` = shots, `X4` = out | outcomes in the Z basis | [VQE](../qarm/vqe.md) |
| 0x26 | `QVFREE` | `X3` = handle | `W0 = 1` | [VQE](../qarm/vqe.md) |
| 0x27 | `QEVOLVE` | `X1` = `qarm_evolution *`, `X2` = out | values, `D0` = ε, `D1` = σ, `W3` = method \| order << 8, `X4` = steps | [Evolution](../qarm/evolution.md) |
| 0x28 | `QLINDBLAD` | `X1` = `qarm_lindblad *`, `X2` = out | as `QEVOLVE` | [Evolution](../qarm/evolution.md#open-systems-qlindblad) |
| 0x29 | `QDCIRC` | `X1` = `qarm_dcircuit *`, `W2` = shots, `X3` = out | each shot's classical register | [Dynamic circuits](../qarm/dynamic-circuits.md) |
| 0x30 | `QCIRC` | `X1` = `qarm_circuit *`, `W2` = shots, `X3` = out | outcomes; `W0 = 2` refused | [Circuits](../qarm/circuits.md) |
| 0x31 | `QCAPS` | `X1` = `qarm_capabilities *` | the 64 bytes | [Circuits](../qarm/circuits.md#qcaps-what-the-coprocessor-is) |

Oracle instructions take 1 ≤ bits ≤ 31. Reserved: 0x2A–0x2F and 0x32–0x3F (future variational and circuit
instructions), 0x00–0x0F and 0x40–0xFF; vendors may experiment in 0xF0–0xFF.

## Guarantees and checks

| Instruction | Guaranteed by the runtime | Checked by the library (by calling the program's function) |
| --- | --- | --- |
| `QSEARCH` | f(x) = 1; `W0 = 2` after O(√N) oracle calls (BBHT) | f(x) = 1 |
| `QMIN` | x is a least-cost argument with probability ≥ 1/2 per run (Dürr–Høyer) | cost(x) = W4 |
| `QCOUNT` | \|M̃ − M\| ≤ ε with probability ≥ 8/π² | — |
| `QAMPEST` | \|μ̃ − μ\| ≤ ε with probability ≥ 8/π² | — |
| `QPERIOD` | r > 0 is the least period | f(i) = f(i + r), i = 0…3 |
| `QSIMON` | f(x) = f(x ⊕ s) for every x | f(i) = f(i ⊕ s), i = 0…3 |
| `QBV` | f(x) = s·x ⊕ c if f has that form | four probe inputs |
| `QCOLLISION` | x ≠ y, f(x) = f(y); O(N^1/3) calls for a two-to-one f | x ≠ y, f(x) = f(y) |
| `QEVOLVE`, `QLINDBLAD` | \|v − exact\| ≤ ε, a proven bound; with `steps = 0`, ε ≤ `eps` or refused | — |
| `QDCIRC` | feed-forward within the shot on a device, or refused | — |

When a check fails, the library takes the classical path. `W0 = 2` from an oracle instruction means nothing was found
within the budget, not that nothing exists.

## Operands

| Table | Size | Page |
| --- | --- | --- |
| `qarm_pauli {u64 x, z; double c}`, `qarm_hamiltonian {u32 qubits, terms; double constant; const qarm_pauli *t}` | 24, 24 | [VQE](../qarm/vqe.md#the-tables) |
| `qarm_op {u8 kind, q0, q1, param; u32 reserved; double scale; u64 x, z}`, `qarm_ansatz {u32 qubits, params, ops, reserved; u64 init; const qarm_op *op}` | 32, 32 | [VQE](../qarm/vqe.md#the-tables) |
| `qarm_gate {u8 kind, q0, q1, q2; u32 reserved; double angle}`, `qarm_circuit {u32 qubits, gates; const qarm_gate *g}` | 16, 16 | [Circuits](../qarm/circuits.md) |
| `qarm_dcircuit {u32 qubits, gates, clbits, flags; const qarm_gate *g}` | 24 | [Dynamic circuits](../qarm/dynamic-circuits.md) |
| `qarm_table {u32 in_bits, out_bits; const u64 *f}`, its address in an `ORACLE` or `PHASE` gate's `angle` (1.5) | 16 | [Circuits](../qarm/circuits.md#table-oracles-oracle-and-phase) |
| `qarm_capabilities {u32 version, features, qubits, flags; char backend[48]}` | 64 | [Circuits](../qarm/circuits.md#qcaps-what-the-coprocessor-is) |
| `qarm_request {u32 opcode, state; u64 x[6]; double d[2]; u64 ticket}` | 80 | [Async](../qarm/async.md) |
| `qarm_evolution`, `qarm_lindblad` | 64, 72 | [Evolution](../qarm/evolution.md) |

Pauli operators: P(x, z) = i^popcount(x & z) · X^x · Z^z; qubit q is bit q, bit 0 least significant. Up to 64 qubits.

**Function operands** (`int f(int x)`; AAPCS64: x and the result in `W0`; System V: x in `EDI`, result in `EAX`):

- a leaf function: no calls, no system calls;
- writes no memory but its own stack frame;
- may read memory that does not change while the instruction runs (taken as it is when the instruction is issued);
- result depends only on x and that memory;
- no SIMD or floating-point instructions (`-O1`, helpers `always_inline`);
- may use its own stack frame (spills, local arrays indexed by x); on x86-64 no jump tables.

A runtime's oracle must agree with f on every x; otherwise it declines. Phase oracles (f ∈ {0, 1}) serve `QSEARCH`,
`QCOUNT` and `QBV`; compute oracles (the low 32 bits of f) serve `QMIN`, `QPERIOD`, `QSIMON`, `QAMPEST` and
`QCOLLISION`.

## Profiles

| Profile | Instructions | Feature bits |
| --- | --- | --- |
| Core | `QAVAIL`, `QCAPS` | 1024 |
| Oracle | `QSEARCH`, `QMIN`, `QCOUNT`, `QAMPEST`, `QPERIOD`, `QSIMON`, `QBV`, `QCOLLISION` | 1 4 8 16 32 64 128 8192 |
| Variational | `QVLOAD` … `QVFREE`, `QVSAMPLE` | 2 2048 |
| Circuit | `QCIRC`, `QRAND` | 256 512 |
| Async | `QSUBMIT`, `QPOLL`, `QWAIT` | 4096 |
| Dynamics (1.1) | `QEVOLVE` | 16384 |
| Open (1.2) | `QLINDBLAD` | 32768 |
| Dynamic (1.3) | `QDCIRC` | 65536 |
| Parity (1.4) | `PARITY` in `QDCIRC` tables | 131072 |
| Table (1.5) | `ORACLE` and `PHASE` gates in `QCIRC` and `QDCIRC` tables | 262144 |

`qarm_exec.py` and the QEMU plugin with its oracle helper implement all ten (Table on their simulators). Without the helper, the plugin
implements all but Oracle. `runtime/minimal` implements Core and Circuit.

## Library obligations

- **Classical paths.** For every instruction the library provides a classical implementation with the same
  contract. A conforming program gives correct results on every AArch64 or x86-64 CPU, only slower.
- **Library functions** built on the instructions (not part of the ISA): `qarm_evolve_n`, QAOA tables, L-BFGS and
  SPSA.
- **Binary rewriters** such as `tools/qarm_patch.py` emit packets for a program and take on the library's obligations:
  the check and the classical path.

## Versions

| Version | Date | Added |
| --- | --- | --- |
| 1.0 | 2026-11-28 | 22 instructions in five profiles; packets for AArch64 and x86-64; `qarm_isa.h`; the conformance program |
| 1.1 | 2026-11-28 | `QEVOLVE` (0x27), the Dynamics profile |
| 1.2 | 2026-11-28 | `QLINDBLAD` (0x28), the Open profile; `QEVOLVE`'s qDRIFT on measured backends |
| 1.2.1 | 2026-11-29 | relaxed function operands: own stack frame, local arrays; memory read as it is at the call |
| 1.3 | 2026-11-29 | `QDCIRC` (0x29), the Dynamic profile |
| 1.4 | 2026-11-30 | `PARITY` (gate kind 19) in `QDCIRC` tables, the Parity profile |
| 1.5 | 2026-12-12 | table oracles: `ORACLE` (kind 20) and `PHASE` (kind 21) gates with a `qarm_table`, the Table profile |

Minor versions add instructions on reserved opcodes and feature bits; programs and runtimes of different minor
versions work together. Major versions change the packet format byte. `include/qarm_isa.h` has
`QARM_ISA_VERSION_MAJOR`, `QARM_ISA_VERSION_MINOR` and `QARM_ISA_PACKET_FORMAT`. Tags `isa-v1.0` … `isa-v1.4`
mark the published versions.
