"""
RobotIR Optimization Pipeline.

Chains together a sequence of OptimizationPass objects, running each in order
and collecting statistics.  The pipeline is non-destructive: it always returns
a new Program without mutating its input.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from robotir.ir.program import Program
from robotir.optimizer.passes.base import OptimizationPass
from robotir.optimizer.passes.dead_motion_elimination import DeadMotionEliminationPass
from robotir.optimizer.passes.motion_merge import MotionMergePass


@dataclass
class PassStats:
    """Statistics for a single pass execution."""

    pass_name: str
    changes_made: int

    def __str__(self) -> str:
        return f"{self.pass_name}: {self.changes_made} change(s)"


@dataclass
class PipelineResult:
    """Result of running the full optimization pipeline."""

    program: Program
    stats: list[PassStats] = field(default_factory=list)

    @property
    def total_changes(self) -> int:
        return sum(s.changes_made for s in self.stats)

    def __str__(self) -> str:
        if not self.stats:
            return "Optimization: no passes configured."
        lines = [f"Optimization: {self.total_changes} total change(s)"]
        for stat in self.stats:
            lines.append(f"  {stat}")
        return "\n".join(lines)


class OptimizationPipeline:
    """
    Runs a configurable list of optimization passes over a Program.

    Usage::

        pipeline = OptimizationPipeline.default()
        result = pipeline.run(program)
        optimized = result.program

    The pipeline is immutable after construction; create a new one to change
    the pass sequence.
    """

    def __init__(self, passes: list[OptimizationPass]) -> None:
        self._passes = list(passes)

    @classmethod
    def default(cls) -> "OptimizationPipeline":
        """Return a pipeline with the default set of optimisation passes."""
        from robotir.optimizer.passes.dead_skill_elimination import DeadSkillEliminationPass
        from robotir.optimizer.passes.constant_fold import ConstantFoldingPass
        from robotir.optimizer.passes.duplicate_wait_removal import DuplicateWaitRemovalPass
        return cls(
            passes=[
                DeadSkillEliminationPass(),
                ConstantFoldingPass(),
                DeadMotionEliminationPass(),
                DuplicateWaitRemovalPass(),
                MotionMergePass(),
            ]
        )

    @classmethod
    def empty(cls) -> "OptimizationPipeline":
        """Return a pipeline with no passes (identity transform)."""
        return cls(passes=[])

    def run(self, program: Program) -> PipelineResult:
        """
        Execute all passes in sequence.

        Args:
            program: Input program (not mutated).

        Returns:
            A PipelineResult containing the transformed program and per-pass stats.
        """
        current = program
        stats: list[PassStats] = []
        for opt_pass in self._passes:
            current, changes = opt_pass.run(current)
            stats.append(PassStats(pass_name=opt_pass.name, changes_made=changes))
        return PipelineResult(program=current, stats=stats)
