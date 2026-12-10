# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
#
# qarm-cc (Windows): compile a C program with Q-ARM's headers (qarm.h).
#
#   qarm-cc [compiler options] file.c ... -o program            an AArch64 Linux program, for qarm-run
#   qarm-cc --native [compiler options] file.c ... -o prog.exe  a Windows program with libqarm (the runtime in C):
#                                                               run it directly, .\prog.exe
#
# AArch64: it adds -O1 (oracle functions must be leaf functions without vector code: docs/qarm_isa.md 5.5), the
# headers (-iquote <prefix>\include\qarm) and -lm, and uses QARM_CC, else aarch64-none-linux-gnu-gcc (the Arm GNU
# Toolchain for Windows, target "AArch64 GNU/Linux"), else aarch64-linux-gnu-gcc.
# --native: QARM_RUNTIME, <prefix>\lib\qarm\qarm.lib and WinHTTP (the ibm backend), with QARM_NATIVE_CC, else
# clang, else cl (from a Developer PowerShell for Visual Studio).
# x86-64 Linux programs and the QArmAuto pass (--auto) need Linux: WSL2 or the container image.
# Then: qarm-run program (AArch64), or .\prog.exe (--native).
$ErrorActionPreference = "Stop"
$Prefix = Split-Path -Parent $PSScriptRoot
$Inc = Join-Path $Prefix "include\qarm"
$Lib = Join-Path $Prefix "lib\qarm\qarm.lib"

function Die([string]$msg) { [Console]::Error.WriteLine("qarm-cc: $msg"); exit 2 }
function Find([string[]]$names) {
    foreach ($n in $names) { if ($n -and (Get-Command $n -ErrorAction SilentlyContinue)) { return $n } }
    return $null
}

$native = $false
$rest = New-Object System.Collections.Generic.List[string]
foreach ($a in $args) {
    switch -CaseSensitive ($a) {
        "--native" { $native = $true }
        { $_ -in "--aarch64", "--arm64" } { }
        { $_ -in "--x86-64", "--x86_64" } { Die "x86-64 Linux programs run under QEMU, which needs Linux: use WSL2 or the container image" }
        { $_ -in "--auto", "--auto-all", "--auto-estimate", "--remarks" } { Die "the QArmAuto pass ($_) needs Linux or macOS: use WSL2 or the container image" }
        { $_ -in "-h", "--help" } {
            Get-Content $PSCommandPath | Select-Object -Skip 3 -First 13 | ForEach-Object { $_ -replace '^# ?', '' }
            exit 0
        }
        default { $rest.Add([string]$a) }
    }
}

if ($native) {
    if (-not (Test-Path $Lib)) { Die "no $Lib in this installation" }
    $cc = Find @($env:QARM_NATIVE_CC, "clang", "cl")
    if (-not $cc) { Die "--native needs clang or cl (or QARM_NATIVE_CC): winget install -e --id LLVM.LLVM" }
    if ((Split-Path -Leaf $cc) -match '^(cl|clang-cl)(\.exe)?$') {
        $cmd = New-Object System.Collections.Generic.List[string]
        $cmd.AddRange([string[]]@("/nologo", "/O1", "/DQARM_RUNTIME", "/I", $Inc))
        for ($i = 0; $i -lt $rest.Count; $i++) {
            if ($rest[$i] -eq "-o" -and $i + 1 -lt $rest.Count) { $cmd.Add("/Fe:" + $rest[$i + 1]); $i++ }
            else { $cmd.Add($rest[$i]) }
        }
        $cmd.AddRange([string[]]@($Lib, "winhttp.lib"))
    } else {
        $cmd = New-Object System.Collections.Generic.List[string]
        $cmd.AddRange([string[]]@("-O1", "-DQARM_RUNTIME", "-iquote", $Inc))
        $cmd.AddRange($rest)
        $cmd.AddRange([string[]]@($Lib, "-lwinhttp"))
    }
} else {
    $cc = Find @($env:QARM_CC, "aarch64-none-linux-gnu-gcc", "aarch64-linux-gnu-gcc")
    if (-not $cc) {
        Die ("no C compiler for AArch64 Linux: install the Arm GNU Toolchain for Windows, target AArch64 GNU/Linux " +
             "(aarch64-none-linux-gnu), from https://developer.arm.com/downloads/-/arm-gnu-toolchain-downloads, and put " +
             "its bin folder on PATH; or set QARM_CC. (qarm-cc --native makes a Windows program instead.)")
    }
    $cmd = New-Object System.Collections.Generic.List[string]
    $cmd.AddRange([string[]]@("-O1", "-iquote", $Inc))
    $cmd.AddRange($rest)
    $cmd.Add("-lm")
}
$ErrorActionPreference = "Continue"      # a compiler's warnings on stderr are not PowerShell errors
& $cc @cmd
exit $LASTEXITCODE
