# Q-ARM on QDMI devices

Q-ARM programs can run on any quantum device behind **QDMI**, the Quantum Device Management Interface of the
Munich Quantum Software Stack ([github.com/Munich-Quantum-Software-Stack/QDMI](https://github.com/Munich-Quantum-Software-Stack/QDMI)).
QDMI is a C interface: a *driver* loads *device* libraries, and a *client* queries the devices and submits jobs
through one set of calls. libqarm, the native Q-ARM runtime, is a QDMI client. So the same program runs:

- natively, built with libqarm (`-DQARM_RUNTIME`);
- as an unmodified AArch64 binary under `qemu-aarch64` with the Q-ARM plugin.

Either way, only `config.json` changes. The program itself does not.

## Quick start

**1. Build the program with libqarm.** No QDMI installation is needed: libqarm carries QDMI's headers and loads
the driver at run time.

```
cc -O2 -DQARM_RUNTIME -iquote include -iquote runtime/libqarm/qdmi examples/qarm/ghz.c runtime/libqarm/*.c \
   -o ghz -lm -ldl -DQARM_NO_CURL
```

`-DQARM_NO_CURL` leaves out the IBM backend, which needs libcurl; the QDMI backend does not. With CMake, link the
`qarm` target of `runtime/libqarm`.

**2. Write `config.json`.**

```json
{
  "backend": "qdmi",
  "shots": 2000,
  "options": {
    "driver": "/opt/mqss/lib/libqdmi_driver.so",
    "device": "my-device",
    "token": "env:QDMI_TOKEN"
  }
}
```

**3. Run it.**

```
QARM_CONFIG=config.json ./ghz
```

libqarm reads a config only when `QARM_CONFIG` names one, so no run reaches a device unless asked.

**Under QEMU** the same config works with the plugin, and the program is the ordinary AArch64 build:

```
aarch64-linux-gnu-gcc -O1 -iquote include examples/qarm/ghz.c -o ghz-arm64 -lm
QARM_CONFIG=config.json qemu-aarch64 -L /usr/aarch64-linux-gnu \
   -plugin build/qemu/libqarm-qemu.so ./ghz-arm64
```

## Options

| option | meaning |
|---|---|
| `driver` | the QDMI driver library (required) |
| `device` | the device's name or ID; needed when the session has more than one device |
| `token` | the session token (`QDMI_SESSION_PARAMETER_TOKEN`), or `env:VAR` to read it from the environment; some drivers need one to submit jobs |
| `format` | `qasm3` or `qasm2`, when the device takes both (default `qasm3`) |
| `bit_order` | how a shot's result string lists the classical bits: `msb_first` (default: `c[n-1]` first, as OpenQASM and Qiskit print a register) or `lsb_first`. QDMI does not fix this, so check your device |
| `hardware` | `true` if the device is quantum hardware. `QCAPS` then reports hardware, and `QRAND` vouches for its random bytes. Default `false` |
| `poll_seconds` | how often a running job is checked (default 5) |
| `readout_mitigation` | `0` turns off the readout correction of VQE energies (default `1`) |

Top-level `shots` sets the shots per circuit, as for the other backends.

## What libqarm does

1. **Load the driver** named in `driver`, and check that its client ABI is 1.x.
2. **Open a session**, set the token if one is given, and choose the device by name or ID, or the only one.
3. **Read the device**:
   - its sites (the zones of neutral-atom devices are left out);
   - the coupling map (if the device reports none, every pair counts as coupled);
   - the operations and their fidelities, per coupler and per site's measurement;
   - the program formats it accepts.

   Couplers and qubits with an error of 0.5 or more are not used.
4. **Compile each circuit for that device.** This is the same compiler as libqarm's IBM backend
   (`runtime/libqarm/qarm_target.c`):
   - qubits are placed so that those which interact are neighbours;
   - SWAPs are routed along couplers;
   - each run of gates on one pair of qubits is rewritten with the fewest two-qubit gates it needs.

   The output uses the device's native gates: CZ or CX for two qubits, and rz with sx, ry or rx for one.
5. **Write and submit** the circuits:
   - **OpenQASM 3** on physical qubits, written `$index` with the sites' QDMI indices;
   - **OpenQASM 2** on `q[n]`, when that is the device's only format.

   A batch of circuits, such as one `QEXPECTN` call with its two readout calibrations, is one job with several
   programs. The job is polled while the program keeps working.
6. **Read the shots** back as strings and return them to the program as bits.

## What runs

| Q-ARM instruction | on a QDMI device |
|---|---|
| `QCIRC` (any circuit), `QRAND` | yes |
| `QVLOAD`, `QEXPECT`, `QEXPECTN`, `QGRAD`, `QVSAMPLE` (VQE, QAOA) | yes; energies readout-corrected |
| `QEVOLVE` with a product formula or qDRIFT | yes, as batches of circuits |
| `QDCIRC`, `PARITY` (dynamic circuits) | with OpenQASM 3 only; on an OpenQASM-2-only device they are refused (`W0 = 2`) with the reason |
| `QSESSION` | QDMI has no sessions of jobs; each job queues on its own |

When something fails, the instruction is refused and the program's own fallback runs. This covers a driver that
does not load, a device that is not found, a missing token, or a job the device rejects. The reason goes to stderr
as a `[qarm: ...]` line.

## How it is tested

`python3 -m tests.test_qdmi` builds QDMI's own example driver from QDMI's source, at the commit of the bundled
headers. To build from a local checkout instead, set `QDMI_SRC=/path/to/QDMI`; to skip the build, set
`QDMI_DRIVER=/path/to/a/built/driver`.

The driver loads `tests/qdmi_test_device.c`, a test device written for this: an ideal simulator behind the QDMI
device interface. Like a real device, it refuses:
- operations it does not have;
- two-qubit gates on uncoupled sites;
- its one broken coupler (fidelity 0.3).

Its site indices start at 100 in steps of 3, so a client that confuses positions with indices fails.

| test | result |
|---|---|
| `ghz.c`: GHZ on 5 qubits, Toffoli's truth table | correct; QCAPS reports `qdmi` |
| a random 7-qubit circuit U, then U⁻¹, on five device variants (a grid in cz+sx, cx+ry, a line in cz+rx, OpenQASM 2 only, every pair coupled) | all 400 shots return the input on every variant |
| `feedforward.c` (teleportation, a repetition code), `ghz_dynamic.c` (PARITY) | correct in every shot |
| `h2_vqe.c` | 0.8 mHa from the exact energy |
| no driver, not a driver, an unknown device, no token | refused with the reason |
| the AArch64 binary of `ghz.c` under `qemu-aarch64` with the plugin (Linux, with `QARM_QEMU` set) | GHZ correct on the QDMI device |

CI runs it on Linux (x86-64 and ARM), macOS and Windows (the driver, the device and the programs as `.dll` and
`.exe` files built with clang), and the QEMU case on Linux.

## Limits

- **Not yet run on a production QDMI device.** All results above come from the test device through QDMI's
  example driver.
- **Result bit order.** QDMI does not say which end of a result string is bit 0. Set `bit_order` if your device
  differs from the OpenQASM convention.
- **Supported gate sets.** A device needs CZ or CX, and rz with sx, ry or rx. Other native gate sets are refused
  with the list of the device's operations.
- **Dynamic circuits** need OpenQASM 3.
- **Hardware is not detected.** libqarm cannot tell whether a device is hardware or a simulator, so set `hardware`
  yourself.

## Files

| file | |
|---|---|
| `runtime/libqarm/qarm_qdmi.c` | the QDMI client |
| `runtime/libqarm/qarm_target.c` | the device compiler, shared with the IBM backend |
| `runtime/libqarm/qdmi/` | QDMI's headers, unmodified (Apache-2.0 with LLVM exception), and where they come from |
| `tests/qdmi_test_device.c` | the test device |
| `tests/test_qdmi.py` | the tests |
| `docs/qarm_v2.md`, section 7 | libqarm's backends in context |
