// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Quantag IT Solutions GmbH
//
// QNative for Excel on the web (and Excel on Mac, and Excel on Windows without the XLL add-in): the worksheet
// functions QNATIVE, QRAND, QCOUNTS, QENERGY, QVQE, QEVOLVE and QAOA as Excel custom functions, with the names of the
// XLL add-in, which the manifest names as the equivalent add-in: =QCOUNTS("h 0; cx 0 1", 1000).
//
// The functions run libqarm, the QISA runtime, compiled to WebAssembly (bindings/js), in a Web Worker (worker.js),
// with the exact and simulator backends; their names, arguments, defaults and messages are those of the XLL add-in,
// because both are adapters of bindings/core. functions.json (made by make_functions_json.py) describes them to Excel.
//
// A classic script, loaded by taskpane.html, the add-in's shared runtime. It defines window.QNative.run(name, args),
// which the task pane uses too.
(function () {
  "use strict";
  var NAMES = ["QNATIVE", "QRAND", "QCOUNTS", "QENERGY", "QVQE", "QEVOLVE", "QAOA"];
  var NARGS = { QNATIVE: 1, QRAND: 3, QCOUNTS: 4, QENERGY: 5, QVQE: 5, QEVOLVE: 6, QAOA: 5 };
  var base = (document.currentScript && document.currentScript.src) || location.href;

  // where the calls run: the worker, or this page when a module worker cannot start
  var worker = null, pending = {}, next = 1, inline = null;

  function startInline() {
    if (!inline) {
      inline = Promise.all([import(new URL("libqarm.js", base).href), import(new URL("adapter.js", base).href)])
        .then(function (m) {
          return m[0].Library.load(new URL("libqarm.wasm", base).href, { host: "Excel (JavaScript)", onMessage: null })
            .then(function (lib) { return function (name, args) { return m[1].qnCall(lib, name, args); }; });
        });
    }
    return inline;
  }

  function failAll(why) {
    var waiting = pending;
    pending = {};
    worker = null;
    Object.keys(waiting).forEach(function (id) {
      var p = waiting[id];
      startInline().then(function (call) { p.resolve(call(p.name, p.args)); },
        function (e) { p.resolve([["#QNATIVE! libqarm.wasm did not load: " + (e && e.message ? e.message : why)]]); });
    });
  }

  try {
    worker = new Worker(new URL("worker.js", base), { type: "module" });
    worker.onmessage = function (e) {
      var p = pending[e.data.id];
      delete pending[e.data.id];
      if (p) p.resolve(e.data.cells);
    };
    worker.onerror = function (e) { if (e && e.preventDefault) e.preventDefault(); failAll(e && e.message); };
  } catch (e) {
    worker = null;
  }

  /** Calls a QNative function with Excel's arguments; resolves to rows of cells. */
  function run(name, args) {
    args = Array.prototype.slice.call(args || [], 0, NARGS[name]);
    if (worker) {
      return new Promise(function (resolve) {
        var id = next++;
        pending[id] = { resolve: resolve, name: name, args: args };
        worker.postMessage({ id: id, name: name, args: args });
      });
    }
    return startInline().then(function (call) { return call(name, args); });
  }

  // error cells ({ error: "#NUM!" }) as Excel's errors
  function forExcel(cells) {
    if (typeof CustomFunctions === "undefined" || !CustomFunctions.Error) return cells;
    return cells.map(function (row) {
      return row.map(function (c) {
        if (!c || typeof c !== "object") return c;
        var code = c.error === "#NUM!" ? CustomFunctions.ErrorCode.invalidNumber : CustomFunctions.ErrorCode.invalidValue;
        return new CustomFunctions.Error(code);
      });
    });
  }

  window.QNative = { run: run, names: NAMES };

  if (typeof CustomFunctions !== "undefined" && CustomFunctions.associate) {
    NAMES.forEach(function (name) {
      CustomFunctions.associate(name, function () {
        return run(name, arguments).then(forExcel);
      });
    });
  }
})();
