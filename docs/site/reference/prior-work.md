# Prior work

Running a stored program on a quantum processor has been studied from several sides. The table places the quantum CPU
of QNative among them.

| Work | Instruction set | Coherent PC, fetch and decode | Code |
| --- | --- | --- | --- |
| Mariantoni et al., Science 2011 ([arXiv:1109.3743](https://arxiv.org/abs/1109.3743)) | none | no: instructions stored on a classical computer | hardware experiment |
| D.-S. Wang, quantum von Neumann architecture, survey in [Entropy 2023](https://doi.org/10.3390/e25081187) | none | theory | no |
| Qx86, Fitzjohn et al., [IEEE TQE 2022](https://tqe.ieee.org/2022/11/02/a-software-development-kit-and-translation-layer-for-executing-intel-8080-assembler-on-a-quantum-computer-august-2022/), [QIP 2024](https://link.springer.com/article/10.1007/s11128-024-04524-5) | Intel 8080/Z80 | no: the PC is classical, one IBM job per instruction | [GitHub](https://github.com/PaladinBIGDan2077/Qx86_2026_11) |
| Quantum Control Machine, Yuan, Villanyi, Carbin, OOPSLA 2024 ([arXiv:2304.15000](https://arxiv.org/abs/2304.15000)) | its own | yes | research simulator |
| Quantum Register Machine, Zhang, Ying, PLDI 2025 ([arXiv:2408.10054](https://arxiv.org/abs/2408.10054)) | its own | yes | not published |
| **QNative's quantum CPU** | **AArch64, RISC-V, x86-64: unmodified compiler output** | **yes** | this repository |

## What the design takes from them

- **No-Embedding theorem (QCM).** A transition function that is not injective, such as a classical conditional jump,
  has no quantum embedding. The quantum CPU therefore keeps a per-cycle history of the PC and of every overwritten
  value (a Landauer embedding). That is exact for basis-state inputs. For superposed inputs the history is entangled
  with the data, so oracles use Bennett's construction instead: compute, copy the result, uncompute
  ([Grover and Shor](../quantum-cpu/grover-shor.md)).
- **Synchronisation (QCM, QRM).** All branches of a superposition must end in the same control state. The machine
  runs a fixed number of cycles, and after the program halts every cycle is a no-op.
- **Hybrid control (QRM).** Classical control should not hold superposed data. QISA follows this: the program and its
  control flow stay classical on the CPU, and only the quantum instructions go to the quantum processor.

The quantum CPU is described in [The machine](../quantum-cpu/machine.md); how QISA differs from kernel languages
such as CUDA-Q is in [Benchmarks](benchmarks.md#where-each-is-ahead).
