# `qarm-run` and `qarm-cc`

The release tools: one command to compile a QISA program, one to run it.

## Install

Each release (tag `v*`) has a tarball for Linux on x86-64 and ARM64, a zip for Windows on x86-64, and a container
image.

- **The tarball** holds QEMU 10.2.4's user-mode emulators with plugin support, the QISA plugin with libqarm, the
  minimal runtime, the headers, the tools and the examples. It runs on Ubuntu 22.04+ and Debian 12+, and needs
  `libglib2.0-0`, `libcurl4` and `libgomp1`.
- **The image**, `ghcr.io/quantag/qarm`, adds both cross compilers, clang with the QArmAuto pass, and the oracle
  helper (qoracle). It runs wherever Docker does, macOS and Windows included.

```
$ curl -fsSL https://github.com/quantag/cpu-qpu/releases/download/v1.4.1/qarm-v1.4.1-linux-$(uname -m).tar.gz | tar xz
$ export PATH=$PWD/qarm-v1.4.1-linux-$(uname -m)/bin:$PATH
$ qarm-cc hello.c -o hello
$ qarm-run ./hello
$ qarm-run --info                   # what it found

$ docker run --rm -v "$PWD:/work" ghcr.io/quantag/qarm qarm-cc hello.c -o hello
$ docker run --rm -v "$PWD:/work" ghcr.io/quantag/qarm qarm-run ./hello
```

**Windows.** `qarm-V-windows-x86_64.zip` has `bin\qarm-cc` and `bin\qarm-run` (PowerShell scripts, with `.cmd`
shims for `cmd.exe`), libqarm as `lib\qarm\qarm.lib`, the headers, `qarm_exec.py` and the examples. `qarm-cc` uses
the Arm GNU Toolchain for AArch64 GNU/Linux (`aarch64-none-linux-gnu-gcc`), and `qarm-run` runs the program under
`qarm_exec.py` (Python 3.10+, `pip install -r share\qarm\requirements.txt`). `qarm-cc --native hello.c -o hello.exe`
builds a Windows program with libqarm instead, with clang or `cl`. There is no QEMU on Windows: x86-64 programs,
`--minimal`, `--cpu` and `--auto` need WSL2 or the image.

```
> curl.exe -fsSLO https://github.com/quantag/cpu-qpu/releases/download/v1.4.1/qarm-v1.4.1-windows-x86_64.zip
> tar -xf qarm-v1.4.1-windows-x86_64.zip
> qarm-v1.4.1-windows-x86_64\bin\qarm-cc hello.c -o hello
> qarm-v1.4.1-windows-x86_64\bin\qarm-run hello
```

The oracle instructions (`QSEARCH`, `QMIN` and the rest of the Oracle profile) need qoracle:
`python3 -m pip install qoracle lief capstone numpy`. Without it, `qarm-run` does not claim them, and programs take
their classical paths. The image has it.

**Building it yourself:** `packaging/build.sh` (QEMU from its release tarball, then the tarball) or
`packaging/install.sh --prefix DIR --qemu-include DIR` (an existing QEMU 10.1+). The tarball's QEMU is unmodified
and GPL-2.0; its complete source, `qemu-10.2.4.tar.xz`, is attached to every release.

## `qarm-run`

```
qarm-run [options] program [arguments]
```

It reads the program's architecture from its ELF header and runs it in the matching `qemu-aarch64` or
`qemu-x86_64` with the QISA plugin. A dynamically linked program of another architecture gets its libraries from
`QEMU_LD_PREFIX`, or from `/usr/aarch64-linux-gnu` or `/usr/x86_64-linux-gnu`. Where there is no QEMU (macOS), an
AArch64 program runs under `qarm_exec.py` instead.

| Option | What it does |
| --- | --- |
| `-b`, `--backend NAME` | `exact` (default), `simulator` (shots sampled) or `ibm` (needs `--config`) |
| `-c`, `--config FILE` | a `config.json` (backend, IBM token, shots); see [Configuration](../reference/configuration.md) |
| `-q`, `--quiet` | no `[qarm: ...]` reports on stderr |
| `--minimal` | the 200-line runtime (`runtime/minimal`): Core and Circuit only |
| `--cpu` | no runtime: QEMU alone, a plain CPU (every packet skipped, the classical paths taken) |
| `--exec` | `qarm_exec.py` (Unicorn) instead of QEMU; the default for macOS (Mach-O) programs |
| `--print` | print the command instead of running it |
| `--info` | what was found: QEMU, the plugins, the oracle helper, the ISA version |
| `-h`, `--help`, `--version` | |

| Environment | Meaning |
| --- | --- |
| `QARM_QEMU_DIR` | a directory with `qemu-aarch64` and `qemu-x86_64` |
| `QARM_PLUGIN` | the plugin to load instead of the installed one |
| `QARM_PYTHON` | the Python for the oracle helper and `qarm_exec.py` (default `python3`) |
| `QEMU_LD_PREFIX` | the libraries of a dynamically linked program of another architecture |

`--cpu` and the default side by side are the quickest way to see what the coprocessor changes:

```
$ qarm-run --cpu ./ghz        # GHZ(5): ... (simulated here)
$ qarm-run ./ghz              # GHZ(5): ... (on the coprocessor)
$ qarm-run --minimal ./ghz    # the minimal runtime: circuits on the coprocessor, nothing else
```

## `qarm-cc`

```
qarm-cc [--x86-64] [--auto | --auto-all | --auto-estimate] [--remarks] [compiler options] file.c ... -o program
```

It adds `-O1` (oracle functions must be leaf functions without vector code), the headers
(`-iquote <prefix>/include/qarm`) and `-lm`, and picks the compiler: `cc` on a host of that architecture, else
`aarch64-linux-gnu-gcc` or `x86_64-linux-gnu-gcc`. Options given later win (`-O2`, ...).

| Option | What it does |
| --- | --- |
| `--x86-64` | build for x86-64 Linux (AArch64 is the default) |
| `--auto` | the [QArmAuto](../qarm/auto.md) pass for functions marked `QARM_AUTO` or `QARM_ESTIMATE`; needs clang |
| `--auto-all` | searches and minimums in every function, marked or not |
| `--auto-estimate` | every eligible loop, counts and sums included, marked or not |
| `--remarks` | what the pass did, did not, and could do (`-Rpass=qarm-auto` ...) |

| Environment | Meaning |
| --- | --- |
| `QARM_CC` | the compiler to use (without `--auto`) |
| `QARM_CLANG` | the clang for `--auto` |
| `QARM_AUTO_PLUGIN` | a built QArmAuto plugin to use |

With `--auto`, the pass is built for the clang's LLVM version on first use, into `~/.cache/qarm` (needs
`llvm-N-dev` and cmake), unless the installation has one.
