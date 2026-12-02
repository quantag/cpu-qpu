# The machine

The quantum CPU is **one fixed reversible circuit** of X, CNOT, Toffoli and Fredkin gates. For AArch64 it has
program memory, a program counter, fetch, a decoder for 27 A64 instruction classes, 31 registers and SP, NZCV
flags, data memory with a stack, an ALU (adder, barrel shifter, multiplier, divider, bitmask decoder), and a
branch unit with calls and returns. The binary is not compiled into the circuit: its instruction words are the
initial state of the program-memory qubits.

## One machine cycle

Every cycle is the same reversible block:

1. **Fetch.** `IR ^= MEM[PC]`: the program slot is selected by a binary decoder of the PC qubits.
2. **Decode.** One-hot class flags from the bit patterns of IR, all gated by a `running` qubit.
3. **Execute.** Register-file reads are multiplexers on the Rn, Rm and Rt fields. Then the ALU: a ripple adder
   with flags, a barrel shifter, a shift-add multiplier, a restoring divider, the logical bitmask decoder,
   condition evaluation and address generation.
4. **Copy out, then uncompute.** The cycle's results are copied into fresh per-step registers, and the whole
   compute block runs backwards, so every scratch qubit returns to |0⟩.
5. **Commit.** Controlled SWAPs move the results into registers, flags, memory and PC. The displaced old values
   stay behind as **history**, which makes overwrites and jumps unitary (the Landauer and Bennett embedding).
   The PC history doubles as an execution trace.

After `HLT` (the return address the entry function starts with), the remaining cycles are no-ops. That is the
synchronisation the Quantum Control Machine paper requires: every branch of a superposition runs the same
number of cycles.

**Simulation.** Every cycle is the same gate list; only its per-cycle registers (results, history, next PC)
are new qubits. The simulator generates one cycle once and replays it, resetting the per-cycle qubits and
feeding the previous cycle's PC in. That is the same computation as the full circuit, without holding hundreds
of millions of gates in memory. The reported qubit and gate counts are those of the full circuit.
`tests/test_simulators.py` checks fast replay against the fully materialised circuit and against Qiskit Aer.

## Two ways to select memory

Every cycle picks one program slot (fetch) and a few data cells (loads and stores) by address.

- **`comparator`**, the original circuit (the one in the paper): each slot checks "is the address my number?"
  with a multi-controlled gate over all address bits, for every port. The cost per slot grows with the
  logarithm of the memory size.
- **`tree`**, the default: a binary decoder turns the address into one select line per slot once, for about
  three gates per slot (one Toffoli and two CNOTs).

| `hello.c`, clang -O1, W = 12 | | comparator | tree |
| --- | --- | --- | --- |
| AArch64 | qubits | 520,364 | 525,162 |
| | gates | 91.9 million | 28.3 million |
| | Toffoli | 57.8 million | 13.6 million |
| RV64IM | qubits | 269,902 | 271,670 |
| | gates | 39.2 million | 13.7 million |
| RV32IM | qubits | 145,724 | 147,492 |
| | gates | 31.0 million | 11.6 million |

The two compute the same thing. The tree needs a few more scratch qubits and about a third of the gates when
the program has data memory. Set `"memory_select": "comparator"` for the original circuit with the paper's
gate counts. x86-64 has only the tree. `tests/test_fingerprint.py` checks that those circuits have not
changed in any gate.

## The W-bit model, and when results are exact

The quantum registers are W bits wide (8 to 16). A W-bit register stands for the 64-bit (or 32-bit) value you
get by sign-extending it. When every value of a run has that form, the machine reproduces the CPU's result
exactly: the low W bits of every register and memory cell, the flags, and the control flow.

The CPU reference checks every value of the run and lists any that does not fit in the report's **Model check**
section. Example: clang at `-O1` (and gcc at every level) compiles `n / 10` as a multiplication by `0xCCCCCCCD`
and a 35-bit shift. Those values cannot fit in W ≤ 16, so the report flags them. With clang at `-O0` the same
function is a real `sdiv` and matches.

Code addresses are `4 × slot` (bytes on x86-64) and data pointers are offsets into data memory. Both must be
non-negative W-bit values, which is why `register_width: auto` grows W with the program's size.

### Known limits on RISC-V (detected, never returned as exact)

- RV64 code that turns an unsigned 32-bit value into a 64-bit index uses `slli x, x, 32; srli x, x, 30`. The
  intermediate value does not fit a narrow register. clang emits it for some array loops at `-O1`/`-O2`
  (`bubble_sort`, `factor.c` at `-O2`). RV32 code has no such pair; supporting the Zba extension would remove the
  limit.
- Division by a constant becomes a multiplication by a 32-bit constant (`digit_sum`).
- clang `-O0` keeps boolean temporaries in single bytes (`collatz_steps`, `power_mod` at `-O0`).

### Known limits on x86-64 (detected, never returned as exact)

- Flags the machine does not model: CF and OF after a shift, all four after IMUL, DIV and IDIV. It leaves them
  unchanged; a run that reads one afterwards is reported. Compilers do not rely on them.
- A comparison whose difference does not fit W bits has other SF and OF values than on the CPU.
- A constant wider than W bits used as a mask (`test eax, 0x10000000`).
- Division by a constant becomes a multiplication by a 32-bit constant.
- gcc `-O2` without SSE swaps two adjacent `int`s by packing both into one 64-bit word (`bubble_sort`).
- Unsigned division of a negative 32-bit value depends on the full register width.

## Implemented instructions

### AArch64

| Group | Instructions |
| --- | --- |
| move | MOVZ, MOVN, MOVK, MOV (all aliases) |
| arithmetic | ADD, ADDS, SUB, SUBS (immediate, shifted register, extended register), CMP, CMN, NEG |
| logic | AND, ORR, EOR, ANDS, BIC, ORN, EON, BICS (register and bitmask immediate), TST, MVN |
| shifts and bitfields | LSL, LSR, ASR (immediate and register), UBFM, SBFM, UBFX, SBFX, UBFIZ, SBFIZ, UXTB/H, SXTB/H/W |
| multiply and divide | MUL, MADD, MSUB, MNEG, SMULL, UMULL, SMADDL, UMADDL, SDIV, UDIV |
| conditional | CSEL, CSINC, CSINV, CSNEG, CSET, CSETM, CINC, CNEG, CCMP, CCMN |
| branches | B, B.cond, CBZ, CBNZ, TBZ, TBNZ, BL, BLR, BR, RET |
| memory | LDR, STR, LDRSW (unsigned offset, unscaled LDUR/STUR, pre-index, post-index, register offset with LSL/UXTW/SXTW), LDP, STP (offset, pre-, post-index) |
| addresses | ADRP + ADD :lo12: (string literals and globals) |
| output | `printf`, `puts`, `putchar` |
| other | NOP and hints; HLT ends the run |

Not implemented: byte and halfword loads and stores, ROR, BFI/BFXIL, CLZ/REV, ADR, floating point, SIMD, system
instructions. They are listed in the report's "Unsupported instructions" table; a run that reaches one stops
with a trap, which the CPU reference reports first.

### RISC-V (RV64IM, RV32IM)

**Implemented:** LUI, AUIPC, JAL, JALR, BEQ/BNE/BLT/BGE/BLTU/BGEU, ADDI/SLTI/SLTIU/XORI/ORI/ANDI,
SLLI/SRLI/SRAI, ADD/SUB/SLL/SLT/SLTU/XOR/SRL/SRA/OR/AND, MUL, DIV/DIVU/REM/REMU, LW/SW, EBREAK (ends the run).
On RV64 also the W forms (ADDIW, ADDW, SUBW, SLLIW/SRLIW/SRAIW, SLLW/SRLW/SRAW, MULW, DIVW/DIVUW/REMW/REMUW),
LD/SD and LWU.

**Not implemented:** byte and halfword loads and stores, MULH/MULHSU/MULHU, compressed instructions, ECALL and
CSRs, floating point, atomics.

The decoder accepts exactly the patterns listed in `qcpu/rv.py`; every other word traps in the circuit, also in
superposition (`tests/test_riscv.py` runs a superposition of a valid and an invalid instruction word).

### x86-64

**Implemented:** MOV (register, memory, immediate; 8, 32 and 64 bits), MOVSXD, MOVZX/MOVSX from a byte register,
LEA, ADD/OR/AND/SUB/XOR/CMP, TEST, NEG, NOT, INC, DEC, IMUL (two- and three-operand), CDQ/CQO, CDQE, DIV, IDIV,
SHL/SHR/SAR (immediate, 1, CL), SETcc, CMOVcc, Jcc (rel8, rel32), JMP (relative, register, memory), CALL
(relative, register, memory), RET, PUSH (register, memory, immediate), POP, LEAVE, NOP (one byte and the 0F 1F
forms), HLT (ends the run). Conditions: all except parity.

**Not implemented:** 16-bit operand size and every other prefix, byte and word memory operands, AH/CH/DH/BH,
ADC/SBB, rotates, one-operand MUL/IMUL, XCHG, string instructions, x87/SSE/AVX, system instructions.

**How a cycle differs on x86-64.** Instructions are 1 to 15 bytes long, so program memory holds bytes and the
PC is a byte offset.

1. An 11-byte window at the PC is fetched: a one-hot decode of the upper PC bits selects a 16-byte block and the
   start of the next, and a byte shifter aligns the window.
2. A REX prefix and the 0F escape byte are removed.
3. The instruction is recognized from its opcode and ModRM byte; the ModRM/SIB layout gives the displacement,
   the immediate and the length, which is added to the PC.

All of it is gates, so with program memory in superposition, instructions of different lengths are parsed in
the same run. Operands can be in memory, results overwrite the first operand, a byte result keeps the upper bits
of its register, and calls push the return address on the stack.

## How the code is organised

| File | Role |
| --- | --- |
| `qcpu/core.py` | shared core: qubit allocation, gate helpers, adder, shifter, multiplier, dividers, the compute / copy / uncompute / commit cycle, simulation hooks |
| `qcpu/machine.py`, `qcpu/a64.py`, `qcpu/reference.py` | AArch64: circuit front end, class table and static check, CPU reference and model check |
| `qcpu/rv_machine.py`, `qcpu/rv.py`, `qcpu/rv_reference.py` | RISC-V: the same three parts |
| `qcpu/x86_machine.py`, `qcpu/x86.py`, `qcpu/x86_reference.py` | x86-64: the same three parts |
| `qcpu/isa.py` | registry: one entry per architecture (machine, checker, reference, calling convention, entry state, compiler flags) |
| `qcpu/loader.py` | ELF and Mach-O loading, relocations, the output stub of each architecture |
| `qcpu/console.py` | the output log to text |
| `qcpu/bitsim.py`, `qcpu/sparsesim.py` | the exact basis-state simulator and the exact sparse state-vector simulator |

A front end supplies fetch, decode and execute for one cycle; everything else is shared. Adding a front end
leaves the others unchanged gate for gate (`tests/test_fingerprint.py`).

## Coherence and superposition

The circuit is a permutation, so it runs on superpositions as well as on basis states:

- `tests/test_coherence.py` runs a superposition of two ARM programs and shows interference;
- `tests/test_branching.py` takes a superposed input down two paths of different lengths;
- [Grover and Shor](grover-shor.md) use whole superpositions of inputs, with the run reversed afterwards.

## Resources and hardware

The smallest real program (`subs; cneg; ret`, `isa: auto`) needs 416 qubits and about 5,000 Toffoli gates;
`hello.c` needs about 525,000 qubits and 14 million Toffoli gates. Most qubits are history: each cycle keeps the
values it overwrote and, for data memory, one write enable per cell and write port. Running on a QPU would need a
much smaller machine profile, or fault-tolerant hardware. `tools/compare_specialized.py` compares the
interpreter with a reversible circuit specialised for one program.
