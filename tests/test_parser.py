"""
Tests for the RobotIR YAML parser.
"""

from __future__ import annotations

import textwrap

import pytest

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
    WaitNode,
    WaitType,
)
from robotir.parser.errors import ParseError, ParseErrorCode
from robotir.parser.yaml_parser import YAMLParser


@pytest.fixture()
def parser() -> YAMLParser:
    return YAMLParser()


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------

class TestParseMinimal:
    def test_version_is_parsed(self, parser: YAMLParser, minimal_yaml: str) -> None:
        prog = parser.parse_string(minimal_yaml)
        assert prog.robotir_version == "0.1"

    def test_metadata_name(self, parser: YAMLParser, minimal_yaml: str) -> None:
        prog = parser.parse_string(minimal_yaml)
        assert prog.metadata.name == "Minimal"

    def test_skill_count(self, parser: YAMLParser, minimal_yaml: str) -> None:
        prog = parser.parse_string(minimal_yaml)
        assert len(prog.skills) == 1

    def test_skill_name(self, parser: YAMLParser, minimal_yaml: str) -> None:
        prog = parser.parse_string(minimal_yaml)
        assert "go_home" in prog.skills

    def test_body_has_one_node(self, parser: YAMLParser, minimal_yaml: str) -> None:
        prog = parser.parse_string(minimal_yaml)
        skill = prog.skills["go_home"]
        assert len(skill.body) == 1

    def test_movej_node_type(self, parser: YAMLParser, minimal_yaml: str) -> None:
        prog = parser.parse_string(minimal_yaml)
        node = prog.skills["go_home"].body[0]
        assert isinstance(node, MotionNode)
        assert node.motion_type is MotionType.MOVE_J


class TestParseFullProgram:
    def test_entry_point(self, parser: YAMLParser, full_yaml: str) -> None:
        prog = parser.parse_string(full_yaml)
        assert prog.entry_point == "main"

    def test_two_skills(self, parser: YAMLParser, full_yaml: str) -> None:
        prog = parser.parse_string(full_yaml)
        assert set(prog.skills.keys()) == {"open_gripper", "main"}

    def test_parameters_parsed(self, parser: YAMLParser, full_yaml: str) -> None:
        prog = parser.parse_string(full_yaml)
        main = prog.skills["main"]
        assert len(main.parameters) == 2
        param_names = [p.name for p in main.parameters]
        assert "pick_pose" in param_names
        assert "speed" in param_names

    def test_parameter_default(self, parser: YAMLParser, full_yaml: str) -> None:
        prog = parser.parse_string(full_yaml)
        speed_param = prog.skills["main"].get_parameter("speed")
        assert speed_param is not None
        assert speed_param.default == pytest.approx(0.3)

    def test_required_parameter(self, parser: YAMLParser, full_yaml: str) -> None:
        prog = parser.parse_string(full_yaml)
        pick_param = prog.skills["main"].get_parameter("pick_pose")
        assert pick_param is not None
        assert pick_param.is_required

    def test_io_node_parsed(self, parser: YAMLParser, full_yaml: str) -> None:
        prog = parser.parse_string(full_yaml)
        gripper = prog.skills["open_gripper"]
        io_node = gripper.body[0]
        assert isinstance(io_node, IONode)
        assert io_node.operation is IOOperation.SET_DO
        assert io_node.channel == 0
        assert io_node.value is False

    def test_wait_node_parsed(self, parser: YAMLParser, full_yaml: str) -> None:
        prog = parser.parse_string(full_yaml)
        gripper = prog.skills["open_gripper"]
        wait_node = gripper.body[1]
        assert isinstance(wait_node, WaitNode)
        assert wait_node.wait_type is WaitType.WAIT_TIME
        assert wait_node.duration == pytest.approx(0.3)

    def test_skill_call_parsed(self, parser: YAMLParser, full_yaml: str) -> None:
        prog = parser.parse_string(full_yaml)
        main = prog.skills["main"]
        call_node = main.body[2]
        assert isinstance(call_node, SkillCallNode)
        assert call_node.skill_name == "open_gripper"

    def test_if_node_parsed(self, parser: YAMLParser, full_yaml: str) -> None:
        prog = parser.parse_string(full_yaml)
        main = prog.skills["main"]
        if_node = main.body[3]
        assert isinstance(if_node, IfNode)
        assert "get_digital_in(1)" in if_node.condition
        assert len(if_node.then_body) == 1
        assert len(if_node.else_body) == 1

    def test_loop_node_parsed(self, parser: YAMLParser, full_yaml: str) -> None:
        prog = parser.parse_string(full_yaml)
        main = prog.skills["main"]
        loop_node = main.body[4]
        assert isinstance(loop_node, LoopNode)
        assert loop_node.count == 3
        assert len(loop_node.body) == 1

    def test_blend_radius_parsed(self, parser: YAMLParser, full_yaml: str) -> None:
        prog = parser.parse_string(full_yaml)
        first_move = prog.skills["main"].body[0]
        assert isinstance(first_move, MotionNode)
        assert first_move.blend_radius == pytest.approx(0.01)


class TestNodeTypes:
    def test_movel_parsed(self, parser: YAMLParser) -> None:
        yaml = textwrap.dedent("""\
            robotir_version: "0.1"
            skills:
              - name: s
                body:
                  - type: MoveL
                    target: [0.1, 0.2, 0.3, 0.0, 0.0, 0.0]
                    speed: 0.3
        """)
        prog = parser.parse_string(yaml)
        node = prog.skills["s"].body[0]
        assert isinstance(node, MotionNode)
        assert node.motion_type is MotionType.MOVE_L

    def test_movec_parsed(self, parser: YAMLParser) -> None:
        yaml = textwrap.dedent("""\
            robotir_version: "0.1"
            skills:
              - name: s
                body:
                  - type: MoveC
                    target: [0.5, 0.0, 0.3, 0.0, 0.0, 0.0]
                    via: [0.3, 0.2, 0.3, 0.0, 0.0, 0.0]
                    speed: 0.2
        """)
        prog = parser.parse_string(yaml)
        node = prog.skills["s"].body[0]
        assert isinstance(node, MotionNode)
        assert node.motion_type is MotionType.MOVE_C
        assert node.via is not None

    def test_assign_node(self, parser: YAMLParser) -> None:
        yaml = textwrap.dedent("""\
            robotir_version: "0.1"
            skills:
              - name: s
                body:
                  - type: Assign
                    variable: my_var
                    value: 42
        """)
        prog = parser.parse_string(yaml)
        node = prog.skills["s"].body[0]
        assert isinstance(node, AssignNode)
        assert node.variable == "my_var"
        assert node.value == 42

    def test_comment_node(self, parser: YAMLParser) -> None:
        yaml = textwrap.dedent("""\
            robotir_version: "0.1"
            skills:
              - name: s
                body:
                  - type: Comment
                    text: "Hello world"
        """)
        prog = parser.parse_string(yaml)
        node = prog.skills["s"].body[0]
        assert isinstance(node, CommentNode)
        assert node.text == "Hello world"

    def test_wait_condition(self, parser: YAMLParser) -> None:
        yaml = textwrap.dedent("""\
            robotir_version: "0.1"
            skills:
              - name: s
                body:
                  - type: WaitCondition
                    condition: "sensor_ready == True"
                    timeout: 5.0
        """)
        prog = parser.parse_string(yaml)
        node = prog.skills["s"].body[0]
        assert isinstance(node, WaitNode)
        assert node.wait_type is WaitType.WAIT_CONDITION
        assert node.timeout == pytest.approx(5.0)

    def test_pose_as_dict(self, parser: YAMLParser) -> None:
        yaml = textwrap.dedent("""\
            robotir_version: "0.1"
            skills:
              - name: s
                body:
                  - type: MoveL
                    target:
                      pos: [0.1, 0.2, 0.3]
                      orient: [3.14, 0.0, 0.0]
                    speed: 0.2
        """)
        prog = parser.parse_string(yaml)
        node = prog.skills["s"].body[0]
        assert isinstance(node, MotionNode)
        assert len(node.target) == 6


# ---------------------------------------------------------------------------
# Error cases
# ---------------------------------------------------------------------------

class TestParseErrors:
    def test_missing_version(self, parser: YAMLParser) -> None:
        with pytest.raises(ParseError) as exc_info:
            parser.parse_string("skills: []")
        assert exc_info.value.code is ParseErrorCode.MISSING_FIELD

    def test_unsupported_version(self, parser: YAMLParser) -> None:
        with pytest.raises(ParseError) as exc_info:
            parser.parse_string('robotir_version: "99.0"\nskills: []')
        assert exc_info.value.code is ParseErrorCode.INVALID_VERSION

    def test_missing_skills(self, parser: YAMLParser) -> None:
        with pytest.raises(ParseError) as exc_info:
            parser.parse_string('robotir_version: "0.1"')
        assert exc_info.value.code is ParseErrorCode.MISSING_FIELD

    def test_duplicate_skill_name(self, parser: YAMLParser) -> None:
        yaml = textwrap.dedent("""\
            robotir_version: "0.1"
            skills:
              - name: foo
                body:
                  - type: Comment
                    text: first
              - name: foo
                body:
                  - type: Comment
                    text: second
        """)
        with pytest.raises(ParseError) as exc_info:
            parser.parse_string(yaml)
        assert exc_info.value.code is ParseErrorCode.DUPLICATE_SKILL

    def test_unknown_node_type(self, parser: YAMLParser) -> None:
        yaml = textwrap.dedent("""\
            robotir_version: "0.1"
            skills:
              - name: s
                body:
                  - type: FlyToMoon
                    target: [0, 0, 100000]
        """)
        with pytest.raises(ParseError) as exc_info:
            parser.parse_string(yaml)
        assert exc_info.value.code is ParseErrorCode.INVALID_NODE_TYPE

    def test_invalid_parameter_type(self, parser: YAMLParser) -> None:
        yaml = textwrap.dedent("""\
            robotir_version: "0.1"
            skills:
              - name: s
                parameters:
                  - name: x
                    type: MagicType
                body:
                  - type: Comment
                    text: hi
        """)
        with pytest.raises(ParseError) as exc_info:
            parser.parse_string(yaml)
        assert exc_info.value.code is ParseErrorCode.INVALID_TYPE_NAME

    def test_invalid_yaml_syntax(self, parser: YAMLParser) -> None:
        with pytest.raises(ParseError) as exc_info:
            parser.parse_string("}{not valid yaml}{")
        assert exc_info.value.code is ParseErrorCode.INVALID_YAML

    def test_missing_motion_target(self, parser: YAMLParser) -> None:
        yaml = textwrap.dedent("""\
            robotir_version: "0.1"
            skills:
              - name: s
                body:
                  - type: MoveL
                    speed: 0.3
        """)
        with pytest.raises(ParseError) as exc_info:
            parser.parse_string(yaml)
        assert exc_info.value.code is ParseErrorCode.MISSING_FIELD
