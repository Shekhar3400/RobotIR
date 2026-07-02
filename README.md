# RobotIR

> **An Intermediate Representation for Robotic Skills — Write once, compile anywhere.**

[![Tests](https://img.shields.io/badge/tests-627%20passing-brightgreen)](#testing)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue)](https://python.org)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE)
[![Version](https://img.shields.io/badge/version-5.1-orange)](#versions)

RobotIR is an open-source compiler infrastructure for robotic skills — similar in spirit
to LLVM IR for general programs, but targeting industrial and collaborative robots.
Write a robot skill once in hardware-agnostic YAML, compile it to URScript, ABB RAPID,
or any other robot language — and now **run it live in a 3D visualizer** without a
physical robot, URSim, ROS, or Gazebo.

---

## Architecture

```
.robotir.yaml
    │
    ▼ Parser → AST → Validator
    ▼ Static Analyzer (RIR4xxx)
    ▼ Safety Verifier (RIR3xxx)
    ▼ Capability Inference
    ▼ Workspace Analysis
    ▼ Optimization Pipeline (5 passes)
    ▼
    ├─→ URScript (.script)   Universal Robots
    ├─→ RAPID   (.mod)       ABB
    │
    └─→ Runtime Interpreter
            │
            ▼ RobotState (joints, TCP, I/O, gripper)
            ▼
        3D Visualizer (UR5e / IRB2600 / Panda)
```

---

## Quick Start

```bash
git clone https://github.com/robotir/robotir
cd robotir
pip install -e ".[dev]"

# Compile to URScript
py -m robotir.cli.main compile -i examples/pick_and_place.robotir.yaml -b urscript -p ur5e

# Open 3D viewer
py -m robotir.cli.main run examples/pick_and_place.robotir.yaml

# Full intelligent pipeline (static analysis + safety + report)
py -m robotir.cli.main analyze -i examples/pick_and_place.robotir.yaml

# Research report
py -m robotir.cli.main research-report -i examples/pick_and_place.robotir.yaml

# Run all 627 tests
py -m pytest tests/
```

---

## RobotIR Syntax

```yaml
robotir_version: "0.1"
metadata:
  name: "Pick and Place"
  author: "Alice"

entry_point: pick_and_place

skills:
  - name: open_gripper
    body:
      - type: SetDO
        channel: 0
        value: false
      - type: WaitTime
        duration: 0.3

  - name: pick_and_place
    entry: true
    parameters:
      - name: pick_pose
        type: Pose
      - name: place_pose
        type: Pose
    body:
      - type: Call
        skill: open_gripper
      - type: MoveJ
        target: [0.0, -1.5708, 1.5708, -1.5708, -1.5708, 0.0]
        speed: 0.5
      - type: MoveL
        target: pick_pose
        speed: 0.2
      - type: SetDO
        channel: 0
        value: true   # close gripper
      - type: MoveL
        target: place_pose
        speed: 0.2
      - type: SetDO
        channel: 0
        value: false  # open gripper
```

---

## 3D Visualizer

```bash
py -m robotir.cli.main run examples/pick_and_place.robotir.yaml
```

### Controls

| Key / Mouse | Action |
|-------------|--------|
| `SPACE` | Play / Pause |
| `.` | Step one instruction |
| `R` | Restart |
| `S` | Screenshot |
| `+` / `-` | Speed (0.25x – 4x) |
| `1` | Orbit camera |
| `2` | Top view |
| `3` | Front view |
| `4` | Side view |
| `5` | Follow TCP |
| `6` | Follow robot |
| Left drag | Orbit |
| Right drag | Pan |
| Scroll | Zoom |

### Supported Robots (visual models)
- **UR5e** — Universal Robots (blue metallic)
- **IRB 2600** — ABB (orange industrial)
- **Panda** — Franka Emika (white/dark academic)

---

## Compiler Commands

```bash
# Compile
robotir compile -i skill.yaml -b urscript -p ur5e
robotir compile -i skill.yaml -b rapid -p irb2600

# Validate
robotir validate -i skill.yaml

# Static analysis + safety + report
robotir analyze -i skill.yaml -b urscript -p ur5e

# Compiler Explorer (all pipeline stages)
robotir explain -i skill.yaml --markdown -o explanation.md

# Research report
robotir research-report -i skill.yaml --json

# Visualize IR
robotir visualize -i skill.yaml --view callgraph --format mermaid
robotir visualize -i skill.yaml --view ast
robotir visualize -i skill.yaml --view pipeline

# 3D runtime
robotir run examples/pick_and_place.robotir.yaml
```

---

## Intelligence Features (v3+)

### Static Analysis (RIR4xxx)
- Undefined / duplicate / unused variables
- Dead skills, unreachable code
- Infinite recursion, circular dependencies
- Missing required parameters

### Safety Verification (RIR3xxx)
- Payload exceeded (`RIR3001`)
- Speed limit exceeded (`RIR3002`)
- High acceleration warning (`RIR3003`)
- MoveL after gripper release (`RIR3008`)
- Unsafe digital output channels (`RIR3006`)

### Capability Inference
Automatically infers what the robot needs (gripper, force control, etc.) from the IR.

### Optimization Passes (5 passes)
1. Dead Skill Elimination
2. Constant Folding
3. Dead Motion Elimination
4. Duplicate Wait Removal
5. Motion Merge

---

## Backends

| Backend | Language | Robots |
|---------|----------|--------|
| `urscript` | URScript 5.x | UR3/5/10/e/16e/20/30 |
| `rapid` | ABB RAPID | IRB series |

---

## Test Suite

```bash
py -m pytest tests/ -v      # 627 tests, all passing
py -m pytest tests/ -q      # quiet mode
py -m pytest tests/test_runtime_interpreter.py  # runtime only
```

| Module | Tests |
|--------|-------|
| Parser | 31 |
| Validator | 15 |
| Capability | 21 |
| Optimizer (v1+v3) | 52 |
| Backends (UR + RAPID) | 127 |
| Static Analysis | 28 |
| Safety | 19 |
| Inference | 15 |
| Graph | 20 |
| Diagnostics | 20 |
| Report | 27 |
| Benchmark | 30 |
| Metrics | 20 |
| Explain | 14 |
| Runtime | 73 |
| Robot Models | 26 |
| Visualizer | 25 |
| Workspace | 8 |
| **Total** | **627** |

---

## Benchmark Results

50+ standard programs across 4 difficulty levels.

```bash
py -c "
import robotir.backend.ur.backend
from robotir.benchmark.runner import BenchmarkRunner
from robotir.capability.profile import RobotProfile
p = RobotProfile.from_yaml_file('src/robotir/capability/profiles/ur5e.yaml')
r = BenchmarkRunner(profile=p, warmup_runs=0, measure_runs=1)
suite = r.run_directory('benchmarks/programs/beginner', label='beginner')
print(suite.format_summary())
"
```

Typical results:
- Average compile time: **< 2 ms**
- Pass rate: **100%**
- Memory: **< 10 KB** per program

---

## Research

RobotIR is designed for IEEE research publication. Generate a structured report:

```bash
py -m robotir.cli.main research-report -i examples/pick_and_place.robotir.yaml
```

Output includes: skill count, IR nodes, inferred capabilities, optimizer changes,
generated lines, compile time.

---

## Project Structure

```
src/robotir/
  ir/           Core IR types and nodes
  parser/       YAML → IR
  validator/    Semantic validation
  analysis/     Static analysis (v3)
  safety/       Safety verification (v3)
  inference/    Capability inference (v3)
  workspace/    Workspace analysis (v3)
  optimizer/    5 optimization passes
  backend/      Backend interface + UR + RAPID
  graph/        Call graph (DOT/Mermaid/JSON)
  visualizer/   IR visualization
  report/       Compiler + research reports
  metrics/      Compiler metrics (v4)
  benchmark/    Benchmark framework (v4)
  explain/      Compiler Explorer (v4)
  runtime/      Interpreter + executor + state (v5)
  visualizer3d/ 3D viewer (v5)
  compiler.py   Full pipeline orchestrator
  cli/          Command-line interface
```

---

## Contributing

See [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md).

## Roadmap

See [docs/ROADMAP.md](docs/ROADMAP.md).

## License

Apache 2.0 — see [LICENSE](LICENSE).

---

*RobotIR: Write once, compile anywhere.*
