# Contributing to RobotIR

Thank you for your interest in contributing. RobotIR is an open-source
research project targeting both production use and IEEE publication quality.

## Quick Start

```bash
git clone https://github.com/robotir/robotir
cd robotir
pip install -e ".[dev]"
py -m pytest tests/
```

## How to Contribute

### Reporting Bugs

Use the GitHub issue tracker. Include:
- RobotIR version (`py -m robotir.cli.main --version`)
- Input `.robotir.yaml` file
- Expected vs actual behaviour
- Python version and OS

### Proposing Features

Open a GitHub Discussion before opening a PR for large features.
For small fixes, a PR with a clear description is sufficient.

### Adding a Backend

See `docs/backend_guide.md` for the complete walkthrough.
Backends live in `src/robotir/backend/<name>/`.

### Adding an Optimization Pass

Implement the `OptimizationPass` protocol in `src/robotir/optimizer/passes/`.
Add it to `OptimizationPipeline.default()` and write tests.

### Adding a Static Analysis Rule

Implement `AnalysisRule` protocol in `src/robotir/analysis/analyzer.py`.
Add to `DEFAULT_ANALYSIS_RULES` and write tests in `tests/test_analysis.py`.

## Code Standards

- Python 3.11+ type annotations on every public function and class
- Docstrings on every public module, class, and method
- SOLID principles — single responsibility, open/closed, dependency inversion
- Frozen dataclasses for all IR nodes (no mutation after construction)
- No global mutable state outside `BackendRegistry`
- `ruff check .` and `ruff format .` must pass
- `py -m pytest tests/` must pass at 100%

## Testing Requirements

- Every new feature needs tests
- New backends: minimum 20 tests covering all supported node types
- New optimizer passes: test both the pass in isolation and via pipeline
- New analysis rules: test pass case, fail case, and edge cases

## Commit Convention

```
feat: add KUKA KRL backend
fix: correct joint-angle degree conversion in RAPID emitter
test: add workspace analysis edge cases
docs: update backend_guide with KRL example
```

## Project Structure

```
src/robotir/
  ir/          Core IR types and nodes (DO NOT change without spec update)
  parser/      YAML → IR
  validator/   Semantic validation
  analysis/    Static analysis (v3)
  safety/      Safety verification (v3)
  inference/   Capability inference (v3)
  workspace/   Workspace analysis (v3)
  optimizer/   Optimization passes
  backend/     Backend interface + registry + implementations
  graph/       Call graph
  visualizer/  Visualization
  report/      Reports
  metrics/     Metrics (v4)
  benchmark/   Benchmarks (v4)
  explain/     Compiler explorer (v4)
  compiler.py  Full pipeline orchestrator
  cli/         Command-line interface
```

## License

Apache 2.0. All contributions are licensed under the same terms.
