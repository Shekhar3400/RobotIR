"""FANUC TP Backend — RobotIR v1.0."""
from __future__ import annotations
from datetime import datetime, timezone
from robotir.backend.base import (
    Backend, BackendMetadata, CompilationError,
    CompilationResult, CompilerContext,
)
from robotir.backend.fanuc.emitter import FANUCEmitter
from robotir.backend.registry import BackendRegistry
from robotir.capability.profile import RobotProfile
from robotir.ir.program import Program

_SUPPORTED = frozenset({
    "r2000","r2000ib","m20ia","m710ic","m16ib","lr_mate_200id","cr7ia",
})


class FANUCBackend(Backend):
    """Compiles RobotIR to FANUC TP format (.TP files)."""

    @property
    def name(self) -> str:
        return "fanuc"

    @property
    def description(self) -> str:
        return "FANUC TP (Teach Pendant) — R-30iB Controller"

    @property
    def supported_robots(self) -> frozenset[str]:
        return _SUPPORTED

    @property
    def metadata(self) -> BackendMetadata:
        return BackendMetadata(
            name="fanuc", display_name="FANUC TP Backend",
            description="Compiles RobotIR to FANUC TP format",
            version="1.0.0", supported_robots=_SUPPORTED,
            file_extension=".TP", language="FANUC TP",
            vendor="FANUC", maturity="alpha",
            supported_nodes=frozenset({
                "MotionNode","IONode","WaitNode","SkillCallNode",
                "IfNode","LoopNode","AssignNode","CommentNode",
            }),
        )

    def compile_with_context(
        self, program: Program, profile: RobotProfile, context: CompilerContext
    ) -> CompilationResult:
        parts: list[str] = []
        # FANUC generates one program per skill
        entry = program.entry_skill
        if entry is None:
            context.error("NO_ENTRY", "No entry skill found", backend=self.name)
            return CompilationResult(source_code="", backend_name=self.name,
                                     robot_id=profile.robot_id, context=context)

        for skill_name, skill in program.skills.items():
            emitter = FANUCEmitter(profile=profile)
            try:
                src = emitter.emit_program(skill)
                parts.append(src)
            except CompilationError as exc:
                context.error("EMIT_ERROR", str(exc), backend=self.name, skill=skill_name)
                return CompilationResult(source_code="", backend_name=self.name,
                                         robot_id=profile.robot_id, context=context)
            except Exception as exc:
                context.error("INTERNAL_ERROR", f"Error in '{skill_name}': {exc}",
                               backend=self.name, skill=skill_name)
                return CompilationResult(source_code="", backend_name=self.name,
                                         robot_id=profile.robot_id, context=context)
            for w in emitter.warnings:
                context.warn("EMITTER_WARNING", w, backend=self.name)

        header = self._build_header(program, profile)
        return CompilationResult(
            source_code=header + "\n".join(parts),
            backend_name=self.name,
            robot_id=profile.robot_id,
            context=context,
        )

    @staticmethod
    def _build_header(program: Program, profile: RobotProfile) -> str:
        ts = datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        m = program.metadata
        return (
            f"! ========================================================\n"
            f"! RobotIR-generated FANUC TP\n"
            f"! Program  : {m.name or 'unnamed'}\n"
            f"! Author   : {m.author or 'unknown'}\n"
            f"! Robot    : {profile.robot_id}\n"
            f"! RobotIR  : v{program.robotir_version}\n"
            f"! Generated: {ts}\n"
            f"! ========================================================\n\n"
        )


BackendRegistry.register_or_replace(FANUCBackend())
