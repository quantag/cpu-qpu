# libqarm from other languages

libqarm, the QISA runtime in C, is also built as a shared library. Any language that can call C can then
use it. Run circuits, get quantum random bytes, do VQE, time evolution and the oracle instructions on the
same backends as a QISA program: `exact`, `simulator`, `ibm` (IBM Quantum) and `qdmi` (a device behind QDMI).
At run time you need nothing but the library itself: no Python, no Qiskit.

| system | library | link with |
|---|---|---|
| Windows | `qarm.dll` | `qarm_imp.lib` (`qarm.lib` is the static library) |
| Linux | `libqarm.so` | `-lqarm` |
| macOS | `libqarm.dylib` | `-lqarm` |

Build it with CMake (it is built beside the static library), or take it from a release: `lib/qarm` in the
Linux tarball and in the Windows zip.

```
cmake -S runtime/libqarm -B build/libqarm -DCMAKE_BUILD_TYPE=Release
cmake --build build/libqarm --config Release
```

The interface is `include/qarm_lib.h`. Its functions are the `qarm_rt_*` of `qarm_rt.h` and a few `qarm_lib_*`
for the library itself. Its data are the tables of `qarm_isa.h`, whose layouts the QISA specification fixes
(`docs/qarm_isa.md`, section 5): a gate is 16 bytes, a Pauli term 24, an ansatz operation 32. Only those
functions are exported.

| | |
|---|---|
| `qarm_rt_circuit`, `qarm_rt_dcircuit` | a circuit's shots (QCIRC); with mid-circuit measurements, resets, conditions and parity (QDCIRC) |
| `qarm_rt_rand`, `qarm_rt_caps` | random bytes (QRAND, measured on a QPU); the runtime's capabilities (QCAPS) |
| `qarm_rt_load`, `_expect_n`, `_grad`, `_vsample`, `_submit`/`_poll`/`_wait`, `_session`, `_free` | VQE: energies in batches (one job each on a QPU), gradients, samples, asynchronous jobs |
| `qarm_rt_evolve`, `qarm_rt_lindblad` | time evolution with an error bound, closed and open systems |
| `qarm_rt_oracle_parse`, `_search`, `_min`, `_count`, `_period`, `_simon`, `_bv`, ... | the oracle instructions on an oracle from `tools/qarm_oracle.py` |
| `qarm_lib_version`, `qarm_lib_isa` | the library's version (1.0.0) and the QISA version it implements |
| `qarm_lib_set`, `qarm_lib_get`, `qarm_lib_backend` | settings, by their environment variables' names: `QARM_BACKEND`, `QARM_CONFIG`, `QARM_SEED`, ... |
| `qarm_lib_on_message`, `qarm_lib_last_message` | the runtime's reports (and the reasons it refuses a call) to your function instead of stderr |

The settings matter for a DLL. On Windows the library has its own C runtime, so a variable that a host sets in
its environment after starting, such as `os.environ` in Python, does not reach it. `qarm_lib_set` does.
`QARM_BACKEND` and `QARM_CONFIG` change only while no VQE problem is loaded. The library is not thread-safe, so
call it from one thread at a time.

## Python: `python/libqarm.py`

ctypes, one file, no dependencies. The library is found through `QARM_LIB`, then beside the file or in the
installation's `lib/qarm`, then in the system's paths.

```python
import libqarm
q = libqarm.Library()
print(q.version, q.isa, q.backend)                                 # 1.0.0 1.4 exact
print(q.counts(2, [("h", 0), ("cx", 0, 1)], shots=1000))           # {'00': 507, '11': 493}

h2 = libqarm.Hamiltonian(2, [("II", -1.0524), ("IZ", 0.3979), ("ZI", -0.3979), ("ZZ", -0.0113), ("XX", 0.1809)],
                         constant=0.7200)
with q.vqe(h2, libqarm.Ansatz(2, 1, [("ry", 0, 0), ("x", 1), ("cx", 0, 1)])) as v:
    print(v.energy([-2.9184]))                                     # (-1.1373..., 0.0)

q.set("QARM_BACKEND", "simulator")                                 # or "ibm" with q.set("QARM_CONFIG", "config.json")
q.on_message(print)                                                # the runtime's reports
```

## JavaScript: `js/`

libqarm compiled to WebAssembly, for browsers and Node.js 18+: an ES module (`libqarm.js`, `wasi.js`) and the
260 KB `libqarm.wasm`, with no native library and nothing to install. It has the QNative functions of Excel and
PostgreSQL too (`q.QCOUNTS("h 0; cx 0 1", 1000)`). It has the exact and simulator backends; IBM
Quantum and QDMI need the native library. `node bindings/js/examples/demo.mjs` runs the demo, and the documentation's
playground runs it in the browser. Details: `js/README.md`.

```js
import { Library } from "./libqarm.js";
const q = await Library.load();
console.log(q.counts(2, [["h", 0], ["cx", 0, 1]], { shots: 1000 }));   // { '00': 507, '11': 493 }
```

## Android: `android/`

libqarm as a native library for Android apps and games: `libqarm.so` for arm64-v8a, armeabi-v7a and x86_64, with
the QNative functions in it (`qn_call` of `core/qnative_core.h` beside the `qarm_rt_*` functions). It has the exact
and simulator backends: everything is computed on the device. `python3 packaging/build_android.py` builds every ABI
with the Android NDK and makes `qnative-android.zip`; `core/check.c` is a program that calls every function and checks
its result, for a device (`adb`). Details: the documentation's Android page.

## iOS: `ios/`

libqarm as a static library for iPhone, iPad and the simulator, with the QNative functions in it, packaged as
`QNative.xcframework` with its headers and a module map (`import QNative` in Swift). Only the library's interface
is visible in it. It has the exact and simulator backends: everything is computed on the device.
`python3 packaging/build_ios.py` builds it on a Mac with Xcode and makes `qnative-ios.zip`; `check.swift` calls
the functions from Swift. Details: the documentation's iOS page.

## C#: `csharp/`

`Qarm.cs` holds the binding (P/Invoke, .NET 6 or newer) and `Program.cs` is the demo: a Bell pair, QRAND, and H2
by VQE. `dotnet run --project bindings/csharp` runs it. The library goes beside the program, or `QARM_LIB` names
it.

```csharp
var q = new Quantag.Qarm.Runtime();
var bell = q.Counts(2, new[] { Gate.H(0), Gate.CX(0, 1) }, 1000);
using var vqe = q.Vqe(h2, new Ansatz(2, 1).RY(0, 0).X(1).CX(0, 1));
var (e, err) = vqe.Energy(new[] { -2.9184 });
```

## Rust: `rust/`

A crate named `qarm`, with no dependencies. `build.rs` links the library from `QARM_LIB_DIR`. On Windows, `qarm.dll`
must be on `PATH` at run time.

```
QARM_LIB_DIR=build/libqarm cargo run --example demo
```

## Excel: `excel/`

`qnative.xll` is an add-in for 64-bit Excel on Windows, with libqarm built in: `=QRAND()`,
`=QCOUNTS("h 0; cx 0 1", 1000)`, `=QENERGY(...)`, `=QVQE(...)`, `=QEVOLVE(...)` and `=QAOA(...)` in worksheet cells. Circuits and
Hamiltonians are ranges or text, and the backend is an argument. `QNative-demo.xlsx` is a demo workbook with
charts, and `examples/excel/QNative-usecases.xlsx` answers six business questions with `QAOA`. See [excel/README.md](excel/README.md).

## Excel on the web and on Mac: `excel-web/`

An Office add-in with the same functions as custom functions, with the same formulas (`=QCOUNTS("h 0; cx 0 1", 1000)`), running
libqarm in WebAssembly in the browser: for Excel on the web, on Mac, and on Windows without `qnative.xll`. Install it
from its `manifest.xml` (Upload My Add-in). See [excel-web/README.md](excel-web/README.md).

## PostgreSQL: `postgres/`

The extension `qnative` has the same functions in SQL: `SELECT * FROM qcounts('h 0; cx 0 1', 1000)`,
`SELECT qenergy(...)`, `SELECT * FROM qvqe(...)`, `SELECT (qaoa(i, j, w)).* FROM cost`. See [postgres/README.md](postgres/README.md).

## One core, an adapter for each host: `core/`

`core/qnative_core.c` has the QNative functions themselves (QNATIVE, QRAND, QCOUNTS, QENERGY, QVQE, QEVOLVE, QAOA): how
a circuit, a Hamiltonian and an ansatz are written, which backend a call runs on, the limits and the messages.
It knows no host. `excel/qnative_xll.c` and `postgres/qnative_pg.c` are adapters: each turns its host's values
into the core's (`qn_arg`), calls `qn_call`, and turns the result (`qn_result`) into what the host returns. A new
host is a new adapter; a new function is added to the core once and each adapter gives it its host's form.

## C and C++

`#include "qarm_lib.h"` and link the shared library. With CMake, use `target_link_libraries(prog qarm_shared)`,
which defines `QARM_DLL`. A QISA program in C built with `-DQARM_RUNTIME` also runs against the shared library:

```
cc -O2 -DQARM_RUNTIME -DQARM_DLL -iquote include examples/qarm/ghz.c -Lbuild/libqarm -lqarm -o ghz
```

`tests/test_libqarm_shared.py` checks the exports, the C program, and the Python, C# and Rust bindings, on Linux,
macOS and Windows.
