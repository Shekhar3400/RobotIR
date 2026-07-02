"""
RobotIR Command-Line Interface.

Commands:
  compile            Parse, validate, optimise, and compile a .robotir.yaml file.
  validate           Parse and validate a .robotir.yaml file.
  check-capabilities Check program compatibility with a robot profile.
  info               Pretty-print the IR of a .robotir.yaml file.
  backends           List registered backends.

Usage examples:
  robotir compile --input skill.robotir.yaml --backend urscript --output out.script
  robotir validate --input skill.robotir.yaml
  robotir check-capabilities --input skill.robotir.yaml --profile ur5e
  robotir info --input skill.robotir.yaml
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Trigger backend self-registration (all backends)
import robotir.backend.ur.backend    # noqa: F401
import robotir.backend.rapid.backend # noqa: F401
import robotir.backend.krl.backend   # noqa: F401
import robotir.backend.fanuc.backend # noqa: F401
import robotir.backend.ros2.backend  # noqa: F401

from robotir.backend.registry import BackendRegistry
from robotir.capability.checker import CapabilityChecker
from robotir.capability.profile import RobotProfile
from robotir.compiler import Compiler, CompilerOptions
from robotir.optimizer.pipeline import OptimizationPipeline
from robotir.parser.yaml_parser import YAMLParser
from robotir.report.compiler_report import ReportRenderer
from robotir.validator.validator import Validator
from robotir.visualizer.renderer import ProgramVisualizer

# ---------------------------------------------------------------------------
# ANSI colour helpers (stdlib only)
# ---------------------------------------------------------------------------

_RESET = "\033[0m"
_RED = "\033[31m"
_YELLOW = "\033[33m"
_GREEN = "\033[32m"
_CYAN = "\033[36m"
_BOLD = "\033[1m"


def _supports_colour() -> bool:
    return hasattr(sys.stdout, "isatty") and sys.stdout.isatty()


def _c(text: str, colour: str) -> str:
    if _supports_colour():
        return f"{colour}{text}{_RESET}"
    return text


def _ok(msg: str) -> None:
    print("OK " + msg)


def _err(msg: str) -> None:
    print("ERROR " + msg, file=sys.stderr)


def _warn(msg: str) -> None:
    print("WARNING " + msg)


def _info(msg: str) -> None:
    print(msg)


# ---------------------------------------------------------------------------
# Built-in profile loader
# ---------------------------------------------------------------------------

_BUILTIN_PROFILES: dict[str, Path] = {}


def _load_builtin_profiles() -> None:
    profiles_dir = Path(__file__).parent.parent / "capability" / "profiles"
    for yaml_file in profiles_dir.glob("*.yaml"):
        _BUILTIN_PROFILES[yaml_file.stem] = yaml_file


# ---------------------------------------------------------------------------
# Command implementations
# ---------------------------------------------------------------------------


def cmd_compile(args: argparse.Namespace) -> int:
    parser = YAMLParser()
    try:
        program = parser.parse_file(args.input)
    except Exception as exc:
        _err(f"Parse error: {exc}")
        return 1

    validator = Validator()
    result = validator.validate(program)
    if not result.is_valid:
        _err(f"Validation failed with {result.error_count} error(s):")
        for e in result.errors:
            print(f"  {e}")
        return 1
    if result.warning_count:
        _warn(f"{result.warning_count} validation warning(s):")
        for e in result.errors:
            print(f"  {e}")

    # Optimise
    if not args.no_optimize:
        pipeline = OptimizationPipeline.default()
        opt_result = pipeline.run(program)
        program = opt_result.program
        if opt_result.total_changes:
            _info(f"Optimizer: {opt_result.total_changes} change(s) applied.")

    # Load profile
    profile = _resolve_profile(args.profile)
    if profile is None:
        _err(f"Unknown profile '{args.profile}'. Use --profile <path> or a built-in name.")
        return 1

    # Capability check
    checker = CapabilityChecker()
    cap_result = checker.check(program, profile)
    if not cap_result.is_compatible:
        _err(f"Capability check failed: {len(cap_result.incompatibilities)} issue(s)")
        for item in cap_result.incompatibilities:
            print(f"  {item}")
        return 1

    # Compile
    backend = BackendRegistry.get(args.backend)
    if backend is None:
        _err(
            f"Backend '{args.backend}' not found. "
            f"Available: {BackendRegistry.names()}"
        )
        return 1

    try:
        compiled = backend.compile(program, profile)
    except Exception as exc:
        _err(f"Compilation error: {exc}")
        return 1

    for w in compiled.warnings:
        _warn(f"Backend warning: {w}")

    # Write output
    output_path = Path(args.output) if args.output else _default_output(args.input, args.backend)
    output_path.write_text(compiled.source_code, encoding="utf-8")
    _ok(f"Compiled -> {output_path}")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    parser = YAMLParser()
    try:
        program = parser.parse_file(args.input)
    except Exception as exc:
        _err(f"Parse error: {exc}")
        return 1

    validator = Validator()
    result = validator.validate(program)

    if result.is_valid:
        _ok(f"Validation passed ({result.warning_count} warning(s))")
    else:
        _err(f"Validation failed: {result.error_count} error(s), {result.warning_count} warning(s)")

    for e in result.errors:
        marker = _c("ERROR  ", _RED) if str(e).startswith("ERROR") else _c("WARNING", _YELLOW)
        print(f"  {marker}  {e}")

    return 0 if result.is_valid else 1


def cmd_check_capabilities(args: argparse.Namespace) -> int:
    parser = YAMLParser()
    try:
        program = parser.parse_file(args.input)
    except Exception as exc:
        _err(f"Parse error: {exc}")
        return 1

    profile = _resolve_profile(args.profile)
    if profile is None:
        _err(f"Unknown profile '{args.profile}'.")
        return 1

    checker = CapabilityChecker()
    result = checker.check(program, profile)

    if result.is_compatible:
        _ok(f"Compatible with {profile.robot_id} ({profile.manufacturer} {profile.model})")
    else:
        _err(f"{len(result.incompatibilities)} incompatibility(s) with {profile.robot_id}:")
        for item in result.incompatibilities:
            print(f"  {item}")

    return 0 if result.is_compatible else 1


def cmd_info(args: argparse.Namespace) -> int:
    parser = YAMLParser()
    try:
        program = parser.parse_file(args.input)
    except Exception as exc:
        _err(f"Parse error: {exc}")
        return 1

    meta = program.metadata
    print(f"\n{_c('Program:', _BOLD)} {meta.name or '(unnamed)'}")
    print(f"  Author  : {meta.author or '-'}")
    print(f"  Version : {meta.version}")
    print(f"  RobotIR : v{program.robotir_version}")
    if meta.description:
        print(f"  Desc    : {meta.description}")
    print(f"\n  Skills ({len(program.skills)}):")
    for skill in program.skills.values():
        entry_mark = " [entry]" if skill.entry or skill.name == program.entry_point else ""
        print(f"    {_c(skill.name, _CYAN)}{entry_mark}")
        for p in skill.parameters:
            default = f" = {p.default}" if p.default is not None else " (required)"
            print(f"      param: {p.name}: {p.ir_type}{default}")
        print(f"      nodes: {len(skill.body)}")
    print()
    return 0


def cmd_backends(_args: argparse.Namespace) -> int:
    backends = BackendRegistry.all_backends()
    if not backends:
        print("No backends registered.")
        return 0
    print(f"\n{_c('Registered backends:', _BOLD)}")
    for b in backends:
        robots = ", ".join(sorted(b.supported_robots)) if b.supported_robots else "any"
        try:
            meta = b.metadata
            print(f"  {_c(b.name, _CYAN):20s}  {meta.description}")
            print(f"  {'':20s}  Language : {meta.language}  Vendor: {meta.vendor}")
            print(f"  {'':20s}  Supports : {robots}")
            print(f"  {'':20s}  Extension: {meta.file_extension}  Maturity: {meta.maturity}")
        except Exception:
            print(f"  {_c(b.name, _CYAN):20s}  {b.description}")
            print(f"  {'':20s}  Supports: {robots}")
    print()
    return 0


def cmd_analyze(args: argparse.Namespace) -> int:
    """Run the v3 full intelligent compiler pipeline with all checks."""
    from robotir.compiler import Compiler, CompilerOptions
    from robotir.report.compiler_report import ReportRenderer

    profile = _resolve_profile(args.profile)
    if profile is None:
        _err(f"Unknown profile '{args.profile}'.")
        return 1

    opts = CompilerOptions(
        backend=args.backend,
        profile=profile,
        analyze=True,
        verify_safety=True,
        infer_capabilities=True,
        generate_report=True,
        release_mode=getattr(args, "release", False),
    )
    result = Compiler().compile_file(args.input, opts)

    if result.analysis and result.analysis.engine.all_diagnostics:
        print("\nStatic Analysis:")
        print(result.analysis.engine.format_all())

    if result.safety and result.safety.engine.all_diagnostics:
        print("\nSafety Verification:")
        print(result.safety.engine.format_all())

    if result.inference:
        print(f"\nInferred Capabilities:\n  {result.inference}")

    if result.report:
        print("\n" + ReportRenderer(result.report).text())

    if not result.success:
        _err(f"Compilation failed: {result.error_message}")
        return 1

    output_path = Path(args.output) if args.output else _default_output(args.input, args.backend)
    output_path.write_text(result.source_code, encoding="utf-8")
    _ok(f"Compiled -> {output_path}")

    if getattr(args, "report_file", None):
        Path(args.report_file).write_text(
            ReportRenderer(result.report).json(), encoding="utf-8"
        )
        _ok(f"Report -> {args.report_file}")

    return 0


def cmd_research(args: argparse.Namespace) -> int:
    """Generate a research-mode report for IEEE paper metrics."""
    from robotir.compiler import Compiler, CompilerOptions
    from robotir.report.compiler_report import ReportRenderer

    profile = _resolve_profile(args.profile)
    if profile is None:
        _err(f"Unknown profile '{args.profile}'.")
        return 1

    opts = CompilerOptions(
        backend=args.backend,
        profile=profile,
        analyze=True,
        verify_safety=True,
        infer_capabilities=True,
        generate_report=True,
    )
    result = Compiler().compile_file(args.input, opts)

    if result.report:
        renderer = ReportRenderer(result.report)
        print(renderer.research_summary())
        if getattr(args, "json", False):
            print("\n" + renderer.json())

    return 0 if result.success else 1


def cmd_visualize(args: argparse.Namespace) -> int:
    """Generate visual representations of the program IR (v3)."""
    parser = YAMLParser()
    try:
        program = parser.parse_file(args.input)
    except Exception as exc:
        _err(f"Parse error: {exc}")
        return 1

    viz = ProgramVisualizer(program)
    fmt = getattr(args, "format", "mermaid").lower()
    view = getattr(args, "view", "callgraph").lower()

    if view == "callgraph":
        if fmt == "dot":
            print(viz.call_graph_dot())
        elif fmt == "json":
            print(viz.call_graph_json())
        else:
            print(viz.call_graph_mermaid())
    elif view == "ast":
        print(viz.ast_tree())
    elif view == "pipeline":
        print(viz.pipeline_mermaid())
    elif view == "capabilities":
        print(viz.capability_mermaid())
    else:
        _err(f"Unknown view '{view}'. Use: callgraph, ast, pipeline, capabilities")
        return 1

    return 0


def cmd_run(args: argparse.Namespace) -> int:
    """Compile and run a RobotIR program in the 3D viewer (v5)."""
    from robotir.compiler import Compiler, CompilerOptions
    from robotir.runtime.interpreter import Interpreter, InterpreterConfig
    from robotir.runtime.robot_state import RobotState

    profile = _resolve_profile(args.profile)
    if profile is None:
        _err(f"Unknown profile '{args.profile}'.")
        return 1

    # Compile
    opts = CompilerOptions(
        backend="urscript",
        profile=profile,
        analyze=True,
        verify_safety=True,
        stop_on_analysis_error=False,
        stop_on_safety_error=False,
    )
    result = Compiler().compile_file(args.input, opts)
    if result.program is None:
        _err(f"Failed to parse/compile: {result.error_message}")
        return 1

    program = result.program
    _ok(f"Compiled: {len(program.skills)} skill(s), {result.report.node_count if result.report else '?'} nodes")

    if result.analysis and result.analysis.error_count:
        _warn(f"Analysis: {result.analysis.error_count} error(s), {result.analysis.warning_count} warning(s)")
    if result.safety and result.safety.error_count:
        _warn(f"Safety: {result.safety.error_count} error(s)")

    no_viewer = getattr(args, "no_viewer", False)
    log_path = getattr(args, "log", None)
    speed = getattr(args, "speed", 1.0)

    if no_viewer:
        # Headless run
        state = RobotState()
        cfg = InterpreterConfig(speed=speed, record_log=bool(log_path))
        interp = Interpreter(program, state, cfg)
        _ok("Running headless...")
        interp.run()
        _ok(f"Completed. Status: {state.status.name}")
        if log_path:
            interp.save_log(log_path)
            _ok(f"Log saved -> {log_path}")
    else:
        # 3D viewer
        try:
            from robotir.visualizer3d.renderer import RobotIRViewer
            title = f"RobotIR Simulator — {Path(args.input).stem}"
            viewer = RobotIRViewer(program, title=title, auto_start=True,
                                   source_file=str(args.input))
            if log_path:
                def _on_complete(state, log):
                    from robotir.runtime.interpreter import Interpreter as _I
                    viewer._interpreter.save_log(log_path)
                    _ok(f"Log saved -> {log_path}")
                viewer._interpreter._config.on_complete = _on_complete
            viewer.run()
        except ImportError as exc:
            _err(f"3D viewer unavailable: {exc}")
            _warn("Falling back to headless mode. Use --no-viewer to suppress this.")
            state = RobotState()
            cfg = InterpreterConfig(speed=speed)
            Interpreter(program, state, cfg).run()
            _ok(f"Completed. Status: {state.status.name}")

    return 0


def cmd_mlir(args: argparse.Namespace) -> int:
    """Lower a RobotIR program to MLIR textual IR."""
    from robotir.mlir.lowering import RobotIRToMLIRLowering
    from robotir.mlir.printer import MLIRPrinter
    parser = YAMLParser()
    try:
        program = parser.parse_file(args.input)
    except Exception as exc:
        _err(f"Parse error: {exc}")
        return 1
    module = RobotIRToMLIRLowering().lower(program)
    text = MLIRPrinter().print(module)
    output = getattr(args, "output", None)
    if output:
        Path(output).write_text(text, encoding="utf-8")
        _ok(f"MLIR -> {output}")
    else:
        print(text)
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    """Launch the demo menu or list demos."""
    demos = {
        "1": ("Pick & Place",   "examples/pick_and_place.robotir.yaml"),
        "2": ("Welding Seam",   "examples/welding_seam.robotir.yaml"),
        "3": ("Palletizing",    "benchmarks/programs/intermediate/i06_palletizing.robotir.yaml"),
        "4": ("Assembly",       "benchmarks/programs/intermediate/i07_assembly.robotir.yaml"),
        "5": ("Inspection",     "benchmarks/programs/intermediate/i04_inspection.robotir.yaml"),
        "6": ("Sorting",        "benchmarks/programs/intermediate/i02_sorting.robotir.yaml"),
        "7": ("Conveyor Feed",  "benchmarks/programs/intermediate/i08_conveyor_feed.robotir.yaml"),
        "8": ("Tool Change",    "benchmarks/programs/intermediate/i05_tool_change.robotir.yaml"),
    }
    if getattr(args, "list", False):
        print("\nRobotIR Demo Programs:")
        for k, (name, path) in demos.items():
            print(f"  {k}.  {name:<20}  {path}")
        print("\nRun:  robotir run <path>")
        return 0
    print("\nRobotIR Demo Menu")
    print("=" * 40)
    for k, (name, _) in demos.items():
        print(f"  [{k}] {name}")
    print("  [q] Quit")
    print()
    choice = input("Select demo: ").strip().lower()
    if choice == "q":
        return 0
    if choice not in demos:
        _err(f"Invalid choice '{choice}'")
        return 1
    name, path = demos[choice]
    _ok(f"Launching: {name}")
    import importlib, sys as _sys
    _sys.argv = ["robotir", "run", path]
    run_args = argparse.Namespace(
        input=path, profile="ur5e", no_viewer=False, log=None, speed=1.0,
    )
    return cmd_run(run_args)


def cmd_explain(args: argparse.Namespace) -> int:
    """Compiler Explorer: trace every pipeline stage (v4)."""
    from robotir.explain.explainer import CompilerExplainer
    profile = _resolve_profile(args.profile)
    if profile is None:
        _err(f"Unknown profile '{args.profile}'.")
        return 1
    explainer = CompilerExplainer(profile=profile, backend=args.backend)
    result = explainer.explain_file(args.input)
    content = result.to_markdown() if getattr(args, "markdown", False) else result.format()
    output_path = getattr(args, "output", None)
    if output_path:
        Path(output_path).write_text(content, encoding="utf-8")
        _ok(f"Explanation -> {output_path}")
    else:
        print(content)
    return 0 if result.success else 1
    from robotir.explain.explainer import CompilerExplainer

    profile = _resolve_profile(args.profile)
    if profile is None:
        _err(f"Unknown profile '{args.profile}'.")
        return 1

    explainer = CompilerExplainer(profile=profile, backend=args.backend)
    result = explainer.explain_file(args.input)

    content = result.to_markdown() if getattr(args, "markdown", False) else result.format()

    output_path = getattr(args, "output", None)
    if output_path:
        Path(output_path).write_text(content, encoding="utf-8")
        _ok(f"Explanation -> {output_path}")
    else:
        print(content)

    return 0 if result.success else 1


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _resolve_profile(name_or_path: str) -> RobotProfile | None:
    _load_builtin_profiles()
    # Try as a built-in name
    if name_or_path in _BUILTIN_PROFILES:
        return RobotProfile.from_yaml_file(_BUILTIN_PROFILES[name_or_path])
    # Try as a filesystem path
    p = Path(name_or_path)
    if p.exists():
        return RobotProfile.from_yaml_file(p)
    return None


def _default_output(input_path: str, backend_name: str) -> Path:
    ext_map = {"urscript": ".script", "rapid": ".mod", "krl": ".src"}
    ext = ext_map.get(backend_name, f".{backend_name}")
    # Strip .robotir.yaml cleanly
    p = Path(input_path)
    stem = p.name.replace(".robotir.yaml", "").replace(".yaml", "")
    return p.parent / (stem + ext)


# ---------------------------------------------------------------------------
# Argument parser
# ---------------------------------------------------------------------------


def _build_parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        prog="robotir",
        description="RobotIR — compile robot skills to robot-specific programs.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    root.add_argument("--version", action="version", version="robotir 0.1.0")

    sub = root.add_subparsers(dest="command", metavar="<command>")
    sub.required = True

    # compile
    p_compile = sub.add_parser("compile", help="Compile a .robotir.yaml file")
    p_compile.add_argument("--input", "-i", required=True, help="Input .robotir.yaml file")
    p_compile.add_argument("--backend", "-b", default="urscript", help="Backend name (default: urscript)")
    p_compile.add_argument("--profile", "-p", default="ur5e", help="Robot profile name or YAML path")
    p_compile.add_argument("--output", "-o", help="Output file path (default: auto)")
    p_compile.add_argument("--no-optimize", action="store_true", help="Skip optimization passes")
    p_compile.set_defaults(func=cmd_compile)

    # validate
    p_val = sub.add_parser("validate", help="Validate a .robotir.yaml file")
    p_val.add_argument("--input", "-i", required=True, help="Input .robotir.yaml file")
    p_val.set_defaults(func=cmd_validate)

    # check-capabilities
    p_cap = sub.add_parser("check-capabilities", help="Check program against a robot profile")
    p_cap.add_argument("--input", "-i", required=True, help="Input .robotir.yaml file")
    p_cap.add_argument("--profile", "-p", default="ur5e", help="Robot profile name or YAML path")
    p_cap.set_defaults(func=cmd_check_capabilities)

    # info
    p_info = sub.add_parser("info", help="Pretty-print the IR of a .robotir.yaml file")
    p_info.add_argument("--input", "-i", required=True, help="Input .robotir.yaml file")
    p_info.set_defaults(func=cmd_info)

    # backends
    p_be = sub.add_parser("backends", help="List registered backends")
    p_be.set_defaults(func=cmd_backends)

    # analyze (v3 — full intelligent pipeline)
    p_an = sub.add_parser("analyze", help="Full v3 pipeline: analyze, safety-check, compile")
    p_an.add_argument("--input", "-i", required=True, help="Input .robotir.yaml file")
    p_an.add_argument("--backend", "-b", default="urscript", help="Backend name (default: urscript)")
    p_an.add_argument("--profile", "-p", default="ur5e", help="Robot profile name or YAML path")
    p_an.add_argument("--output", "-o", help="Output file path (default: auto)")
    p_an.add_argument("--release", action="store_true", help="Release mode: strip comments")
    p_an.add_argument("--report-file", help="Write JSON report to this file")
    p_an.set_defaults(func=cmd_analyze)

    # research-report (v3)
    p_re = sub.add_parser("research-report", help="Generate IEEE-style research report")
    p_re.add_argument("--input", "-i", required=True, help="Input .robotir.yaml file")
    p_re.add_argument("--backend", "-b", default="urscript")
    p_re.add_argument("--profile", "-p", default="ur5e")
    p_re.add_argument("--json", action="store_true", help="Also output JSON report")
    p_re.set_defaults(func=cmd_research)

    # visualize (v3)
    p_vi = sub.add_parser("visualize", help="Generate visual representations of the IR")
    p_vi.add_argument("--input", "-i", required=True, help="Input .robotir.yaml file")
    p_vi.add_argument("--view", default="callgraph",
                      choices=["callgraph", "ast", "pipeline", "capabilities"],
                      help="Which view to generate")
    p_vi.add_argument("--format", default="mermaid",
                      choices=["mermaid", "dot", "json"],
                      help="Output format")
    p_vi.set_defaults(func=cmd_visualize)

    # explain (v4 — compiler explorer)
    p_ex = sub.add_parser("explain", help="Compiler Explorer: show every pipeline stage")
    p_ex.add_argument("--input", "-i", required=True, help="Input .robotir.yaml file")
    p_ex.add_argument("--backend", "-b", default="urscript")
    p_ex.add_argument("--profile", "-p", default="ur5e")
    p_ex.add_argument("--markdown", action="store_true", help="Output as Markdown")
    p_ex.add_argument("--output", "-o", help="Write output to file instead of stdout")
    p_ex.set_defaults(func=cmd_explain)

    # run (v5 — 3D viewer)
    p_run = sub.add_parser("run", help="Compile and visualize in the 3D viewer (v5)")
    p_run.add_argument("input", help="Input .robotir.yaml file")
    p_run.add_argument("--profile", "-p", default="ur5e", help="Robot profile (default: ur5e)")
    p_run.add_argument("--no-viewer", action="store_true",
                       help="Run interpreter only, no 3D window")
    p_run.add_argument("--log", help="Save execution log to JSON file")
    p_run.add_argument("--speed", type=float, default=1.0,
                       choices=[0.25, 0.5, 1.0, 2.0, 4.0],
                       help="Playback speed multiplier")
    p_run.set_defaults(func=cmd_run)

    # mlir (v1.0 — MLIR lowering)
    p_ml = sub.add_parser("mlir", help="Lower a RobotIR program to MLIR textual IR")
    p_ml.add_argument("--input", "-i", required=True, help="Input .robotir.yaml")
    p_ml.add_argument("--output", "-o", help="Write MLIR to file (default: stdout)")
    p_ml.set_defaults(func=cmd_mlir)

    # demo (v1.0 — demo menu)
    p_dm = sub.add_parser("demo", help="Launch interactive demo menu")
    p_dm.add_argument("--list", action="store_true", help="List available demos")
    p_dm.set_defaults(func=cmd_demo)

    return root


def main() -> None:
    """CLI entry point."""
    parser = _build_parser()
    args = parser.parse_args()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
