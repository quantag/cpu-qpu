# Q-ARM on QRMI resources

Q-ARM programs can run on quantum resources managed by **QRMI**, the Quantum Resource Management Interface
([github.com/qiskit-community/qrmi](https://github.com/qiskit-community/qrmi)). HPC centres use QRMI to make QPUs
schedulable resources: a Slurm job asks for a QPU the way it asks for a GPU, and QRMI's plugin hands the job the
resource and its session. libqarm, the native Q-ARM runtime, is a QRMI client. So the same program runs:

- natively, built with libqarm (`-DQARM_RUNTIME`), inside a Slurm job or on a login node;
- as an unmodified AArch64 binary under `qemu-aarch64` with the Q-ARM plugin.

Only `config.json` changes. The program itself does not. This is the scheduling side; for devices behind the
Munich Quantum Software Stack's device interface, see [README-qdmi.md](README-qdmi.md).

## Quick start

**1. Build QRMI's C library**, once (Rust 1.91 or newer):

```
git clone https://github.com/qiskit-community/qrmi && cd qrmi
cargo build --release --lib          # target/release/libqrmi.so
```

**2. Build the program with libqarm.** QRMI is not needed at build time: libqarm loads `libqrmi.so` when the
program first uses the device.

```
cc -O2 -DQARM_RUNTIME -iquote include -iquote runtime/libqarm/qdmi examples/qarm/ghz.c runtime/libqarm/*.c \
   -o ghz -lm -ldl -DQARM_NO_CURL
```

`-DQARM_NO_CURL` leaves out the direct IBM backend, which needs libcurl; the QRMI backend does not.

**3. Write `config.json`** and run.

```json
{
  "backend": "qrmi",
  "shots": 2000,
  "options": {
    "library": "/opt/qrmi/lib/libqrmi.so",
    "resource": "ibm_kingston",
    "type": "ibm-quantum-compute-service",
    "settings": {
      "QRMI_IBM_QCS_ENDPOINT": "https://quantum.cloud.ibm.com/api/v1",
      "QRMI_IBM_QCS_IAM_ENDPOINT": "https://iam.cloud.ibm.com",
      "QRMI_IBM_QCS_IAM_APIKEY": "env:IBM_API_KEY",
      "QRMI_IBM_QCS_SERVICE_CRN": "crn:v1:bluemix:public:quantum-computing:..."
    }
  }
}
```

```
QARM_CONFIG=config.json ./ghz
```

**In a Slurm job** with QRMI's SPANK plugin, the job already knows its QPU. Leave out `resource`, `type` and
`settings`:

```json
{ "backend": "qrmi", "options": { "library": "/opt/qrmi/lib/libqrmi.so" } }
```

```
#SBATCH --qpu=ibm_kingston
QARM_CONFIG=config.json srun ./ghz
```

libqarm then takes the resource from `QRMI_JOB_QPU_RESOURCES` and `QRMI_JOB_QPU_TYPES` (or the older
`SLURM_JOB_QPU_*`), QRMI reads the resource's settings from the environment (`<resource>_QRMI_IBM_QCS_*`), and the
job's session (`QRMI_JOB_ACQUISITION_TOKEN`) is used and left open for the job.

## Options

| option | meaning |
|---|---|
| `library` | QRMI's C library (default: `libqrmi.so` on the library path) |
| `resource` | the resource, e.g. a backend name (default: the first of `QRMI_JOB_QPU_RESOURCES`) |
| `type` | its QRMI type: `ibm-quantum-compute-service` (default) or `ibm-quantum-system` |
| `settings` | the resource's QRMI settings, without the `<resource>_` prefix; a value `env:VAR` is read from the environment. Without `settings`, QRMI reads `<resource>_QRMI_*` from the environment |
| `hardware` | `0` if the resource is a simulator. Default: QPU hardware, so `QCAPS` reports hardware and `QRAND` vouches for its bytes |
| `poll_seconds` | how often a running task is checked (default 5) |
| `readout_mitigation` | `0` turns off the readout correction of VQE energies (default `1`) |

## What libqarm does

1. **Load QRMI's library** (`dlopen`, `LoadLibrary` on Windows) and check it has the calls libqarm needs.
2. **Create the resource** from config.json's settings or the environment, and **read the device** with
   `qrmi_resource_target`: IBM's backend configuration and properties (couplers, error rates).
3. **Acquire it once per program**, an IBM session, unless the job already holds one. Every circuit of the program
   runs in that session; it is released when the program exits.
4. **Compile each circuit** with libqarm's device compiler (`qarm_target.c`, shared with the `ibm` and `qdmi`
   backends): placement, routing, two-qubit blocks rewritten, in CZ, rz and sx.
5. **Run each batch as one QRMI task**: a Qiskit Sampler V2 payload of OpenQASM 3 circuits on physical qubits. A
   `QEXPECTN` call with its two readout calibrations is one task. Tasks are polled while the program keeps working.
6. **Read the result** (`data.c.samples`) and return the shots to the program as bits.

## What runs

| Q-ARM instruction | on a QRMI resource |
|---|---|
| `QCIRC` (any circuit), `QRAND` | yes |
| `QVLOAD`, `QEXPECT`, `QEXPECTN`, `QGRAD`, `QVSAMPLE` (VQE, QAOA) | yes; energies readout-corrected |
| `QEVOLVE` with a product formula or qDRIFT | yes, as batches of circuits |
| `QDCIRC`, `PARITY` (dynamic circuits) | yes, OpenQASM 3 with mid-circuit measurement and `if` |
| `QSESSION` | the program's QRMI session is held from the first circuit to exit |

When something fails, the instruction is refused (`W0 = 2`) and the program's own fallback runs. The reason goes
to stderr as a `[qarm: ...]` line, with QRMI's own error message.

## How it is tested

`python3 -m tests.test_qrmi` uses QRMI's real C library: `QRMI_LIBRARY=/path/libqrmi.so`, or the test builds it
with cargo from `QRMI_SRC` or a checkout of QRMI 0.28.1 (commit `3c65a4dc81f5`). Its IBM resource talks to
`tests/ibm_mock.py`, a local stand-in for IBM's REST API (IAM, backends, sessions, Sampler jobs on Aer with
ibm_fez's calibrated noise). No QPU time is used.

| test | result |
|---|---|
| `ghz.c`: GHZ on 5 qubits, Toffoli's truth table | correct; all tasks in one session, released at exit |
| a Slurm job's resource from the environment, with and without the job's session | correct; the job's session is used and left open |
| `feedforward.c`, `ghz_dynamic.c` (dynamic circuits) | correct in every shot |
| a random 7-qubit circuit U, then U⁻¹, routed on ibm_fez's heavy hex | all 400 shots return the input |
| `h2_vqe.c` on ibm_fez's noise | 4.3 mHa from the exact energy |
| no library, a library that is not QRMI, no resource, a Pasqal resource, a wrong API key | refused with the reason |
| the AArch64 binary of `ghz.c` under `qemu-aarch64` with the plugin (Linux, with `QARM_QEMU`) | correct through QRMI |

CI runs it on Linux with QRMI built from source and cached.

## Limits

- **Not yet run on a real QPU through QRMI**, nor inside a real Slurm cluster. The results above come from QRMI's
  library against the mock of IBM's API.
- **IBM resources only.** QRMI's other resource types (Pasqal, IQM, Alice & Bob, ...) take other payloads; libqarm
  refuses them with the reason.
- **QRMI's C ABI.** libqarm declares the few structures it passes (`QrmiPayload`, `QrmiConfigMap`) as QRMI 0.28
  lays them out. A later QRMI that changes them needs libqarm updated.

## Files

| file | |
|---|---|
| `runtime/libqarm/qarm_qrmi.c` | the QRMI client |
| `runtime/libqarm/qarm_ibm.c` | the Sampler payload and result parsing, shared with the `ibm` backend |
| `runtime/libqarm/qarm_target.c` | the device compiler |
| `tests/ibm_mock.py` | the mock of IBM's REST API, with the calls QRMI makes |
| `tests/test_qrmi.py` | the tests |
