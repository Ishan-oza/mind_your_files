import json
from pathlib import Path

from utils.platform import get_app_dir

_CONFIG_FILENAME = "config.json"

_DEFAULTS: dict = {
    "watch_folder": "",
    "mode": "offline",
    "recursive": False,
    "auto_start": False,
    "offline": {
        "text_model": "phi3:mini",
        "vision_model": "moondream2",
    },
    "online": {
        "provider": "anthropic",
    },
    "categories": [
        "Finance",
        "Work",
        "Travel",
        "Medical",
        "Legal",
        "Personal",
        "Photos",
        "Videos",
        "Music",
        "Code",
        "Uncategorized",
    ],
}


class Config:
    """Singleton configuration manager backed by a JSON file."""
    
    _allow_init = False

    def __init__(self) -> None:
        if not Config._allow_init:
            raise RuntimeError("Direct instantiation of Config is not allowed. Use get_config() instead.")
        self._path: Path = get_app_dir() / _CONFIG_FILENAME
        self._data: dict = {}
        self.load()

    # ------------------------------------------------------------------ #
    # Persistence                                                          #
    # ------------------------------------------------------------------ #

    def load(self) -> None:
        """Load config from disk. Create with defaults if missing; reset on corruption."""
        if not self._path.exists():
            self._data = _deep_copy(_DEFAULTS)
            self.save()
            return

        try:
            with self._path.open("r", encoding="utf-8") as fh:
                self._data = json.load(fh)
        except (json.JSONDecodeError, OSError):
            self._data = _deep_copy(_DEFAULTS)
            self.save()

    def save(self) -> None:
        """Write the current configuration to disk."""
        with self._path.open("w", encoding="utf-8") as fh:
            json.dump(self._data, fh, indent=2)

    # ------------------------------------------------------------------ #
    # Dot-notation access                                                  #
    # ------------------------------------------------------------------ #

    def get(self, key: str, default=None):
        """
        Retrieve a value using dot notation.

        Example:
            config.get("offline.text_model", "phi3:mini")

        Returns `default` if any segment of the key path is missing.
        """
        parts = key.split(".")
        node = self._data
        for part in parts:
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def set(self, key: str, value) -> None:
        """
        Set a value using dot notation and persist immediately.

        Example:
            config.set("offline.text_model", "llama3")
        """
        parts = key.split(".")
        node = self._data
        for part in parts[:-1]:
            if part not in node or not isinstance(node[part], dict):
                node[part] = {}
            node = node[part]
        node[parts[-1]] = value
        self.save()

    # ------------------------------------------------------------------ #
    # Category helpers                                                     #
    # ------------------------------------------------------------------ #

    def get_categories(self) -> list[str]:
        """Return the current categories list."""
        return self._data.get("categories", [])

    def set_categories(self, cats: list[str]) -> None:
        """Replace the categories list and persist."""
        self._data["categories"] = cats
        self.save()


# ------------------------------------------------------------------ #
# Helpers                                                              #
# ------------------------------------------------------------------ #

def _deep_copy(obj):
    """Return a deep copy of a JSON-serialisable object."""
    return json.loads(json.dumps(obj))


# ------------------------------------------------------------------ #
# Singleton accessor                                                   #
# ------------------------------------------------------------------ #

_instance: Config | None = None


def get_config() -> Config:
    """Return the shared Config instance, creating it on first call."""
    global _instance
    if _instance is None:
        Config._allow_init = True
        _instance = Config()
        Config._allow_init = False
    return _instance


# ------------------------------------------------------------------ #
# Quick smoke-test                                                     #
# ------------------------------------------------------------------ #

if __name__ == "__main__":
    c = get_config()
    print("App dir:", get_app_dir())
    print("Mode:", c.get("mode"))
    print("Text model:", c.get("offline.text_model"))
    c.set("mode", "online")
    print("Mode after set:", c.get("mode"))
    c.set("mode", "offline")
    print("Categories:", c.get_categories())
