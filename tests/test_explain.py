"""Tests for the RobotIR Compiler Explorer (explain) — Version 4."""
from __future__ import annotations
from pathlib import Path
import pytest
import robotir.backend.ur.backend  # noqa: F401
from robotir.capability.profile import RobotProfile
from robotir.explain.explainer import CompilerExplainer, ExplainResult

_PROFILES = Path(__file__).parent.parent / "src" / "robotir" / "capability" / "profiles"
_EXAMPLES = Path(__file__).parent.parent / "examples"

_SIMPLE = """\
robotir_version: "0.1"
metadata:
  name: ExplainTest
skills:
  - name: go
    entry: true
    body:
      - type: Comment
        text: Move home
      - type: MoveJ
        target: [0.0, -1.5708, 1.5708, -1.5708, -1.5708, 0.0]
        speed: 0.4
        acceleration: 0.4
"""

@pytest.fixture()
def ur5e() -> RobotProfile:
    return RobotProfile.from_yaml_file(_PROFILES / "ur5e.yaml")

@pytest.fixture()
def explainer(ur5e) -> CompilerExplainer:
    return CompilerExplainer(profile=ur5e, backend="urscript")

class TestExplainResult:
    def test_format_contains_sections(self) -> None:
        r = ExplainResult(source_yaml="yaml", ast_tree="tree",
                          generated_code="code", success=True)
        text = r.format()
        assert "SOURCE" in text
        assert "AST" in text
        assert "GENERATED" in text

    def test_format_contains_source(self) -> None:
        r = ExplainResult(source_yaml="my_yaml_content", success=True)
        assert "my_yaml_content" in r.format()

    def test_to_markdown_has_headers(self) -> None:
        r = ExplainResult(source_yaml="yaml", generated_code="code", success=True)
        md = r.to_markdown()
        assert "# RobotIR Compiler Explorer" in md
        assert "## Source" in md
        assert "## Generated Code" in md

    def test_to_markdown_yaml_in_code_block(self) -> None:
        r = ExplainResult(source_yaml="my_yaml", success=True)
        md = r.to_markdown()
        assert "```yaml" in md
        assert "my_yaml" in md

    def test_to_markdown_pipeline(self) -> None:
        r = ExplainResult(pipeline_mermaid="flowchart TD\n  A-->B", success=True)
        md = r.to_markdown()
        assert "```mermaid" in md

class TestCompilerExplainer:
    def test_explain_string_success(self, explainer: CompilerExplainer) -> None:
        result = explainer.explain_string(_SIMPLE)
        assert result.success

    def test_explain_source_yaml_preserved(self, explainer: CompilerExplainer) -> None:
        result = explainer.explain_string(_SIMPLE)
        assert result.source_yaml == _SIMPLE

    def test_explain_ast_tree_populated(self, explainer: CompilerExplainer) -> None:
        result = explainer.explain_string(_SIMPLE)
        assert "ExplainTest" in result.ast_tree or "go" in result.ast_tree

    def test_explain_generated_code_nonempty(self, explainer: CompilerExplainer) -> None:
        result = explainer.explain_string(_SIMPLE)
        assert len(result.generated_code) > 0

    def test_explain_generated_contains_movej(self, explainer: CompilerExplainer) -> None:
        result = explainer.explain_string(_SIMPLE)
        assert "movej(" in result.generated_code

    def test_explain_metrics_nonempty(self, explainer: CompilerExplainer) -> None:
        result = explainer.explain_string(_SIMPLE)
        assert len(result.metrics_text) > 0

    def test_explain_call_graph_mermaid(self, explainer: CompilerExplainer) -> None:
        result = explainer.explain_string(_SIMPLE)
        assert "flowchart" in result.call_graph_mermaid or "graph" in result.call_graph_mermaid

    def test_explain_pipeline_mermaid(self, explainer: CompilerExplainer) -> None:
        result = explainer.explain_string(_SIMPLE)
        assert "Parser" in result.pipeline_mermaid

    def test_explain_invalid_yaml_not_success(self, explainer: CompilerExplainer) -> None:
        result = explainer.explain_string("}{bad yaml")
        assert not result.success

    def test_explain_file(self, explainer: CompilerExplainer) -> None:
        result = explainer.explain_file(_EXAMPLES / "pick_and_place.robotir.yaml")
        assert result.success
        assert "pick_and_place" in result.ast_tree

    def test_explain_format_full(self, explainer: CompilerExplainer) -> None:
        result = explainer.explain_string(_SIMPLE)
        full = result.format()
        assert len(full) > 200

    def test_explain_markdown_full(self, explainer: CompilerExplainer) -> None:
        result = explainer.explain_string(_SIMPLE)
        md = result.to_markdown()
        assert "movej" in md.lower() or "MoveJ" in md

    def test_explain_optimization_summary(self, explainer: CompilerExplainer) -> None:
        result = explainer.explain_string(_SIMPLE)
        # optimization_summary may be empty for a tiny program — just check it's a string
        assert isinstance(result.optimization_summary, str)

    def test_explain_diagnostics_clean(self, explainer: CompilerExplainer) -> None:
        result = explainer.explain_string(_SIMPLE)
        # clean program should have no error diagnostics in text
        assert "ERROR" not in result.diagnostics_text
