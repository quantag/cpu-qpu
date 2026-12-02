# Concepts

## Two ways to bring compiled code to a quantum computer

| | The quantum CPU | Q-ARM |
| --- | --- | --- |
| What runs on the quantum side | every instruction of the program, on a processor made of gates | only the quantum instructions; the rest runs on an ordinary CPU |
| Where the program's code goes | into program-memory qubits, as data | stays in the binary; oracles are built from functions' machine code |
| Circuit size | huge: hundreds of thousands of qubits for `hello.c` | the algorithm's own circuit (an oracle of tens to thousands of qubits, or a VQE ansatz) |
| What it is for | a verified bridge from binaries to reversible circuits; resource estimation; a test bed for quantum control flow | quantum computing inside ordinary software, with a classical fallback |
| Main tools | `cpu_qpu.py`, `qcpucc`, `grover.py`, `shor.py`, `qpu_dll.py` | `include/qarm.h`, `qarm-run`, `qarm_exec.py`, libqarm, the QEMU plugin |

They share pieces. qoracle, which turns a function's machine code into a reversible circuit, is both
`qcpucc`'s `qoracle` mode and the source of Q-ARM's oracles. Both halves check every quantum answer against the
same function run classically.

## The quantum CPU

A **stored-program quantum processor** is one fixed reversible circuit made of X, CNOT, Toffoli and Fredkin
gates. It has program memory, a program counter, a decoder, registers, flags, data memory with a stack, an ALU
and a branch unit. A program is loaded as the **initial state** of the program-memory qubits; the circuit is
the same for every program of that size. Nothing inside it is measured or dispatched classically, so a
program may run in superposition: different inputs, or even different programs, at once.

Each machine cycle computes, copies its results out, **uncomputes** its scratch work, and commits by swapping
the new values in. The displaced values stay behind as **history**, which makes overwrites and jumps
reversible (the Landauer and Bennett embedding). For an oracle the whole run is reversed afterwards, so that
history returns to zero and branches can interfere.

**The W-bit model.** Registers are W bits wide (8 to 16), standing for the 64-bit value you get by
sign-extending them. When every value of a run fits, the quantum machine reproduces the CPU's result exactly.
A CPU reference checks every value of every run and reports any that does not fit.

## Q-ARM

Processors gain new instructions with a fallback: a program asks whether the feature is there and otherwise
takes a classical path. Q-ARM applies this to a quantum coprocessor.

- **A packet** is a quantum instruction: eight 32-bit words starting with `B .+32` (on x86-64, `JMP .+32`), so a
  plain CPU jumps over it.
- **A runtime** recognizes the packet when the branch executes, runs the instruction, writes the results into
  registers and memory, and continues after the packet.
- **The library**, `include/qarm.h`, emits the packets, and implements every instruction's **classical
  path** and **check**. Before a packet it sets `W0 = 0`; a runtime sets it to 1 (done), 2 (a defined negative
  result, or refused) or 3 (QRAND from a simulator). If `W0` is still 0, nothing ran, and the library computes
  the answer classically.
- **Operands are C functions and tables**, never a circuit language. `qarm_search(f, bits, &x)` passes the
  address of `int f(int x)`. The runtime builds the oracle from `f`'s machine code with qoracle, verifies it on
  every input, and the library checks each answer by calling `f`.
- **Profiles** group instructions: Core, Oracle, Variational, Circuit, Async, Dynamics, Open, Dynamic, Parity. A
  runtime claims the profiles it implements, and the conformance program says whether it is right.

### Three builds of one source

| Build | Quantum calls | Where it runs |
| --- | --- | --- |
| plain, any C compiler, any CPU | the classical paths inside `qarm.h` (an exact state vector for VQE) | anywhere |
| AArch64 or x86-64, GCC or clang | Q-ARM packets: classical on a CPU, quantum under a runtime | a plain CPU, `qarm-run`, `qarm_exec.py`, QEMU with the plugin |
| `-DQARM_RUNTIME` linked with libqarm | direct calls into libqarm: exact, simulator, IBM, QDMI | any CPU, natively, no emulator, no Python at run time |

## Runtimes and backends

A **runtime** executes packets: `qarm_exec.py` (Unicorn, Python), the QEMU plugin (`qemu-aarch64`,
`qemu-x86_64`), `runtime/minimal` (200 lines, Core and Circuit). libqarm, linked natively, plays the same role
without packets. A **backend** is where a runtime sends the quantum work: an exact state vector, a sampling
simulator, IBM Quantum (REST from C, or Qiskit from Python), a QDMI device, CUDA-Q.

## Checks and guarantees

Quantum answers are probabilistic. Each instruction states what is guaranteed:

- **Checked completely** by the library: a search answer (f(x) = 1), a collision (x ≠ y, f(x) = f(y)).
- **Checked in part:** a minimum's cost is x's own; a period, shift or hidden string is probed on four inputs.
- **Guaranteed with a stated probability:** the optimality of a minimum, the error bound of a count or mean.
- **Proven:** the error bound of time evolution.

"None found" means none was found within the instruction's budget, not that none exists. On a plain CPU every
classical path is exhaustive, so there "none" is definite.

## Simulation, not speed

Everything here is verified in simulation. Quantum speedups such as Grover's are asymptotic, and at the sizes
that fit a simulator a classical loop is faster. The examples show that the same binary is ready for hardware
that does not exist yet, and that a quantum answer can always be checked against the program's own code.
