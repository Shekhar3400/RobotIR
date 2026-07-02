# RobotIR Compiler Explorer

## Source (RobotIR YAML)
```yaml
robotir_version: "0.1"

metadata:
  name: "Pick and Place"
  author: "RobotIR Team"
  description: "Pick an object from a bin and place it on a conveyor belt."
  version: "1.0.0"
  tags: [assembly, pick-place, ur5e]

entry_point: pick_and_place

skills:
  # ----------------------------------------------------------------
  # Sub-skill: open gripper
  # ----------------------------------------------------------------
  - name: open_gripper
    body:
      - type: SetDO
        channel: 0
        value: false
      - type: WaitTime
        duration: 0.3

  # ----------------------------------------------------------------
  # Sub-skill: close gripper
  # ----------------------------------------------------------------
  - name: close_gripper
    body:
      - type: SetDO
        channel: 0
        value: true
      - type: WaitTime
        duration: 0.3
      - type: Comment
        text: "Verify grasp by checking gripper DI feedback"
      - type: If
        condition: get_digital_in(1) == False
        then:
          - type: Comment
            text: "Grasp failure — object not detected"
          - type: SetDO
            channel: 1
            value: true
        else: []

  # ----------------------------------------------------------------
  # Main skill: pick_and_place
  # ----------------------------------------------------------------
  - name: pick_and_place
    entry: true
    parameters:
      - name: pick_pose
        type: Pose
        description: "Target pick pose in robot base frame [x, y, z, rx, ry, rz]"
      - name: place_pose
        type: Pose
        description: "Target place pose in robot base frame [x, y, z, rx, ry, rz]"
      - name: approach_height
        type: Float
        default: 0.1
        description: "Vertical approach offset in metres"
      - name: travel_speed
        type: Float
        default: 0.5
        description: "Speed fraction [0, 1] for transit moves"

    body:
      - type: Comment
        text: "=== Pick Phase ==="

      # Open gripper before approaching
      - type: Call
        skill: open_gripper

      # Move to pre-pick approach pose (above bin)
      - type: Assign
        variable: pre_pick
        value: [0.400, -0.200, 0.350, 3.14159, 0.0, 0.0]
        type_hint: Pose

      - type: MoveJ
        target: pre_pick
        speed: 0.5
        acceleration: 0.5
        blend_radius: 0.02

      # Linear descent to pick pose
      - type: MoveL
        target: pick_pose
        speed: 0.15
        acceleration: 0.3
        blend_radius: 0.0

      # Close gripper to grasp
      - type: Call
        skill: close_gripper

      # Retract vertically
      - type: MoveL
        target: pre_pick
        speed: 0.15
        acceleration: 0.3
        blend_radius: 0.02

      - type: Comment
        text: "=== Transit Phase ==="

      # Fast transit to pre-place position
      - type: Assign
        variable: pre_place
        value: [0.200, 0.400, 0.350, 3.14159, 0.0, 0.0]
        type_hint: Pose

      - type: MoveJ
        target: pre_place
        speed: 0.6
        acceleration: 0.5
        blend_radius: 0.02

      - type: Comment
        text: "=== Place Phase ==="

      # Linear descent to place pose
      - type: MoveL
        target: place_pose
        speed: 0.15
        acceleration: 0.3
        blend_radius: 0.0

      # Release object
      - type: Call
        skill: open_gripper

      # Retract from place location
      - type: MoveL
        target: pre_place
        speed: 0.2
        acceleration: 0.3
        blend_radius: 0.0

      - type: Comment
        text: "=== Return to Home ==="

      # Return to home position
      - type: MoveJ
        target: [0.0, -1.5708, 1.5708, -1.5708, -1.5708, 0.0]
        speed: 0.4
        acceleration: 0.4
        blend_radius: 0.0
```

## Parsed IR (AST)
```
Program: Pick and Place
  RobotIR v0.1
  Author: Pick and Place
├── Skill: open_gripper()
│   ├── SetDO(ch=0, val=False)
│   └── WaitTime(0.3)
├── Skill: close_gripper()
│   ├── SetDO(ch=0, val=True)
│   ├── WaitTime(0.3)
│   ├── Comment: Verify grasp by checking gripper DI feed…
│   └── If(get_digital_in(1) == False...)
└── Skill: pick_and_place(pick_pose: POSE, place_pose: POSE, approach_height: FLOAT, travel_speed: FLOAT) [entry]
    ├── Comment: === Pick Phase ===
    ├── Call(open_gripper)
    ├── Assign(pre_pick = ...)
    ├── MoveJ(target=pre_pick, speed=0.5)
    ├── MoveL(target=pick_pose, speed=0.15)
    ├── Call(close_gripper)
    ├── MoveL(target=pre_pick, speed=0.15)
    ├── Comment: === Transit Phase ===
    ├── Assign(pre_place = ...)
    ├── MoveJ(target=pre_place, speed=0.6)
    ├── Comment: === Place Phase ===
    ├── MoveL(target=place_pose, speed=0.15)
    ├── Call(open_gripper)
    ├── MoveL(target=pre_place, speed=0.2)
    ├── Comment: === Return to Home ===
    └── MoveJ(target=literal, speed=0.4)
```

## Diagnostics
```
No issues found.
```

## Optimization
```
Optimization: 0 total change(s)
  dead-skill-elimination: 0 change(s)
  constant-folding: 0 change(s)
  dead-motion-elimination: 0 change(s)
  duplicate-wait-removal: 0 change(s)
  motion-merge: 0 change(s)
  dead-skill-elimination: 0 change(s)
  constant-folding: 0 change(s)
  dead-motion-elimination: 0 change(s)
  duplicate-wait-removal: 0 change(s)
  motion-merge: 0 change(s)
```

## Generated Code
```
# ============================================================
# RobotIR-generated URScript
# Program  : Pick and Place
# Author   : RobotIR Team
# Robot    : ur5e (Universal Robots UR5e)
# RobotIR  : v0.1
# Generated: 2026-07-01T17:16:02Z
# WARNING   : Do not edit manually — regenerate from source.
# ============================================================

def open_gripper():
  # RobotIR skill: open_gripper
  
  set_digital_out(0, False)
  sleep(0.3000)
end


def close_gripper():
  # RobotIR skill: close_gripper
  
  set_digital_out(0, True)
  sleep(0.3000)
  # Verify grasp by checking gripper DI feedback
  if get_digital_in(1) == False:
    # Grasp failure — object not detected
    set_digital_out(1, True)
  end
end


def pick_and_place(pick_pose, place_pose, approach_height, travel_speed):
  # RobotIR skill: pick_and_place
  
  # === Pick Phase ===
  open_gripper()
  pre_pick = p[0.400000, -0.200000, 0.350000, 3.141590, 0.000000, 0.000000]
  movej(pre_pick, a=1.5708, v=1.5708, r=0.0200)
  movel(pick_pose, a=0.3900, v=0.1500)
  close_gripper()
  movel(pre_pick, a=0.3900, v=0.1500, r=0.0200)
  # === Transit Phase ===
  pre_place = p[0.200000, 0.400000, 0.350000, 3.141590, 0.000000, 0.000000]
  movej(pre_place, a=1.5708, v=1.8850, r=0.0200)
  # === Place Phase ===
  movel(place_pose, a=0.3900, v=0.1500)
  open_gripper()
  movel(pre_place, a=0.3900, v=0.2000)
  # === Return to Home ===
  movej([0.000000, -1.570800, 1.570800, -1.570800, -1.570800, 0.000000], a=1.2566, v=1.2566)
end

def main():
  # Entry point — calls the primary skill
  pick_and_place(approach_height=0.1, travel_speed=0.5)
end

main()
```

## Compiler Metrics
Compiler Metrics: Pick and Place
  RobotIR : v0.1
  Skills  : 3
  Nodes   : 24
  Params  : 4
  Max complexity : 2
  Avg complexity : 1.3
  Max nesting    : 1

  Node type distribution:
    AssignNode                   2  (8.3%)
    CommentNode                  6  (25.0%)
    IONode                       3  (12.5%)
    IfNode                       1  (4.2%)
    MotionNode                   7  (29.2%)
    SkillCallNode                3  (12.5%)
    WaitNode                     2  (8.3%)

  Motion type distribution:
    MoveJ                        3
    MoveL                        4

  Per-skill complexity:
    close_gripper: 6 nodes, complexity=2, depth=1
    open_gripper: 2 nodes, complexity=1, depth=0
    pick_and_place: 16 nodes, complexity=1, depth=0

## Call Graph
```mermaid
flowchart LR
  open_gripper[open_gripper]
  close_gripper[close_gripper]
  pick_and_place([pick_and_place])

  pick_and_place --> open_gripper
  pick_and_place --> close_gripper
```

## Compiler Pipeline
```mermaid
flowchart TD
    A([.robotir.yaml]) --> B[Parser]
    B --> C[IR AST]
    C --> D[Validator]
    D --> E[Static Analyzer]
    E --> F[Safety Verifier]
    F --> G[Capability Inference]
    G --> H[Workspace Analysis]
    H --> I[Optimization Pipeline]
    I --> J{Backend Selection}
    J -->|urscript| K([.script])
    J -->|rapid| L([.mod])
    J -->|krl| M([.src])
    style A fill:#4CAF50,color:#fff
    style K fill:#2196F3,color:#fff
    style L fill:#2196F3,color:#fff
    style M fill:#9E9E9E,color:#fff
```