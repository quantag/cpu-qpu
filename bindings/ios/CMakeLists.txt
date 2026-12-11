# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
#
# libqarm for iOS: the static library, with the QNative functions in it (qn_call beside qarm_rt_*).
#   cmake -S bindings/ios -B build -DCMAKE_SYSTEM_NAME=iOS -DCMAKE_OSX_SYSROOT=iphoneos -DCMAKE_OSX_ARCHITECTURES=arm64 \
#         -DCMAKE_OSX_DEPLOYMENT_TARGET=13.0 -DCMAKE_BUILD_TYPE=Release
#   cmake --build build                                       # build/libqarm/libqarm.a
# packaging/build_ios.py does this for the device and for the simulator, leaves only the interface's symbols
# visible, and makes QNative.xcframework. Apple's compiler has no OpenMP, so the state vector runs on one core;
# there is no libcurl on iOS, so there is no ibm backend.
cmake_minimum_required(VERSION 3.16)
project(qnative_ios C)

set(QARM_SHARED OFF CACHE BOOL "the static library only" FORCE)
set(QARM_EXAMPLES OFF CACHE BOOL "no examples" FORCE)
set(QARM_OPENMP OFF CACHE BOOL "no OpenMP in Apple's compiler" FORCE)
set(CMAKE_DISABLE_FIND_PACKAGE_CURL ON CACHE BOOL "no libcurl on iOS" FORCE)
# a variable without an initializer is a definition, not a common symbol: only a definition can be made invisible
# when packaging/build_ios.py links the objects into one
add_compile_options(-fno-common)
add_subdirectory(${CMAKE_CURRENT_SOURCE_DIR}/../../runtime/libqarm libqarm)

# QCOUNTS, QVQE, ... (qn_call) in the library, as in the Android library
target_sources(qarm PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/../core/qnative_core.c)
target_include_directories(qarm PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/../core)
