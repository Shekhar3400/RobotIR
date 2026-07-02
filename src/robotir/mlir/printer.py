"""
RobotIR MLIR Textual Printer — v1.0.

Serializes an MLIRModule to standard MLIR textual format.
The output is valid MLIR that can be processed by mlir-opt
(once the robotir dialect is registered as a compiled plugin).
"""
from __future__ import annotations
from io import StringIO
from robotir.mlir.dialect import (
    MLIRAttribute, MLIRBlock, MLIRModule,
    MLIROperation, MLIRRegion, MLIRValue,
)

_INDENT = "  "


class MLIRPrinter:
    """Prints an MLIRModule as MLIR textual IR."""

    def print(self, module: MLIRModule) -> str:
        buf = StringIO()
        # Module header
        buf.write(f'module @{_sanitise(module.name)} {{\n\n')
        for op in module.operations:
            self._print_op(op, buf, depth=1)
            buf.write("\n")
        buf.write("}\n")
        return buf.getvalue()

    def _print_op(self, op: MLIROperation, buf: StringIO, depth: int) -> None:
        indent = _INDENT * depth

        # Result SSA names
        if op.results:
            result_str = ", ".join(str(r) for r in op.results)
            buf.write(f"{indent}{result_str} = ")
        else:
            buf.write(indent)

        buf.write(f'"{op.op_name}"')

        # Operands
        if op.operands:
            ops_str = ", ".join(str(o) for o in op.operands)
            buf.write(f"({ops_str})")

        # Attributes
        if op.attributes:
            attrs = self._format_attrs(op.attributes)
            buf.write(f" {{{attrs}}}")

        # Result types
        if op.results:
            type_strs = ", ".join(str(r.type) for r in op.results)
            buf.write(f" : {type_strs}")

        # Regions
        if op.regions:
            for region in op.regions:
                buf.write(" (\n")
                self._print_region(region, buf, depth)
                buf.write(f"{indent})")
        else:
            buf.write("\n")

    def _print_region(self, region: MLIRRegion, buf: StringIO, depth: int) -> None:
        for block in region.blocks:
            self._print_block(block, buf, depth + 1)

    def _print_block(self, block: MLIRBlock, buf: StringIO, depth: int) -> None:
        indent = _INDENT * depth
        if block.label:
            if block.arguments:
                args_str = ", ".join(f"{v} : {v.type}" for v in block.arguments)
                buf.write(f"{indent}^{block.label}({args_str}):\n")
            else:
                buf.write(f"{indent}^{block.label}:\n")
        for op in block.operations:
            self._print_op(op, buf, depth)

    def _format_attrs(self, attrs: dict) -> str:
        parts = []
        for k, v in attrs.items():
            if v is None:
                continue
            if isinstance(v, bool):
                parts.append(f'{k} = {"true" if v else "false"}')
            elif isinstance(v, str):
                parts.append(f'{k} = "{v}"')
            elif isinstance(v, (int, float)):
                parts.append(f'{k} = {v}')
            elif isinstance(v, (list, tuple)):
                inner = ", ".join(str(x) for x in v)
                parts.append(f'{k} = [{inner}]')
            elif isinstance(v, dict):
                inner = ", ".join(f'"{kk}" = "{vv}"' for kk, vv in v.items())
                parts.append(f'{k} = {{{inner}}}')
        return ", ".join(parts)


def _sanitise(name: str) -> str:
    return "".join(c if c.isalnum() or c == "_" else "_" for c in name) or "module"
