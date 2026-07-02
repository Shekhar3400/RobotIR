# RobotIR Safety Verification Guide — Version 3

## Overview

The Safety Verifier checks that a RobotIR program is physically safe to execute
on the target robot, using the robot's capability profile as the reference.

Safety errors (`RIR3xxx`) **stop compilation**.
Safety warnings allow compilation to proceed but notify the developer.

## Usage

```python
from robotir.safety.verifier import SafetyVerifier
from robotir.capability.profile import RobotProfile

profile = RobotProfile.from_yaml_file("profiles/ur5e.yaml")
result = SafetyVerifier().verify(program, profile)
if not result.is_safe:
    print(result)
    sys.exit(1)
```

## Built-in Safety Rules

### RIR3001 — Payload Exceeded (ERROR)

Triggered when a skill's `payload_kg` metadata exceeds `profile.max_payload_kg`.

```yaml
# In your skill metadata:
- name: heavy_pick
  metadata:
    payload_kg: "8.0"   # UR5e max is 5.0 → ERROR RIR3001
```

**Fix:** Reduce payload or switch to a higher-capacity robot.

### RIR3002 — Speed Exceeded (ERROR)

Triggered when a motion node's `speed` fraction > 1.0.
(This is also caught at IR construction time by `MotionNode.__post_init__`.)

### RIR3003 — High Acceleration (WARNING)

Triggered when a motion node's `acceleration` > 0.8 (80% of maximum).
High accelerations increase mechanical stress and are unsafe near humans.

**Fix:** Reduce acceleration to ≤ 0.8 for collaborative robot cells.

### RIR3008 — MoveL After Gripper Release (ERROR)

Triggered when a `SetDO(ch=0, val=False)` (gripper open) is immediately
followed by a `MoveL`. The object is no longer secured — linear motion
could cause it to fall or fly.

```yaml
# Bad
- type: SetDO
  channel: 0
  value: false      # release gripper
- type: MoveL       # ERROR RIR3008 — object not secured
  target: pre_place

# Good
- type: SetDO
  channel: 0
  value: false
- type: WaitTime    # let gripper fully open
  duration: 0.3
- type: MoveJ       # use joint motion for safer retract
  target: home
```

### RIR3006 — Unsafe Digital Output (WARNING)

Triggered when a `SetDO` writes to channel ≥ 8.
High-index digital outputs may be mapped to safety-rated functions on
some controller configurations.

---

## Annotating Safety-Reviewed Skills

If a skill has been reviewed and the warning is intentional, annotate it:

```yaml
- name: emergency_stop_handler
  metadata:
    safety_reviewed: "true"   # suppresses RIR3006 in a future version
  body:
    - type: SetDO
      channel: 10
      value: true
```

---

## Adding a Custom Safety Rule

```python
from robotir.safety.verifier import SafetyVerifier, DEFAULT_SAFETY_RULES
from robotir.diagnostics.engine import DiagnosticCode, DiagnosticEngine
from robotir.capability.profile import RobotProfile
from robotir.ir.program import Program

class MinSpeedRule:
    name = "minimum-speed"
    def check(self, program: Program, profile: RobotProfile, engine: DiagnosticEngine) -> None:
        from robotir.ir.nodes import MotionNode
        for skill in program.skills.values():
            for node in skill.body:
                if isinstance(node, MotionNode) and node.speed < 0.02:
                    engine.warning(
                        DiagnosticCode.SAFETY_SPEED_EXCEEDED,
                        f"Very low speed ({node.speed}) may cause stalling",
                        suggestion="Set speed >= 0.02",
                    )

verifier = SafetyVerifier(rules=DEFAULT_SAFETY_RULES + [MinSpeedRule()])
```
