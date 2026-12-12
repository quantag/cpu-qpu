// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Quantag IT Solutions GmbH
//
// Checks of the web add-in's adapter (adapter.js) on libqarm.wasm in Node.js: Excel's values in, cells out, the same
// as the XLL add-in gives (bindings/excel/qnative_xll.c). Prints "ok" at the end.
//   node bindings/excel-web/test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { Library } from "../js/libqarm.js";
import { argIn, resultOut, qnCall } from "./adapter.js";

const lib = await Library.load(undefined, { host: "Excel (JavaScript)", onMessage: null, env: { QARM_SEED: 7 } });
const call = (name, ...args) => qnCall(lib, name, args);

// arguments
assert.equal(argIn(undefined), undefined);
assert.equal(argIn(null), undefined);
assert.equal(argIn([[""]]), undefined, "an empty cell alone is left out");
assert.equal(argIn([["h 0"]]), "h 0", "one cell is a value");
assert.equal(argIn([[1000]]), 1000);
assert.equal(argIn(true), 1);
assert.deepEqual(argIn([["h", 0, ""], ["cx", "0 1", ""]]), [["h", 0, ""], ["cx", "0 1", ""]], "a range is a grid");
assert.deepEqual(argIn([[0, 0.5, 1]]), [[0, 0.5, 1]], "a row of several cells stays a grid");

// results
assert.deepEqual(resultOut(5), [[5]]);
assert.deepEqual(resultOut([["00", 1], ["11"]]), [["00", 1], ["11", ""]], "rows are made the same length");
assert.deepEqual(resultOut([[NaN, null]]), [[{ error: "#NUM!" }, ""]]);

// QNATIVE names this host
const v = call("QNATIVE");
assert.match(v[0][0], /^QNative for Excel \(JavaScript\) 1\.1 \(libqarm [0-9.]+, QISA [0-9.]+\); backend exact/);

// QCOUNTS: text, one cell, or a range of gates give a Bell pair
for (const circuit of ["h 0; cx 0 1", [["h 0; cx 0 1"]], [["h", 0], ["cx", "0 1"]]]) {
  const r = call("QCOUNTS", circuit, [[1000]]);
  assert.equal(r.length, 2);
  assert.deepEqual(r.map((x) => x[0]), ["00", "11"]);
  assert.equal(r[0][1] + r[1][1], 1000);
}
const only = call("QCOUNTS", "h 0; cx 0 1", 1000, null, [["01", "11"]]);
assert.equal(only.length, 1); assert.equal(only[0][0], 0, "01 never comes");

// QENERGY, QVQE, QEVOLVE, QAOA as in bindings/js/README.md
assert.ok(Math.abs(call("QENERGY", "ZZ 0.5; XI 0.2", "ry 0 p0; cx 0 1", [[0.4]])[0][0] - 0.5) < 1e-9);
const h2 = [["II", -1.0524], ["IZ", 0.3979], ["ZI", -0.3979], ["ZZ", -0.0113], ["XX", 0.1809]];
const vqe = call("QVQE", h2, [["ry 0 p0; x 1; cx 0 1"]]);
assert.ok(Math.abs(vqe[0][0] + 0.72 - -1.1373) < 2e-3, `H2: ${vqe[0][0] + 0.72} Ha`);
const ev = call("QEVOLVE", [["X 1"]], [["Z"]], [[0, 0.5, 1, 1.5]]);
[1, Math.cos(1), Math.cos(2), Math.cos(3)].forEach((x, i) => assert.ok(Math.abs(ev[0][i] - x) < 1e-3));
const cut = [[0, 1, 2], [1, 2, 2], [2, 3, 2], [0, 3, 2], [0, 0, -2], [1, 1, -2], [2, 2, -2], [3, 3, -2]];
const qaoa = call("QAOA", cut);
assert.ok(["0101", "1010"].includes(qaoa[0][0]), qaoa[0][0]); assert.equal(qaoa[0][1], -4);

// QRAND: the shape asked for
const r = call("QRAND", [[2]], 3);
assert.equal(r.length, 2); assert.equal(r[0].length, 3); assert.ok(r.flat().every((x) => x >= 0 && x < 1));

// failures are text, as in the XLL add-in
assert.match(call("QCOUNTS", "frobnicate 0")[0][0], /^#QNATIVE! /);
assert.match(call("QCOUNTS", "h 0", 10, "ibm")[0][0], /^#QNATIVE! the ibm backend .*\(qnative\.xll\); here, use exact or simulator$/);
assert.match(call("QRAND", 1, 1, "qdmi")[0][0], /^#QNATIVE! the qdmi backend /);

// functions.json describes exactly these functions, with their arguments in the core's order
const meta = JSON.parse(readFileSync(new URL("./functions.json", import.meta.url)));
assert.deepEqual(meta.functions.map((f) => f.id), ["QNATIVE", "QRAND", "QCOUNTS", "QENERGY", "QVQE", "QEVOLVE", "QAOA"]);
const nargs = { QNATIVE: 1, QRAND: 3, QCOUNTS: 4, QENERGY: 5, QVQE: 5, QEVOLVE: 6, QAOA: 5 };
for (const f of meta.functions) assert.equal(f.parameters.length, nargs[f.id], f.id);
const fjs = readFileSync(new URL("./functions.js", import.meta.url), "utf8");
assert.ok(fjs.includes(JSON.stringify(nargs).replace(/"/g, "").replace(/,/g, ", ").replace(/:/g, ": ").replace("{", "{ ").replace("}", " }")),
  "functions.js NARGS matches functions.json");

console.log(`${v[0][0].split(";")[0]}; Bell pair, H2 ${(vqe[0][0] + 0.72).toFixed(4)} Ha, QEVOLVE, QAOA ${qaoa[0][0]}, QRAND, refusals`);
console.log("ok");
