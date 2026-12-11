# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
#
# QNative for PostgreSQL: the extension "qnative" (SQL functions QRAND, QCOUNTS, QENERGY, QVQE, QEVOLVE, QAOA) with
# libqarm linked into its library: the PostgreSQL adapter (qnative_pg.c) of the QNative functions
# (../core/qnative_core.c).
#   cmake -S bindings/postgres -B build/postgres -DCMAKE_BUILD_TYPE=Release && cmake --build build/postgres
#   sudo cmake --install build/postgres          # the library and the extension's two files, where pg_config says
#   psql -c 'CREATE EXTENSION qnative'
# The build is for the PostgreSQL whose pg_config is found (-DPG_CONFIG=/path/to/pg_config for another one); a
# library built for one major version is not loaded by another. Needs the server's headers (Debian and Ubuntu:
# postgresql-server-dev-NN; on Windows the installer's PostgreSQL has them, and postgres.lib). Linux, and Windows
# with Visual Studio (64-bit, as the server):
#   cmake -S bindings\postgres -B build\postgres -DPG_CONFIG="C:\Program Files\PostgreSQL\17\bin\pg_config.exe"
#   cmake --build build\postgres --config Release && cmake --install build\postgres --config Release
# The build file has what macOS needs; that is not tested.
cmake_minimum_required(VERSION 3.16)
project(qnative_postgres C)

file(GLOB pg_bins "C:/Program Files/PostgreSQL/*/bin")
find_program(PG_CONFIG pg_config HINTS ENV PGBIN PATHS ${pg_bins})
if(NOT PG_CONFIG)
  message(FATAL_ERROR "pg_config is not found: -DPG_CONFIG=/path/to/pg_config (it is in PostgreSQL's bin directory)")
endif()
foreach(what includedir-server includedir pkglibdir sharedir libdir version)
  execute_process(COMMAND ${PG_CONFIG} --${what} OUTPUT_VARIABLE out OUTPUT_STRIP_TRAILING_WHITESPACE RESULT_VARIABLE rc)
  if(rc)
    message(FATAL_ERROR "${PG_CONFIG} --${what} failed")
  endif()
  string(REPLACE "-" "_" name ${what})
  set(PG_${name} "${out}")
endforeach()
if(NOT EXISTS "${PG_includedir_server}/postgres.h")
  message(FATAL_ERROR "the server's headers are not installed (${PG_includedir_server}/postgres.h): "
                      "on Debian and Ubuntu, postgresql-server-dev-NN")
endif()
string(REGEX MATCH "[0-9]+" PG_MAJOR "${PG_version}")
message(STATUS "QNative for ${PG_version}: library to ${PG_pkglibdir}, extension to ${PG_sharedir}/extension")

set(CMAKE_POSITION_INDEPENDENT_CODE ON)
set(QARM_EXAMPLES OFF CACHE BOOL "" FORCE)
set(QARM_SHARED OFF CACHE BOOL "" FORCE)
set(QARM_OPENMP OFF CACHE BOOL "" FORCE)             # a server process has one thread
add_subdirectory(${CMAKE_CURRENT_SOURCE_DIR}/../../runtime/libqarm libqarm)

add_library(qnative_pg MODULE qnative_pg.c ../core/qnative_core.c)
target_include_directories(qnative_pg PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/../core)
target_include_directories(qnative_pg SYSTEM PRIVATE ${PG_includedir_server})
# C11: the headers of PostgreSQL 19 use _Noreturn and alignas
set_target_properties(qnative_pg PROPERTIES OUTPUT_NAME qnative PREFIX "" C_STANDARD 11)
target_link_libraries(qnative_pg PRIVATE qarm)
if(WIN32)                                            # the server's functions come from postgres.exe
  if(NOT EXISTS "${PG_libdir}/postgres.lib")
    message(FATAL_ERROR "${PG_libdir}/postgres.lib is not there: the PostgreSQL of the installer has it")
  endif()
  # the installer's c.h wants libintl.h, which is in PostgreSQL's include directory
  target_include_directories(qnative_pg SYSTEM PRIVATE ${PG_includedir_server}/port/win32 ${PG_includedir})
  if(MSVC)
    target_include_directories(qnative_pg SYSTEM PRIVATE ${PG_includedir_server}/port/win32_msvc)
    target_compile_definitions(qnative_pg PRIVATE _CRT_SECURE_NO_WARNINGS)
  endif()
  target_link_libraries(qnative_pg PRIVATE "${PG_libdir}/postgres.lib")
  set_target_properties(qnative_pg PROPERTIES SUFFIX ".dll")
elseif(APPLE)
  if(PG_MAJOR LESS 16)
    set_target_properties(qnative_pg PROPERTIES SUFFIX ".so")
  else()
    set_target_properties(qnative_pg PROPERTIES SUFFIX ".dylib")
  endif()
  target_link_options(qnative_pg PRIVATE -undefined dynamic_lookup)    # the server's symbols, at load
endif()

install(TARGETS qnative_pg LIBRARY DESTINATION ${PG_pkglibdir} RUNTIME DESTINATION ${PG_pkglibdir})
install(FILES qnative.control qnative--1.0.sql qnative--1.0--1.1.sql DESTINATION ${PG_sharedir}/extension)
