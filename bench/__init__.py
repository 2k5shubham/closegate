"""Performance benchmarks (v1.0 readiness — Phase 3).

Runs from `make bench`. Reproducible numbers we cite in
`documentation/reference/performance.md` and in the
v1.0 launch checklist.

Each benchmark is a standalone script that prints a JSON report to
stdout for easy diffing across releases. The harness uses pure
``timeit`` + ``statistics`` (no pytest-benchmark dep) so it runs in
any closegate-engine venv.
"""
