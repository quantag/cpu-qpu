@echo off
rem SPDX-License-Identifier: Apache-2.0
rem Copyright 2026 Quantag IT Solutions GmbH
rem
rem QNative for PostgreSQL __MAJOR__ (__VERSION__, Windows x64): puts the extension's three files into PostgreSQL's folder.
rem Then, in each database, as the user postgres: CREATE EXTENSION qnative;
rem
rem   install.cmd                         C:\Program Files\PostgreSQL\__MAJOR__
rem   install.cmd "D:\PostgreSQL\__MAJOR__"       another folder
rem
rem Run it as an administrator (right-click, Run as administrator) when PostgreSQL is in Program Files.
setlocal
set "PG=%~1"
if "%PG%"=="" set "PG=%ProgramFiles%\PostgreSQL\__MAJOR__"
if not exist "%PG%\bin\postgres.exe" (
  echo PostgreSQL is not in "%PG%". Give its folder: install.cmd "folder of PostgreSQL __MAJOR__"
  goto :failed
)
"%PG%\bin\postgres.exe" -V | findstr /C:" __MAJOR__." >nul
if errorlevel 1 (
  echo "%PG%" is not PostgreSQL __MAJOR__. Take the zip for its version: qnative-postgres-pgNN-windows-x64.zip
  goto :failed
)
copy /Y "%~dp0lib\qnative.dll" "%PG%\lib\" >nul || goto :denied
copy /Y "%~dp0share\extension\qnative.control" "%PG%\share\extension\" >nul || goto :denied
copy /Y "%~dp0share\extension\qnative--1.0.sql" "%PG%\share\extension\" >nul || goto :denied
echo QNative for PostgreSQL __MAJOR__ is installed in "%PG%".
echo Now, in each database that should have the functions, as the user postgres:  CREATE EXTENSION qnative;
if not defined QNATIVE_NO_PAUSE pause
exit /b 0
:denied
echo The files could not be copied into "%PG%": run this as an administrator.
:failed
if not defined QNATIVE_NO_PAUSE pause
exit /b 1
