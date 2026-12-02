fn main() {
    let manifest_dir = std::env::var("CARGO_MANIFEST_DIR").unwrap();
    let lib_dir = format!("{}/../../native/build", manifest_dir);
    println!("cargo:rustc-link-search=native={}", lib_dir);
    println!("cargo:rustc-link-lib=dylib=rtgcore");
    println!("cargo:rustc-link-arg=-Wl,-rpath,{}", lib_dir);
}
