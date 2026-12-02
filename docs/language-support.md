# Language & Platform Support Matrix

RTgCalls is built around a shared C++17 native engine (**RTgCore**) and a stable C ABI ([`native/include/rtgcore/c_api.h`](../native/include/rtgcore/c_api.h)), with an optional pure-Python fallback.

## Verified Languages & Runtimes

| Language / Runtime | Binding Mechanism | Status | Build & Test Command |
| :--- | :--- | :--- | :--- |
| **Python 3.10+** | C++17 extension (`rtgcalls._rtgcore`) + `PythonMediaEngine` fallback | Verified | `PYTHONPATH=src python3 -m unittest discover -s tests -v` |
| **C (C11)** | Shared library `librtgcore.so` + `c_api.h` (ABI v1) | Verified | `gcc -Inative/include native/tests/test_c_api.c -lrtgcore` |
| **C++17** | `RTgCore` headers & static/shared library | Verified | `g++ -std=c++17 -Inative/include ... native/tests/test_rtgcore.cpp` |
| **JavaScript / TypeScript (Node.js)** | Native N-API addon (`bindings/nodejs/build/rtgcore.node`) + `index.d.ts` | Verified | `npm --prefix bindings/nodejs run build && npm --prefix bindings/nodejs test` |

## Additional Languages (Not Yet Built / Tested)

The following languages can target `c_api.h` (`RTGCORE_ABI_VERSION == 1`), **but their toolchains (`go`, `rustc`/`cargo`, `javac`, `dotnet`, `swift`, `dart`, `ruby`, `php`, `lua`, `R`, `julia`) are not installed in this build environment**, so no unverified placeholder bindings are shipped:

- Go (`cgo`)
- Rust (`bindgen` / `extern "C"`)
- Java / Kotlin (JNI)
- C# (P/Invoke)
- Swift / Dart (`dart:ffi`) / Ruby / PHP / Lua / R / Julia

## Thread-Safety & ABI Policy

- `rtgcore::RingBuffer` and `rtgcore::VideoFrameBuffer` use internal `std::mutex` synchronization and are thread-safe across concurrent producers/consumers.
- All `rtgcore_*` C API functions validate null handles and return `rtgcore_status_t` error codes (`RTGCORE_OK == 0`); C++ exceptions never cross the `extern "C"` boundary.
- `rtgcore_abi_version()` returns `RTGCORE_ABI_VERSION` (`1`) for runtime ABI verification.
