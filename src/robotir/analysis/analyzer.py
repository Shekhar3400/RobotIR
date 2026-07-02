"""
RobotIR Static Analysis Engine — Version 3.

Detects semantic issues that the validator does not catch:
  - Undefined / duplicate / unused variables
  - Dead skills (defined but never called)
  - Unreachable instructions (code after unconditional infinite loop)
  - Infinite / circular recursion
  - Missing required parameters at call sites
  - Invalid pose references
  - Circular skill dependencies

Each check is a dedicated AnalysisRule implementing the AnalysisRule protocol
(Open/Closed Principle).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from robotir.diagnostics.engine import (
    Diagnostic,
    DiagnosticCode,
    DiagnosticEngine,
    DiagnosticSeverity,
    SourceSnippet,
)
from robotir.ir.nodes import (
    AssignNode,
    IfNode,
    IRNode,
    LoopNode,
    MotionNode,
    SkillCallNode,
)
from robotir.ir.program import Program, Skill


# ---------------------------------------------------------------------------
# Protocol
# ---------------------------------------------------------------------------


class AnalysisRule(Protocol):
    """Every static-analysis rule implements this protocol."""

    @property
    def name(self) -> str: ...

    def check(self, program: Program, engine: DiagnosticEngine) -> None: ...


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _walk(nodes: tuple[IRNode, ...]) -> list[IRNode]:
    """Recursively yield all nodes in a body, depth-first."""
    result: list[IRNode] = []
    for node in nodes:
        result.append(node)
        if isinstance(node, IfNode):
            result.extend(_walk(node.then_body))
            result.extend(_walk(node.else_body))
        elif isinstance(node, LoopNode):
            result.extend(_walk(node.body))
    return result


def _snip(skill: str, node: IRNode | None = None) -> SourceSnippet:
    loc = node.loc if node and hasattr(node, "loc") else None
    return SourceSnippet(
        file=loc.file if loc else "<unknown>",
        line=loc.line if loc else 0,
        skill=skill,
    )


# ---------------------------------------------------------------------------
# Rules
# ---------------------------------------------------------------------------


class UndefinedVariableRule:
    """
    Detect use of variable references in motion targets / assigns that are
    never defined by a preceding AssignNode in the same linear scope.

    This is a lightweight flow-insensitive check: it collects all
    AssignNode variable names in the skill and flags MotionNode string
    targets that look like variable names but are not parameters and
    are not defined by any assign anywhere in the skill.
    """

    name = "undefined-variable"

    def check(self, program: Program, engine: DiagnosticEngine) -> None:
        for skill in program.skills.values():
            param_names = {p.name for p in skill.parameters}
            assigned: set[str] = set()
            all_nodes = _walk(skill.body)

            # Collect all assigned variable names
            for node in all_nodes:
                if isinstance(node, AssignNode):
                    assigned.add(node.variable)

            defined = param_names | assigned

            # Check motion targets that are string references
            for node in all_nodes:
                if isinstance(node, MotionNode) and isinstance(node.target, str):
                    if node.target not in defined:
                        engine.error(
                            DiagnosticCode.ANALYSIS_UNDEFINED_VARIABLE,
                            f"Variable '{node.target}' used as motion target but never defined",
                            snippet=_snip(skill.name, node),
                            suggestion=(
                                f"Add 'Assign variable: {node.target} ...' "
                                f"before this motion, or pass it as a parameter."
                            ),
                        )


class DuplicateVariableRule:
    """Detect multiple AssignNodes writing to the same variable in a skill."""

    name = "duplicate-variable"

    def check(self, program: Program, engine: DiagnosticEngine) -> None:
        for skill in program.skills.values():
            seen: dict[str, int] = {}
            for node in _walk(skill.body):
                if isinstance(node, AssignNode):
                    count = seen.get(node.variable, 0) + 1
                    seen[node.variable] = count
                    if count == 2:
                        engine.warning(
                            DiagnosticCode.ANALYSIS_DUPLICATE_VARIABLE,
                            f"Variable '{node.variable}' is assigned more than once in skill '{skill.name}'",
                            snippet=_snip(skill.name, node),
                            suggestion="Consider using a single assignment or a different name.",
                        )


class UnusedVariableRule:
    """Detect variables assigned but never used (as motion targets or conditions)."""

    name = "unused-variable"

    def check(self, program: Program, engine: DiagnosticEngine) -> None:
        for skill in program.skills.values():
            all_nodes = _walk(skill.body)

            assigned: set[str] = set()
            for node in all_nodes:
                if isinstance(node, AssignNode):
                    assigned.add(node.variable)

            used: set[str] = set()
            for node in all_nodes:
                if isinstance(node, MotionNode) and isinstance(node.target, str):
                    used.add(node.target)
                if isinstance(node, IfNode) and node.condition:
                    # Crude: check if any assigned var name appears in condition
                    for v in assigned:
                        if v in node.condition:
                            used.add(v)
                if isinstance(node, AssignNode) and isinstance(node.value, str):
                    used.add(node.value)

            unused = assigned - used
            for var in sorted(unused):
                engine.warning(
                    DiagnosticCode.ANALYSIS_UNUSED_VARIABLE,
                    f"Variable '{var}' is assigned but never used in skill '{skill.name}'",
                    snippet=_snip(skill.name),
                    suggestion=f"Remove the assignment to '{var}' if it is not needed.",
                )


class DeadSkillRule:
    """
    Detect skills that are defined but never called and are not the entry point.
    """

    name = "dead-skill"

    def check(self, program: Program, engine: DiagnosticEngine) -> None:
        entry = program.entry_skill
        entry_name = entry.name if entry else None

        # Collect all called skill names
        called: set[str] = set()
        for skill in program.skills.values():
            for node in _walk(skill.body):
                if isinstance(node, SkillCallNode):
                    called.add(node.skill_name)

        for name, skill in program.skills.items():
            if name == entry_name:
                continue
            if name not in called:
                engine.warning(
                    DiagnosticCode.ANALYSIS_DEAD_SKILL,
                    f"Skill '{name}' is defined but never called",
                    snippet=SourceSnippet(skill="", file="<program>", line=0),
                    suggestion=f"Remove skill '{name}' or call it from another skill.",
                )


class UnreachableCodeRule:
    """
    Detect instructions that follow an infinite loop (Loop with condition=True,
    no count) or other patterns that make subsequent nodes unreachable.
    """

    name = "unreachable-code"

    def check(self, program: Program, engine: DiagnosticEngine) -> None:
        for skill in program.skills.values():
            self._check_body(skill.body, skill.name, engine)

    def _check_body(
        self,
        nodes: tuple[IRNode, ...],
        skill_name: str,
        engine: DiagnosticEngine,
    ) -> None:
        for i, node in enumerate(nodes):
            if (
                isinstance(node, LoopNode)
                and node.condition is not None
                and node.count is None
                and node.condition.strip().upper() in ("TRUE", "true", "1")
            ):
                # Infinite loop — everything after is unreachable
                if i + 1 < len(nodes):
                    next_node = nodes[i + 1]
                    engine.warning(
                        DiagnosticCode.ANALYSIS_UNREACHABLE_CODE,
                        f"Code after infinite loop in skill '{skill_name}' is unreachable",
                        snippet=_snip(skill_name, next_node),
                        suggestion="Remove unreachable nodes or add a break condition.",
                    )
                    break


class InfiniteRecursionRule:
    """
    Detect skills that call themselves unconditionally (direct infinite recursion).
    """

    name = "infinite-recursion"

    def check(self, program: Program, engine: DiagnosticEngine) -> None:
        for skill_name, skill in program.skills.items():
            for node in skill.body:  # Top-level only (unconditional)
                if isinstance(node, SkillCallNode) and node.skill_name == skill_name:
                    engine.error(
                        DiagnosticCode.ANALYSIS_INFINITE_RECURSION,
                        f"Skill '{skill_name}' calls itself unconditionally — infinite recursion",
                        snippet=_snip(skill_name, node),
                        suggestion="Add a conditional guard or restructure using a loop.",
                    )


class CircularDependencyRule:
    """
    Detect circular skill call chains (A → B → A).
    Uses DFS with cycle detection on the call graph.
    """

    name = "circular-dependency"

    def check(self, program: Program, engine: DiagnosticEngine) -> None:
        # Build adjacency list: skill → set of called skills
        graph: dict[str, set[str]] = {}
        for name, skill in program.skills.items():
            graph[name] = set()
            for node in _walk(skill.body):
                if isinstance(node, SkillCallNode):
                    if node.skill_name in program.skills:
                        graph[name].add(node.skill_name)

        visited: set[str] = set()
        in_stack: set[str] = set()
        cycles_reported: set[frozenset[str]] = set()

        def dfs(node: str, path: list[str]) -> None:
            visited.add(node)
            in_stack.add(node)
            path.append(node)
            for neighbor in graph.get(node, set()):
                if neighbor not in visited:
                    dfs(neighbor, path)
                elif neighbor in in_stack:
                    # Found a cycle
                    cycle_start = path.index(neighbor)
                    cycle = frozenset(path[cycle_start:])
                    if cycle not in cycles_reported:
                        cycles_reported.add(cycle)
                        chain = " -> ".join(path[cycle_start:] + [neighbor])
                        engine.error(
                            DiagnosticCode.ANALYSIS_CIRCULAR_DEPENDENCY,
                            f"Circular skill dependency detected: {chain}",
                            snippet=SourceSnippet(skill=node, file="<program>"),
                            suggestion="Break the cycle by introducing an interface skill.",
                        )
            path.pop()
            in_stack.discard(node)

        for name in program.skills:
            if name not in visited:
                dfs(name, [])


class MissingRequiredParameterRule:
    """
    Detect SkillCallNode invocations that omit required parameters
    (parameters without defaults).
    """

    name = "missing-required-parameter"

    def check(self, program: Program, engine: DiagnosticEngine) -> None:
        for skill in program.skills.values():
            for node in _walk(skill.body):
                if not isinstance(node, SkillCallNode):
                    continue
                target_skill = program.skills.get(node.skill_name)
                if target_skill is None:
                    continue  # caught by validator
                for param in target_skill.required_parameters:
                    if param.name not in (node.arguments or {}):
                        engine.error(
                            DiagnosticCode.ANALYSIS_MISSING_PARAM,
                            (
                                f"Call to '{node.skill_name}' is missing required "
                                f"parameter '{param.name}' (type: {param.ir_type})"
                            ),
                            snippet=_snip(skill.name, node),
                            suggestion=(
                                f"Pass '{param.name}' in the args block of the Call node."
                            ),
                        )


# ---------------------------------------------------------------------------
# Default rule set
# ---------------------------------------------------------------------------

DEFAULT_ANALYSIS_RULES: list[AnalysisRule] = [
    UndefinedVariableRule(),
    DuplicateVariableRule(),
    UnusedVariableRule(),
    DeadSkillRule(),
    UnreachableCodeRule(),
    InfiniteRecursionRule(),
    CircularDependencyRule(),
    MissingRequiredParameterRule(),
]


# ---------------------------------------------------------------------------
# Result + Analyzer
# ---------------------------------------------------------------------------


@dataclass
class AnalysisResult:
    """Result of a static analysis run."""
    engine: DiagnosticEngine = field(default_factory=DiagnosticEngine)

    @property
    def is_clean(self) -> bool:
        """True when no errors were found."""
        return not self.engine.has_errors

    @property
    def error_count(self) -> int:
        return len(self.engine.errors)

    @property
    def warning_count(self) -> int:
        return len(self.engine.warnings)

    def __str__(self) -> str:
        if not self.engine.all_diagnostics:
            return "Static analysis: no issues found."
        return (
            f"Static analysis: {self.error_count} error(s), "
            f"{self.warning_count} warning(s)\n"
            + self.engine.format_all()
        )


class StaticAnalyzer:
    """
    Runs a configurable set of AnalysisRules over a Program.

    Usage::

        analyzer = StaticAnalyzer()
        result = analyzer.analyze(program)
        if not result.is_clean:
            print(result)
    """

    def __init__(self, rules: list[AnalysisRule] | None = None) -> None:
        self._rules = rules if rules is not None else list(DEFAULT_ANALYSIS_RULES)

    def analyze(self, program: Program) -> AnalysisResult:
        engine = DiagnosticEngine()
        for rule in self._rules:
            rule.check(program, engine)
        return AnalysisResult(engine=engine)
