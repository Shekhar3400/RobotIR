"""
RobotIR YAML Parser.

Reads a .robotir.yaml file and produces a fully-typed Program IR.

Supported node keywords (case-sensitive):
    MoveJ, MoveL, MoveC      — motion
    SetDO, SetAO, WaitDI,
    ReadDI                   — I/O
    WaitTime, WaitCondition  — waits
    Call                     — skill invocation
    If                       — conditional
    Loop                     — iteration
    Assign                   — variable assignment
    Comment                  — annotation
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

from robotir.ir.nodes import (
    AssignNode,
    CommentNode,
    IONode,
    IOOperation,
    IfNode,
    IRNode,
    LoopNode,
    MotionNode,
    MotionType,
    SkillCallNode,
    SourceLocation,
    WaitNode,
    WaitType,
)
from robotir.ir.program import Parameter, Program, ProgramMetadata, Skill
from robotir.ir.types import resolve_type
from robotir.parser.errors import ParseError, ParseErrorCode

_SUPPORTED_VERSIONS = {"0.1"}

# Map YAML keyword → MotionType
_MOTION_TYPE_MAP: dict[str, MotionType] = {
    "MoveJ": MotionType.MOVE_J,
    "MoveL": MotionType.MOVE_L,
    "MoveC": MotionType.MOVE_C,
}

# Map YAML keyword → IOOperation
_IO_OP_MAP: dict[str, IOOperation] = {
    "SetDO": IOOperation.SET_DO,
    "SetAO": IOOperation.SET_AO,
    "WaitDI": IOOperation.WAIT_DI,
    "ReadDI": IOOperation.READ_DI,
}

# Map YAML keyword → WaitType
_WAIT_TYPE_MAP: dict[str, WaitType] = {
    "WaitTime": WaitType.WAIT_TIME,
    "WaitCondition": WaitType.WAIT_CONDITION,
}


class YAMLParser:
    """
    Parses a .robotir.yaml source file into a ``Program`` IR.

    Usage::

        parser = YAMLParser()
        program = parser.parse_file("pick_and_place.robotir.yaml")

    The parser is stateless between calls; a single instance may be reused.
    """

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def parse_file(self, path: str | Path) -> Program:
        """
        Parse a RobotIR YAML file from disk.

        Args:
            path: Filesystem path to the .robotir.yaml file.

        Returns:
            A fully-constructed ``Program``.

        Raises:
            ParseError: If the file cannot be read or parsed.
        """
        path = Path(path)
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise ParseError(
                ParseErrorCode.IO_ERROR,
                f"Cannot read file: {exc}",
                file=str(path),
            ) from exc
        return self.parse_string(text, source_file=str(path))

    def parse_string(self, text: str, source_file: str = "<string>") -> Program:
        """
        Parse a RobotIR YAML string.

        Args:
            text:        Raw YAML content.
            source_file: Logical file name for error messages.

        Returns:
            A fully-constructed ``Program``.

        Raises:
            ParseError: On any structural or semantic parse error.
        """
        try:
            raw = yaml.safe_load(text)
        except yaml.YAMLError as exc:
            raise ParseError(
                ParseErrorCode.INVALID_YAML,
                f"YAML parse error: {exc}",
                file=source_file,
            ) from exc

        if not isinstance(raw, dict):
            raise ParseError(
                ParseErrorCode.INVALID_YAML,
                "Top-level document must be a YAML mapping",
                file=source_file,
            )

        return self._parse_program(raw, source_file)

    # ------------------------------------------------------------------
    # Internal: program-level
    # ------------------------------------------------------------------

    def _parse_program(self, doc: dict[str, Any], source_file: str) -> Program:
        # robotir_version
        raw_version = doc.get("robotir_version")
        if raw_version is None:
            raise ParseError(
                ParseErrorCode.MISSING_FIELD,
                "Missing required field 'robotir_version'",
                file=source_file,
            )
        version = str(raw_version)
        if version not in _SUPPORTED_VERSIONS:
            raise ParseError(
                ParseErrorCode.INVALID_VERSION,
                f"Unsupported robotir_version '{version}'. "
                f"Supported: {sorted(_SUPPORTED_VERSIONS)}",
                file=source_file,
            )

        # metadata (optional)
        metadata = self._parse_metadata(doc.get("metadata", {}))

        # entry_point (optional)
        entry_point: str | None = doc.get("entry_point")

        # skills (required)
        raw_skills = doc.get("skills")
        if not raw_skills:
            raise ParseError(
                ParseErrorCode.MISSING_FIELD,
                "Missing required field 'skills'",
                file=source_file,
            )
        if not isinstance(raw_skills, list):
            raise ParseError(
                ParseErrorCode.INVALID_YAML,
                "'skills' must be a YAML sequence",
                file=source_file,
            )

        skills: dict[str, Skill] = {}
        for raw_skill in raw_skills:
            skill = self._parse_skill(raw_skill, source_file)
            if skill.name in skills:
                raise ParseError(
                    ParseErrorCode.DUPLICATE_SKILL,
                    f"Duplicate skill name '{skill.name}'",
                    file=source_file,
                )
            skills[skill.name] = skill

        return Program(
            robotir_version=version,
            skills=skills,
            entry_point=entry_point,
            metadata=metadata,
        )

    def _parse_metadata(self, raw: Any) -> ProgramMetadata:
        if not isinstance(raw, dict):
            return ProgramMetadata()
        return ProgramMetadata(
            name=str(raw.get("name", "")),
            author=str(raw.get("author", "")),
            description=str(raw.get("description", "")),
            version=str(raw.get("version", "0.1.0")),
            tags=tuple(str(t) for t in raw.get("tags", [])),
        )

    # ------------------------------------------------------------------
    # Internal: skill-level
    # ------------------------------------------------------------------

    def _parse_skill(self, raw: Any, source_file: str) -> Skill:
        if not isinstance(raw, dict):
            raise ParseError(
                ParseErrorCode.INVALID_YAML,
                f"Each skill must be a YAML mapping, got {type(raw).__name__}",
                file=source_file,
            )

        name = raw.get("name")
        if not name:
            raise ParseError(
                ParseErrorCode.MISSING_FIELD,
                "Skill is missing required field 'name'",
                file=source_file,
            )
        name = str(name)

        # parameters
        params: list[Parameter] = []
        for raw_param in raw.get("parameters", []):
            params.append(self._parse_parameter(raw_param, source_file, skill=name))

        # body
        raw_body = raw.get("body", [])
        if not isinstance(raw_body, list):
            raise ParseError(
                ParseErrorCode.INVALID_YAML,
                f"Skill '{name}': 'body' must be a YAML sequence",
                file=source_file,
            )

        body = self._parse_body(raw_body, source_file, skill=name)

        # metadata
        meta: dict[str, str] = {}
        for k, v in raw.get("metadata", {}).items():
            meta[str(k)] = str(v)

        entry = bool(raw.get("entry", False))

        return Skill(
            name=name,
            parameters=tuple(params),
            body=tuple(body),
            metadata=meta,
            entry=entry,
        )

    def _parse_parameter(
        self, raw: Any, source_file: str, skill: str
    ) -> Parameter:
        if not isinstance(raw, dict):
            raise ParseError(
                ParseErrorCode.INVALID_YAML,
                f"Skill '{skill}': each parameter must be a YAML mapping",
                file=source_file,
            )
        name = raw.get("name")
        if not name:
            raise ParseError(
                ParseErrorCode.MISSING_FIELD,
                f"Skill '{skill}': parameter missing 'name'",
                file=source_file,
            )
        type_name = raw.get("type")
        if not type_name:
            raise ParseError(
                ParseErrorCode.MISSING_FIELD,
                f"Skill '{skill}', parameter '{name}': missing 'type'",
                file=source_file,
            )
        ir_type = resolve_type(str(type_name))
        if ir_type is None:
            raise ParseError(
                ParseErrorCode.INVALID_TYPE_NAME,
                f"Skill '{skill}', parameter '{name}': unknown type '{type_name}'",
                file=source_file,
            )
        return Parameter(
            name=str(name),
            ir_type=ir_type,
            default=raw.get("default"),
            description=raw.get("description"),
        )

    # ------------------------------------------------------------------
    # Internal: node parsing
    # ------------------------------------------------------------------

    def _parse_body(
        self, raw_body: list[Any], source_file: str, skill: str
    ) -> list[IRNode]:
        nodes: list[IRNode] = []
        for idx, raw_node in enumerate(raw_body):
            node = self._parse_node(raw_node, source_file, skill=skill, index=idx)
            nodes.append(node)
        return nodes

    def _parse_node(
        self, raw: Any, source_file: str, skill: str, index: int
    ) -> IRNode:
        if not isinstance(raw, dict):
            raise ParseError(
                ParseErrorCode.INVALID_YAML,
                f"Skill '{skill}', node #{index}: expected a YAML mapping",
                file=source_file,
            )

        # Determine node type from the first recognised key
        node_type = self._detect_node_type(raw, source_file, skill, index)

        loc = SourceLocation(file=source_file, line=0)  # YAML line tracking is limited

        if node_type in _MOTION_TYPE_MAP:
            return self._parse_motion_node(raw, node_type, loc, source_file, skill)
        if node_type in _IO_OP_MAP:
            return self._parse_io_node(raw, node_type, loc, source_file, skill)
        if node_type in _WAIT_TYPE_MAP:
            return self._parse_wait_node(raw, node_type, loc, source_file, skill)
        if node_type == "Call":
            return self._parse_skill_call(raw, loc, source_file, skill)
        if node_type == "If":
            return self._parse_if_node(raw, loc, source_file, skill)
        if node_type == "Loop":
            return self._parse_loop_node(raw, loc, source_file, skill)
        if node_type == "Assign":
            return self._parse_assign_node(raw, loc, source_file, skill)
        if node_type == "Comment":
            return CommentNode(text=str(raw.get("text", "")), loc=loc)

        raise ParseError(
            ParseErrorCode.INVALID_NODE_TYPE,
            f"Skill '{skill}', node #{index}: unknown node type '{node_type}'",
            file=source_file,
        )

    def _detect_node_type(
        self, raw: dict[str, Any], source_file: str, skill: str, index: int
    ) -> str:
        """Identify a node's type by looking for a 'type' key or a type-named key."""
        # Explicit 'type' field takes precedence
        if "type" in raw:
            return str(raw["type"])
        # Implicit: look for a key that matches a known node type
        all_known = (
            set(_MOTION_TYPE_MAP)
            | set(_IO_OP_MAP)
            | set(_WAIT_TYPE_MAP)
            | {"Call", "If", "Loop", "Assign", "Comment"}
        )
        for key in raw:
            if key in all_known:
                return key
        raise ParseError(
            ParseErrorCode.INVALID_NODE_TYPE,
            f"Skill '{skill}', node #{index}: cannot determine node type. "
            f"Add a 'type' field or use a recognised type key. Keys found: {list(raw.keys())}",
            file=source_file,
        )

    def _parse_motion_node(
        self,
        raw: dict[str, Any],
        node_type: str,
        loc: SourceLocation,
        source_file: str,
        skill: str,
    ) -> MotionNode:
        motion_type = _MOTION_TYPE_MAP[node_type]
        # target may be under the type-named key or under 'target'
        target = raw.get("target") or raw.get(node_type)
        if target is None:
            raise ParseError(
                ParseErrorCode.MISSING_FIELD,
                f"Skill '{skill}': {node_type} missing 'target'",
                file=source_file,
            )
        target = self._parse_pose_value(target)

        via_raw = raw.get("via")
        via = self._parse_pose_value(via_raw) if via_raw is not None else None

        try:
            return MotionNode(
                motion_type=motion_type,
                target=target,
                speed=float(raw.get("speed", 0.25)),
                acceleration=float(raw.get("acceleration", 0.5)),
                blend_radius=float(raw.get("blend_radius", 0.0)),
                via=via,
                frame=raw.get("frame"),
                loc=loc,
            )
        except ValueError as exc:
            raise ParseError(
                ParseErrorCode.INVALID_VALUE,
                f"Skill '{skill}': {node_type} has invalid value — {exc}",
                file=source_file,
            ) from exc

    def _parse_io_node(
        self,
        raw: dict[str, Any],
        node_type: str,
        loc: SourceLocation,
        source_file: str,
        skill: str,
    ) -> IONode:
        operation = _IO_OP_MAP[node_type]
        channel = raw.get("channel")
        if channel is None:
            raise ParseError(
                ParseErrorCode.MISSING_FIELD,
                f"Skill '{skill}': {node_type} missing 'channel'",
                file=source_file,
            )
        # Coerce boolean value
        value = raw.get("value")
        if value is not None and node_type in ("SetDO", "WaitDI"):
            value = bool(value)
        timeout = raw.get("timeout")
        variable = raw.get("variable")
        try:
            return IONode(
                operation=operation,
                channel=channel,
                value=value,
                variable=variable,
                timeout=float(timeout) if timeout is not None else None,
                loc=loc,
            )
        except ValueError as exc:
            raise ParseError(
                ParseErrorCode.INVALID_VALUE,
                f"Skill '{skill}': {node_type} has invalid value — {exc}",
                file=source_file,
            ) from exc

    def _parse_wait_node(
        self,
        raw: dict[str, Any],
        node_type: str,
        loc: SourceLocation,
        source_file: str,
        skill: str,
    ) -> WaitNode:
        wait_type = _WAIT_TYPE_MAP[node_type]
        duration = raw.get("duration")
        condition = raw.get("condition")
        timeout = raw.get("timeout")
        try:
            return WaitNode(
                wait_type=wait_type,
                duration=float(duration) if duration is not None else None,
                condition=str(condition) if condition is not None else None,
                timeout=float(timeout) if timeout is not None else None,
                loc=loc,
            )
        except ValueError as exc:
            raise ParseError(
                ParseErrorCode.INVALID_VALUE,
                f"Skill '{skill}': {node_type} has invalid value — {exc}",
                file=source_file,
            ) from exc

    def _parse_skill_call(
        self,
        raw: dict[str, Any],
        loc: SourceLocation,
        source_file: str,
        skill: str,
    ) -> SkillCallNode:
        skill_name = raw.get("skill") or raw.get("Call")
        if not skill_name:
            raise ParseError(
                ParseErrorCode.MISSING_FIELD,
                f"Skill '{skill}': Call node missing 'skill' field",
                file=source_file,
            )
        args: dict[str, Any] = raw.get("args", {}) or {}
        result_var = raw.get("result_var")
        return SkillCallNode(
            skill_name=str(skill_name),
            arguments=dict(args),
            result_var=result_var,
            loc=loc,
        )

    def _parse_if_node(
        self,
        raw: dict[str, Any],
        loc: SourceLocation,
        source_file: str,
        skill: str,
    ) -> IfNode:
        condition = raw.get("condition")
        if not condition:
            raise ParseError(
                ParseErrorCode.MISSING_FIELD,
                f"Skill '{skill}': If node missing 'condition'",
                file=source_file,
            )
        raw_then = raw.get("then", [])
        raw_else = raw.get("else", [])
        then_body = tuple(self._parse_body(raw_then, source_file, skill))
        else_body = tuple(self._parse_body(raw_else, source_file, skill))
        return IfNode(
            condition=str(condition),
            then_body=then_body,
            else_body=else_body,
            loc=loc,
        )

    def _parse_loop_node(
        self,
        raw: dict[str, Any],
        loc: SourceLocation,
        source_file: str,
        skill: str,
    ) -> LoopNode:
        count = raw.get("count")
        condition = raw.get("condition")
        raw_body = raw.get("body", [])
        body = tuple(self._parse_body(raw_body, source_file, skill))
        try:
            return LoopNode(
                count=int(count) if count is not None else None,
                condition=str(condition) if condition is not None else None,
                body=body,
                loc=loc,
            )
        except ValueError as exc:
            raise ParseError(
                ParseErrorCode.INVALID_VALUE,
                f"Skill '{skill}': Loop has invalid value — {exc}",
                file=source_file,
            ) from exc

    def _parse_assign_node(
        self,
        raw: dict[str, Any],
        loc: SourceLocation,
        source_file: str,
        skill: str,
    ) -> AssignNode:
        variable = raw.get("variable") or raw.get("var")
        if not variable:
            raise ParseError(
                ParseErrorCode.MISSING_FIELD,
                f"Skill '{skill}': Assign node missing 'variable'",
                file=source_file,
            )
        value = raw.get("value")
        type_hint = raw.get("type_hint")
        return AssignNode(
            variable=str(variable),
            value=value,
            type_hint=str(type_hint) if type_hint else None,
            loc=loc,
        )

    # ------------------------------------------------------------------
    # Internal: value coercion helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_pose_value(raw: Any) -> Any:
        """
        Accept a pose as:
          - A variable reference string (e.g. ``"pick_pose"``)
          - A 6-element list [x, y, z, rx, ry, rz]
          - A dict with 'pos' and 'orient' keys

        Returns the parsed value unchanged if it is already a valid form.
        """
        if isinstance(raw, str):
            return raw  # variable reference
        if isinstance(raw, list):
            return [float(v) for v in raw]
        if isinstance(raw, dict):
            pos = [float(v) for v in raw.get("pos", [0, 0, 0])]
            orient = [float(v) for v in raw.get("orient", [0, 0, 0])]
            return pos + orient
        return raw
