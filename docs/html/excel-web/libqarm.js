// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Quantag IT Solutions GmbH
//
// libqarm from JavaScript: the QISA runtime compiled to WebAssembly (libqarm.wasm), for browsers and Node.js, with
// nothing else to install. The same functions as the shared library's bindings (Python, C#, Rust): circuits,
// dynamic circuits, VQE, time evolution, oracles, random bytes. The module runs the exact and simulator backends;
// IBM Quantum and QDMI devices need the native library.
//
//   import { Library, Hamiltonian, Ansatz } from "./libqarm.js";
//   const q = await Library.load();                                  // libqarm.wasm beside this file
//   console.log(q.version, q.isa, q.backend);                          // 1.0.0 1.4 exact
//   console.log(q.counts(2, [["h", 0], ["cx", 0, 1]], { shots: 1000 }));   // { '00': 507, '11': 493 }
//
// Gates are arrays: [name, qubit, ...], with the angle last for rx, ry, rz; ["measure", qubit, clbit],
// ["reset", qubit] and ["parity", dst, mask] in dynamic circuits; an object at the end adds a condition:
// { if: [lo, n, value] }. Pauli strings are read as Qiskit writes them: the last character is qubit 0, and a
// shot's bitstring likewise ends with qubit (or clbit) 0. Settings (q.set) stand for libqarm's environment
// variables: QARM_BACKEND (exact, simulator), QARM_SEED, QARM_QUIET, ...

import { wasiImports, WasiExit } from "./wasi.js";

export { WasiExit };
export const GATES = { x: 1, y: 2, z: 3, h: 4, s: 5, sdg: 6, t: 7, tdg: 8, sx: 9, rx: 10, ry: 11, rz: 12, cx: 13,
  cz: 14, swap: 15, ccx: 16, measure: 17, reset: 18, parity: 19 };
export const OPS = { x: 1, h: 2, cx: 3, cz: 4, ry: 5, rz: 6, pauli_rot: 7 };
const ROTATIONS = new Set(["rx", "ry", "rz"]);

export class QarmError extends Error {}

const isNode = typeof process !== "undefined" && !!process.versions?.node;

async function wasmBytes(source) {
  if (source instanceof ArrayBuffer || ArrayBuffer.isView(source)) return source;
  const url = source ?? new URL("./libqarm.wasm", import.meta.url);
  if (isNode && (typeof url === "string" ? !/^https?:/.test(url) : url.protocol === "file:")) {
    const { readFile } = await import("node:fs/promises");
    return readFile(url);
  }
  const r = await fetch(url);
  if (!r.ok) throw new QarmError(`libqarm.wasm: ${r.status} ${r.statusText} (${url})`);
  return r.arrayBuffer();
}

/** A Pauli string (last character = qubit 0) as the (x, z) masks of qarm_isa.h: I X Z Y = 00 10 01 11. */
function pauli(s) {
  let x = 0n, z = 0n;
  const chars = [...s.toUpperCase()].reverse();
  chars.forEach((ch, q) => {
    if (!"IXYZ".includes(ch)) throw new Error(`${s}: a Pauli string has only I, X, Y and Z`);
    if (ch === "X" || ch === "Y") x |= 1n << BigInt(q);
    if (ch === "Z" || ch === "Y") z |= 1n << BigInt(q);
  });
  return [x, z];
}

/** H = constant + sum of c P: terms are [Pauli string, c] or [x mask, z mask, c]. */
export class Hamiltonian {
  constructor(qubits, terms, constant = 0) {
    this.qubits = qubits;
    this.constant = constant;
    this.terms = terms.map((t) => typeof t[0] === "string" ? [...pauli(t[0]), Number(t[1])]
                                                            : [BigInt(t[0]), BigInt(t[1]), Number(t[2])]);
  }
}

/** |init>, then ops in order: ["ry"|"rz", qubit, param, scale?], ["x"|"h", qubit], ["cx"|"cz", a, b],
 *  ["pauli_rot", "XZ", param, scale?]: exp(-i a G/2) for RY and RZ, exp(-i a P) for a Pauli rotation, with
 *  a = scale * theta[param]. */
export class Ansatz {
  constructor(qubits, params, ops, init = 0) {
    this.qubits = qubits;
    this.params = params;
    this.init = BigInt(init);
    this.ops = ops.map((op) => {
      const name = op[0].toLowerCase(), kind = OPS[name];
      if (!kind) throw new Error(`unknown operation ${op[0]} (one of ${Object.keys(OPS).join(", ")})`);
      if (name === "ry" || name === "rz") return { kind, q0: op[1], q1: 0, param: op[2], scale: op[3] ?? 1, x: 0n, z: 0n };
      if (name === "pauli_rot") {
        const [x, z] = pauli(op[1]);
        return { kind, q0: 0, q1: 0, param: op[2], scale: op[3] ?? 1, x, z };
      }
      if (name === "cx" || name === "cz") return { kind, q0: op[1], q1: op[2], param: 0, scale: 0, x: 0n, z: 0n };
      return { kind, q0: op[1], q1: 0, param: 0, scale: 0, x: 0n, z: 0n };
    });
  }
}

function gateRows(gates) {
  return gates.map((g) => {
    const opts = g.length && typeof g[g.length - 1] === "object" && !Array.isArray(g[g.length - 1]) ? g[g.length - 1] : null;
    if (opts) g = g.slice(0, -1);
    const name = String(g[0]).toLowerCase();
    if (!(name in GATES)) throw new Error(`unknown gate ${g[0]} (one of ${Object.keys(GATES).join(", ")})`);
    let cond = 0;
    if (opts?.if) {
      const [lo, n, v] = opts.if;
      cond = (0x80000000 | (n - 1) << 24 | (v & 0xff) << 8 | lo) >>> 0;
    }
    if (ROTATIONS.has(name) || name === "parity") return { kind: GATES[name], q: [g[1], 0, 0], cond, angle: Number(g[2]) };
    return { kind: GATES[name], q: [g[1] ?? 0, g[2] ?? 0, g[3] ?? 0], cond, angle: 0 };
  });
}

const bits = (v, width) => v.toString(2).padStart(width, "0");

/** The loaded libqarm.wasm. One instance is one runtime: one thread, its own settings. */
export class Library {
  /** source: a URL, a path (Node.js) or the module's bytes; default libqarm.wasm beside this file.
   *  options.env: settings at start (QARM_SEED, QARM_BACKEND, ...); options.onMessage(text): reports;
   *  options.host: the host's name in QNATIVE()'s text ("JavaScript"; the Excel add-in for the web says "Excel"). */
  static async load(source, options = {}) {
    const lib = new Library();
    lib._host = options.host || "JavaScript";
    lib._onMessage = options.onMessage !== undefined ? options.onMessage : (text, fd) => (fd === 2 ? console.error : console.log)(text);
    let memory = null;
    const { imports, flush } = wasiImports(() => memory, {
      env: options.env, write: (fd, text) => lib._onMessage && lib._onMessage(text, fd) });
    const bytes = await wasmBytes(source);
    const { instance } = await WebAssembly.instantiate(bytes, imports);
    memory = instance.exports.memory;
    lib._x = instance.exports;
    lib._flush = flush;
    lib._x._initialize?.();
    return lib;
  }

  // ------------------------------------------------------------- memory of the module
  get _dv() { return new DataView(this._x.memory.buffer); }
  get _u8() { return new Uint8Array(this._x.memory.buffer); }
  _alloc(n) { const p = this._x.malloc(Math.max(8, n)); if (!p) throw new QarmError("libqarm.wasm: out of memory"); this._u8.fill(0, p, p + Math.max(8, n)); return p; }
  _str(s) { const b = new TextEncoder().encode(String(s) + "\0"); const p = this._alloc(b.length); this._u8.set(b, p); return p; }
  _cstr(p) { if (!p) return null; const u = this._u8; let e = p; while (u[e]) e++; return new TextDecoder().decode(u.subarray(p, e)); }
  _call(fn, ...args) {
    try { return fn(...args); } finally { this._flush(); }
  }
  _with(fn) {                                       // frees what fn allocates through the `a` it gets
    const ptrs = [];
    const a = (n) => { const p = this._alloc(n); ptrs.push(p); return p; };
    try { return fn(a); } finally { for (const p of ptrs) this._x.free(p); }
  }
  _doubles(a, values) { const p = a(8 * Math.max(1, values.length)); const dv = this._dv; values.forEach((v, i) => dv.setFloat64(p + 8 * i, Number(v), true)); return p; }
  _readDoubles(p, n) { const dv = this._dv; return Array.from({ length: n }, (_, i) => dv.getFloat64(p + 8 * i, true)); }
  _readU64(p, n) { const dv = this._dv; return Array.from({ length: n }, (_, i) => dv.getBigUint64(p + 8 * i, true)); }
  _fail() { return new QarmError(this.lastMessage || "libqarm refused the call"); }

  _gates(a, gates) {                                 // qarm_gate: u8 kind, q0, q1, q2; u32 condition; double angle
    const rows = gateRows(gates), p = a(16 * Math.max(1, rows.length)), dv = this._dv;
    rows.forEach((r, i) => {
      const o = p + 16 * i;
      dv.setUint8(o, r.kind); dv.setUint8(o + 1, r.q[0]); dv.setUint8(o + 2, r.q[1]); dv.setUint8(o + 3, r.q[2]);
      dv.setUint32(o + 4, r.cond, true); dv.setFloat64(o + 8, r.angle, true);
    });
    return [p, rows.length];
  }
  _hamiltonian(a, h) {                               // qarm_pauli {u64 x, z; double c}; qarm_hamiltonian (wasm32)
    const t = a(24 * Math.max(1, h.terms.length)), p = a(24), dv = this._dv;
    h.terms.forEach(([x, z, c], i) => { dv.setBigUint64(t + 24 * i, x, true); dv.setBigUint64(t + 24 * i + 8, z, true); dv.setFloat64(t + 24 * i + 16, c, true); });
    dv.setUint32(p, h.qubits, true); dv.setUint32(p + 4, h.terms.length, true); dv.setFloat64(p + 8, h.constant, true); dv.setUint32(p + 16, t, true);
    return p;
  }
  _ansatz(a, an) {                                   // qarm_op (32 bytes); qarm_ansatz (wasm32)
    const o = a(32 * Math.max(1, an.ops.length)), p = a(32), dv = this._dv;
    an.ops.forEach((r, i) => {
      const b = o + 32 * i;
      dv.setUint8(b, r.kind); dv.setUint8(b + 1, r.q0); dv.setUint8(b + 2, r.q1); dv.setUint8(b + 3, r.param);
      dv.setFloat64(b + 8, r.scale, true); dv.setBigUint64(b + 16, r.x, true); dv.setBigUint64(b + 24, r.z, true);
    });
    dv.setUint32(p, an.qubits, true); dv.setUint32(p + 4, an.params, true); dv.setUint32(p + 8, an.ops.length, true);
    dv.setBigUint64(p + 16, an.init, true); dv.setUint32(p + 24, o, true);
    return p;
  }

  // ------------------------------------------------------------- the library
  get version() { const v = this._x.qarm_lib_version() >>> 0; return `${v >> 16}.${v >> 8 & 255}.${v & 255}`; }
  get isa() { const v = this._x.qarm_lib_isa() >>> 0; return `${v >> 8}.${v & 255}`; }
  get backend() { return this._cstr(this._x.qarm_lib_backend()); }
  get lastMessage() { return this._cstr(this._x.qarm_lib_last_message()) ?? ""; }

  /** A setting (as the environment variable `name`); null: back to the start value. */
  set(name, value) {
    this._with((a) => {
      const n = a(name.length * 3 + 1); this._u8.set(new TextEncoder().encode(name + "\0"), n);
      let v = 0;
      if (value != null) { const b = new TextEncoder().encode(String(value) + "\0"); v = a(b.length); this._u8.set(b, v); }
      if (this._call(this._x.qarm_lib_set, n, v) < 0) throw this._fail();
    });
  }
  get(name) { return this._with((a) => { const b = new TextEncoder().encode(name + "\0"); const n = a(b.length); this._u8.set(b, n); return this._cstr(this._x.qarm_lib_get(n)); }); }

  /** Reports go to fn(text) instead of the console; null: no reports. */
  onMessage(fn) { this._onMessage = fn; }

  /** QCAPS: version, features (QARM_F_* bits), qubits, flags (1 hardware, 2 measured, 4 async), backend. */
  caps() {
    return this._with((a) => {
      const p = a(64);
      this._call(this._x.qarm_rt_caps, p);
      const dv = this._dv;
      return { version: dv.getUint32(p, true), features: dv.getUint32(p + 4, true), qubits: dv.getUint32(p + 8, true),
               flags: dv.getUint32(p + 12, true), backend: this._cstr(p + 16) };
    });
  }

  /** QRAND: { bytes, quantum }: quantum is true only for bytes measured on a backend's qubits. */
  rand(n) {
    return this._with((a) => {
      const p = a(n), r = this._call(this._x.qarm_rt_rand, p, n);
      if (r < 0) throw this._fail();
      return { bytes: this._u8.slice(p, p + n), quantum: r === 1 };
    });
  }

  // ------------------------------------------------------------- circuits
  /** QCIRC: one BigInt per shot, every qubit measured at the end (bit q = qubit q). */
  circuit(qubits, gates, { shots = 1000 } = {}) {
    return this._with((a) => {
      const [g, n] = this._gates(a, gates), c = a(12), out = a(8 * shots), dv = this._dv;
      dv.setUint32(c, qubits, true); dv.setUint32(c + 4, n, true); dv.setUint32(c + 8, g, true);
      if (this._call(this._x.qarm_rt_circuit, c, shots, out) < 0) throw this._fail();
      return this._readU64(out, shots);
    });
  }

  /** QDCIRC: one BigInt per shot, the classical register (bit k = clbit k). */
  dcircuit(qubits, clbits, gates, { shots = 1000 } = {}) {
    return this._with((a) => {
      const [g, n] = this._gates(a, gates), c = a(20), out = a(8 * shots), dv = this._dv;
      dv.setUint32(c, qubits, true); dv.setUint32(c + 4, n, true); dv.setUint32(c + 8, clbits, true);
      dv.setUint32(c + 12, 0, true); dv.setUint32(c + 16, g, true);
      if (this._call(this._x.qarm_rt_dcircuit, c, shots, out) < 0) throw this._fail();
      return this._readU64(out, shots);
    });
  }

  /** The shots as { bitstring: count }, the last character qubit (or clbit) 0; clbits: a dynamic circuit. */
  counts(qubits, gates, { shots = 1000, clbits = null } = {}) {
    const width = clbits ?? qubits;
    const out = clbits != null ? this.dcircuit(qubits, clbits, gates, { shots }) : this.circuit(qubits, gates, { shots });
    const counts = {};
    for (const v of out) { const b = bits(v, width); counts[b] = (counts[b] ?? 0) + 1; }
    return Object.fromEntries(Object.entries(counts).sort(([x], [y]) => (x < y ? -1 : 1)));
  }

  // ------------------------------------------------------------- variational, dynamics, oracles
  vqe(hamiltonian, ansatz) { return new VQE(this, hamiltonian, ansatz); }

  /** QEVOLVE: { values: [<O(t)>] for each t from |init>, bound, err, method, order, steps }: the runtime picks
   *  the method (exact, a product formula, qDRIFT) for the accuracy eps. */
  evolve(hamiltonian, observable, times, { init = 0, eps = 1e-3, method = 0, order = 0, steps = 0, shots = 0 } = {}) {
    return this._with((a) => {
      const k = times.length, h = this._hamiltonian(a, hamiltonian), o = this._hamiltonian(a, observable);
      const t = this._doubles(a, times), e = a(56), out = a(8 * k), bound = a(8), err = a(8), how = a(8), st = a(8);
      const dv = this._dv;                             // qarm_evolution (wasm32 layout)
      dv.setUint32(e, h, true); dv.setUint32(e + 4, o, true); dv.setUint32(e + 8, t, true); dv.setUint32(e + 12, k, true);
      dv.setUint32(e + 16, method, true); dv.setUint32(e + 20, order, true); dv.setUint32(e + 24, shots, true);
      dv.setBigUint64(e + 32, BigInt(init), true); dv.setFloat64(e + 40, eps, true); dv.setUint32(e + 48, steps, true);
      if (this._call(this._x.qarm_rt_evolve, e, out, bound, err, how, st) < 0) throw this._fail();
      const d = this._dv, w = d.getUint32(how, true);
      return { values: this._readDoubles(out, k), bound: d.getFloat64(bound, true), err: d.getFloat64(err, true),
               method: w & 255, order: w >> 8, steps: Number(d.getBigUint64(st, true)) };
    });
  }

  /** An oracle as tools/qarm_oracle.py writes it (from a C function's machine code). */
  oracle(text) { return new Oracle(this, text); }

  // ------------------------------------------------------------- the QNative functions (bindings/core)
  /** One of the QNative functions of the Excel add-in and the PostgreSQL extension, by name, with the same
   *  arguments in the same order: a number, a string, null or undefined (left out), an array (one row) or an array
   *  of rows (a grid). Returns the value when the result is one cell, else an array of rows. */
  call(name, ...args) {
    const f = QN_FUNCTIONS.indexOf(String(name).toUpperCase());
    if (f < 0) throw new Error(`unknown function ${name} (one of ${QN_FUNCTIONS.join(", ")})`);
    if (!this._qnReady) {                          // the host's name, kept for the module's lifetime
      const h = this._str(this._host || "JavaScript");
      this._call(this._x.qn_init, h, 0, 0);
      this._qnReady = true;
    }
    while (args.length && args[args.length - 1] === undefined) args.pop();
    const enc = new TextEncoder();
    return this._with((a) => {
      const argp = a(4 * 6), res = a(604);
      args.forEach((v, i) => {
        if (v == null) return;                       // left out: a NULL argument
        const grid = Array.isArray(v);
        const rows = grid ? (Array.isArray(v[0]) ? v : [v]) : [[v]];
        const cols = Math.max(...rows.map((r) => r.length));
        const cells = a(24 * Math.max(1, rows.length * cols)), arg = a(16);
        rows.forEach((r, ri) => {
          for (let ci = 0; ci < cols; ci++) {
            const c = cells + 24 * (ri * cols + ci), x = r[ci];
            if (x == null || x === "") { this._dv.setInt32(c, 0, true); continue; }
            if (typeof x === "string") {
              const b = enc.encode(x + "\0"), t = a(b.length);
              this._u8.set(b, t);
              this._dv.setInt32(c, 2, true); this._dv.setUint32(c + 16, t, true);
            } else {
              this._dv.setInt32(c, 1, true); this._dv.setFloat64(c + 8, Number(x), true);
            }
          }
        });
        const dv = this._dv;
        dv.setUint32(arg, cells, true); dv.setInt32(arg + 4, rows.length, true); dv.setInt32(arg + 8, cols, true);
        dv.setInt32(arg + 12, grid ? 1 : 0, true);
        dv.setUint32(argp + 4 * i, arg, true);
      });
      const ok = this._call(this._x.qn_call, f, argp, res);
      try {
        if (!ok) throw new QarmError(this._cstr(res + 12) || "out of memory");
        const dv = this._dv, rows = dv.getInt32(res, true), cols = dv.getInt32(res + 4, true), c = dv.getUint32(res + 8, true);
        const out = [];
        for (let r = 0; r < rows; r++) {
          const row = [];
          for (let k = 0; k < cols; k++) {
            const p = c + 24 * (r * cols + k), kind = dv.getInt32(p, true);
            row.push(kind === 1 ? dv.getFloat64(p + 8, true) : kind === 2 ? this._cstr(dv.getUint32(p + 16, true))
                     : kind === 3 ? new QarmError("#VALUE") : null);
          }
          out.push(row);
        }
        return rows === 1 && cols === 1 ? out[0][0] : out;
      } finally { this._x.qn_free(res); }
    });
  }
  QNATIVE(backend) { return this.call("QNATIVE", backend); }
  QRAND(rows, columns, backend) { return this.call("QRAND", rows, columns, backend); }
  QCOUNTS(circuit, shots, backend, outcomes) { return this.call("QCOUNTS", circuit, shots, backend, outcomes); }
  QENERGY(hamiltonian, ansatz, parameters, shots, backend) { return this.call("QENERGY", hamiltonian, ansatz, parameters, shots, backend); }
  QVQE(hamiltonian, ansatz, start, backend, iterations) { return this.call("QVQE", hamiltonian, ansatz, start, backend, iterations); }
  QEVOLVE(hamiltonian, observable, times, initial, accuracy, backend) { return this.call("QEVOLVE", hamiltonian, observable, times, initial, accuracy, backend); }
  /** QAOA: [[bits, cost, share, mean]], the best x found for a cost of bits (rows [i, j, w] for w x_i x_j, [i, i, w]
   *  for w x_i, or rows of a string of I and Z and its coefficient); the last character of bits is x0. */
  QAOA(cost, layers, shots, backend, iterations) { return this.call("QAOA", cost, layers, shots, backend, iterations); }
}

/** The QNative functions, in the order of bindings/core's enum (QN_F_NATIVE, ...). */
export const QN_FUNCTIONS = ["QNATIVE", "QRAND", "QCOUNTS", "QENERGY", "QVQE", "QEVOLVE", "QAOA"];

/** A Hamiltonian and an ansatz loaded on the backend; close() frees it. */
export class VQE {
  constructor(lib, h, an) {
    this._lib = lib; this._params = an.params;
    lib._with((a) => {
      const hp = lib._hamiltonian(a, h), ap = lib._ansatz(a, an), out = a(4);
      this.quantum = lib._call(lib._x.qarm_rt_load, hp, ap, out);
      if (this.quantum < 0) throw lib._fail();
      this._r = lib._dv.getUint32(out, true);
    });
    this.where = lib._cstr(lib._x.qarm_rt_where(this._r));
  }
  _theta(a, theta) {
    if (theta.length !== this._params) throw new Error(`a parameter vector has ${this._params} values`);
    return this._lib._doubles(a, theta);
  }
  /** [[E, standard error]] for a batch of parameter vectors: one job on a QPU. */
  energies(thetas, { shots = 0 } = {}) {
    const lib = this._lib;
    return lib._with((a) => {
      const flat = thetas.flatMap((th) => { if (th.length !== this._params) throw new Error(`a parameter vector has ${this._params} values`); return th; });
      const k = thetas.length, p = lib._doubles(a, flat), e = a(8 * k), err = a(8 * k);
      if (lib._call(lib._x.qarm_rt_expect_n, this._r, p, k, shots, e, err) < 0) throw lib._fail();
      const es = lib._readDoubles(e, k), errs = lib._readDoubles(err, k);
      return es.map((v, i) => [v, errs[i]]);
    });
  }
  energy(theta, opts) { return this.energies([theta], opts)[0]; }
  /** [E, [dE/dtheta_i]]. */
  gradient(theta, { shots = 0 } = {}) {
    const lib = this._lib;
    return lib._with((a) => {
      const p = this._theta(a, theta), e = a(8), g = a(8 * Math.max(1, this._params));
      if (lib._call(lib._x.qarm_rt_grad, this._r, p, shots, e, g) < 0) throw lib._fail();
      return [lib._dv.getFloat64(e, true), lib._readDoubles(g, this._params)];
    });
  }
  /** QVSAMPLE: the ansatz's state measured, one BigInt per shot (bit q = qubit q). */
  sample(theta, { shots = 1000 } = {}) {
    const lib = this._lib;
    return lib._with((a) => {
      const p = this._theta(a, theta), out = a(8 * shots);
      if (lib._call(lib._x.qarm_rt_vsample, this._r, p, shots, out) < 0) throw lib._fail();
      return lib._readU64(out, shots);
    });
  }
  close() { if (this._r) { this._lib._x.qarm_rt_free(this._r); this._r = 0; } }
  [Symbol.dispose]() { this.close(); }
}

/** The oracle instructions on an oracle given as text (tools/qarm_oracle.py). In wasm32, C's long is 32 bits. */
export class Oracle {
  constructor(lib, text) {
    this._lib = lib;
    lib._with((a) => {
      const t = new TextEncoder().encode(text + "\0"), tp = a(t.length), err = a(300);
      lib._u8.set(t, tp);
      this._o = lib._call(lib._x.qarm_rt_oracle_parse, tp, err, 300);
      if (!this._o) throw new QarmError(lib._cstr(err));
    });
    this.name = lib._cstr(lib._x.qarm_rt_oracle_name(this._o));
    this.qubits = lib._x.qarm_rt_oracle_qubits(this._o);
    this.gates = lib._x.qarm_rt_oracle_gates(this._o);
  }
  _run(fn, outs) {                                   // outs: sizes in bytes of the output arguments
    const lib = this._lib;
    return lib._with((a) => {
      const ps = outs.map((n) => a(n)), rep = a(600);
      const r = lib._call(fn, this._o, ...ps, rep, 600);
      if (r < 0) throw new QarmError(lib._cstr(rep) || lib.lastMessage);
      this.report = lib._cstr(rep);
      const dv = lib._dv;
      return [r, ...ps.map((p, i) => (outs[i] === 8 ? dv.getFloat64(p, true) : dv.getInt32(p, true)))];
    });
  }
  /** QSEARCH: an x with f(x) = 1, or null. */
  search() { const [r, x] = this._run(this._lib._x.qarm_rt_search, [4]); return r === 1 ? x : null; }
  /** QMIN: [x, f(x)] with f(x) least. */
  min() { const [, x, v] = this._run(this._lib._x.qarm_rt_min, [4, 4]); return [x, v]; }
  /** QCOUNT: [an estimate of how many x have f(x) = 1, its error bound]. */
  count() { const [, n, b] = this._run(this._lib._x.qarm_rt_count, [4, 8]); return [n, b]; }
  /** QPERIOD: the period of f, or null. */
  period() { const [r, p] = this._run(this._lib._x.qarm_rt_period, [4]); return r === 1 ? p : null; }
  /** QSIMON: the s with f(x) = f(x ^ s), or null. */
  simon() { const [r, s] = this._run(this._lib._x.qarm_rt_simon, [4]); return r === 1 ? s : null; }
  /** QBV: the hidden string of a Bernstein-Vazirani phase oracle. */
  bv() { return this._run(this._lib._x.qarm_rt_bv, [4])[1]; }
  close() { if (this._o) { this._lib._x.qarm_rt_oracle_free(this._o); this._o = 0; } }
  [Symbol.dispose]() { this.close(); }
}
