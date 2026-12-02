# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
#
# libqarm, the native Q-ARM runtime (docs/qarm_v2.md, section 7):
#   cmake -S runtime/libqarm -B build/libqarm && cmake --build build/libqarm
# Links a program to it with target_link_libraries(prog qarm): QARM_RUNTIME is defined for it.
# Without libcurl (found by find_package(CURL)) it is built without the ibm backend. The qdmi backend needs nothing:
# it loads the QDMI driver named in config.json at run time.
cmake_minimum_required(VERSION 3.16)
project(libqarm C)

add_library(qarm STATIC qarm_rt.c qarm_sim.c qarm_json.c qarm_ibm.c qarm_qdmi.c qarm_qrmi.c qarm_target.c qarm_resynth.c qarm_search.c)
# only qarm.h, qarm_isa.h, qarm_rt.h, qarm_sv.h and qarm_opt.h: include/ also holds the minimal stdio.h of the QPU programs, which must not shadow libc's
foreach(h qarm.h qarm_isa.h qarm_rt.h qarm_sv.h qarm_opt.h)
  configure_file(${CMAKE_CURRENT_SOURCE_DIR}/../../include/${h} ${CMAKE_CURRENT_BINARY_DIR}/include/${h} COPYONLY)
endforeach()
target_include_directories(qarm PUBLIC ${CMAKE_CURRENT_BINARY_DIR}/include)
target_include_directories(qarm PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/qdmi)   # QDMI's headers, vendored
target_compile_definitions(qarm PUBLIC QARM_RUNTIME)
set_property(TARGET qarm PROPERTY C_STANDARD 99)
find_package(CURL QUIET)
if(CURL_FOUND)
  target_link_libraries(qarm PUBLIC CURL::libcurl)
else()
  target_compile_definitions(qarm PRIVATE QARM_NO_CURL)
  message(STATUS "libqarm: libcurl not found: no ibm backend (exact, simulator and qdmi)")
endif()
if(NOT WIN32)
  target_link_libraries(qarm PUBLIC m ${CMAKE_DL_LIBS})   # dl: the qdmi backend loads a QDMI driver at run time
endif()
# the state vector's passes on all cores (include/qarm_sv.h): OpenMP when the compiler has it, else serial
option(QARM_OPENMP "Use OpenMP for the state vector" ON)
if(QARM_OPENMP)
  find_package(OpenMP COMPONENTS C QUIET)
  if(OpenMP_C_FOUND AND OpenMP_C_VERSION VERSION_GREATER_EQUAL 3.0)   # MSVC's OpenMP 2.0 lacks C99 loop forms
    target_link_libraries(qarm PUBLIC OpenMP::OpenMP_C)
    message(STATUS "libqarm: OpenMP ${OpenMP_C_VERSION}: the state vector runs on all cores")
  else()
    message(STATUS "libqarm: no OpenMP 3.0 or newer: the state vector runs on one core")
  endif()
endif()

option(QARM_EXAMPLES "Build examples/qarm/h2_vqe.c against libqarm" ON)
if(QARM_EXAMPLES)
  add_executable(h2_vqe ${CMAKE_CURRENT_SOURCE_DIR}/../../examples/qarm/h2_vqe.c)
  target_link_libraries(h2_vqe PRIVATE qarm)
endif()
