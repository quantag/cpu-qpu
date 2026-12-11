# libqarm: the native runtime

`qarm_exec.py` and QEMU emulate a CPU. **libqarm** (`runtime/libqarm`, C) is the other way to run the same source:
the program runs natively, at full speed, on any CPU (Apple Silicon, x86-64, ARM Linux, Windows), and its quantum
calls go to a C runtime that talks to the QPU itself, with no Python at run time. libqarm is also the coprocessor
behind the QEMU plugin.

## Build

```
$ cc -O2 -DQARM_RUNTIME -iquote include -iquote runtime/libqarm/qdmi examples/qarm/h2_vqe.c runtime/libqarm/*.c \
     -o h2_vqe -lcurl -lm -ldl
$ ./h2_vqe                                              # exact, native
$ QARM_CONFIG=config.json ./h2_vqe                      # config.json's backend: an IBM device, or one behind QDMI
$ QARM_CONFIG=config.json QARM_BACKEND=simulator ./h2_vqe
```

With CMake: `cmake -S runtime/libqarm -B build/libqarm && cmake --build build/libqarm`, then link the `qarm`
target (it defines `QARM_RUNTIME`). OpenMP is turned on when the compiler has OpenMP 3.0; with MSVC (Visual Studio
2019 16.9 and newer) it is `/openmp:llvm`, which needs `libomp140.x86_64.dll` from Visual Studio or its redistributable.

- **Without libcurl**, add `-DQARM_NO_CURL`: the `ibm` backend is then absent, and `qdmi` and `qrmi` still work.
- **On Windows** the `ibm` backend uses WinHTTP, part of Windows: link `winhttp` (CMake does). `-DQARM_USE_CURL`
  selects libcurl there instead.
- **`qdmi`** and **`qrmi`** need nothing at build time (`-ldl` on Linux before glibc 2.34): the QDMI driver and
  QRMI's library are loaded at run time.

## Environment

| Variable | Meaning |
| --- | --- |
| `QARM_CONFIG` | a config file in `config.json`'s format; without it, no config is read and nothing goes to a QPU |
| `QARM_BACKEND` | overrides the file's `"backend"`: `exact`, `simulator`, `ibm`, `qdmi`, `qrmi` |
| `QARM_SEED` | makes the `simulator` backend repeatable |
| `QARM_SV_CACHE_MB` | memory for the kept Hamiltonian factors of the state vector (default 1024) |
| `OMP_NUM_THREADS` | threads of the state vector |

A program can also set these itself with `qarm_lib_set(name, value)`, which takes precedence over the environment.
This is the way to set them from a language runtime, or from a DLL whose C runtime cannot see the host's
environment.

## As a shared library, for other languages

CMake builds libqarm a second time as a shared library: `qarm.dll` (with its import library `qarm_imp.lib`),
`libqarm.so` or `libqarm.dylib`. Its interface is `include/qarm_lib.h`: the `qarm_rt_*` functions and
`qarm_lib_*` (version, settings, reports to a callback). Its data are the tables of `qarm_isa.h`, with the layouts
the specification fixes. It exports nothing else. `bindings/` has a binding and a demo for each of Python
(ctypes, one file), C# (P/Invoke) and Rust (a crate):

```python
import libqarm
q = libqarm.Library()                                         # QARM_LIB, or found beside it / in the installation
print(q.counts(2, [("h", 0), ("cx", 0, 1)], shots=1000))      # {'00': 507, '11': 493}
q.set("QARM_BACKEND", "simulator")
```

The Linux tarball has `libqarm.so` in `lib/qarm`, and the Windows zip has `qarm.dll` there, both with the bindings
in `share/qarm/bindings`. `tests/test_libqarm_shared.py` checks the exports, a C program, and the three bindings
(VQE to −1.137306 Ha) on Linux, macOS and Windows.

## In JavaScript: WebAssembly

`bindings/js` has libqarm compiled to WebAssembly (with wasi-sdk), for browsers and Node.js: an ES module with the
QNative functions of Excel and PostgreSQL (`q.QCOUNTS("h 0; cx 0 1", 1000)`) and the API of the Python binding, and
no native library. It runs the exact and simulator backends; IBM Quantum and QDMI need the native library. The
[Playground](../playground.md) runs it in this site. See [WebAssembly](webassembly.md).

```js
import { Library, Hamiltonian, Ansatz } from "./libqarm.js";
const q = await Library.load();
console.log(q.counts(2, [["h", 0], ["cx", 0, 1]], { shots: 1000 }));   // { '00': 507, '11': 493 }
```

`tests/test_js.py` rebuilds the module, checks that it equals the committed `bindings/js/libqarm.wasm`, and runs the
binding's checks in Node.js.

## On Android

`bindings/android` builds `libqarm.so` for Android's ABIs (arm64-v8a, armeabi-v7a, x86_64) with the QNative
functions in it, for apps and games: everything is computed on the device. It has the exact and simulator
backends. See [Android](android.md).

## On iOS

`bindings/ios` builds libqarm as a static library for iPhone, iPad and the simulator, with the QNative functions in
it, packaged as `QNative.xcframework` with a module map for Swift. It has the exact and simulator backends. See
[iOS](ios.md).

## In Excel

`bindings/excel` builds `qnative.xll`, an add-in for 64-bit Excel on Windows with libqarm linked into it. It adds
worksheet functions such as `=QRAND()`, `=QCOUNTS("h 0; cx 0 1", 1000)` and `=QVQE(...)`. See
[Excel add-in](excel.md).

## In PostgreSQL

`bindings/postgres` builds the extension `qnative`: the same functions in SQL, such as
`SELECT * FROM qcounts('h 0; cx 0 1', 1000)`. The Excel add-in and the extension are two adapters of one core,
`bindings/core`, so a function has the same name, arguments and results in both, and in JavaScript. See
[PostgreSQL extension](postgres.md).

## Sources

| File | Contents |
| --- | --- |
| `qarm_rt.c` | the entry points (`qarm_rt_*`), the backend choice, the instructions' checks |
| `qarm_sim.c` | `exact` and `simulator`: VQE, circuits, dynamic circuits, evolution, on `qarm_sv.h` |
| `qarm_search.c` | the oracle instructions on a reversible oracle (run under QEMU with the helper) |
| `qarm_target.c` | the device compiler: placement, routing, gate sets ([The device compiler](transpiler.md)) |
| `qarm_resynth.c` | two-qubit block resynthesis with the fewest CZ |
| `qarm_ibm.c` | the IBM Quantum REST client (over libcurl) |
| `qarm_qdmi.c` | the QDMI client |
| `qarm_qrmi.c` | the QRMI client |
| `qarm_json.c` | a small JSON reader and writer |
| `qdmi/` | QDMI's headers, vendored (Apache-2.0 with LLVM exception) |

## What it runs

| Profile | In a native build | Under QEMU |
| --- | --- | --- |
| Core, Circuit, Dynamic, Parity, Variational, Dynamics, Open, Async | yes | yes |
| Oracle (`QSEARCH`, `QMIN` ...) | classical: the oracle builder is Python, and a native build has no helper | yes, with the helper |

A native `QSEARCH` would need the oracle compiled at build time into a file next to the binary.

## The `ibm` backend, step by step

1. **Sign in.** Exchange `ibm_token` (or `env:VAR`) for a bearer token at IBM Cloud IAM, and find the CRN of
   `instance` by name with IBM Cloud Global Search; a CRN can also be given directly. The CRN's region picks the
   API: `eu-de.quantum.cloud.ibm.com` for European devices such as Aachen.
2. **Read the device:** its configuration and properties. Only the CZ gate set is supported: Heron devices such as
   Fez, Torino, Aachen, Marrakesh and Kingston.
3. **Compile in C** to ISA circuits: the device's own gates, on connected qubits
   ([The device compiler](transpiler.md)). Readout calibration measures the physical qubits the batch's circuits end
   on.
4. **Send one job per batch.** Each `QEXPECTN` batch is one Sampler job: OpenQASM 3 on physical qubits
   (`cz $12, $13;`), with every parameter vector and measurement basis, plus the two readout calibration circuits.
5. **Wait asynchronously.** The job's state is polled (`poll_seconds`, default 5). The samples are read from
   `data.c.samples` and readout corrected.
6. **Sessions.** `qarm_session(1)` opens an IBM session. The Open Plan refuses sessions; then each job queues on its
   own, and the report says so.

## The `qdmi` backend

QDMI, the Quantum Device Management Interface
([github.com/Munich-Quantum-Software-Stack/QDMI](https://github.com/Munich-Quantum-Software-Stack/QDMI)), is the C
interface between quantum software and devices in the Munich Quantum Software Stack. libqarm is a QDMI client:

1. **Load the driver** named in the config at run time (`dlopen`, `LoadLibrary` on Windows) and check its client
   ABI (1.x).
2. **Open a session:** set the token, if one is given, and pick the device by name or ID.
3. **Read the device:** its sites, the coupling map (none means every pair), the operations, their fidelities per
   coupler and per site's measurement, and its program formats.
4. **Compile** with the same compiler as for IBM, to the device's native gates: CZ or CX with rz and one of sx, ry or
   rx. Output is OpenQASM 3 on physical qubits (`$index`), or OpenQASM 2 on `q[n]` when the device takes only that.
   Dynamic circuits need OpenQASM 3; on an OpenQASM-2-only device they are refused with the reason.
5. **Submit** a `QEXPECTN` batch, with its two readout calibrations, as one job of several programs, polled
   asynchronously.

```json
{ "backend": "qdmi",
  "options": { "driver": "/opt/mqss/lib/libqdmi_driver.so", "device": "...", "token": "env:QDMI_TOKEN" } }
```

The options are listed in [Configuration](../reference/configuration.md#qdmi). `tests/test_qdmi.py` builds QDMI's own
example driver and runs five device variants through it (grids in cz/rz/sx and cx/ry, a line in cz/rx, an
OpenQASM-2-only grid, all pairs coupled). It has not run on a production QDMI device yet.

## The `qrmi` backend

QRMI, the Quantum Resource Management Interface
([github.com/qiskit-community/qrmi](https://github.com/qiskit-community/qrmi)), is what HPC centres use to schedule
QPUs with Slurm: a job asks for a QPU as it asks for a GPU, and QRMI's plugin hands the job the resource and its
session. libqarm is a QRMI client:

1. **Load QRMI's C library** at run time (`dlopen`, `LoadLibrary` on Windows) and check it has the calls libqarm
   needs. libqarm builds without it.
2. **Create the resource** from the config's settings or from the environment, and **read the device** with
   `qrmi_resource_target`: IBM's configuration and properties.
3. **Acquire it once per program**, an IBM session, unless the job already holds one
   (`QRMI_JOB_ACQUISITION_TOKEN`). Every circuit of the program runs in that session; libqarm releases what it
   acquired when the program exits, and leaves the job's own session to the job.
4. **Compile** with the same compiler as for IBM ([The device compiler](transpiler.md)).
5. **Run each batch as one QRMI task**: a Qiskit Sampler V2 payload of OpenQASM 3 circuits on physical qubits. A
   `QEXPECTN` batch with its two readout calibrations is one task, polled asynchronously.

```json
{ "backend": "qrmi",
  "options": { "library": "/opt/qrmi/lib/libqrmi.so", "resource": "ibm_kingston",
               "type": "ibm-quantum-compute-service",
               "settings": { "QRMI_IBM_QCS_ENDPOINT": "https://quantum.cloud.ibm.com/api/v1",
                             "QRMI_IBM_QCS_IAM_ENDPOINT": "https://iam.cloud.ibm.com",
                             "QRMI_IBM_QCS_IAM_APIKEY": "env:IBM_API_KEY",
                             "QRMI_IBM_QCS_SERVICE_CRN": "crn:v1:bluemix:public:quantum-computing:..." } } }
```

In a Slurm job with QRMI's plugin the job already knows its QPU, and `"options": { "library": ... }` is enough:
libqarm takes the resource from `QRMI_JOB_QPU_RESOURCES` and `QRMI_JOB_QPU_TYPES`, and QRMI reads its settings from
the environment.

The options are listed in [Configuration](../reference/configuration.md#qrmi), and `README-qrmi.md` in the
repository has the quick start. `tests/test_qrmi.py` runs QRMI's own C library (0.28.1) against
`tests/ibm_mock.py`: circuits, dynamic circuits, routing, H₂'s VQE, a Slurm job's environment, and the errors.

- It has not run on a real QPU through QRMI yet, nor inside a real Slurm cluster.
- It takes QRMI's IBM resource types (`ibm-quantum-compute-service`, `ibm-quantum-system`). The other types take
  other payloads and are refused with the reason.
- libqarm declares the few structures it passes to QRMI as QRMI 0.28 lays them out.

## Tests

`tests/test_libqarm.py`, against `tests/ibm_mock.py`, a local stand-in for IBM's REST API with the real
configuration and properties of `ibm_fez`:

| Test | Result |
| --- | --- |
| native exact vs the plain build | the same output; every operation on 3 qubits to 1e-9 |
| simulator, 20000 shots | within 2 standard errors of exact |
| `ibm` via the mock, ideal, 3 qubits | ISA circuits with a SWAP, within 1 standard error |
| `ibm` via the mock, Fez's errors, H₂ | −1.1330 Ha (+4.3 mHa), 5 jobs in a session |
| the async program on the mock | polls the job while it is queued and running |

The mock is no proof that IBM's service accepts the same requests: that takes a run on a real device.
