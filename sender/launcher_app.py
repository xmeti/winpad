"""Small always-there GUI wrapper around server.py.

Replaces having to remember/open two separate .bat files (mirror vs extend)
and a terminal window: pick a mode, hit Start, read the connection URL off
the log panel. Under the hood this just spawns `server.py --mode <mode>` as
a subprocess with the venv's own python.exe and streams its output into a
text box -- server.py itself is untouched and still works standalone from
run_sender.bat / run_sender_extend.bat if ever needed.

Windows-only, like the rest of this project (DXGI/virtual-display-driver
are Windows APIs) -- "run on any system" here means "any Windows PC this
folder is copied to, without having to fuss with a terminal each time," not
literal macOS/Linux portability. See Instructions.md for why.
"""

from __future__ import annotations

import math
import queue
import re
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import font as tkfont
from tkinter import ttk

BASE_DIR = Path(__file__).resolve().parent
PYTHON_EXE = BASE_DIR / ".venv" / "Scripts" / "python.exe"
SERVER_SCRIPT = BASE_DIR / "server.py"

AUTHOR_URL = "https://github.com/xmeti"
DONATE_URL = "https://donatr.ee/xmeti"

# Only one running copy makes sense -- a second one would try to bind the
# same server port and just fail, or worse, race the first one's Start/Stop
# state. Named kernel mutex rather than e.g. a lock file: Windows releases
# it automatically the instant the process dies for any reason (crash,
# Task Manager kill, normal exit), so there's no stale-lock cleanup to get
# wrong.
SINGLE_INSTANCE_MUTEX_NAME = "WinPad_SingleInstance_9F3B2C7A"
WINDOW_TITLE = "WinPad"

URL_RE = re.compile(r"https?://[^\s]+:\d+")
CREATE_NO_WINDOW = 0x08000000  # avoid a second console flashing behind the GUI

# Same instrument-panel token system as receiver/index.html (dark graphite,
# cyan "link" accent, mono face reserved for data/log readouts vs. a plain
# sans for labels) -- Tkinter can't share CSS with the iPad page, so the
# palette/roles are just re-declared here to keep the two surfaces (Windows
# control panel, iPad HUD) reading as one product instead of two.
BG = "#05060a"
SURFACE = "#12151b"
SURFACE_2 = "#1a1e26"
BORDER = "#262b33"
TEXT = "#e7eaee"
TEXT_DIM = "#8a9099"
ACCENT = "#4cc2ff"
ACCENT_ACTIVE = "#7ad4ff"
LIVE = "#33d17a"
LOST = "#f0455c"
DONATE = "#f7931a"
DONATE_ACTIVE = "#ffa940"
UI_FONT = ("Segoe UI", 10)
UI_FONT_BOLD = ("Segoe UI", 10, "bold")
TITLE_FONT = ("Segoe UI", 15, "bold")
MONO_FONT = ("Consolas", 10)
MONO_FONT_BOLD = ("Consolas", 11, "bold")

# (label, width, height, refresh_hz, max_bitrate_bps) -- only used in Extend
# mode. Each iPad profile matches that model's real panel resolution exactly
# (all current iPads are a 4:3-ish ratio, not 16:9), so the receiver page
# fills the whole screen with real, unscaled pixels instead of letterboxing.
# Only the two Pro models get a 120Hz entry -- Pro is the only line with a
# ProMotion (adaptive up to 120Hz) panel; Air/base iPad/mini are physically
# capped at 60Hz, so offering 120 for them would just be a request the
# panel can't honor. vdd_settings.xml's <global><g_refresh_rate> entries
# already include 120 (and higher) for every listed resolution, so
# 2752x2064@120 is a real mode, not just a request -- confirmed via
# probe_resolution.bat after the driver picked up the config (see
# Instructions.md).
#
# max_bitrate_bps scales with each panel's pixel count, proportional to the
# 2752x2064 baseline's measured-good ~3.52 bits/px/sec at 60Hz and ~4.23 at
# 120Hz (see hw_encoder.py's own reasoning) -- more pixels costs more bits
# for the same perceived sharpness, so a flat bitrate across every
# resolution would either starve the biggest panel or waste bandwidth on
# the smallest one.
#
# Needs a matching <resolution> entry in C:\VirtualDisplayDriver\vdd_settings.xml
# (see Instructions.md) -- if that entry is missing, applying it below will
# fail with a clear message rather than silently doing nothing.
RESOLUTIONS = [
    # M4 and M5 Pro models share the exact same panels (Apple didn't change
    # them between generations), so they're one merged entry each instead
    # of duplicate rows with identical width/height/refresh/bitrate --
    # trimmed down from separate M4/M5 rows after the dropdown got long
    # enough to be confusing with functionally-identical duplicates in it.
    ("iPad Pro 13\" (M4/M5) @120Hz -- 2752x2064, native, no letterbox", 2752, 2064, 120, 24_000_000),
    ("iPad Pro 13\" (M4/M5) @60Hz -- 2752x2064, native, no letterbox", 2752, 2064, 60, 20_000_000),
    ("iPad Pro 11\" (M4/M5) @120Hz -- 2420x1668, native, no letterbox", 2420, 1668, 120, 17_000_000),
    ("iPad Pro 11\" (M4/M5) @60Hz -- 2420x1668, native, no letterbox", 2420, 1668, 60, 14_000_000),
    ("iPad Air 13\" (M2) @60Hz -- 2732x2048, native, no letterbox", 2732, 2048, 60, 20_000_000),
    ("iPad Air 11\" (M2) @60Hz -- 2360x1640, native, no letterbox", 2360, 1640, 60, 13_500_000),
    ("iPad (10th/11th gen) @60Hz -- 2360x1640, native, no letterbox", 2360, 1640, 60, 13_500_000),
    ("iPad mini (A17 Pro) @60Hz -- 2266x1488, native, no letterbox", 2266, 1488, 60, 12_000_000),
    ("2560x1440 @60Hz", 2560, 1440, 60, 20_000_000),
    ("1920x1080 @60Hz", 1920, 1080, 60, 20_000_000),
]
DEFAULT_RESOLUTION_LABEL = RESOLUTIONS[0][0]
# Shown (not a real entry in RESOLUTIONS) whenever Mirror mode is selected,
# since Mirror always captures the primary display at its own native
# resolution -- picking an iPad profile would be misleading there.
AUTO_RESOLUTION_LABEL = "Auto -- mirrors your primary display's own resolution"


def _lerp_color(c1: str, c2: str, t: float) -> str:
    """Blend two '#rrggbb' colors -- used to fake an opacity pulse on the
    status dot (Tkinter label foreground has no alpha channel, but fading
    toward the header's own background color reads the same to the eye)."""
    t = max(0.0, min(1.0, t))
    r1, g1, b1 = int(c1[1:3], 16), int(c1[3:5], 16), int(c1[5:7], 16)
    r2, g2, b2 = int(c2[1:3], 16), int(c2[3:5], 16), int(c2[5:7], 16)
    r = round(r1 + (r2 - r1) * t)
    g = round(g1 + (g2 - g1) * t)
    b = round(b1 + (b2 - b1) * t)
    return f"#{r:02x}{g:02x}{b:02x}"


def _make_tray_image():
    """Small dark-square + cyan-dot glyph for the system tray -- reuses the
    same status-dot motif as the main window's header and the receiver
    page's HUD, so the tray icon reads as the same product rather than a
    generic placeholder."""
    from PIL import Image, ImageDraw

    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((2, 2, size - 2, size - 2), radius=14, fill=(5, 6, 10, 255))
    draw.ellipse((17, 17, size - 17, size - 17), fill=(76, 194, 255, 255))
    return img


def _find_vdd_device_name() -> str | None:
    """Locate the virtual display driver's Windows device name (e.g.
    '\\\\.\\DISPLAY2'), identified by its adapter string containing MTT/VDD
    (this project uses VirtualDrivers/Virtual-Display-Driver, whose device
    string is "VDD by MTT" -- see Instructions.md)."""
    import win32api

    i = 0
    while True:
        try:
            d = win32api.EnumDisplayDevices(None, i)
        except Exception:
            return None
        if not d:
            return None
        name = (d.DeviceString or "").upper()
        if "MTT" in name or "VDD" in name:
            return d.DeviceName
        i += 1


def apply_resolution(width: int, height: int, refresh: int = 60) -> tuple[bool, str]:
    """Try to switch the virtual display to width x height x refresh via
    ChangeDisplaySettingsEx, without going through Windows Settings' GUI.

    Only works if that exact mode is already in the driver's advertised mode
    list (i.e. present in vdd_settings.xml *and* the driver has been
    restarted since it was added -- editing the XML alone isn't picked up
    until the device is disabled/re-enabled in Device Manager or Windows is
    restarted). Returns (ok, message) -- caller decides whether a failure
    here should block starting the server or just be logged as a warning,
    since the user can always set the resolution manually as a fallback.
    """
    import win32api
    import win32con

    device_name = _find_vdd_device_name()
    if device_name is None:
        return False, "Could not find the virtual display (VDD) device -- is it active in Device Manager?"

    try:
        devmode = win32api.EnumDisplaySettings(device_name, win32con.ENUM_CURRENT_SETTINGS)
        # Must also compare refresh rate, not just width/height -- otherwise
        # switching from the 60Hz profile to the 120Hz one (same resolution,
        # different refresh) would silently no-op here and leave the display
        # at the old refresh rate while the encoder side still switches to
        # 120fps, mismatching capture/display and defeating the whole point.
        if (
            devmode.PelsWidth == width
            and devmode.PelsHeight == height
            and devmode.DisplayFrequency == refresh
        ):
            return True, f"{device_name} is already {width}x{height}@{refresh}"

        devmode.PelsWidth = width
        devmode.PelsHeight = height
        devmode.DisplayFrequency = refresh
        devmode.Fields = (
            win32con.DM_PELSWIDTH | win32con.DM_PELSHEIGHT | win32con.DM_DISPLAYFREQUENCY
        )
        result = win32api.ChangeDisplaySettingsEx(device_name, devmode, 0)
        if result == win32con.DISP_CHANGE_SUCCESSFUL:
            return True, f"Switched {device_name} to {width}x{height}@{refresh}"
        return False, (
            f"Windows rejected {width}x{height} (code {result}) -- this mode may not be in "
            f"vdd_settings.xml yet, or the driver needs a restart (Device Manager > disable/"
            f"re-enable the VDD device) to pick up a recently-added resolution."
        )
    except Exception as exc:
        return False, f"Failed to apply resolution: {exc}"


class LauncherApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        root.title(WINDOW_TITLE)
        root.minsize(580, 460)
        root.configure(bg=BG)

        self.mode = tk.StringVar(value="extend")
        self.resolution = tk.StringVar(value=DEFAULT_RESOLUTION_LABEL)
        self._last_extend_resolution = DEFAULT_RESOLUTION_LABEL
        self.proc: subprocess.Popen | None = None
        self.reader_thread: threading.Thread | None = None
        self.log_queue: queue.Queue[str] = queue.Queue()
        self.found_url = False
        self.status_var = tk.StringVar(value="Idle")
        self.tray_icon = None  # pystray.Icon, created lazily on first minimize
        self.tray_thread: threading.Thread | None = None
        self._pulse_job: str | None = None
        self._pulse_phase = 0.0

        self._apply_theme()
        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._minimize_to_tray)
        self._poll_log_queue()
        self._set_status("Idle", TEXT_DIM)  # kicks off the idle attention-pulse

        if not PYTHON_EXE.exists():
            self._log(f"! Can't find {PYTHON_EXE}\n! Is the .venv folder next to this file?\n")
            self.start_btn.config(state="disabled")

    def _on_mode_change(self) -> None:
        """Resolution only applies in Extend mode -- Mirror always captures
        the primary display at its own native resolution, so picking one
        here would be misleading. Locked out (not just left readonly) while
        Mirror is selected, and the field switches to a plain "Auto" label
        so it doesn't look like a stale iPad profile is still in effect.
        The real Extend-mode selection is remembered and restored when
        switching back."""
        if self.mode.get() == "extend":
            self.resolution.set(self._last_extend_resolution)
            self.res_combo.configure(state="readonly")
        else:
            if self.resolution.get() != AUTO_RESOLUTION_LABEL:
                self._last_extend_resolution = self.resolution.get()
            self.resolution.set(AUTO_RESOLUTION_LABEL)
            self.res_combo.configure(state="disabled")

    def _apply_theme(self) -> None:
        """ttk has no CSS, so the dark/cyan token palette gets re-declared
        as a ttk.Style instead -- 'clam' is the base theme because unlike
        the default Windows theme, it actually lets background/foreground
        colors be overridden per widget class."""
        style = ttk.Style(self.root)
        style.theme_use("clam")

        style.configure("TFrame", background=BG)
        style.configure(
            "TLabelframe", background=SURFACE, bordercolor=BORDER,
            relief="flat", borderwidth=1,
        )
        style.configure(
            "TLabelframe.Label", background=SURFACE, foreground=TEXT_DIM,
            font=("Segoe UI", 9, "bold"),
        )
        style.configure(
            "TRadiobutton", background=SURFACE, foreground=TEXT, font=UI_FONT,
        )
        style.map(
            "TRadiobutton",
            background=[("active", SURFACE)],
            foreground=[("disabled", TEXT_DIM)],
        )
        style.configure(
            "TCombobox", fieldbackground=SURFACE_2, background=SURFACE_2,
            foreground=TEXT, arrowcolor=TEXT, bordercolor=BORDER,
            selectbackground=SURFACE_2, selectforeground=TEXT,
        )
        style.map("TCombobox", fieldbackground=[("readonly", SURFACE_2)])
        style.configure(
            "Accent.TButton", background=ACCENT, foreground="#04121c",
            font=UI_FONT_BOLD, padding=(18, 9), borderwidth=0,
        )
        style.map(
            "Accent.TButton",
            background=[("active", ACCENT_ACTIVE), ("disabled", BORDER)],
            foreground=[("disabled", TEXT_DIM)],
        )
        style.configure(
            "Donate.TButton", background=DONATE, foreground="#1a0f00",
            font=UI_FONT_BOLD, padding=(18, 9), borderwidth=0,
        )
        style.map("Donate.TButton", background=[("active", DONATE_ACTIVE)])
        style.configure("TLabel", background=BG, foreground=TEXT)
        style.configure("Vertical.TScrollbar", background=SURFACE_2, troughcolor=SURFACE, bordercolor=SURFACE)

    def _build_ui(self) -> None:
        pad = {"padx": 14, "pady": 8}

        header = tk.Frame(self.root, bg=BG)
        header.pack(fill="x", padx=14, pady=(14, 4))
        tk.Label(
            header, text="WINPAD", font=TITLE_FONT, bg=BG, fg=TEXT,
        ).pack(side="left")

        status_pill = tk.Frame(header, bg=BG)
        status_pill.pack(side="right")
        self.status_dot = tk.Label(status_pill, text="●", font=("Segoe UI", 11), bg=BG, fg=TEXT_DIM)
        self.status_dot.pack(side="left")
        tk.Label(
            status_pill, textvariable=self.status_var, font=UI_FONT_BOLD, bg=BG, fg=TEXT_DIM,
        ).pack(side="left", padx=(6, 0))

        mode_frame = ttk.LabelFrame(self.root, text="MODE")
        mode_frame.pack(fill="x", **pad)
        ttk.Radiobutton(
            mode_frame, text="Mirror  (shows your primary display)",
            variable=self.mode, value="mirror", command=self._on_mode_change,
        ).pack(anchor="w", padx=10, pady=(6, 2))
        ttk.Radiobutton(
            mode_frame, text="Extend  (second desktop, needs the virtual display active)",
            variable=self.mode, value="extend", command=self._on_mode_change,
        ).pack(anchor="w", padx=10, pady=(2, 6))
        self.mode_radios = mode_frame

        res_frame = ttk.LabelFrame(self.root, text="RESOLUTION  —  Extend mode only")
        res_frame.pack(fill="x", **pad)
        self.res_combo = ttk.Combobox(
            res_frame,
            textvariable=self.resolution,
            values=[label for label, _, _, _, _ in RESOLUTIONS],
            state="readonly",
        )
        self.res_combo.pack(fill="x", padx=10, pady=8)
        self._on_mode_change()

        control_frame = ttk.Frame(self.root)
        control_frame.pack(fill="x", **pad)
        self.start_btn = ttk.Button(
            control_frame, text="Start", command=self._toggle, style="Accent.TButton",
        )
        self.start_btn.pack(side="left")
        # Mirrors Start on the opposite side of the same row -- always
        # visible (not tied to running state) since it's a one-off action,
        # not part of the start/stop flow.
        ttk.Button(
            control_frame, text="Donate", style="Donate.TButton",
            command=lambda: webbrowser.open(DONATE_URL),
        ).pack(side="right")

        url_box = tk.Frame(self.root, bg=SURFACE_2, highlightthickness=1, highlightbackground=BORDER)
        url_box.pack(fill="x", padx=14, pady=(0, 8))
        self.url_var = tk.StringVar(value="")
        tk.Label(
            url_box, textvariable=self.url_var, font=MONO_FONT_BOLD, bg=SURFACE_2, fg=LIVE,
            anchor="w", padx=10, pady=8,
        ).pack(fill="x")

        log_frame = tk.Frame(self.root, bg=BG)
        log_frame.pack(fill="both", expand=True, padx=14, pady=(0, 6))
        self.log_text = tk.Text(
            log_frame, height=16, wrap="word", state="disabled",
            bg=SURFACE, fg=TEXT, insertbackground=TEXT, font=MONO_FONT,
            relief="flat", bd=0, highlightthickness=1, highlightbackground=BORDER,
            padx=10, pady=8,
        )
        scrollbar = ttk.Scrollbar(log_frame, command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=scrollbar.set)
        self.log_text.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        credit_font = tkfont.Font(family="Segoe UI", size=8)
        credit = tk.Label(
            self.root, text="Generated by Mehdi Bazzi", font=credit_font,
            bg=BG, fg="#4a4f58", cursor="hand2",
        )
        credit.pack(pady=(0, 10))
        credit.bind("<Button-1>", lambda _e: webbrowser.open(AUTHOR_URL))
        credit.bind("<Enter>", lambda _e: (credit.config(fg=ACCENT), credit_font.configure(underline=True)))
        credit.bind("<Leave>", lambda _e: (credit.config(fg="#4a4f58"), credit_font.configure(underline=False)))

    def _set_status(self, text: str, color: str) -> None:
        self.status_var.set(text)
        if text == "Idle":
            self._start_idle_pulse()
        else:
            self._stop_idle_pulse()
            self.status_dot.config(fg=color)

    def _start_idle_pulse(self) -> None:
        """Idle means the app is waiting on the user to hit Start -- have
        the status dot breathe (fade toward the header background and back,
        ~1.4s cycle, same cadence as the receiver page's own connecting
        pulse) instead of sitting static, so it's noticed faster."""
        if self._pulse_job is not None:
            return
        self._pulse_phase = 0.0
        self._pulse_tick()

    def _stop_idle_pulse(self) -> None:
        if self._pulse_job is not None:
            self.root.after_cancel(self._pulse_job)
            self._pulse_job = None

    def _pulse_tick(self) -> None:
        brightness = (math.sin(self._pulse_phase) + 1) / 2  # 0..1
        self.status_dot.config(fg=_lerp_color(BG, ACCENT, 0.15 + 0.85 * brightness))
        self._pulse_phase += 0.224  # ~1.4s period at a 50ms tick
        self._pulse_job = self.root.after(50, self._pulse_tick)

    def _toggle(self) -> None:
        if self.proc is None:
            self._start()
        else:
            self._stop()

    def _start(self) -> None:
        self.found_url = False
        self.url_var.set("")
        self._clear_log()
        mode = self.mode.get()
        self._log(f"Starting in {mode.upper()} mode...\n\n")

        extra_args: list[str] = []
        if mode == "extend":
            label = self.resolution.get()
            match = next((r for r in RESOLUTIONS if r[0] == label), None)
            if match is not None:
                _, width, height, refresh, bitrate = match
                self._log(f"Setting virtual display to {width}x{height}@{refresh}...\n")
                ok, msg = apply_resolution(width, height, refresh)
                self._log(("  " if ok else "! ") + msg + "\n\n")
                # Log-and-continue rather than block Start on this failing --
                # the user can still set the resolution by hand in Windows
                # Settings (e.g. if this mode hasn't been added to
                # vdd_settings.xml / driver hasn't been restarted yet), and
                # the server will just capture whatever's actually active.
                extra_args = [
                    "--max-height", str(height),
                    "--fps", str(refresh),
                    "--max-bitrate", str(bitrate),
                ]

        try:
            self.proc = subprocess.Popen(
                # "-u": server.py's connection banner uses plain print(), and
                # CPython block-buffers stdout when it isn't a real terminal
                # (which it never is here, piped into this GUI). Without -u,
                # the banner/URL can sit in that buffer indefinitely instead
                # of reaching this log box -- logging module lines are
                # unaffected since StreamHandler flushes every record itself.
                [str(PYTHON_EXE), "-u", str(SERVER_SCRIPT), "--mode", mode, *extra_args],
                cwd=str(BASE_DIR),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                creationflags=CREATE_NO_WINDOW,
            )
        except Exception as exc:
            self._log(f"! Failed to start: {exc}\n")
            return

        self._set_status("Running", LIVE)
        self.start_btn.config(text="Stop")
        for child in self.mode_radios.winfo_children():
            child.configure(state="disabled")
        self.res_combo.configure(state="disabled")

        self.reader_thread = threading.Thread(target=self._pump_output, daemon=True)
        self.reader_thread.start()

    def _pump_output(self) -> None:
        assert self.proc is not None and self.proc.stdout is not None
        for line in self.proc.stdout:
            self.log_queue.put(line)
        self.log_queue.put("\n[process exited]\n")
        self.log_queue.put("__EXITED__")

    def _stop(self) -> None:
        if self.proc is None:
            return
        self._log("\nStopping...\n")
        try:
            self.proc.terminate()
            self.proc.wait(timeout=5)
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass
        self.proc = None
        self._set_status("Idle", TEXT_DIM)
        self.url_var.set("")
        self.start_btn.config(text="Start")
        for child in self.mode_radios.winfo_children():
            child.configure(state="normal")
        self._on_mode_change()

    def _poll_log_queue(self) -> None:
        try:
            while True:
                line = self.log_queue.get_nowait()
                if line == "__EXITED__":
                    # Process ended on its own (crash or --mode extend's
                    # "no secondary display" error) -- reset the UI without
                    # waiting on a already-dead proc handle.
                    if self.proc is not None:
                        self.proc = None
                        self._set_status("Stopped", LOST)
                        self.start_btn.config(text="Start")
                        for child in self.mode_radios.winfo_children():
                            child.configure(state="normal")
                        self._on_mode_change()
                    continue
                self._log(line)
                if not self.found_url:
                    match = URL_RE.search(line)
                    if match:
                        self.found_url = True
                        self.url_var.set(f"Open on the iPad: {match.group(0)}")
        except queue.Empty:
            pass
        self.root.after(100, self._poll_log_queue)

    def _log(self, text: str) -> None:
        self.log_text.configure(state="normal")
        self.log_text.insert("end", text)
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _clear_log(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def _minimize_to_tray(self) -> None:
        """The X button no longer quits -- it hides the window and drops an
        icon in the system tray instead, so a running stream isn't
        interrupted just because the control panel is in the way. The tray
        icon itself is created once and left running (even after the window
        is reopened) until "Exit" is actually chosen from it."""
        self.root.withdraw()
        if self.tray_icon is not None:
            return

        import pystray

        self.tray_icon = pystray.Icon(
            "winpad",
            icon=_make_tray_image(),
            title="WinPad",
            menu=pystray.Menu(
                pystray.MenuItem(
                    "Open WinPad",
                    lambda icon, item: self.root.after(0, self._restore_window),
                    default=True,
                ),
                pystray.MenuItem(
                    "Exit",
                    lambda icon, item: self.root.after(0, self._quit_app),
                ),
            ),
        )
        # pystray's run() blocks pumping its own tray message loop, so it
        # needs its own thread -- Tkinter's mainloop keeps running on the
        # main thread untouched. Menu callbacks fire on this tray thread,
        # so they hand off to Tkinter via root.after(0, ...) rather than
        # touching widgets directly from a non-Tk thread.
        self.tray_thread = threading.Thread(target=self.tray_icon.run, daemon=True)
        self.tray_thread.start()

    def _restore_window(self) -> None:
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def _quit_app(self) -> None:
        self._stop_idle_pulse()
        self._stop()
        if self.tray_icon is not None:
            self.tray_icon.stop()
            self.tray_icon = None
        self.root.destroy()


def _focus_existing_instance() -> None:
    """Find the already-running instance's window -- even if it's currently
    hidden in the tray (withdraw() unmaps it but the HWND still exists, so
    FindWindow still sees it) -- and bring it to the foreground instead of
    silently doing nothing."""
    import win32con
    import win32gui

    hwnd = win32gui.FindWindow(None, WINDOW_TITLE)
    if not hwnd:
        return
    if win32gui.IsIconic(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    else:
        win32gui.ShowWindow(hwnd, win32con.SW_SHOW)
    win32gui.SetForegroundWindow(hwnd)


def main() -> None:
    import win32api
    import win32event
    import winerror

    # Held for the rest of this process's life (kept alive by staying in
    # this function's scope across the blocking mainloop() call below) --
    # Windows releases it automatically on exit, crash, or kill, so there's
    # no cleanup path that can leave a stale lock behind.
    mutex = win32event.CreateMutex(None, False, SINGLE_INSTANCE_MUTEX_NAME)
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        _focus_existing_instance()
        return

    root = tk.Tk()
    LauncherApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
