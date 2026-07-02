# Adding a New RobotIR Backend

This guide walks through implementing a new backend — using a hypothetical
KUKA KRL backend as the running example.

---

## 1. Create the backend module

```
src/robotir/backend/
└── krl/
    ├── __init__.py
    ├── backend.py     ← KRLBackend class
    ├── emitter.py     ← KRLEmitter class
    └── intrinsics.py  ← KRL-specific constants and helpers
```

---

## 2. Implement `intrinsics.py`

Put KRL-specific knowledge here: function names, speed/accel units,
identifier sanitisation.

```python
from robotir.ir.nodes import MotionType

MOTION_FUNC: dict[MotionType, str] = {
    MotionType.MOVE_J: "PTP",
    MotionType.MOVE_L: "LIN",
    MotionType.MOVE_C: "CIRC",
}

def pose_to_krl(pose: object) -> str:
    if isinstance(pose, str):
        return pose
    if isinstance(pose, list) and len(pose) == 6:
        x, y, z, rx, ry, rz = pose
        # KRL uses millimetres for position
        return (
            f"{{X {x*1000:.3f}, Y {y*1000:.3f}, Z {z*1000:.3f}, "
            f"A {rx:.3f}, B {ry:.3f}, C {rz:.3f}}}"
        )
    raise ValueError(f"Cannot convert to KRL pose: {pose!r}")
```

---

## 3. Implement `emitter.py`

`KRLEmitter` visits a `Skill` and emits KRL source.

```python
from io import StringIO
from robotir.ir.nodes import MotionNode, MotionType, IRNode
from robotir.ir.program import Skill
from robotir.capability.profile import RobotProfile
from robotir.backend.krl.intrinsics import MOTION_FUNC, pose_to_krl

class KRLEmitter:
    def __init__(self, profile: RobotProfile) -> None:
        self._buf = StringIO()
        self._profile = profile
        self._warnings: list[str] = []

    def emit_skill(self, skill: Skill) -> str:
        self._line(f"DEF {skill.name}()")
        for node in skill.body:
            self._emit_node(node, skill.name)
        self._line("END")
        return self._buf.getvalue()

    def _emit_node(self, node: IRNode, skill_name: str) -> None:
        if isinstance(node, MotionNode):
            func = MOTION_FUNC[node.motion_type]
            target = pose_to_krl(node.target)
            self._line(f"{func} {target}")
        # ... handle other node types

    def _line(self, text: str) -> None:
        self._buf.write(text + "\n")
```

---

## 4. Implement `backend.py`

```python
from robotir.backend.base import Backend, CompilationResult
from robotir.backend.registry import BackendRegistry
from robotir.backend.krl.emitter import KRLEmitter
from robotir.capability.profile import RobotProfile
from robotir.ir.program import Program

class KRLBackend(Backend):
    @property
    def name(self) -> str:
        return "krl"

    @property
    def description(self) -> str:
        return "KUKA Robot Language (KRL)"

    @property
    def supported_robots(self) -> frozenset[str]:
        return frozenset({"kr10_r1100", "kr16_2", "kr60_3"})

    def compile(self, program: Program, profile: RobotProfile) -> CompilationResult:
        parts: list[str] = []
        warnings: list[str] = []
        for skill in program.skills.values():
            emitter = KRLEmitter(profile=profile)
            parts.append(emitter.emit_skill(skill))
            warnings.extend(emitter._warnings)
        return CompilationResult(
            source_code="\n".join(parts),
            backend_name=self.name,
            robot_id=profile.robot_id,
            warnings=warnings,
        )

# Self-register at import time
BackendRegistry.register_or_replace(KRLBackend())
```

---

## 5. Create `__init__.py`

```python
from robotir.backend.krl.backend import KRLBackend
__all__ = ["KRLBackend"]
```

---

## 6. Register the backend in the CLI

In `src/robotir/cli/main.py`, add the import alongside the UR backend:

```python
import robotir.backend.ur.backend   # noqa: F401
import robotir.backend.krl.backend  # noqa: F401  ← add this line
```

---

## 7. Add a robot profile

Create `src/robotir/capability/profiles/kr10_r1100.yaml`:

```yaml
robot_id: kr10_r1100
manufacturer: KUKA
model: KR10 R1100
dof: 6
supported_motion_types: [MoveJ, MoveL, MoveC]
max_tcp_speed: 2.1
max_tcp_acceleration: 4.0
max_payload_kg: 10.0
has_force_control: false
io_channels:
  - index: 0
    name: digital_out_0
    type: digital_out
```

---

## 8. Write tests

Create `tests/test_backend_krl.py` following the pattern in
`tests/test_backend_ur.py`:

- Test that `KRLBackend` is registered
- Test that each node type emits the expected KRL
- Test a full program compilation
- Test that intrinsic conversions are correct (mm vs m, etc.)

---

## 9. Handle unsupported node types gracefully

Your emitter should never raise for unknown nodes — add a warning instead:

```python
else:
    self._warnings.append(
        f"KRL backend: unsupported node type {type(node).__name__} — skipped"
    )
```

---

## Checklist

- [ ] `intrinsics.py` with unit/format conversions
- [ ] `emitter.py` covering all required node types
- [ ] `backend.py` implementing `Backend` ABC
- [ ] Self-registration at module import
- [ ] Robot profile YAML
- [ ] CLI import added
- [ ] Unit tests
- [ ] Entry in `docs/architecture.md` backend table
