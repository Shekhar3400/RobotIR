"""
Golden file / snapshot tests — Version 2.

Ensures the generated output for canonical examples does not change
unexpectedly between commits.

Golden files live in tests/golden/.
To regenerate all golden files, run:
    py -m pytest tests/test_golden.py --update-golden

The --update-golden flag is implemented via a custom pytest option below.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import robotir.backend.rapid.backend  # noqa: F401
import robotir.backend.ur.backend  # noqa: F401
from robotir.capability.profile import RobotProfile
from robotir.compiler import Compiler, CompilerOptions

_GOLDEN_DIR = Path(__file__).parent / "golden"
_EXAMPLES = Path(__file__).parent.parent / "examples"
_PROFILES = Path(__file__).parent.parent / "src" / "robotir" / "capability" / "profiles"


def pytest_addoption(parser: pytest.Parser) -> None:  # type: ignore[name-defined]
    # Defined in conftest.py — this stub prevents duplicate definition errors
    pass


@pytest.fixture()
def update_golden(request: pytest.FixtureRequest) -> bool:
    return bool(request.config.getoption("--update-golden", default=False))


@pytest.fixture()
def ur5e_profile() -> RobotProfile:
    return RobotProfile.from_yaml_file(_PROFILES / "ur5e.yaml")


@pytest.fixture()
def irb2600_profile() -> RobotProfile:
    return RobotProfile.from_yaml_file(_PROFILES / "irb2600.yaml")


def _strip_timestamp(source: str) -> str:
    """Remove the timestamp so golden files are stable."""
    return re.sub(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", "TIMESTAMP", source)


def _compare_or_update(
    golden_path: Path, actual: str, update: bool
) -> None:
    actual_stable = _strip_timestamp(actual)
    if update:
        _GOLDEN_DIR.mkdir(parents=True, exist_ok=True)
        golden_path.write_text(actual_stable, encoding="utf-8")
        pytest.skip(f"Golden file updated: {golden_path.name}")
    else:
        if not golden_path.exists():
            pytest.fail(
                f"Golden file missing: {golden_path}\n"
                f"Run with --update-golden to create it."
            )
        expected = golden_path.read_text(encoding="utf-8")
        assert actual_stable == expected, (
            f"Output does not match golden file {golden_path.name}.\n"
            f"Run with --update-golden to refresh it."
        )


# ---------------------------------------------------------------------------
# Pick-and-place golden files
# ---------------------------------------------------------------------------

class TestPickAndPlaceGolden:
    def test_urscript_golden(
        self,
        update_golden: bool,
        ur5e_profile: RobotProfile,
    ) -> None:
        compiler = Compiler()
        result = compiler.compile_file(
            _EXAMPLES / "pick_and_place.robotir.yaml",
            CompilerOptions(backend="urscript", profile=ur5e_profile),
        )
        assert result.success, result.error_message
        _compare_or_update(
            _GOLDEN_DIR / "pick_and_place.urscript.golden",
            result.source_code,
            update_golden,
        )

    def test_rapid_golden(
        self,
        update_golden: bool,
        irb2600_profile: RobotProfile,
    ) -> None:
        compiler = Compiler()
        result = compiler.compile_file(
            _EXAMPLES / "pick_and_place.robotir.yaml",
            CompilerOptions(backend="rapid", profile=irb2600_profile),
        )
        assert result.success, result.error_message
        _compare_or_update(
            _GOLDEN_DIR / "pick_and_place.rapid.golden",
            result.source_code,
            update_golden,
        )


# ---------------------------------------------------------------------------
# Welding seam golden files
# ---------------------------------------------------------------------------

class TestWeldingSeamGolden:
    def test_urscript_golden(
        self,
        update_golden: bool,
        ur5e_profile: RobotProfile,
    ) -> None:
        compiler = Compiler()
        result = compiler.compile_file(
            _EXAMPLES / "welding_seam.robotir.yaml",
            CompilerOptions(backend="urscript", profile=ur5e_profile),
        )
        assert result.success, result.error_message
        _compare_or_update(
            _GOLDEN_DIR / "welding_seam.urscript.golden",
            result.source_code,
            update_golden,
        )

    def test_rapid_golden(
        self,
        update_golden: bool,
        irb2600_profile: RobotProfile,
    ) -> None:
        compiler = Compiler()
        result = compiler.compile_file(
            _EXAMPLES / "welding_seam.robotir.yaml",
            CompilerOptions(backend="rapid", profile=irb2600_profile),
        )
        assert result.success, result.error_message
        _compare_or_update(
            _GOLDEN_DIR / "welding_seam.rapid.golden",
            result.source_code,
            update_golden,
        )
