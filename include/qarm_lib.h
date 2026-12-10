/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * libqarm as a shared library: qarm.dll (Windows, import library qarm_imp.lib), libqarm.so (Linux),
 * libqarm.dylib (macOS). The QISA runtime in C, for programs in any language that can call C: Python (ctypes),
 * C# (P/Invoke), Rust, Go, Java (JNA, Panama), Julia, Excel, ... Bindings: bindings/ in the repository.
 *
 * The data are the tables of qarm_isa.h, whose layouts the specification fixes (docs/qarm_isa.md, section 5): a
 * circuit is an array of 16-byte qarm_gate; a Hamiltonian, qarm_pauli terms; an ansatz, qarm_op operations. The
 * functions are those of qarm_rt.h:
 *
 *   circuits      qarm_rt_circuit (QCIRC: shots of a circuit measured at the end), qarm_rt_dcircuit (QDCIRC: mid-
 *                 circuit measurements, resets, conditions, parity), qarm_rt_rand (QRAND), qarm_rt_caps (QCAPS)
 *   variational   qarm_rt_load a Hamiltonian and an ansatz, then qarm_rt_expect_n (energies), qarm_rt_grad,
 *                 qarm_rt_vsample (bitstrings), qarm_rt_submit / qarm_rt_poll / qarm_rt_wait (asynchronous),
 *                 qarm_rt_session, qarm_rt_free
 *   dynamics      qarm_rt_evolve (QEVOLVE), qarm_rt_lindblad (QLINDBLAD)
 *   oracles       qarm_rt_oracle_parse an oracle (tools/qarm_oracle.py's text), then qarm_rt_search, _min, _count,
 *                 _ampest, _period, _simon, _bv, _collision
 *   the library   qarm_lib_version, qarm_lib_isa, qarm_lib_set / _get (settings: QARM_CONFIG, QARM_BACKEND, ...),
 *                 qarm_lib_backend, qarm_lib_on_message, qarm_lib_last_message
 *
 * The backend is the configuration's, as for any libqarm program: exact by default; simulator; ibm (IBM Quantum);
 * qdmi (a device behind QDMI). qarm_rt_load copies its tables; the others are read during the call. Memory the
 * library returns (qarm_rt, qarm_job, qarm_oracle) goes back with its own free function; strings it returns are its
 * own. One thread at a time.
 *
 * C and C++: #include "qarm_lib.h" and link qarm (CMake: target_link_libraries(prog qarm_shared), which defines
 * QARM_DLL). The same program's qarm.h calls (QARM_RUNTIME) also work against the shared library. */
#ifndef QARM_LIB_H
#define QARM_LIB_H
#include <stddef.h>
#include <stdint.h>
#include "qarm_isa.h"
#include "qarm_rt.h"
#endif
