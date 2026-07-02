# RobotIR Architecture

## Overview

RobotIR is structured as a classical compiler pipeline, deliberately following
the separation of concerns established by LLVM:

```
Source (.robotir.yaml)
        │
        ▼
   ┌─────────┐
   │  Parser  │  src/robotir/parser/
   └─────────┘
        │  Program (IR AST)
        ▼
  ┌───────────┐
  │ Validator │  src/robotir/validator/
  └───────────┘
        │  ValidationResult
        ▼
┌──────────────────┐
│CapabilityChecker │  src/robotir/capability/
└──────────────────┘
        │  CapabilityResult
        ▼
┌──────────────────────┐
│OptimizationPipeline  │  src/robotir/optimizer/
│  ├ DeadMotionElim    │
│  └ MotionMerge       │
└──────────────────────┘
        │  Program (optimised)
        ▼
  ┌─────────┐
  │ Backend │  src/robotir/backend/
  │  └ UR   │
  └─────────┘
        │
        ▼
  robot-specific source
```

---

## Core IR (`src/robotir/ir/`)

### Design principles

**Immutability.** Every IR node is a Python `frozen=True` dataclass. The
compiler never mutates nodes in place. Passes return new `Program` objects
via `Program.with_skills()`.

**Source provenance.** Every node carries a `SourceLocation` (file, line,
column) so that all downstream diagnostics can point back to the source.

**Typed.** The type system (`ir/types.py`) is a closed set of spatial and
scalar types. All parameters carry an `IRType`; optional `type_hint` on
`AssignNode` allows backends to emit typed variables.

### `ir/types.py`

Defines `IRTypeKind` (enum) and `IRType` (frozen dataclass). Pre-built
singletons (`Pose`, `Float`, `RobotIRBool`, …) avoid repeated construction.
`resolve_type(name)` provides O(1) lookup from a YAML string to an `IRType`.

### `ir/nodes.py`

All instruction types. The node hierarchy:

```
IRNode
├── MotionNode     (motion_type, target, speed, acceleration, blend_radius, via, frame)
├── IONode         (operation, channel, value, variable, timeout)
├── WaitNode       (wait_type, duration, condition, timeout)
├── SkillCallNode  (skill_name, arguments, result_var)
├── IfNode         (condition, then_body, else_body)
├── LoopNode       (body, count, condition)
├── AssignNode     (variable, value, type_hint)
└── CommentNode    (text)
```

`IfNode` and `LoopNode` hold `tuple[IRNode, ...]` children, forming the
recursive AST structure.

### `ir/program.py`

```
Program
├── robotir_version: str
├── skills: dict[str, Skill]
├── entry_point: str | None
└── metadata: ProgramMetadata

Skill
├── name: str
├── parameters: tuple[Parameter, ...]
├── body: tuple[IRNode, ...]
├── metadata: dict[str, str]
└── entry: bool

Parameter
├── name: str
├── ir_type: IRType
└── default: Any | None
```

`Program.with_skills()` is the canonical way to produce a mutated program in
optimisation passes — it copies all fields except `skills`.

---

## Parser (`src/robotir/parser/`)

`YAMLParser` is a stateless class: one instance may parse many files.
It uses `yaml.safe_load` (no arbitrary Python execution) and maps each YAML
mapping to a frozen IR node.

**Node type detection.** A node's type is identified by either:
1. An explicit `type:` key (preferred), or  
2. A key whose name matches a known node type (implicit shorthand).

**Error handling.** All parse errors raise `ParseError` with a structured
`ParseErrorCode`. Errors are never silently swallowed.

---

## Validator (`src/robotir/validator/`)

Implements the **Open/Closed Principle**: the `Validator` is closed for
modification but open for extension via the `ValidationRule` protocol.

Each rule is a small, single-responsibility class:

| Rule | Code | Checks |
|------|------|--------|
| `DuplicateSkillNameRule` | `DUPLICATE_SKILL` | dict key matches skill.name |
| `UndefinedSkillReferenceRule` | `UNDEF_SKILL_REF` | all SkillCallNodes point to existing skills |
| `EmptySkillBodyRule` | `EMPTY_BODY` | no skills have empty bodies (WARNING) |
| `InvalidParameterTypeRule` | `INVALID_PARAM_TYPE` | all param ir_types are non-null |
| `MoveCViaPresentRule` | `MOVEC_MISSING_VIA` | every MoveC has a via waypoint |
| `AssignTypeConsistencyRule` | `UNKNOWN_ASSIGN_TYPE` | type_hints resolve to known types |
| `EntryPointExistsRule` | `MISSING_ENTRY_POINT` | declared entry_point skill exists |
| `MotionSpeedRangeRule` | `SPEED_OUT_OF_RANGE` | speed and acceleration in [0, 1] |

`Validator` returns a `ValidationResult`; it never raises.  
`result.is_valid` is `True` iff there are zero `ERROR`-severity findings.

---

## Capability Checker (`src/robotir/capability/`)

Separates *what the program does* from *what a robot can do*.

`RobotProfile` is a frozen dataclass loaded from YAML. Bundled profiles live
in `capability/profiles/`. Custom profiles can be loaded from any path.

`CapabilityChecker.check(program, profile)` walks all nodes recursively and
tests:
- Every `MotionNode.motion_type` is in `profile.supported_motion_types`
- Every `IONode` with an integer channel has a matching entry in `profile.io_channels`
- Speed fractions ≤ 1.0

Returns `CapabilityResult` — a list of structured `Incompatibility` findings,
never raises.

---

## Optimizer (`src/robotir/optimizer/`)

### Pipeline

`OptimizationPipeline` is a simple ordered chain of `OptimizationPass` objects.
Each pass receives a `Program` and returns `(Program, int)` — the
transformed program and the number of changes made.

`OptimizationPipeline.default()` provides the standard pass order.  
`OptimizationPipeline.empty()` is the identity transform.

### Passes

#### `DeadMotionEliminationPass`

Removes consecutive duplicate motion nodes at the same nesting level.
"Duplicate" means identical `(motion_type, target, speed)` triple.
This pattern appears frequently when hand-authoring skills or composing
sub-skills.

Recursively processes `IfNode` and `LoopNode` children.

#### `MotionMergePass`

Groups consecutive `MoveL` nodes with the same speed and non-zero blend radius
into a logical motion path. Records the group count in skill metadata under
`_motion_merge_groups`. Backends that understand this metadata (e.g., a future
`movep()` emitter for UR) can emit a single blended path call.

---

## Backend System (`src/robotir/backend/`)

### `Backend` (abstract base class)

```python
class Backend(ABC):
    @property
    def name(self) -> str: ...
    @property
    def description(self) -> str: ...
    @property
    def supported_robots(self) -> frozenset[str]: ...
    def compile(self, program: Program, profile: RobotProfile) -> CompilationResult: ...
```

### `BackendRegistry` (singleton)

Backends self-register at import time:

```python
# In backend/ur/backend.py (bottom of file):
BackendRegistry.register_or_replace(URScriptBackend())
```

The CLI imports the backend module, triggering registration. No manual wiring
is required. New backends follow the same pattern.

### URScript Backend (`backend/ur/`)

Three files:

- **`intrinsics.py`** — UR-specific constants, conversion helpers, identifier
  sanitisation. No dependency on IR types — pure conversion utilities.
- **`emitter.py`** — `URScriptEmitter` visits a `Skill` and emits correctly
  indented URScript. Stateful per-skill (owns a `StringIO` buffer). Not
  threadsafe by design — create one per compilation.
- **`backend.py`** — `URScriptBackend` orchestrates: iterates skills, calls
  the emitter, assembles the header and `main()` entry point.

---

## CLI (`src/robotir/cli/`)

`main.py` provides five subcommands via `argparse`:

| Command | Description |
|---------|-------------|
| `compile` | Parse → validate → capability-check → optimise → compile |
| `validate` | Parse and validate only |
| `check-capabilities` | Parse and check against a robot profile |
| `info` | Pretty-print IR structure |
| `backends` | List registered backends |

Colour output uses ANSI escape codes via stdlib only (no `click` or `rich`
dependency). Colour is auto-disabled when stdout is not a TTY.

---

## Testing

Tests live in `tests/` and are structured to mirror the source modules:

| Test file | Coverage |
|-----------|----------|
| `test_parser.py` | YAML parsing, all node types, error cases |
| `test_validator.py` | All rules, valid/invalid programs |
| `test_capability.py` | Profile loading, compatibility checks |
| `test_optimizer.py` | Both passes, pipeline, immutability |
| `test_backend_ur.py` | Intrinsics, emitter, full compilation |

Run the full suite:

```bash
pip install -e ".[dev]"
pytest
```

---

## Future Directions

- **MLIR integration.** RobotIR dialects as MLIR dialects, enabling MLIR's
  existing infrastructure (canonicalisation, generic passes, multi-level lowering).
- **Additional backends.** ABB RAPID, KUKA KRL, ROS 2 action servers,
  Gazebo simulation.
- **Richer type system.** Force/torque types, trajectory types, sensor types.
- **Skill composition patterns.** Sequential, parallel, reactive (event-driven).
- **Binary IR format.** FlatBuffers or Protocol Buffers for compact serialisation.
- **Language server.** LSP server for IDE integration (auto-complete, hover types).
