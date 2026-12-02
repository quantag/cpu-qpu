# Writing a Q-ARM runtime

A Q-ARM runtime is anything that executes Q-ARM packets while a program runs: an emulator, a binary translator, a
hypervisor, an OS service, or a CPU with a quantum coprocessor. This guide builds one step by step, from nothing to a
runtime that passes the conformance program. Each step corresponds to a section of `runtime/minimal/qarm_minimal.c`,
a QEMU plugin of about 200 lines that implements the Core and Circuit profiles.

The rules are in [the ISA](../reference/isa.md). The constants and layouts are in `include/qarm_isa.h`: include it
and never retype a number.

## 0. What you need

- **A way to stop the program at an instruction and to read and write its registers and memory.** QEMU's TCG
  plugins (QEMU 10.1 or newer) give exactly that, for AArch64 and x86-64 Linux programs. Unicorn, ptrace, a JIT or a
  hypervisor work the same way.
- **A backend** for the instructions you will implement. For the Circuit profile a state vector is enough, and
  `include/qarm_sv.h` is one.

## 1. Recognize the packet

| | Word 0 | Word 1 | Word 2 | Words 3–7 |
| --- | --- | --- | --- | --- |
| AArch64 | `0x14000008` (`B .+32`) | `0x4d524151` ("QARM") | `2 << 24 \| opcode << 16` | 0 |
| x86-64 | bytes `eb 1e 00 00` (`JMP .+32`) | `0x4d524151` | the same | 0 |

Hook every instruction that equals word 0. When it executes, read the next two words: the magic must match, the
packet format (bits 31..24 of word 2) must be 2, and bits 15..0 must be 0. Anything else is an ordinary jump: do
nothing. If it is a packet, do the instruction's work before the jump runs; the jump then skips the packet, exactly
as on a plain CPU. In the QEMU plugin this is `tb_trans` (register a callback on each such instruction) and `packet`
(check the words, then dispatch on the opcode).

## 2. The registers

| ISA | AArch64 | x86-64 |
| --- | --- | --- |
| X0..X5 | x0..x5 | RAX, RDI, RSI, RDX, RCX, R8 |
| D0, D1 | the low 64 bits of v0, v1 (z0, z1 with SVE) | the low 64 bits of XMM0, XMM1 |

`W0` is the status:

| W0 | Meaning |
| --- | --- |
| 0 | not executed |
| 1 | done |
| 2 | the defined negative result, or a refusal |
| 3 | `QRAND` from a simulator |

The library sets `X0 = 0` before the packet, so an instruction you do not implement needs no code at all: leave the
registers alone and the program takes its classical path. This is what makes a small runtime legal.

**Change nothing else:** no register outside the instruction's outputs, no memory outside its output buffers. The
conformance program puts sentinels in other registers and guard bytes around every buffer, and checks them.

## 3. Discovery: the Core profile

- **`QAVAIL`** (0x10): `W0 = 1`, and `W1` = the feature bits of what you implement. Report exactly those: a bit you
  set is a promise.
- **`QCAPS`** (0x31): write a 64-byte `qarm_capabilities` at `X1` (`version` = 1, `features` = the same bits,
  `qubits`, flags, a name) and set `W0 = 1`.

## 4. An instruction: the Circuit profile

**`QCIRC`** (0x30): `X1` points to a `qarm_circuit`, `W2` is the number of shots, `X3` points to space for that
many `uint64_t` outcomes.

1. Read the header and the gate table from guest memory.
2. **Refuse** with `W0 = 2` an unknown gate kind, a qubit outside the register, or a gate that uses one qubit twice.
   The conformance program tries those cases.
3. Run the circuit from |0…0⟩, measure every qubit, write the outcomes (bit q = qubit q), set `W0 = 1`.

**`QRAND`** (0x1C): fill `W2` bytes at `X1`. Set `W0 = 1` only if the bytes were measured on quantum hardware; a
simulator answers `W0 = 3`.

`qarm_sv.h` does the work: `qarm_sv_gate_ok` checks a gate, `qarm_sv_circuit` runs the table, and sampling is a
binary search on the cumulative probabilities.

## 5. Run the conformance program

```
aarch64-linux-gnu-gcc -O1 -iquote include tests/conformance/qarm_conformance.c -o conformance -lm
qemu-aarch64 -L /usr/aarch64-linux-gnu -plugin build/minimal/libqarm-minimal.so ./conformance
```

On `runtime/minimal` the result is:

```
profiles: Core passed; Oracle not claimed; Variational not claimed; Circuit passed; Async not claimed; Dynamics not claimed; Open not claimed; Dynamic not claimed; Parity not claimed
conformance: 5 passed, 0 failed, 14 skipped (features 0x700)
```

So that runtime conforms to Core and Circuit. Any program built with `qarm.h` runs on it: its circuits are sampled by
the runtime, and every other instruction falls back to the program's classical path. `qarm-run --minimal` runs it.

## 6. The other profiles

- **Variational.** `QVLOAD` copies the Hamiltonian and ansatz tables and returns a handle; refuse invalid tables.
  `QEXPECT`, `QEXPECTN` and `QGRAD` are energies and an adjoint gradient: `qarm_sv_prepare`, `qarm_sv_energy`,
  `qarm_sv_grad`. On a QPU, send each batch as one job.
- **Oracle.** The operand is the address of a C function in the program. Build the oracle from its machine code:
  qoracle (github.com/quantag/qoracle) does that for AArch64 and x86-64 and verifies it on every input;
  `tools/qarm_oracle.py` is the command line that `runtime/qemu` calls. If you cannot build the oracle exactly,
  **decline** (`W0 = 0`); never use an approximate one.
- **Async.** Copy the request's inputs at `QSUBMIT`. Complete it then, or later from a job, writing the outputs into
  the request. Report `state` with `QPOLL`.
- **Dynamics.** `QEVOLVE` needs a plan with a proven error bound: `qarm_ev_check` (refusals), `qarm_ev_plan` (method,
  steps, bound), `qarm_sv_evolve` (runs the plan), `qarm_ev_steps_table` (a product formula as an ansatz table, for a
  QPU). With `steps = 0`, meet `eps` or refuse. Never report a bound you have not proven.
- **Open.** `QLINDBLAD`, on the density matrix or trajectories, with the same rules.
- **Dynamic and Parity.** `qarm_sv_dcheck` (refusals), `qarm_sv_dynamic` (shots as trajectories), `qarm_sv_dwork`
  (cost), `qarm_sv_parity_mask`. Claim `QARM_F_PARITY` only if your backend computes it within the shot. On a device,
  the corrections must happen within the shot; if the device cannot do that, refuse; do not post-select.

The full implementations to read: `runtime/qemu/qarm_qemu.c` (every profile, with libqarm as the backend) and
`qarm_exec.py` (every profile, in Python on Unicorn).

## 7. Claiming conformance

Run the conformance program on your runtime, on every architecture it supports. Then state the profiles it reports
as passed and the specification's version, for example "Q-ARM ISA 1.4: Core, Circuit". The statistical tests assume
an ideal backend; on a noisy QPU they show the device's errors, so judge conformance on its simulator.
