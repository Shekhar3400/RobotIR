# RobotIR v5 Release Notes

## Version 5.1 — Professional Visualization Release

**Release Date:** 2024  
**Status:** Release Candidate

---

## What's New in v5.1

### Articulated Robot Models
- **UR5e (Universal Robots)** — correct 6-DOF geometry, blue metallic finish
- **IRB 2600 (ABB)** — orange industrial styling, 6-DOF
- **Franka Panda** — white/dark academic robot, 7-DOF
- All models use proper DH-style link geometry
- Specular highlights and shading simulate metallic materials
- Gripper animation tied to `SetDO` channel 0

### Industrial Scene
- Grid floor with major/minor lines
- Workbench at scene right
- Wooden pallet with slats
- Conveyor belt with belt markings
- Coloured pick target boxes
- 3D coordinate axis arrows (X/Y/Z)
- 3D shaded box rendering with face shading

### Camera System
Six camera modes with keyboard shortcuts:
| Key | Mode | Description |
|-----|------|-------------|
| 1 | Orbit | Mouse-controlled (default) |
| 2 | Top | Bird's eye view |
| 3 | Front | Front elevation |
| 4 | Side | Side elevation |
| 5 | Follow TCP | Camera tracks end-effector |
| 6 | Follow Robot | Orbit around robot base |

### Multi-Robot Demo
Switch robots with radio buttons in the panel — same RobotIR program compiles
and animates on UR5e, IRB2600, or Panda without source changes.

### Trajectory Visualization
- **Green** — executed path
- **Bright cyan** — most recent segment
- TCP glow rings pulse at the current position
- Target diamond marker at motion targets

### Execution Timeline
- Progress bar showing steps completed / total
- Tick marks at 10% intervals
- Live step counter

### Information Panel
- Robot model selector
- Camera mode buttons
- Live status, skill, instruction, step counter
- TCP XYZ position (metres)
- All 6 joint angles (degrees)
- Digital output state with color indicators
- Gripper state (OPEN/CLOSED)
- Variable bindings
- Keyboard shortcut reference

### Performance
- 60 FPS target via tkinter `after()` scheduling
- Lightweight — no external rendering dependencies
- Smooth trajectory accumulation (capped at 500 points)

---

## CLI Usage

```bash
# Open 3D viewer (auto-starts execution)
py -m robotir.cli.main run examples/pick_and_place.robotir.yaml

# Headless execution with log
py -m robotir.cli.main run examples/pick_and_place.robotir.yaml \
    --no-viewer --log run_log.json

# Different speed
py -m robotir.cli.main run examples/welding_seam.robotir.yaml \
    --speed 2.0

# Different profile
py -m robotir.cli.main run examples/pick_and_place.robotir.yaml \
    --profile irb2600
```

## Keyboard Controls

| Key | Action |
|-----|--------|
| `SPACE` | Play / Pause |
| `.` | Step one instruction |
| `R` | Restart |
| `S` | Screenshot |
| `+` | Speed up |
| `-` | Speed down |
| `1-6` | Camera mode |
| `ESC` | Exit |
| Left mouse drag | Orbit camera |
| Right mouse drag | Pan camera |
| Scroll wheel | Zoom |

---

## Architecture

```
RobotIR Source (.robotir.yaml)
    |
    v  Compiler Pipeline (v1-v4)
    |  Parser → Validator → Analyzer → Safety → Optimizer → Backend
    |
    v  Runtime (v5)
    |  Interpreter → Scheduler → Executor → RobotState
    |
    v  3D Visualizer (v5.1)
       Camera → Scene → RobotModel → Trajectory → HUD → Panel
```

---

## Test Coverage

| Component | Tests |
|-----------|-------|
| Robot models + FK | 26 |
| Camera modes | 8 |
| Runtime clock | 10 |
| Robot state | 16 |
| Executor | 23 |
| Scheduler | 20 |
| Interpreter | 24 |
| Animation controller | 14 |
| Visualizer scene | 12 |
| **Total v5** | **153** |
| **Total project** | **627** |

---

## Remaining Limitations

- No physics — robot does not detect collisions
- FK is simplified (not full DH parameters) — visual only, not kinematically exact
- No mesh file loading — robots are drawn geometrically
- No inverse kinematics
- Screenshot saves as PostScript (`.ps`), not PNG
- tkinter Canvas does not support anti-aliasing

---

## What's Coming in v6

- Full DH-parameter kinematics for precise FK
- KUKA KRL backend
- FANUC TP backend
- ROS 2 action server backend
- Web-based viewer (browser-accessible)
- PNG/GIF screenshot/recording
