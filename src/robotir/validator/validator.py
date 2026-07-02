"""
RobotIR Semantic Validator.

The Validator runs a configurable set of ValidationRule objects against a
Program and aggregates their findings into a ValidationResult.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from robotir.ir.program import Program
from robotir.validator.rules import (
    DEFAULT_RULES,
    ValidationError,
    ValidationRule,
    ValidationSeverity,
)


@dataclass
class ValidationResult:
    """
    The outcome of a validation run.

    Attributes:
        errors:   All findings from all rules.
        program:  The program that was validated.
    """

    errors: list[ValidationError] = field(default_factory=list)
    program: Program | None = None

    @property
    def is_valid(self) -> bool:
        """True when there are no ERROR-severity findings."""
        return not any(
            e.severity == ValidationSeverity.ERROR for e in self.errors
        )

    @property
    def error_count(self) -> int:
        """Number of ERROR-severity findings."""
        return sum(1 for e in self.errors if e.severity == ValidationSeverity.ERROR)

    @property
    def warning_count(self) -> int:
        """Number of WARNING-severity findings."""
        return sum(1 for e in self.errors if e.severity == ValidationSeverity.WARNING)

    def __str__(self) -> str:
        if not self.errors:
            return "Validation passed with no issues."
        lines = [f"Validation result: {self.error_count} error(s), {self.warning_count} warning(s)"]
        for err in self.errors:
            lines.append(f"  {err}")
        return "\n".join(lines)


class Validator:
    """
    Validates a RobotIR Program against a set of rules.

    By default the full DEFAULT_RULES set is used.  Pass a custom ``rules``
    list to restrict, extend, or reorder validation behaviour.

    Usage::

        validator = Validator()
        result = validator.validate(program)
        if not result.is_valid:
            print(result)
            sys.exit(1)
    """

    def __init__(self, rules: list[ValidationRule] | None = None) -> None:
        self._rules: list[ValidationRule] = rules if rules is not None else list(DEFAULT_RULES)

    def add_rule(self, rule: ValidationRule) -> None:
        """Append a validation rule to the end of the rule list."""
        self._rules.append(rule)

    def validate(self, program: Program) -> ValidationResult:
        """
        Run all configured rules against *program*.

        Returns:
            A ValidationResult collecting all findings.
        """
        all_errors: list[ValidationError] = []
        for rule in self._rules:
            findings = rule.check(program)
            all_errors.extend(findings)

        return ValidationResult(errors=all_errors, program=program)
