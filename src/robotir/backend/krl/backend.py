"""KUKA KRL Backend — RobotIR v1.0."""
from __future__ import annotations
from datetime import datetime, timezone
from robotir.backend.base import (
    Backend, BackendMetadata, CompilationError,
    CompilationResult, CompilerContext,
)
from robotir.backend.krl.emitter import KRLEmitter
from robotir.backend.krl.intrinsics import sanitise_identifier
from robotir.backend.registry import BackendRegistry
from robotir.capability.profile import RobotProfile
from robotir.ir.program import Program

_SUPPORTED = frozenset({
    "kr3_r540","kr6_r900","kr10_r1100","kr16_2","kr60_3",
    "kr120_r2500","kr210_r2700","kr500",
})


class KRLBackend(Backend):
    """Compiles RobotIR to KUKA KRL (.src / .dat files)."""

    @property
    def name(self) -> str:
        return "krl"

    @property
    def description(self) -> str:
        return "KUKA Robot Language (KRL) — WorkVisual 6"

    @property
    def supported_robots(self) -> frozenset[str]:
        return _SUPPORTED

    @property
    def metadata(self) -> BackendMetadata:
        return BackendMetadata(
            name="krl", display_name="KUKA KRL Backend",
            description="Compiles RobotIR to KUKA KRL",
            version="1.0.0", supported_robots=_SUPPORTED,
            file_extension=".src", language="KRL",
            vendor="KUKA", maturity="alpha",
            supported_nodes=frozenset({
                "MotionNode","IONode","WaitNode","SkillCallNode",
                "IfNode","LoopNode","AssignNode","CommentNode",
            }),
        )

    def compile_with_context(
        self, program: Program, profile: RobotProfile, context: CompilerContext
    ) -> CompilationResult:
        emitter = KRLEmitter(profile=profile)
        skill_parts: list[str] = []

        for skill_name, skill in program.skills.items():
            try:
                src = emitter.emit_def(skill)
                skill_parts.append(src)
            except CompilationError as exc:
                context.error("EMIT_ERROR", str(exc), backend=self.name, skill=skill_name)
                return CompilationResult(source_code="", backend_name=self.name,
                                         robot_id=profile.robot_id, context=context)
            except Exception as exc:
                context.error("INTERNAL_ERROR", f"Error compiling '{skill_name}': {exc}",
                               backend=self.name, skill=skill_name)
                return CompilationResult(source_code="", backend_name=self.name,
                                         robot_id=profile.robot_id, context=context)

        for w in emitter.warnings:
            context.warn("EMITTER_WARNING", w, backend=self.name)

        decls = emitter.emit_declarations()
        header = self._build_header(program, profile)
        dat_section = self._build_dat(program, decls)
        src_section = "\n".join(skill_parts) + self._build_main(program)
        full = header + dat_section + "\n" + src_section

        return CompilationResult(
            source_code=full, backend_name=self.name,
            robot_id=profile.robot_id, context=context,
        )

    @staticmethod
    def _build_header(program: Program, profile: RobotProfile) -> str:
        ts = datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        m = program.metadata
        return (
            f"; ===========================================================\n"
            f"; RobotIR-generated KRL\n"
            f"; Program  : {m.name or 'unnamed'}\n"
            f"; Author   : {m.author or 'unknown'}\n"
            f"; Robot    : {profile.robot_id} ({profile.manufacturer} {profile.model})\n"
            f"; RobotIR  : v{program.robotir_version}\n"
            f"; Generated: {ts}\n"
            f"; ===========================================================\n\n"
        )

    @staticmethod
    def _build_dat(program: Program, decls: str) -> str:
        lines = [f"&ACCESS RVP\n&REL 26\nDEFDAT  {program.metadata.name or 'PROGRAM'}"]
        if decls:
            lines.append(decls)
        lines.append("ENDDAT\n")
        return "\n".join(lines) + "\n"

    @staticmethod
    def _build_main(program: Program) -> str:
        entry = program.entry_skill
        if entry is None:
            return ""
        safe_name = sanitise_identifier(entry.name)
        lines = [
            "DEF MAIN()",
            f"  ; Entry point",
            f"  {safe_name}()",
            "END",
            "",
        ]
        return "\n".join(lines)


BackendRegistry.register_or_replace(KRLBackend())
