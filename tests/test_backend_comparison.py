"""
Backend comparison tests — Version 2.

Verifies that the SAME RobotIR program produces:
- Structurally different but semantically equivalent outputs from URScript and RAPID
- Deterministic output (same input → same output on repeated calls, modulo timestamp)
- Both backends correctly handle every supported node type from a single source
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import robotir.backend.rapid.backend  # noqa: F401
import robotir.backend.ur.backend  # noqa: F401
from robotir.backend.registry import BackendRegistry
from robotir.capability.profile import RobotProfile
from robotir.ir.nodes import (
    AssignNode,
    CommentNode,
    IONode,
    IOOperation,
    IfNode,
    LoopNode,
    MotionNode,
    MotionType,
    SkillCallNode,
    SourceLocation,
    WaitNode,
    WaitType,
)
from robotir.ir.program import Parameter, Program, ProgramMetadata, Skill
from robotir.ir.types import Float, Pose

_LOC = SourceLocation(file="comparison_test", line=1)


@pytest.fixture()
def ur5e_profile() -> RobotProfile:
    d = Path(__file__).parent.parent / "src" / "robotir" / "capability" / "profiles"
    return RobotProfile.from_yaml_file(d / "ur5e.yaml")


@pytest.fixture()
def irb2600_profile() -> RobotProfile:
    d = Path(__file__).parent.parent / "src" / "robotir" / "capability" / "profiles"
    return RobotProfile.from_yaml_file(d / "irb2600.yaml")


@pytest.fixture()
def cross_platform_program() -> Program:
    """
    A single RobotIR program that exercises all major node types.
    Used identically for both backends — NO modifications between backends.
    """
    helper = Skill(
        name="open_gripper",
        body=(
            IONode(operation=IOOperation.SET_DO, channel=0, value=False, loc=_LOC),
            WaitNode(wait_type=WaitType.WAIT_TIME, duration=0.3, loc=_LOC),
        ),
    )
    main = Skill(
        name="pick_task",
        entry=True,
        parameters=(
            Parameter(name="pick_pose", ir_type=Pose),
            Parameter(name="speed", ir_type=Float, default=0.3),
        ),
        body=(
            CommentNode(text="=== Pick Task ===", loc=_LOC),
            SkillCallNode(skill_name="open_gripper", loc=_LOC),
            AssignNode(
                variable="pre_pick",
                value=[0.4, -0.2, 0.35, 3.14159, 0.0, 0.0],
                type_hint="Pose",
                loc=_LOC,
            ),
            MotionNode(
                motion_type=MotionType.MOVE_J,
                target=[0.0, -1.5708, 1.5708, -1.5708, -1.5708, 0.0],
                speed=0.5,
                acceleration=0.5,
                blend_radius=0.02,
                loc=_LOC,
            ),
            MotionNode(
                motion_type=MotionType.MOVE_L,
                target="pick_pose",
                speed=0.2,
                acceleration=0.3,
                blend_radius=0.0,
                loc=_LOC,
            ),
            IONode(operation=IOOperation.SET_DO, channel=0, value=True, loc=_LOC),
            WaitNode(wait_type=WaitType.WAIT_TIME, duration=0.5, loc=_LOC),
            IfNode(
                condition="grasp_ok",
                then_body=(CommentNode(text="Grasp confirmed", loc=_LOC),),
                else_body=(CommentNode(text="Grasp failed", loc=_LOC),),
                loc=_LOC,
            ),
            LoopNode(
                count=2,
                body=(WaitNode(wait_type=WaitType.WAIT_TIME, duration=0.1, loc=_LOC),),
                loc=_LOC,
            ),
        ),
    )
    return Program(
        robotir_version="0.1",
        skills={"open_gripper": helper, "pick_task": main},
        entry_point="pick_task",
        metadata=ProgramMetadata(name="CrossPlatformTest", author="Pytest"),
    )


# ---------------------------------------------------------------------------
# Both backends produce output from the same source
# ---------------------------------------------------------------------------

class TestBothBackendsCompile:
    def test_urscript_compiles(
        self, cross_platform_program: Program, ur5e_profile: RobotProfile
    ) -> None:
        backend = BackendRegistry.get("urscript")
        assert backend is not None
        result = backend.compile(cross_platform_program, ur5e_profile)
        assert result.source_code != ""

    def test_rapid_compiles(
        self, cross_platform_program: Program, irb2600_profile: RobotProfile
    ) -> None:
        backend = BackendRegistry.get("rapid")
        assert backend is not None
        result = backend.compile(cross_platform_program, irb2600_profile)
        assert result.source_code != ""

    def test_outputs_are_different_languages(
        self,
        cross_platform_program: Program,
        ur5e_profile: RobotProfile,
        irb2600_profile: RobotProfile,
    ) -> None:
        ur = BackendRegistry.get("urscript")
        rap = BackendRegistry.get("rapid")
        ur_src = ur.compile(cross_platform_program, ur5e_profile).source_code
        rap_src = rap.compile(cross_platform_program, irb2600_profile).source_code
        # Structural markers are mutually exclusive
        assert "def " in ur_src and "MODULE" not in ur_src
        assert "MODULE" in rap_src and "def " not in rap_src


# ---------------------------------------------------------------------------
# Structural correctness per backend
# ---------------------------------------------------------------------------

class TestURScriptStructure:
    def test_has_def_end(
        self, cross_platform_program: Program, ur5e_profile: RobotProfile
    ) -> None:
        src = BackendRegistry.get("urscript").compile(
            cross_platform_program, ur5e_profile
        ).source_code
        assert re.search(r"^def \w+\(", src, re.MULTILINE)
        assert "end" in src

    def test_has_movej(
        self, cross_platform_program: Program, ur5e_profile: RobotProfile
    ) -> None:
        src = BackendRegistry.get("urscript").compile(
            cross_platform_program, ur5e_profile
        ).source_code
        assert "movej(" in src

    def test_has_movel(
        self, cross_platform_program: Program, ur5e_profile: RobotProfile
    ) -> None:
        src = BackendRegistry.get("urscript").compile(
            cross_platform_program, ur5e_profile
        ).source_code
        assert "movel(" in src

    def test_has_set_digital_out(
        self, cross_platform_program: Program, ur5e_profile: RobotProfile
    ) -> None:
        src = BackendRegistry.get("urscript").compile(
            cross_platform_program, ur5e_profile
        ).source_code
        assert "set_digital_out(" in src

    def test_has_sleep(
        self, cross_platform_program: Program, ur5e_profile: RobotProfile
    ) -> None:
        src = BackendRegistry.get("urscript").compile(
            cross_platform_program, ur5e_profile
        ).source_code
        assert "sleep(" in src

    def test_has_if_end(
        self, cross_platform_program: Program, ur5e_profile: RobotProfile
    ) -> None:
        src = BackendRegistry.get("urscript").compile(
            cross_platform_program, ur5e_profile
        ).source_code
        assert "if grasp_ok:" in src

    def test_has_while_loop(
        self, cross_platform_program: Program, ur5e_profile: RobotProfile
    ) -> None:
        src = BackendRegistry.get("urscript").compile(
            cross_platform_program, ur5e_profile
        ).source_code
        assert "while" in src

    def test_has_comment(
        self, cross_platform_program: Program, ur5e_profile: RobotProfile
    ) -> None:
        src = BackendRegistry.get("urscript").compile(
            cross_platform_program, ur5e_profile
        ).source_code
        assert "# === Pick Task ===" in src


class TestRAPIDStructure:
    def test_has_module_endmodule(
        self, cross_platform_program: Program, irb2600_profile: RobotProfile
    ) -> None:
        src = BackendRegistry.get("rapid").compile(
            cross_platform_program, irb2600_profile
        ).source_code
        assert re.search(r"^MODULE \w+", src, re.MULTILINE)
        assert "ENDMODULE" in src

    def test_has_proc_endproc(
        self, cross_platform_program: Program, irb2600_profile: RobotProfile
    ) -> None:
        src = BackendRegistry.get("rapid").compile(
            cross_platform_program, irb2600_profile
        ).source_code
        assert re.search(r"PROC \w+\(", src)
        assert "ENDPROC" in src

    def test_has_moveabsj(
        self, cross_platform_program: Program, irb2600_profile: RobotProfile
    ) -> None:
        src = BackendRegistry.get("rapid").compile(
            cross_platform_program, irb2600_profile
        ).source_code
        assert "MoveAbsJ" in src

    def test_has_movel(
        self, cross_platform_program: Program, irb2600_profile: RobotProfile
    ) -> None:
        src = BackendRegistry.get("rapid").compile(
            cross_platform_program, irb2600_profile
        ).source_code
        assert "MoveL" in src

    def test_has_setdo(
        self, cross_platform_program: Program, irb2600_profile: RobotProfile
    ) -> None:
        src = BackendRegistry.get("rapid").compile(
            cross_platform_program, irb2600_profile
        ).source_code
        assert "SetDO" in src

    def test_has_waittime(
        self, cross_platform_program: Program, irb2600_profile: RobotProfile
    ) -> None:
        src = BackendRegistry.get("rapid").compile(
            cross_platform_program, irb2600_profile
        ).source_code
        assert "WaitTime" in src

    def test_has_if_then_endif(
        self, cross_platform_program: Program, irb2600_profile: RobotProfile
    ) -> None:
        src = BackendRegistry.get("rapid").compile(
            cross_platform_program, irb2600_profile
        ).source_code
        assert "IF grasp_ok THEN" in src
        assert "ENDIF" in src

    def test_has_for_endfor(
        self, cross_platform_program: Program, irb2600_profile: RobotProfile
    ) -> None:
        src = BackendRegistry.get("rapid").compile(
            cross_platform_program, irb2600_profile
        ).source_code
        assert "FOR i FROM 1 TO 2 DO" in src
        assert "ENDFOR" in src

    def test_has_comment_bang(
        self, cross_platform_program: Program, irb2600_profile: RobotProfile
    ) -> None:
        src = BackendRegistry.get("rapid").compile(
            cross_platform_program, irb2600_profile
        ).source_code
        assert "! === Pick Task ===" in src


# ---------------------------------------------------------------------------
# Determinism
# ---------------------------------------------------------------------------

class TestDeterminism:
    """The same input must produce the same output (modulo timestamp)."""

    @staticmethod
    def _strip_timestamp(source: str) -> str:
        return re.sub(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", "TIMESTAMP", source)

    def test_urscript_deterministic(
        self, cross_platform_program: Program, ur5e_profile: RobotProfile
    ) -> None:
        backend = BackendRegistry.get("urscript")
        src1 = self._strip_timestamp(
            backend.compile(cross_platform_program, ur5e_profile).source_code
        )
        src2 = self._strip_timestamp(
            backend.compile(cross_platform_program, ur5e_profile).source_code
        )
        assert src1 == src2

    def test_rapid_deterministic(
        self, cross_platform_program: Program, irb2600_profile: RobotProfile
    ) -> None:
        backend = BackendRegistry.get("rapid")
        src1 = self._strip_timestamp(
            backend.compile(cross_platform_program, irb2600_profile).source_code
        )
        src2 = self._strip_timestamp(
            backend.compile(cross_platform_program, irb2600_profile).source_code
        )
        assert src1 == src2


# ---------------------------------------------------------------------------
# Backend metadata
# ---------------------------------------------------------------------------

class TestBackendMetadata:
    def test_urscript_metadata(self) -> None:
        meta = BackendRegistry.get("urscript").metadata
        assert meta.vendor == "Universal Robots"
        assert meta.language == "URScript"
        assert meta.file_extension == ".script"

    def test_rapid_metadata(self) -> None:
        meta = BackendRegistry.get("rapid").metadata
        assert meta.vendor == "ABB"
        assert meta.language == "RAPID"
        assert meta.file_extension == ".mod"

    def test_find_by_vendor(self) -> None:
        abb = BackendRegistry.find_by_vendor("ABB")
        assert any(b.name == "rapid" for b in abb)

    def test_find_by_language(self) -> None:
        ur = BackendRegistry.find_by_language("URScript")
        assert any(b.name == "urscript" for b in ur)

    def test_all_metadata_returns_list(self) -> None:
        metas = BackendRegistry.all_metadata()
        assert len(metas) >= 2
