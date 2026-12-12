// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Quantag IT Solutions GmbH
//
// The Excel adapter of the QNative functions for the web add-in: Excel's values to libqarm.js's (bindings/js), and
// a result back to what a custom function returns. It does for Excel JavaScript what bindings/excel/qnative_xll.c
// does for the XLL add-in, so a formula gives the same cells in both:
//   - an argument left out, or an empty cell given alone, is left out;
//   - one cell (a 1 x 1 range) is a value; a larger range or an array is a grid, one statement in each row;
//   - a result of one cell is that value, a larger one an array for the cells; an empty cell is "";
//   - a failed call is the text "#QNATIVE! <the reason>", as in the XLL add-in; a call for the ibm or qdmi
//     backend says that a quantum computer needs the XLL add-in.
// Error cells in a result are { error: "#VALUE!" } or { error: "#NUM!" }: plain data, so a result can be posted from
// the worker; functions.js turns them into Excel's errors.

/** One argument as Excel passes it (a value, a matrix, null or undefined) to the value libqarm.js takes. */
export function argIn(v) {
  if (v === undefined || v === null) return undefined;
  if (Array.isArray(v)) {
    const rows = v.map((r) => (Array.isArray(r) ? r : [r]));
    if (rows.length === 1 && rows[0].length === 1) v = rows[0][0];
    else return rows.map((r) => r.map(cellIn));
  }
  const c = cellIn(v);
  return c === "" ? undefined : c;
}

function cellIn(c) {
  if (c === null || c === undefined) return "";
  if (typeof c === "boolean") return c ? 1 : 0;
  if (typeof c === "number" || typeof c === "string") return c;
  if (typeof c === "object" && "basicValue" in c) return cellIn(c.basicValue);    // an entity or a rich value
  return String(c);
}

function cellOut(c) {
  if (c === null || c === undefined) return "";
  if (typeof c === "number") return Number.isFinite(c) ? c : { error: "#NUM!" };
  if (typeof c === "string") return c;
  if (c instanceof Error) return { error: /NUM/.test(c.message) ? "#NUM!" : "#VALUE!" };
  return String(c);
}

/** A result of libqarm.js (a value or an array of rows) as rows of cells. */
export function resultOut(r) {
  if (!Array.isArray(r)) return [[cellOut(r)]];
  const rows = r.map((row) => (Array.isArray(row) ? row : [row]));
  const cols = Math.max(1, ...rows.map((row) => row.length));
  return rows.length ? rows.map((row) => Array.from({ length: cols }, (_, i) => cellOut(row[i]))) : [[""]];
}

/** Calls the QNative function `name` of `lib` (a libqarm.js Library) with Excel's arguments: rows of cells. */
export function qnCall(lib, name, args) {
  try {
    return resultOut(lib.call(name, ...args.map(argIn)));
  } catch (e) {
    const why = e && e.message ? e.message : String(e);
    const hw = /refused: (ibm|qdmi):/.exec(why);  // WebAssembly has no HTTP client and no QDMI drivers
    if (hw) return [[`#QNATIVE! the ${hw[1]} backend sends work to a quantum computer, which needs the QNative add-in for `
                     + "Windows desktop (qnative.xll); here, use exact or simulator"]];
    return [[`#QNATIVE! ${why}`]];
  }
}
