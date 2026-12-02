# Contributing to RTgCalls

Thank you for your interest in contributing to RTgCalls!

## Development Setup

```bash
git clone https://github.com/rtgcalls/RTgCalls.git
cd RTgCalls
python3 -m pip install -e ".[dev,pyrogram,telethon]"
```

To build the C++17 `RTgCore` native extension:

```bash
python3 setup.py build_ext --inplace
```

To skip building the native extension and use the pure-Python fallback:

```bash
RTGCALLS_NO_NATIVE=1 python3 -m pip install -e .
```

## Running Tests & Linters

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
flake8 src tests examples benchmarks --max-line-length=110
```

If `native/tests/test_rtgcore.cpp` is modified, compile and run the C++ tests:

```bash
cmake -S native -B native/build
cmake --build native/build
ctest --test-dir native/build --output-on-failure
```

## Code Standards

- Keep Telegram client-specific code isolated in `src/rtgcalls/adapters/`.
- Never commit secrets, session strings, API hashes, or bot tokens.
- Never claim a feature or adapter is supported unless tests pass against it.
