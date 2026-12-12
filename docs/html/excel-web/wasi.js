// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Quantag IT Solutions GmbH
//
// The few WASI (preview 1) calls libqarm.wasm makes, for browsers and Node.js alike, with nothing to install:
// standard output and error (to a callback), the clock, the environment (libqarm's settings), random bytes. There
// are no files and no network: the module runs the exact and simulator backends only.

const ESUCCESS = 0, EBADF = 8, EINVAL = 28, ENOTCAPABLE = 76;

export class WasiExit extends Error {
  constructor(code) { super(`libqarm.wasm exited with code ${code}`); this.code = code; }
}

export function wasiImports(getMemory, { env = {}, write = () => {} } = {}) {
  const enc = new TextEncoder(), dec = new TextDecoder();
  const envs = Object.entries(env).filter(([, v]) => v != null).map(([k, v]) => enc.encode(`${k}=${v}\0`));
  const view = () => new DataView(getMemory().buffer);
  const bytes = () => new Uint8Array(getMemory().buffer);
  const pending = { 1: "", 2: "" };                       // line buffers of stdout and stderr

  const now = (id) => {                                   // nanoseconds, as a BigInt
    if (id === 0) return BigInt(Date.now()) * 1000000n;   // the realtime clock
    const t = typeof performance !== "undefined" ? performance.now() : Date.now();
    return BigInt(Math.round(t * 1e6));
  };

  const imports = {
    wasi_snapshot_preview1: {
      environ_sizes_get(countPtr, sizePtr) {
        const v = view();
        v.setUint32(countPtr, envs.length, true);
        v.setUint32(sizePtr, envs.reduce((n, e) => n + e.length, 0), true);
        return ESUCCESS;
      },
      environ_get(ptrs, buf) {
        const v = view(), b = bytes();
        for (const e of envs) { v.setUint32(ptrs, buf, true); ptrs += 4; b.set(e, buf); buf += e.length; }
        return ESUCCESS;
      },
      clock_time_get(id, _precision, out) { view().setBigUint64(out, now(id), true); return ESUCCESS; },
      clock_res_get(_id, out) { view().setBigUint64(out, 1000n, true); return ESUCCESS; },
      random_get(buf, len) {
        const b = bytes().subarray(buf, buf + len);
        if (!globalThis.crypto?.getRandomValues) { for (let i = 0; i < len; i++) b[i] = Math.random() * 256; return ESUCCESS; }
        for (let i = 0; i < len; i += 65536) globalThis.crypto.getRandomValues(b.subarray(i, Math.min(len, i + 65536)));
        return ESUCCESS;
      },
      fd_write(fd, iovs, iovsLen, nwritten) {
        if (fd !== 1 && fd !== 2) return EBADF;
        const v = view(), b = bytes();
        let n = 0, text = "";
        for (let i = 0; i < iovsLen; i++) {
          const p = v.getUint32(iovs + 8 * i, true), len = v.getUint32(iovs + 8 * i + 4, true);
          text += dec.decode(b.subarray(p, p + len));
          n += len;
        }
        const lines = (pending[fd] + text).split("\n");
        pending[fd] = lines.pop();
        for (const line of lines) write(fd, line);
        v.setUint32(nwritten, n, true);
        return ESUCCESS;
      },
      fd_fdstat_get(fd, out) {
        if (fd > 2) return EBADF;
        const v = view();
        for (let i = 0; i < 24; i += 4) v.setUint32(out + i, 0, true);
        v.setUint8(out, 2);                                // a character device
        return ESUCCESS;
      },
      fd_fdstat_set_flags: () => ESUCCESS,
      fd_close: () => ESUCCESS,
      fd_seek: () => EBADF,
      fd_read: () => EBADF,
      fd_prestat_get: () => EBADF,                         // no directories: no config files in here
      fd_prestat_dir_name: () => EINVAL,
      path_open: () => ENOTCAPABLE,
      poll_oneoff(_in, _out, _n, nevents) { view().setUint32(nevents, 0, true); return ESUCCESS; },
      sched_yield: () => ESUCCESS,
      proc_exit(code) { throw new WasiExit(code); },
      args_sizes_get(c, s) { const v = view(); v.setUint32(c, 0, true); v.setUint32(s, 0, true); return ESUCCESS; },
      args_get: () => ESUCCESS,
    },
  };
  const flush = () => { for (const fd of [1, 2]) if (pending[fd]) { write(fd, pending[fd]); pending[fd] = ""; } };
  return { imports, flush };
}
