# Releases

Releases are tagged `v*` on github.com/quantag/cpu-qpu. Each has a tarball for Linux on x86-64 and ARM64
(`qarm-vX.Y.Z-linux-<arch>.tar.gz`), a zip for Windows (`qarm-vX.Y.Z-windows-x86_64.zip`, from v1.5.0), the Excel
add-in alone (`qnative-excel-vX.Y.Z.zip`, and as `qnative-excel.zip` for a link that always gives the latest, from
v1.5.0), the PostgreSQL extension for each major version of PostgreSQL and each system
(`qnative-postgres-pgNN-linux-<arch>.tar.gz`, `qnative-postgres-pgNN-windows-x64.zip`, from v1.6.0), libqarm for
Android and for iOS (`qnative-android.zip`, `qnative-ios.zip`, from v1.7.0), the container image `ghcr.io/quantag/qarm`, and QEMU's
source (`qemu-10.2.4.tar.xz`, for the GPL). Published ISA versions are tagged `isa-v*`. Install instructions:
[qarm-run and qarm-cc](../runtimes/qarm-run.md).

## Unreleased (main)

- **ISA 1.5, table oracles:** `ORACLE` and `PHASE` gates in circuits, the classical function given by a table of
  its values (`qarm_table`, `qarm_table_gate`), the Table profile. On the state vectors (libqarm, the QEMU plugin,
  `qarm_exec.py`); ibm and qdmi refuse them for now. See [table oracles](../qarm/circuits.md#table-oracles-oracle-and-phase).

## v1.9.0 (2026-12-12)

- **QNative for Excel on the web and on Mac:** an Office add-in with the same functions, on libqarm compiled to
  WebAssembly; a formula is written as with `qnative.xll`. See
  [Excel on the web and on Mac](../runtimes/excel.md#excel-on-the-web-and-on-mac).
- **Six workbooks to learn quantum algorithms**, a sheet per algorithm, in the Excel zip (folder `algorithms`) and in
  `examples/excel/algorithms`: fundamental, optimization, machine learning, numerical, simulation and chemistry,
  finance. See [the algorithm workbooks](../runtimes/excel.md#the-algorithm-workbooks).
- **[Quantum in Excel](https://quantag.github.io/cpu-qpu/excel-web/):** quantum computing from a spreadsheet, for end users.
- **Fixed:** `QENERGY` and `QVQE` could give the energy of a previous Hamiltonian of the same size when
  the host reused memory between calls (in Excel: `QENERGY("ZI", "h 0; h 1")` gave 1 instead of 0 after other calls).

The ISA is unchanged (1.4). The QNative functions are version 1.1.

## v1.8.0 (2026-12-12)

- **A workbook of use cases for QAOA:** `QNative-usecases.xlsx`, in the Excel zip and in `examples/excel`, with six
  business questions: a portfolio, a delivery round, the loads of two vans, depot sites, a timetable and power units.
  See [the use-case workbook](../runtimes/excel.md#the-use-case-workbook).
- **The Excel add-in names its release** in `=QNATIVE()`, in Excel's Add-ins dialog and in the file's Properties.
  See [Excel](../runtimes/excel.md#download-and-install).

The ISA is unchanged (1.4). The QNative functions are version 1.1.

## v1.7.0 (2026-12-11)

- **QAOA:** a new QNative function, `QAOA(cost, [layers], [shots], [backend], [iterations])`, which looks for the
  bits that make a cost smallest: a portfolio, a graph's cut, a selection. It is in Excel, in PostgreSQL (version 1.1
  of the extension, also as an aggregate over rows) and in JavaScript. See [QAOA](../functions/qaoa.md).
- **QNative for Android and for iOS:** libqarm as a native library for apps and games, with the QNative functions
  in it: `qnative-android.zip` (`libqarm.so` for three ABIs) and `qnative-ios.zip` (`QNative.xcframework`, with a
  module map for Swift). Everything is computed on the device. See [Android](../runtimes/android.md) and
  [iOS](../runtimes/ios.md).
- **The functions, documented once:** a page for each QNative function with its call on every platform, and a test
  that keeps the pages true to the core. See [QNative functions](../functions/overview.md).
- **QRMI:** libqarm's `qrmi` backend, for QPUs that HPC centres schedule with QRMI and Slurm. See
  [libqarm](../runtimes/libqarm.md#the-qrmi-backend).

The ISA is unchanged (1.4). The QNative functions are version 1.1.

## v1.6.0 (2026-12-10)

- **QNative for PostgreSQL:** the extension `qnative`, with the functions of the Excel add-in in SQL
  (`SELECT * FROM qcounts('h 0; cx 0 1', 1000)`), also on IBM Quantum hardware. Ready-made packages for PostgreSQL
  15 to 19 on Linux (x86-64, ARM64) and Windows. See [PostgreSQL extension](../runtimes/postgres.md).
- **One core for every host:** the QNative functions are in `bindings/core`, and Excel, PostgreSQL and JavaScript
  are adapters of it, so a function is the same everywhere.
- **QNative for JavaScript:** libqarm in WebAssembly for browsers and Node.js, and a playground. See
  [WebAssembly](../runtimes/webassembly.md).

The ISA is unchanged (1.4).

## v1.5.0 (2026-12-10)

- **QNative for Excel:** an add-in for 64-bit Excel on Windows (`qnative-excel-v1.5.0.zip`) with the worksheet
  functions `QRAND`, `QCOUNTS`, `QENERGY`, `QVQE` and `QEVOLVE`, which also run on IBM Quantum hardware from a cell.
  See [Excel add-in](../runtimes/excel.md).
- **Windows:** a release zip with `qarm-cc`, `qarm-run`, libqarm and the bindings. libqarm's IBM backend uses WinHTTP,
  MSVC builds use OpenMP, and the test suite runs on Windows in CI.
- **libqarm as a shared library** with bindings for Python, C# and Rust. See [libqarm](../runtimes/libqarm.md).

The ISA is unchanged (1.4).

## v1.4.1 (2026-12-02)

A fix to the launcher only: `qarm-run --info` and `--version` reported "QISA 1.1" in every release since 1.2,
because the version was written into the script by hand. `install.sh` now fills it in from `include/qarm_isa.h`,
and the packaging test checks it. Programs, runtimes and the ISA (1.4) are as in v1.4.0.

## v1.4.0 (2026-12-02), QISA 1.4

- **`PARITY` in dynamic circuits.** A `QDCIRC` table can set a classical bit to the XOR of other measured bits,
  inside the shot (gate kind 19, `QARM_F_PARITY`, `QARM_PARITY()`); no new opcode. It runs on every runtime, and on
  IBM devices as OpenQASM 3. `ghz_dynamic.c` prepares a 5-qubit GHZ state at constant depth: 4 `PARITY` and 4 X,
  against 15 slice-conditioned X. Conformance: 19 tests.
- **libqarm's IBM compiler, rewritten:** placement on the heavy-hex lattice, routing with lookahead along any
  coupler, two-qubit block resynthesis with the fewest CZ. Readout calibration measures the physical qubits each
  batch ends on.

  | Circuit | v1.3.0 | v1.4.0 | Qiskit level 1 | Qiskit level 3 |
  | --- | --- | --- | --- | --- |
  | `ghz_dynamic.c`, 5 qubits | 95 | 8 | 8 | 8 |
  | repetition code (`feedforward.c`) | 28 | 4 | 4 | 4 |
  | Toffoli | 15 | 7 | 9 | 7 |
  | spin chain, 4 Trotter steps | 106 | 98 | 106 | 98 |
  | random 7-qubit U then U⁻¹ | 215 | 86 | 102 | 82 |
  | MaxCut QAOA, 8 qubits | 297 | 180 | 138–210 | 171 |

- **Oracles.**
  - qoracle 0.3.0 works out loop bounds from the code: a 12-bit build goes from 805 ms to 149 ms, and
    `qcpucc --qcpu-mode qoracle` accepts such loops above 16 input bits.
  - Qubit reuse: 36–41% fewer qubits on the oracle study's family; `qarm_exec.py --qpu` builds oracles this way.
  - Oracles are cached in the process, and across processes with `QARM_ORACLE_CACHE`.
  - An oracle that cannot be built, or a backend that fails, is a decline (`W0 = 0`, the classical path answers)
    rather than a stopped program; `--strict` keeps the old behaviour.
  - The oracle study (`docs/qarm_oracle_study.md`, `bench/qarm_oracles/`).
- **Benchmarks against CUDA-Q on a CPU** (`bench/`): five workloads, cross-checked; see
  [Benchmarks](benchmarks.md).

## v1.3.0 (2026-11-29), QISA 1.3

- **`QDCIRC`**: dynamic circuits with mid-circuit `MEASURE`, `RESET` and gates conditioned on up to 8 classical bits
  (`QARM_IF`); the Dynamic profile. On IBM as OpenQASM 3 dynamic circuits; on simulators as trajectories.
- `examples/qarm/feedforward.c`: teleportation and a repetition code.

## The ISA versions

| Tag | Date | Added |
| --- | --- | --- |
| `isa-v1.0` | 2026-11-28 | 22 instructions in five profiles (Core, Oracle, Variational, Circuit, Async); AArch64 and x86-64 packets; `qarm_isa.h`; conformance |
| `isa-v1.1` | 2026-11-28 | `QEVOLVE`, the Dynamics profile |
| `isa-v1.2` | 2026-11-28 | `QLINDBLAD`, the Open profile; qDRIFT on QPUs |
| `isa-v1.3` | 2026-11-29 | `QDCIRC`, the Dynamic profile |
| `isa-v1.4` | 2026-12-02 | `PARITY`, the Parity profile |

The tag `arm-baseline` (2026-11-20) marks the quantum CPU before the ISA layer: Grover with compiled C predicates and
the exact sparse simulator.
