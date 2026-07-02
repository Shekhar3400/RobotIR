"""RobotIR MLIR Dialect — pure-Python MLIR-compatible representation."""
from robotir.mlir.dialect import (
    MLIRModule, MLIROperation, MLIRBlock, MLIRRegion,
    MLIRType, MLIRValue, MLIRAttribute,
)
from robotir.mlir.lowering import RobotIRToMLIRLowering
from robotir.mlir.printer import MLIRPrinter

__all__ = [
    "MLIRModule", "MLIROperation", "MLIRBlock", "MLIRRegion",
    "MLIRType", "MLIRValue", "MLIRAttribute",
    "RobotIRToMLIRLowering", "MLIRPrinter",
]
