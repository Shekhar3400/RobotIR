"""
RobotIR 3D Viewer — Version 5.1 (Professional Edition).

Full-featured industrial visualization built on tkinter.
No external dependencies required.

Features:
  Articulated robot models (UR5e / IRB2600 / Panda)
  Industrial scene (floor, workbench, pallet, conveyor, boxes)
  All camera modes (orbit, top, front, side, follow-TCP, follow-robot)
  Gripper animation
  Trajectory visualization (green done / gray future / glowing TCP)
  Multi-robot switching
  Execution timeline + progress bar
  Full information panel
  Screenshot export
  Dark professional UI
"""
from __future__ import annotations
import math, threading, time
import tkinter as tk
from tkinter import filedialog, messagebox
from pathlib import Path
from robotir.ir.program import Program
from robotir.runtime.interpreter import Interpreter, InterpreterConfig
from robotir.runtime.robot_state import ExecutionStatus, RobotState, Vec3
from robotir.visualizer3d.animation import AnimationController, PlaybackState
from robotir.visualizer3d.camera_modes import (
    CameraMode, KEYBOARD_MAP, MODE_LABELS,
    apply_preset, update_follow_tcp,
)
from robotir.visualizer3d.robot import RobotRenderer
from robotir.visualizer3d.scene import Camera
from robotir.visualizer3d.scene_objects import SceneRenderer

# ── Palette ─────────────────────────────────────────────────────────────────
BG       = "#0D1117"
PANEL_BG = "#161B22"
BORDER   = "#30363D"
ACCENT   = "#238636"
DANGER   = "#DA3633"
WARNING  = "#E3B341"
FG       = "#E6EDF3"
FG_DIM   = "#8B949E"
FG_TITLE = "#58A6FF"
BTN_BG   = "#21262D"
BTN_HOV  = "#30363D"
BTN_ACT  = "#238636"
TRAJ_DONE   = "#2EA043"
TRAJ_FUTURE = "#30363D"
PROG_BG     = "#161B22"
PROG_FG     = "#2EA043"
FONT_MONO  = ("Consolas", 10)
FONT_SMALL = ("Consolas", 9)
FONT_TITLE = ("Consolas", 12, "bold")
FONT_H2    = ("Consolas", 11, "bold")
CANVAS_W = 920
CANVAS_H = 620
PANEL_W  = 290


ROBOT_OPTIONS = [
    ("ur5e",         "UR5e (Universal Robots)"),
    ("irb2600",      "IRB2600 (ABB)"),
    ("franka_panda", "Panda (Franka)"),
]


class RobotIRViewer:
    """Main 3D viewer window."""

    def __init__(self, program: Program, title: str = "RobotIR 3D Viewer",
                 auto_start: bool = True) -> None:
        self._program = program
        self._title = title
        self._auto_start = auto_start
        self._state = RobotState()
        self._camera = Camera(viewport_w=CANVAS_W, viewport_h=CANVAS_H)
        self._camera_mode = CameraMode.ORBIT
        self._anim = AnimationController()
        self._robot_renderer = RobotRenderer()
        self._scene_renderer = SceneRenderer()
        self._interpreter: Interpreter | None = None
        self._robot_id = "ur5e"
        self._mouse_last = (0, 0)
        self._total_instructions = 0
        self._root = tk.Tk()
        self._root.title(title)
        self._root.configure(bg=BG)
        self._root.resizable(True, True)
        self._build_ui()
        if auto_start:
            self._root.after(400, self._start_execution)

    # ── UI Construction ──────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        self._root.columnconfigure(0, weight=1)
        self._root.columnconfigure(1, weight=0)
        self._root.rowconfigure(0, weight=1)
        self._root.rowconfigure(1, weight=0)
        self._root.rowconfigure(2, weight=0)

        self._canvas = tk.Canvas(self._root, width=CANVAS_W, height=CANVAS_H,
                                  bg=BG, highlightthickness=0)
        self._canvas.grid(row=0, column=0, sticky="nsew", padx=0, pady=0)

        panel = tk.Frame(self._root, bg=PANEL_BG, width=PANEL_W,
                          highlightbackground=BORDER, highlightthickness=1)
        panel.grid(row=0, column=1, rowspan=2, sticky="nsew", padx=0, pady=0)
        panel.columnconfigure(0, weight=1)
        self._build_panel(panel)

        self._build_timeline()
        self._build_controls()
        self._bind_events()

    def _build_panel(self, parent: tk.Frame) -> None:
        # Title
        tk.Label(parent, text="ROBOTIR RUNTIME", bg=PANEL_BG, fg=FG_TITLE,
                 font=FONT_TITLE, pady=10).pack(fill="x")
        self._sep(parent)

        # Robot selector
        tk.Label(parent, text="ROBOT MODEL", bg=PANEL_BG, fg=FG_DIM,
                 font=FONT_SMALL).pack(anchor="w", padx=10, pady=(4,0))
        self._robot_var = tk.StringVar(value="ur5e")
        sel_frame = tk.Frame(parent, bg=PANEL_BG)
        sel_frame.pack(fill="x", padx=10, pady=2)
        for rid, label in ROBOT_OPTIONS:
            tk.Radiobutton(
                sel_frame, text=label, variable=self._robot_var, value=rid,
                bg=PANEL_BG, fg=FG, selectcolor=ACCENT,
                activebackground=PANEL_BG, activeforeground=FG,
                font=FONT_SMALL, command=self._on_robot_change,
            ).pack(anchor="w")
        self._sep(parent)

        # Camera selector
        tk.Label(parent, text="CAMERA", bg=PANEL_BG, fg=FG_DIM,
                 font=FONT_SMALL).pack(anchor="w", padx=10, pady=(4,0))
        cam_frame = tk.Frame(parent, bg=PANEL_BG)
        cam_frame.pack(fill="x", padx=10, pady=2)
        self._cam_var = tk.StringVar(value="ORBIT")
        for i, (mode, label) in enumerate(MODE_LABELS.items()):
            col = i % 2
            row = i // 2
            if col == 0:
                row_frame = tk.Frame(cam_frame, bg=PANEL_BG)
                row_frame.pack(fill="x")
            b = tk.Button(
                row_frame, text=label,
                bg=BTN_BG, fg=FG, font=FONT_SMALL,
                relief="flat", padx=6, pady=2,
                activebackground=BTN_HOV, cursor="hand2",
                command=lambda m=mode: self._set_camera_mode(m),
            )
            b.pack(side="left", padx=2, pady=1)
        self._sep(parent)

        # Status
        self._lbl_status = self._row(parent, "Status", "IDLE", ACCENT)
        self._lbl_skill  = self._row(parent, "Skill", "—")
        self._lbl_instr  = self._row(parent, "Instruction", "—")
        self._lbl_time   = self._row(parent, "Sim Time", "0.00s")
        self._lbl_step   = self._row(parent, "Step", "0")
        self._lbl_speed  = self._row(parent, "Speed", "1.0x")
        self._sep(parent)

        # TCP
        tk.Label(parent, text="TCP POSITION (m)", bg=PANEL_BG, fg=FG_DIM,
                 font=FONT_SMALL).pack(anchor="w", padx=10, pady=(4,0))
        self._lbl_tcp_x = self._row(parent, "X", "0.000")
        self._lbl_tcp_y = self._row(parent, "Y", "0.000")
        self._lbl_tcp_z = self._row(parent, "Z", "0.000")
        self._sep(parent)

        # Joints
        tk.Label(parent, text="JOINT ANGLES (deg)", bg=PANEL_BG, fg=FG_DIM,
                 font=FONT_SMALL).pack(anchor="w", padx=10, pady=(4,0))
        self._joint_lbls = [self._row(parent, f"J{i+1}", "0.0 deg") for i in range(6)]
        self._sep(parent)

        # I/O & Gripper
        tk.Label(parent, text="I/O STATE", bg=PANEL_BG, fg=FG_DIM,
                 font=FONT_SMALL).pack(anchor="w", padx=10, pady=(4,0))
        self._lbl_gripper = self._row(parent, "Gripper", "OPEN", "#4CAF50")
        self._do_frame = tk.Frame(parent, bg=PANEL_BG)
        self._do_frame.pack(fill="x", padx=10, pady=2)
        self._sep(parent)

        # Variables
        tk.Label(parent, text="VARIABLES", bg=PANEL_BG, fg=FG_DIM,
                 font=FONT_SMALL).pack(anchor="w", padx=10, pady=(4,0))
        self._var_text = tk.Text(parent, height=5, bg="#0D1117", fg=FG,
                                  font=FONT_SMALL, relief="flat",
                                  state="disabled", insertbackground=FG)
        self._var_text.pack(fill="x", padx=10, pady=2)

        # Keyboard shortcuts hint
        self._sep(parent)
        hint = "SPACE Play/Pause  .  Step\nR Restart  S Screenshot\n1-6 Camera  +/- Speed"
        tk.Label(parent, text=hint, bg=PANEL_BG, fg=FG_DIM,
                 font=("Consolas", 8), justify="left").pack(anchor="w", padx=10, pady=4)

    def _sep(self, parent):
        tk.Frame(parent, bg=BORDER, height=1).pack(fill="x", pady=2)

    def _row(self, parent, key: str, value: str, fg: str = FG) -> tk.Label:
        f = tk.Frame(parent, bg=PANEL_BG)
        f.pack(fill="x", padx=10, pady=1)
        tk.Label(f, text=f"{key}:", bg=PANEL_BG, fg=FG_DIM,
                 font=FONT_SMALL, width=12, anchor="w").pack(side="left")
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

        self._progress_canvas = tk.Canvas(tl, height=14, bg=PROG_BG,
                                           highlightthickness=0)
        self._progress_canvas.grid(row=0, column=1, sticky="ew", padx=4, pady=7)

        self._lbl_progress = tk.Label(tl, text="0 / 0", bg="#0D1117",
                                       fg=FG_DIM, font=FONT_SMALL)
        self._lbl_progress.grid(row=0, column=2, padx=8)

    def _build_controls(self) -> None:
        ctrl = tk.Frame(self._root, bg=PANEL_BG, height=52,
                         highlightbackground=BORDER, highlightthickness=1)
        ctrl.grid(row=2, column=0, columnspan=2, sticky="ew")

        def btn(text, cmd, col, fg=FG, bg=BTN_BG):
            b = tk.Button(ctrl, text=text, command=cmd,
                           bg=bg, fg=fg, font=FONT_SMALL,
                           relief="flat", padx=12, pady=6,
                           activebackground=BTN_HOV, cursor="hand2")
            b.grid(row=0, column=col, padx=3, pady=8)
            return b

        btn("  PLAY  ", self._play,    0, fg="#69F0AE", bg="#1a3a1a")
        btn("  PAUSE ", self._pause,   1, fg=WARNING,   bg="#2a2a0a")
        btn("  STEP  ", self._step,    2)
        btn(" RESTART", self._restart, 3, fg=DANGER, bg="#2a0a0a")

        tk.Frame(ctrl, bg=BORDER, width=1).grid(row=0, column=4, padx=6, sticky="ns")

        for col, (speed, label) in enumerate([
            (0.25, "0.25x"), (0.5, "0.5x"), (1.0, "1x"),
            (2.0, "2x"), (4.0, "4x")
        ], start=5):
            btn(f" {label} ", lambda s=speed: self._set_speed(s), col)

        tk.Frame(ctrl, bg=BORDER, width=1).grid(row=0, column=10, padx=6, sticky="ns")
        btn(" SHOT ", self._screenshot, 11)

        # Status bar
        self._lbl_bar = tk.Label(ctrl,
            text="RobotIR v5  |  SPACE Play  .  Step  R Restart  1-6 Camera  S Screenshot",
            bg=PANEL_BG, fg=FG_DIM, font=FONT_SMALL)
        self._lbl_bar.grid(row=0, column=12, padx=12, sticky="e")
        ctrl.columnconfigure(12, weight=1)

    def _bind_events(self) -> None:
        c = self._canvas
        c.bind("<ButtonPress-1>", lambda e: self._mouse_press(e, "orbit"))
        c.bind("<B1-Motion>",     self._mouse_orbit)
        c.bind("<ButtonPress-3>", lambda e: self._mouse_press(e, "pan"))
        c.bind("<B3-Motion>",     self._mouse_pan)
        c.bind("<MouseWheel>",    self._scroll)
        c.bind("<Button-4>",      self._scroll)
        c.bind("<Button-5>",      self._scroll)
        self._root.bind("<space>", lambda e: self._toggle_pause())
        self._root.bind(".",       lambda e: self._step())
        self._root.bind("<r>",     lambda e: self._restart())
        self._root.bind("<s>",     lambda e: self._screenshot())
        self._root.bind("<plus>",  lambda e: self._speed_up())
        self._root.bind("<minus>", lambda e: self._speed_down())
        self._root.bind("<Escape>",lambda e: self._root.quit())
        for key, mode in KEYBOARD_MAP.items():
            self._root.bind(key, lambda e, m=mode: self._set_camera_mode(m))

    # ── Execution ────────────────────────────────────────────────────────────

    def _start_execution(self) -> None:
        cfg = InterpreterConfig(
            speed=self._anim.speed, motion_steps=15,
            record_log=True, on_instruction=self._on_state_update,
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
        self._state.reset(); self._anim.stop()
        self._root.after(120, self._start_execution)

    def _set_speed(self, speed: float) -> None:
        self._anim.set_speed(speed)
        if self._interpreter: self._interpreter.set_speed(speed)
        self._lbl_speed.config(text=f"{speed}x")

    def _speed_up(self) -> None:
        self._anim.speed_up(); self._set_speed(self._anim.speed)

    def _speed_down(self) -> None:
        self._anim.speed_down(); self._set_speed(self._anim.speed)

    def _on_robot_change(self) -> None:
        self._robot_id = self._robot_var.get()
        self._render()

    def _set_camera_mode(self, mode: CameraMode) -> None:
        self._camera_mode = mode
        if mode != CameraMode.ORBIT and mode != CameraMode.FOLLOW_TCP:
            apply_preset(self._camera, mode)
        self._render()

    def _screenshot(self) -> None:
        try:
            path = filedialog.asksaveasfilename(
                defaultextension=".ps",
                filetypes=[("PostScript", "*.ps"), ("All", "*.*")],
                initialfile="robotir_screenshot.ps",
            )
            if path:
                self._canvas.postscript(file=path, colormode="color")
                messagebox.showinfo("Saved", f"Screenshot: {path}")
        except Exception as exc:
            messagebox.showerror("Error", str(exc))

    # ── Render loop ──────────────────────────────────────────────────────────

    def _schedule_render(self) -> None:
        self._render()
        self._refresh_panel()
        self._update_progress()
        self._update_camera_follow()
        self._root.after(self._anim.frame_ms, self._schedule_render)

    def _render(self) -> None:
        c = self._canvas
        c.delete("all")
        self._scene_renderer.draw(c, self._camera)
        self._draw_trajectory(c)
        self._robot_renderer.draw(c, self._camera, self._state, self._robot_id)
        self._draw_hud(c)

    def _draw_trajectory(self, c) -> None:
        pts = self._state.trajectory
        if len(pts) < 2:
            return
        total = len(pts)
        for i in range(total - 1):
            p0, p1 = pts[i], pts[i + 1]
            pt0 = self._camera.project(p0.x, p0.y, p0.z)
            pt1 = self._camera.project(p1.x, p1.y, p1.z)
            if pt0 and pt1:
                progress = i / max(total - 1, 1)
                color = TRAJ_DONE if progress < 0.92 else "#00E5FF"
                width = 2 if progress < 0.92 else 3
                c.create_line(pt0.x, pt0.y, pt1.x, pt1.y,
                               fill=color, width=width, tags="traj")

    def _draw_hud(self, c) -> None:
        s = self._state
        status_colors = {
            ExecutionStatus.RUNNING:   "#4CAF50",
            ExecutionStatus.MOVING:    "#2196F3",
            ExecutionStatus.PAUSED:    "#FFC107",
            ExecutionStatus.WAITING:   "#FF9800",
            ExecutionStatus.COMPLETED: "#00BCD4",
            ExecutionStatus.ERROR:     "#F44336",
            ExecutionStatus.IDLE:      FG_DIM,
        }
        sc = status_colors.get(s.status, FG_DIM)

        # Top-left HUD
        c.create_rectangle(0, 0, 380, 22, fill="#0D1117CC", outline="", tags="hud")
        c.create_text(8, 11, anchor="w", fill=FG,
                      text=f"Skill: {s.current_skill or '-'}   "
                           f"Instr: {s.current_instruction or '-'}   "
                           f"Step: {s.instruction_index}",
                      font=FONT_SMALL, tags="hud")

        # Bottom-left status
        c.create_rectangle(0, CANVAS_H-22, 320, CANVAS_H,
                            fill="#0D1117CC", outline="", tags="hud")
        c.create_text(8, CANVAS_H-11, anchor="w", fill=sc,
                      text=f"Status: {s.status.name}   "
                           f"t={s.execution_time:.2f}s   "
                           f"Speed: {self._anim.speed}x   "
                           f"Robot: {self._robot_id}",
                      font=FONT_SMALL, tags="hud")

        # Camera mode label top-right
        mode_lbl = MODE_LABELS.get(self._camera_mode, "")
        c.create_text(CANVAS_W - 8, 11, anchor="e", fill=FG_DIM,
                      text=f"Cam: {mode_lbl}", font=FONT_SMALL, tags="hud")

    def _update_progress(self) -> None:
        pc = self._progress_canvas
        pc.delete("all")
        w = pc.winfo_width() or 600
        h = pc.winfo_height() or 14

        total = max(self._total_instructions, 1)
        done = self._state.instruction_index
        frac = min(1.0, done / total)

        pc.create_rectangle(0, 0, w, h, fill=PROG_BG, outline="")
        if frac > 0:
            pc.create_rectangle(0, 0, w * frac, h, fill=PROG_FG, outline="")

        # Tick marks
        for i in range(0, 11):
            x = int(w * i / 10)
            pc.create_line(x, h - 4, x, h, fill=BORDER, width=1)

        self._lbl_progress.config(text=f"{done} / {total}")

    def _update_camera_follow(self) -> None:
        if self._camera_mode == CameraMode.FOLLOW_TCP:
            tcp = self._state.tcp_pose
            update_follow_tcp(self._camera, tcp.x, tcp.y, tcp.z)

    # ── Panel ────────────────────────────────────────────────────────────────

    def _on_state_update(self, state: RobotState) -> None:
        self._root.after_idle(self._refresh_panel)

    def _refresh_panel(self) -> None:
        import math as _m
        s = self._state
        sc = {"RUNNING":"#4CAF50","MOVING":"#2196F3","PAUSED":"#FFC107",
              "WAITING":"#FF9800","COMPLETED":"#00BCD4",
              "ERROR":"#F44336"}.get(s.status.name, FG_DIM)
        self._lbl_status.config(text=s.status.name, fg=sc)
        self._lbl_skill.config(text=s.current_skill or "—")
        self._lbl_instr.config(text=s.current_instruction or "—")
        self._lbl_time.config(text=f"{s.execution_time:.2f}s")
        self._lbl_step.config(text=str(s.instruction_index))
        self._lbl_speed.config(text=f"{self._anim.speed}x")
        self._lbl_tcp_x.config(text=f"{s.tcp_pose.x:+.4f}")
        self._lbl_tcp_y.config(text=f"{s.tcp_pose.y:+.4f}")
        self._lbl_tcp_z.config(text=f"{s.tcp_pose.z:+.4f}")
        gc = "#4CAF50" if s.gripper.name == "CLOSED" else "#FF5722"
        self._lbl_gripper.config(text=s.gripper.name, fg=gc)
        for i, lbl in enumerate(self._joint_lbls):
            angle = s.joint_angles[i] if i < len(s.joint_angles) else 0.0
            lbl.config(text=f"{_m.degrees(angle):+7.1f} deg")
        # Digital outputs
        for w in self._do_frame.winfo_children(): w.destroy()
        for ch, val in sorted(s.digital_io.outputs.items()):
            c = "#4CAF50" if val else "#555"
            tk.Label(self._do_frame, text=f"DO{ch}={'ON' if val else 'OFF'}",
                     bg=c, fg="white", font=FONT_SMALL, padx=3, pady=1
                     ).pack(side="left", padx=1, pady=2)
        # Variables
        self._var_text.config(state="normal")
        self._var_text.delete("1.0", "end")
        for k, v in list(s.variables.items())[:6]:
            self._var_text.insert("end", f"{k}: {str(v)[:18]}\n")
        self._var_text.config(state="disabled")

    # ── Mouse ────────────────────────────────────────────────────────────────

    def _mouse_press(self, event, mode) -> None:
        self._mouse_last = (event.x, event.y)
        self._mouse_mode = mode

    def _mouse_orbit(self, event) -> None:
        if self._camera_mode not in (CameraMode.ORBIT, CameraMode.FOLLOW_TCP,
                                     CameraMode.FOLLOW_BASE):
            return
        dx = event.x - self._mouse_last[0]
        dy = event.y - self._mouse_last[1]
        self._camera.orbit(dx * 0.35, -dy * 0.35)
        self._mouse_last = (event.x, event.y)
        self._render()

    def _mouse_pan(self, event) -> None:
        dx = event.x - self._mouse_last[0]
        dy = event.y - self._mouse_last[1]
        self._camera.pan(-dx * 0.003, dy * 0.003)
        self._mouse_last = (event.x, event.y)
        self._render()

    def _scroll(self, event) -> None:
        factor = 0.88 if (event.num == 4 or event.delta > 0) else 1.12
        self._camera.zoom(factor)
        self._render()

    # ── Public API ───────────────────────────────────────────────────────────

    def run(self) -> None:
        self._root.mainloop()

    def close(self) -> None:
        if self._interpreter: self._interpreter.stop()
        self._root.quit()
        self._root.destroy()
