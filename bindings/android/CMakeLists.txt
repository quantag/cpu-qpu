# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
#
# libqarm for Android: libqarm.so with the QNative functions in it (qn_call beside qarm_rt_*), and the check
# program (bindings/core/check.c) twice: against the shared library, for a device, and static, to run under qemu-user.
#   cmake -S bindings/android -B build -DCMAKE_TOOLCHAIN_FILE=$ANDROID_NDK_HOME/build/cmake/android.toolchain.cmake \
#         -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-21 -DCMAKE_BUILD_TYPE=Release
#   cmake --build build
# packaging/build_android.py does this for every ABI and makes the package. The same file builds on Linux and macOS
# with no toolchain file, where the check runs as it is.
cmake_minimum_required(VERSION 3.16)
project(qnative_android C)

set(QARM_QNATIVE ON CACHE BOOL "the QNative functions in the shared library" FORCE)
set(QARM_EXAMPLES OFF CACHE BOOL "no examples" FORCE)
add_subdirectory(${CMAKE_CURRENT_SOURCE_DIR}/../../runtime/libqarm libqarm)

add_executable(qnative_check ${CMAKE_CURRENT_SOURCE_DIR}/../core/check.c)
target_include_directories(qnative_check PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/../core)
target_link_libraries(qnative_check PRIVATE qarm_shared)

add_executable(qnative_check_static ${CMAKE_CURRENT_SOURCE_DIR}/../core/check.c ${CMAKE_CURRENT_SOURCE_DIR}/../core/qnative_core.c)
target_include_directories(qnative_check_static PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/../core)
target_link_libraries(qnative_check_static PRIVATE qarm)
if(ANDROID)
  target_link_options(qnative_check_static PRIVATE -static)
endif()
