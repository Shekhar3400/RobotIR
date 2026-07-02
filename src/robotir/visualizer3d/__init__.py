"""RobotIR Task-Level Simulator — v5.2."""
from robotir.visualizer3d.renderer import RobotIRViewer
from robotir.visualizer3d.robot_models import ROBOT_MODELS, get_model
from robotir.visualizer3d.camera_modes import CameraMode
from robotir.visualizer3d.scenes import detect_scene, SCENE_REGISTRY

__all__ = ["RobotIRViewer", "ROBOT_MODELS", "get_model",
           "CameraMode", "detect_scene", "SCENE_REGISTRY"]
