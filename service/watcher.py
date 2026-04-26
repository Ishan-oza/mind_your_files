import time
import logging
import threading
from pathlib import Path

from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

from db.tracker import FileTracker
from utils.platform import get_process_delay
from utils.config import get_config
from service.file_ops import process_file


PROGRAMMING_EXTENSIONS = {
    ".py", ".cpp", ".c", ".h", ".hpp", ".html", ".css", ".js", ".ts",
    ".json", ".ipynb", ".java", ".go", ".rs", ".php", ".rb", ".sh", ".xml", ".yaml", ".yml"
}

IGNORED_EXTENSIONS = {".tmp", ".part", ".crdownload"}.union(PROGRAMMING_EXTENSIONS)
IGNORED_PREFIXES = {".", "~"}
IGNORED_FILENAMES = {"filemind_logs.txt"}


# ------------------------------------------------------------------ #
# Watchdog event handler                                               #
# ------------------------------------------------------------------ #

class _FileMindHandler(FileSystemEventHandler):
    """Handles filesystem events emitted by watchdog.

    - on_created  → pipeline thread for new files
    - on_moved    → marks user-initiated moves so they are skipped
    """

    def __init__(
        self,
        service_moves: set,
        watch_folder: Path,
        mode_getter,
    ) -> None:
        super().__init__()
        self._service_moves = service_moves
        self._watch_folder = watch_folder
        self._mode_getter = mode_getter
        # One FileTracker instance per handler; DuckDB thread
        # safety is handled internally by FileTracker.
        self._tracker = FileTracker()

    def on_created(self, event) -> None:
        if event.is_directory:
            return
        self._handle(event.src_path)

    def on_moved(self, event) -> None:
        if event.is_directory:
            return
        if str(event.src_path) in self._service_moves:
            # This move was initiated by FileMind itself — ignore.
            return
        # A user moved the file manually; record it so we never
        # reorganize it again.
        dest = getattr(event, 'dest_path', event.src_path)
        self._tracker.mark_user_modified(dest)
        logging.info(
            f"User moved: {dest} — will not reorganize again"
        )

    def _handle(self, path_str: str) -> None:
        """Validate the path then spin up a daemon processing thread."""
        path = Path(path_str)

        if path.suffix.lower() in IGNORED_EXTENSIONS:
            return
        if path.name[:1] in IGNORED_PREFIXES:
            return
        if path.name in IGNORED_FILENAMES:
            return

        delay = get_process_delay()
        time.sleep(delay)

        if not path.exists():
            return
            
        def is_programming_folder(p: Path) -> bool:
            if p == self._watch_folder:
                return False
            try:
                for child in p.iterdir():
                    if child.is_file() and child.suffix.lower() in PROGRAMMING_EXTENSIONS:
                        return True
            except Exception:
                pass
            return False

        if path.parent != self._watch_folder and is_programming_folder(path.parent):
            return

        mode = self._mode_getter()
        t = threading.Thread(
            target=process_file,
            args=(path, mode, self._watch_folder, self._service_moves),
            daemon=True,
        )
        t.start()


# ------------------------------------------------------------------ #
# Public watcher interface                                             #
# ------------------------------------------------------------------ #

class FileWatcher:
    """Starts and stops the watchdog observer for FileMind."""

    def __init__(self) -> None:
        self._observer = None
        self._service_moves: set = set()
        self._running = False
        self._watch_folder = None
        self.on_sweep_done = None  # Optional callback when startup sweep finishes

    def start(self, folder_path: "str | Path") -> None:
        """Begin watching *folder_path* for new files.

        Raises FileNotFoundError if the folder does not exist.
        """
        folder = Path(folder_path)
        if not folder.exists():
            logging.error(f"Folder not found: {folder}")
            raise FileNotFoundError(str(folder))

        self._watch_folder = folder
        recursive = get_config().get("recursive") or False
        def mode_getter():
            return get_config().get("mode")

        handler = _FileMindHandler(
            self._service_moves,
            folder,
            mode_getter,
        )

        self._observer = Observer()
        self._observer.schedule(handler, str(folder), recursive=recursive)
        self._observer.daemon = True
        self._observer.start()
        self._running = True

        logging.info(
            f"FileMind watching: {folder} (recursive={recursive})"
        )

        def startup_sweep():
            logging.info(f"Starting startup sweep in {folder}...")
            if recursive:
                import os
                for root, dirs, files in os.walk(folder):
                    if not self._running:
                        break
                    
                    if root != str(folder) and any(Path(f).suffix.lower() in PROGRAMMING_EXTENSIONS for f in files):
                        dirs.clear()  # Prune this branch
                        continue
                        
                    for f in files:
                        p = Path(root) / f
                        if p.suffix.lower() not in IGNORED_EXTENSIONS and p.name[:1] not in IGNORED_PREFIXES and p.name not in IGNORED_FILENAMES:
                            try:
                                process_file(p, mode_getter(), folder, self._service_moves)
                            except Exception as e:
                                logging.error(f"Startup sweep error on {p.name}: {e}")
            else:
                for f in folder.glob("*"):
                    if not self._running:
                        break
                    if f.is_file() and f.suffix.lower() not in IGNORED_EXTENSIONS and f.name[:1] not in IGNORED_PREFIXES and f.name not in IGNORED_FILENAMES:
                        try:
                            process_file(f, mode_getter(), folder, self._service_moves)
                        except Exception as e:
                            logging.error(f"Startup sweep error on {f.name}: {e}")
            logging.info("Startup sweep complete.")
            if self.on_sweep_done:
                self.on_sweep_done()

        threading.Thread(target=startup_sweep, daemon=True).start()

    def stop(self) -> None:
        """Stop the observer and join its thread."""
        if self._observer is None:
            return
        self._observer.stop()
        self._observer.join()
        self._running = False
        logging.info("FileMind watcher stopped")

    def is_running(self) -> bool:
        return self._running


# ------------------------------------------------------------------ #
# CLI entry point / smoke test                                         #
# ------------------------------------------------------------------ #

if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Usage: python service/watcher.py /path/to/folder")
        sys.exit(1)

    logging.basicConfig(level=logging.INFO)
    watcher = FileWatcher()
    watcher.start(sys.argv[1])
    print(f"Watching: {sys.argv[1]}")
    print("Press Ctrl+C to stop")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        watcher.stop()
        print("Stopped.")
