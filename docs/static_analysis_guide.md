# RobotIR Static Analysis Guide — Version 3

## Overview

The RobotIR Static Analyzer detects semantic errors before code generation.
It operates on the IR AST and catches issues that the validator cannot:
undefined variables, dead skills, infinite recursion, circular dependencies, etc.

## Running the Analyzer

```python
from robotir.analysis.analyzer import StaticAnalyzer
from robotir.parser.yaml_parser import YAMLParser

program = YAMLParser().parse_file("skill.robotir.yaml")
result = StaticAnalyzer().analyze(program)

if not result.is_clean:
    print(result)   # prints all diagnostics
    sys.exit(1)
```

Or via the full compiler:

```python
from robotir.compiler import Compiler, CompilerOptions
result = Compiler().compile_file("skill.robotir.yaml",
    CompilerOptions(profile=profile, analyze=True))
print(result.analysis)
```

## Built-in Rules

### RIR4001 — Undefined Variable

**Triggered when:** A MotionNode references a string variable that is neither a
declared parameter nor the target of any AssignNode in the skill.

```yaml
# Bad — 'ghost_pose' is never defined
- type: MoveL
  target: ghost_pose

# Good — defined by Assign
- type: Assign
  variable: pick_pose
  value: [0.4, -0.2, 0.35, 3.14, 0.0, 0.0]
- type: MoveL
  target: pick_pose
```

### RIR4002 — Duplicate Variable (WARNING)

**Triggered when:** The same variable name is assigned more than once in a skill.

### RIR4003 — Unused Variable (WARNING)

**Triggered when:** A variable is assigned but never used as a motion target or
referenced in any expression.

### RIR4004 — Dead Skill (WARNING)

**Triggered when:** A skill is defined but never called from any other skill
and is not the entry point.

```yaml
# 'helper' is dead if nothing calls it and it's not entry_point
skills:
  - name: helper    # WARNING RIR4004
    body: ...
  - name: main
    entry: true
    body:
      - type: MoveJ
        target: [...]
```

### RIR4005 — Unreachable Code (WARNING)

**Triggered when:** Instructions appear after an unconditional infinite loop
(`Loop condition: "TRUE"`), making them unreachable.

### RIR4006 — Infinite Recursion (ERROR)

**Triggered when:** A skill calls itself unconditionally at the top level of its body.

```yaml
# Bad — infinite recursion
- name: bad_skill
  body:
    - type: Call
      skill: bad_skill   # ERROR RIR4006
```

### RIR4007 — Circular Dependency (ERROR)

**Triggered when:** A cycle exists in the skill call graph: A → B → A.

```yaml
# Bad — A calls B, B calls A
- name: skill_a
  body:
    - type: Call
      skill: skill_b   # ERROR RIR4007: skill_a -> skill_b -> skill_a

- name: skill_b
  body:
    - type: Call
      skill: skill_a
```

### RIR4008 — Missing Required Parameter (ERROR)

**Triggered when:** A SkillCallNode does not provide a value for a parameter
that has no default value.

```yaml
- name: pick
  parameters:
    - name: pose
      type: Pose        # required — no default

# Bad — calling without 'pose'
- type: Call
  skill: pick           # ERROR RIR4008: missing 'pose'

# Good
- type: Call
  skill: pick
  args:
    pose: pick_pose
```

## Adding a Custom Rule

Implement the `AnalysisRule` protocol and pass it to `StaticAnalyzer`:

```python
from robotir.analysis.analyzer import StaticAnalyzer, DEFAULT_ANALYSIS_RULES
from robotir.diagnostics.engine import DiagnosticCode, DiagnosticEngine
from robotir.ir.program import Program

class MyRule:
    name = "my-custom-rule"

    def check(self, program: Program, engine: DiagnosticEngine) -> None:
        for skill in program.skills.values():
            if len(skill.body) > 50:
                engine.warning(
                    DiagnosticCode.ANALYSIS_DEAD_SKILL,  # reuse nearest code
                    f"Skill '{skill.name}' has {len(skill.body)} nodes — consider splitting",
                )

# Use alongside default rules
rules = DEFAULT_ANALYSIS_RULES + [MyRule()]
analyzer = StaticAnalyzer(rules=rules)
```
