"""
Tests for the RobotIR Safety Verification Engine — Version 3.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from robotir.capability.profile import RobotProfile
from robotir.diagnostics.engine import DiagnosticCode
from robotir.ir.nodes import (
    IONode,
    IOOperation,
    MotionNode,
    MotionType,
    SourceLocation,
    WaitNode,
    WaitType,
)
from robotir.ir.program import Program, ProgramMetadata, Skill
from robotir.safety.verifier import (
    AccelerationRule,
    PayloadRule,
    SafetyVerifier,
    SpeedRule,
    UnsafeDigitalOutputRule,
    UnsafeMotionOrderRule,
)

_LOC = SourceLocation(file="test", line=1)
_PROFILES = Path(__file__).parent.parent / "src" / "robotir" / "capability" / "profiles"


@pytest.fixture()
def ur5e_profile() -> RobotProfile:
    return RobotProfile.from_yaml_file(_PROFILES / "ur5e.yaml")


def _program_with_skill(name: str, *nodes, metadata: dict = {}) -> Program:
    skill = Skill(name=name, body=tuple(nodes), metadata=metadata, entry=True)
    return Program(
        robotir_version="0.1",
        skills={name: skill},
        entry_point=name,
        metadata=ProgramMetadata(),
    )


# ---------------------------------------------------------------------------
# Payload Rule
# ---------------------------------------------------------------------------

class TestPayloadRule:
    def test_no_payload_metadata_passes(self, ur5e_profile: RobotProfile) -> None:
        prog = _program_with_skill("s", WaitNode(wait_type=WaitType.WAIT_TIME, duration=1.0, loc=_LOC))
        from robotir.diagnostics.engine import DiagnosticEngine
        engine = DiagnosticEngine()
        PayloadRule().check(prog, ur5e_profile, engine)
        assert not engine.has_errors

    def test_payload_within_limit_passes(self, ur5e_profile: RobotProfile) -> None:
        prog = _program_with_skill(
            "s",
            WaitNode(wait_type=WaitType.WAIT_TIME, duration=1.0, loc=_LOC),
            metadata={"payload_kg": "3.0"},
        )
        from robotir.diagnostics.engine import DiagnosticEngine
        engine = DiagnosticEngine()
        PayloadRule().check(prog, ur5e_profile, engine)
        assert not engine.has_errors

    def test_payload_exceeded_is_error(self, ur5e_profile: RobotProfile) -> None:
        prog = _program_with_skill(
            "s",
            WaitNode(wait_type=WaitType.WAIT_TIME, duration=1.0, loc=_LOC),
            metadata={"payload_kg": "8.0"},  # UR5e max = 5.0
        )
        from robotir.diagnostics.engine import DiagnosticEngine
        engine = DiagnosticEngine()
        PayloadRule().check(prog, ur5e_profile, engine)
        assert engine.has_errors
        assert engine.by_code(DiagnosticCode.SAFETY_PAYLOAD_EXCEEDED)

    def test_error_message_contains_values(self, ur5e_profile: RobotProfile) -> None:
        prog = _program_with_skill(
            "s",
            WaitNode(wait_type=WaitType.WAIT_TIME, duration=1.0, loc=_LOC),
            metadata={"payload_kg": "8.0"},
        )
        from robotir.diagnostics.engine import DiagnosticEngine
        engine = DiagnosticEngine()
        PayloadRule().check(prog, ur5e_profile, engine)
        msg = engine.errors[0].message
        assert "5" in msg  # max payload
        assert "8" in msg  # requested


# ---------------------------------------------------------------------------
# Speed Rule
# ---------------------------------------------------------------------------

class TestSpeedRule:
    def test_valid_speed_passes(self, ur5e_profile: RobotProfile) -> None:
        prog = _program_with_skill("s", MotionNode(
            motion_type=MotionType.MOVE_L,
            target=[0.1, 0.0, 0.3, 0.0, 0.0, 0.0],
            speed=0.5, acceleration=0.4, loc=_LOC,
        ))
        from robotir.diagnostics.engine import DiagnosticEngine
        engine = DiagnosticEngine()
        SpeedRule().check(prog, ur5e_profile, engine)
        assert not engine.has_errors

    def test_speed_one_passes(self, ur5e_profile: RobotProfile) -> None:
        prog = _program_with_skill("s", MotionNode(
            motion_type=MotionType.MOVE_L,
            target=[0.1, 0.0, 0.3, 0.0, 0.0, 0.0],
            speed=1.0, acceleration=0.4, loc=_LOC,
        ))
        from robotir.diagnostics.engine import DiagnosticEngine
        engine = DiagnosticEngine()
        SpeedRule().check(prog, ur5e_profile, engine)
        assert not engine.has_errors


# ---------------------------------------------------------------------------
# Acceleration Rule
# ---------------------------------------------------------------------------

class TestAccelerationRule:
    def test_high_accel_warns(self, ur5e_profile: RobotProfile) -> None:
        prog = _program_with_skill("s", MotionNode(
            motion_type=MotionType.MOVE_L,
            target=[0.1, 0.0, 0.3, 0.0, 0.0, 0.0],
            speed=0.5, acceleration=0.9, loc=_LOC,
        ))
        from robotir.diagnostics.engine import DiagnosticEngine
        engine = DiagnosticEngine()
        AccelerationRule().check(prog, ur5e_profile, engine)
        assert engine.by_code(DiagnosticCode.SAFETY_ACCEL_EXCEEDED)

    def test_normal_accel_passes(self, ur5e_profile: RobotProfile) -> None:
        prog = _program_with_skill("s", MotionNode(
            motion_type=MotionType.MOVE_L,
            target=[0.1, 0.0, 0.3, 0.0, 0.0, 0.0],
            speed=0.5, acceleration=0.5, loc=_LOC,
        ))
        from robotir.diagnostics.engine import DiagnosticEngine
        engine = DiagnosticEngine()
        AccelerationRule().check(prog, ur5e_profile, engine)
        assert not engine.by_code(DiagnosticCode.SAFETY_ACCEL_EXCEEDED)


# ---------------------------------------------------------------------------
# Unsafe Motion Order
# ---------------------------------------------------------------------------

class TestUnsafeMotionOrderRule:
    def test_movel_after_release_is_error(self, ur5e_profile: RobotProfile) -> None:
        prog = _program_with_skill(
            "s",
            IONode(operation=IOOperation.SET_DO, channel=0, value=False, loc=_LOC),
            MotionNode(
                motion_type=MotionType.MOVE_L,
                target=[0.1, 0.0, 0.3, 0.0, 0.0, 0.0],
                speed=0.2, acceleration=0.3, loc=_LOC,
            ),
        )
        from robotir.diagnostics.engine import DiagnosticEngine
        engine = DiagnosticEngine()
        UnsafeMotionOrderRule().check(prog, ur5e_profile, engine)
        assert engine.by_code(DiagnosticCode.SAFETY_MOVEL_AFTER_RELEASE)

    def test_wait_between_release_and_move_not_flagged(
        self, ur5e_profile: RobotProfile
    ) -> None:
        prog = _program_with_skill(
            "s",
            IONode(operation=IOOperation.SET_DO, channel=0, value=False, loc=_LOC),
            WaitNode(wait_type=WaitType.WAIT_TIME, duration=0.5, loc=_LOC),
            MotionNode(
                motion_type=MotionType.MOVE_L,
                target=[0.1, 0.0, 0.3, 0.0, 0.0, 0.0],
                speed=0.2, acceleration=0.3, loc=_LOC,
            ),
        )
        from robotir.diagnostics.engine import DiagnosticEngine
        engine = DiagnosticEngine()
        UnsafeMotionOrderRule().check(prog, ur5e_profile, engine)
        assert not engine.by_code(DiagnosticCode.SAFETY_MOVEL_AFTER_RELEASE)

    def test_gripper_close_then_movel_is_safe(self, ur5e_profile: RobotProfile) -> None:
        prog = _program_with_skill(
            "s",
            IONode(operation=IOOperation.SET_DO, channel=0, value=True, loc=_LOC),
            MotionNode(
                motion_type=MotionType.MOVE_L,
                target=[0.1, 0.0, 0.3, 0.0, 0.0, 0.0],
                speed=0.2, acceleration=0.3, loc=_LOC,
            ),
        )
        from robotir.diagnostics.engine import DiagnosticEngine
        engine = DiagnosticEngine()
        UnsafeMotionOrderRule().check(prog, ur5e_profile, engine)
        assert not engine.by_code(DiagnosticCode.SAFETY_MOVEL_AFTER_RELEASE)


# ---------------------------------------------------------------------------
# Unsafe Digital Output
# ---------------------------------------------------------------------------

class TestUnsafeDigitalOutputRule:
    def test_high_channel_warns(self, ur5e_profile: RobotProfile) -> None:
        prog = _program_with_skill(
            "s",
            IONode(operation=IOOperation.SET_DO, channel=10, value=True, loc=_LOC),
        )
        from robotir.diagnostics.engine import DiagnosticEngine
        engine = DiagnosticEngine()
        UnsafeDigitalOutputRule().check(prog, ur5e_profile, engine)
        assert engine.by_code(DiagnosticCode.SAFETY_UNSAFE_DIGITAL_OUTPUT)

    def test_normal_channel_passes(self, ur5e_profile: RobotProfile) -> None:
        prog = _program_with_skill(
            "s",
            IONode(operation=IOOperation.SET_DO, channel=0, value=True, loc=_LOC),
        )
        from robotir.diagnostics.engine import DiagnosticEngine
        engine = DiagnosticEngine()
        UnsafeDigitalOutputRule().check(prog, ur5e_profile, engine)
        assert not engine.by_code(DiagnosticCode.SAFETY_UNSAFE_DIGITAL_OUTPUT)


# ---------------------------------------------------------------------------
# SafetyVerifier integration
# ---------------------------------------------------------------------------

class TestSafetyVerifier:
    def test_clean_program_is_safe(
        self, simple_motion_program: Program, ur5e_profile: RobotProfile
    ) -> None:
        result = SafetyVerifier().verify(simple_motion_program, ur5e_profile)
        assert result.is_safe

    def test_payload_exceeded_fails(self, ur5e_profile: RobotProfile) -> None:
        prog = _program_with_skill(
            "s",
            WaitNode(wait_type=WaitType.WAIT_TIME, duration=1.0, loc=_LOC),
            metadata={"payload_kg": "10.0"},
        )
        result = SafetyVerifier().verify(prog, ur5e_profile)
        assert not result.is_safe

    def test_unsafe_motion_order_fails(self, ur5e_profile: RobotProfile) -> None:
        prog = _program_with_skill(
            "s",
            IONode(operation=IOOperation.SET_DO, channel=0, value=False, loc=_LOC),
            MotionNode(
                motion_type=MotionType.MOVE_L,
                target=[0.1, 0.0, 0.3, 0.0, 0.0, 0.0],
                speed=0.2, acceleration=0.3, loc=_LOC,
            ),
        )
        result = SafetyVerifier().verify(prog, ur5e_profile)
        assert not result.is_safe

    def test_result_str_safe(
        self, simple_motion_program: Program, ur5e_profile: RobotProfile
    ) -> None:
        result = SafetyVerifier().verify(simple_motion_program, ur5e_profile)
        assert "no issues" in str(result).lower()

    def test_custom_empty_rules(
        self, simple_motion_program: Program, ur5e_profile: RobotProfile
    ) -> None:
        result = SafetyVerifier(rules=[]).verify(simple_motion_program, ur5e_profile)
        assert result.is_safe

    def test_error_count(self, ur5e_profile: RobotProfile) -> None:
        prog = _program_with_skill(
            "s",
            WaitNode(wait_type=WaitType.WAIT_TIME, duration=1.0, loc=_LOC),
            metadata={"payload_kg": "10.0"},
        )
        result = SafetyVerifier().verify(prog, ur5e_profile)
        assert result.error_count >= 1
