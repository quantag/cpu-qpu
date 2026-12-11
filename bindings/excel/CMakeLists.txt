# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
#
# QNative for Excel: qnative.xll, an add-in of worksheet functions (QRAND, QCOUNTS, QENERGY, QVQE, QEVOLVE, QAOA) with
# libqarm linked into it: the Excel adapter (qnative_xll.c) of the QNative functions (../core/qnative_core.c).
#   cmake -S bindings/excel -B build/excel && cmake --build build/excel --config Release
# Windows, 64-bit (as 64-bit Excel): one file, with the C runtime linked statically and without OpenMP, so the
# add-in needs only DLLs that are part of Windows. Elsewhere the same code is built to test it with mock_excel, a
# stand-in for Excel (tests/test_excel_xll.py).
cmake_minimum_required(VERSION 3.16)
project(qnative_excel C)

set(CMAKE_POSITION_INDEPENDENT_CODE ON)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
set(QARM_EXAMPLES OFF CACHE BOOL "" FORCE)
set(QARM_SHARED OFF CACHE BOOL "" FORCE)
set(QARM_OPENMP OFF CACHE BOOL "" FORCE)             # no OpenMP runtime library to carry beside the add-in
add_subdirectory(${CMAKE_CURRENT_SOURCE_DIR}/../../runtime/libqarm libqarm)

add_library(qnative_xll MODULE qnative_xll.c ../core/qnative_core.c)
target_include_directories(qnative_xll PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/../core)
set_target_properties(qnative_xll PROPERTIES OUTPUT_NAME qnative PREFIX "" SUFFIX ".xll" C_STANDARD 99
                      C_VISIBILITY_PRESET hidden)
target_link_libraries(qnative_xll PRIVATE qarm)
if(WIN32)
  target_link_libraries(qnative_xll PRIVATE user32)
  if(MINGW)
    target_link_options(qnative_xll PRIVATE -static)  # libgcc and winpthread inside, not beside
  endif()
else()
  target_link_libraries(qnative_xll PRIVATE ${CMAKE_DL_LIBS})
endif()

add_executable(mock_excel mock_excel.c)
set_target_properties(mock_excel PROPERTIES C_STANDARD 99 ENABLE_EXPORTS ON)   # the add-in looks up MdCallBack12 in it
if(NOT WIN32)
  target_link_libraries(mock_excel PRIVATE ${CMAKE_DL_LIBS})
endif()
