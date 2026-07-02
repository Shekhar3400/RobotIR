"""
Universal Robots URScript Backend — Version 2.

Implements the v2 Backend ABC (compile_with_context).
The legacy compile() method is inherited from Backend and delegates here,
so all v1 callers continue to work without modification.
"""

from __future__ import annotations

from datetime import datetime, timezone

from robotir.backend.base import (
    Backend,
    BackendMetadata,
    CompilationError,
    CompilationResult,
    CompilerContext,
    DiagnosticSeverity,
)
from robotir.backend.registry import BackendRegistry
from robotir.backend.ur.emitter import URScriptEmitter
from robotir.capability.profile import RobotProfile
from robotir.ir.program import Program

_BACKEND_NAME = "urscript"
_SUPPORTED_ROBOTS = frozenset({
    "ur3", "ur3e", "ur5", "ur5e", "ur10", "ur10e", "ur16e", "ur20", "ur30"
})
_SUPPORTED_NODES = frozenset({
    "MotionNode", "IONode", "WaitNode", "SkillCallNode",
    "IfNode", "LoopNode", "AssignNode", "CommentNode",
})


class URScriptBackend(Backend):
    """
    Compiles RobotIR to Universal Robots URScript (PolyScope 5.x).

    Generated programs are standalone .script files transferable via the
    dashboard server or PolyScope file manager.
    """

    @property
    def name(self) -> str:
        return _BACKEND_NAME

    @property
    def description(self) -> str:
        return "Universal Robots URScript (PolyScope 5.x)"

    @property
    def supported_robots(self) -> frozenset[str]:
        return _SUPPORTED_ROBOTS

    @property
    def metadata(self) -> BackendMetadata:
        return BackendMetadata(
            name=_BACKEND_NAME,
            display_name="URScript Backend",
            description="Compiles RobotIR to Universal Robots URScript",
            version="2.0.0",
            supported_robots=_SUPPORTED_ROBOTS,
            file_extension=".script",
            language="URScript",
            vendor="Universal Robots",
            maturity="alpha",
            supported_nodes=_SUPPORTED_NODES,
        )

    def compile_with_context(
        self,
        program: Program,
        profile: RobotProfile,
        context: CompilerContext,
    ) -> CompilationResult:
        """Compile *program* to URScript, writing diagnostics to *context*."""
        skill_sources: list[str] = []

        for skill_name, skill in program.skills.items():
            emitter = URScriptEmitter(profile=profile)
            try:
                source = emitter.emit_skill(skill)
            except CompilationError as exc:
                context.error(
                    "EMIT_ERROR", str(exc),
                    backend=self.name, skill=skill_name,
                )
                return CompilationResult(
                    source_code="", backend_name=self.name,
                    robot_id=profile.robot_id, context=context,
                )
            except Exception as exc:
                context.error(
                    "INTERNAL_ERROR",
                    f"Unexpected error compiling skill '{skill_name}': {exc}",
                    backend=self.name, skill=skill_name,
                )
                return CompilationResult(
                    source_code="", backend_name=self.name,
                    robot_id=profile.robot_id, context=context,
                )

            skill_sources.append(source)
            for w in emitter.warnings:
                context.warn("EMITTER_WARNING", w, backend=self.name, skill=skill_name)

        header = self._build_header(program, profile)
        main_body = self._build_main(program)
        full_source = header + "\n".join(skill_sources) + main_body

        return CompilationResult(
            source_code=full_source,
            backend_name=self.name,
            robot_id=profile.robot_id,
            context=context,
        )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _build_header(program: Program, profile: RobotProfile) -> str:
        ts = datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        meta = program.metadata
        lines = [
            "# ============================================================",
            "# RobotIR-generated URScript",
            f"# Program  : {meta.name or 'unnamed'}",
            f"# Author   : {meta.author or 'unknown'}",
            f"# Robot    : {profile.robot_id} ({profile.manufacturer} {profile.model})",
            f"# RobotIR  : v{program.robotir_version}",
            f"# Generated: {ts}",
            "# WARNING   : Do not edit manually — regenerate from source.",
            "# ============================================================",
            "",
        ]
        return "\n".join(lines) + "\n"

    @staticmethod
    def _build_main(program: Program) -> str:
        entry = program.entry_skill
        if entry is None:
            return ""
        arg_parts: list[str] = []
        for param in entry.parameters:
            if param.default is not None:
                arg_parts.append(f"{param.name}={param.default}")
        call = f"{entry.name}({', '.join(arg_parts)})"
        lines = [
            "def main():",
            "  # Entry point — calls the primary skill",
            f"  {call}",
            "end",
            "",
            "main()",
            "",
        ]
        return "\n".join(lines)


# Self-registration
BackendRegistry.register_or_replace(URScriptBackend())
