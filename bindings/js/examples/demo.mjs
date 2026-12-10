// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Quantag IT Solutions GmbH
//
// node bindings/js/examples/demo.mjs: a Bell pair and the H2 ground state from Node.js, with libqarm.wasm.
import { Library, Hamiltonian, Ansatz } from "../libqarm.js";

const q = await Library.load(undefined, { onMessage: null });         // null: no reports on the console
console.log(`libqarm ${q.version} (QISA ${q.isa}), backend ${q.backend}`);

const bell = q.counts(2, [["h", 0], ["cx", 0, 1]], { shots: 1000 });
console.log(`Bell: 00 ${bell["00"]}, 11 ${bell["11"]}`);

// H2 at 0.735 A (STO-3G, parity mapping, 2 qubits) and a one-parameter ansatz
const h2 = new Hamiltonian(2, [["II", -1.052373245772859], ["IZ", 0.39793742484318045],
  ["ZI", -0.39793742484318045], ["ZZ", -0.01128010425623538], ["XX", 0.18093119978423156]], 0.7199689944489797);
const ansatz = new Ansatz(2, 1, [["ry", 0, 0], ["x", 1], ["cx", 0, 1]]);
const vqe = q.vqe(h2, ansatz);
let theta = [0];
for (let i = 0; i < 100; i++) {                                     // gradient descent on QGRAD
  const [, grad] = vqe.gradient(theta);
  theta = [theta[0] - 0.5 * grad[0]];
}
const [e] = vqe.energy(theta);
console.log(`H2: E = ${e.toFixed(6)} Ha at theta = ${theta[0].toFixed(4)} (exact ground state -1.137306 Ha)`);
vqe.close();
