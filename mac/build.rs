use std::{env, path::PathBuf, process::Command};

fn main() {
    println!("cargo:rerun-if-changed=src/mac.m");
    let object = PathBuf::from(env::var_os("OUT_DIR").unwrap()).join("mac.o");
    let built = Command::new("xcrun")
        .args(["clang", "-fobjc-arc", "-O2", "-mmacosx-version-min=14.0", "-c", "src/mac.m", "-o"])
        .arg(&object)
        .status()
        .unwrap();
    assert!(built.success());
    println!("cargo:rustc-link-arg={}", object.display());
    for framework in ["Foundation", "AppKit", "ServiceManagement"] {
        println!("cargo:rustc-link-lib=framework={framework}");
    }
}
