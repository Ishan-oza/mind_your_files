import customtkinter as ctk
import threading
import logging
from tkinter import filedialog
from pathlib import Path
from service.watcher import FileWatcher
from utils.config import get_config
from utils.platform import get_default_browse_dir

logger = logging.getLogger(__name__)


class MainWindow(ctk.CTk):

    def __init__(self, startup_warnings=None):
        super().__init__()
        self.watcher = FileWatcher()
        self.config = get_config()

        ctk.set_appearance_mode("Dark")
        ctk.set_default_color_theme("blue")
        
        self.title("FileMind")
        self.geometry("600x380")
        self.resizable(False, False)

        self._build_ui()
        self._show_warnings(startup_warnings)
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    # ─────────────────────────────────────────────────────────────
    # UI CONSTRUCTION
    # ─────────────────────────────────────────────────────────────

    def _build_ui(self):
        # ── SECTION 1: HEADER ────────────────────────────────────
        header_frame = ctk.CTkFrame(self, fg_color="transparent")
        header_frame.pack(fill="x", padx=20, pady=(16, 6))

        ctk.CTkLabel(
            header_frame,
            text="FileMind",
            font=("Roboto", 28, "bold"),
            text_color="#00C853"
        ).pack(side="left")

        ctk.CTkButton(
            header_frame,
            text="Settings",
            font=("Roboto", 14),
            fg_color="#333333",
            hover_color="#444444",
            width=110,
            height=36,
            corner_radius=18,
            command=self._open_settings,
        ).pack(side="right")

        # ── SECTION 2: WARNING BANNER ─────────────────────────────
        self._warning_label = ctk.CTkLabel(
            self,
            text="",
            fg_color="transparent",
            text_color="white",
            corner_radius=6,
            height=0,
        )
        self._warning_label.pack(fill="x", padx=20, pady=0)

        # ── SECTION 3: STATUS ROW ─────────────────────────────────
        status_frame = ctk.CTkFrame(self, fg_color="transparent")
        status_frame.pack(fill="x", padx=20, pady=(4, 2))

        ctk.CTkLabel(status_frame, text="Service:").pack(side="left", padx=(0, 6))

        self._status_dot = ctk.CTkLabel(
            status_frame,
            text="●",
            text_color="#FF1744",
            font=("Roboto", 16),
        )
        self._status_dot.pack(side="left", padx=(0, 4))

        self._status_text = ctk.CTkLabel(status_frame, text="Stopped")
        self._status_text.pack(side="left")

        # ── SECTION 4: CONTROL BUTTONS ────────────────────────────
        control_frame = ctk.CTkFrame(self, fg_color="transparent")
        control_frame.pack(fill="x", padx=20, pady=(6, 6))

        ctk.CTkButton(
            control_frame,
            text="Start Engine",
            font=("Roboto", 16, "bold"),
            fg_color="#00C853",
            hover_color="#00A846",
            height=45,
            corner_radius=8,
            command=self.start_service,
        ).pack(side="left", expand=True, fill="x", padx=(0, 10))

        ctk.CTkButton(
            control_frame,
            text="Stop Engine",
            font=("Roboto", 16, "bold"),
            fg_color="#FF1744",
            hover_color="#D4003B",
            height=45,
            corner_radius=8,
            command=self.stop_service,
        ).pack(side="left", expand=True, fill="x")

        # ── SECTION 5: MODE TOGGLE ROW ────────────────────────────
        mode_frame = ctk.CTkFrame(self, fg_color="transparent")
        mode_frame.pack(fill="x", padx=20, pady=(4, 4))

        ctk.CTkLabel(mode_frame, text="Mode:").pack(side="left", padx=(0, 10))
        ctk.CTkLabel(mode_frame, text="OFFLINE").pack(side="left", padx=(0, 4))

        self._mode_switch = ctk.CTkSwitch(
            mode_frame,
            text="",
            width=46,
            command=self._on_mode_toggle,
        )
        self._mode_switch.pack(side="left", padx=4)

        ctk.CTkLabel(mode_frame, text="ONLINE").pack(side="left", padx=(4, 0))

        # Initialise switch state from config
        mode = self.config.get("mode", "offline")
        if mode == "online":
            self._mode_switch.select()
        else:
            self._mode_switch.deselect()

        # ── SECTION 6: FOLDER ROW ─────────────────────────────────
        folder_frame = ctk.CTkFrame(self, fg_color="transparent")
        folder_frame.pack(fill="x", padx=20, pady=(4, 6))

        ctk.CTkLabel(folder_frame, text="Watch Folder:").pack(
            side="left", padx=(0, 8)
        )

        self._folder_entry = ctk.CTkEntry(folder_frame, width=300, state="readonly")
        watch_folder = self.config.get("watch_folder", "")
        if watch_folder:
            self._folder_entry.configure(state="normal")
            self._folder_entry.insert(0, watch_folder)
            self._folder_entry.configure(state="readonly")
        self._folder_entry.pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            folder_frame,
            text="Browse",
            width=80,
            command=self._browse_folder,
        ).pack(side="left")

    # ─────────────────────────────────────────────────────────────
    # SERVICE CONTROL
    # ─────────────────────────────────────────────────────────────

    def start_service(self):
        folder = self.config.get("watch_folder")
        if not folder or not Path(folder).exists():
            self._show_warning("Please set a valid watch folder first")
            return
        threading.Thread(
            target=self._start_watcher_thread,
            args=(folder,),
            daemon=True,
        ).start()

    def _start_watcher_thread(self, folder):
        try:
            self.watcher.on_sweep_done = self._on_sweep_done
            self.watcher.start(folder)
            self.after(0, self._set_status_running)
        except Exception as e:
            logger.exception("Watcher failed to start")
            self.after(0, lambda err=e: self._show_warning(f"Failed to start: {err}"))

    def _on_sweep_done(self):
        """Called from the sweep thread when all files have been organized."""
        logging.info("Sweep finished — auto-stopping the engine.")
        self.watcher.stop()
        self.after(0, self._set_status_stopped)

    def stop_service(self):
        threading.Thread(
            target=self._stop_watcher_thread,
            daemon=True,
        ).start()

    def _stop_watcher_thread(self):
        self.watcher.stop()
        self.after(0, self._set_status_stopped)

    def _set_status_running(self):
        self._status_dot.configure(text_color="#00C853")
        self._status_text.configure(text="Running")

    def _set_status_stopped(self):
        self._status_dot.configure(text_color="#FF1744")
        self._status_text.configure(text="Stopped")

    # ─────────────────────────────────────────────────────────────
    # MODE TOGGLE
    # ─────────────────────────────────────────────────────────────

    def _on_mode_toggle(self):
        if self._mode_switch.get():
            mode = "online"
        else:
            mode = "offline"

        self.config.set("mode", mode)

        if mode == "online":
            from models.online import get_api_key

            key = get_api_key()
            if key is None:
                self._show_warning(
                    "No API key set. Add it in Settings -> Online Mode"
                )
                self._open_settings()

    # ─────────────────────────────────────────────────────────────
    # FOLDER BROWSER
    # ─────────────────────────────────────────────────────────────

    def _browse_folder(self):
        folder = filedialog.askdirectory(initialdir=get_default_browse_dir())
        if folder:
            self.config.set("watch_folder", folder)
            self._folder_entry.configure(state="normal")
            self._folder_entry.delete(0, "end")
            self._folder_entry.insert(0, folder)
            self._folder_entry.configure(state="readonly")

    # ─────────────────────────────────────────────────────────────
    # SETTINGS
    # ─────────────────────────────────────────────────────────────

    def _open_settings(self):
        from gui.settings_window import SettingsWindow  # avoid circular import

        SettingsWindow(self)

    # ─────────────────────────────────────────────────────────────
    # WARNINGS
    # ─────────────────────────────────────────────────────────────

    def _show_warnings(self, warnings):
        if not warnings:
            return
        msgs = []
        if "ollama_offline" in warnings:
            msgs.append("Ollama not running")
        if "tesseract_missing" in warnings:
            msgs.append("Tesseract not found")
        if msgs:
            self._warning_label.configure(text=" | ".join(msgs), fg_color="#FF9100", height=30)
            self._warning_label.pack(fill="x", padx=20, pady=(0, 6))

    def _show_warning(self, msg: str):
        self._warning_label.configure(text=msg, fg_color="#FF9100", height=30)
        self._warning_label.pack(fill="x", padx=20, pady=(0, 6))
        self.after(5000, lambda: self._warning_label.configure(text="", fg_color="transparent", height=0))

    # ─────────────────────────────────────────────────────────────
    # SHUTDOWN
    # ─────────────────────────────────────────────────────────────

    def on_close(self):
        if self.watcher.is_running():
            self.watcher.stop()
        self.config.save()
        self.destroy()
