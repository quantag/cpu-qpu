// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Quantag IT Solutions GmbH
//! libqarm from Rust: the QISA runtime's shared library (qarm.dll, libqarm.so, libqarm.dylib).
//!
//! ```no_run
//! use qarm::{Gate, Runtime};
//! let q = Runtime::new();
//! let shots = q.circuit(2, &[Gate::h(0), Gate::cx(0, 1)], 1000).unwrap();   // bit q of a shot = qubit q
//! ```
//! The tables are those of qarm_isa.h (docs/qarm_isa.md, section 5), with the same layouts. The library is not
//! thread-safe: use it from one thread at a time.
use std::ffi::{c_char, c_int, c_void, CStr, CString};

#[repr(C)]
#[derive(Clone, Copy, Debug, Default)]
pub struct Pauli { pub x: u64, pub z: u64, pub c: f64 }
#[repr(C)]
struct HamiltonianT { qubits: u32, terms: u32, constant: f64, t: *const Pauli }
#[repr(C)]
#[derive(Clone, Copy, Debug, Default)]
pub struct Op { pub kind: u8, pub q0: u8, pub q1: u8, pub param: u8, pub reserved: u32, pub scale: f64, pub x: u64, pub z: u64 }
#[repr(C)]
struct AnsatzT { qubits: u32, params: u32, ops: u32, reserved: u32, init: u64, op: *const Op }
#[repr(C)]
#[derive(Clone, Copy, Debug, Default)]
pub struct Gate { pub kind: u8, pub q0: u8, pub q1: u8, pub q2: u8, pub cond: u32, pub angle: f64 }
#[repr(C)]
struct CircuitT { qubits: u32, gates: u32, g: *const Gate }
#[repr(C)]
pub struct Capabilities { pub version: u32, pub features: u32, pub qubits: u32, pub flags: u32, pub backend: [c_char; 48] }

const _: () = assert!(std::mem::size_of::<Pauli>() == 24 && std::mem::size_of::<Op>() == 32
    && std::mem::size_of::<Gate>() == 16 && std::mem::size_of::<Capabilities>() == 64);

extern "C" {
    fn qarm_lib_version() -> u32;
    fn qarm_lib_isa() -> u32;
    fn qarm_lib_set(name: *const c_char, value: *const c_char) -> c_int;
    fn qarm_lib_backend() -> *const c_char;
    fn qarm_lib_last_message() -> *const c_char;
    fn qarm_rt_circuit(c: *const CircuitT, shots: c_int, samples: *mut u64) -> c_int;
    fn qarm_rt_rand(buf: *mut c_void, n: c_int) -> c_int;
    fn qarm_rt_caps(caps: *mut Capabilities) -> c_int;
    fn qarm_rt_load(h: *const HamiltonianT, a: *const AnsatzT, out: *mut *mut c_void) -> c_int;
    fn qarm_rt_expect_n(rt: *mut c_void, thetas: *const f64, k: c_int, shots: c_int, e: *mut f64, err: *mut f64) -> c_int;
    fn qarm_rt_grad(rt: *mut c_void, theta: *const f64, shots: c_int, e: *mut f64, grad: *mut f64) -> c_int;
    fn qarm_rt_where(rt: *const c_void) -> *const c_char;
    fn qarm_rt_free(rt: *mut c_void);
}

/// A call the runtime refused; the message is its reason.
#[derive(Debug, Clone)]
pub struct Error(pub String);
impl std::fmt::Display for Error {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result { f.write_str(&self.0) }
}
impl std::error::Error for Error {}

fn text(p: *const c_char) -> String {
    if p.is_null() { String::new() } else { unsafe { CStr::from_ptr(p) }.to_string_lossy().into_owned() }
}
fn refused() -> Error { Error(text(unsafe { qarm_lib_last_message() })) }

impl Gate {
    fn of(kind: u8, q0: u8, q1: u8, q2: u8, angle: f64) -> Gate { Gate { kind, q0, q1, q2, cond: 0, angle } }
    pub fn x(q: u8) -> Gate { Gate::of(1, q, 0, 0, 0.0) }
    pub fn h(q: u8) -> Gate { Gate::of(4, q, 0, 0, 0.0) }
    pub fn rx(q: u8, a: f64) -> Gate { Gate::of(10, q, 0, 0, a) }
    pub fn ry(q: u8, a: f64) -> Gate { Gate::of(11, q, 0, 0, a) }
    pub fn rz(q: u8, a: f64) -> Gate { Gate::of(12, q, 0, 0, a) }
    pub fn cx(c: u8, t: u8) -> Gate { Gate::of(13, c, t, 0, 0.0) }
    pub fn cz(a: u8, b: u8) -> Gate { Gate::of(14, a, b, 0, 0.0) }
    pub fn ccx(a: u8, b: u8, t: u8) -> Gate { Gate::of(16, a, b, t, 0.0) }
}

/// A Pauli string, the last character qubit 0 (as Qiskit writes it), as the (x, z) masks of qarm_isa.h.
pub fn pauli(s: &str) -> (u64, u64) {
    let (mut x, mut z) = (0u64, 0u64);
    for (q, ch) in s.chars().rev().enumerate() {
        match ch.to_ascii_uppercase() {
            'X' => x |= 1 << q,
            'Z' => z |= 1 << q,
            'Y' => { x |= 1 << q; z |= 1 << q }
            _ => {}
        }
    }
    (x, z)
}

pub struct Hamiltonian { pub qubits: u32, pub constant: f64, pub terms: Vec<Pauli> }
impl Hamiltonian {
    pub fn new(qubits: u32, terms: &[(&str, f64)], constant: f64) -> Self {
        let terms = terms.iter().map(|&(p, c)| { let (x, z) = pauli(p); Pauli { x, z, c } }).collect();
        Hamiltonian { qubits, constant, terms }
    }
}

pub struct Ansatz { pub qubits: u32, pub params: u32, pub init: u64, pub ops: Vec<Op> }
impl Ansatz {
    pub fn new(qubits: u32, params: u32) -> Self { Ansatz { qubits, params, init: 0, ops: vec![] } }
    fn op(mut self, kind: u8, q0: u8, q1: u8, param: u8, scale: f64) -> Self {
        self.ops.push(Op { kind, q0, q1, param, scale, ..Default::default() });
        self
    }
    pub fn x(self, q: u8) -> Self { self.op(1, q, 0, 0, 0.0) }
    pub fn h(self, q: u8) -> Self { self.op(2, q, 0, 0, 0.0) }
    pub fn cx(self, c: u8, t: u8) -> Self { self.op(3, c, t, 0, 0.0) }
    pub fn cz(self, a: u8, b: u8) -> Self { self.op(4, a, b, 0, 0.0) }
    pub fn ry(self, q: u8, param: u8) -> Self { self.op(5, q, 0, param, 1.0) }
    pub fn rz(self, q: u8, param: u8) -> Self { self.op(6, q, 0, param, 1.0) }
}

/// A Hamiltonian and an ansatz loaded on the backend (the runtime keeps its own copy of the tables); freed when
/// dropped.
pub struct Vqe { rt: *mut c_void, params: usize, pub quantum: bool, pub place: String }
impl Vqe {
    /// [(E, standard error)] for a batch of parameter vectors: one job on a QPU.
    pub fn energies(&self, thetas: &[Vec<f64>]) -> Result<Vec<(f64, f64)>, Error> {
        let flat: Vec<f64> = thetas.iter().flatten().copied().collect();
        if flat.len() != self.params * thetas.len() { return Err(Error(format!("{} parameters each", self.params))); }
        let (mut e, mut err) = (vec![0.0; thetas.len()], vec![0.0; thetas.len()]);
        let r = unsafe { qarm_rt_expect_n(self.rt, flat.as_ptr(), thetas.len() as c_int, 0, e.as_mut_ptr(), err.as_mut_ptr()) };
        if r < 0 { return Err(refused()); }
        Ok(e.into_iter().zip(err).collect())
    }
    /// (E, dE/dtheta)
    pub fn gradient(&self, theta: &[f64]) -> Result<(f64, Vec<f64>), Error> {
        let (mut e, mut g) = (0.0, vec![0.0; self.params.max(1)]);
        if unsafe { qarm_rt_grad(self.rt, theta.as_ptr(), 0, &mut e, g.as_mut_ptr()) } < 0 { return Err(refused()); }
        g.truncate(self.params);
        Ok((e, g))
    }
}
impl Drop for Vqe {
    fn drop(&mut self) { unsafe { qarm_rt_free(self.rt) } }
}

/// libqarm.
pub struct Runtime;
impl Default for Runtime { fn default() -> Self { Runtime } }
impl Runtime {
    pub fn new() -> Self { Runtime }
    pub fn version(&self) -> String { let v = unsafe { qarm_lib_version() }; format!("{}.{}.{}", v >> 16, (v >> 8) & 255, v & 255) }
    pub fn isa(&self) -> String { let v = unsafe { qarm_lib_isa() }; format!("{}.{}", v >> 8, v & 255) }
    pub fn backend(&self) -> String { text(unsafe { qarm_lib_backend() }) }
    pub fn last_message(&self) -> String { text(unsafe { qarm_lib_last_message() }) }
    /// A setting, as the environment variable of that name (QARM_BACKEND, QARM_CONFIG, QARM_SEED, ...); None: back
    /// to the environment.
    pub fn set(&self, name: &str, value: Option<&str>) -> Result<(), Error> {
        let n = CString::new(name).map_err(|e| Error(e.to_string()))?;
        let v = value.map(|v| CString::new(v)).transpose().map_err(|e| Error(e.to_string()))?;
        let r = unsafe { qarm_lib_set(n.as_ptr(), v.as_ref().map_or(std::ptr::null(), |v| v.as_ptr())) };
        if r < 0 { Err(refused()) } else { Ok(()) }
    }
    pub fn caps(&self) -> Capabilities {
        let mut c = Capabilities { version: 0, features: 0, qubits: 0, flags: 0, backend: [0; 48] };
        unsafe { qarm_rt_caps(&mut c) };
        c
    }
    /// QRAND: (bytes, measured on a backend's qubits)
    pub fn rand(&self, n: usize) -> Result<(Vec<u8>, bool), Error> {
        let mut b = vec![0u8; n];
        let r = unsafe { qarm_rt_rand(b.as_mut_ptr() as *mut c_void, n as c_int) };
        if r < 0 { Err(refused()) } else { Ok((b, r == 1)) }
    }
    /// QCIRC: one value per shot, every qubit measured at the end (bit q = qubit q).
    pub fn circuit(&self, qubits: u32, gates: &[Gate], shots: usize) -> Result<Vec<u64>, Error> {
        let c = CircuitT { qubits, gates: gates.len() as u32, g: gates.as_ptr() };
        let mut s = vec![0u64; shots];
        if unsafe { qarm_rt_circuit(&c, shots as c_int, s.as_mut_ptr()) } < 0 { return Err(refused()); }
        Ok(s)
    }
    /// The shots as (bitstring, count), the last character qubit 0, sorted.
    pub fn counts(&self, qubits: u32, gates: &[Gate], shots: usize) -> Result<Vec<(String, usize)>, Error> {
        let mut m = std::collections::BTreeMap::new();
        for v in self.circuit(qubits, gates, shots)? {
            *m.entry(format!("{:0width$b}", v, width = qubits as usize)).or_insert(0) += 1;
        }
        Ok(m.into_iter().collect())
    }
    pub fn vqe(&self, h: &Hamiltonian, a: &Ansatz) -> Result<Vqe, Error> {
        let ht = HamiltonianT { qubits: h.qubits, terms: h.terms.len() as u32, constant: h.constant, t: h.terms.as_ptr() };
        let at = AnsatzT { qubits: a.qubits, params: a.params, ops: a.ops.len() as u32, reserved: 0, init: a.init, op: a.ops.as_ptr() };
        let mut rt = std::ptr::null_mut();
        let r = unsafe { qarm_rt_load(&ht, &at, &mut rt) };
        if r < 0 { return Err(refused()); }
        let place = text(unsafe { qarm_rt_where(rt) });
        Ok(Vqe { rt, params: a.params as usize, quantum: r == 1, place })
    }
}
