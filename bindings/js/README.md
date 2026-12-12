# libqarm for JavaScript

libqarm, the QISA runtime of QNative, compiled to WebAssembly. One ES module for browsers and Node.js 18+, with
nothing else to install: `libqarm.js`, `wasi.js` and the 260 KB `libqarm.wasm`.

It has the QNative functions of the Excel add-in and the PostgreSQL extension (`q.QCOUNTS("h 0; cx 0 1", 1000)`,
`QRAND`, `QENERGY`, `QVQE`, `QEVOLVE`, `QAOA`, `QNATIVE`), and under them libqarm's API: circuits, dynamic circuits, VQE with
gradients, time evolution with proven error bounds, and the oracle instructions, on the **exact** and **simulator**
backends, in the browser or in Node.js. The documentation's [WebAssembly page](https://quantag.github.io/cpu-qpu/runtimes/webassembly.html)
describes it all. IBM Quantum and QDMI devices
need the native library (`libqarm.so`, `qarm.dll`; see `bindings/README.md`). Try it on the documentation's
[playground](https://quantag.github.io/cpu-qpu/playground.html).

## Use

```js
import { Library, Hamiltonian, Ansatz } from "./libqarm.js";

const q = await Library.load();                     // libqarm.wasm beside libqarm.js
console.log(q.version, q.isa, q.backend);           // 1.0.0 1.4 exact
console.log(q.counts(2, [["h", 0], ["cx", 0, 1]], { shots: 1000 }));     // { '00': 507, '11': 493 }

const h2 = new Hamiltonian(2, [["II", -1.0524], ["IZ", 0.3979], ["ZI", -0.3979], ["ZZ", -0.0113], ["XX", 0.1809]], 0.72);
const ansatz = new Ansatz(2, 1, [["ry", 0, 0], ["x", 1], ["cx", 0, 1]]);
const vqe = q.vqe(h2, ansatz);
const [e, err] = vqe.energy([-2.9184]);             // -1.137 Ha
const [e0, grad] = vqe.gradient([0.2]);
vqe.close();
```

```bash
node examples/demo.mjs           # Node.js: a Bell pair and the H2 ground state
node test.mjs                    # the binding's checks
```

In a page, serve the three files from your site and import `libqarm.js` as a module (`<script type="module">`).
`Library.load(url)` takes another location of `libqarm.wasm`, a path in Node.js, or the module's bytes.

## The QNative functions

The same names, arguments and results as in Excel and SQL (`bindings/core`): a string or an array of rows for a
circuit or a Hamiltonian, an array for a list of numbers; a one-cell result is a value, a larger one an array of rows.

```js
q.QCOUNTS("h 0; cx 0 1", 1000)                         // [["00", 507], ["11", 493]]
q.QENERGY("ZZ 0.5; XI 0.2", "ry 0 p0; cx 0 1", [0.4])  // 0.5
q.QVQE("ZZ 1; XI 0.5; IX 0.5", "ry 0 p0; ry 1 p1; cx 0 1")   // [[-1.4142, 1.5708, -2.3562]]
q.QEVOLVE("X 1", "Z", [0, 0.25, 0.5])                  // [[1, 0.8776, 0.5403]]
q.QAOA([[0, 1, 2], [0, 0, -1], [1, 1, -1]])            // [["10", -1, 0.508, -1]]: bits, cost, share of shots, mean
q.QRAND(2, 3); q.QNATIVE(); q.call("QCOUNTS", "h 0")
```

## API

The functions of the Python, C# and Rust bindings.

| Call | Returns |
| --- | --- |
| `await Library.load(source?, { env, onMessage, host })` | a runtime; `env`: settings at start (`QARM_SEED`, `QARM_BACKEND`); `onMessage(text)`: reports (default: the console; `null`: none); `host`: the name `QNATIVE()` gives (`JavaScript`) |
| `q.version`, `q.isa`, `q.backend`, `q.lastMessage` | strings |
| `q.set(name, value)`, `q.get(name)` | settings: `QARM_BACKEND` (`exact`, `simulator`), `QARM_SEED`, `QARM_QUIET`, ...; `null` restores the start value |
| `q.circuit(qubits, gates, { shots })` | one BigInt per shot, bit q = qubit q (QCIRC) |
| `q.dcircuit(qubits, clbits, gates, { shots })` | one BigInt per shot, the classical register (QDCIRC) |
| `q.counts(qubits, gates, { shots, clbits })` | `{ bitstring: count }`, the last character qubit (or clbit) 0 |
| `q.vqe(hamiltonian, ansatz)` | a `VQE`: `energies(thetas)`, `energy(theta)` → `[E, standard error]`; `gradient(theta)` → `[E, [dE/dθ]]`; `sample(theta, { shots })`; `close()` |
| `q.evolve(h, observable, times, { init, eps, method, order, steps, shots })` | `{ values, bound, err, method, order, steps }` (QEVOLVE) |
| `q.oracle(text)` | an `Oracle` from `tools/qarm_oracle.py`'s text: `search()`, `min()`, `count()`, `period()`, `simon()`, `bv()` |
| `q.caps()` | `{ version, features, qubits, flags, backend }` (QCAPS) |
| `q.rand(n)` | `{ bytes, quantum }`; `quantum` is false here: a simulator's bytes are pseudo-random |

Gates are arrays: `[name, qubit, ...]`, the angle last for `rx`, `ry`, `rz`; `["measure", qubit, clbit]`,
`["reset", qubit]` and `["parity", dst, mask]` in dynamic circuits; an object at the end adds a condition:
`["x", 1, { if: [lo, n, value] }]`. Pauli strings are read as Qiskit writes them: the last character is qubit 0.
A refused call throws `QarmError` with the runtime's reason. One `Library` is one runtime: create several for
several independent runtimes.

## Build

`libqarm.wasm` is committed, so nothing needs building. After a change to `runtime/libqarm`, rebuild it with
[wasi-sdk](https://github.com/WebAssembly/wasi-sdk) (downloaded into `~/.cache/qarm` the first time):

```bash
bindings/js/build.sh                     # or WASI_SDK=/path/to/wasi-sdk bindings/js/build.sh
python3 -m tests.test_js                 # the rebuilt module must equal the committed one; Node.js checks
```

The module is WASI preview 1 as a reactor; `wasi.js` implements the few system calls it makes (console output, clock,
settings, random bytes), so no WASI library is needed in the browser or in Node.js.
