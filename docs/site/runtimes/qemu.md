# The QEMU plugin: `runtime/qemu`

`libqarm-qemu.so` is a plugin for QEMU's user-mode emulator. It runs **the ordinary build**, the same bytes that run
on a plain ARM or x86-64 CPU, with Linux's real C library and [libqarm](libqarm.md) as the coprocessor. `qarm-run`
uses it on Linux.

## Build and run

```
$ aarch64-linux-gnu-gcc -O1 -iquote include examples/qarm/h2_vqe.c -o h2_vqe -lm
$ cmake -S runtime/qemu -B build/qemu -DQEMU_PLUGIN_INCLUDE=$HOME/qemu/include && cmake --build build/qemu
$ qemu-aarch64 -L /usr/aarch64-linux-gnu -plugin build/qemu/libqarm-qemu.so ./h2_vqe
$ qemu-aarch64 -plugin build/qemu/libqarm-qemu.so,config=config.json ./h2_vqe     # a real IBM device
$ qemu-x86_64 -plugin build/qemu/libqarm-qemu.so ./h2_vqe_x86                    # the x86-64 build
```

`-L` points QEMU at the arm64 libraries on an x86-64 host; on an arm64 Linux host it is not needed. QEMU 10.1 or
newer is required: writing registers needs `qemu_plugin_write_register`.

| Plugin option | Meaning |
| --- | --- |
| `config=FILE` | as `QARM_CONFIG`: a config file in `config.json`'s format |
| `backend=NAME` | as `QARM_BACKEND`: `exact`, `simulator`, `ibm`, `qdmi` or `qrmi` |
| `quiet=on` | no reports |
| `helper=PATH` | the oracle helper, default the repository's `tools/qarm_oracle.py` |
| `python=PATH` | the interpreter for the helper |

## How it works

QEMU translates the program into host code a block at a time and tells the plugin about each block.

1. The plugin instruments every `B .+32` (or `JMP .+32` on x86-64), the first word of a packet.
2. When one executes and the next word is the `QARM` magic, it reads the input registers with
   `qemu_plugin_read_register` and the tables with `qemu_plugin_read_memory_vaddr`.
3. It calls libqarm, then writes `W0`, the output registers (`D0`/`D1` are `v0`/`v1`, or `z0`/`z1` on a CPU with
   SVE; `XMM0`/`XMM1` on x86-64) and the output arrays back.
4. The branch then skips the packet, as on a plain CPU.

An ordinary `B .+32` without the magic is left alone.

## What it adds over `qarm_exec.py`

- **The real C library.** `examples/qarm/vqe_from_file.c` reads its Hamiltonian with `fopen`, `fgets` and
  `sscanf`, and uses `malloc`, `qsort` and `snprintf`. It runs under QEMU; `qarm_exec.py` stops at `fopen`.
- **Speed.** QEMU compiles the guest code instead of hooking it from Python: `h2_vqe` takes 0.04 s against 0.47 s,
  and the gap grows with the program's own work.
- **x86-64.** The same plugin runs in `qemu-x86_64`.

## Oracle instructions under QEMU

The oracle is built from the guest program's own machine code:

1. The plugin reads the first 32 bytes of the predicate `f` from guest memory and runs `tools/qarm_oracle.py` with
   the program's path, `f`'s address and those bytes.
2. The helper finds the load base (the one at which a function of the file has exactly these bytes), lays the
   file's segments out there with the program's current data over them, and has qoracle build the phase oracle. It
   prints the gates (x, cx, ccx, z). Once per run it lists the data segments (`--ranges`); before each oracle the
   plugin hands over their current bytes (`--memory`), so `f`'s tables are those of the moment of the call.
3. libqarm (`qarm_search.c`) runs every basis input through the reversible gates to get the oracle's sign, checking
   that each work qubit returns to 0. It then simulates the algorithm (Grover with BBHT, Dürr–Høyer, counting ...)
   on the 2^bits amplitudes of the search register alone.
4. `qarm.h` checks every answer by calling `f` in the guest. A wrong answer leads to the classical path.

Oracles are cached per function and per hash of the data segments: when the data change, the next call builds a new
oracle. The helper is spawned with `posix_spawn` (a `fork` from a vCPU callback deadlocks on QEMU's RCU lock).

- `tiny_search` finds `x = 3` from a 9-qubit, 21-gate oracle.
- Code Breaker finds BYRG from `consistent()`'s 1120-qubit, 4543-gate oracle, in 0.75 s.

The plugin reports the Oracle features (`QARM_F_SEARCH` ...) only when the helper is there. Without it,
`tiny_search` prints `classical search`. The searches are simulated; sending them to IBM from libqarm needs
multi-controlled gates in its transpiler, which `qarm_exec.py --qpu` has today.

## Limits

QEMU's user mode runs Linux programs on a Linux host. On a Mac, use a Linux VM or the container image, run under
`qarm_exec.py`, or build the program natively against libqarm.

## Tests

`tests/test_qarm_qemu.py`:

- `h2_vqe` gives the same output as under `qarm_exec.py`, on `-cpu cortex-a57` and on `-cpu max` (SVE);
- every ansatz operation agrees to 1e-9;
- `vqe_from_file` runs under QEMU, while `qarm_exec.py` refuses it;
- `QAVAIL`'s features, and `backend=simulator`;
- without the plugin, the classical path;
- with Qiskit and libcurl, the `ibm` backend through the mock of IBM's API.

CI builds QEMU 10.2.4 once and caches it.
