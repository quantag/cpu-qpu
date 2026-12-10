// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Quantag IT Solutions GmbH
//
// libqarm from C# (.NET 6 and newer): the QISA runtime's shared library through P/Invoke. Copy this file into a
// project; the library (qarm.dll, libqarm.so, libqarm.dylib) goes beside the program, or QARM_LIB names it.
//
//   var q = new Quantag.Qarm.Runtime();
//   Console.WriteLine($"{q.Version} {q.Backend}");
//   var shots = q.Circuit(2, new[] { Gate.H(0), Gate.CX(0, 1) }, 1000);       // one ulong per shot, bit q = qubit q
//   using var vqe = q.Vqe(hamiltonian, ansatz);  double e = vqe.Energy(new[] { 0.2 }).Energy;
//
// The tables are those of qarm_isa.h (docs/qarm_isa.md, section 5), with the same layouts.
using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;

namespace Quantag.Qarm
{
    [StructLayout(LayoutKind.Sequential)] public struct Pauli { public ulong X, Z; public double C; }        // 24
    [StructLayout(LayoutKind.Sequential)] public struct Op                                                    // 32
    {
        public byte Kind, Q0, Q1, Param; public uint Reserved; public double Scale; public ulong X, Z;
    }
    [StructLayout(LayoutKind.Sequential)] public struct Gate                                                  // 16
    {
        public byte Kind, Q0, Q1, Q2; public uint Cond; public double Angle;
        public static Gate Of(byte kind, int q0, int q1 = 0, int q2 = 0, double angle = 0, uint cond = 0) =>
            new Gate { Kind = kind, Q0 = (byte)q0, Q1 = (byte)q1, Q2 = (byte)q2, Angle = angle, Cond = cond };
        public static Gate X(int q) => Of(1, q);
        public static Gate Y(int q) => Of(2, q);
        public static Gate Z(int q) => Of(3, q);
        public static Gate H(int q) => Of(4, q);
        public static Gate S(int q) => Of(5, q);
        public static Gate T(int q) => Of(7, q);
        public static Gate RX(int q, double a) => Of(10, q, angle: a);
        public static Gate RY(int q, double a) => Of(11, q, angle: a);
        public static Gate RZ(int q, double a) => Of(12, q, angle: a);
        public static Gate CX(int c, int t) => Of(13, c, t);
        public static Gate CZ(int a, int b) => Of(14, a, b);
        public static Gate Swap(int a, int b) => Of(15, a, b);
        public static Gate CCX(int a, int b, int t) => Of(16, a, b, t);
        public static Gate Measure(int q, int clbit) => Of(17, q, clbit);                // dynamic circuits
        public static Gate Reset(int q) => Of(18, q);
        /// <summary>The gate only when clbits lo .. lo + n - 1, read as a number, equal v (QARM_IF).</summary>
        public Gate If(int lo, int n, int v) { var g = this; g.Cond = 0x80000000u | (uint)(n - 1) << 24 | (uint)(v & 0xff) << 8 | (uint)lo; return g; }
    }
    [StructLayout(LayoutKind.Sequential)] struct HamiltonianT { public uint Qubits, Terms; public double Constant; public IntPtr T; }
    [StructLayout(LayoutKind.Sequential)] struct AnsatzT { public uint Qubits, Params, Ops, Reserved; public ulong Init; public IntPtr Op; }
    [StructLayout(LayoutKind.Sequential)] struct CircuitT { public uint Qubits, Gates; public IntPtr G; }
    [StructLayout(LayoutKind.Sequential)] struct DCircuitT { public uint Qubits, Gates, Clbits, Flags; public IntPtr G; }
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Ansi)] public struct Capabilities
    {
        public uint Version, Features, Qubits, Flags;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 48)] public string Backend;
    }

    public class QarmException : Exception { public QarmException(string m) : base(m) { } }

    static class Native
    {
        const string L = "qarm";
        static Native()
        {
            NativeLibrary.SetDllImportResolver(typeof(Native).Assembly, (name, asm, path) =>
            {
                var env = Environment.GetEnvironmentVariable("QARM_LIB");
                if (name == L && !string.IsNullOrEmpty(env)) return NativeLibrary.Load(env);
                return IntPtr.Zero;                     // the default search: beside the program, then the system's
            });
        }
        internal static void Init() { }
        [DllImport(L)] internal static extern uint qarm_lib_version();
        [DllImport(L)] internal static extern uint qarm_lib_isa();
        [DllImport(L)] internal static extern int qarm_lib_set(string name, string? value);
        [DllImport(L)] internal static extern IntPtr qarm_lib_get(string name);
        [DllImport(L)] internal static extern IntPtr qarm_lib_backend();
        [DllImport(L)] internal static extern IntPtr qarm_lib_last_message();
        [UnmanagedFunctionPointer(CallingConvention.Cdecl)] internal delegate void MessageFn(IntPtr message, IntPtr user);
        [DllImport(L)] internal static extern void qarm_lib_on_message(MessageFn? fn, IntPtr user);
        [DllImport(L)] internal static extern int qarm_rt_circuit(ref CircuitT c, int shots, [Out] ulong[] samples);
        [DllImport(L)] internal static extern int qarm_rt_dcircuit(ref DCircuitT c, int shots, [Out] ulong[] samples);
        [DllImport(L)] internal static extern int qarm_rt_rand([Out] byte[] buf, int n);
        [DllImport(L)] internal static extern int qarm_rt_caps(out Capabilities caps);
        [DllImport(L)] internal static extern int qarm_rt_load(ref HamiltonianT h, ref AnsatzT a, out IntPtr rt);
        [DllImport(L)] internal static extern int qarm_rt_expect_n(IntPtr rt, double[] thetas, int k, int shots, [Out] double[] e, [Out] double[] err);
        [DllImport(L)] internal static extern int qarm_rt_grad(IntPtr rt, double[] theta, int shots, out double e, [Out] double[] grad);
        [DllImport(L)] internal static extern int qarm_rt_vsample(IntPtr rt, double[] theta, int shots, [Out] ulong[] samples);
        [DllImport(L)] internal static extern IntPtr qarm_rt_where(IntPtr rt);
        [DllImport(L)] internal static extern void qarm_rt_free(IntPtr rt);
        [DllImport(L)] internal static extern int qarm_rt_session(int open);
    }

    /// <summary>H = constant + sum of c P. Terms as Pauli strings, the last character qubit 0 (as Qiskit writes them).</summary>
    public sealed class Hamiltonian
    {
        public readonly int Qubits; public readonly double Constant; public readonly Pauli[] Terms;
        public Hamiltonian(int qubits, IEnumerable<(string pauli, double c)> terms, double constant = 0)
        {
            Qubits = qubits; Constant = constant;
            var list = new List<Pauli>();
            foreach (var (p, c) in terms) { var (x, z) = Masks(p); list.Add(new Pauli { X = x, Z = z, C = c }); }
            Terms = list.ToArray();
        }
        public static (ulong x, ulong z) Masks(string p)
        {
            ulong x = 0, z = 0;
            for (int q = 0; q < p.Length; q++)
            {
                char ch = char.ToUpperInvariant(p[p.Length - 1 - q]);
                if (ch == 'X' || ch == 'Y') x |= 1UL << q;
                if (ch == 'Z' || ch == 'Y') z |= 1UL << q;
                if ("IXYZ".IndexOf(ch) < 0) throw new ArgumentException($"{p}: only I, X, Y and Z");
            }
            return (x, z);
        }
    }

    /// <summary>|init>, then the operations: RY and RZ exp(-i a G/2), a Pauli rotation exp(-i a P), a = scale theta[param].</summary>
    public sealed class Ansatz
    {
        public readonly int Qubits, Params; public readonly ulong Init; readonly List<Op> ops = new();
        public Ansatz(int qubits, int parameters, ulong init = 0) { Qubits = qubits; Params = parameters; Init = init; }
        public Ansatz X(int q) { ops.Add(new Op { Kind = 1, Q0 = (byte)q }); return this; }
        public Ansatz H(int q) { ops.Add(new Op { Kind = 2, Q0 = (byte)q }); return this; }
        public Ansatz CX(int c, int t) { ops.Add(new Op { Kind = 3, Q0 = (byte)c, Q1 = (byte)t }); return this; }
        public Ansatz CZ(int a, int b) { ops.Add(new Op { Kind = 4, Q0 = (byte)a, Q1 = (byte)b }); return this; }
        public Ansatz RY(int q, int param, double scale = 1) { ops.Add(new Op { Kind = 5, Q0 = (byte)q, Param = (byte)param, Scale = scale }); return this; }
        public Ansatz RZ(int q, int param, double scale = 1) { ops.Add(new Op { Kind = 6, Q0 = (byte)q, Param = (byte)param, Scale = scale }); return this; }
        public Ansatz PauliRot(string p, int param, double scale = 1)
        {
            var (x, z) = Hamiltonian.Masks(p);
            ops.Add(new Op { Kind = 7, Param = (byte)param, Scale = scale, X = x, Z = z }); return this;
        }
        internal Op[] Ops => ops.ToArray();
    }

    /// <summary>A Hamiltonian and an ansatz loaded on the backend; Dispose frees them.</summary>
    public sealed class Vqe : IDisposable
    {
        readonly Runtime q; IntPtr rt; GCHandle ht, ot, hh, ah; readonly int nparams;
        public readonly bool Quantum; public readonly string Where;
        internal Vqe(Runtime q, Hamiltonian h, Ansatz a)
        {
            this.q = q; nparams = a.Params;
            ht = GCHandle.Alloc(h.Terms, GCHandleType.Pinned);       // pinned for the call; the runtime copies them
            ot = GCHandle.Alloc(a.Ops, GCHandleType.Pinned);
            var H = new HamiltonianT { Qubits = (uint)h.Qubits, Terms = (uint)h.Terms.Length, Constant = h.Constant, T = ht.AddrOfPinnedObject() };
            var ops = (Op[])ot.Target!;
            var A = new AnsatzT { Qubits = (uint)a.Qubits, Params = (uint)a.Params, Ops = (uint)ops.Length, Init = a.Init, Op = ot.AddrOfPinnedObject() };
            hh = GCHandle.Alloc(H, GCHandleType.Pinned);
            ah = GCHandle.Alloc(A, GCHandleType.Pinned);
            int r = Native.qarm_rt_load(ref H, ref A, out rt);
            if (r < 0) { Free(); throw new QarmException(q.LastMessage); }
            Quantum = r == 1;
            Where = Marshal.PtrToStringAnsi(Native.qarm_rt_where(rt)) ?? "";
        }
        public (double Energy, double Error)[] Energies(double[][] thetas, int shots = 0)
        {
            var flat = new List<double>();
            foreach (var t in thetas) { if (t.Length != nparams) throw new ArgumentException($"{nparams} parameters"); flat.AddRange(t); }
            var e = new double[thetas.Length]; var err = new double[thetas.Length];
            if (Native.qarm_rt_expect_n(rt, flat.ToArray(), thetas.Length, shots, e, err) < 0) throw new QarmException(q.LastMessage);
            var res = new (double, double)[thetas.Length];
            for (int i = 0; i < e.Length; i++) res[i] = (e[i], err[i]);
            return res;
        }
        public (double Energy, double Error) Energy(double[] theta, int shots = 0) => Energies(new[] { theta }, shots)[0];
        public (double Energy, double[] Gradient) Gradient(double[] theta, int shots = 0)
        {
            var g = new double[Math.Max(1, nparams)];
            if (Native.qarm_rt_grad(rt, theta, shots, out double e, g) < 0) throw new QarmException(q.LastMessage);
            return (e, g[..nparams]);
        }
        public ulong[] Sample(double[] theta, int shots)
        {
            var s = new ulong[shots];
            if (Native.qarm_rt_vsample(rt, theta, shots, s) < 0) throw new QarmException(q.LastMessage);
            return s;
        }
        void Free()
        {
            if (rt != IntPtr.Zero) { Native.qarm_rt_free(rt); rt = IntPtr.Zero; }
            foreach (var g in new[] { ht, ot, hh, ah }) if (g.IsAllocated) g.Free();
        }
        public void Dispose() { Free(); GC.SuppressFinalize(this); }
        ~Vqe() { Free(); }
    }

    /// <summary>libqarm. One per process is enough; not thread-safe.</summary>
    public sealed class Runtime
    {
        Native.MessageFn? keep;
        public Runtime() { Native.Init(); }
        static string V(uint v) => $"{v >> 16}.{(v >> 8) & 255}.{v & 255}";
        public string Version => V(Native.qarm_lib_version());
        public string Isa { get { uint v = Native.qarm_lib_isa(); return $"{v >> 8}.{v & 255}"; } }
        public string Backend => Marshal.PtrToStringAnsi(Native.qarm_lib_backend()) ?? "";
        public string LastMessage => Marshal.PtrToStringAnsi(Native.qarm_lib_last_message()) ?? "";
        /// <summary>A setting, as the environment variable of that name (QARM_BACKEND, QARM_CONFIG, QARM_SEED, ...); null: back to the environment.</summary>
        public void Set(string name, string? value) { if (Native.qarm_lib_set(name, value) < 0) throw new QarmException(LastMessage); }
        public string? Get(string name) => Marshal.PtrToStringAnsi(Native.qarm_lib_get(name));
        /// <summary>Reports to the action instead of stderr; null: stderr.</summary>
        public void OnMessage(Action<string>? f)
        {
            keep = f == null ? null : (m, _) => f(Marshal.PtrToStringAnsi(m) ?? "");
            Native.qarm_lib_on_message(keep, IntPtr.Zero);
        }
        public Capabilities Caps() { Native.qarm_rt_caps(out var c); return c; }
        public (byte[] Bytes, bool Quantum) Rand(int n)
        {
            var b = new byte[n]; int r = Native.qarm_rt_rand(b, n);
            if (r < 0) throw new QarmException(LastMessage);
            return (b, r == 1);
        }
        /// <summary>QCIRC: one value per shot, every qubit measured at the end (bit q = qubit q).</summary>
        public ulong[] Circuit(int qubits, Gate[] gates, int shots)
        {
            var h = GCHandle.Alloc(gates, GCHandleType.Pinned);
            try
            {
                var c = new CircuitT { Qubits = (uint)qubits, Gates = (uint)gates.Length, G = h.AddrOfPinnedObject() };
                var s = new ulong[shots];
                if (Native.qarm_rt_circuit(ref c, shots, s) < 0) throw new QarmException(LastMessage);
                return s;
            }
            finally { h.Free(); }
        }
        /// <summary>QDCIRC: one value per shot, the classical register (bit k = clbit k).</summary>
        public ulong[] DCircuit(int qubits, int clbits, Gate[] gates, int shots)
        {
            var h = GCHandle.Alloc(gates, GCHandleType.Pinned);
            try
            {
                var c = new DCircuitT { Qubits = (uint)qubits, Gates = (uint)gates.Length, Clbits = (uint)clbits, G = h.AddrOfPinnedObject() };
                var s = new ulong[shots];
                if (Native.qarm_rt_dcircuit(ref c, shots, s) < 0) throw new QarmException(LastMessage);
                return s;
            }
            finally { h.Free(); }
        }
        /// <summary>The shots as bitstring counts, the last character qubit 0.</summary>
        public SortedDictionary<string, int> Counts(int qubits, Gate[] gates, int shots)
        {
            var d = new SortedDictionary<string, int>();
            foreach (var v in Circuit(qubits, gates, shots))
            {
                var k = Convert.ToString((long)v, 2).PadLeft(qubits, '0');
                d[k] = d.TryGetValue(k, out var n) ? n + 1 : 1;
            }
            return d;
        }
        public Vqe Vqe(Hamiltonian h, Ansatz a) => new Vqe(this, h, a);
        public int Session(bool open) => Native.qarm_rt_session(open ? 1 : 0);
    }
}
