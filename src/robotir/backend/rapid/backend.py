"""
ABB RAPID Backend — RobotIR Version 2.

Compiles a RobotIR Program into an ABB RAPID MODULE (.mod) file that can be
loaded into RobotStudio or transferred to an IRC5 / OmniCore controller.

Output structure:
    MODULE ProgramName
        ! --- target declarations ---
        CONST robtarget p1 := [...];

        PROC open_gripper()
            ! body
        ENDPROC

        PROC pick_and_place(robtarget pick_pose, robtarget place_pose, num approach_height)
            ! body
        ENDPROC

        PROC main()
            pick_and_place ...;
        ENDPROC
    ENDMODULE
"""

from __future__ import annotations

from datetime import datetime, timezone

from robotir.backend.base import (
    Backend,
    BackendMetadata,
    CompilationError,
    CompilationResult,
    CompilerContext,
)
from robotir.backend.rapid.emitter import RAPIDEmitter
from robotir.backend.rapid.intrinsics import sanitise_identifier
from robotir.backend.registry import BackendRegistry
from robotir.capability.profile import RobotProfile
from robotir.ir.program import Program

_BACKEND_NAME = "rapid"
_SUPPORTED_ROBOTS = frozenset({
    "irb120", "irb1200", "irb1600", "irb2600", "irb4600",
    "irb6700", "irb7600", "crb15000", "crb1100",
})
_SUPPORTED_NODES = frozenset({
    "MotionNode", "IONode", "WaitNode", "SkillCallNode",
    "IfNode", "LoopNode", "AssignNode", "CommentNode",
})


class RAPIDBackend(Backend):
    """
    Compiles RobotIR to ABB RAPID MODULE syntax.

    Targets RobotWare 6.x / 7.x.  Generated .mod files can be loaded
    directly into RobotStudio or deployed to IRC5 / OmniCore controllers.
    """

    @property
    def name(self) -> str:
        return _BACKEND_NAME

    @property
    def description(self) -> str:
        return "ABB RAPID (RobotWare 6/7)"

    @property
    def supported_robots(self) -> frozenset[str]:
        return _SUPPORTED_ROBOTS

    @property
    def metadata(self) -> BackendMetadata:
        return BackendMetadata(
            name=_BACKEND_NAME,
            display_name="ABB RAPID Backend",
            description="Compiles RobotIR to ABB RAPID MODULE syntax",
            version="2.0.0",
            supported_robots=_SUPPORTED_ROBOTS,
            file_extension=".mod",
            language="RAPID",
            vendor="ABB",
            maturity="alpha",
            supported_nodes=_SUPPORTED_NODES,
        )

    def compile_with_context(
        self,
        program: Program,
        profile: RobotProfile,
        context: CompilerContext,
    ) -> CompilationResult:
        """Compile *program* to ABB RAPID, writing diagnostics to *context*."""
        module_name = sanitise_identifier(
            program.metadata.name or "RobotIRProgram"
        )
        emitter = RAPIDEmitter(module_name=module_name, profile=profile)

        for skill_name, skill in program.skills.items():
            try:
                emitter.emit_skill(skill)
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

        for w in emitter.warnings:
            context.warn("EMITTER_WARNING", w, backend=self.name)

        # Append main() proc
        emitter = self._append_main(emitter, program, profile)
        header = self._build_header(program, profile)
        source = header + emitter.render()

        return CompilationResult(
            source_code=source,
            backend_name=self.name,
            robot_id=profile.robot_id,
            context=context,
        )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _append_main(
        emitter: RAPIDEmitter,
        program: Program,
        profile: RobotProfile,
    ) -> RAPIDEmitter:
        """Synthesise and emit a main() PROC that calls the entry skill."""
        from robotir.ir.nodes import SkillCallNode, CommentNode
        from robotir.ir.program import Skill

        entry = program.entry_skill
        if entry is None:
            return emitter

        # Build argument mapping for defaults only
        args: dict[str, object] = {}
        for param in entry.parameters:
            if param.default is not None:
                args[param.name] = param.default

        main_body = (
            CommentNode(text="Entry point — calls the primary skill"),
            SkillCallNode(skill_name=entry.name, arguments=args),
        )
        main_skill = Skill(name="main", body=main_body)
        emitter.emit_skill(main_skill)
        return emitter

    @staticmethod
    def _build_header(program: Program, profile: RobotProfile) -> str:
        ts = datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        meta = program.metadata
        lines = [
            "! ============================================================",
            "! RobotIR-generated RAPID",
            f"! Program  : {meta.name or 'unnamed'}",
            f"! Author   : {meta.author or 'unknown'}",
            f"! Robot    : {profile.robot_id} ({profile.manufacturer} {profile.model})",
            f"! RobotIR  : v{program.robotir_version}",
            f"! Generated: {ts}",
            "! WARNING   : Do not edit manually — regenerate from source.",
            "! ============================================================",
            "",
        ]
        return "\n".join(lines) + "\n"


# Self-registration
BackendRegistry.register_or_replace(RAPIDBackend())
