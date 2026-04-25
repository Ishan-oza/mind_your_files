import customtkinter as ctk
import threading
import logging
from tkinter import filedialog
from utils.config import get_config
from utils.platform import (
    get_default_browse_dir,
    get_ollama_install_instructions,
)
from models.online import (
    set_api_key,
    get_api_key,
    validate_api_key,
    clear_api_key,
)
from models.offline import (
    check_ollama_running,
    list_available_models,
    pull_model,
    is_model_available,
)

logger = logging.getLogger(__name__)


class SettingsWindow(ctk.CTkToplevel):

    def __init__(self, parent):
        super().__init__(parent)
        self.config = get_config()
        self.title("Settings")
        self.geometry("500x580")
        self.resizable(False, False)
        self.grab_set()
        self._build_ui()
        self._load_all_values()

    # ─────────────────────────────────────────────────────────────
    # TOP-LEVEL UI
    # ─────────────────────────────────────────────────────────────

    def _build_ui(self):
        self._tabs = ctk.CTkTabview(self)
        self._tabs.pack(fill="both", expand=True, padx=16, pady=16)

        for name in ("General", "Online Mode", "Offline Mode", "Categories"):
            self._tabs.add(name)

        self._build_general_tab(self._tabs.tab("General"))
        self._build_online_tab(self._tabs.tab("Online Mode"))
        self._build_offline_tab(self._tabs.tab("Offline Mode"))
        self._build_categories_tab(self._tabs.tab("Categories"))

    # ─────────────────────────────────────────────────────────────
    # TAB: GENERAL
    # ─────────────────────────────────────────────────────────────

    def _build_general_tab(self, tab):
        PAD = {"padx": 12, "pady": 6}

        # Row 1 — Watch Folder
        folder_frame = ctk.CTkFrame(tab, fg_color="transparent")
        folder_frame.pack(fill="x", **PAD)

        ctk.CTkLabel(folder_frame, text="Watch Folder:", width=110, anchor="w").pack(
            side="left"
        )
        self._gen_folder_entry = ctk.CTkEntry(folder_frame, width=280)
        self._gen_folder_entry.pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            folder_frame,
            text="Browse",
            width=70,
            command=self._browse_general_folder,
        ).pack(side="left")

        # Row 2 — Recursive subfolders
        self._recursive_switch = ctk.CTkSwitch(
            tab, text="Watch subfolders recursively"
        )
        self._recursive_switch.pack(anchor="w", **PAD)

        # Row 3 — Auto-start
        self._autostart_switch = ctk.CTkSwitch(
            tab, text="Auto-start service on launch"
        )
        self._autostart_switch.pack(anchor="w", **PAD)

        # Row 4 — Save button + inline feedback
        save_row = ctk.CTkFrame(tab, fg_color="transparent")
        save_row.pack(fill="x", **PAD)

        ctk.CTkButton(
            save_row,
            text="Save General Settings",
            fg_color="#1565C0",
            hover_color="#0D47A1",
            command=self._save_general,
        ).pack(side="left")

        self._gen_saved_label = ctk.CTkLabel(
            save_row, text="", text_color="#00C853"
        )
        self._gen_saved_label.pack(side="left", padx=(10, 0))

    def _browse_general_folder(self):
        folder = filedialog.askdirectory(initialdir=get_default_browse_dir())
        if folder:
            self._gen_folder_entry.delete(0, "end")
            self._gen_folder_entry.insert(0, folder)

    def _save_general(self):
        self.config.set("watch_folder", self._gen_folder_entry.get())
        self.config.set("recursive", self._recursive_switch.get() == 1)
        self.config.set("auto_start", self._autostart_switch.get() == 1)
        self._gen_saved_label.configure(text="✅ Saved")
        self.after(2000, lambda: self._gen_saved_label.configure(text=""))

    # ─────────────────────────────────────────────────────────────
    # TAB: ONLINE MODE
    # ─────────────────────────────────────────────────────────────

    def _build_online_tab(self, tab):
        PAD = {"padx": 12, "pady": 6}

        # Row 1 — Provider
        prov_frame = ctk.CTkFrame(tab, fg_color="transparent")
        prov_frame.pack(fill="x", **PAD)

        ctk.CTkLabel(prov_frame, text="API Provider:", width=90, anchor="w").pack(
            side="left"
        )
        ctk.CTkOptionMenu(
            prov_frame, values=["Anthropic Claude"], width=200
        ).pack(side="left")

        # Row 2 — API Key entry
        key_frame = ctk.CTkFrame(tab, fg_color="transparent")
        key_frame.pack(fill="x", **PAD)

        ctk.CTkLabel(key_frame, text="API Key:", width=90, anchor="w").pack(
            side="left"
        )
        self._key_entry = ctk.CTkEntry(key_frame, show="*", width=280)
        self._key_entry.pack(side="left", padx=(0, 6))
        self._show_key_btn = ctk.CTkButton(
            key_frame,
            text="Show",
            width=60,
            command=self._toggle_key_visibility,
        )
        self._show_key_btn.pack(side="left")

        # Row 3 — Save/Clear buttons
        btn_frame = ctk.CTkFrame(tab, fg_color="transparent")
        btn_frame.pack(fill="x", **PAD)

        ctk.CTkButton(
            btn_frame,
            text="Save & Validate Key",
            fg_color="#1565C0",
            hover_color="#0D47A1",
            command=self._save_and_validate_key,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            btn_frame,
            text="Clear Key",
            fg_color="#B71C1C",
            hover_color="#7F0000",
            width=90,
            command=self._clear_key,
        ).pack(side="left")

        # Row 4 — Validation status
        self._key_status_label = ctk.CTkLabel(tab, text="")
        self._key_status_label.pack(anchor="w", padx=12, pady=(2, 0))

        # Row 5 — Privacy note
        ctk.CTkLabel(
            tab,
            text=(
                "Your files are processed via your personal API key.\n"
                "No data is stored by any third party."
            ),
            text_color="gray",
            font=("Segoe UI", 11, "italic"),
            justify="left",
            anchor="w",
        ).pack(anchor="w", padx=12, pady=(8, 0))

    def _toggle_key_visibility(self):
        if self._key_entry.cget("show") == "*":
            self._key_entry.configure(show="")
            self._show_key_btn.configure(text="Hide")
        else:
            self._key_entry.configure(show="*")
            self._show_key_btn.configure(text="Show")

    def _save_and_validate_key(self):
        key = self._key_entry.get().strip()
        if not key:
            self._key_status_label.configure(
                text="❌ Enter a key first", text_color="#FF1744"
            )
            return
        self._key_status_label.configure(
            text="⏳ Validating...", text_color="gray"
        )

        def _validate():
            try:
                valid = validate_api_key(key)
            except Exception as exc:
                logger.exception("Key validation error")
                self.after(
                    0,
                    lambda: self._key_status_label.configure(
                        text=f"❌ Error: {exc}", text_color="#FF1744"
                    ),
                )
                return
            if valid:
                set_api_key(key)
                self.after(
                    0,
                    lambda: self._key_status_label.configure(
                        text="✅ Key valid and saved", text_color="#00C853"
                    ),
                )
            else:
                self.after(
                    0,
                    lambda: self._key_status_label.configure(
                        text="❌ Invalid key", text_color="#FF1744"
                    ),
                )

        threading.Thread(target=_validate, daemon=True).start()

    def _clear_key(self):
        clear_api_key()
        self._key_entry.delete(0, "end")
        self._key_status_label.configure(text="Key cleared", text_color="gray")

    # ─────────────────────────────────────────────────────────────
    # TAB: OFFLINE MODE
    # ─────────────────────────────────────────────────────────────

    def _build_offline_tab(self, tab):
        PAD = {"padx": 12, "pady": 6}

        # Row 1 — Text model
        text_model_frame = ctk.CTkFrame(tab, fg_color="transparent")
        text_model_frame.pack(fill="x", **PAD)

        ctk.CTkLabel(
            text_model_frame, text="Text Model:", width=110, anchor="w"
        ).pack(side="left")
        self._text_model_menu = ctk.CTkOptionMenu(
            text_model_frame,
            values=["phi3:mini", "llama3.2", "mistral"],
            width=180,
        )
        self._text_model_menu.pack(side="left")

        # Row 2 — Vision model
        vision_model_frame = ctk.CTkFrame(tab, fg_color="transparent")
        vision_model_frame.pack(fill="x", **PAD)

        ctk.CTkLabel(
            vision_model_frame, text="Vision Model:", width=110, anchor="w"
        ).pack(side="left")
        self._vision_model_menu = ctk.CTkOptionMenu(
            vision_model_frame,
            values=["moondream2", "llava:7b"],
            width=180,
        )
        self._vision_model_menu.pack(side="left")

        # Row 3 — Ollama status
        ollama_frame = ctk.CTkFrame(tab, fg_color="transparent")
        ollama_frame.pack(fill="x", **PAD)

        ctk.CTkLabel(
            ollama_frame, text="Ollama Status:", width=110, anchor="w"
        ).pack(side="left")
        self._ollama_dot = ctk.CTkLabel(
            ollama_frame, text="●", text_color="gray", font=("Segoe UI", 16)
        )
        self._ollama_dot.pack(side="left", padx=(0, 4))
        self._ollama_status_text = ctk.CTkLabel(ollama_frame, text="Unknown")
        self._ollama_status_text.pack(side="left", padx=(0, 10))
        ctk.CTkButton(
            ollama_frame,
            text="Refresh",
            width=80,
            command=self._check_ollama,
        ).pack(side="left")

        # Row 4 — Download button
        ctk.CTkButton(
            tab,
            text="Download Selected Models",
            fg_color="#1565C0",
            hover_color="#0D47A1",
            command=self._download_models,
        ).pack(anchor="w", **PAD)

        # Row 5 — Download progress label
        self._download_progress = ctk.CTkLabel(tab, text="", anchor="w")
        self._download_progress.pack(anchor="w", padx=12, pady=(0, 2))

        # Row 6 — Ollama install instructions (hidden until needed)
        self._ollama_install_label = ctk.CTkLabel(
            tab,
            text="",
            text_color="gray",
            wraplength=400,
            justify="left",
            anchor="w",
        )
        self._ollama_install_label.pack(anchor="w", padx=12, pady=(2, 0))

    def _check_ollama(self):
        def _run():
            try:
                running = check_ollama_running()
            except Exception:
                logger.exception("Ollama check failed")
                running = False
            self.after(0, lambda: self._update_ollama_status(running))

        threading.Thread(target=_run, daemon=True).start()

    def _update_ollama_status(self, running: bool):
        if running:
            self._ollama_dot.configure(text_color="#00C853")
            self._ollama_status_text.configure(text="Running")
            self._ollama_install_label.configure(text="")
        else:
            self._ollama_dot.configure(text_color="#FF1744")
            self._ollama_status_text.configure(text="Not detected")
            self._ollama_install_label.configure(
                text=get_ollama_install_instructions()
            )

    def _download_models(self):
        text_model = self._text_model_menu.get()
        vision_model = self._vision_model_menu.get()
        self.config.set("offline.text_model", text_model)
        self.config.set("offline.vision_model", vision_model)

        def _run():
            self._pull_with_progress(text_model)
            self._pull_with_progress(vision_model)

        threading.Thread(target=_run, daemon=True).start()

    def _pull_with_progress(self, model_name: str):
        def cb(status: str):
            self.after(
                0,
                lambda: self._download_progress.configure(
                    text=f"{model_name}: {status}"
                ),
            )

        try:
            result = pull_model(model_name, cb)
            final_text = (
                f"✅ {model_name}: ready"
                if result
                else f"❌ {model_name}: download failed"
            )
        except Exception as exc:
            logger.exception("pull_model error for %s", model_name)
            final_text = f"❌ {model_name}: {exc}"

        self.after(
            0, lambda: self._download_progress.configure(text=final_text)
        )

    # ─────────────────────────────────────────────────────────────
    # TAB: CATEGORIES
    # ─────────────────────────────────────────────────────────────

    def _build_categories_tab(self, tab):
        PAD = {"padx": 12, "pady": 6}

        self._category_entries: list[ctk.CTkEntry] = []

        self._cat_scroll = ctk.CTkScrollableFrame(tab, height=350)
        self._cat_scroll.pack(fill="x", padx=12, pady=(8, 6))

        btn_row = ctk.CTkFrame(tab, fg_color="transparent")
        btn_row.pack(fill="x", **PAD)

        ctk.CTkButton(
            btn_row,
            text="+ Add Category",
            fg_color="#1565C0",
            hover_color="#0D47A1",
            command=self._add_category_row,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            btn_row,
            text="Save Categories",
            fg_color="#2E7D32",
            hover_color="#1B5E20",
            command=self._save_categories,
        ).pack(side="left")

        self._cat_saved_label = ctk.CTkLabel(
            btn_row, text="", text_color="#00C853"
        )
        self._cat_saved_label.pack(side="left", padx=(10, 0))

    def _populate_categories(self):
        for widget in self._cat_scroll.winfo_children():
            widget.destroy()
        self._category_entries = []

        for cat in self.config.get_categories():
            self._add_category_row(initial_value=cat)

    def _add_category_row(self, initial_value: str = ""):
        row_frame = ctk.CTkFrame(self._cat_scroll, fg_color="transparent")
        row_frame.pack(fill="x", pady=2)

        entry = ctk.CTkEntry(row_frame, width=300)
        if initial_value:
            entry.insert(0, initial_value)
        entry.pack(side="left", padx=(0, 6))

        self._category_entries.append(entry)

        ctk.CTkButton(
            row_frame,
            text="✕",
            width=40,
            fg_color="#B71C1C",
            hover_color="#7F0000",
            command=lambda rf=row_frame, e=entry: self._remove_category_row(
                rf, e
            ),
        ).pack(side="left")

    def _remove_category_row(
        self, row_frame: ctk.CTkFrame, entry: ctk.CTkEntry
    ):
        if entry in self._category_entries:
            self._category_entries.remove(entry)
        row_frame.destroy()

    def _save_categories(self):
        seen: list[str] = []
        for entry in self._category_entries:
            try:
                # Guard against destroyed widgets
                val = entry.get().strip()
            except Exception:
                continue
            if val and val not in seen:
                seen.append(val)

        if "Uncategorized" not in seen:
            seen.append("Uncategorized")

        self.config.set_categories(seen)
        self._cat_saved_label.configure(text="✅ Categories saved")
        self.after(2000, lambda: self._cat_saved_label.configure(text=""))

    # ─────────────────────────────────────────────────────────────
    # LOAD ALL VALUES
    # ─────────────────────────────────────────────────────────────

    def _load_all_values(self):
        # ── General ──────────────────────────────────────────────
        folder = self.config.get("watch_folder", "")
        if folder:
            self._gen_folder_entry.insert(0, folder)

        if self.config.get("recursive", False):
            self._recursive_switch.select()
        else:
            self._recursive_switch.deselect()

        if self.config.get("auto_start", False):
            self._autostart_switch.select()
        else:
            self._autostart_switch.deselect()

        # ── Online ────────────────────────────────────────────────
        existing_key = get_api_key()
        if existing_key:
            # Show masked placeholder so user knows a key exists
            self._key_entry.insert(0, existing_key)

        # ── Offline ───────────────────────────────────────────────
        saved_text = self.config.get("offline.text_model", "phi3:mini")
        if saved_text in ["phi3:mini", "llama3.2", "mistral"]:
            self._text_model_menu.set(saved_text)

        saved_vision = self.config.get("offline.vision_model", "moondream2")
        if saved_vision in ["moondream2", "llava:7b"]:
            self._vision_model_menu.set(saved_vision)

        # Kick off Ollama status check in background
        self._check_ollama()

        # ── Categories ────────────────────────────────────────────
        self._populate_categories()
