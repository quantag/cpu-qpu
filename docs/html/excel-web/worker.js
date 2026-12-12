// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Quantag IT Solutions GmbH
//
// The calculations of QNative for Excel on the web, in a Web Worker: libqarm.wasm runs here, so a long QVQE or QAOA
// leaves the add-in's page free. functions.js posts { id, name, args } and gets { id, cells } back, one call at a
// time, in order. libqarm.js, wasi.js and libqarm.wasm are beside this file.

import { Library } from "./libqarm.js";
import { qnCall } from "./adapter.js";

const lib = Library.load(new URL("libqarm.wasm", import.meta.url), { host: "Excel (JavaScript)", onMessage: null });

self.onmessage = async (e) => {
  const { id, name, args } = e.data;
  let cells;
  try {
    cells = qnCall(await lib, name, args);
  } catch (err) {
    cells = [[`#QNATIVE! libqarm.wasm did not load: ${err && err.message ? err.message : err}`]];
  }
  self.postMessage({ id, cells });
};
