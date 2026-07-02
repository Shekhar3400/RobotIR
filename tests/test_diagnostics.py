"""
Tests for the RobotIR Diagnostics Engine — Version 3.
"""

from __future__ import annotations

import pytest

from robotir.diagnostics.engine import (
    Diagnostic,
    DiagnosticCode,
    DiagnosticEngine,
    DiagnosticSeverity,
    SourceSnippet,
)


class TestSourceSnippet:
    def test_format_with_file_and_line(self) -> None:
        snip = SourceSnippet(file="pick.yaml", line=12, skill="pick_part")
        text = snip.format()
        assert "pick.yaml:12" in text
        assert "pick_part" in text

    def test_format_with_source_text(self) -> None:
        snip = SourceSnippet(file="f.yaml", line=5, text="  target: pick_pose")
        text = snip.format()
        assert "target: pick_pose" in text

    def test_format_with_caret(self) -> None:
        snip = SourceSnippet(file="f.yaml", line=5, text="bad_value", caret_col=3)
        text = snip.format()
        assert "^" in text

    def test_format_unknown_file(self) -> None:
        snip = SourceSnippet()
        text = snip.format()
        assert "unknown" in text


class TestDiagnostic:
    def test_error_is_error(self) -> None:
        d = Diagnostic(
            code=DiagnosticCode.SAFETY_PAYLOAD_EXCEEDED,
            severity=DiagnosticSeverity.ERROR,
            message="Payload exceeded",
        )
        assert d.is_error
        assert not d.is_warning

    def test_warning_is_warning(self) -> None:
        d = Diagnostic(
            code=DiagnosticCode.ANALYSIS_UNUSED_VARIABLE,
            severity=DiagnosticSeverity.WARNING,
            message="Unused variable",
        )
        assert d.is_warning
        assert not d.is_error

    def test_format_contains_code(self) -> None:
        d = Diagnostic(
            code=DiagnosticCode.SAFETY_PAYLOAD_EXCEEDED,
            severity=DiagnosticSeverity.ERROR,
            message="Payload exceeded",
        )
        text = d.format()
        assert "RIR3001" in text
        assert "ERROR" in text
        assert "Payload exceeded" in text

    def test_format_includes_suggestion(self) -> None:
        d = Diagnostic(
            code=DiagnosticCode.SAFETY_PAYLOAD_EXCEEDED,
            severity=DiagnosticSeverity.ERROR,
            message="Payload exceeded",
            suggestion="Use a heavier robot.",
        )
        text = d.format()
        assert "help:" in text
        assert "heavier robot" in text

    def test_format_includes_notes(self) -> None:
        d = Diagnostic(
            code=DiagnosticCode.SAFETY_PAYLOAD_EXCEEDED,
            severity=DiagnosticSeverity.ERROR,
            message="Payload exceeded",
            notes=["Max payload is 5 kg"],
        )
        text = d.format()
        assert "note:" in text
        assert "5 kg" in text

    def test_str_delegates_to_format(self) -> None:
        d = Diagnostic(
            code=DiagnosticCode.ANALYSIS_DEAD_SKILL,
            severity=DiagnosticSeverity.WARNING,
            message="Dead skill",
        )
        assert str(d) == d.format()


class TestDiagnosticEngine:
    def test_empty_engine_no_errors(self) -> None:
        engine = DiagnosticEngine()
        assert not engine.has_errors
        assert len(engine) == 0

    def test_emit_error(self) -> None:
        engine = DiagnosticEngine()
        engine.error(DiagnosticCode.SAFETY_PAYLOAD_EXCEEDED, "Too heavy")
        assert engine.has_errors
        assert len(engine.errors) == 1

    def test_emit_warning_no_error(self) -> None:
        engine = DiagnosticEngine()
        engine.warning(DiagnosticCode.ANALYSIS_UNUSED_VARIABLE, "Unused x")
        assert not engine.has_errors
        assert len(engine.warnings) == 1

    def test_emit_info(self) -> None:
        engine = DiagnosticEngine()
        engine.info(DiagnosticCode.CAPABILITY_INFERRED, "Inferred: GRIPPER")
        assert not engine.has_errors
        assert len(engine) == 1

    def test_by_code(self) -> None:
        engine = DiagnosticEngine()
        engine.error(DiagnosticCode.SAFETY_PAYLOAD_EXCEEDED, "Msg1")
        engine.warning(DiagnosticCode.ANALYSIS_UNUSED_VARIABLE, "Msg2")
        found = engine.by_code(DiagnosticCode.SAFETY_PAYLOAD_EXCEEDED)
        assert len(found) == 1
        assert found[0].message == "Msg1"

    def test_by_skill(self) -> None:
        engine = DiagnosticEngine()
        engine.error(
            DiagnosticCode.SAFETY_PAYLOAD_EXCEEDED, "Msg",
            snippet=SourceSnippet(skill="pick_skill"),
        )
        found = engine.by_skill("pick_skill")
        assert len(found) == 1

    def test_summary(self) -> None:
        engine = DiagnosticEngine()
        engine.error(DiagnosticCode.SAFETY_PAYLOAD_EXCEEDED, "e")
        engine.warning(DiagnosticCode.ANALYSIS_UNUSED_VARIABLE, "w")
        s = engine.summary()
        assert "1 error" in s
        assert "1 warning" in s

    def test_format_all_no_diagnostics(self) -> None:
        engine = DiagnosticEngine()
        text = engine.format_all()
        assert "No diagnostics" in text

    def test_format_all_multiple(self) -> None:
        engine = DiagnosticEngine()
        engine.error(DiagnosticCode.SAFETY_PAYLOAD_EXCEEDED, "Heavy")
        engine.warning(DiagnosticCode.ANALYSIS_DEAD_SKILL, "Dead")
        text = engine.format_all()
        assert "Heavy" in text
        assert "Dead" in text

    def test_iter(self) -> None:
        engine = DiagnosticEngine()
        engine.error(DiagnosticCode.SAFETY_PAYLOAD_EXCEEDED, "e")
        diags = list(engine)
        assert len(diags) == 1

    def test_all_diagnostics(self) -> None:
        engine = DiagnosticEngine()
        engine.error(DiagnosticCode.SAFETY_PAYLOAD_EXCEEDED, "e")
        engine.info(DiagnosticCode.CAPABILITY_INFERRED, "i")
        assert len(engine.all_diagnostics) == 2
