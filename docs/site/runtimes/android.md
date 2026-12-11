# Android

libqarm as a native library for Android apps and games: `libqarm.so` for each ABI, with the QNative functions in
it. Circuits, energies, VQE, time evolution and QAOA are computed on the device, with no network and no account.

```c
#include "qnative_core.h"

qn_init("MyApp", NULL, NULL);                                   /* once */

qn_cell circuit = {QN_TEXT, 0, "h 0; cx 0 1"}, shots = {QN_NUM, 1000, NULL};
qn_arg a0 = {&circuit, 1, 1, 0}, a1 = {&shots, 1, 1, 0};
const qn_arg *args[QN_MAX_ARGS] = {&a0, &a1};

qn_result r;
if (qn_call(QN_F_COUNTS, args, &r))                             /* a Bell pair, 1000 times */
    for (int i = 0; i < r.rows; i++) printf("%s %g\n", r.c[2 * i].text, r.c[2 * i + 1].num);
qn_free(&r);
```

It is the library and its C headers. A wrapper for Kotlin or Java is not part of it yet: an app reaches the
functions from its own native code, from Unity, or from Flutter.

## Download

`qnative-android.zip`, from the [latest release](https://github.com/quantag/cpu-qpu/releases/latest) (in releases
from v1.7.0 on):

| in the package | what it is |
| --- | --- |
| `jniLibs/arm64-v8a/libqarm.so` | 64-bit ARM: today's phones and tablets |
| `jniLibs/armeabi-v7a/libqarm.so` | 32-bit ARM: older devices |
| `jniLibs/x86_64/libqarm.so` | the emulator, Chromebooks |
| `include/` | the C headers: `qnative_core.h` (the functions), `qarm_lib.h` and `qarm_rt.h` (the runtime) |
| `check/<abi>/qnative_check` | a program that calls every function and checks the results |

- **Android 5.0 (API level 21) and newer.**
- **Nothing else to ship.** A library needs only Android's own `libc`, `libm` and `libdl`; OpenMP's runtime is
  inside it. Each is 0.5 to 0.7 MB.
- **16 KB pages.** The libraries are aligned for devices with 16 KB memory pages, which Google Play asks of apps
  for Android 15 and newer.

## Add it to a project

**An app whose own native code calls it (Gradle and CMake).** Put the libraries beside your native sources, not in
`jniLibs`, and name the one of the ABI being built as an imported library. Gradle packages what CMake imports:

```cmake
add_library(qarm SHARED IMPORTED)
set_target_properties(qarm PROPERTIES
    IMPORTED_LOCATION ${CMAKE_CURRENT_SOURCE_DIR}/qnative/${ANDROID_ABI}/libqarm.so)
target_include_directories(mylib PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/qnative/include)
target_link_libraries(mylib PRIVATE qarm)
```

From Kotlin or Java, the functions are reached through JNI functions of your own in `mylib`.

**An app that loads it at run time.** Copy the folders of `jniLibs/` into `app/src/main/jniLibs/`. Gradle packages
them.

**Unity.** Add each `libqarm.so` to the project as an Android plugin for its CPU, and declare the functions you
call with `[DllImport("qarm")]`.

**Flutter.** Copy `jniLibs/` into `android/app/src/main/jniLibs/` and open the library with
`DynamicLibrary.open("libqarm.so")` (`dart:ffi`).

CI runs the library itself on Android, with the check program below. A Gradle, Unity or Flutter project is not
built there.

## The functions

The library has the [QNative functions](../functions/overview.md) of the Excel add-in, the PostgreSQL extension
the JavaScript module and the [iOS library](ios.md): the same core, so the same arguments, defaults, limits and results. An app calls them
in C with `qn_call`:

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

```c
/* the lowest energy of a Hamiltonian of two qubits: the energy, then the two angles */
qn_cell h = {QN_TEXT, 0, "ZZ 1; XI 0.5; IX 0.5"}, a = {QN_TEXT, 0, "ry 0 p0; ry 1 p1; cx 0 1"};
qn_arg a0 = {&h, 1, 1, 0}, a1 = {&a, 1, 1, 0};
const qn_arg *args[QN_MAX_ARGS] = {&a0, &a1};
qn_result r;
if (qn_call(QN_F_VQE, args, &r)) printf("%f at (%f, %f)\n", r.c[0].num, r.c[1].num, r.c[2].num);
else printf("%s\n", r.error);
qn_free(&r);                                                    /* -1.414214 at (1.570796, -2.356194) */
```

The library also has libqarm's own interface, `qarm_lib.h`: circuits, VQE and time evolution as C tables, and the
settings (`qarm_lib_set("QARM_SEED", "7")`). See [libqarm](libqarm.md#as-a-shared-library-for-other-languages).

## Check it on a device

The package has a program that calls every function and checks its result. With a device or an emulator on `adb`,
push the library and the program of the device's ABI, and run it:

```
adb push jniLibs/arm64-v8a/libqarm.so check/arm64-v8a/qnative_check /data/local/tmp/
adb shell "cd /data/local/tmp && chmod 755 qnative_check && LD_LIBRARY_PATH=. ./qnative_check"
```

```
ok   the library: libqarm 1.0.0, QISA 1.4, 64-bit, backend exact
ok   QNATIVE: QNative for Android 1.1 (libqarm 1.0.0, QISA 1.4); backend exact: exact results on this computer; config: none
ok   QRAND: 2 x 3 numbers from 0 to 1
ok   QCOUNTS: a Bell pair: 00 512, 11 488
ok   QCOUNTS on the simulator: GHZ on 18 qubits: all 0 212, all 1 188
ok   QENERGY: H2: -1.137306 Ha
ok   QVQE: -1.414214 at (1.5708, -2.3562)
ok   QEVOLVE: <Z> = 1.0000, 0.8776, 0.5403
ok   QAOA: the cut 1010, cost -4, in 51% of the shots
ok   a wrong circuit is refused: circuit: unknown gate "hh" (x y z h s sdg t tdg sx rx ry rz cx cz swap ccx)
ok   the ibm backend is refused: QCIRC refused: ibm: libqarm was built without libcurl or another HTTP client (QARM_NO_CURL): no ibm backend
PASS
```

## Backends

| backend | on Android |
| --- | --- |
| `exact` | on the device, with exact results. The default |
| `simulator` | on the device, with measurements sampled as on a quantum computer |
| `ibm` | not in this build |

An app is not the place for an IBM Quantum API key: whoever has the app can read it. To use a quantum computer from
an app, call a server of yours, and let the server call IBM with [libqarm](libqarm.md) or the
[PostgreSQL extension](postgres.md).

## What to know

- **Memory.** A circuit of n qubits needs 16 bytes × 2ⁿ for its state: 16 MB for 20 qubits, 270 MB for 24, which
  is the limit. A phone gives an app less memory than a computer does, so keep circuits small.
- **Time.** The state is computed on all the cores of the device. A long call, such as `QAOA` with 16 variables
  or more, takes seconds or longer: make it on a background thread, not on the UI thread.
- **One call at a time.** The functions keep their working memory between calls, so they are not to be called
  from two threads at once.
- **No files.** The library reads no configuration file unless you name one (`qarm_lib_set("QARM_CONFIG", path)`),
  and writes none.

## How it is built and tested

`packaging/build_android.py` builds every ABI with the Android NDK and CMake (`bindings/android`), and makes the
package. `tests/test_android.py` then checks, in CI on every change:

| check | what it shows |
| --- | --- |
| each `libqarm.so` of the package | its name inside is `libqarm.so`; it needs only `libc`, `libm`, `libdl`; it exports the runtime's functions and the core's six, and nothing else; the 64-bit ones are aligned to 16 KB |
| the check program, built static, for each ABI | every function gives its result on 64-bit ARM and 32-bit ARM (under `qemu-user`) and on x86-64 |
| the package on Android itself, in emulators | the library loads and passes on Android 15, on Android 15 with 16 KB pages, and on Android 5.0 |

The emulators are x86-64. On ARM the libraries have run under `qemu-user`, not on a physical phone yet: the check
program above is how to do that with one.

## Build it

With the Android NDK and CMake (CI builds with NDK r30):

```
ANDROID_NDK_HOME=/path/to/ndk python3 packaging/build_android.py --out dist       # dist/qnative-android.zip
```

or one ABI by hand:

```
cmake -S bindings/android -B build -DCMAKE_BUILD_TYPE=Release \
      -DCMAKE_TOOLCHAIN_FILE=$ANDROID_NDK_HOME/build/cmake/android.toolchain.cmake \
      -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-21 -DANDROID_SUPPORT_FLEXIBLE_PAGE_SIZES=ON
cmake --build build                                                             # build/libqarm/libqarm.so
```

## Files

| file | contents |
| --- | --- |
| `bindings/android/CMakeLists.txt` | the library with the QNative functions in it, and the check program |
| `bindings/core/check.c` | the check program |
| `packaging/build_android.py` | every ABI, and the package |
| `tests/test_android.py` | the test |
| `.github/workflows/android.yml` | the build and the emulators in CI |
