# RobotIR Specification v0.1

**Status:** Draft  
**Authors:** RobotIR Contributors  
**License:** Apache-2.0

---

## 1. Introduction

### 1.1 Overview

RobotIR is an **Intermediate Representation (IR) for robotic skills**.  
It plays a role analogous to LLVM IR in the compiler world, but for robotics:
developers describe *what* a robot should do once, in a hardware-agnostic language,
and *backends* compile that description into robot-specific programs
(URScript, RAPID, KRL, ROS 2 actions, etc.).

A **Skill** is the primary abstraction — a named, parameterised unit of robot
behaviour, comparable to a function in a general-purpose programming language.

### 1.2 Design Philosophy

- **Correctness over convenience.** The IR must be unambiguous.
- **Immutable by design.** IR nodes are never mutated; transformations produce new programs.
- **Backend-agnostic.** The IR carries no robot-specific instructions.
- **Capability-driven.** Whether a skill can run on a given robot is a separate concern
  from whether the skill is well-formed.
- **Extensible.** New instruction types, backends, and optimisation passes can be added
  without changing the core IR.

### 1.3 Scope

RobotIR v0.1 addresses:
- Motion primitives (joint-interpolated, linear, circular)
- Digital and analog I/O
- Control flow (conditionals, loops)
- Skill composition (calling one skill from another)
- Variable assignment

RobotIR does **not** address in v0.1:
- Real-time torque or force control (remains the responsibility of backends)
- Sensor fusion or perception
- Task planning or scheduling
- Multi-robot coordination

---

## 2. File Format

RobotIR programs are written in **YAML** (`.robotir.yaml`).

### 2.1 Top-Level Structure

```yaml
robotir_version: "0.1"       # required — spec version string

metadata:                     # optional
  name: "My Program"
  author: "Alice"
  description: "..."
  version: "1.0.0"
  tags: [assembly, demo]

entry_point: main_skill       # optional — defaults to single skill or entry: true

skills:                       # required — list of Skill objects
  - name: skill_name
    ...
```

### 2.2 Supported Version Strings

| Version | Status |
|---------|--------|
| `"0.1"` | Current |

---

## 3. Type System

Every parameter and assignable variable has an explicit type.

| Type Name    | Description                                    | Example Value                        |
|--------------|------------------------------------------------|--------------------------------------|
| `Pose`       | 6-DOF Cartesian pose `[x, y, z, rx, ry, rz]`  | `[0.4, -0.2, 0.3, 3.14, 0.0, 0.0]`  |
| `JointAngles`| N-element joint-space vector (radians)         | `[0.0, -1.57, 1.57, -1.57, -1.57, 0]`|
| `Frame`      | Named coordinate frame (reference + pose)      | `"tool_frame"`                       |
| `Vector3`    | 3D Euclidean vector `[x, y, z]` (metres)       | `[0.0, 0.0, 0.1]`                    |
| `Quaternion` | Unit quaternion `[qx, qy, qz, qw]`            | `[0.0, 0.0, 0.0, 1.0]`              |
| `Float`      | IEEE-754 double-precision scalar               | `0.25`                               |
| `Int`        | 64-bit signed integer                          | `3`                                  |
| `Bool`       | Boolean                                        | `true` / `false`                     |
| `String`     | UTF-8 string                                   | `"hello"`                            |

### 3.1 Pose Representation

A `Pose` may be written as:

```yaml
# Compact 6-element list [x, y, z, rx, ry, rz]
target: [0.4, -0.2, 0.35, 3.14159, 0.0, 0.0]

# Dict form (position + orientation separately)
target:
  pos: [0.4, -0.2, 0.35]
  orient: [3.14159, 0.0, 0.0]

# Variable reference (string)
target: pick_pose
```

Rotation is represented as a **rotation vector** (axis × angle), matching
the convention used by Universal Robots URScript and ROS.

---

## 4. Skill Definition

```yaml
skills:
  - name: skill_name            # required — unique identifier
    entry: false                # optional — marks the program entry point
    parameters:                 # optional — list of typed parameters
      - name: param_name
        type: TypeName          # required — see §3
        default: value          # optional — omitting means required
        description: "..."      # optional
    metadata:                   # optional — arbitrary string key-value pairs
      description: "..."
    body:                       # required — list of instruction nodes
      - type: NodeType
        ...
```

---

## 5. Instruction Set

### 5.1 Motion Instructions

#### MoveJ — Joint-Interpolated Motion

Moves all joints simultaneously to reach the target configuration.
The TCP path is not constrained (fastest motion type).

```yaml
- type: MoveJ
  target: [0.0, -1.57, 1.57, -1.57, -1.57, 0.0]  # JointAngles or variable
  speed: 0.5          # fraction of max joint speed [0, 1], default 0.25
  acceleration: 0.5   # fraction of max joint acceleration [0, 1], default 0.5
  blend_radius: 0.02  # zone radius in metres (0 = fine point), default 0.0
```

#### MoveL — Linear Cartesian Motion

Moves the TCP in a straight line in Cartesian space.

```yaml
- type: MoveL
  target: [0.4, -0.2, 0.35, 3.14159, 0.0, 0.0]  # Pose or variable
  speed: 0.25
  acceleration: 0.5
  blend_radius: 0.0
  frame: "world"      # optional coordinate frame override
```

#### MoveC — Circular Arc Motion

Moves the TCP through a via-point in a circular arc to the target.

```yaml
- type: MoveC
  target: [0.5, 0.0, 0.3, 0.0, 0.0, 0.0]     # arc endpoint
  via: [0.3, 0.2, 0.3, 0.0, 0.0, 0.0]         # required arc via-point
  speed: 0.2
  acceleration: 0.4
```

**Constraints:**
- `speed` ∈ [0, 1]
- `acceleration` ∈ [0, 1]
- `blend_radius` ≥ 0
- MoveC requires `via`

### 5.2 I/O Instructions

#### SetDO — Set Digital Output

```yaml
- type: SetDO
  channel: 0       # integer index or named string
  value: true      # boolean
```

#### SetAO — Set Analog Output

```yaml
- type: SetAO
  channel: 0
  value: 0.75      # float [0.0, 1.0]
```

#### WaitDI — Wait for Digital Input

Blocks until the specified digital input reaches the target value.

```yaml
- type: WaitDI
  channel: 1
  value: true
  timeout: 5.0     # optional — seconds; if omitted, waits indefinitely
```

#### ReadDI — Read Digital Input into Variable

```yaml
- type: ReadDI
  channel: 2
  variable: sensor_state
```

### 5.3 Wait Instructions

#### WaitTime — Sleep for a Fixed Duration

```yaml
- type: WaitTime
  duration: 0.5    # seconds (float)
```

#### WaitCondition — Wait Until Expression is True

```yaml
- type: WaitCondition
  condition: "force_torque_sensor > 10.0"
  timeout: 3.0     # optional
```

### 5.4 Skill Call

Invokes another skill defined in the same program.

```yaml
- type: Call
  skill: open_gripper
  args:                    # optional named arguments
    speed: 0.8
  result_var: result       # optional — capture return value
```

### 5.5 Conditional — If

```yaml
- type: If
  condition: "get_digital_in(1) == True"
  then:
    - type: Comment
      text: Grasp confirmed
  else:              # optional
    - type: Comment
      text: Grasp failed
```

### 5.6 Loop

#### Fixed-count loop

```yaml
- type: Loop
  count: 5
  body:
    - type: WaitTime
      duration: 0.1
```

#### Condition-controlled loop

```yaml
- type: Loop
  condition: "running == True"
  body:
    - type: Comment
      text: "keep going"
```

### 5.7 Variable Assignment

```yaml
- type: Assign
  variable: pre_pick
  value: [0.4, -0.2, 0.35, 3.14, 0.0, 0.0]
  type_hint: Pose          # optional — used by the validator
```

### 5.8 Comment

A source annotation. No code is generated (backends may emit it as a comment
for traceability).

```yaml
- type: Comment
  text: "Approach the bin from above"
```

---

## 6. Capability Model

### 6.1 Robot Profile

A `RobotProfile` (`.yaml`) describes what a physical robot supports:

```yaml
robot_id: ur5e
manufacturer: Universal Robots
model: UR5e
dof: 6
supported_motion_types: [MoveJ, MoveL, MoveC]
max_tcp_speed: 1.0           # m/s
max_tcp_acceleration: 1.3    # m/s²
max_payload_kg: 5.0
has_force_control: true
io_channels:
  - index: 0
    name: digital_out_0
    type: digital_out
  ...
```

### 6.2 Capability Checking

Before compilation, the `CapabilityChecker` verifies that:
- All motion types in the program are in `supported_motion_types`
- All I/O channels exist in the profile's `io_channels` list
- Speed fractions do not exceed 1.0

Incompatibilities are reported as structured findings — all at once, not as
exceptions — so the developer can see every issue before fixing.

---

## 7. Compilation Pipeline

```
.robotir.yaml
    │
    ▼
┌─────────┐
│  Parser  │  YAML → IR AST (Program)
└─────────┘
    │
    ▼
┌───────────┐
│ Validator │  Semantic checks → ValidationResult
└───────────┘
    │
    ▼
┌──────────────────┐
│ CapabilityChecker│  Profile compatibility → CapabilityResult
└──────────────────┘
    │
    ▼
┌──────────────────────┐
│ OptimizationPipeline │  Transformation passes → Program
└──────────────────────┘
    │
    ▼
┌─────────┐
│ Backend │  IR → robot-specific source code
└─────────┘
    │
    ▼
.script / .mod / .src / ...
```

---

## 8. Error Model

### 8.1 Parse Errors

`ParseError` is raised immediately on any structural problem with the YAML.
It carries a `ParseErrorCode` enum value and source location.

### 8.2 Validation Findings

`ValidationError` objects are collected (not raised). Each carries:
- `severity`: `ERROR` or `WARNING`
- `code`: short string identifier
- `skill`: where the problem was found
- `node`: the offending IR node

A `ValidationResult.is_valid` is `False` if any `ERROR`-severity finding exists.

### 8.3 Capability Incompatibilities

`Incompatibility` objects are collected similarly, with `IncompatibilityKind`.

---

## 9. Extension Points

### 9.1 Adding a New Node Type

1. Add the node class (frozen dataclass extending `IRNode`) in `ir/nodes.py`.
2. Add a parser case in `YAMLParser._parse_node`.
3. Add validation rules in `validator/rules.py`.
4. Add emission logic to each backend's emitter.

### 9.2 Adding a New Backend

See `docs/backend_guide.md`.

### 9.3 Adding an Optimization Pass

Implement the `OptimizationPass` protocol in a new file under
`optimizer/passes/` and register it in `OptimizationPipeline.default()`.

---

## 10. Relation to Other Work

| System | Relationship |
|--------|--------------|
| LLVM IR | Inspiration for the IR-plus-backend architecture |
| MLIR | Future target: RobotIR dialects in MLIR |
| ROS 2 | RobotIR can target ROS 2 action servers as a backend |
| URScript | Primary v0.1 backend target |
| RAPID (ABB) | Planned v0.2 backend |
| KRL (KUKA) | Planned v0.2 backend |
| OpenRobotics URDF | Orthogonal — describes geometry, not behaviour |

---

## 11. Versioning and Stability

- The `robotir_version` field in source files must match a supported version.
- Breaking changes to the IR increment the minor version (0.x).
- Additive changes (new node types, new optional fields) are backward-compatible
  within the same minor version.
- The parser rejects programs targeting unsupported versions.

---

*End of RobotIR Specification v0.1*
