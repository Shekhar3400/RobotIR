# RobotIR Examples

| File | Description |
|------|-------------|
| `pick_and_place.robotir.yaml` | Multi-skill pick-and-place with gripper I/O |
| `welding_seam.robotir.yaml` | Welding seam skill with torch I/O and continuous path |

## Running the examples

```bash
# Compile pick-and-place to URScript
robotir compile -i examples/pick_and_place.robotir.yaml -b urscript -p ur5e

# Validate only
robotir validate -i examples/welding_seam.robotir.yaml

# Check capabilities
robotir check-capabilities -i examples/pick_and_place.robotir.yaml --profile ur5e
```
