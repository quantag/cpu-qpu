# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
#
# qarm-run (Windows): run a Q-ARM program (an AArch64 Linux ELF, from qarm-cc) under qarm_exec.py, the Q-ARM
# runtime in Python: the program's instructions in an ARM emulator (Unicorn), its quantum instructions on the
# coprocessor (exact by default).
#
#   qarm-run [options] program [arguments]
#
# Options:
#   -b, --backend NAME   exact (default), simulator, aer, preview or ibm (the last three: see config.example.json)
#   -c, --config FILE    a config.json (backend, IBM token, shots)
#   -q, --quiet          no reports of quantum instructions on stderr
#       --print          print the command instead of running it
#       --info           what was found: Python, its packages, the AArch64 compiler for qarm-cc
#   -h, --help, --version
#
# Environment: QARM_PYTHON (default: python, else py -3). A Windows program from qarm-cc --native runs directly.
# QEMU (x86-64 programs, --minimal, --cpu) needs Linux: WSL2 or the container image.
$ErrorActionPreference = "Stop"
$Version = "@QARM_VERSION@"
$Isa = "@QARM_ISA@"
$Prefix = Split-Path -Parent $PSScriptRoot
$Share = Join-Path $Prefix "share\qarm"

function Die([string]$msg) { [Console]::Error.WriteLine("qarm-run: $msg"); exit 2 }

function Python {
    if ($env:QARM_PYTHON) { return , @($env:QARM_PYTHON) }
    foreach ($p in "python", "python3") {                                   # an activated venv's first
        $c = Get-Command $p -ErrorAction SilentlyContinue
        if ($c -and $c.Source -notmatch 'WindowsApps') { return , @($p) }    # not the Microsoft Store's stub
    }
    if (Get-Command py -ErrorAction SilentlyContinue) { return , @("py", "-3") }
    return $null
}

$backend = ""; $config = ""; $quiet = $false; $print = $false; $info = $false
$i = 0
$a = @($args | ForEach-Object { [string]$_ })
while ($i -lt $a.Count) {
    $o = $a[$i]
    if ($o -in "-b", "--backend") {
        if ($i + 1 -ge $a.Count) { Die "$o needs a value" }
        $backend = $a[$i + 1]; $i += 2
    } elseif ($o -like "--backend=*") { $backend = $o.Substring(10); $i++ }
    elseif ($o -in "-c", "--config") {
        if ($i + 1 -ge $a.Count) { Die "$o needs a file" }
        $config = $a[$i + 1]; $i += 2
    } elseif ($o -like "--config=*") { $config = $o.Substring(9); $i++ }
    elseif ($o -in "-q", "--quiet") { $quiet = $true; $i++ }
    elseif ($o -eq "--print") { $print = $true; $i++ }
    elseif ($o -eq "--info") { $info = $true; $i++ }
    elseif ($o -eq "--exec") { $i++ }                                     # the only runtime here
    elseif ($o -in "--minimal", "--cpu") { Die "$o runs under QEMU, which needs Linux: use WSL2 or the container image" }
    elseif ($o -in "-h", "--help") {
        Get-Content $PSCommandPath | Select-Object -Skip 3 -First 16 | ForEach-Object { $_ -replace '^# ?', '' }
        exit 0
    } elseif ($o -eq "--version") { "qarm-run $Version (Q-ARM ISA $Isa)"; exit 0 }
    elseif ($o -eq "--") { $i++; break }
    elseif ($o.StartsWith("-")) { Die "unknown option $o (see --help)" }
    else { break }
}
if ($backend -and $backend -notin "exact", "simulator", "aer", "preview", "ibm") {
    Die "backend: exact, simulator, aer, preview or ibm, not $backend"
}
if ($config) {
    if (-not (Test-Path -PathType Leaf $config)) { Die "no config file $config" }
    $config = (Resolve-Path $config).Path
}
$py = Python

if ($info) {
    $ErrorActionPreference = "Continue"
    "qarm-run $Version, Q-ARM ISA $Isa, in $Prefix"
    if ($py) {
        $v = & $py[0] @($py[1..($py.Count)] | Where-Object { $_ }) -c "import sys; print(sys.version.split()[0])" 2>$null
        "  Python: $($py -join ' ') ($v)"
        $missing = & $py[0] @($py[1..($py.Count)] | Where-Object { $_ }) -c @"
import importlib.util as u
print(' '.join(m for m in ('unicorn', 'numpy', 'qoracle', 'lief', 'capstone') if u.find_spec(m) is None))
"@ 2>$null
        if ($missing) { "  missing Python packages: $missing (pip install -r `"$Share\requirements.txt`")" }
        else { "  Python packages: unicorn numpy qoracle lief capstone (the oracle instructions too)" }
    } else { "  Python: not found (install Python 3.10+ and set QARM_PYTHON, or put py on PATH)" }
    $cc = @($env:QARM_CC, "aarch64-none-linux-gnu-gcc", "aarch64-linux-gnu-gcc") | Where-Object { $_ -and (Get-Command $_ -ErrorAction SilentlyContinue) } | Select-Object -First 1
    if ($cc) { "  AArch64 compiler for qarm-cc: $cc" } else { "  AArch64 compiler for qarm-cc: none (the Arm GNU Toolchain, aarch64-none-linux-gnu)" }
    $nc = @($env:QARM_NATIVE_CC, "clang", "cl") | Where-Object { $_ -and (Get-Command $_ -ErrorAction SilentlyContinue) } | Select-Object -First 1
    if ($nc) { "  native compiler for qarm-cc --native: $nc" } else { "  native compiler for qarm-cc --native: none (clang or cl)" }
    "  QEMU: not on Windows (x86-64 programs, --minimal, --cpu: WSL2 or the container image)"
    exit 0
}

if ($i -ge $a.Count) { Die "no program (see --help)" }
$prog = $a[$i]
$rest = @()
if ($i + 1 -lt $a.Count) { $rest = $a[($i + 1)..($a.Count - 1)] }
if (-not (Test-Path -PathType Leaf $prog)) { Die "no program $prog" }
$bytes = [System.IO.File]::ReadAllBytes((Resolve-Path $prog).Path)
if ($bytes.Count -ge 20 -and $bytes[0] -eq 0x7f -and $bytes[1] -eq 0x45 -and $bytes[2] -eq 0x4c -and $bytes[3] -eq 0x46) {
    $machine = [int]$bytes[18] + 256 * [int]$bytes[19]
    if ($machine -eq 62) { Die "$prog is x86-64: it runs under qemu-x86_64, which needs Linux: use WSL2 or the container image" }
    if ($machine -ne 183) { Die "$prog is an ELF program for machine $machine; Q-ARM runs AArch64 and x86-64" }
} elseif ($bytes.Count -ge 4 -and $bytes[0] -eq 0xcf -and $bytes[1] -eq 0xfa -and $bytes[2] -eq 0xed -and $bytes[3] -eq 0xfe) {
    # an arm64 macOS program: qarm_exec.py runs those too
} elseif ($bytes.Count -ge 2 -and $bytes[0] -eq 0x4d -and $bytes[1] -eq 0x5a) {
    Die "$prog is a Windows program: run it directly (qarm-cc --native builds those with libqarm)"
} else { Die "$prog is not a program: neither ELF nor Mach-O" }

if (-not $py) { Die "no Python (install Python 3.10+, or set QARM_PYTHON)" }
if ($backend -eq "exact") { $backend = "" }
$cmd = @($py[1..($py.Count)] | Where-Object { $_ }) + @(Join-Path $Share "qarm_exec.py")
if ($quiet) { $cmd += "-q" }
if ($config) { $cmd += @("--config", $config) }
if ($backend) { $cmd += @("--backend", $backend) }
$cmd += @("--", $prog) + $rest
if ($print) { (@($py[0]) + $cmd) -join " "; exit 0 }
$ErrorActionPreference = "Continue"      # qarm_exec.py's reports on stderr are not PowerShell errors
& $py[0] @cmd
exit $LASTEXITCODE
