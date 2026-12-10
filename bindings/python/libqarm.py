# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""libqarm from Python: the QISA runtime's shared library (qarm.dll, libqarm.so, libqarm.dylib) through ctypes.
Nothing to install but the library; no NumPy, no Qiskit.

    import libqarm
    q = libqarm.Library()            # QARM_LIB, else beside this file or in the installation's lib/qarm, else the system's
    print(q.version, q.isa, q.backend)             # 1.0.0 1.4 exact
    print(q.counts(2, [("h", 0), ("cx", 0, 1)], shots=1000))      # {'00': 507, '11': 493}

    h2 = libqarm.Hamiltonian(2, [("II", -1.0524), ("IZ", 0.3979), ("ZI", -0.3979), ("ZZ", -0.0113),
                                 ("XX", 0.1809)], constant=0.7200)
    ansatz = libqarm.Ansatz(2, params=1, ops=[("ry", 0, 0), ("x", 1), ("cx", 0, 1)])
    with q.vqe(h2, ansatz) as v:
        e, err = v.energy([0.2])

Gates are tuples: (name, qubit, ...) with the angle last for rx, ry, rz; ("measure", qubit, clbit), ("reset", qubit)
and ("parity", dst, mask) in dynamic circuits; a dict at the end adds a condition: {"if": (lo, n, value)}. Pauli
strings are read as Qiskit writes them: the last character is qubit 0. A bitstring of a shot likewise ends with
qubit (or clbit) 0. Settings (q.set) stand for the environment variables of the same names: QARM_BACKEND (exact,
simulator, ibm, qdmi), QARM_CONFIG (a config.json), QARM_SEED, QARM_QUIET, ..."""
import ctypes
import ctypes.util
import os
import sys

__all__ = ["Library", "Hamiltonian", "Ansatz", "Oracle", "QarmError", "GATES", "OPS"]

GATES = {"x": 1, "y": 2, "z": 3, "h": 4, "s": 5, "sdg": 6, "t": 7, "tdg": 8, "sx": 9, "rx": 10, "ry": 11, "rz": 12,
         "cx": 13, "cz": 14, "swap": 15, "ccx": 16, "measure": 17, "reset": 18, "parity": 19}
ROTATIONS = {"rx", "ry", "rz"}
OPS = {"x": 1, "h": 2, "cx": 3, "cz": 4, "ry": 5, "rz": 6, "pauli_rot": 7}


class QarmError(RuntimeError):
    """A call the runtime refused; the message is its reason."""


# ---------------------------------------------------------------- the tables of qarm_isa.h (fixed layouts)
class _Pauli(ctypes.Structure):
    _fields_ = [("x", ctypes.c_uint64), ("z", ctypes.c_uint64), ("c", ctypes.c_double)]


class _Hamiltonian(ctypes.Structure):
    _fields_ = [("qubits", ctypes.c_uint32), ("terms", ctypes.c_uint32), ("constant", ctypes.c_double),
                ("t", ctypes.POINTER(_Pauli))]


class _Op(ctypes.Structure):
    _fields_ = [("kind", ctypes.c_uint8), ("q0", ctypes.c_uint8), ("q1", ctypes.c_uint8), ("param", ctypes.c_uint8),
                ("reserved", ctypes.c_uint32), ("scale", ctypes.c_double), ("x", ctypes.c_uint64),
                ("z", ctypes.c_uint64)]


class _Ansatz(ctypes.Structure):
    _fields_ = [("qubits", ctypes.c_uint32), ("params", ctypes.c_uint32), ("ops", ctypes.c_uint32),
                ("reserved", ctypes.c_uint32), ("init", ctypes.c_uint64), ("op", ctypes.POINTER(_Op))]


class _Gate(ctypes.Structure):
    _fields_ = [("kind", ctypes.c_uint8), ("q0", ctypes.c_uint8), ("q1", ctypes.c_uint8), ("q2", ctypes.c_uint8),
                ("reserved", ctypes.c_uint32), ("angle", ctypes.c_double)]


class _Circuit(ctypes.Structure):
    _fields_ = [("qubits", ctypes.c_uint32), ("gates", ctypes.c_uint32), ("g", ctypes.POINTER(_Gate))]


class _DCircuit(ctypes.Structure):
    _fields_ = [("qubits", ctypes.c_uint32), ("gates", ctypes.c_uint32), ("clbits", ctypes.c_uint32),
                ("flags", ctypes.c_uint32), ("g", ctypes.POINTER(_Gate))]


class _Evolution(ctypes.Structure):
    _fields_ = [("h", ctypes.POINTER(_Hamiltonian)), ("o", ctypes.POINTER(_Hamiltonian)),
                ("t", ctypes.POINTER(ctypes.c_double)), ("k", ctypes.c_uint32), ("method", ctypes.c_uint32),
                ("order", ctypes.c_uint32), ("shots", ctypes.c_uint32), ("init", ctypes.c_uint64),
                ("eps", ctypes.c_double), ("steps", ctypes.c_uint32), ("reserved", ctypes.c_uint32)]


class _Caps(ctypes.Structure):
    _fields_ = [("version", ctypes.c_uint32), ("features", ctypes.c_uint32), ("qubits", ctypes.c_uint32),
                ("flags", ctypes.c_uint32), ("backend", ctypes.c_char * 48)]


for _t, _n in ((_Pauli, 24), (_Hamiltonian, 24), (_Op, 32), (_Ansatz, 32), (_Gate, 16), (_Circuit, 16),
               (_DCircuit, 24), (_Evolution, 64), (_Caps, 64)):
    assert ctypes.sizeof(_t) == _n, (_t.__name__, ctypes.sizeof(_t))      # the layouts of qarm_isa.h, section 5

_MessageFn = ctypes.CFUNCTYPE(None, ctypes.c_char_p, ctypes.c_void_p)


def _pauli(s):
    """A Pauli string (last character = qubit 0) as the (x, z) masks of qarm_isa.h: I X Z Y = 00 10 01 11."""
    x = z = 0
    for q, ch in enumerate(reversed(s.upper())):
        if ch in "XY":
            x |= 1 << q
        if ch in "ZY":
            z |= 1 << q
        if ch not in "IXYZ":
            raise ValueError(f"{s!r}: a Pauli string has only I, X, Y and Z")
    return x, z


class Hamiltonian:
    """H = constant + sum of c P: terms are (Pauli string, c) or (x mask, z mask, c)."""

    def __init__(self, qubits, terms, constant=0.0):
        self.qubits = qubits
        rows = [(*_pauli(t[0]), float(t[1])) if isinstance(t[0], str) else (int(t[0]), int(t[1]), float(t[2]))
                for t in terms]
        self._t = (_Pauli * max(1, len(rows)))(*[_Pauli(x, z, c) for x, z, c in rows])
        self._h = _Hamiltonian(qubits, len(rows), float(constant), self._t)


class Ansatz:
    """|init>, then ops in order: ("ry"|"rz", qubit, param[, scale]), ("x"|"h", qubit), ("cx"|"cz", a, b),
    ("pauli_rot", "XZ", param[, scale]): exp(-i a G/2) for RY and RZ, exp(-i a P) for a Pauli rotation, with
    a = scale * theta[param]."""

    def __init__(self, qubits, params, ops, init=0):
        rows = []
        for op in ops:
            name = op[0].lower()
            kind = OPS[name]
            if name in ("ry", "rz"):
                rows.append(_Op(kind, op[1], 0, op[2], 0, float(op[3]) if len(op) > 3 else 1.0, 0, 0))
            elif name == "pauli_rot":
                x, z = _pauli(op[1])
                rows.append(_Op(kind, 0, 0, op[2], 0, float(op[3]) if len(op) > 3 else 1.0, x, z))
            elif name in ("cx", "cz"):
                rows.append(_Op(kind, op[1], op[2], 0, 0, 0.0, 0, 0))
            else:
                rows.append(_Op(kind, op[1], 0, 0, 0, 0.0, 0, 0))
        self.qubits, self.params = qubits, params
        self._o = (_Op * max(1, len(rows)))(*rows)
        self._a = _Ansatz(qubits, params, len(rows), 0, init, self._o)


def _gates(gates):
    rows = []
    for g in gates:
        opts = g[-1] if g and isinstance(g[-1], dict) else {}
        g = g[:-1] if opts else g
        name = g[0].lower()
        if name not in GATES:
            raise ValueError(f"unknown gate {g[0]!r} (one of {', '.join(GATES)})")
        cond = 0
        if "if" in opts:
            lo, n, v = opts["if"]
            cond = 0x80000000 | (n - 1) << 24 | (v & 0xFF) << 8 | lo
        if name in ROTATIONS:
            rows.append(_Gate(GATES[name], g[1], 0, 0, cond, float(g[2])))
        elif name == "parity":                       # clbit dst = XOR of the clbits in mask
            rows.append(_Gate(GATES[name], g[1], 0, 0, cond, float(g[2])))
        else:
            qs = list(g[1:]) + [0, 0, 0]
            rows.append(_Gate(GATES[name], qs[0], qs[1], qs[2], cond, 0.0))
    return (_Gate * max(1, len(rows)))(*rows), len(rows)


class Oracle:
    """An oracle as tools/qarm_oracle.py writes it (from a C function's machine code), for the oracle instructions."""

    def __init__(self, lib, text):
        self._lib = lib
        err = ctypes.create_string_buffer(300)
        self._o = lib._c.qarm_rt_oracle_parse(text.encode(), err, len(err))
        if not self._o:
            raise QarmError(err.value.decode())
        self.name = lib._c.qarm_rt_oracle_name(self._o).decode()
        self.qubits = lib._c.qarm_rt_oracle_qubits(self._o)
        self.gates = lib._c.qarm_rt_oracle_gates(self._o)

    def _call(self, fn, *out):
        rep = ctypes.create_string_buffer(600)
        r = fn(self._o, *[ctypes.byref(o) for o in out], rep, len(rep))
        if r < 0:
            raise QarmError(rep.value.decode() or self._lib.last_message)
        self.report = rep.value.decode()
        return r

    def search(self):
        """QSEARCH: an x with f(x) = 1, or None."""
        x = ctypes.c_int(-1)
        return x.value if self._call(self._lib._c.qarm_rt_search, x) == 1 else None

    def min(self):
        """QMIN: (x, f(x)) with f(x) least."""
        x, v = ctypes.c_int(-1), ctypes.c_long(0)
        self._call(self._lib._c.qarm_rt_min, x, v)
        return x.value, v.value

    def count(self):
        """QCOUNT: (an estimate of how many x have f(x) = 1, its error bound)."""
        n, b = ctypes.c_long(0), ctypes.c_double(0)
        self._call(self._lib._c.qarm_rt_count, n, b)
        return n.value, b.value

    def period(self):
        """QPERIOD: the period of f, or None."""
        r = ctypes.c_int(0)
        return r.value if self._call(self._lib._c.qarm_rt_period, r) == 1 else None

    def simon(self):
        """QSIMON: the s with f(x) = f(x ^ s), or None."""
        s = ctypes.c_int(0)
        return s.value if self._call(self._lib._c.qarm_rt_simon, s) == 1 else None

    def bv(self):
        """QBV: the hidden string of a Bernstein-Vazirani phase oracle."""
        s = ctypes.c_int(0)
        self._call(self._lib._c.qarm_rt_bv, s)
        return s.value

    def close(self):
        if self._o:
            self._lib._c.qarm_rt_oracle_free(self._o)
            self._o = None

    __del__ = close


class VQE:
    """A Hamiltonian and an ansatz loaded on the backend (qarm_rt_load); close() or `with` frees it."""

    def __init__(self, lib, h, a):
        self._lib, self._h, self._a = lib, h, a          # the runtime copies the tables; kept for params
        r = ctypes.c_void_p()
        self.quantum = lib._c.qarm_rt_load(ctypes.byref(h._h), ctypes.byref(a._a), ctypes.byref(r))
        if self.quantum < 0:
            raise QarmError(lib.last_message)
        self._r = r
        self.where = lib._c.qarm_rt_where(r).decode()

    def energies(self, thetas, shots=0):
        """[(E, standard error)] for a batch of parameter vectors: one job on a QPU."""
        p = self._a.params
        flat = [float(v) for th in thetas for v in th]
        if len(flat) != p * len(thetas):
            raise ValueError(f"each parameter vector has {p} values")
        k = len(thetas)
        e, err = (ctypes.c_double * k)(), (ctypes.c_double * k)()
        if self._lib._c.qarm_rt_expect_n(self._r, (ctypes.c_double * max(1, len(flat)))(*flat), k, shots, e, err) < 0:
            raise QarmError(self._lib.last_message)
        return list(zip(e, err))

    def energy(self, theta, shots=0):
        return self.energies([theta], shots)[0]

    def gradient(self, theta, shots=0):
        """(E, [dE/dtheta_i])."""
        p = self._a.params
        e, g = ctypes.c_double(), (ctypes.c_double * max(1, p))()
        if self._lib._c.qarm_rt_grad(self._r, (ctypes.c_double * max(1, p))(*theta), shots, ctypes.byref(e), g) < 0:
            raise QarmError(self._lib.last_message)
        return e.value, list(g[:p])

    def sample(self, theta, shots=1000):
        """QVSAMPLE: the ansatz's state measured, one integer per shot (bit q = qubit q)."""
        out = (ctypes.c_uint64 * shots)()
        p = self._a.params
        if self._lib._c.qarm_rt_vsample(self._r, (ctypes.c_double * max(1, p))(*theta), shots, out) < 0:
            raise QarmError(self._lib.last_message)
        return list(out)

    def close(self):
        if getattr(self, "_r", None):
            self._lib._c.qarm_rt_free(self._r)
            self._r = None

    __del__ = close

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def _names():
    if os.name == "nt":
        return ["qarm.dll"]
    return ["libqarm.dylib"] if sys.platform == "darwin" else ["libqarm.so", "libqarm.so.1"]


class Library:
    """The loaded shared library. path: the file; default QARM_LIB, else beside this module, else the system's."""

    def __init__(self, path=None):
        path = path or os.environ.get("QARM_LIB")
        if not path:                              # beside this file, or in an installation's lib/qarm
            here = os.path.dirname(os.path.abspath(__file__))
            inst = os.path.join(here, os.pardir, os.pardir, os.pardir, os.pardir, "lib", "qarm")
            path = next((os.path.join(d, n) for d in (here, os.path.normpath(inst)) for n in _names()
                         if os.path.exists(os.path.join(d, n))), None)
        if not path:
            path = ctypes.util.find_library("qarm")
        if not path:
            raise OSError("libqarm not found: set QARM_LIB to qarm.dll / libqarm.so / libqarm.dylib, or put it beside "
                          "libqarm.py")
        if os.name == "nt" and os.path.dirname(os.path.abspath(path)):
            self._dlldir = os.add_dll_directory(os.path.dirname(os.path.abspath(path)))
        self.path = path
        c = self._c = ctypes.CDLL(path)
        P, I, D, U32, U64 = ctypes.c_void_p, ctypes.c_int, ctypes.c_double, ctypes.c_uint32, ctypes.c_uint64
        S, SZ = ctypes.c_char_p, ctypes.c_size_t
        sig = {
            "qarm_lib_version": (U32, []), "qarm_lib_isa": (U32, []), "qarm_lib_set": (I, [S, S]),
            "qarm_lib_get": (S, [S]), "qarm_lib_backend": (S, []), "qarm_lib_on_message": (None, [_MessageFn, P]),
            "qarm_lib_last_message": (S, []),
            "qarm_rt_circuit": (I, [ctypes.POINTER(_Circuit), I, ctypes.POINTER(U64)]),
            "qarm_rt_dcircuit": (I, [ctypes.POINTER(_DCircuit), I, ctypes.POINTER(U64)]),
            "qarm_rt_rand": (I, [P, I]), "qarm_rt_caps": (I, [ctypes.POINTER(_Caps)]),
            "qarm_rt_load": (I, [ctypes.POINTER(_Hamiltonian), ctypes.POINTER(_Ansatz), ctypes.POINTER(P)]),
            "qarm_rt_expect_n": (I, [P, ctypes.POINTER(D), I, I, ctypes.POINTER(D), ctypes.POINTER(D)]),
            "qarm_rt_grad": (I, [P, ctypes.POINTER(D), I, ctypes.POINTER(D), ctypes.POINTER(D)]),
            "qarm_rt_vsample": (I, [P, ctypes.POINTER(D), I, ctypes.POINTER(U64)]),
            "qarm_rt_session": (I, [I]), "qarm_rt_free": (None, [P]), "qarm_rt_where": (S, [P]),
            "qarm_rt_evolve": (I, [ctypes.POINTER(_Evolution), ctypes.POINTER(D), ctypes.POINTER(D),
                                   ctypes.POINTER(D), ctypes.POINTER(U32), ctypes.POINTER(U64)]),
            "qarm_rt_oracle_parse": (P, [S, S, SZ]), "qarm_rt_oracle_free": (None, [P]),
            "qarm_rt_oracle_name": (S, [P]), "qarm_rt_oracle_qubits": (I, [P]), "qarm_rt_oracle_gates": (I, [P]),
            "qarm_rt_search": (I, [P, ctypes.POINTER(I), S, SZ]),
            "qarm_rt_min": (I, [P, ctypes.POINTER(I), ctypes.POINTER(ctypes.c_long), S, SZ]),
            "qarm_rt_count": (I, [P, ctypes.POINTER(ctypes.c_long), ctypes.POINTER(D), S, SZ]),
            "qarm_rt_period": (I, [P, ctypes.POINTER(I), S, SZ]),
            "qarm_rt_simon": (I, [P, ctypes.POINTER(I), S, SZ]),
            "qarm_rt_bv": (I, [P, ctypes.POINTER(I), S, SZ]),
        }
        for name, (res, args) in sig.items():
            f = getattr(c, name)
            f.restype, f.argtypes = res, args
        self._fn = None

    # ---------------------------------------------------------------- the library
    @property
    def version(self):
        v = self._c.qarm_lib_version()
        return f"{v >> 16}.{v >> 8 & 255}.{v & 255}"

    @property
    def isa(self):
        v = self._c.qarm_lib_isa()
        return f"{v >> 8}.{v & 255}"

    @property
    def backend(self):
        return self._c.qarm_lib_backend().decode()

    @property
    def last_message(self):
        return self._c.qarm_lib_last_message().decode(errors="replace")

    def set(self, name, value):
        """A setting (as the environment variable `name`); None: back to the environment."""
        if self._c.qarm_lib_set(name.encode(), None if value is None else str(value).encode()) < 0:
            raise QarmError(self.last_message)

    def get(self, name):
        v = self._c.qarm_lib_get(name.encode())
        return None if v is None else v.decode()

    def on_message(self, fn):
        """Reports to fn(message) instead of stderr; None: stderr again."""
        self._fn = _MessageFn(lambda m, _u: fn(m.decode(errors="replace"))) if fn else None
        self._c.qarm_lib_on_message(self._fn if fn else _MessageFn(), None)

    def caps(self):
        """QCAPS: the table's version, the features (QARM_F_* bits), qubits, flags (1 hardware, 2 measured, 4 async),
        and the backend."""
        c = _Caps()
        self._c.qarm_rt_caps(ctypes.byref(c))
        return {"version": c.version, "features": c.features, "qubits": c.qubits,
                "flags": c.flags, "backend": c.backend.decode()}

    def rand(self, n):
        """QRAND: (n random bytes, True if measured on a backend's qubits)."""
        buf = ctypes.create_string_buffer(n)
        r = self._c.qarm_rt_rand(buf, n)
        if r < 0:
            raise QarmError(self.last_message)
        return buf.raw, r == 1

    # ---------------------------------------------------------------- circuits
    def circuit(self, qubits, gates, shots=1000):
        """QCIRC: one integer per shot, every qubit measured at the end (bit q = qubit q)."""
        g, n = _gates(gates)
        c = _Circuit(qubits, n, g)
        out = (ctypes.c_uint64 * shots)()
        if self._c.qarm_rt_circuit(ctypes.byref(c), shots, out) < 0:
            raise QarmError(self.last_message)
        return list(out)

    def dcircuit(self, qubits, clbits, gates, shots=1000):
        """QDCIRC: one integer per shot, the classical register (bit k = clbit k)."""
        g, n = _gates(gates)
        c = _DCircuit(qubits, n, clbits, 0, g)
        out = (ctypes.c_uint64 * shots)()
        if self._c.qarm_rt_dcircuit(ctypes.byref(c), shots, out) < 0:
            raise QarmError(self.last_message)
        return list(out)

    def counts(self, qubits, gates, shots=1000, clbits=None):
        """The shots as {bitstring: count}, the last character qubit (or clbit) 0; clbits: a dynamic circuit."""
        width = clbits if clbits is not None else qubits
        out = self.dcircuit(qubits, clbits, gates, shots) if clbits is not None else self.circuit(qubits, gates, shots)
        counts = {}
        for v in out:
            b = format(v, f"0{width}b")
            counts[b] = counts.get(b, 0) + 1
        return dict(sorted(counts.items()))

    # ---------------------------------------------------------------- variational, dynamics, oracles
    def vqe(self, hamiltonian, ansatz):
        return VQE(self, hamiltonian, ansatz)

    def session(self, open_):
        """QSESSION: a session on the backend (IBM), so a VQE's jobs run together; 1 open, 0 not available."""
        return self._c.qarm_rt_session(1 if open_ else 0)

    def evolve(self, hamiltonian, observable, times, init=0, eps=1e-3, method=0, order=0, steps=0, shots=0):
        """QEVOLVE: [<O(t)>] for each t, from |init>, with (bound, standard error, steps): the runtime picks the
        method (exact, a product formula, qDRIFT) for the accuracy eps."""
        k = len(times)
        ts = (ctypes.c_double * k)(*times)
        e = _Evolution(ctypes.pointer(hamiltonian._h), ctypes.pointer(observable._h), ts, k, method, order, shots,
                       init, eps, steps, 0)
        out, bound, err = (ctypes.c_double * k)(), ctypes.c_double(), ctypes.c_double()
        how, st = ctypes.c_uint32(), ctypes.c_uint64()
        if self._c.qarm_rt_evolve(ctypes.byref(e), out, ctypes.byref(bound), ctypes.byref(err), ctypes.byref(how),
                                  ctypes.byref(st)) < 0:
            raise QarmError(self.last_message)
        return list(out), {"bound": bound.value, "err": err.value, "method": how.value & 255,
                           "order": how.value >> 8, "steps": st.value}

    def oracle(self, text):
        return Oracle(self, text)


if __name__ == "__main__":                       # a smoke test: python libqarm.py
    q = Library()
    print(f"libqarm {q.version} (QISA {q.isa}) from {q.path}, backend {q.backend}")
    print("GHZ(3):", q.counts(3, [("h", 0), ("cx", 0, 1), ("cx", 1, 2)], shots=1000))
