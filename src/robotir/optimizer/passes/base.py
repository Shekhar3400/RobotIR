"""Base protocol for RobotIR optimization passes."""

from __future__ import annotations

from typing import Protocol

from robotir.ir.program import Program


class OptimizationPass(Protocol):
    """
    Protocol every optimization pass must implement.

    Passes are pure transformations: they accept a Program and return a
    (potentially new) Program.  They must never mutate their input.
    """

    @property
    def name(self) -> str:
        """Short identifier for this pass (used in pass statistics)."""
        ...

    @property
    def description(self) -> str:
        """Human-readable description of what this pass does."""
        ...

    def run(self, program: Program) -> tuple[Program, int]:
        """
        Apply this optimisation pass to *program*.

        Args:
            program: The input program (immutable).

        Returns:
            A tuple of (transformed_program, changes_made) where
            ``changes_made`` is the count of transformations applied.
        """
        ...
