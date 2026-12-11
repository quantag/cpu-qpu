# Backends

A backend is what a runtime sends the quantum work to. The same program, unchanged, runs on all of them.

| Backend | What | Runtimes | Account |
| --- | --- | --- | --- |
| `exact` | an exact state vector; synchronous; standard error 0. The default | all | no |
| `simulator` | the same state vector, with shots sampled in each measurement basis | libqarm, QEMU, `qarm-run`, `qarm_exec.py` | no |
| `aer` | Qiskit Aer (`method`, default `matrix_product_state`) | `qarm_exec.py` | no |
| `preview` | the noise model of an IBM device (`fake_fez`, `fake_torino` ...) on Aer | `qarm_exec.py` | no |
| `ibm` | IBM Quantum hardware | libqarm (REST in C), `qarm_exec.py` (Qiskit Runtime) | yes |
| `qdmi` | any device behind QDMI | libqarm | depends on the device |
| `qrmi` | a QPU that an HPC centre schedules with QRMI and Slurm | libqarm | the centre's |
| `cudaq` | NVIDIA CUDA-Q, on any of its targets | `qarm_exec.py` | no |

The backend is chosen by the config file's `"backend"`, overridden by `-b` / `--backend` / `QARM_BACKEND` /
`backend=`. A config file is read only when given, so no run spends QPU time unless asked. The format is in
[Configuration](../reference/configuration.md).

## Exact and simulator

The exact backend is `include/qarm_sv.h` in C (libqarm, the plain-CPU path, the QEMU plugin) and NumPy in
`qarm_exec.py`. It runs everything: oracles (on the 2^bits search register), circuits, dynamic circuits as
trajectories, VQE with adjoint gradients, `QEVOLVE` and `QLINDBLAD` with proven bounds.

`simulator` samples shots from the same state, so energies come with a standard error and the optimizers see shot
noise as on a device. `QARM_SEED` (libqarm) or `QCPU_SEED` (`qarm_exec.py`) makes it repeatable.

## IBM Quantum

What the runtimes do on `ibm`:

- **Compile** to the device's ISA: CZ gate set, connected qubits ([The device compiler](transpiler.md) in libqarm;
  Qiskit's transpiler in `qarm_exec.py`).
- **One job per instruction:** a `QEXPECTN` batch, all of `QGRAD`'s parameter shifts, all of `QEVOLVE`'s times, or
  all of `QSEARCH`'s iteration counts.
- **Readout correction** in the same job (all-0 and all-1 calibration on the same qubits); off with
  `"readout_mitigation": false`.
- **Sessions** with `QSESSION` where the plan allows them.
- **Dynamic circuits** as OpenQASM 3 with `if` and classical XOR.
- **Before submitting**, an oracle larger than the device is refused with the numbers.

The token is personal: keep it in `config.json` (ignored by git) or in an environment variable (`env:VAR`).

## QDMI

The Quantum Device Management Interface of the Munich Quantum Software Stack. libqarm loads the QDMI driver named in
the config, reads the device (sites, couplings, gates, fidelities, program formats), compiles to its native gates,
and submits OpenQASM 3 or 2. See [libqarm](libqarm.md#the-qdmi-backend).

## QRMI

The Quantum Resource Management Interface, with which HPC centres make QPUs schedulable resources: a Slurm job asks
for a QPU as it asks for a GPU. libqarm loads QRMI's C library at run time, takes the resource from the config or
from the job's environment, acquires it once per program (or uses the job's session), compiles for the device and
runs each batch as one task. It takes QRMI's IBM resource types. See [libqarm](libqarm.md#the-qrmi-backend).

## CUDA-Q

`qarm_exec.py --backend cudaq [--cudaq-target nvidia]` (or `"backend": "cudaq"` and `"options": {"target": ...}`)
runs the Variational, Circuit and randomness instructions on NVIDIA CUDA-Q:

- the ansatz table becomes a parameterized kernel (`make_kernel`, `exp_pauli` for Pauli rotations);
- the Hamiltonian becomes a spin operator;
- `QEXPECT`/`QEXPECTN` call `observe`; `QVSAMPLE`, `QCIRC` and `QRAND` call `sample`; `QGRAD` uses parameter shifts.

The oracle instructions keep QISA's own simulation, and `QDCIRC` is refused (the program simulates the table
itself). [Benchmarks](../reference/benchmarks.md) compares QISA with CUDA-Q.

## What each backend reports

`qarm_caps()` ([QCAPS](../qarm/circuits.md#qcaps-what-the-coprocessor-is)) tells a program where it runs:

| Backend | `flags` |
| --- | --- |
| `exact`, `cudaq` | 0 |
| `simulator`, `aer`, `preview` | `MEASURED` |
| `ibm` | `HARDWARE`, `MEASURED`, `ASYNC` |
| `qdmi` | `MEASURED`, `ASYNC`, plus `HARDWARE` when the config says `"hardware": true` |
| `qrmi` | `HARDWARE`, `MEASURED`, `ASYNC`; no `HARDWARE` when the config says `"hardware": 0` |

Only a backend with `HARDWARE` makes `qarm_rand()` return 1.
