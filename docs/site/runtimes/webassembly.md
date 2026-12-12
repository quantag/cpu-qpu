# WebAssembly: browsers and Node.js

QNative for JavaScript puts quantum computing into web pages and Node.js programs. The module, `libqarm.wasm`, is
libqarm compiled to WebAssembly, with the QNative functions of the [Excel add-in](excel.md) and the
[PostgreSQL extension](postgres.md) built in. A call such as `q.QCOUNTS("h 0; cx 0 1", 1000)` runs a circuit in the
browser and returns each outcome with its count. It is three files, about 290 KB in all, with no dependencies, no server
and nothing to install.

```js
q.QRAND()                                              // a random number from 0 to 1
q.QCOUNTS("h 0; cx 0 1", 1000)                         // a circuit run 1000 times: [["00", 507], ["11", 493]]
q.QENERGY("ZZ 0.5; XI 0.2", "ry 0 p0; cx 0 1", [0.4])  // the energy of a Hamiltonian
q.QVQE("ZZ 1; XI 0.5; IX 0.5", "ry 0 p0; ry 1 p1; cx 0 1")  // the lowest energy (VQE) and its parameters
q.QEVOLVE("X 1", "Z", [0, 0.25, 0.5])                  // an observable at each time
q.QAOA("0 1 2; 0 -1; 1 -1")                            // the bits that make a cost smallest (QAOA)
q.QNATIVE()                                            // what is loaded
```

The functions are the same as in Excel and SQL, with the same names, arguments and results, because all three are
adapters of one core (`bindings/core`). Under them is the whole libqarm API: circuits as gate lists, dynamic circuits
with mid-circuit measurements, VQE with gradients, time evolution with error bounds, and the oracle instructions.

Everything runs on the visitor's or the server's own processor, on the **exact** and **simulator** backends.
Try it now on the [Playground](../playground.md), which is this module running in this site.

It is for web pages that show or teach quantum computing, for interactive demos and notebooks, for Node.js services
and tools, and for any place where a native library cannot go.

## Quick start in a web page

1. **Get the three files** from `bindings/js` in the repository: `libqarm.js`, `wasi.js` and `libqarm.wasm`. Put
   them in a folder of your site, such as `qnative/`.
2. **Import the module** in a page, as below.
3. **Serve the folder** over HTTP. A browser does not load modules from `file://`. For a quick test:
   `python3 -m http.server`, then open `http://localhost:8000/`. Any static host works, GitHub Pages included; the
   server should send `libqarm.wasm` as `application/wasm`, which they do.

```html
<pre id="out"></pre>
<script type="module">
  import { Library } from "./qnative/libqarm.js";
  const q = await Library.load();                   // fetches libqarm.wasm beside libqarm.js
  const counts = q.QCOUNTS("h 0; cx 0 1", 1000);
  document.getElementById("out").textContent = counts.map(([o, n]) => `${o}: ${n}`).join("\n");
</script>
```

The page shows `00: 507` and `11: 493`, or numbers close to them: a Bell pair, measured 1000 times in the browser.

## Quick start in Node.js

Node.js 18 or newer runs the same files, with nothing to install:

```bash
git clone https://github.com/quantag/cpu-qpu && cd cpu-qpu
node bindings/js/examples/demo.mjs
```

```
libqarm 1.0.0 (QISA 1.4), backend exact
Bell: 00 453, 11 547
H2: E = -1.137306 Ha at theta = -2.9181 (exact ground state -1.137306 Ha)
```

In your own program, import `bindings/js/libqarm.js`, or copy the three files beside it. The folder is also an npm
package (`bindings/js/package.json`), so `npm install path/to/cpu-qpu/bindings/js` adds it to a project as
`libqarm`.

```js
import { Library } from "libqarm";
const q = await Library.load();
console.log(q.QNATIVE());
// QNative for JavaScript 1.1 (libqarm 1.0.0, QISA 1.4); backend exact: exact results on this computer; config: none
```

## The functions

Each function has a page of its own, with its arguments, its defaults and its call on every platform:
[QNative functions](../functions/overview.md).

Arguments in brackets can be left out: pass `undefined` or `null`, or stop early.

| function | returns |
| --- | --- |
| `q.QRAND([rows], [columns], [backend])` | a number from 0 to 1, or rows of them |
| `q.QCOUNTS(circuit, [shots], [backend], [outcomes])` | rows `[outcome, count]`; with `outcomes` (such as `["00", "11"]`), the counts of those, in one row |
| `q.QENERGY(hamiltonian, ansatz, parameters, [shots], [backend])` | the energy; for several rows of parameters, a row for each |
| `q.QVQE(hamiltonian, ansatz, [start], [backend], [iterations])` | one row: the lowest energy found, then its parameters |
| `q.QEVOLVE(hamiltonian, observable, times, [initial], [accuracy], [backend])` | one row: the observable's value at each time |
| `q.QAOA(cost, [layers], [shots], [backend], [iterations])` | one row `[bits, cost, share, mean]`: the bits with the lowest cost found. The cost is rows `[i, j, w]`, or text; see [Optimization with QAOA](excel.md#optimization-with-qaoa). From v1.7.0 on |
| `q.QNATIVE([backend])` | the version, and what the backend is |
| `q.call(name, ...arguments)` | any of them by name |

What differs from Excel is only what a sheet has and JavaScript has not:

- A range of cells is text (`"h 0; cx 0 1"`), or an array of rows (`[["h", 0], ["cx", 0, 1]]`).
- A list of numbers is an array: `[0, 0.25, 0.5]` is one row, `[[0.4], [0.8]]` two rows of one parameter.
- A result of one cell is a value; a result that would fill cells is an array of rows.
- A call that cannot run throws a `QarmError` with the core's message, such as
  `circuit: unknown gate "hh" (x y z h s sdg t tdg sx rx ry rz cx cz swap ccx)`.

Circuits, Hamiltonians and ansätze are written as in Excel; see
[Writing circuits and Hamiltonians](excel.md#writing-circuits-and-hamiltonians). The last character of a Pauli
string, and of an outcome, is qubit 0.

## The library underneath

For more than the six functions, the same `Library` has the libqarm API of the Python, C# and Rust bindings:

```js
import { Library, Hamiltonian, Ansatz } from "./libqarm.js";
const q = await Library.load();

q.counts(3, [["h", 0], ["cx", 0, 1], ["cx", 1, 2]], { shots: 1000 });        // { '000': 492, '111': 508 }
q.counts(2, [["h", 0], ["measure", 0, 0], ["x", 1, { if: [0, 1, 1] }], ["measure", 1, 1]],
         { shots: 400, clbits: 2 });                                         // a dynamic circuit: feed-forward

const h2 = new Hamiltonian(2, [["II", -1.0524], ["IZ", 0.3979], ["ZI", -0.3979], ["ZZ", -0.0113], ["XX", 0.1809]], 0.72);
const vqe = q.vqe(h2, new Ansatz(2, 1, [["ry", 0, 0], ["x", 1], ["cx", 0, 1]]));
vqe.energies([[-2.9], [-2.8]]);           // [[E, standard error], ...]: one batch
vqe.gradient([0.2]);                      // [E, [dE/dθ]]: adjoint differentiation
vqe.sample([-2.918], { shots: 100 });     // bitstrings of the ansatz state
vqe.close();

q.evolve(new Hamiltonian(1, [["X", 1]]), new Hamiltonian(1, [["Z", 1]]), [0, 0.5, 1]);  // { values, bound, ... }
q.oracle(text).search();                  // QSEARCH on an oracle from tools/qarm_oracle.py
```

| call | returns |
| --- | --- |
| `await Library.load([source], { env, onMessage, host })` | a runtime. `source`: another URL or path of `libqarm.wasm`, or its bytes. `env`: settings at start, such as `{ QARM_SEED: 7 }`. `onMessage(text)`: the runtime's reports (default: the console; `null`: none). `host`: the name `QNATIVE()` gives (default `JavaScript`) |
| `q.circuit`, `q.dcircuit`, `q.counts` | a circuit's shots (QCIRC), with mid-circuit measurements, resets, conditions and parity (QDCIRC) |
| `q.vqe(h, ansatz)` | `energies`, `energy`, `gradient`, `sample`, `close` |
| `q.evolve(h, observable, times, { eps, ... })` | values at each time, with the error bound (QEVOLVE) |
| `q.oracle(text)` | `search`, `min`, `count`, `period`, `simon`, `bv` |
| `q.set(name, value)`, `q.get(name)` | settings: `QARM_BACKEND` (`exact`, `simulator`), `QARM_SEED`, `QARM_QUIET` |
| `q.caps()`, `q.rand(n)`, `q.version`, `q.isa`, `q.backend` | the runtime |

Details: `bindings/js/README.md`.

## Backends

| backend | in WebAssembly |
| --- | --- |
| `exact` | the default: exact results, a state vector of up to 24 qubits |
| `simulator` | the same state, measured: counts and energies with shot noise. `QARM_SEED` repeats a run |
| `ibm`, `qdmi` | not here: a call that names them throws `QarmError` |

**Why no quantum computer from the browser.** Sending a job to IBM Quantum takes your API key, and a web page cannot
keep a key secret: anyone who opens the page can read it. A QPU is therefore reached from a place that keeps the key: the [Excel add-in](excel.md), the
[PostgreSQL extension](postgres.md), the native [libqarm](libqarm.md) and its Python, C# and Rust bindings, or a
service of your own that a page calls.

## What to know

- **A call blocks** until its result is ready. The exact backend takes milliseconds for a few qubits and grows ×2
  with each qubit. For 20 qubits and more in a page, run the module in a Web Worker, so the page stays responsive.
- **Memory.** A browser gives a WebAssembly module up to 4 GB; 24 qubits need about 768 MB of state.
- **One `Library` is one runtime**, with its own settings and memory. Create several for independent runtimes, one
  in each worker.
- **Random numbers** from `QRAND` here are pseudo-random: `q.rand(n).quantum` is `false`. Quantum random bytes come
  from measured qubits on a device.
- **Browsers:** current Chrome, Edge, Firefox and Safari. They need ES modules, WebAssembly and `BigInt`, which all
  of them have had since 2021.

## How it works

1. `Library.load()` fetches `libqarm.wasm` (or reads it in Node.js) and instantiates it. The module is C compiled
   with [wasi-sdk](https://github.com/WebAssembly/wasi-sdk): libqarm, the QISA runtime, and the QNative core.
2. The module expects a few system calls of WASI: the console, the clock, settings, random bytes. `wasi.js` gives it
   those, about a hundred lines, so neither the browser nor Node.js needs a WASI library. It has no files and no
   network.
3. A call such as `q.QCOUNTS("h 0; cx 0 1", 1000)` writes its arguments into the module's memory as the core's cells,
   and calls the core (`qnative_core.c`), as the Excel and PostgreSQL adapters do.
4. The core reads the text as a circuit and calls libqarm, which runs it on its state vector and samples the shots.
   The [Excel page](excel.md#how-it-works) describes these steps.
5. The adapter reads the result back from the module's memory: outcome and count in rows.

## Build it

`libqarm.wasm` is in the repository, so nothing needs building. After a change to `runtime/libqarm` or
`bindings/core`, build it again:

```bash
bindings/js/build.sh                     # downloads wasi-sdk 25 into ~/.cache/qarm the first time
python3 -m tests.test_js
```

The build is reproducible: the same sources give the same bytes. `tests/test_js.py` builds the module, checks that
it equals the one in the repository, and runs the binding's checks in Node.js: those of the Python binding, and the
QNative functions against exact values. CI runs it on every change.

| file in `bindings/js` | |
| --- | --- |
| `libqarm.wasm` | libqarm and the QNative core, compiled to WebAssembly |
| `libqarm.js` | the module's JavaScript: `Library`, the functions, `Hamiltonian`, `Ansatz`, `Oracle` |
| `wasi.js` | the system calls the module needs |
| `build.sh` | builds `libqarm.wasm` with wasi-sdk |
| `examples/demo.mjs`, `test.mjs` | the Node.js demo and the checks |
| `package.json` | the npm package `libqarm` |
