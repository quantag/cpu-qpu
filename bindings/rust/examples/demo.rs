// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Quantag IT Solutions GmbH
// libqarm from Rust: a Bell pair, QRAND, and H2's ground-state energy by VQE.
//   QARM_LIB_DIR=build/libqarm cargo run --example demo
use qarm::{Ansatz, Gate, Hamiltonian, Runtime};

fn main() -> Result<(), qarm::Error> {
    let q = Runtime::new();
    println!("libqarm {} (QISA {}), backend {}", q.version(), q.isa(), q.backend());
    let bell = q.counts(2, &[Gate::h(0), Gate::cx(0, 1)], 1000)?;
    println!("Bell: {}", bell.iter().map(|(k, n)| format!("{k} {n}")).collect::<Vec<_>>().join(", "));
    let (bytes, quantum) = q.rand(8)?;
    println!("QRAND: {} ({})", bytes.iter().map(|b| format!("{b:02X}")).collect::<String>(),
             if quantum { "measured" } else { "pseudo-random" });
    let h2 = Hamiltonian::new(2, &[("II", -1.052373245772859), ("IZ", 0.39793742484318045),
        ("ZI", -0.39793742484318045), ("ZZ", -0.01128010425623538), ("XX", 0.18093119978423156)], 0.7199689944489797);
    let ansatz = Ansatz::new(2, 1).ry(0, 0).x(1).cx(0, 1);
    let vqe = q.vqe(&h2, &ansatz)?;
    let (mut lo, mut hi, mut best) = (-std::f64::consts::PI, std::f64::consts::PI, 0.0);
    for _ in 0..4 {                                  // a grid, then a finer one around the lowest point
        let thetas: Vec<Vec<f64>> = (0..17).map(|i| vec![lo + (hi - lo) * i as f64 / 16.0]).collect();
        let e = vqe.energies(&thetas)?;
        let m = (0..e.len()).min_by(|&a, &b| e[a].0.total_cmp(&e[b].0)).unwrap();
        best = thetas[m][0];
        let step = (hi - lo) / 16.0;
        lo = best - step;
        hi = best + step;
    }
    let (energy, grad) = vqe.gradient(&[best])?;
    println!("H2 VQE ({}): theta = {best:.6}, E = {energy:.6} Ha, dE/dtheta = {:.2e}; exact -1.137306 Ha", vqe.place, grad[0]);
    Ok(())
}
