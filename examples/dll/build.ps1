# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
# Windows counterpart of the Makefile.
#   .\build.ps1                 build mathlib_qpu.dll (+ .lib), main_qpu.exe and main_cpu.exe
#   .\build.ps1 -Run            ... and run main_qpu.exe
#   .\build.ps1 -Arch x86_64    QPU code for another architecture: arm64 riscv64 riscv32 x86_64
#   .\build.ps1 -Clean
# The host compiler is $env:CC, else clang. With cl, run from a "Developer PowerShell for VS".
param([string]$Arch = "arm64", [switch]$Run, [switch]$Clean)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$root = Resolve-Path "..\.."
if ($Clean) { Remove-Item -ErrorAction SilentlyContinue mathlib_qpu.dll, mathlib_qpu.lib, mathlib_qpu.exp, main_qpu.exe, main_cpu.exe, *.obj; exit 0 }
$py = if (Get-Command python -ErrorAction SilentlyContinue) { "python" } else { "py" }
$cc = if ($env:CC) { $env:CC } else { "clang" }

& $py "$root\qpu_dll.py" mathlib.c --header mathlib.h --arch $Arch -o mathlib_qpu.dll
if ($LASTEXITCODE) { exit $LASTEXITCODE }
if ($cc -match '(^|\\)(cl|clang-cl)(\.exe)?$') {
    & $cc /nologo /W3 /I "$root\runtime" main.c mathlib_qpu.lib /Femain_qpu.exe
    & $cc /nologo /W3 /I "$root\runtime" main.c mathlib.c /Femain_cpu.exe
} else {
    & $cc -Wall -I "$root\runtime" main.c mathlib_qpu.lib -o main_qpu.exe
    & $cc -Wall -I "$root\runtime" main.c mathlib.c -o main_cpu.exe
}
if ($LASTEXITCODE) { exit $LASTEXITCODE }
if ($Run) { .\main_qpu.exe; exit $LASTEXITCODE }
