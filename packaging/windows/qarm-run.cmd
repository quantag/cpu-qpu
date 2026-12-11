@echo off
rem SPDX-License-Identifier: Apache-2.0
rem Copyright 2026 Quantag IT Solutions GmbH
rem qarm-run for cmd.exe and PowerShell: runs qarm-run.ps1 next to it (see qarm-run --help).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0qarm-run.ps1" %*
exit /b %ERRORLEVEL%
