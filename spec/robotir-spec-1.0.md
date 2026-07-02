# RobotIR Language Specification 1.0

**Status:** Release Candidate  
**Authors:** RobotIR Contributors  
**License:** Apache-2.0  
**Supersedes:** RobotIR Specification v0.1

---

## 1. Introduction

RobotIR is an **Intermediate Representation (IR) for robotic skills**.
It plays the same role that LLVM IR plays in the general compiler ecosystem,
but targets the domain of industrial and collaborative robotics.

A RobotIR program describes *what* a robot should do in a hardware-agnostic
language. *Backends* translate the program into robot-specific languages
(URScript, ABB RAPID, KUKA KRL, ROS 2 actions, etc.).

### 1.1 Goals

- **Hardware independence** — write once, compile anywhere
- **Safety** — compile-time detection of physical safety violations
- **Correctness** — static analysis before code generation
- **Extensibility** — new backends require no changes to the frontend

### 1.2 Non-Goals

- RobotIR does not abstract real-time torque/force controllers
- RobotIR does not model robot kinematics
- RobotIR does not provide a runtime environment

---

## 2. EBNF Grammar

```ebnf
program         ::= "robotir_version" ":" version_string
                    [ metadata_block ]
                    [ "entry_point" ":" identifier ]
                    "skills" ":" skill_list

version_string  ::= '"' digit+ "." digit+ '"'
digit           ::= "0".."9"

metadata_block  ::= "metadata" ":" metadata_fields
metadata_fields ::= ( "name" | "author" | "description"
                    | "version" | "tags" ) ":" scalar

skill_list      ::= "-" skill_def ( "-" skill_def )*

skill_def       ::= "name" ":" identifier
                    [ "entry" ":" boolean ]
                    [ "parameters" ":" parameter_list ]
                    [ "metadata" ":" metadata_fields ]
                    "body" ":" node_list

parameter_list  ::= "-" parameter_def ( "-" parameter_def )*
parameter_def   ::= "name" ":" identifier
                    "type" ":" type_name
                    [ "default" ":" scalar ]
                    [ "description" ":" string ]

node_list       ::= "-" node_def ( "-" node_def )*

node_def        ::= motion_node
                  | io_node
                  | wait_node
                  | call_node
                  | if_node
                  | loop_node
                  | assign_node
                  | comment_node

(* Motion *)
motion_node     ::= ( "MoveJ" | "MoveL" | "MoveC" )
                    "target" ":" ( pose_literal | identifier )
                    [ "speed" ":" float ]
                    [ "acceleration" ":" float ]
                    [ "blend_radius" ":" float ]
                    [ "via" ":" pose_literal ]
                    [ "frame" ":" identifier ]

pose_literal    ::= "[" float "," float "," float ","
                        float "," float "," float "]"
                  | pose_dict

pose_dict       ::= "pos" ":" vector3 "orient" ":" vector3
vector3         ::= "[" float "," float "," float "]"

(* I/O *)
io_node         ::= ( "SetDO" | "SetAO" | "WaitDI" | "ReadDI" )
                    "channel" ":" ( integer | identifier )
                    [ "value" ":" ( boolean | float ) ]
                    [ "variable" ":" identifier ]
                    [ "timeout" ":" float ]

(* Wait *)
wait_node       ::= ( "WaitTime" | "WaitCondition" )
                    [ "duration" ":" float ]
                    [ "condition" ":" expression ]
                    [ "timeout" ":" float ]

(* Skill call *)
call_node       ::= "Call"
                    "skill" ":" identifier
                    [ "args" ":" argument_map ]
                    [ "result_var" ":" identifier ]

argument_map    ::= identifier ":" ( scalar | pose_literal | identifier )

(* Conditionals and loops *)
if_node         ::= "If"
                    "condition" ":" expression
                    "then" ":" node_list
                    [ "else" ":" node_list ]

loop_node       ::= "Loop"
                    ( "count" ":" integer | "condition" ":" expression )
                    "body" ":" node_list

(* Variable assignment *)
assign_node     ::= "Assign"
                    "variable" ":" identifier
                    "value" ":" scalar
                    [ "type_hint" ":" type_name ]

(* Annotation *)
comment_node    ::= "Comment"
                    "text" ":" string

(* Terminals *)
identifier      ::= letter ( letter | digit | "_" )*
type_name       ::= "Pose" | "JointAngles" | "Frame" | "Vector3"
                  | "Quaternion" | "Float" | "Int" | "Bool" | "String"
expression      ::= string   (* passed through to backend verbatim *)
float           ::= [ "-" ] digit+ [ "." digit+ ]
integer         ::= [ "-" ] digit+
boolean         ::= "true" | "false"
scalar          ::= float | integer | boolean | string | pose_literal
string          ::= '"' char* '"'
letter          ::= "a".."z" | "A".."Z" | "_"
```

---

## 3. Type System

| Type | Kind | Description | Example |
|------|------|-------------|---------|
| `Pose` | Spatial | 6-DOF pose `[x,y,z,rx,ry,rz]` (m, rad) | `[0.4,-0.2,0.3,3.14,0,0]` |
| `JointAngles` | Spatial | N-element joint vector (rad) | `[0,-1.57,1.57,-1.57,-1.57,0]` |
| `Frame` | Spatial | Named coordinate frame | `"tool_frame"` |
| `Vector3` | Spatial | 3D vector (m) | `[0,0,0.1]` |
| `Quaternion` | Spatial | Unit quaternion `[qx,qy,qz,qw]` | `[0,0,0,1]` |
| `Float` | Scalar | IEEE-754 double | `0.25` |
| `Int` | Scalar | 64-bit signed | `3` |
| `Bool` | Scalar | Boolean | `true` |
| `String` | Scalar | UTF-8 text | `"hello"` |

### 3.1 Type Rules

- Parameters with a declared type are validated at compile time
- `Assign` nodes with a `type_hint` are type-checked
- Motion targets must resolve to `Pose` (MoveL/MoveC) or `JointAngles` (MoveJ)
- Speed and acceleration must be `Float` in `[0.0, 1.0]`

---

## 4. Instruction Specification

### 4.1 Motion Instructions

#### MoveJ
Joint-interpolated motion. Path is unconstrained; fastest motion type.
- `target`: `JointAngles` — required
- `speed`: `Float` ∈ [0,1] — default 0.25
- `acceleration`: `Float` ∈ [0,1] — default 0.5
- `blend_radius`: `Float` ≥ 0 — default 0.0

#### MoveL
Linear Cartesian motion. TCP follows a straight line.
- `target`: `Pose` — required
- `speed`, `acceleration`, `blend_radius` — same as MoveJ
- `frame`: optional coordinate frame override

#### MoveC
Circular arc motion through a via-point.
- `target`: `Pose` — arc endpoint, required
- `via`: `Pose` — arc via-point, **required**
- `speed`, `acceleration`, `blend_radius` — same as MoveJ

### 4.2 I/O Instructions

| Instruction | Required Fields | Optional |
|-------------|----------------|---------|
| `SetDO` | `channel`, `value` (bool) | — |
| `SetAO` | `channel`, `value` (float 0–1) | — |
| `WaitDI` | `channel`, `value` (bool) | `timeout` |
| `ReadDI` | `channel` | `variable` |

### 4.3 Wait Instructions

| Instruction | Required | Optional |
|-------------|---------|---------|
| `WaitTime` | `duration` (seconds) | — |
| `WaitCondition` | `condition` (expression) | `timeout` |

### 4.4 Control Flow

**If**: `condition` (expression), `then` (body), `else` (body, optional)  
**Loop**: `count` (int) XOR `condition` (expression), `body` (required)

### 4.5 Assignment

`variable` (identifier), `value` (scalar or pose_literal), `type_hint` (optional)

### 4.6 Call

`skill` (identifier, must exist in program), `args` (map, optional), `result_var` (optional)

---

## 5. Capability Model

### 5.1 Robot Profile

A robot profile YAML declares physical capabilities:

```yaml
robot_id: ur5e
supported_motion_types: [MoveJ, MoveL, MoveC]
max_tcp_speed: 1.0        # m/s
max_tcp_acceleration: 1.3 # m/s²
max_payload_kg: 5.0
has_force_control: true
io_channels:
  - index: 0
    type: digital_out
```

### 5.2 Capability Checking Rules

1. Every `MotionType` in the program must appear in `supported_motion_types`
2. Integer I/O channels must exist in `io_channels`
3. Speed fractions must satisfy `0 ≤ speed ≤ 1`

### 5.3 Capability Inference

The compiler infers required capabilities automatically:

| IR Pattern | Inferred Capability |
|-----------|-------------------|
| MoveJ | JOINT_MOTION |
| MoveL | LINEAR_MOTION, CARTESIAN_MOTION |
| MoveC | CIRCULAR_MOTION, CARTESIAN_MOTION |
| SetDO(ch=0) | GRIPPER |
| WaitCondition(force...) | FORCE_CONTROL |

---

## 6. Backend Contract

Every backend must implement:

```python
class Backend(ABC):
    @property
    def name(self) -> str: ...
    @property
    def metadata(self) -> BackendMetadata: ...
    @property
    def supported_robots(self) -> frozenset[str]: ...
    def compile_with_context(self, program, profile, context) -> CompilationResult: ...
```

Backend guarantees:
- Deterministic output for identical inputs (modulo timestamp)
- All IR node types must be handled (unknown types → warning, not crash)
- Generated code must be syntactically valid for the target language

---

## 7. Optimization Rules

| Pass | Trigger | Action |
|------|---------|--------|
| Dead Skill Elimination | Skill unreachable from entry | Remove skill |
| Constant Folding | AssignNode value is string-encoded constant | Replace with typed value |
| Dead Motion Elimination | Consecutive identical MotionNodes | Remove duplicate |
| Duplicate Wait Removal | Consecutive identical WaitTime nodes | Remove duplicate |
| Motion Merge | Consecutive MoveL with same speed+blend | Tag as path group |
| Comment Removal (release) | CommentNode | Remove |

---

## 8. Safety Rules

| Code | Severity | Condition |
|------|---------|-----------|
| RIR3001 | ERROR | `skill.metadata.payload_kg > profile.max_payload_kg` |
| RIR3002 | ERROR | `motion.speed > 1.0` |
| RIR3003 | WARNING | `motion.acceleration > 0.8` |
| RIR3008 | ERROR | MoveL immediately follows SetDO(ch=0, val=False) |
| RIR3006 | WARNING | SetDO on channel ≥ 8 |

---

## 9. Diagnostic Specification

Every diagnostic carries:

| Field | Type | Description |
|-------|------|-------------|
| `code` | DiagnosticCode | Structured code e.g. `RIR3001` |
| `severity` | ERROR/WARNING/INFO/HINT | Severity level |
| `message` | str | Human-readable primary message |
| `snippet` | SourceSnippet | File, line, skill, source text |
| `suggestion` | str | How to fix it |
| `notes` | list[str] | Additional context |

Error codes stop compilation. Warnings do not.

---

## 10. Static Analysis Rules

| Code | Name | Severity |
|------|------|---------|
| RIR4001 | Undefined Variable | ERROR |
| RIR4002 | Duplicate Variable | WARNING |
| RIR4003 | Unused Variable | WARNING |
| RIR4004 | Dead Skill | WARNING |
| RIR4005 | Unreachable Code | WARNING |
| RIR4006 | Infinite Recursion | ERROR |
| RIR4007 | Circular Dependency | ERROR |
| RIR4008 | Missing Required Parameter | ERROR |

---

## 11. Versioning Policy

- `robotir_version` in source must match a supported spec version
- Minor version increments (0.1, 0.2, …) are backward-compatible
- Major version increments (1.0, 2.0) may introduce breaking changes
- Backends declare which spec versions they support via `BackendMetadata`

---

*End of RobotIR Specification 1.0*
