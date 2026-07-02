"""
RobotIR Task-Level Simulator — v5.2 (Professional Edition).

Full-featured industrial task simulator built on tkinter.
No external dependencies required.

New in v5.2:
  - Task simulation engine (object attachment / parenting)
  - Object library (cube, box, cylinder, pallet, bin, etc.)
  - Auto scene selection per task
  - Welding sparks + weld trail
  - Inspection overlay (PASS/FAIL bounding boxes)
  - Conveyor movement
  - Floating text feedback ("GRASPED", "RELEASED", "TASK COMPLETE")
  - Smart instruction visualization
  - Demo mode menu
"""
from __future__ import annotations
import math, threading, time
import tkinter as tk
from tkinter import filedialog, messagebox
from pathlib import Path
from robotir.ir.program import Program
from robotir.runtime.interpreter import Interpreter, InterpreterConfig
from robotir.runtime.robot_state import ExecutionStatus, RobotState
from robotir.visualizer3d.animation import AnimationController, PlaybackState
from robotir.visualizer3d.camera_modes import (
    CameraMode, KEYBOARD_MAP, MODE_LABELS, apply_preset, update_follow_tcp,
)
from robotir.visualizer3d.effects import EffectsEngine
from robotir.visualizer3d.robot import RobotRenderer
from robotir.visualizer3d.scene import Camera
from robotir.visualizer3d.scene_objects import SceneRenderer
from robotir.visualizer3d.sim_objects import ObjectRenderer
from robotir.visualizer3d.task_engine import TaskEngine
from robotir.visualizer3d.scenes import detect_scene, SceneDef, SCENE_REGISTRY

# ── Palette ──────────────────────────────────────────────────────────────────
BG="#0D1117"; PANEL_BG="#161B22"; BORDER="#30363D"; ACCENT="#238636"
DANGER="#DA3633"; WARNING="#E3B341"; FG="#E6EDF3"; FG_DIM="#8B949E"
FG_TITLE="#58A6FF"; BTN_BG="#21262D"; BTN_HOV="#30363D"; BTN_ACT="#238636"
TRAJ_DONE="#2EA043"; TRAJ_FUTURE="#30363D"; PROG_BG="#161B22"; PROG_FG="#2EA043"
FONT_MONO=("Consolas",10); FONT_SMALL=("Consolas",9)
FONT_TITLE=("Consolas",12,"bold"); FONT_H2=("Consolas",11,"bold")
CANVAS_W=920; CANVAS_H=620; PANEL_W=290

ROBOT_OPTIONS = [
    ("ur5e",         "UR5e (Universal Robots)"),
    ("irb2600",      "IRB 2600 (ABB)"),
    ("franka_panda", "Panda (Franka)"),
]

DEMO_PROGRAMS = {
    "Pick & Place":   "examples/pick_and_place.robotir.yaml",
    "Welding Seam":   "examples/welding_seam.robotir.yaml",
    "Palletizing":    "benchmarks/programs/intermediate/i06_palletizing.robotir.yaml",
    "Assembly":       "benchmarks/programs/intermediate/i07_assembly.robotir.yaml",
    "Inspection":     "benchmarks/programs/intermediate/i04_inspection.robotir.yaml",
    "Sorting":        "benchmarks/programs/intermediate/i02_sorting.robotir.yaml",
    "Conveyor Feed":  "benchmarks/programs/intermediate/i08_conveyor_feed.robotir.yaml",
    "Tool Change":    "benchmarks/programs/intermediate/i05_tool_change.robotir.yaml",
}


class RobotIRViewer:
    """RobotIR Task-Level Simulator window."""

    def __init__(self, program: Program, title: str = "RobotIR Simulator",
                 auto_start: bool = True, source_file: str = "") -> None:
        self._program = program
        self._title = title
        self._auto_start = auto_start
        self._source_file = source_file
        self._state = RobotState()
        self._camera = Camera(viewport_w=CANVAS_W, viewport_h=CANVAS_H)
        self._camera_mode = CameraMode.ORBIT
        self._anim = AnimationController()
        self._robot_renderer = RobotRenderer()
        self._scene_renderer = SceneRenderer()
        self._obj_renderer = ObjectRenderer()
        self._effects = EffectsEngine()
        self._robot_id = "ur5e"
        self._mouse_last = (0, 0)
        self._total_instructions = 0
        self._interpreter: Interpreter | None = None
        self._last_render_time = time.monotonic()

        # Scene + task engine
        scene_name = (program.metadata.name or "") + " " + source_file
        self._scene: SceneDef = detect_scene(scene_name, source_file)
        self._task_engine = TaskEngine(self._scene.objects, self._effects)
        self._task_engine.set_task(self._scene.task_type)
        if self._scene.conveyor_speed > 0:
            self._task_engine.set_conveyor(self._scene.conveyor_speed)

        self._root = tk.Tk()
        self._root.title(f"RobotIR Simulator — {self._scene.name}")
        self._root.configure(bg=BG)
        self._root.resizable(True, True)
        self._build_ui()
        if auto_start:
            self._root.after(400, self._start_execution)

    def _build_ui(self) -> None:
        self._root.columnconfigure(0, weight=1)
        self._root.columnconfigure(1, weight=0)
        self._root.rowconfigure(0, weight=1)
        self._root.rowconfigure(1, weight=0)
        self._root.rowconfigure(2, weight=0)
        self._canvas = tk.Canvas(self._root, width=CANVAS_W, height=CANVAS_H,
                                  bg=BG, highlightthickness=0)
        self._canvas.grid(row=0, column=0, sticky="nsew")
        panel = tk.Frame(self._root, bg=PANEL_BG, width=PANEL_W,
                          highlightbackground=BORDER, highlightthickness=1)
        panel.grid(row=0, column=1, rowspan=2, sticky="nsew")
        panel.columnconfigure(0, weight=1)
        self._build_panel(panel)
        self._build_timeline()
        self._build_controls()
        self._bind_events()

    def _build_panel(self, p: tk.Frame) -> None:
        tk.Label(p, text="ROBOTIR SIMULATOR", bg=PANEL_BG, fg=FG_TITLE,
                 font=FONT_TITLE, pady=8).pack(fill="x")
        # Scene info
        self._lbl_scene = tk.Label(p, text=self._scene.name, bg=PANEL_BG,
                                    fg=FG_DIM, font=FONT_SMALL, wraplength=260)
        self._lbl_scene.pack(fill="x", padx=10)
        self._sep(p)
        # Robot selector
        tk.Label(p, text="ROBOT MODEL", bg=PANEL_BG, fg=FG_DIM,
                 font=FONT_SMALL).pack(anchor="w", padx=10, pady=(4,0))
        self._robot_var = tk.StringVar(value="ur5e")
        for rid, label in ROBOT_OPTIONS:
            tk.Radiobutton(p, text=label, variable=self._robot_var, value=rid,
                            bg=PANEL_BG, fg=FG, selectcolor=ACCENT,
                            activebackground=PANEL_BG, font=FONT_SMALL,
                            command=self._on_robot_change).pack(anchor="w", padx=12)
        self._sep(p)
        # Camera
        tk.Label(p, text="CAMERA  (keys 1-6)", bg=PANEL_BG, fg=FG_DIM,
                 font=FONT_SMALL).pack(anchor="w", padx=10, pady=(4,0))
        cam_frame = tk.Frame(p, bg=PANEL_BG)
        cam_frame.pack(fill="x", padx=8, pady=2)
        row_f = None
        for i, (mode, label) in enumerate(MODE_LABELS.items()):
            if i % 2 == 0:
                row_f = tk.Frame(cam_frame, bg=PANEL_BG)
                row_f.pack(fill="x")
            tk.Button(row_f, text=label, bg=BTN_BG, fg=FG, font=FONT_SMALL,
                       relief="flat", padx=4, pady=2, cursor="hand2",
                       activebackground=BTN_HOV,
                       command=lambda m=mode: self._set_camera_mode(m)
                       ).pack(side="left", padx=2, pady=1)
        self._sep(p)
        # Status
        self._lbl_status  = self._row(p, "Status",      "IDLE", ACCENT)
        self._lbl_task    = self._row(p, "Task",         self._scene.task_type.upper())
        self._lbl_skill   = self._row(p, "Skill",        "—")
        self._lbl_instr   = self._row(p, "Instruction",  "—")
        self._lbl_time    = self._row(p, "Sim Time",     "0.00s")
        self._lbl_step    = self._row(p, "Step",         "0")
        self._lbl_speed   = self._row(p, "Speed",        "1.0x")
        self._sep(p)
        # TCP
        tk.Label(p, text="TCP POSITION (m)", bg=PANEL_BG, fg=FG_DIM,
                 font=FONT_SMALL).pack(anchor="w", padx=10, pady=(4,0))
        self._lbl_tcp_x = self._row(p, "X", "0.000")
        self._lbl_tcp_y = self._row(p, "Y", "0.000")
        self._lbl_tcp_z = self._row(p, "Z", "0.000")
        self._sep(p)
        # Joints
        tk.Label(p, text="JOINT ANGLES", bg=PANEL_BG, fg=FG_DIM,
                 font=FONT_SMALL).pack(anchor="w", padx=10, pady=(4,0))
        self._joint_lbls = [self._row(p, f"J{i+1}", "0.0") for i in range(6)]
        self._sep(p)
        # Gripper + I/O
        self._lbl_gripper = self._row(p, "Gripper", "OPEN", "#4CAF50")
        self._do_frame = tk.Frame(p, bg=PANEL_BG)
        self._do_frame.pack(fill="x", padx=10, pady=2)
        self._sep(p)
        # Demo button
        tk.Button(p, text="  DEMO MENU  ", bg="#1a3a5c", fg="#58A6FF",
                   font=FONT_SMALL, relief="flat", padx=10, pady=4,
                   cursor="hand2", activebackground="#2a4a6c",
                   command=self._show_demo_menu).pack(pady=6)
        # Hint
        tk.Label(p,
                 text="SPACE Play  . Step  R Restart\nS Shot  1-6 Camera  +/- Speed",
                 bg=PANEL_BG, fg=FG_DIM, font=("Consolas",8),
                 justify="left").pack(anchor="w", padx=10, pady=4)

    def _sep(self, p):
        tk.Frame(p, bg=BORDER, height=1).pack(fill="x", pady=2)

    def _row(self, p, key, value, fg=FG) -> tk.Label:
        f = tk.Frame(p, bg=PANEL_BG); f.pack(fill="x", padx=10, pady=1)
        tk.Label(f, text=f"{key}:", bg=PANEL_BG, fg=FG_DIM,
                 font=FONT_SMALL, width=13, anchor="w").pack(side="left")
        lbl = tk.Label(f, text=value, bg=PANEL_BG, fg=fg, font=FONT_MONO)
        lbl.pack(side="left")
        return lbl

    def _build_timeline(self) -> None:
        tl = tk.Frame(self._root, bg="#0D1117", height=28,
                       highlightbackground=BORDER, highlightthickness=1)
        tl.grid(row=1, column=0, sticky="ew")
        tl.columnconfigure(1, weight=1)
        tk.Label(tl, text="Progress:", bg="#0D1117", fg=FG_DIM,
                 font=FONT_SMALL).grid(row=0, column=0, padx=8, pady=4)
        self._prog_canvas = tk.Canvas(tl, height=14, bg=PROG_BG,
                                       highlightthickness=0)
        self._prog_canvas.grid(row=0, column=1, sticky="ew", padx=4, pady=7)
        self._lbl_prog = tk.Label(tl, text="0 / 0", bg="#0D1117",
                                   fg=FG_DIM, font=FONT_SMALL)
        self._lbl_prog.grid(row=0, column=2, padx=8)

    def _build_controls(self) -> None:
        ctrl = tk.Frame(self._root, bg=PANEL_BG, height=52,
                         highlightbackground=BORDER, highlightthickness=1)
        ctrl.grid(row=2, column=0, columnspan=2, sticky="ew")
        def btn(txt, cmd, col, fg=FG, bg=BTN_BG):
            b = tk.Button(ctrl, text=txt, command=cmd, bg=bg, fg=fg,
                           font=FONT_SMALL, relief="flat", padx=10, pady=6,
                           activebackground=BTN_HOV, cursor="hand2")
            b.grid(row=0, column=col, padx=3, pady=8)
        btn("  PLAY  ", self._play,    0, "#69F0AE", "#1a3a1a")
        btn("  PAUSE ", self._pause,   1, WARNING,   "#2a2a0a")
        btn("  STEP  ", self._step,    2)
        btn(" RESTART", self._restart, 3, DANGER,    "#2a0a0a")
        tk.Frame(ctrl, bg=BORDER, width=1).grid(row=0, column=4, padx=5, sticky="ns")
        for col, (sp, lbl) in enumerate(
            [(0.25,"0.25x"),(0.5,"0.5x"),(1.0,"1x"),(2.0,"2x"),(4.0,"4x")], 5
        ):
            btn(f" {lbl} ", lambda s=sp: self._set_speed(s), col)
        tk.Frame(ctrl, bg=BORDER, width=1).grid(row=0, column=10, padx=5, sticky="ns")
        btn(" SHOT ", self._screenshot, 11)
        self._lbl_bar = tk.Label(ctrl,
            text="RobotIR Simulator v5.2  |  SPACE Play  .Step  R Restart  1-6 Camera",
            bg=PANEL_BG, fg=FG_DIM, font=FONT_SMALL)
        self._lbl_bar.grid(row=0, column=12, padx=12, sticky="e")
        ctrl.columnconfigure(12, weight=1)

    def _bind_events(self) -> None:
        c = self._canvas
        c.bind("<ButtonPress-1>", lambda e: self._mpre(e))
        c.bind("<B1-Motion>",     self._morbit)
        c.bind("<ButtonPress-3>", lambda e: self._mpre(e))
        c.bind("<B3-Motion>",     self._mpan)
        c.bind("<MouseWheel>",    self._scroll)
        c.bind("<Button-4>",      self._scroll)
        c.bind("<Button-5>",      self._scroll)
        self._root.bind("<space>",  lambda e: self._toggle_pause())
        self._root.bind(".",        lambda e: self._step())
        self._root.bind("<r>",      lambda e: self._restart())
        self._root.bind("<s>",      lambda e: self._screenshot())
        self._root.bind("<plus>",   lambda e: self._anim.speed_up() or self._set_speed(self._anim.speed))
        self._root.bind("<minus>",  lambda e: self._anim.speed_down() or self._set_speed(self._anim.speed))
        self._root.bind("<Escape>", lambda e: self._root.quit())
        for key, mode in KEYBOARD_MAP.items():
            self._root.bind(key, lambda e, m=mode: self._set_camera_mode(m))

    # ── Execution ─────────────────────────────────────────────────────────────

    def _start_execution(self) -> None:
        self._effects.clear_weld()
        for obj in self._scene.objects:
            obj.is_attached = False
            obj.state = "idle"
            obj.inspection_result = ""
        cfg = InterpreterConfig(
            speed=self._anim.speed, motion_steps=15, record_log=True,
            on_instruction=self._on_state_update,
        )
        self._state.reset()
        self._interpreter = Interpreter(self._program, self._state, cfg)
        self._total_instructions = sum(
            len(s.body) for s in self._program.skills.values()
        )
        self._anim.play()
        self._interpreter.run_async()
        self._schedule_render()

    def _play(self) -> None:
        if self._interpreter:
            if self._anim.is_paused:
                self._interpreter.resume(); self._anim.resume()
            elif self._anim.state == PlaybackState.STOPPED:
                self._start_execution()

    def _pause(self) -> None:
        if self._interpreter:
            self._interpreter.pause(); self._anim.pause()

    def _toggle_pause(self) -> None:
        self._pause() if self._anim.is_playing else self._play()

    def _step(self) -> None:
        if self._interpreter:
            if self._anim.is_playing: self._pause()
            self._interpreter.step()
            self._refresh_panel(); self._render()

    def _restart(self) -> None:
        if self._interpreter: self._interpreter.stop()
        self._state.reset()
        self._effects.clear_weld()
        for obj in self._scene.objects:
            obj.is_attached = False; obj.state = "idle"; obj.inspection_result = ""
        self._anim.stop()
        self._task_engine._task_complete = False
        self._root.after(120, self._start_execution)

    def _set_speed(self, speed: float) -> None:
        self._anim.set_speed(speed)
        if self._interpreter: self._interpreter.set_speed(speed)
        self._lbl_speed.config(text=f"{speed}x")

    def _on_robot_change(self) -> None:
        self._robot_id = self._robot_var.get()

    def _set_camera_mode(self, mode: CameraMode) -> None:
        self._camera_mode = mode
        if mode not in (CameraMode.ORBIT, CameraMode.FOLLOW_TCP):
            apply_preset(self._camera, mode)
        self._render()

    def _screenshot(self) -> None:
        try:
            path = filedialog.asksaveasfilename(
                defaultextension=".ps",
                filetypes=[("PostScript","*.ps"),("All","*.*")],
                initialfile="robotir_sim.ps")
            if path:
                self._canvas.postscript(file=path, colormode="color")
                messagebox.showinfo("Saved", f"Screenshot: {path}")
        except Exception as exc:
            messagebox.showerror("Error", str(exc))

    def _show_demo_menu(self) -> None:
        win = tk.Toplevel(self._root)
        win.title("RobotIR Demo Menu")
        win.configure(bg=PANEL_BG)
        win.geometry("340x420")
        win.grab_set()
        tk.Label(win, text="SELECT DEMO PROGRAM", bg=PANEL_BG, fg=FG_TITLE,
                 font=FONT_TITLE, pady=12).pack(fill="x")
        tk.Frame(win, bg=BORDER, height=1).pack(fill="x")
        for demo_name, demo_path in DEMO_PROGRAMS.items():
            def _launch(path=demo_path, name=demo_name):
                win.destroy()
                self._load_program(path, name)
            tk.Button(win, text=f"  {demo_name}", bg=BTN_BG, fg=FG,
                       font=FONT_MONO, relief="flat", anchor="w",
                       padx=20, pady=8, cursor="hand2",
                       activebackground=BTN_HOV,
                       command=_launch).pack(fill="x", padx=10, pady=2)
        tk.Button(win, text="Cancel", bg=DANGER, fg=FG, font=FONT_SMALL,
                   relief="flat", padx=10, pady=4, cursor="hand2",
                   command=win.destroy).pack(pady=10)

    def _load_program(self, path: str, name: str) -> None:
        from robotir.compiler import Compiler, CompilerOptions
        from robotir.capability.profile import RobotProfile
        from pathlib import Path as _P
        import robotir.backend.ur.backend
        root_dir = _P(__file__).parent.parent.parent.parent.parent
        yaml_path = root_dir / path
        if not yaml_path.exists():
            messagebox.showerror("Not found", str(yaml_path))
            return
        profile = RobotProfile.from_yaml_file(
            root_dir / "src/robotir/capability/profiles/ur5e.yaml"
        )
        opts = CompilerOptions(backend="urscript", profile=profile,
                               stop_on_analysis_error=False,
                               stop_on_safety_error=False)
        result = Compiler().compile_file(str(yaml_path), opts)
        if not result.program:
            messagebox.showerror("Compile error", result.error_message)
            return
        if self._interpreter: self._interpreter.stop()
        self._program = result.program
        self._scene = detect_scene(name + " " + path, path)
        self._task_engine = TaskEngine(self._scene.objects, self._effects)
        self._task_engine.set_task(self._scene.task_type)
        if self._scene.conveyor_speed > 0:
            self._task_engine.set_conveyor(self._scene.conveyor_speed)
        self._root.title(f"RobotIR Simulator — {self._scene.name}")
        self._lbl_scene.config(text=self._scene.name)
        self._lbl_task.config(text=self._scene.task_type.upper())
        self._state.reset(); self._anim.stop()
        self._root.after(100, self._start_execution)

    # ── Render loop ──────────────────────────────────────────────────────────

    def _schedule_render(self) -> None:
        self._render()
        self._refresh_panel()
        self._update_progress()
        self._update_camera_follow()
        now = time.monotonic()
        dt = (now - self._last_render_time) * self._anim.speed
        self._last_render_time = now
        self._task_engine.update(self._state, dt)
        self._effects.tick(self._anim.speed)
        self._root.after(self._anim.frame_ms, self._schedule_render)

    def _render(self) -> None:
        c = self._canvas
        c.delete("all")
        self._scene_renderer.draw(c, self._camera)
        self._draw_trajectory(c)
        self._obj_renderer.draw_all(c, self._camera, self._scene.objects)
        self._effects.draw(c, self._camera)
        self._robot_renderer.draw(c, self._camera, self._state, self._robot_id)
        self._draw_hud(c)

    def _draw_trajectory(self, c) -> None:
        pts = self._state.trajectory
        if len(pts) < 2: return
        total = len(pts)
        for i in range(total - 1):
            p0, p1 = pts[i], pts[i+1]
            pt0 = self._camera.project(p0.x, p0.y, p0.z)
            pt1 = self._camera.project(p1.x, p1.y, p1.z)
            if pt0 and pt1:
                prog = i / max(total-1, 1)
                color = TRAJ_DONE if prog < 0.9 else "#00E5FF"
                c.create_line(pt0.x, pt0.y, pt1.x, pt1.y,
                               fill=color, width=2 if prog < 0.9 else 3,
                               tags="traj")

    def _draw_hud(self, c) -> None:
        s = self._state
        sc = {"RUNNING":"#4CAF50","MOVING":"#2196F3","PAUSED":"#FFC107",
              "WAITING":"#FF9800","COMPLETED":"#00BCD4",
              "ERROR":"#F44336"}.get(s.status.name, FG_DIM)
        # Top bar
        c.create_rectangle(0, 0, CANVAS_W, 24, fill="#0D1117", outline="")
        c.create_text(8, 12, anchor="w", fill=FG, font=FONT_SMALL,
                      text=f"Scene: {self._scene.name}   "
                           f"Skill: {s.current_skill or '-'}   "
                           f"Instr: {s.current_instruction or '-'}   "
                           f"Step {s.instruction_index}")
        # Status right
        done_txt = "  TASK COMPLETE" if self._task_engine.task_complete else ""
        c.create_text(CANVAS_W-8, 12, anchor="e", fill=sc, font=FONT_SMALL,
                      text=f"{s.status.name}  t={s.execution_time:.1f}s  "
                           f"x{self._anim.speed}{done_txt}")
        # Task complete banner
        if self._task_engine.task_complete:
            c.create_rectangle(CANVAS_W//2-120, CANVAS_H//2-28,
                                CANVAS_W//2+120, CANVAS_H//2+28,
                                fill="#1a3a1a", outline="#69F0AE", width=2)
            c.create_text(CANVAS_W//2, CANVAS_H//2, text="TASK COMPLETE",
                           fill="#69F0AE", font=("Consolas",18,"bold"))

    def _on_state_update(self, state: RobotState) -> None:
        self._task_engine.on_state_update(state)
        self._root.after_idle(self._refresh_panel)

    def _update_progress(self) -> None:
        pc = self._prog_canvas; pc.delete("all")
        w = pc.winfo_width() or 600; h = pc.winfo_height() or 14
        total = max(self._total_instructions, 1)
        done = self._state.instruction_index
        frac = min(1.0, done / total)
        pc.create_rectangle(0, 0, w, h, fill=PROG_BG, outline="")
        if frac > 0:
            pc.create_rectangle(0, 0, w*frac, h, fill=PROG_FG, outline="")
        for i in range(0, 11):
            x = int(w * i / 10)
            pc.create_line(x, h-4, x, h, fill=BORDER, width=1)
        self._lbl_prog.config(text=f"{done} / {total}")

    def _update_camera_follow(self) -> None:
        if self._camera_mode == CameraMode.FOLLOW_TCP:
            tcp = self._state.tcp_pose
            update_follow_tcp(self._camera, tcp.x, tcp.y, tcp.z)

    def _refresh_panel(self) -> None:
        import math as _m
        s = self._state
        sc = {"RUNNING":"#4CAF50","MOVING":"#2196F3","PAUSED":"#FFC107",
              "WAITING":"#FF9800","COMPLETED":"#00BCD4","ERROR":"#F44336"
              }.get(s.status.name, FG_DIM)
        self._lbl_status.config(text=s.status.name, fg=sc)
        self._lbl_skill.config(text=s.current_skill or "—")
        self._lbl_instr.config(text=s.current_instruction or "—")
        self._lbl_time.config(text=f"{s.execution_time:.2f}s")
        self._lbl_step.config(text=str(s.instruction_index))
        self._lbl_speed.config(text=f"{self._anim.speed}x")
        tcp = s.tcp_pose
        self._lbl_tcp_x.config(text=f"{tcp.x:+.3f}")
        self._lbl_tcp_y.config(text=f"{tcp.y:+.3f}")
        self._lbl_tcp_z.config(text=f"{tcp.z:+.3f}")
        gc = "#4CAF50" if s.gripper.name == "CLOSED" else "#FF5722"
        self._lbl_gripper.config(text=s.gripper.name, fg=gc)
        for i, lbl in enumerate(self._joint_lbls):
            a = s.joint_angles[i] if i < len(s.joint_angles) else 0.0
            lbl.config(text=f"{_m.degrees(a):+6.1f}")
        for w in self._do_frame.winfo_children(): w.destroy()
        for ch, val in sorted(s.digital_io.outputs.items()):
            col = "#4CAF50" if val else "#555"
            tk.Label(self._do_frame, text=f"DO{ch}={'1' if val else '0'}",
                     bg=col, fg="white", font=FONT_SMALL, padx=3, pady=1
                     ).pack(side="left", padx=1, pady=2)

    # ── Mouse ─────────────────────────────────────────────────────────────────

    def _mpre(self, event) -> None:
        self._mouse_last = (event.x, event.y)

    def _morbit(self, event) -> None:
        if self._camera_mode not in (CameraMode.ORBIT, CameraMode.FOLLOW_TCP,
                                      CameraMode.FOLLOW_BASE): return
        dx = event.x - self._mouse_last[0]
        dy = event.y - self._mouse_last[1]
        self._camera.orbit(dx*0.35, -dy*0.35)
        self._mouse_last = (event.x, event.y)

    def _mpan(self, event) -> None:
        dx = event.x - self._mouse_last[0]
        dy = event.y - self._mouse_last[1]
        self._camera.pan(-dx*0.003, dy*0.003)
        self._mouse_last = (event.x, event.y)

    def _scroll(self, event) -> None:
        factor = 0.88 if (event.num == 4 or event.delta > 0) else 1.12
        self._camera.zoom(factor)

    def run(self) -> None:
        self._root.mainloop()

    def close(self) -> None:
        if self._interpreter: self._interpreter.stop()
        self._root.quit(); self._root.destroy()
