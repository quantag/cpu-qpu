// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Quantag IT Solutions GmbH
// Links libqarm: QARM_LIB_DIR names its directory (else the linker's default paths).
fn main() {
    println!("cargo:rerun-if-env-changed=QARM_LIB_DIR");
    if let Ok(dir) = std::env::var("QARM_LIB_DIR") {
        println!("cargo:rustc-link-search=native={dir}");
        if std::env::var("CARGO_CFG_TARGET_OS").as_deref() != Ok("windows") {
            println!("cargo:rustc-link-arg=-Wl,-rpath,{dir}");          // found at run time without LD_LIBRARY_PATH
        }
    }
    // Windows: qarm.dll's import library is qarm_imp.lib (qarm.lib is the static library)
    let name = if std::env::var("CARGO_CFG_TARGET_ENV").as_deref() == Ok("msvc") { "qarm_imp" } else { "qarm" };
    println!("cargo:rustc-link-lib=dylib={name}");
}
