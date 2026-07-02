# RobotIR Version 3 Architecture

## Overview

Version 3 evolves RobotIR from a compiler into an **intelligent robotics compiler** —
one that detects robotics mistakes before code generation, inspired by Rust, Clang, and LLVM.

## Full v3 Pipeline

```
.robotir.yaml
      │
      ▼
 ┌─────────┐
 │  Parser  │  src/robotir/parser/
 └─────────┘
      │  Program (IR AST)
      ▼
┌───────────┐
│ Validator │  src/robotir/validator/     ← v1: structural correctness
└───────────┘
      │
      ▼
┌──────────────────┐
│ Static Analyzer  │  src/robotir/analysis/  ← v3: semantic intelligence
│                  │
│ • Undefined vars │  RIR4001
│ • Duplicate vars │  RIR4002
│ • Unused vars    │  RIR4003
│ • Dead skills    │  RIR4004
│ • Unreachable    │  RIR4005
│ • ∞ Recursion    │  RIR4006
│ • Circular deps  │  RIR4007
│ • Missing params │  RIR4008
└──────────────────┘
      │
      ▼
┌───────────────────┐
│ Safety Verifier   │  src/robotir/safety/   ← v3: physical safety
│                   │
│ • Payload check   │  RIR3001
│ • Speed check     │  RIR3002
│ • Accel check     │  RIR3003
│ • Motion order    │  RIR3008
│ • Unsafe I/O      │  RIR3006
└───────────────────┘
      │
      ▼
┌────────────────────────┐
│ Capability Inference   │  src/robotir/inference/   ← v3: automatic inference
│                        │
│ Infers from IR:        │
│ • JOINT_MOTION         │
│ • LINEAR_MOTION        │
│ • CARTESIAN_MOTION     │
│ • GRIPPER              │
│ • FORCE_CONTROL        │
│ • DIGITAL_IO           │
│ • LOOPING              │
│ • SKILL_COMPOSITION    │
└────────────────────────┘
      │
      ▼
┌─────────────────────────┐
│ Workspace Analysis      │  src/robotir/workspace/   ← v3: reachability
│                         │
│ • Cartesian reachability│  RIR5001
│ • Joint limit check     │  RIR5002
└─────────────────────────┘
      │
      ▼
┌──────────────────┐
│CapabilityChecker │  src/robotir/capability/   ← v2: profile matching
└──────────────────┘
      │
      ▼
┌──────────────────────────────────────────┐
│ Optimization Pipeline                    │  src/robotir/optimizer/
│                                          │
│  1. DeadSkillEliminationPass   (v3)      │
│  2. ConstantFoldingPass        (v3)      │
│  3. DeadMotionEliminationPass  (v1)      │
│  4. DuplicateWaitRemovalPass   (v3)      │
│  5. MotionMergePass            (v1)      │
│  6. CommentRemovalPass         (v3, opt) │
└──────────────────────────────────────────┘
      │
      ▼
┌───────────────────────────────┐
│ Call Graph Builder            │  src/robotir/graph/
│ (dead skill analysis, order)  │
└───────────────────────────────┘
      │
      ▼
┌─────────┐
│ Backend │  src/robotir/backend/
│  ├ UR   │  → .script  (Universal Robots URScript)
│  └ RAPID│  → .mod     (ABB RAPID)
└─────────┘
      │
      ▼
┌──────────────────┐
│ Compiler Report  │  src/robotir/report/
│ • Text report    │
│ • JSON report    │
│ • Research mode  │  (IEEE-ready statistics)
└──────────────────┘
```

---

## Diagnostic Error Codes

| Range    | Category            | Example                          |
|----------|---------------------|----------------------------------|
| RIR1xxx  | Parser              | RIR1001: Missing field           |
| RIR2xxx  | Validator           | (uses ValidationError codes)     |
| RIR3xxx  | Safety Verifier     | RIR3001: Payload exceeded        |
| RIR4xxx  | Static Analyzer     | RIR4006: Infinite recursion      |
| RIR5xxx  | Workspace Analysis  | RIR5001: Target unreachable      |
| RIR6xxx  | Capability Inference| RIR6001: Capability inferred     |
| RIR7xxx  | Optimizer           | RIR7001: Dead skill eliminated   |
| RIR9xxx  | Internal            | RIR9001: Internal error          |

### Example Diagnostic Output (Rust-style)

```
ERROR RIR3001: Payload exceeded. Robot: ur5e  Maximum: 5.0 kg  Requested: 8.0 kg
  --> pick_and_place.robotir.yaml:0 (skill 'pick_part')
  note: Profile max payload: 5.0 kg
  help: Reduce the tool/object weight or choose a robot with payload > 8.0 kg.

WARNING RIR4004: Skill 'debug_helper' is defined but never called
  help: Remove skill 'debug_helper' or call it from another skill.

ERROR RIR4006: Skill 'pick' calls itself unconditionally — infinite recursion
  --> skill.yaml:15 (skill 'pick')
  help: Add a conditional guard or restructure using a loop.
```

---

## New Modules in v3

| Module | Purpose |
|--------|---------|
| `src/robotir/diagnostics/` | Professional diagnostic engine (codes, snippets, suggestions) |
| `src/robotir/analysis/` | Static analysis engine (8 built-in rules) |
| `src/robotir/safety/` | Safety verification engine (5 built-in rules) |
| `src/robotir/inference/` | Capability inference engine (13 capability types) |
| `src/robotir/workspace/` | Workspace reachability and joint limit analysis |
| `src/robotir/graph/` | Call graph (DOT, Mermaid, JSON exports) |
| `src/robotir/visualizer/` | IR visualization (AST tree, pipeline diagram) |
| `src/robotir/report/` | Compiler report (text, JSON, research mode) |

### New Optimizer Passes (v3)

| Pass | Code | Description |
|------|------|-------------|
| `DeadSkillEliminationPass` | RIR7001 | Remove unreachable skills from entry |
| `ConstantFoldingPass` | RIR7003 | Fold string-encoded constants |
| `DuplicateWaitRemovalPass` | RIR7006 | Merge adjacent identical waits |
| `CommentRemovalPass` | — | Strip comments in release mode |

---

## CLI Commands (v3)

```bash
# Full v3 intelligent pipeline
robotir analyze -i skill.robotir.yaml -b urscript -p ur5e

# Research mode report (IEEE paper metrics)
robotir research-report -i skill.robotir.yaml --json

# Visualize the call graph
robotir visualize -i skill.robotir.yaml --view callgraph --format dot

# Visualize the compiler pipeline
robotir visualize -i skill.robotir.yaml --view pipeline

# Visualize the AST
robotir visualize -i skill.robotir.yaml --view ast

# Release mode (strip comments)
robotir analyze -i skill.robotir.yaml --release

# With JSON report file
robotir analyze -i skill.robotir.yaml --report-file report.json
```

---

## Compiler Class (v3)

```python
from robotir.compiler import Compiler, CompilerOptions
from robotir.capability.profile import RobotProfile

profile = RobotProfile.from_yaml_file("profiles/ur5e.yaml")
options = CompilerOptions(
    backend="urscript",
    profile=profile,
    analyze=True,            # static analysis
    verify_safety=True,      # safety verification
    infer_capabilities=True, # capability inference
    generate_report=True,    # compiler report
    release_mode=False,      # keep comments
)

compiler = Compiler()
result = compiler.compile_file("skill.robotir.yaml", options)

# Access all stage results
print(result.analysis)    # AnalysisResult
print(result.safety)      # SafetyResult
print(result.inference)   # InferenceResult
print(result.report)      # CompilerReport
print(result.source_code) # generated code
print(result.render_report())          # human text
print(result.research_summary())       # IEEE metrics
print(result.report_json())            # JSON report
```

---

## Test Coverage

| Test File | Tests | Coverage |
|-----------|-------|---------|
| `test_diagnostics.py` | 20 | Diagnostic engine, codes, formatting |
| `test_analysis.py` | 28 | All 8 analysis rules + integration |
| `test_safety.py` | 19 | All 5 safety rules + integration |
| `test_inference.py` | 15 | All 13 capability types |
| `test_graph.py` | 20 | Call graph, DOT/Mermaid/JSON |
| `test_optimizer_v3.py` | 26 | 4 new optimization passes |
| `test_visualizer.py` | 10 | All 4 visualization views |
| `test_report.py` | 27 | Report text/JSON/research + v3 pipeline |
| `test_workspace.py` | 8 | Workspace reachability analysis |
| (v1/v2 tests) | 214 | Parser, validator, backends, compiler |
| **Total** | **387** | |
