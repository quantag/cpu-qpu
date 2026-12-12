# Testing

Every feature has a test. CI (`.github/workflows/qcpucc.yml`) runs on Linux x86-64 and ARM64, macOS and Windows;
the packaging workflow builds and tests the release tarballs.
`python3 tools/test_report.py` runs everything and writes `docs/test_results.md` (seeds, tool versions, commit,
counts per outcome); it takes about an hour (`--quick` for less).

## Quantum CPU

| Command | Covers |
| --- | --- |
| `python3 -m tests.test_c_programs clang` | C cases at -O0/-O1/-O2 and whole programs with `printf`, AArch64 (`gcc` for aarch64-linux-gnu-gcc) |
| `python3 -m tests.test_c_programs clang riscv64` | the same C cases for RV64IM (`riscv32`: RV32IM) |
| `python3 -m tests.test_c_programs clang x86_64` | the same for x86-64 (also `gcc x86_64`) |
| `python3 -m tests.test_riscv 150 7 8,12,16` | RISC-V: decoder, traps, boundary cases, random programs |
| `python3 -m tests.test_x86 150 7 8,12,16` | x86-64: decoder, circuit vs instruction model, traps, boundary cases, random programs |
| `python3 -m tests.test_macos` | linked macOS arm64 executables (Mach-O), dyld info and chained fixups |
| `python3 -m tests.test_fingerprint` | no circuit changed by accident |
| `python3 -m tests.test_fuzz 300 7 8,12,16` | random A64 programs at three register widths |
| `python3 -m tests.test_edges 8,12,16` | boundary cases: extensions, flags, shifts, W/X forms, memory, mul/div |
| `python3 -m tests.test_simulators` | fast replay = fully materialised circuit = Qiskit Aer |
| `python3 -m tests.test_coherence` | a superposition of two ARM programs, and interference |
| `python3 -m tests.test_branching` | a superposed input taking two paths of different length |
| `python3 -m tests.test_grover` | Grover's search with compiled C predicates |
| `python3 -m tests.test_shor` | Shor's algorithm with modexp compiled from C |
| `python3 -m tests.test_dll` | QPU libraries: host program + generated `.so`/`.dll`; C engine = Python simulator |
| `python3 -m tests.test_qcpucc` | `__qcpu__` programs: Code Breaker, pruning, several files, exactness, data models |
| `python3 -m tests.test_qcpu_export` | qoracle circuits as OpenQASM 3 and CUDA-Q kernels; Grover |
| `python3 -m tests.test_qcpu_search` | `qcpu_search()` from C |
| `python3 -m tests.test_qcpu_run` | `qcpu_run.py`: Bernstein–Vazirani and Grover on simulators and device models |

## QISA

| Command | Covers |
| --- | --- |
| `python3 -m pytest -q tests/test_qarm.py` | QISA v1: OpenQASM packets in AArch64 binaries |
| `python3 -m tests.test_qarm_isa` | the specification, `qarm_isa.h` and the implementations agree; the conformance program on the runtimes |
| `python3 -m tests.test_qarm_exec` | one arm64 binary on a CPU and under `qarm_exec.py` (and QPU backends) |
| `python3 -m tests.test_qarm_vqe` | VQE: H₂ on a CPU, the runtime, Aer, IBM noise models |
| `python3 -m tests.test_qarm_molecule` | the molecule generator (PySCF), `QGRAD`, L-BFGS to LiH's exact energy |
| `python3 -m tests.test_qarm_sv` | `qarm_sv.h` against dense matrices in NumPy |
| `python3 -m tests.test_qarm_evolve` | `QEVOLVE` bounds against the exact evolution (540 plans) |
| `python3 -m tests.test_qarm_lindblad` | `QLINDBLAD` against the full Liouvillian (30 random equations) |
| `python3 -m tests.test_libqarm` | libqarm native: exact, simulator, ibm against `tests/ibm_mock.py` |
| `python3 -m tests.test_qdmi` | the qdmi backend through QDMI's example driver (`QDMI_SRC`: a checkout) |
| `python3 -m tests.test_android` | libqarm for Android, built with the NDK (`ANDROID_NDK_HOME`): each library's exports and needs, the check program under `qemu-user`, and on a device or an emulator on `adb` |
| `python3 -m tests.test_ios` | libqarm for iOS, on a Mac with Xcode: each library's platform and visible names, the check program and a Swift program against the package in the simulator |
| `python3 -m tests.test_qrmi` | the qrmi backend through QRMI's own C library and the mock of IBM's API (`QRMI_LIBRARY`, or built with cargo) |
| `QARM_QEMU=~/qemu/bin/qemu-aarch64 python3 -m tests.test_qarm_qemu` | the QEMU plugin (QEMU 10.1+) |
| `python3 -m tests.test_qarm_x86` | QISA on x86-64: packets, plugin, patching |
| `python3 -m tests.test_qarm_patch` | `tools/qarm_patch.py` on ELF and Mach-O |
| `python3 -m tests.test_qarm_auto` | QArmAuto: every loop kind; byte-for-byte equal output without a coprocessor |
| `python3 -m tests.test_qarm_oracle_bench` | the oracle study's benchmark harness |
| `python3 -m tests.test_packaging` | the release tarball: `qarm-run`, `qarm-cc`, the ISA version |

## The conformance program

`tests/conformance/qarm_conformance.c` emits raw packets, without the library's fallbacks, so it tests a runtime
alone:

```
$ aarch64-linux-gnu-gcc -O1 -iquote include tests/conformance/qarm_conformance.c -o conformance -lm
$ python3 qarm_exec.py -q conformance
Q-ARM ISA 1.5 conformance (docs/qarm_isa.md, section 9)
PASS QAVAIL
PASS unassigned opcode
...
profiles: Core passed; Oracle passed; Variational passed; Circuit passed; Async passed; Dynamics passed; Open passed; Dynamic passed; Parity passed; Table passed
conformance: 20 passed, 0 failed, 0 skipped (features 0x7ffff)
```

For each test it checks the status protocol, the refusal cases, side effects (sentinel registers and guard bytes
around every output buffer), the answers (exact where defined, otherwise within the stated bounds, with up to three
tries), and that `QAVAIL` and `QCAPS` agree. The exit status is the number of failures. Each profile is reported as
passed, not claimed, or FAILED. A plain CPU reports "no runtime".

| Runtime | Result |
| --- | --- |
| `qarm_exec.py` | 20 passed, all ten profiles |
| QEMU plugin with the helper, AArch64 and x86-64 | all ten profiles |
| QEMU plugin without the helper | all but Oracle |
| `runtime/minimal` | 5 passed, 15 skipped: Core and Circuit |

## Without hardware

- **`tests/ibm_mock.py`** is a local stand-in for IBM's REST API: the same paths, headers and JSON; the real
  configuration and properties of `ibm_fez`; jobs that go Queued, Running, Completed. It rejects any circuit that is
  not ISA for the device, and runs the rest on Aer, ideal or with Fez's calibrated errors.
- **`tests/qdmi_test_device.c`** is an ideal simulator behind the QDMI device interface. Like a real device it
  refuses operations it lacks, gates on uncoupled sites and a broken coupler; its site indices start at 100 in steps
  of 3, so confusing positions with indices fails.

Neither proves that a real service accepts the same requests: that takes a run on a real device.
