"""
RobotIR Industrial Scene Definitions — v5.2.

Each scene defines:
  - Environment objects (workbench, conveyor, pallet, bins)
  - Simulation objects (boxes to pick, inspect, weld, etc.)
  - Scene name and description
  - Task type for the task engine

Scenes are automatically selected based on the program name / task type.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from robotir.visualizer3d.sim_objects import ObjectType, SimObject


@dataclass
class SceneDef:
    name: str
    description: str
    task_type: str
    objects: list[SimObject] = field(default_factory=list)
    conveyor_speed: float = 0.0


def _cube(obj_id, x, y, z, color="#EF5350", label="", w=0.08, h=0.08):
    return SimObject(obj_id=obj_id, obj_type=ObjectType.CUBE,
                     x=x, y=y, z=z, width=w, depth=w, height=h,
                     color=color, label=label)


def _box(obj_id, x, y, z, color="#42A5F5", w=0.12, d=0.10, h=0.08):
    return SimObject(obj_id=obj_id, obj_type=ObjectType.BOX,
                     x=x, y=y, z=z, width=w, depth=d, height=h, color=color)


def _pallet_obj(obj_id, x, y, z):
    return SimObject(obj_id=obj_id, obj_type=ObjectType.PALLET,
                     x=x, y=y, z=z, width=0.6, depth=0.6, height=0.12,
                     color="#8D6E63", edge_color="#6D4C41")


def _bin_obj(obj_id, x, y, z, color="#37474F"):
    return SimObject(obj_id=obj_id, obj_type=ObjectType.BIN,
                     x=x, y=y, z=z, width=0.2, depth=0.2, height=0.15,
                     color=color)


def _conveyor_box(obj_id, x, y, z):
    return SimObject(obj_id=obj_id, obj_type=ObjectType.CONVEYOR_BOX,
                     x=x, y=y, z=z, width=0.10, depth=0.10, height=0.10,
                     color="#66BB6A")


def _insp(obj_id, x, y, z, color="#FFD54F"):
    return SimObject(obj_id=obj_id, obj_type=ObjectType.INSPECTION_TARGET,
                     x=x, y=y, z=z, width=0.09, depth=0.09, height=0.09,
                     color=color, label="?")


# ── Scene definitions ──────────────────────────────────────────────────────

def pick_and_place_scene() -> SceneDef:
    return SceneDef(
        name="Pick & Place Cell",
        description="Robot picks red cube from bin and places on workbench",
        task_type="pick_place",
        objects=[
            _cube("part_1", -0.70, -0.05, 0.12, "#EF5350", "PART A"),
            _cube("part_2", -0.70, 0.08, 0.12, "#42A5F5", "PART B"),
            _cube("part_3", -0.80, -0.05, 0.12, "#66BB6A", "PART C"),
            _bin_obj("bin_src", -0.75, 0.0, 0.0, "#455A64"),
            _pallet_obj("pallet_dst", 0.15, 0.55, 0.0),
        ],
    )


def sorting_scene() -> SceneDef:
    return SceneDef(
        name="Sorting Cell",
        description="Robot sorts parts into color-coded bins",
        task_type="sorting",
        objects=[
            _cube("sort_1", -0.60, 0.0, 0.12, "#EF5350", "RED"),
            _cube("sort_2", -0.70, 0.0, 0.12, "#42A5F5", "BLUE"),
            _cube("sort_3", -0.65, 0.08, 0.12, "#66BB6A", "GREEN"),
            _bin_obj("bin_a", 0.55, -0.2, 0.0, "#EF5350"),
            _bin_obj("bin_b", 0.55, 0.2, 0.0, "#42A5F5"),
        ],
    )


def palletizing_scene() -> SceneDef:
    return SceneDef(
        name="Palletizing Cell",
        description="Robot stacks boxes onto pallet in layers",
        task_type="palletizing",
        objects=[
            _box("box_1", -0.60, -0.1, 0.12, "#FF7043"),
            _box("box_2", -0.60, 0.05, 0.12, "#FF7043"),
            _box("box_3", -0.60, 0.20, 0.12, "#FF7043"),
            _pallet_obj("pallet_main", 0.20, 0.35, 0.0),
        ],
    )


def assembly_scene() -> SceneDef:
    return SceneDef(
        name="Assembly Cell",
        description="Robot assembles two parts together",
        task_type="assembly",
        objects=[
            _cube("part_a", -0.65, -0.08, 0.12, "#FFA726", "BASE"),
            SimObject("part_b", ObjectType.CYLINDER, -0.75, 0.05, 0.12,
                      0.06, 0.06, 0.10, "#AB47BC", "#222", "SHAFT"),
            _box("fixture", 0.10, 0.30, 0.0, "#546E7A", 0.15, 0.15, 0.04),
        ],
    )


def inspection_scene() -> SceneDef:
    return SceneDef(
        name="Inspection Station",
        description="Robot camera inspects parts — PASS/FAIL",
        task_type="inspection",
        objects=[
            _insp("target_1", -0.05, 0.1, 0.65, "#FFD54F"),
            _insp("target_2", 0.05, 0.1, 0.65, "#FFCC02"),
            _insp("target_3", -0.05, 0.2, 0.65, "#FFE082"),
            _bin_obj("accept_bin", 0.55, -0.15, 0.0, "#4CAF50"),
            _bin_obj("reject_bin", 0.55, 0.15, 0.0, "#F44336"),
        ],
    )


def welding_scene() -> SceneDef:
    return SceneDef(
        name="Welding Cell",
        description="Robot welds a seam with torch sparks",
        task_type="welding",
        objects=[
            SimObject("weld_part", ObjectType.BOX, 0.10, 0.30, 0.0,
                      0.30, 0.15, 0.05, "#607D8B", "#455A64", "WORKPIECE"),
        ],
    )


def conveyor_scene() -> SceneDef:
    return SceneDef(
        name="Conveyor Line",
        description="Robot picks boxes from moving conveyor",
        task_type="conveyor",
        conveyor_speed=0.08,
        objects=[
            _conveyor_box("conv_1", 0.0, 0.7, 0.67),
            _conveyor_box("conv_2", 0.0, 1.0, 0.67),
            _conveyor_box("conv_3", 0.0, 1.3, 0.67),
            _pallet_obj("pallet_out", -0.75, 0.0, 0.0),
        ],
    )


def quality_scene() -> SceneDef:
    return SceneDef(
        name="Quality Gate",
        description="Full pick-inspect-sort quality gate cell",
        task_type="quality",
        objects=[
            _cube("q1", -0.65, -0.05, 0.12, "#EF5350"),
            _cube("q2", -0.75, 0.05, 0.12, "#42A5F5"),
            _cube("q3", -0.65, 0.15, 0.12, "#66BB6A"),
            _bin_obj("good_bin", 0.55, -0.2, 0.0, "#4CAF50"),
            _bin_obj("bad_bin",  0.55,  0.2, 0.0, "#F44336"),
        ],
    )


def tool_change_scene() -> SceneDef:
    return SceneDef(
        name="Tool Change Cell",
        description="Robot swaps end-effector tools from rack",
        task_type="tool_change",
        objects=[
            SimObject("tool_a", ObjectType.TOOL, 0.75, -0.15, 0.65,
                      0.04, 0.04, 0.12, "#B0BEC5", "#78909C", "DRILL"),
            SimObject("tool_b", ObjectType.TOOL, 0.75,  0.0, 0.65,
                      0.04, 0.04, 0.12, "#FFCC02", "#F9A825", "WELD"),
        ],
    )


# ── Scene registry ─────────────────────────────────────────────────────────

SCENE_REGISTRY: dict[str, SceneDef] = {
    "pick_and_place": pick_and_place_scene(),
    "pick_place":     pick_and_place_scene(),
    "sorting":        sorting_scene(),
    "sort":           sorting_scene(),
    "palletizing":    palletizing_scene(),
    "pallet":         palletizing_scene(),
    "assembly":       assembly_scene(),
    "inspection":     inspection_scene(),
    "inspect":        inspection_scene(),
    "welding":        welding_scene(),
    "weld":           welding_scene(),
    "conveyor":       conveyor_scene(),
    "quality":        quality_scene(),
    "tool_change":    tool_change_scene(),
    "tool":           tool_change_scene(),
}

DEFAULT_SCENE = pick_and_place_scene()


def detect_scene(program_name: str, source_file: str = "") -> SceneDef:
    """Auto-detect the appropriate scene from the program name or file name."""
    text = (program_name + " " + source_file).lower()
    for key, scene in SCENE_REGISTRY.items():
        if key in text:
            return scene
    return DEFAULT_SCENE
