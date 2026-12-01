"""Retrieval-fidelity bench for the deepseek-suite skill (development only).

`bench.runner` does the work: it loads `cases.json`, calls `search` and `fetch`
through the skill's own modules in process, scores four retrieval metrics and
renders the scorecard. `bench/run.py` is the command-line entry.

The bench judges retrieval, not truth: see the runner docstring and the
`Bench (development only)` section of README.md.
"""
