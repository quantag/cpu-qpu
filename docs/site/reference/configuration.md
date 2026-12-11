# Configuration

## `config.json`

One file format configures every tool: the quantum CPU (`cpu_qpu.py`, `grover.py`, `shor.py`, `qcpu_run.py`), the
Python runtime `qarm_exec.py`, libqarm and the QEMU plugin. Copy `config.example.json` to `config.json`:

```json
{
  "backend": "ibm",
  "mode": "sampler",
  "shots": 1024,
  "options": {
    "ibm_token": "your IBM Quantum API key",
    "instance": "your instance (CRN or name)",
    "device": "ibm_aachen"
  }
}
```

`config.json` holds a personal token: it is listed in `.gitignore`, and must never be committed. A token can also be
read from the environment: `"ibm_token": "env:IBM_TOKEN"`.

**When it is read.** The quantum-CPU tools read the repository's `config.json` by default. The QISA runtimes read
a config only when one is given (`qarm_exec.py --qpu` or `--config`, `qarm-run -c`, `config=` for the plugin,
`QARM_CONFIG` for libqarm), so no QISA run spends QPU time unless asked.

### Common keys

| Key | Meaning |
| --- | --- |
| `backend` | `simulator`: exact simulation. `aer`: Qiskit Aer, sampled. `ibm`: IBM Quantum hardware. `preview`: the noise model of an IBM device (`qcpu_run.py`, `qarm_exec.py`). `qdmi`: a QDMI device (libqarm). `qrmi`: a QPU scheduled with QRMI (libqarm). `cudaq`: CUDA-Q (`qarm_exec.py`). libqarm also takes `exact` |
| `mode` | the Qiskit Runtime primitive: `sampler` |
| `shots` | measurements per run (default 1024) |
| `options` | settings of the chosen backend, below |

### Backend options

| Backend | Option | Meaning |
| --- | --- | --- |
| `ibm` | `ibm_token` | API key, or `env:VAR` |
| | `instance` | the instance, by CRN or name |
| | `device` | a device name, or `least_busy` |
| | `channel` | default `ibm_quantum_platform` |
| | `optimization_level` | Qiskit's transpiler level (default 1) |
| | `readout_mitigation` | readout correction in the same job (default `true`; QISA) |
| | `poll_seconds` | how often a job is polled (default 5; libqarm) |
| `aer` | `method` | default `matrix_product_state` |
| `preview` | `device` | `fez`, `torino`, ... |
| `cudaq` | `target` | a CUDA-Q target, e.g. `nvidia` |

### `qdmi`

| Option | Meaning |
| --- | --- |
| `driver` | the QDMI driver library (required) |
| `device` | the device's name or ID; needed when the session has more than one |
| `token` | `QDMI_SESSION_PARAMETER_TOKEN`, or `env:VAR` |
| `format` | `qasm3` or `qasm2`, when the device takes both (default `qasm3`) |
| `bit_order` | how a shot's string lists the classical bits: `msb_first` (default) or `lsb_first` |
| `hardware` | `true` when the device is quantum hardware: `QCAPS` reports it and `QRAND` vouches for its bytes |
| `poll_seconds`, `readout_mitigation` | as for `ibm` |

### `qrmi`

| Option | Meaning |
| --- | --- |
| `library` | QRMI's C library (default: `libqrmi.so` on the library path) |
| `resource` | the resource, such as a device's name (default: the first of `QRMI_JOB_QPU_RESOURCES`, which a Slurm job has) |
| `type` | its QRMI type: `ibm-quantum-compute-service` (default) or `ibm-quantum-system` |
| `settings` | the resource's QRMI settings, without the `<resource>_` prefix; a value `env:VAR` is read from the environment. Without `settings`, QRMI reads `<resource>_QRMI_*` from the environment |
| `hardware` | `0` when the resource is a simulator. By default it is quantum hardware: `QCAPS` reports it and `QRAND` vouches for its bytes |
| `poll_seconds`, `readout_mitigation` | as for `ibm` |

### Quantum-CPU keys

| Key | Meaning |
| --- | --- |
| `arch` | architecture for `.c` input and raw binaries when `--arch` is not given: `arm64` (default), `riscv64`, `riscv32`, `x86_64` |
| `register_width` | W, bits per register (8 to 16); `auto` = the smallest W that holds the code and data addresses |
| `registers` | `auto` = only registers the code uses; `all` = X0..X30; or a list |
| `memory_words` | data memory in 4-byte cells; `auto` = enough for the output log, data, user cells and stack |
| `max_steps` | machine cycles in the circuit; `auto` = what the CPU reference needed |
| `isa` | `full` = every supported instruction class; `auto` = only the classes the program uses |
| `memory_select` | `tree` (default): one binary decoder per address; `comparator`: one comparator per slot. x86-64 has only `tree` |
| `compiler` | for `.c` input: `auto`, `clang`, `gcc`, or a command |
| `cflags` | default `["-O1", "-fno-stack-protector"]` |
| `output_records` | how many `printf`/`puts`/`putchar` calls the output log keeps (default 32) |
| `stack_bytes` | stack reserved at the top of data memory (default 256) |

## Environment variables

### QISA

| Variable | Read by | Meaning |
| --- | --- | --- |
| `QARM_CONFIG` | libqarm, the QEMU plugin | config file |
| `QARM_BACKEND` | libqarm, the QEMU plugin | overrides `"backend"` |
| `QARM_SEED` | libqarm | repeatable `simulator` runs |
| `QARM_SV_CACHE_MB` | `qarm_sv.h` | memory for kept Hamiltonian factors (default 1024) |
| `OMP_NUM_THREADS` | `qarm_sv.h` with OpenMP | threads |
| `QARM_ORACLE_CACHE` | `qarm_exec.py` | directory that keeps built oracles across runs |
| `QCPU_SEED` | `qarm_exec.py` | repeatable measurements |
| `QARM_QEMU_DIR`, `QARM_PLUGIN`, `QARM_PYTHON`, `QEMU_LD_PREFIX` | `qarm-run` | QEMU, plugin, Python, guest libraries |
| `QARM_CC`, `QARM_CLANG`, `QARM_AUTO_PLUGIN` | `qarm-cc` | compilers, QArmAuto plugin |

### Quantum CPU (programs built with qcpucc)

| Variable | Values | Default |
| --- | --- | --- |
| `QCPU_MODE` | `qcpu`, `qoracle`, `native` | the built mode (the first if both) |
| `QCPU_VERIFY` | `1`: compare every call with the native body; `0`: do not | `1` |
| `QCPU_EXACT` | `1`: a call needs a guarantee; `0`: unchecked results allowed | `1` |
| `QCPU_ON_FAIL` | `abort`, `native`, `status` | `abort` |
| `QCPU_SEED` | an integer: repeatable runs | |
| `QCPU_BACKEND` | `native`: the older name of `QCPU_MODE=native` | |

See [qcpucc](../quantum-cpu/qcpucc.md#settings).
