// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Quantag IT Solutions GmbH
//
// node bindings/js/test.mjs: libqarm.wasm from Node.js, the same checks as the Python binding's in
// tests/test_libqarm_shared.py. Prints "ok" at the end; any failure throws.
import assert from "node:assert/strict";
import { Library, Hamiltonian, Ansatz, QarmError } from "./libqarm.js";

const messages = [];
const q = await Library.load(undefined, { onMessage: (m) => messages.push(m) });
console.log("libqarm", q.version, "QISA", q.isa, q.backend);
assert.equal(q.backend, "exact");
const caps = q.caps();
assert.equal(caps.version, 1);
assert.ok(caps.qubits >= 20 && caps.features > 0);

const bell = q.counts(2, [["h", 0], ["cx", 0, 1]], { shots: 1000 });
assert.deepEqual(Object.keys(bell).sort(), ["00", "11"]);
assert.ok(bell["00"] > 400 && bell["11"] > 400, JSON.stringify(bell));
assert.ok(messages.some((m) => m.includes("QCIRC")), "reports reach onMessage");

q.set("QARM_BACKEND", "simulator");
q.set("QARM_SEED", "11");
assert.equal(q.backend, "simulator");
const a = q.circuit(3, [["h", 0], ["h", 1], ["h", 2]], { shots: 50 });
q.set("QARM_SEED", "11");
const b = q.circuit(3, [["h", 0], ["h", 1], ["h", 2]], { shots: 50 });
assert.deepEqual(a, b);
assert.ok(new Set(a).size > 4);
q.set("QARM_BACKEND", null); q.set("QARM_SEED", null);
assert.equal(q.backend, "exact");

const h2 = new Hamiltonian(2, [["II", -1.052373245772859], ["IZ", 0.39793742484318045], ["ZI", -0.39793742484318045],
                               ["ZZ", -0.01128010425623538], ["XX", 0.18093119978423156]], 0.7199689944489797);
const ans = new Ansatz(2, 1, [["ry", 0, 0], ["x", 1], ["cx", 0, 1]]);
const v = q.vqe(h2, ans);
assert.throws(() => q.set("QARM_BACKEND", "simulator"), (e) => e instanceof QarmError && /free it first/.test(e.message));
const thetas = Array.from({ length: 2001 }, (_, i) => [-Math.PI + 2 * Math.PI * i / 2000]);
const es = v.energies(thetas);
const m = es.reduce((best, e, i) => (e[0] < es[best][0] ? i : best), 0);
const [, g] = v.gradient(thetas[m]);
const s = v.sample(thetas[m], { shots: 400 });
assert.ok(Math.abs(es[m][0] + 1.137306) < 2e-5 && Math.abs(g[0]) < 0.01, JSON.stringify([es[m], g]));
assert.ok(s.every((x) => x === 1n || x === 2n));
v.close();
console.log("vqe", es[m][0].toFixed(6));

const ff = q.counts(2, [["h", 0], ["measure", 0, 0], ["x", 1, { if: [0, 1, 1] }], ["measure", 1, 1]],
                    { shots: 400, clbits: 2 });
assert.deepEqual(Object.keys(ff).sort(), ["00", "11"]);

const o = q.oracle("qarm-oracle 1 is_three 3 0 2 3\nccx 0 1 2\nz 2\nccx 0 1 2\n");
assert.equal(o.search(), 3);
assert.equal(o.qubits, 3);
o.close();
assert.deepEqual(q.oracle("qarm-oracle 2 xor5 6 0 3 3 3 5\ncx 0 3\ncx 1 4\ncx 2 5\nx 3\nx 5\n").min(), [5, 0]);

const X = new Hamiltonian(1, [["X", 1]]), Z = new Hamiltonian(1, [["Z", 1]]);
const ts = Array.from({ length: 8 }, (_, i) => 0.1 * i);
const ev = q.evolve(X, Z, ts);
assert.ok(ev.values.every((val, i) => Math.abs(val - Math.cos(2 * ts[i])) <= Math.max(ev.bound, 1e-9) + 1e-9));

assert.throws(() => q.circuit(2, [["cx", 0, 0]], { shots: 10 }), (e) => e instanceof QarmError && /QCIRC refused/.test(e.message));
const r = q.rand(16);
assert.equal(r.bytes.length, 16);
assert.equal(r.quantum, false);

// the QNative functions of Excel and PostgreSQL (bindings/core)
assert.match(q.QNATIVE(), /^QNative for JavaScript .* backend exact/);
const qc = q.QCOUNTS("h 0; cx 0 1", 1000);
assert.deepEqual(qc.map((row) => row[0]), ["00", "11"]);
assert.equal(qc[0][1] + qc[1][1], 1000);
assert.deepEqual(q.QCOUNTS([["x", 0], ["cx", 0, 1]], 10), [["11", 10]]);
assert.deepEqual(q.QCOUNTS("x 0", 10, "exact", ["0", "1"]), [[0, 10]]);
assert.ok(Math.abs(q.QENERGY("ZZ 0.5; XI 0.2", "ry 0 p0; cx 0 1", [0.4]) - 0.5) < 1e-12);
assert.ok(Math.abs(q.QENERGY("II -1.052373245772859; IZ 0.39793742484318045; ZI -0.39793742484318045; " +
  "ZZ -0.01128010425623538; XX 0.18093119978423156; II 0.7199689944489797", "ry 0 p0; x 1; cx 0 1", [-2.9180556553221355])
  + 1.137306) < 1e-6);
const [vq] = q.QVQE("ZZ 1; XI 0.5; IX 0.5", "ry 0 p0; ry 1 p1; cx 0 1");
assert.ok(Math.abs(vq[0] + Math.SQRT2) < 1e-6, String(vq));
const [evo] = q.QEVOLVE("X 1", "Z", [0, 0.25, 0.5]);
evo.forEach((val, i) => assert.ok(Math.abs(val - Math.cos(2 * [0, 0.25, 0.5][i])) < 1e-3));
const qr = q.QRAND(2, 3);
assert.ok(qr.length === 2 && qr[0].length === 3 && qr.flat().every((x) => x >= 0 && x < 1));
// QAOA: the largest cut of a graph of 4 vertices and 5 edges (4 of them), as rows and as Z terms; a portfolio
const cut = [[0, 1, 2], [1, 2, 2], [2, 3, 2], [3, 0, 2], [0, 2, 2], [0, 0, -3], [1, 1, -2], [2, 2, -3], [3, 3, -2]];
const [qa] = q.QAOA(cut);
assert.ok(["0101", "1010"].includes(qa[0]) && qa[1] === -4 && qa[2] > 0.2 && qa[3] < -3.5 && qa.length === 4, String(qa));
const [qz] = q.QAOA("ZZII 0.5; IZZI 0.5; IIZZ 0.5; ZIIZ 0.5; IZIZ 0.5", 2, 500, "simulator");
assert.ok(["0101", "1010"].includes(qz[0]) && Math.abs(qz[1] + 1.5) < 1e-12, String(qz));
assert.deepEqual(q.QAOA("x0 -1")[0].slice(0, 3), ["1", -1, 1]);
const lcg = (() => { let s = 7; return () => (s = (s * 1103515245 + 12345) % 2147483648) / 2147483648; })();
const big = [];
for (let i = 0; i < 10; i++) for (let j = i; j < 10; j++) big.push([i, j, Math.round((2 * lcg() - 1) * 1000) / 1000]);
let low = Infinity, at = 0;
for (let b = 0; b < 1024; b++) {
  const c = big.reduce((sum, [i, j, w]) => sum + w * ((b >> i) & 1) * ((b >> j) & 1), 0);
  if (c < low) { low = c; at = b; }
}
const [qb] = q.QAOA(big);
assert.ok(Math.abs(qb[1] - low) < 1e-9 && parseInt(qb[0], 2) === at, JSON.stringify([qb, low, at.toString(2)]));
assert.throws(() => q.QAOA("XZ 1"), (e) => e instanceof QarmError && /only I and Z/.test(e.message));
assert.throws(() => q.QAOA("0 21 1"), (e) => e instanceof QarmError && /22 variables/.test(e.message));

// Hamiltonians of the same size, built one after another in the same memory: each energy is its own (the state
// vector's cache of a Hamiltonian is known by its terms, not by its address). One runtime, call after call, against
// a fresh runtime for each call.
{
  const calls = [];
  for (const hh of ["XI", "IX", "XX", "ZI", "IZ", "ZZ"]) for (const circ of ["h 0; h 1", "h 0", "h 1", "h 0; cx 0 1"]) calls.push([hh, circ]);
  const r = await Library.load(undefined, { onMessage: null });
  for (const [hh, circ] of calls) {
    const fresh = (await Library.load(undefined, { onMessage: null })).QENERGY(hh, circ);
    assert.ok(Math.abs(r.QENERGY(hh, circ) - fresh) < 1e-9, `QENERGY("${hh}", "${circ}") after other Hamiltonians`);
  }
}
assert.throws(() => q.QCOUNTS("hh 0"), (e) => e instanceof QarmError && /unknown gate "hh"/.test(e.message));
assert.throws(() => q.QCOUNTS("h 0", 10, "ibm"), QarmError);
console.log(`qnative functions: QCOUNTS, QENERGY (H2 -1.137306), QVQE (-1.414214), QEVOLVE, QRAND, QNATIVE, QAOA (cut 4 of 5 edges in ${Math.round(100 * qa[2])}% of the shots, the minimum of a cost of 10 bits ${qb[1].toFixed(3)})`);
console.log("ok");
