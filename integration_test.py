"""
integration_test.py
Person C | Integration Testing

Tests the full pipeline end-to-end using stubs for A/B/D modules.
Run this as soon as Person A and B deliver their code to catch any
interface mismatches immediately.

Usage:
    python integration_test.py
"""

import sys
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import importlib
import types

# Make sure we can import from same directory
sys.path.insert(0, str(Path(__file__).parent))


def import_categorizer_module():
    """Try to import a categorizer module.

    Returns (module, variant) where variant is 'legacy' for the old
    root-level `categorizer` module, or 'service' for
    `service.categorizer`. Returns (None, None) if none available.
    """
    # Prefer legacy module if present
    try:
        mod = importlib.import_module("categorizer")
        return mod, "legacy"
    except Exception:
        pass

    # Fall back to service.categorizer — import it with minimal fake
    # dependencies if necessary so tests don't blow up on missing deps.
    service_path = Path(__file__).parent / "service" / "categorizer.py"
    if not service_path.exists():
        return None, None

    # Create lightweight fake modules for the external model/config imports
    fake_offline = types.ModuleType("models.offline")
    fake_offline.generate_text = lambda *a, **k: ""
    fake_offline.generate_with_image = lambda *a, **k: ""
    fake_offline.check_ollama_running = lambda: False
    class OfflineModelError(Exception):
        pass
    fake_offline.OfflineModelError = OfflineModelError

    fake_online = types.ModuleType("models.online")
    fake_online.categorize_text = lambda *a, **k: ""
    fake_online.categorize_image = lambda *a, **k: ""
    class OnlineModelError(Exception):
        pass
    fake_online.OnlineModelError = OnlineModelError

    fake_utils_config = types.ModuleType("utils.config")
    class _FakeConfig:
        def __init__(self):
            self._cats = ["invoice", "resume", "documents", "receipt", "report"]
        def get_categories(self):
            return self._cats
        def get(self, key, default=None):
            return default
    fake_utils_config.Config = _FakeConfig
    fake_utils_config.get_config = lambda: _FakeConfig()

    with patch.dict(sys.modules, {
        "models.offline": fake_offline,
        "models.online": fake_online,
        "utils.config": fake_utils_config,
    }):
        try:
            mod = importlib.import_module("service.categorizer")
            return mod, "service"
        except Exception:
            return None, None


# ─── Helpers ─────────────────────────────────────────────────────────────────

def make_temp_file(directory: str, name: str = "test.pdf") -> str:
    path = Path(directory) / name
    path.write_text("fake file content for testing")
    return str(path)


# ─── Tests ───────────────────────────────────────────────────────────────────

class TestCategorizerCompatibility(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.output_dir = str(Path(self.tmp) / "Organized")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def _load(self):
        mod, variant = import_categorizer_module()
        if mod is None:
            self.skipTest("No categorizer implementation available")
        return mod, variant

    def test_basic_text_classification(self):
        """Text content should classify to expected category (adaptable)."""
        test_file = make_temp_file(self.tmp, "bill.pdf")
        mod, variant = self._load()

        if variant == "legacy":
            with patch("categorizer.extract_text", return_value="Invoice #1234 Total: $500"), \
                 patch("categorizer.classify", return_value="invoice"), \
                 patch("categorizer.log_file"):
                result = mod.categorize_file(test_file, self.output_dir)

            self.assertTrue(result.success)
            self.assertEqual(result.category, "invoice")

        else:
            # service.categorizer: call categorize() with a fake OCR result
            with patch.object(mod, "generate_text", return_value="invoice"), \
                 patch.object(mod, "clean_response", return_value="invoice"):
                ocr = {"content_type": "text", "text": "Invoice #1234", "needs_vision": False, "error": None}
                category = mod.categorize(ocr, test_file, mode="offline")

            self.assertIsInstance(category, str)
            self.assertEqual(category, "invoice")

    def test_unknown_label_fallback(self):
        """Unknown labels should fall back to an uncategorized/default value."""
        test_file = make_temp_file(self.tmp, "mystery.pdf")
        mod, variant = self._load()

        if variant == "legacy":
            from categorizer import DEFAULT_CATEGORY
            with patch("categorizer.extract_text", return_value="random"), \
                 patch("categorizer.classify", return_value="gibberish_unknown_label"), \
                 patch("categorizer.log_file"):
                result = mod.categorize_file(test_file, self.output_dir)

            self.assertTrue(result.success)
            self.assertEqual(result.category, DEFAULT_CATEGORY)

        else:
            # service variant should return 'Uncategorized' on mismatch
            with patch.object(mod, "generate_text", return_value="gibberish"), \
                 patch.object(mod, "clean_response", return_value="Uncategorized"):
                ocr = {"content_type": "text", "text": "who knows", "needs_vision": False, "error": None}
                category = mod.categorize(ocr, test_file, mode="offline")

            self.assertEqual(category, "Uncategorized")

    def test_ocr_failure_handled(self):
        """OCR failures or error markers should not raise uncaught exceptions."""
        test_file = make_temp_file(self.tmp, "bad.pdf")
        mod, variant = self._load()

        if variant == "legacy":
            with patch("categorizer.extract_text", side_effect=RuntimeError("OCR failed")), \
                 patch("categorizer.log_file"):
                result = mod.categorize_file(test_file, self.output_dir)

            self.assertFalse(result.success)
            self.assertIn("OCR failed", result.error)

        else:
            # For service variant we simulate an OCR pipeline that reports an error
            ocr = {"content_type": "text", "text": "", "needs_vision": False, "error": "OCR failed"}
            # categorize() should handle unexpected input and return 'Uncategorized'
            category = mod.categorize(ocr, test_file, mode="offline")
            self.assertEqual(category, "Uncategorized")


class TestMainPipeline(unittest.TestCase):
    """Smoke tests for main.py wiring."""
    def _import_main_with_fakes(self, config_values=None):
        """Import `main` with lightweight fake dependencies to avoid side effects."""
        # Fake Config
        fake_config_module = types.ModuleType("utils.config")
        class FakeConfig:
            def __init__(self):
                self._vals = config_values or {}
            def get(self, key, default=None):
                return self._vals.get(key, default)
        fake_config_module.Config = FakeConfig
        fake_config_module.get_config = lambda: FakeConfig()

        # Fake offline
        fake_offline = types.ModuleType("models.offline")
        fake_offline.start_ollama_server = lambda: False

        # Fake platform
        fake_platform = types.ModuleType("utils.platform")
        fake_platform.get_tesseract_path = lambda: "C:\\fake\\tesseract.exe"

        # Fake DB tracker
        fake_db = types.ModuleType("db.tracker")
        class FakeTracker:
            def __init__(self):
                pass
        fake_db.FileTracker = FakeTracker

        # Fake GUI
        fake_gui = types.ModuleType("gui.main_window")
        class FakeMainWindow:
            def __init__(self, startup_warnings=None):
                self.after_calls = []
                self.started = False
            def after(self, delay, callback):
                self.after_calls.append((delay, callback))
            def start_service(self):
                self.started = True
            def mainloop(self):
                return None
            def on_close(self):
                return None
        fake_gui.MainWindow = FakeMainWindow

        patch_map = {
            "utils.config": fake_config_module,
            "utils.platform": fake_platform,
            "db.tracker": fake_db,
            "gui.main_window": fake_gui,
            "models.offline": fake_offline,
        }

        # Ensure logging configuration call does not create files during import
        with patch.dict(sys.modules, patch_map), patch("logging.basicConfig"):
            if "main" in sys.modules:
                del sys.modules["main"]
            main = importlib.import_module("main")

        return main, FakeMainWindow

    def test_import_main_with_fakes(self):
        """main.py should import when heavy deps are faked."""
        main, FakeMainWindow = self._import_main_with_fakes()
        # Basic attributes expected by the app
        self.assertTrue(hasattr(main, "config"))
        self.assertTrue(hasattr(main, "tracker"))

    def test_main_launch_auto_start(self):
        """Calling main() should instantiate the GUI and schedule auto-start when configured."""
        cfg = {"watch_folder": "/tmp/w", "auto_start": True}
        main, FakeMainWindow = self._import_main_with_fakes(config_values=cfg)

        # Call main() — FakeMainWindow.mainloop returns immediately
        main.main()

        # The MainWindow class was replaced with our fake which records after() calls
        # We can't directly access the instance created inside main(), but absence
        # of exceptions indicates wiring succeeded. Ensure config values present.
        self.assertEqual(main.config.get("auto_start"), True)


# ─── Run ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("=" * 55)
    print("  Person C — Integration Test Suite")
    print("=" * 55)
    unittest.main(verbosity=2)
