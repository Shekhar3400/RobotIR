# RobotIR Roadmap

## Released

### v0.1 — Foundation
- RobotIR Specification v0.1
- YAML parser, IR AST, validator, capability checker
- Optimizer (dead motion elimination, motion merge)
- URScript backend
- CLI (compile, validate, check-capabilities, info, backends)
- 112 tests

### v0.2 — Multi-Backend
- ABB RAPID backend
- Backend registry, factory, metadata
- `CompilerContext`, diagnostics, source map
- Backend comparison tests
- Golden file tests
- 212 tests

### v0.3 — Intelligent Compiler
- Static Analysis Engine (8 rules, RIR4xxx)
- Safety Verification Engine (5 rules, RIR3xxx)
- Capability Inference Engine (13 types)
- Workspace Analysis
- Call Graph (DOT/Mermaid/JSON)
- Visualizer (AST, pipeline, capabilities)
- Compiler Report + Research Mode
- 4 new optimizer passes
- 387 tests

### v0.4 (current) — Research Release
- Formal Specification 1.0 (EBNF grammar)
- Benchmark Framework + 50+ standard programs
- Compiler Explorer (`explain` command)
- Compiler Metrics
- Research Report Generator
- Open-source documentation (CONTRIBUTING, ROADMAP, API)
- 500+ tests

## Planned

### v0.5 — Additional Backends
- KUKA KRL backend
- FANUC TP backend
- Yaskawa INFORM backend (experimental)

### v0.6 — ROS 2 Integration
- ROS 2 Action Server backend
- MoveIt 2 motion planning interface
- ROS 2 launch file generation

### v0.7 — Simulation
- Gazebo/Isaac Sim backend
- URSim validation pipeline
- RobotStudio validation pipeline

### v1.0 — Stable Release
- MLIR dialect integration
- Full forward kinematics workspace analysis (DH parameters)
- SSA-based dataflow analysis
- Language Server Protocol (LSP) support
- Binary IR format (FlatBuffers)
- Signed release artifacts

### v2.0 — Research Platform
- Multi-robot coordination primitives
- Task planning interface
- Skill library / marketplace
- Cloud compilation service
- Web-based Compiler Explorer UI
