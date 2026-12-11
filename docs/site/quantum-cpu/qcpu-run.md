# On a real quantum computer: `qcpu_run.py`

`qcpu_run.py` takes a phase oracle exported by `qcpucc --qcpu-export`, builds a quantum algorithm around it, and
runs it on a simulator, on the noise model of a real IBM device, or on a real IBM quantum computer. Two
algorithms are small enough for today's devices; both functions are in `examples/small_oracles.c`:

| Algorithm | C function | What it shows | On the noise model of IBM Fez |
| --- | --- | --- | --- |
| `bv`: Bernstein–Vazirani | `int hidden(int QCPU_BITS(8) x) { return __builtin_parity(x & 0xB5); }` | the hidden mask in **one** call; a classical program needs 8 | 181 = 0xB5 in 89% of shots (random guess: 0.4%); 22 two-qubit gates |
| `grover`: Grover's search | `int is_three(int QCPU_BITS(2) x) { return x == 3; }` | the marked input after one oracle call | 3 in 73% of shots (random: 25%); 155 two-qubit gates |

```bash
python3 qcpucc.py --qcpu-mode qoracle --qcpu-export oracle examples/small_oracles.c -o small_oracles
python3 qcpu_run.py bv oracle/hidden_phase.qasm --expect 0xB5 --backend preview   # noise model, no account
python3 qcpu_run.py bv oracle/hidden_phase.qasm --expect 0xB5 --backend ibm       # a real IBM quantum computer
python3 qcpu_run.py grover oracle/is_three_phase.qasm --expect 3 --backend preview
```

```
bv with hidden (int hidden(int x)) on preview: noise model of fake_fez (156 qubits); no account used
  circuit: 9 qubits, 1 oracle call(s), 22 two-qubit gates and depth 62 on the device; 1024 shots in 9.3 s
  x =    181  (10110101)     915 shots   89.4%
  the expected answer 181: 89.4% of shots (a random guess: 0.4%)
```

## Options

| Option | Meaning |
| --- | --- |
| `bv` or `grover` | the algorithm |
| `oracle` | `NAME_phase.qasm` written by `qcpucc --qcpu-export` |
| `--backend` | `simulator` (ideal), `aer`, `preview` (the noise model of an IBM device; no account), `ibm` (a real device); overrides `config.json` |
| `--iterations` | Grover iterations (default: for one solution) |
| `--expect` | the right answer, to report how often it was measured |
| `--shots` | overrides `config.json` |
| `--save FILE` | also write the result as JSON, with the job id |
| `--config FILE` | another configuration |

## Your IBM Quantum account

The free Open Plan is enough: these circuits take seconds. Copy `config.example.json` to `config.json` and fill in
your API key, instance and device. Git ignores `config.json`, so the key is never committed.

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

- `"device": "least_busy"` takes whichever device is least busy.
- `"ibm_token": "env:IBM_QUANTUM_TOKEN"` reads the key from that environment variable.
- `preview` takes `"options": {"device": "fez"}` (or `torino`, ...) and needs no account.

See [Configuration](../reference/configuration.md) for every key.

## Limits

Larger oracles are still too deep for today's noise: Grover on 3 and 4 bits with the circuits qoracle makes now.
`x == 3` should be one controlled-Z; it is 12 Toffoli gates today, because qoracle follows the machine code's
comparison literally. Smaller circuits for small functions are the next step.

`tests/test_qcpu_run.py` runs Bernstein–Vazirani and Grover on the simulators and the IBM device models.
