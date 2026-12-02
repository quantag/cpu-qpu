# Glossary

**Adjoint differentiation.** A gradient of an energy from one forward and one backward pass over the state vector,
whatever the number of parameters. `QGRAD` uses it on exact backends.

**Ansatz.** A parameterized state preparation, |ψ(θ)⟩. In QISA a table of `qarm_op` operations from a basis state.

**Backend.** Where a runtime sends quantum work: `exact`, `simulator`, `aer`, `preview`, `ibm`, `qdmi`, `cudaq`.

**BBHT.** Boyer, Brassard, Høyer and Tapp's Grover search for an unknown number of solutions; `QSEARCH` on a simulator.

**Bennett's trick, uncompute.** Running a reversible computation backwards after copying its result, so that the work
qubits return to 0 and the oracle is clean. The quantum CPU's U⁻¹.

**Classical path.** The ordinary C code that `qarm.h` runs when a packet is not executed (`W0 = 0`) or a check fails.
Every instruction has one, so a program is correct on any CPU.

**Compute oracle.** |x⟩|0⟩ → |x⟩|f(x)⟩. Used by `QMIN`, `QPERIOD`, `QSIMON`, `QAMPEST` and `QCOLLISION`.

**Conformance program.** `tests/conformance/qarm_conformance.c`: raw packets that test a runtime alone, per profile.

**Decline.** A runtime leaves `W0 = 0` because it cannot execute an instruction (for example, an oracle it cannot
build exactly). The program continues on its classical path.

**Dürr–Høyer.** Minimum finding by repeated Grover searches for a cheaper element; `QMIN`.

**Dynamic circuit.** A circuit with measurements in the middle, resets, and gates conditioned on measured bits within
the shot; `QDCIRC`.

**E1, E2, E3.** The guarantees of a `__qcpu__` call: E1, every call compared with the native body (implemented); E2,
every executed instruction checked against the W-bit model; E3, a build-time proof that the circuit equals the machine
code on the declared domain (E2 and E3 are specified). See [qcpucc](../quantum-cpu/qcpucc.md#what-a-call-guarantees).

**Feature bits.** What a runtime implements, returned by `QAVAIL` in `W1`.

**History, output log.** The quantum CPU keeps a per-cycle record of what each instruction overwrote, so the run can be
reversed; `printf` output is written to a log in data memory and decoded after the run.

**libqarm.** The native C runtime in `runtime/libqarm`: exact, simulator, IBM over REST, QDMI.

**Packet.** Eight 32-bit words in code: `B .+32` (or `JMP .+32`), "QARM", the format and opcode, five reserved words. A
plain CPU jumps over it.

**Parameter shift.** A gradient from energies at shifted angles; `QGRAD` on measured backends, all shifts in one job.

**Phase oracle.** |x⟩ → (−1)^f(x)|x⟩ for f ∈ {0, 1}. Used by `QSEARCH`, `QCOUNT` and `QBV`.

**Product formula.** Lie–Trotter (order 1), Strang (order 2) or Suzuki (orders 4, 6) approximations of e^{−iHt}.

**Profile.** A set of instructions a runtime implements together: Core, Oracle, Variational, Circuit, Async, Dynamics,
Open, Dynamic, Parity.

**qDRIFT.** Campbell's randomized compiler: random Pauli terms sampled by weight; a `QEVOLVE` method.

**QDMI.** The Quantum Device Management Interface of the Munich Quantum Software Stack: a C interface between software
and quantum devices.

**QNative.** The platform described here, formerly published as cpu-qpu: QISA, the quantum CPU, the toolchain, the
runtimes and the backends.

**qoracle.** The tool (github.com/quantag/qoracle) that builds a reversible circuit from a function's AArch64 or x86-64
machine code and verifies it on every input.

**QISA.** Quantum Instruction Set Architecture: the QNative instruction set for quantum work inside ordinary ARM64 and
x86-64 programs, formerly called Q-ARM. QISA v1 is the older
gate-level packet format inside the quantum CPU.

**Quantum CPU (qcpu).** A whole von Neumann machine as a reversible circuit: program memory, PC, decoder, ALU and data
memory as qubits, running a binary's machine code one instruction per cycle.

**Readout correction.** Correcting measured distributions with per-qubit readout error matrices from all-0 and all-1
calibration circuits in the same job.

**Refusal.** `W0 = 2` for a table that breaks the rules (an unknown gate kind, a qubit out of range). The program goes
on.

**Runtime.** Anything that executes packets: `qarm_exec.py`, the QEMU plugin, libqarm, `runtime/minimal`.

**Session.** An IBM Quantum session that keeps a device for a loop of jobs; `QSESSION`.

**SPSA.** Simultaneous perturbation stochastic approximation: a gradient estimate from two energies along a random
direction; the optimizer for measured energies in `qarm_opt.h`.

**Trajectory.** One simulated shot in which the state collapses at each measurement (dynamic circuits) or a jump is
applied with some probability (`QLINDBLAD`).

**UCCSD.** Unitary coupled cluster with singles and doubles: the chemistry ansatz from `tools/qarm_molecule.py`.

**W-bit model.** The quantum CPU's registers are W bits (8–16) standing for sign-extended 64-bit values. A run is exact
when every value has that form.

**`W0`.** The status of a QISA instruction: 0 not executed, 1 done, 2 negative result or refused, 3 `QRAND` from a
simulator.
