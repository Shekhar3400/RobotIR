"""
RobotIR: An Intermediate Representation for Robotic Skills.

RobotIR allows developers to describe robot skills once and compile them
into multiple robot-specific implementations (URScript, RAPID, KRL, etc.).

Pipeline:
    .robotir.yaml → Parser → IR AST → Validator → Capability Checker
                 → Optimizer → Backend → robot-specific code
"""

__version__ = "0.1.0"
__author__ = "RobotIR Contributors"
__license__ = "Apache-2.0"
