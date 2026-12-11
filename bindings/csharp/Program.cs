// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Quantag IT Solutions GmbH
//
// libqarm from C#: a Bell pair, quantum random bytes, and the H2 molecule's ground-state energy by VQE.
//   dotnet run --project bindings/csharp          (QARM_LIB: the library; QARM_BACKEND: exact, simulator, ibm, qdmi)
using System;
using System.Linq;
using Quantag.Qarm;

var q = new Runtime();
var messages = new System.Collections.Generic.List<string>();
q.OnMessage(messages.Add);
Console.WriteLine($"libqarm {q.Version} (QISA {q.Isa}), backend {q.Backend}");

var bell = q.Counts(2, new[] { Gate.H(0), Gate.CX(0, 1) }, 1000);
Console.WriteLine("Bell: " + string.Join(", ", bell.Select(kv => $"{kv.Key} {kv.Value}")));
Console.WriteLine("  " + messages.Last());

var (bytes, quantum) = q.Rand(8);
Console.WriteLine($"QRAND: {Convert.ToHexString(bytes)} ({(quantum ? "measured" : "pseudo-random")})");

// H2 at 0.735 Angstrom (STO-3G, parity mapping, two qubits); ground state -1.137306 Ha
var h2 = new Hamiltonian(2, new[] { ("II", -1.052373245772859), ("IZ", 0.39793742484318045),
    ("ZI", -0.39793742484318045), ("ZZ", -0.01128010425623538), ("XX", 0.18093119978423156) }, 0.7199689944489797);
var ansatz = new Ansatz(2, 1).RY(0, 0).X(1).CX(0, 1);
using (var vqe = q.Vqe(h2, ansatz))
{
    double lo = -Math.PI, hi = Math.PI, best = 0, eBest = 0;
    for (int round = 0; round < 4; round++)          // a grid, then a finer one around the lowest point
    {
        var thetas = Enumerable.Range(0, 17).Select(i => new[] { lo + (hi - lo) * i / 16 }).ToArray();
        var e = vqe.Energies(thetas);
        int m = Enumerable.Range(0, e.Length).OrderBy(i => e[i].Energy).First();
        best = thetas[m][0]; eBest = e[m].Energy;
        double step = (hi - lo) / 16; lo = best - step; hi = best + step;
    }
    var (energy, grad) = vqe.Gradient(new[] { best });
    Console.WriteLine($"H2 VQE ({vqe.Where}): theta = {best:F6}, E = {energy:F6} Ha, dE/dtheta = {grad[0]:E2}; exact -1.137306 Ha");
}
q.OnMessage(null);
