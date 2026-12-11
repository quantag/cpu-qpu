# iOS

libqarm as a static library for iOS apps and games: `QNative.xcframework`, for iPhone, iPad and the simulator,
with the QNative functions in it. Circuits, energies, VQE, time evolution and QAOA are computed on the device, with
no network and no account.

```c
#include <QNative/qnative_core.h>

qn_init("MyApp", NULL, NULL);                                   /* once */

qn_cell circuit = {QN_TEXT, 0, "h 0; cx 0 1"}, shots = {QN_NUM, 1000, NULL};
qn_arg a0 = {&circuit, 1, 1, 0}, a1 = {&shots, 1, 1, 0};
const qn_arg *args[QN_MAX_ARGS] = {&a0, &a1};

qn_result r;
if (qn_call(QN_F_COUNTS, args, &r))                             /* a Bell pair, 1000 times */
    for (int i = 0; i < r.rows; i++) printf("%s %g\n", r.c[2 * i].text, r.c[2 * i + 1].num);
qn_free(&r);
```

It is the library, its C headers and a module map, so Swift can `import QNative`. A Swift API of its own is not
part of it yet: Swift calls the C functions.

## Download

`qnative-ios.zip`, from the [latest release](https://github.com/quantag/cpu-qpu/releases/latest) (in releases
from v1.7.0 on):

| in `QNative.xcframework` | what it is |
| --- | --- |
| `ios-arm64/libqarm.a` | iPhone and iPad |
| `ios-arm64_x86_64-simulator/libqarm.a` | the simulator, on Apple silicon and Intel Macs |
| `Headers/QNative/` in each | `qnative_core.h` (the functions), `qarm_lib.h`, `qarm_rt.h`, `qarm_isa.h` (the runtime), and `module.modulemap` |

- **iOS 13 and newer.** The simulator on Apple silicon begins with iOS 14. The device's library is 0.3 MB.
- **Nothing else to ship.** The library is static: it is linked into the app, and needs only the system's own
  libraries.
- **Only its interface is visible.** Every object of the library is linked into one, in which only the functions
  of the headers are visible. Nothing of libqarm's insides can clash with a name of your app or of another
  library.

## Add it to a project

**Xcode.** Drag `QNative.xcframework` into the project. Under the target's General > Frameworks, Libraries, and
Embedded Content, leave it as "Do Not Embed": a static library is linked, not embedded.

- Swift: `import QNative`.
- C and Objective-C: `#include <QNative/qnative_core.h>`.

**Unity.** Add `QNative.xcframework` to the project as an iOS plugin, and declare the functions you call with
`[DllImport("__Internal")]`, as for any static library on iOS.

CI builds a C program and a Swift program against the package and runs them in the simulator. An Xcode project
and a Unity project are not built there.

## The functions

The library has the [QNative functions](../functions/overview.md) of the Excel add-in, the PostgreSQL extension,
the JavaScript module and the [Android library](android.md): the same core, so the same arguments, defaults,
limits and results. An app calls them with `qn_call`:

| function | `qn_call`'s first argument | its page |
| --- | --- | --- |
| `QNATIVE([backend])` | `QN_F_NATIVE` | [QNATIVE](../functions/qnative.md) |
| `QRAND([rows], [columns], [backend])` | `QN_F_RAND` | [QRAND](../functions/qrand.md) |
| `QCOUNTS(circuit, [shots], [backend], [outcomes])` | `QN_F_COUNTS` | [QCOUNTS](../functions/qcounts.md) |
| `QENERGY(hamiltonian, ansatz, parameters, [shots], [backend])` | `QN_F_ENERGY` | [QENERGY](../functions/qenergy.md) |
| `QVQE(hamiltonian, ansatz, [start], [backend], [iterations])` | `QN_F_VQE` | [QVQE](../functions/qvqe.md) |
| `QEVOLVE(hamiltonian, observable, times, [initial], [accuracy], [backend])` | `QN_F_EVOLVE` | [QEVOLVE](../functions/qevolve.md) |
| `QAOA(cost, [layers], [shots], [backend], [iterations])` | `QN_F_QAOA` | [QAOA](../functions/qaoa.md) |

- **An argument** is a `qn_arg`: one value or a grid of them, row by row. A value is a `qn_cell`: a number
  (`QN_NUM`) or a text (`QN_TEXT`). An argument that is left out is `NULL`.
- **The result** is a `qn_result`: `rows` × `cols` values in `c`, row by row. When `qn_call` returns 0, `error` has
  the reason. `qn_free` frees it either way.
- Circuits, Hamiltonians and costs are text, such as `"h 0; cx 0 1"`:
  [Circuits and Hamiltonians](../functions/language.md).

The library also has libqarm's own interface, `qarm_lib.h`: circuits, VQE and time evolution as C tables, and the
settings (`qarm_lib_set("QARM_SEED", "7")`). See [libqarm](libqarm.md#as-a-shared-library-for-other-languages).

## From Swift

The C functions are in the module `QNative`. A small function of your own turns Swift values into the core's
values and back; `bindings/ios/check.swift` has one, which CI runs in the simulator:

```swift
import Foundation
import QNative

/// One QNative function with text and number arguments: the result's values row by row, or the reason it failed.
func qnative(_ function: Int, _ arguments: [Any?]) -> (values: [Any], rows: Int, error: String?) {
    var texts: [UnsafeMutablePointer<CChar>?] = []
    var cells = [qn_cell](repeating: qn_cell(), count: arguments.count)
    for (i, a) in arguments.enumerated() {
        if let s = a as? String {
            let p = strdup(s)
            texts.append(p)
            cells[i] = qn_cell(kind: Int32(QN_TEXT), num: 0, text: UnsafePointer(p))
        } else if let v = a as? Double {
            cells[i] = qn_cell(kind: Int32(QN_NUM), num: v, text: nil)
        }
    }
    defer { texts.forEach { free($0) } }
    var result = qn_result()
    let ok: Int32 = cells.withUnsafeBufferPointer { c in
        var args = [qn_arg](repeating: qn_arg(), count: Int(QN_MAX_ARGS))
        for i in 0..<arguments.count where arguments[i] != nil {
            args[i] = qn_arg(c: c.baseAddress! + i, rows: 1, cols: 1, grid: 0)
        }
        return args.withUnsafeBufferPointer { a in
            let pointers: [UnsafePointer<qn_arg>?] = (0..<Int(QN_MAX_ARGS)).map { $0 < arguments.count && arguments[$0] != nil ? a.baseAddress! + $0 : nil }
            return qn_call(Int32(function), pointers, &result)
        }
    }
    defer { qn_free(&result) }
    if ok == 0 {
        let reason = withUnsafeBytes(of: &result.error) { String(cString: $0.bindMemory(to: CChar.self).baseAddress!) }
        return ([], 0, reason)
    }
    var values: [Any] = []
    for i in 0..<Int(result.rows * result.cols) {
        let cell = result.c[i]
        values.append(cell.kind == Int32(QN_TEXT) ? String(cString: cell.text) as Any : cell.num as Any)
    }
    return (values, Int(result.rows), nil)
}

qn_init("MyApp", nil, nil)                                                    // once
let counts = qnative(QN_F_COUNTS, ["h 0; cx 0 1", 1000.0])                    // ["00", 484.0, "11", 516.0]
let vqe = qnative(QN_F_VQE, ["ZZ 1; XI 0.5; IX 0.5", "ry 0 p0; ry 1 p1; cx 0 1"])   // [-1.414214, 1.570796, -2.356194]
```

## Backends

| backend | on iOS |
| --- | --- |
| `exact` | on the device, with exact results. The default |
| `simulator` | on the device, with measurements sampled as on a quantum computer |
| `ibm` | not in this build |

An app is not the place for an IBM Quantum API key: whoever has the app can read it. To use a quantum computer from
an app, call a server of yours, and let the server call IBM with [libqarm](libqarm.md) or the
[PostgreSQL extension](postgres.md).

## What to know

- **Memory.** A circuit of n qubits needs 16 bytes × 2ⁿ for its state: 16 MB for 20 qubits, 270 MB for 24, which
  is the limit. iOS ends an app that takes too much memory, so keep circuits small.
- **Time.** The state is computed on one core: Apple's compiler has no OpenMP. A long call, such as `QAOA` with 16
  variables or more, takes seconds or longer: make it off the main thread.
- **One call at a time.** The functions keep their working memory between calls, so they are not to be called
  from two threads at once.
- **No files.** The library reads no configuration file unless you name one (`qarm_lib_set("QARM_CONFIG", path)`),
  and writes none.

## How it is built and tested

`packaging/build_ios.py` builds the device's and the simulator's libraries with Xcode and CMake (`bindings/ios`),
links each into one object with only the interface visible, and makes the XCFramework and the package.
`tests/test_ios.py` then checks, in CI on every change:

| check | what it shows |
| --- | --- |
| each `libqarm.a` of the package | its architectures; built for iOS or for the simulator, from iOS 13 on; only the interface's names are visible; it needs only the system's libraries |
| the check program (`bindings/core/check.c`), against the package | it links for the device; in the simulator every function gives its result |
| `bindings/ios/check.swift`, against the package | `import QNative` works from the module map; the functions give their results from Swift, in the simulator |

CI does this on an Apple-silicon Mac, where the simulator runs the arm64 library, and on an Intel Mac, where it
runs the x86_64 one. The device's library is checked and linked, but not run: CI has no iPhone.

## Build it

On a Mac with Xcode and CMake:

```
python3 packaging/build_ios.py --out dist                 # dist/qnative-ios.zip
```

## Files

| file | contents |
| --- | --- |
| `bindings/ios/CMakeLists.txt` | the static library with the QNative functions in it |
| `bindings/ios/check.swift` | the functions from Swift |
| `bindings/core/check.c` | the check program, also Android's |
| `packaging/build_ios.py` | the slices, the XCFramework and the package |
| `tests/test_ios.py` | the test |
| `.github/workflows/ios.yml` | the build and the simulator in CI |
