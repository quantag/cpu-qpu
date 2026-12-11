QNative for Android (__VERSION__)
=====================================================================

libqarm, the QISA runtime, as a native library for Android apps and games, with the QNative functions in
it: random numbers, circuits, energies, VQE, time evolution and QAOA, computed on the device.

    jniLibs/arm64-v8a/libqarm.so        64-bit ARM: phones and tablets
    jniLibs/armeabi-v7a/libqarm.so      32-bit ARM: older devices
    jniLibs/x86_64/libqarm.so           the emulator, Chromebooks
    include/                            the C headers: qnative_core.h (the functions), qarm_lib.h, qarm_rt.h (the runtime)
    check/<abi>/qnative_check           a program that calls every function and checks the results

Android __API__ (API level __LEVEL__) and newer. The libraries need nothing but Android's own libc, libm and
libdl, and their segments are aligned for devices with 16 KB pages.

Use it
------
In an app (Gradle) whose own native code calls it: keep the libraries outside app/src/main/jniLibs/, name
libqarm.so in your CMakeLists.txt as an IMPORTED library, and link to it; Gradle then packages it. From
Kotlin or Java the functions are reached through JNI code of your own.

In an app that only loads it at run time: copy the folders of jniLibs/ into app/src/main/jniLibs/. Gradle
packages them.

In Unity: add each libqarm.so as an Android plugin for its CPU, and declare the functions with
[DllImport("qarm")].

In Flutter: copy jniLibs/ into android/app/src/main/jniLibs/ and open the library with
DynamicLibrary.open("libqarm.so") (dart:ffi).

    #include "qnative_core.h"

    qn_init("MyApp", NULL, NULL);                                   /* once */
    qn_cell circuit = {QN_TEXT, 0, "h 0; cx 0 1"}, shots = {QN_NUM, 1000, NULL};
    qn_arg a0 = {&circuit, 1, 1, 0}, a1 = {&shots, 1, 1, 0};
    const qn_arg *args[QN_MAX_ARGS] = {&a0, &a1};
    qn_result r;
    if (qn_call(QN_F_COUNTS, args, &r)) { /* r.rows rows of (outcome, count) */ }
    qn_free(&r);

Check it on a device
--------------------
With a device or an emulator connected (adb devices), for its ABI:

    adb push jniLibs/arm64-v8a/libqarm.so check/arm64-v8a/qnative_check /data/local/tmp/
    adb shell "cd /data/local/tmp && chmod 755 qnative_check && LD_LIBRARY_PATH=. ./qnative_check"

It prints a line for each function and PASS.

What is in it
-------------
The backends "exact" and "simulator": everything runs on the device, with no network. A circuit of n qubits
needs 16 bytes times 2 to the power n of memory (20 qubits: 16 MB; 24 qubits: 270 MB), on every core.
The backend "ibm" is not in this build: IBM Quantum is reached from a server of yours, not from an app,
since an API key cannot be kept secret in an app.

Built from https://github.com/quantag/cpu-qpu (Apache-2.0) with the Android NDK __NDK__. The documentation:

    https://quantag.github.io/cpu-qpu/runtimes/android.html
