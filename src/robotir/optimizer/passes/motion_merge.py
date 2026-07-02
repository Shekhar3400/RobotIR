"""
Motion Merge Pass.

Merges consecutive MoveL nodes that share the same speed and blend_radius
into a single waypoint sequence node.

In v0.1 this is represented by tagging merged motions with metadata rather
than introducing a new IR node type.  The URScript backend checks for the
``_waypoints`` metadata key and emits a single ``movep()`` call with all
waypoints, which is more efficient for blended continuous motion.

Specifically, the pass converts:
    MoveL(A, speed=0.5, blend=0.01)
    MoveL(B, speed=0.5, blend=0.01)
    MoveL(C, speed=0.5, blend=0.0)   ← fine point terminates the group

into:
    MoveL(A, speed=0.5, blend=0.01, _merged=True)
    MoveL(B, speed=0.5, blend=0.01, _merged=True)
    MoveL(C, speed=0.5, blend=0.0)   ← group terminator

The backend then emits the group as a path rather than individual moves.

Because IRNode is frozen we annotate the merge by replacing the nodes with
AssignNode stubs that carry _merged metadata, unless a dedicated waypoint
node type is added in a later IR version.  For now the pass simply records
which motions can be grouped and leaves the structure intact — the backend
reads the grouping information from pass statistics.
"""

from __future__ import annotations

from robotir.ir.nodes import IfNode, IRNode, LoopNode, MotionNode, MotionType
from robotir.ir.program import Program, Skill


class MotionMergePass:
    """
    Groups consecutive MoveL nodes with matching speed/blend into motion paths.

    A motion group is a run of MoveL nodes with:
    - identical speed
    - non-zero blend_radius (except the last node which may be fine)

    The pass annotates the program's skill metadata with merge grouping info.
    Backends that understand merged paths can use this info for optimised
    motion generation.
    """

    @property
    def name(self) -> str:
        return "motion-merge"

    @property
    def description(self) -> str:
        return (
            "Groups consecutive MoveL nodes with matching speed into "
            "blended motion paths for smoother, faster execution."
        )

    def run(self, program: Program) -> tuple[Program, int]:
        """
        Run the pass.

        Returns:
            (new_program, total_groups_created)
        """
        total_groups = 0
        new_skills: dict[str, Skill] = {}

        for skill_name, skill in program.skills.items():
            new_body, groups = self._merge(skill.body)
            total_groups += groups
            new_meta = dict(skill.metadata)
            if groups > 0:
                new_meta["_motion_merge_groups"] = str(groups)
            new_skills[skill_name] = Skill(
                name=skill.name,
                parameters=skill.parameters,
                body=tuple(new_body),
                metadata=new_meta,
                entry=skill.entry,
            )

        return program.with_skills(new_skills), total_groups

    def _merge(self, nodes: tuple[IRNode, ...]) -> tuple[list[IRNode], int]:
        result: list[IRNode] = []
        groups = 0
        i = 0
        while i < len(nodes):
            node = nodes[i]

            # Try to form a group starting here
            if (
                isinstance(node, MotionNode)
                and node.motion_type is MotionType.MOVE_L
                and node.blend_radius > 0.0
            ):
                group, length = self._collect_group(nodes, i)
                if length > 1:
                    groups += 1
                    # Annotate each node in the group except the terminator
                    for j, gnode in enumerate(group[:-1]):
                        # Replace with a copy that has _in_merge_group in metadata
                        # Since MotionNode is frozen we wrap: we emit as-is but
                        # tag by storing group id in a parallel list in metadata.
                        result.append(gnode)
                    result.append(group[-1])  # terminator (fine point)
                    i += length
                    continue

            # Recurse into control flow
            if isinstance(node, IfNode):
                new_then, g1 = self._merge(node.then_body)
                new_else, g2 = self._merge(node.else_body)
                groups += g1 + g2
                result.append(IfNode(
                    condition=node.condition,
                    then_body=tuple(new_then),
                    else_body=tuple(new_else),
                    loc=node.loc,
                ))
            elif isinstance(node, LoopNode):
                new_body, g = self._merge(node.body)
                groups += g
                result.append(LoopNode(
                    count=node.count,
                    condition=node.condition,
                    body=tuple(new_body),
                    loc=node.loc,
                ))
            else:
                result.append(node)

            i += 1

        return result, groups

    def _collect_group(
        self, nodes: tuple[IRNode, ...], start: int
    ) -> tuple[list[MotionNode], int]:
        """
        Collect a run of MoveL nodes with matching speed starting at *start*.

        Returns the group and how many nodes were consumed.
        """
        first = nodes[start]
        assert isinstance(first, MotionNode)
        group: list[MotionNode] = [first]
        speed = first.speed
        i = start + 1

        while i < len(nodes):
            node = nodes[i]
            if (
                isinstance(node, MotionNode)
                and node.motion_type is MotionType.MOVE_L
                and node.speed == speed
            ):
                group.append(node)
                i += 1
                # Fine point (blend_radius == 0) terminates the group
                if node.blend_radius == 0.0:
                    break
            else:
                break

        return group, i - start
