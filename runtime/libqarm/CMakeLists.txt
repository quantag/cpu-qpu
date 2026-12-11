# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
#
# libqarm, the native Q-ARM runtime (docs/qarm_v2.md, section 7):
#   cmake -S runtime/libqarm -B build/libqarm && cmake --build build/libqarm
# Two libraries of the same code:
#   qarm         static (libqarm.a, qarm.lib): link a C program to it with target_link_libraries(prog qarm);
#                QARM_RUNTIME is defined for it
#   qarm_shared  shared (libqarm.so, libqarm.dylib, qarm.dll with its import library qarm_imp.lib): the interface
#                of include/qarm_lib.h, for programs in any language (Python, C#, Rust, ...); only the qarm_rt_* and
#                qarm_lib_* functions are exported. -DQARM_SHARED=OFF: not built
# The ibm backend speaks HTTPS through libcurl (found by find_package(CURL); without it there is no ibm backend), or
# on Windows through the system's WinHTTP (-DQARM_USE_CURL=ON: libcurl there too). The qdmi backend needs nothing:
# it loads the QDMI driver named in config.json at run time.
cmake_minimum_required(VERSION 3.16)
project(libqarm VERSION 1.0.0 LANGUAGES C)

set(QARM_SOURCES qarm_rt.c qarm_sim.c qarm_json.c qarm_ibm.c qarm_qdmi.c qarm_qrmi.c qarm_target.c qarm_resynth.c qarm_search.c)
option(QARM_SHARED "Also build the shared library (qarm.dll, libqarm.so, libqarm.dylib)" ON)
option(QARM_USE_CURL "Windows: libcurl for the ibm backend instead of the system's WinHTTP" OFF)
option(QARM_OPENMP "Use OpenMP for the state vector" ON)
option(QARM_QNATIVE "The shared library also has the QNative functions (bindings/core): the Android library" OFF)

# only these headers: include/ also holds the minimal stdio.h of the QPU programs, which must not shadow libc's
foreach(h qarm.h qarm_isa.h qarm_rt.h qarm_sv.h qarm_opt.h qarm_lib.h)
  configure_file(${CMAKE_CURRENT_SOURCE_DIR}/../../include/${h} ${CMAKE_CURRENT_BINARY_DIR}/include/${h} COPYONLY)
endforeach()

# what the code needs, found once: HTTP for the ibm backend, OpenMP for the state vector
set(qarm_defs "")
set(qarm_libs "")
set(qarm_copts "")
if(WIN32 AND NOT QARM_USE_CURL)
  list(APPEND qarm_libs winhttp)                       # part of Windows: the ibm backend needs nothing installed
  message(STATUS "libqarm: ibm backend over WinHTTP")
else()
  find_package(CURL QUIET)
  if(CURL_FOUND)
    list(APPEND qarm_libs CURL::libcurl)
    if(WIN32)
      list(APPEND qarm_defs QARM_USE_CURL)
    endif()
    message(STATUS "libqarm: ibm backend over libcurl")
  else()
    list(APPEND qarm_defs QARM_NO_CURL)
    message(STATUS "libqarm: libcurl not found: no ibm backend (exact, simulator and qdmi)")
  endif()
endif()
if(WIN32)
  list(APPEND qarm_defs _CRT_SECURE_NO_WARNINGS)       # getenv, fopen, ... are what the code means
else()
  list(APPEND qarm_libs m ${CMAKE_DL_LIBS})            # dl: the qdmi backend loads a QDMI driver at run time
endif()
if(QARM_OPENMP)
  set(qarm_msvc_omp OFF)
  if(MSVC AND NOT CMAKE_C_COMPILER_ID STREQUAL "Clang" AND MSVC_VERSION GREATER_EQUAL 1929)
    # MSVC's default OpenMP is 2.0, which lacks the C99 loop forms; /openmp:llvm (Visual Studio 2019 16.9 and newer)
    # is LLVM's OpenMP runtime. Used when it compiles the state vector's loops (include/qarm_sv.h's form); at run
    # time it needs libomp140.x86_64.dll, part of the Visual C++ redistributable and of Visual Studio.
    include(CheckCSourceCompiles)
    set(CMAKE_REQUIRED_FLAGS "/openmp:llvm")
    check_c_source_compiles("
#define P(N) _Pragma(\"omp parallel for schedule(static) reduction(+:s) if((N) >= 64)\")
int main(void) { static double v[100]; double s = 0; long N = 100, b; P(N) for (b = 0; b < N; b++) s += v[b]; return (int)s; }"
      QARM_MSVC_OPENMP_LLVM)
    unset(CMAKE_REQUIRED_FLAGS)
    if(QARM_MSVC_OPENMP_LLVM)
      list(APPEND qarm_copts $<$<COMPILE_LANGUAGE:C>:/openmp:llvm>)
      message(STATUS "libqarm: OpenMP (MSVC /openmp:llvm): the state vector runs on all cores")
      set(qarm_msvc_omp ON)
    else()
      message(STATUS "libqarm: MSVC without /openmp:llvm (Visual Studio 2019 16.9+): the state vector runs on one core")
    endif()
  endif()
  if(NOT qarm_msvc_omp AND NOT (MSVC AND NOT CMAKE_C_COMPILER_ID STREQUAL "Clang"))
    find_package(OpenMP COMPONENTS C QUIET)
    if(OpenMP_C_FOUND AND OpenMP_C_VERSION VERSION_GREATER_EQUAL 3.0)   # MSVC's OpenMP 2.0 lacks C99 loop forms
      if(ANDROID)
        # the NDK's OpenMP runtime inside the library (-static-openmp), not FindOpenMP's libomp.so, which an app
        # would have to ship beside it
        list(APPEND qarm_copts -fopenmp)
        list(APPEND qarm_libs -fopenmp -static-openmp)
      else()
        list(APPEND qarm_libs OpenMP::OpenMP_C)
      endif()
      message(STATUS "libqarm: OpenMP ${OpenMP_C_VERSION}: the state vector runs on all cores")
    else()
      message(STATUS "libqarm: no OpenMP 3.0 or newer: the state vector runs on one core")
    endif()
  endif()
endif()

function(qarm_setup t)
  target_include_directories(${t} PUBLIC ${CMAKE_CURRENT_BINARY_DIR}/include)
  target_include_directories(${t} PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/qdmi)   # QDMI's headers, vendored
  target_compile_definitions(${t} PUBLIC QARM_RUNTIME PRIVATE ${qarm_defs})
  target_compile_options(${t} PUBLIC ${qarm_copts})
  target_link_libraries(${t} PUBLIC ${qarm_libs})
  set_property(TARGET ${t} PROPERTY C_STANDARD 99)
endfunction()

add_library(qarm STATIC ${QARM_SOURCES})
qarm_setup(qarm)

if(QARM_SHARED)
  add_library(qarm_shared SHARED ${QARM_SOURCES})
  qarm_setup(qarm_shared)
  # QARM_BUILD_DLL: QARM_API exports (dllexport, or visibility default with everything else hidden); a program that
  # links it gets QARM_DLL (dllimport on Windows)
  target_compile_definitions(qarm_shared PRIVATE QARM_BUILD_DLL INTERFACE QARM_DLL)
  set_target_properties(qarm_shared PROPERTIES
    OUTPUT_NAME qarm
    ARCHIVE_OUTPUT_NAME qarm_imp                       # Windows: qarm.dll and qarm_imp.lib, beside the static qarm.lib
    C_VISIBILITY_PRESET hidden
    VERSION ${PROJECT_VERSION}
    SOVERSION ${PROJECT_VERSION_MAJOR}
    MACOSX_RPATH ON)
  if(MSVC)
    # the shared library carries its C runtime (static /MT), so a host in any language needs nothing else of it
    set_property(TARGET qarm_shared PROPERTY MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
  endif()
  if(QARM_QNATIVE)
    # QCOUNTS, QVQE, ... (qn_call) beside the qarm_rt_* functions, as in the Excel add-in and the PostgreSQL extension
    target_sources(qarm_shared PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/../../bindings/core/qnative_core.c)
    target_include_directories(qarm_shared PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/../../bindings/core)
    target_compile_definitions(qarm_shared PRIVATE QN_BUILD_DLL)
  endif()
  if(ANDROID)
    # segments aligned for devices with 16 KB pages (Android 15 and newer), whatever the NDK's default; and nothing
    # exported of the static libraries inside (OpenMP's runtime, the compiler's)
    target_link_options(qarm_shared PRIVATE -Wl,-z,max-page-size=16384 -Wl,--exclude-libs,ALL)
  endif()
  message(STATUS "libqarm: shared library too (include/qarm_lib.h)")
endif()

option(QARM_EXAMPLES "Build examples/qarm/h2_vqe.c against libqarm" ON)
if(QARM_EXAMPLES)
  add_executable(h2_vqe ${CMAKE_CURRENT_SOURCE_DIR}/../../examples/qarm/h2_vqe.c)
  target_link_libraries(h2_vqe PRIVATE qarm)
endif()
