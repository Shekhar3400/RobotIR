"""
Compiler integration tests — Version 2.

Tests the end-to-end Compiler class: YAML → CompilerResult.
Verifies the full pipeline including all stages.
"""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

import robotir.backend.rapid.backend  # noqa: F401
import robotir.backend.ur.backend  # noqa: F401
from robotir.capability.profile import RobotProfile
from robotir.compiler import Compiler, CompilerOptions

_EXAMPLES = Path(__file__).parent.parent / "examples"
_PROFILES = Path(__file__).parent.parent / "src" / "robotir" / "capability" / "profiles"


@pytest.fixture()
def ur5e_profile() -> RobotProfile:
    return RobotProfile.from_yaml_file(_PROFILES / "ur5e.yaml")


@pytest.fixture()
def irb2600_profile() -> RobotProfile:
    return RobotProfile.from_yaml_file(_PROFILES / "irb2600.yaml")


@pytest.fixture()
def compiler() -> Compiler:
    return Compiler()


_MINIMAL_YAML = textwrap.dedent("""\
    robotir_version: "0.1"
    metadata:
      name: IntegrationTest
    skills:
      - name: go_home
        entry: true
        body:
          - type: MoveJ
            target: [0.0, -1.5708, 1.5708, -1.5708, -1.5708, 0.0]
            speed: 0.4
            acceleration: 0.4
""")

_MULTI_SKILL_YAML = textwrap.dedent("""\
    robotir_version: "0.1"
    metadata:
      name: MultiSkillIntegration
    entry_point: main
    skills:
      - name: open_gripper
        body:
          - type: SetDO
            channel: 0
            value: false
          - type: WaitTime
            duration: 0.2
      - name: main
        entry: true
        body:
          - type: Call
            skill: open_gripper
          - type: MoveJ
            target: [0.0, -1.5708, 1.5708, -1.5708, -1.5708, 0.0]
            speed: 0.5
            acceleration: 0.5
""")


# ---------------------------------------------------------------------------
# Compiler pipeline — URScript
# ---------------------------------------------------------------------------

class TestCompilerURScript:
    def test_compile_string_success(
        self, compiler: Compiler, ur5e_profile: RobotProfile
    ) -> None:
        opts = CompilerOptions(backend="urscript", profile=ur5e_profile)
        result = compiler.compile_string(_MINIMAL_YAML, opts)
        assert result.success
        assert result.source_code != ""

    def test_compile_file_success(
        self, compiler: Compiler, ur5e_profile: RobotProfile
    ) -> None:
        opts = CompilerOptions(backend="urscript", profile=ur5e_profile)
        result = compiler.compile_file(_EXAMPLES / "pick_and_place.robotir.yaml", opts)
        assert result.success

    def test_result_has_validation(
        self, compiler: Compiler, ur5e_profile: RobotProfile
    ) -> None:
        opts = CompilerOptions(backend="urscript", profile=ur5e_profile)
        result = compiler.compile_string(_MINIMAL_YAML, opts)
        assert result.validation is not None

    def test_result_has_capability(
        self, compiler: Compiler, ur5e_profile: RobotProfile
    ) -> None:
        opts = CompilerOptions(backend="urscript", profile=ur5e_profile)
        result = compiler.compile_string(_MINIMAL_YAML, opts)
        assert result.capability is not None

    def test_result_has_optimisation(
        self, compiler: Compiler, ur5e_profile: RobotProfile
    ) -> None:
        opts = CompilerOptions(backend="urscript", profile=ur5e_profile)
        result = compiler.compile_string(_MINIMAL_YAML, opts)
        assert result.optimisation is not None

    def test_urscript_content(
        self, compiler: Compiler, ur5e_profile: RobotProfile
    ) -> None:
        opts = CompilerOptions(backend="urscript", profile=ur5e_profile)
        result = compiler.compile_string(_MINIMAL_YAML, opts)
        assert "def go_home(" in result.source_code
        assert "movej(" in result.source_code

    def test_multi_skill_urscript(
        self, compiler: Compiler, ur5e_profile: RobotProfile
    ) -> None:
        opts = CompilerOptions(backend="urscript", profile=ur5e_profile)
        result = compiler.compile_string(_MULTI_SKILL_YAML, opts)
        assert result.success
        assert "def open_gripper(" in result.source_code
        assert "def main(" in result.source_code


# ---------------------------------------------------------------------------
# Compiler pipeline — RAPID
# ---------------------------------------------------------------------------

class TestCompilerRAPID:
    def test_compile_string_success(
        self, compiler: Compiler, irb2600_profile: RobotProfile
    ) -> None:
        opts = CompilerOptions(backend="rapid", profile=irb2600_profile)
        result = compiler.compile_string(_MINIMAL_YAML, opts)
        assert result.success
        assert result.source_code != ""

    def test_rapid_content(
        self, compiler: Compiler, irb2600_profile: RobotProfile
    ) -> None:
        opts = CompilerOptions(backend="rapid", profile=irb2600_profile)
        result = compiler.compile_string(_MINIMAL_YAML, opts)
        assert "MODULE" in result.source_code
        assert "MoveAbsJ" in result.source_code
        assert "ENDMODULE" in result.source_code

    def test_multi_skill_rapid(
        self, compiler: Compiler, irb2600_profile: RobotProfile
    ) -> None:
        opts = CompilerOptions(backend="rapid", profile=irb2600_profile)
        result = compiler.compile_string(_MULTI_SKILL_YAML, opts)
        assert result.success
        assert "PROC open_gripper(" in result.source_code
        assert "PROC main(" in result.source_code


# ---------------------------------------------------------------------------
# Same source, different backend — hardware independence proof
# ---------------------------------------------------------------------------

class TestHardwareIndependence:
    """
    The core proof: identical RobotIR input, two different outputs.
    """

    def test_same_yaml_compiles_to_both(
        self,
        compiler: Compiler,
        ur5e_profile: RobotProfile,
        irb2600_profile: RobotProfile,
    ) -> None:
        ur_opts = CompilerOptions(backend="urscript", profile=ur5e_profile)
        rap_opts = CompilerOptions(backend="rapid", profile=irb2600_profile)

        ur_result = compiler.compile_string(_MULTI_SKILL_YAML, ur_opts)
        rap_result = compiler.compile_string(_MULTI_SKILL_YAML, rap_opts)

        assert ur_result.success, f"URScript failed: {ur_result.error_message}"
        assert rap_result.success, f"RAPID failed: {rap_result.error_message}"

    def test_pick_and_place_compiles_to_both(
        self,
        compiler: Compiler,
        ur5e_profile: RobotProfile,
        irb2600_profile: RobotProfile,
    ) -> None:
        yaml_path = _EXAMPLES / "pick_and_place.robotir.yaml"

        ur_result = compiler.compile_file(
            yaml_path, CompilerOptions(backend="urscript", profile=ur5e_profile)
        )
        rap_result = compiler.compile_file(
            yaml_path, CompilerOptions(backend="rapid", profile=irb2600_profile)
        )

        assert ur_result.success, f"URScript failed: {ur_result.error_message}"
        assert rap_result.success, f"RAPID failed: {rap_result.error_message}"

    def test_source_files_differ(
        self,
        compiler: Compiler,
        ur5e_profile: RobotProfile,
        irb2600_profile: RobotProfile,
    ) -> None:
        ur_result = compiler.compile_string(
            _MINIMAL_YAML, CompilerOptions(backend="urscript", profile=ur5e_profile)
        )
        rap_result = compiler.compile_string(
            _MINIMAL_YAML, CompilerOptions(backend="rapid", profile=irb2600_profile)
        )
        assert ur_result.source_code != rap_result.source_code


# ---------------------------------------------------------------------------
# Error handling
# ---------------------------------------------------------------------------

class TestCompilerErrors:
    def test_invalid_yaml_fails_gracefully(
        self, compiler: Compiler, ur5e_profile: RobotProfile
    ) -> None:
        opts = CompilerOptions(backend="urscript", profile=ur5e_profile)
        result = compiler.compile_string("}{invalid yaml", opts)
        assert not result.success
        assert result.error_message != ""

    def test_unknown_backend_fails(
        self, compiler: Compiler, ur5e_profile: RobotProfile
    ) -> None:
        opts = CompilerOptions(backend="nonexistent_backend", profile=ur5e_profile)
        result = compiler.compile_string(_MINIMAL_YAML, opts)
        assert not result.success
        assert "nonexistent_backend" in result.error_message

    def test_missing_profile_fails(self, compiler: Compiler) -> None:
        opts = CompilerOptions(backend="urscript", profile=None)
        result = compiler.compile_string(_MINIMAL_YAML, opts)
        assert not result.success

    def test_skip_validation(
        self, compiler: Compiler, ur5e_profile: RobotProfile
    ) -> None:
        opts = CompilerOptions(
            backend="urscript", profile=ur5e_profile, validate=False
        )
        result = compiler.compile_string(_MINIMAL_YAML, opts)
        assert result.validation is None
        assert result.success

    def test_skip_optimization(
        self, compiler: Compiler, ur5e_profile: RobotProfile
    ) -> None:
        opts = CompilerOptions(
            backend="urscript", profile=ur5e_profile, optimize=False
        )
        result = compiler.compile_string(_MINIMAL_YAML, opts)
        assert result.optimisation is None
        assert result.success


# ---------------------------------------------------------------------------
# Compiler context diagnostics
# ---------------------------------------------------------------------------

class TestCompilerContext:
    def test_context_attached_to_result(
        self, compiler: Compiler, ur5e_profile: RobotProfile
    ) -> None:
        opts = CompilerOptions(backend="urscript", profile=ur5e_profile)
        result = compiler.compile_string(_MINIMAL_YAML, opts)
        assert result.compilation is not None
        assert result.compilation.context is not None

    def test_no_errors_on_valid_program(
        self, compiler: Compiler, ur5e_profile: RobotProfile
    ) -> None:
        opts = CompilerOptions(backend="urscript", profile=ur5e_profile)
        result = compiler.compile_string(_MINIMAL_YAML, opts)
        ctx = result.compilation.context
        assert not ctx.has_errors
