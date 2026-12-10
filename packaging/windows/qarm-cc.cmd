@echo off
rem SPDX-License-Identifier: Apache-2.0
rem Copyright 2026 Quantag IT Solutions GmbH
rem qarm-cc for cmd.exe and PowerShell: runs qarm-cc.ps1 next to it (see qarm-cc --help).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0qarm-cc.ps1" %*
exit /b %ERRORLEVEL%
