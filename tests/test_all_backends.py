"""Cross-backend integration tests — all 5 backends compile the same program."""
from __future__ import annotations
from pathlib import Path
import pytest
import robotir.backend.ur.backend    # noqa: F401
import robotir.backend.rapid.backend # noqa: F401
import robotir.backend.krl.backend   # noqa: F401
import robotir.backend.fanuc.backend # noqa: F401
import robotir.backend.ros2.backend  # noqa: F401
from robotir.backend.registry import BackendRegistry
from robotir.capability.profile import RobotProfile
from robotir.compiler import Compiler, CompilerOptions

_PROFILES = Path(__file__).parent.parent / "src" / "robotir" / "capability" / "profiles"

_YAML = """\
robotir_version: "0.1"
metadata:
  name: MultiBackendTest
skills:
  - name: go
    entry: true
    body:
      - type: MoveJ
        target: [0.0, -1.5708, 1.5708, -1.5708, -1.5708, 0.0]
        speed: 0.4
        acceleration: 0.4
      - type: SetDO
        channel: 0
        value: true
      - type: WaitTime
        duration: 0.5
"""

@pytest.fixture()
def ur5e():
    return RobotProfile.from_yaml_file(_PROFILES / "ur5e.yaml")

@pytest.fixture()
def irb2600():
    return RobotProfile.from_yaml_file(_PROFILES / "irb2600.yaml")

@pytest.fixture()
def krl_profile():
    return RobotProfile.from_yaml_file(_PROFILES / "kr10_r1100.yaml")

@pytest.fixture()
def fanuc_profile():
    return RobotProfile.from_yaml_file(_PROFILES / "fanuc_r2000.yaml")

@pytest.fixture()
def ros2_profile():
    return RobotProfile.from_yaml_string("""
robot_id: ros2_generic
manufacturer: Open Robotics
model: ROS 2 Generic
dof: 6
supported_motion_types: [MoveJ, MoveL]
max_tcp_speed: 1.0
max_tcp_acceleration: 1.3
max_payload_kg: 5.0
has_force_control: false
io_channels: []
""")

class TestAllBackendsRegistered:
    def test_urscript(self): assert BackendRegistry.get("urscript") is not None
    def test_rapid(self):    assert BackendRegistry.get("rapid") is not None
    def test_krl(self):      assert BackendRegistry.get("krl") is not None
    def test_fanuc(self):    assert BackendRegistry.get("fanuc") is not None
    def test_ros2(self):     assert BackendRegistry.get("ros2") is not None
    def test_total_count(self):
        names = BackendRegistry.names()
        assert len(names) >= 5

class TestSameProgramAllBackends:
    def test_urscript_compiles(self, ur5e):
        opts = CompilerOptions(backend="urscript", profile=ur5e,
                               stop_on_analysis_error=False)
        r = Compiler().compile_string(_YAML, opts)
        assert r.success
        assert "def go(" in r.source_code

    def test_rapid_compiles(self, irb2600):
        opts = CompilerOptions(backend="rapid", profile=irb2600,
                               stop_on_analysis_error=False)
        r = Compiler().compile_string(_YAML, opts)
        assert r.success
        assert "MODULE" in r.source_code

    def test_krl_compiles(self, krl_profile):
        opts = CompilerOptions(backend="krl", profile=krl_profile,
                               stop_on_analysis_error=False)
        r = Compiler().compile_string(_YAML, opts)
        assert r.success
        assert "DEF" in r.source_code

    def test_fanuc_compiles(self, fanuc_profile):
        opts = CompilerOptions(backend="fanuc", profile=fanuc_profile,
                               stop_on_analysis_error=False)
        r = Compiler().compile_string(_YAML, opts)
        assert r.success
        assert "/PROG" in r.source_code

    def test_ros2_compiles(self, ros2_profile):
        opts = CompilerOptions(backend="ros2", profile=ros2_profile,
                               stop_on_analysis_error=False)
        r = Compiler().compile_string(_YAML, opts)
        assert r.success
        assert "rclcpp" in r.source_code

    def test_all_outputs_different(self, ur5e, irb2600, krl_profile, fanuc_profile, ros2_profile):
        outputs = []
        for backend, profile in [
            ("urscript", ur5e), ("rapid", irb2600), ("krl", krl_profile),
            ("fanuc", fanuc_profile), ("ros2", ros2_profile),
        ]:
            opts = CompilerOptions(backend=backend, profile=profile,
                                   stop_on_analysis_error=False)
            r = Compiler().compile_string(_YAML, opts)
            outputs.append(r.source_code)
        # All 5 outputs are structurally different
        assert len(set(outputs)) == 5

    def test_same_yaml_five_times(self, ur5e, irb2600, krl_profile, fanuc_profile, ros2_profile):
        """Core proof: identical source, 5 different robot languages."""
        successes = 0
        for backend, profile in [
            ("urscript", ur5e), ("rapid", irb2600), ("krl", krl_profile),
            ("fanuc", fanuc_profile), ("ros2", ros2_profile),
        ]:
            opts = CompilerOptions(backend=backend, profile=profile,
                                   stop_on_analysis_error=False,
                                   stop_on_safety_error=False)
            r = Compiler().compile_string(_YAML, opts)
            if r.success:
                successes += 1
        assert successes == 5

class TestBackendMetadata:
    def test_all_have_metadata(self):
        for name in ["urscript","rapid","krl","fanuc","ros2"]:
            b = BackendRegistry.get(name)
            assert b is not None
            meta = b.metadata
            assert meta.name == name
            assert meta.language != ""
            assert meta.vendor != ""

    def test_find_by_vendor_kuka(self):
        results = BackendRegistry.find_by_vendor("KUKA")
        assert any(b.name == "krl" for b in results)

    def test_find_by_vendor_fanuc(self):
        results = BackendRegistry.find_by_vendor("FANUC")
        assert any(b.name == "fanuc" for b in results)

    def test_find_by_language_krl(self):
        results = BackendRegistry.find_by_language("KRL")
        assert any(b.name == "krl" for b in results)
