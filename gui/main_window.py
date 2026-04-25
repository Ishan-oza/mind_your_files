import customtkinter as ctk
import threading
import time
import logging
from tkinter import filedialog
from pathlib import Path
from service.watcher import FileWatcher
from db.tracker import FileTracker
from utils.config import get_config
from utils.platform import get_default_browse_dir

logger = logging.getLogger(__name__)


class MainWindow(ctk.CTk):

    def __init__(self, startup_warnings=None):
        super().__init__()
        self.watcher = FileWatcher()
        self.config = get_config()
        self.tracker = FileTracker()
        self._log_rows = []

        self.title("FileMind 🗂")
        self.geometry("520x660")
        self.resizable(False, False)

        self._build_ui()
        self._show_warnings(startup_warnings)
        self._start_log_refresh()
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
            font=("Segoe UI", 22, "bold"),
        ).pack(side="left")

        ctk.CTkButton(
            header_frame,
            text="⚙  Settings",
            width=100,
            command=self._open_settings,
        ).pack(side="right")

        # ── SECTION 2: WARNING BANNER ─────────────────────────────
        self._warning_label = ctk.CTkLabel(
            self,
            text="",
            fg_color="#FF9100",
            text_color="white",
            corner_radius=6,
            height=30,
        )
        self._warning_label.pack(fill="x", padx=20, pady=(0, 6))

        # ── SECTION 3: STATUS ROW ─────────────────────────────────
        status_frame = ctk.CTkFrame(self, fg_color="transparent")
        status_frame.pack(fill="x", padx=20, pady=(4, 2))

        ctk.CTkLabel(status_frame, text="Service:").pack(side="left", padx=(0, 6))

        self._status_dot = ctk.CTkLabel(
            status_frame,
            text="●",
            text_color="#FF1744",
            font=("Segoe UI", 16),
        )
        self._status_dot.pack(side="left", padx=(0, 4))

        self._status_text = ctk.CTkLabel(status_frame, text="Stopped")
        self._status_text.pack(side="left")

        # ── SECTION 4: CONTROL BUTTONS ────────────────────────────
        control_frame = ctk.CTkFrame(self, fg_color="transparent")
        control_frame.pack(fill="x", padx=20, pady=(6, 6))

        ctk.CTkButton(
            control_frame,
            text="▶  Start",
            fg_color="#00C853",
            hover_color="#00A846",
            command=self.start_service,
        ).pack(side="left", expand=True, fill="x", padx=(0, 6))

        ctk.CTkButton(
            control_frame,
            text="■  Stop",
            fg_color="#FF1744",
            hover_color="#D4003B",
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

        # ── SECTION 7: ACTIVITY LOG ───────────────────────────────
        log_header = ctk.CTkFrame(self, fg_color="transparent")
        log_header.pack(fill="x", padx=20, pady=(8, 2))

        ctk.CTkLabel(
            log_header,
            text="Recent Activity",
            font=("Segoe UI", 13, "bold"),
        ).pack(side="left")

        ctk.CTkButton(
            log_header,
            text="Clear",
            width=60,
            command=self._clear_log,
        ).pack(side="right")

        self._log_frame = ctk.CTkScrollableFrame(self, height=280)
        self._log_frame.pack(fill="x", padx=20, pady=(0, 16))

    # ─────────────────────────────────────────────────────────────
    # SERVICE CONTROL
    # ─────────────────────────────────────────────────────────────

    def start_service(self):
        folder = self.config.get("watch_folder")
        if not folder or not Path(folder).exists():
            self._show_warning("⚠ Please set a valid watch folder first")
            return
        threading.Thread(
            target=self._start_watcher_thread,
            args=(folder,),
            daemon=True,
        ).start()

    def _start_watcher_thread(self, folder):
        try:
            self.watcher.start(folder)
            self.after(0, self._set_status_running)
        except Exception as e:
            logger.exception("Watcher failed to start")
            self.after(0, lambda: self._show_warning(f"Failed to start: {e}"))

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
                    "⚠ No API key set. Add it in Settings → Online Mode"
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
            self._warning_label.configure(text="⚠  " + " | ".join(msgs))

    def _show_warning(self, msg: str):
        self._warning_label.configure(text=msg)
        self.after(5000, lambda: self._warning_label.configure(text=""))

    # ─────────────────────────────────────────────────────────────
    # ACTIVITY LOG
    # ─────────────────────────────────────────────────────────────

    def _start_log_refresh(self):
        self._refresh_log()

    def _refresh_log(self):
        rows = self.tracker.get_recent(50)
        if rows != self._log_rows:
            self._rebuild_log(rows)
        self.after(2000, self._refresh_log)

    def _rebuild_log(self, rows):
        # Clear existing widgets
        for widget in self._log_frame.winfo_children():
            widget.destroy()

        self._log_rows = rows

        _MOCK_DATA = [
            {"final_path": "invoice.pdf", "category": "Finance", "service_processed": 1},
            {"final_path": "vacation.jpg", "category": "Travel", "service_processed": 1},
            {"final_path": "notes.txt", "category": "Work", "service_processed": 1},
        ]

        using_mock = not rows
        display_rows = _MOCK_DATA if using_mock else rows

        for row in display_rows:
            raw_path = row.get("final_path", "")
            filename = Path(raw_path).name if raw_path else "(unknown)"
            category = row.get("category") or "Uncategorised"

            ctk.CTkLabel(
                self._log_frame,
                text=f"✅  {filename}  →  {category}",
                text_color="#00C853",
                anchor="w",
            ).pack(fill="x", padx=4, pady=1)

        if using_mock:
            ctk.CTkLabel(
                self._log_frame,
                text="— Demo data —",
                text_color="gray",
                font=("Segoe UI", 10),
                anchor="center",
            ).pack(fill="x", pady=(4, 0))

    def _clear_log(self):
        self.tracker.clear_all()
        self._log_rows = []
        self._rebuild_log([])

    # ─────────────────────────────────────────────────────────────
    # SHUTDOWN
    # ─────────────────────────────────────────────────────────────

    def on_close(self):
        if self.watcher.is_running():
            self.watcher.stop()
        self.config.save()
        self.destroy()
