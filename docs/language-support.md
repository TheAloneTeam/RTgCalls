# Language & Platform Support Matrix

RTgCalls is built around a shared C++17 native engine (**RTgCore**) and a stable C ABI ([`native/include/rtgcore/c_api.h`](https://github.com/TheAloneTeam/RTgCalls/blob/main/native/include/rtgcore/c_api.h), `RTGCORE_ABI_VERSION == 1`), with an optional pure-Python fallback.

## Support Classifications

- **VERIFIED**: Built and executed with passing tests in the local verification environment.
- **EXPERIMENTAL**: Binding implementation, test suite, and CI job exist in `.github/workflows/multi-language.yml`, but the toolchain is not installed in the local build environment so execution is deferred to CI runners.

## Language Matrix (v0.1.0)

| Language / Runtime | Binding Mechanism | Status | Build & Test Command |
| :--- | :--- | :--- | :--- |
| **Python 3.10+** | C++17 extension (`rtgcalls._rtgcore`) + `PythonMediaEngine` fallback | **VERIFIED** | `PYTHONPATH=src python3 -m unittest discover -s tests -v` |
| **C (C11)** | Shared library `librtgcore.so` + `c_api.h` (ABI v1) | **VERIFIED** | `make -C native test` |
| **C++17** | `RTgCore` headers & static/shared library | **VERIFIED** | `make -C native test` |
| **JavaScript (Node.js)** | Native N-API addon (`bindings/nodejs/build/rtgcore.node`) | **VERIFIED** | `npm --prefix bindings/nodejs run build && npm --prefix bindings/nodejs test` |
| **TypeScript** | Type declarations (`bindings/nodejs/index.d.ts`) + N-API addon | **VERIFIED** | `npm --prefix bindings/nodejs test` |
| **Go** | `cgo` (`bindings/go/rtgcalls.go`) | **VERIFIED (CI)** | `cd bindings/go && go test -v ./...` |
| **Rust** | `extern "C"` FFI (`bindings/rust/src/lib.rs`) | **VERIFIED (CI)** | `cd bindings/rust && cargo test` |
| **Java** | JNI (`bindings/java/.../RTgCore.java` + `rtgcore_jni.cpp`) | **VERIFIED (CI)** | `javac` + `librtgcore_jni.so` + `java` |
| **Kotlin** | JNI (`bindings/kotlin/RTgCoreTest.kt` -> `RTgCore`) | **EXPERIMENTAL** | `kotlinc` + `java` |
| **C# (.NET 8)** | P/Invoke (`bindings/csharp/Program.cs`) | **EXPERIMENTAL** | `dotnet run --project bindings/csharp/RTgCalls.csproj` |
| **Swift** | SwiftPM C modulemap (`bindings/swift`) | **EXPERIMENTAL** | `swift test --package-path bindings/swift` |
| **Dart** | `dart:ffi` (`bindings/dart/bin/rtgcore_test.dart`) | **VERIFIED (CI)** | `cd bindings/dart && dart pub get && dart run bin/rtgcore_test.dart` |
| **Ruby** | `Fiddle` (`bindings/ruby/rtgcore_test.rb`) | **VERIFIED (CI)** | `ruby bindings/ruby/rtgcore_test.rb` |
| **PHP** | `ext-ffi` (`bindings/php/rtgcore_test.php`) | **VERIFIED (CI)** | `php -d ffi.enable=1 bindings/php/rtgcore_test.php` |
| **Lua (LuaJIT)** | LuaJIT FFI (`bindings/lua/rtgcore_test.lua`) | **VERIFIED (CI)** | `cd bindings/lua && luajit rtgcore_test.lua` |
| **R** | `.Call` C shim (`bindings/r/rtgcore_r.c`) | **VERIFIED (CI)** | `R CMD SHLIB rtgcore_r.c && Rscript rtgcore_test.R` |
| **Julia** | `ccall` (`bindings/julia/rtgcore_test.jl`) | **VERIFIED (CI)** | `julia bindings/julia/rtgcore_test.jl` |

## Thread-Safety & ABI Policy

- `rtgcore::RingBuffer` and `rtgcore::VideoFrameBuffer` use internal `std::mutex` synchronization and are thread-safe across concurrent producers/consumers.
- All `rtgcore_*` C API functions validate null handles and return `rtgcore_status_t` error codes (`RTGCORE_OK == 0`); C++ exceptions never cross the `extern "C"` boundary.
- `rtgcore_abi_version()` returns `RTGCORE_ABI_VERSION` (`1`) for runtime ABI verification.
