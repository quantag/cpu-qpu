# Playground

Run QNative in your browser. This page loads libqarm, the QISA runtime, compiled to WebAssembly
(`bindings/js`), and runs it here on your computer: nothing is sent to a server. The same library runs in Node.js,
and as a native library on IBM Quantum and QDMI devices ([libqarm](runtimes/libqarm.md)).

<div class="pg" id="pg">
<div class="pg-status" id="pg-status">Loading libqarm.wasm…</div>

<h2 id="a-circuit">A circuit</h2>
<p>Gates are <code>[name, qubit, ...]</code>, with the angle last for <code>rx</code>, <code>ry</code>, <code>rz</code>.
In a dynamic circuit, <code>["measure", qubit, clbit]</code>, <code>["reset", qubit]</code> and a condition
<code>{"if": [lo, n, value]}</code> at the end of a gate.</p>
<div class="pg-row">
<label>Example <select id="pg-preset"></select></label>
<label>Qubits <input id="pg-qubits" type="number" min="1" max="20" value="2"></label>
<label>Classical bits <input id="pg-clbits" type="number" min="0" max="20" value="0" title="0: every qubit is measured at the end"></label>
<label>Shots <input id="pg-shots" type="number" min="1" max="100000" value="1000"></label>
<label>Backend <select id="pg-backend"><option value="simulator">simulator</option><option value="exact">exact</option></select></label>
</div>
<textarea id="pg-gates" rows="6" spellcheck="false"></textarea>
<div class="pg-row"><button id="pg-run" class="btn" disabled>Run</button><span id="pg-time" class="pg-note"></span></div>
<div id="pg-hist" class="pg-hist"></div>
<pre class="pg-log" id="pg-log" hidden></pre>

<h2 id="the-h2-molecule">The H₂ molecule</h2>
<p>VQE for H₂ at 0.735 Å (STO-3G, 2 qubits, 5 Pauli terms): gradient descent with <code>QGRAD</code>, from θ = 0, to the
exact ground-state energy −1.137306 Ha.</p>
<div class="pg-row"><button id="pg-vqe" class="btn" disabled>Find the ground state</button><span id="pg-vqe-out" class="pg-note"></span></div>
<svg id="pg-vqe-plot" class="pg-plot" viewBox="0 0 600 200" role="img" aria-label="Energy per iteration"></svg>

<h2 id="the-same-in-your-code">The same in your code</h2>
<pre><code id="pg-code"></code></pre>
</div>

<script type="module" src="assets/qarm/playground.js"></script>

## Use it in your own pages and programs

```js
import { Library, Hamiltonian, Ansatz } from "./libqarm.js";      // bindings/js: libqarm.js, wasi.js, libqarm.wasm
const q = await Library.load();
console.log(q.counts(2, [["h", 0], ["cx", 0, 1]], { shots: 1000 }));   // { '00': 507, '11': 493 }
```

In Node.js: `node bindings/js/examples/demo.mjs`. The API is described in `bindings/js/README.md` and matches the
Python, C# and Rust bindings. In the browser and in Node.js the module has the exact and simulator backends; the
IBM Quantum and QDMI backends need the native library.
