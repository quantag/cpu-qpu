QNative for iOS (__VERSION__)
=====================================================================

libqarm, the QISA runtime, as a static library for iOS apps and games, with the QNative functions in it:
random numbers, circuits, energies, VQE, time evolution and QAOA, computed on the device.

    QNative.xcframework/
      ios-arm64/                        iPhone and iPad
      ios-arm64_x86_64-simulator/       the simulator, on Apple silicon and Intel Macs
        libqarm.a                       the library
        Headers/QNative/                qnative_core.h (the functions), qarm_lib.h, qarm_rt.h, qarm_isa.h (the runtime),
                                        and the module map: "import QNative" in Swift

iOS __IOS__ and newer. The library needs nothing but the system's own libraries, and only its interface is
visible to your app: the functions of the headers.

Use it
------
In Xcode: drag QNative.xcframework into the project, and under the target's General > Frameworks, Libraries,
and Embedded Content leave it as "Do Not Embed" (it is a static library, linked into the app).

    Swift:        import QNative
    C, Obj-C:     #include <QNative/qnative_core.h>

    qn_init("MyApp", NULL, NULL);                                   /* once */
    qn_cell circuit = {QN_TEXT, 0, "h 0; cx 0 1"}, shots = {QN_NUM, 1000, NULL};
    qn_arg a0 = {&circuit, 1, 1, 0}, a1 = {&shots, 1, 1, 0};
    const qn_arg *args[QN_MAX_ARGS] = {&a0, &a1};
    qn_result r;
    if (qn_call(QN_F_COUNTS, args, &r)) { /* r.rows rows of (outcome, count) */ }
    qn_free(&r);

In Unity: add QNative.xcframework to the project as an iOS plugin, and declare the functions with
[DllImport("__Internal")].

In Flutter: add the framework to the Runner target in Xcode, and reach the functions with
DynamicLibrary.process() (dart:ffi).

What is in it
-------------
The backends "exact" and "simulator": everything runs on the device, with no network. A circuit of n qubits
needs 16 bytes times 2 to the power n of memory (20 qubits: 16 MB; 24 qubits: 270 MB), on one core.
The backend "ibm" is not in this build: IBM Quantum is reached from a server of yours, not from an app,
since an API key cannot be kept secret in an app.

Built from https://github.com/quantag/cpu-qpu (Apache-2.0) with __XCODE__. The documentation:

    https://quantag.github.io/cpu-qpu/runtimes/ios.html
