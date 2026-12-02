# QDMI headers (vendored)

The C headers of the Quantum Device Management Interface (QDMI), the hardware-software interface of the Munich
Quantum Software Stack: <https://github.com/Munich-Quantum-Software-Stack/QDMI>, commit `3d8c6681730bbb4d71d6cba4d8491bb5b1623402` (27 November
2026), client ABI 1.4.0. Unmodified; licensed under the Apache License 2.0 with LLVM Exceptions (`LICENSE`).

libqarm's `qdmi` backend (`../qarm_qdmi.c`) is a QDMI client: it includes `client.h` for the types and constants,
and loads a QDMI driver library at run time, so libqarm builds without QDMI installed. `device.h` is used only by
the test device, `tests/qdmi_test_device.c`.
