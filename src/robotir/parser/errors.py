"""
Parser error types for RobotIR.

All parsing failures raise ParseError, which carries a structured error code
and source location for precise diagnostics.
"""

from __future__ import annotations

from enum import Enum, auto


class ParseErrorCode(Enum):
    """Enumeration of all parse-time error categories."""

    INVALID_YAML = auto()
    MISSING_FIELD = auto()
    UNKNOWN_FIELD = auto()
    INVALID_VERSION = auto()
    INVALID_NODE_TYPE = auto()
    INVALID_MOTION_TYPE = auto()
    INVALID_IO_OPERATION = auto()
    INVALID_WAIT_TYPE = auto()
    INVALID_TYPE_NAME = auto()
    INVALID_VALUE = auto()
    DUPLICATE_SKILL = auto()
    EMPTY_BODY = auto()
    IO_ERROR = auto()


class ParseError(Exception):
    """
    Raised when the RobotIR YAML parser encounters an unrecoverable error.

    Attributes:
        code:     Structured error category.
        message:  Human-readable description.
        file:     Source file path (if available).
        line:     1-based line number (if available).
    """

    def __init__(
        self,
        code: ParseErrorCode,
        message: str,
        file: str = "<unknown>",
        line: int = 0,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.file = file
        self.line = line

    def __str__(self) -> str:
        loc = f"{self.file}:{self.line}" if self.line else self.file
        return f"[{self.code.name}] {loc}: {self.args[0]}"
