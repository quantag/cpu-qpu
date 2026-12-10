// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Quantag IT Solutions GmbH
//
// The documentation's playground: libqarm.wasm (bindings/js) in the browser.
import { Library, Hamiltonian, Ansatz } from "./libqarm.js";

const $ = (id) => document.getElementById(id);
const PRESETS = {
  "Bell pair": { qubits: 2, clbits: 0, gates: [["h", 0], ["cx", 0, 1]] },
  "GHZ, 5 qubits": { qubits: 5, clbits: 0, gates: [["h", 0], ["cx", 0, 1], ["cx", 1, 2], ["cx", 2, 3], ["cx", 3, 4]] },
  "Superposition of 3 qubits": { qubits: 3, clbits: 0, gates: [["h", 0], ["h", 1], ["h", 2]] },
  "Rotation RY(π/3)": { qubits: 1, clbits: 0, gates: [["ry", 0, 1.0471975511965976]] },
  "Toffoli on |11>": { qubits: 3, clbits: 0, gates: [["x", 0], ["x", 1], ["ccx", 0, 1, 2]] },
  "Teleportation (dynamic circuit)": { qubits: 3, clbits: 3, gates: [
    ["ry", 0, 1.0471975511965976], ["h", 1], ["cx", 1, 2], ["cx", 0, 1], ["h", 0],
    ["measure", 0, 0], ["measure", 1, 1],
    ["x", 2, { if: [1, 1, 1] }], ["z", 2, { if: [0, 1, 1] }], ["measure", 2, 2]] },
};

const fmtGates = (gs) => "[\n" + gs.map((g) => "  " + JSON.stringify(g)).join(",\n") + "\n]";
let q = null;

function showCode(qubits, clbits, gates, shots) {
  const opts = clbits ? `{ shots: ${shots}, clbits: ${clbits} }` : `{ shots: ${shots} }`;
  $("pg-code").textContent =
    `import { Library } from "./libqarm.js";\n` +
    `const q = await Library.load();\n` +
    `q.set("QARM_BACKEND", "${$("pg-backend").value}");\n` +
    `const counts = q.counts(${qubits}, ${JSON.stringify(gates)}, ${opts});`;
}

function histogram(counts, shots) {
  const el = $("pg-hist");
  el.textContent = "";
  const entries = Object.entries(counts).sort(([a], [b]) => (a < b ? -1 : 1));
  const max = Math.max(...entries.map(([, n]) => n));
  for (const [k, n] of entries.slice(0, 64)) {
    const row = document.createElement("div");
    row.className = "pg-bar";
    row.innerHTML = `<code>${k}</code><span class="pg-fill" style="width:${(100 * n / max).toFixed(1)}%"></span>` +
                    `<span class="pg-n">${n} (${(100 * n / shots).toFixed(1)}%)</span>`;
    el.appendChild(row);
  }
  if (entries.length > 64) el.insertAdjacentHTML("beforeend", `<p class="pg-note">… ${entries.length - 64} more outcomes</p>`);
}

function run() {
  const log = $("pg-log");
  log.hidden = true;
  try {
    const qubits = +$("pg-qubits").value, clbits = +$("pg-clbits").value, shots = +$("pg-shots").value;
    const gates = JSON.parse($("pg-gates").value);
    const msgs = [];
    q.onMessage((m) => msgs.push(m));
    q.set("QARM_BACKEND", $("pg-backend").value);
    const t0 = performance.now();
    const counts = q.counts(qubits, gates, clbits ? { shots, clbits } : { shots });
    $("pg-time").textContent = `${shots} shots in ${(performance.now() - t0).toFixed(1)} ms on the ${q.backend} backend`;
    histogram(counts, shots);
    showCode(qubits, clbits, gates, shots);
    if (msgs.length) { log.textContent = msgs.join("\n"); log.hidden = false; }
  } catch (e) {
    $("pg-hist").textContent = "";
    log.textContent = String(e.message || e);
    log.hidden = false;
  }
}

function vqe() {
  const h2 = new Hamiltonian(2, [["II", -1.052373245772859], ["IZ", 0.39793742484318045],
    ["ZI", -0.39793742484318045], ["ZZ", -0.01128010425623538], ["XX", 0.18093119978423156]], 0.7199689944489797);
  const ansatz = new Ansatz(2, 1, [["ry", 0, 0], ["x", 1], ["cx", 0, 1]]);
  q.onMessage(null);
  q.set("QARM_BACKEND", "exact");
  const v = q.vqe(h2, ansatz);
  let theta = [0];
  const trace = [];
  for (let i = 0; i < 40; i++) {
    const [e, g] = v.gradient(theta);
    trace.push(e);
    theta = [theta[0] - 0.5 * g[0]];
  }
  const [e] = v.energy(theta);
  trace.push(e);
  v.close();
  $("pg-vqe-out").textContent = `E = ${e.toFixed(6)} Ha after ${trace.length - 1} steps (exact: −1.137306 Ha)`;
  plot(trace);
}

function plot(ys) {
  const svg = $("pg-vqe-plot"), W = 600, H = 200, L = 56, B = 24;
  const lo = Math.min(...ys, -1.14), hi = Math.max(...ys);
  const x = (i) => L + (W - L - 10) * i / (ys.length - 1), y = (v) => 10 + (H - 10 - B) * (hi - v) / (hi - lo);
  const path = ys.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join("");
  svg.innerHTML =
    `<line x1="${L}" y1="${y(-1.137306)}" x2="${W - 10}" y2="${y(-1.137306)}" class="pg-ref"/>` +
    `<text x="${W - 12}" y="${y(-1.137306) - 6}" text-anchor="end" class="pg-ax">exact −1.137306</text>` +
    `<path d="${path}" class="pg-line"/>` +
    `<text x="${L - 6}" y="${y(hi) + 4}" text-anchor="end" class="pg-ax">${hi.toFixed(2)}</text>` +
    `<text x="${L - 6}" y="${y(lo) + 4}" text-anchor="end" class="pg-ax">${lo.toFixed(2)}</text>` +
    `<text x="${L}" y="${H - 6}" class="pg-ax">step 0</text>` +
    `<text x="${W - 10}" y="${H - 6}" text-anchor="end" class="pg-ax">step ${ys.length - 1}</text>`;
}

function preset(name) {
  const p = PRESETS[name];
  $("pg-qubits").value = p.qubits;
  $("pg-clbits").value = p.clbits;
  $("pg-gates").value = fmtGates(p.gates);
}

for (const name of Object.keys(PRESETS)) $("pg-preset").add(new Option(name, name));
$("pg-preset").addEventListener("change", (e) => preset(e.target.value));
preset("Bell pair");

try {
  q = await Library.load(new URL("./libqarm.wasm", import.meta.url), { onMessage: null });
  $("pg-status").textContent = `libqarm ${q.version}, QISA ${q.isa}, running in your browser (WebAssembly)`;
  $("pg-run").disabled = $("pg-vqe").disabled = false;
  $("pg-run").addEventListener("click", run);
  $("pg-vqe").addEventListener("click", vqe);
  run();
} catch (e) {
  $("pg-status").textContent = `libqarm.wasm could not be loaded: ${e.message || e}`;
}
