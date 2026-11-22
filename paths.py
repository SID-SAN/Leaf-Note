import os
import sys
from pathlib import Path


def data_dir() -> Path:
    """Return the writable folder for notes and settings."""
    if sys.platform in ("android", "ios"):
        # The home folder isn't writable on mobile. Flet gives each app a
        # private data folder through this environment variable.
        base = os.environ.get("FLET_APP_STORAGE_DATA")
        if not base:
            raise RuntimeError("FLET_APP_STORAGE_DATA is not set")
        folder = Path(base)
    else:
        folder = Path.home() / ".leafnote"
    folder.mkdir(parents=True, exist_ok=True)
    return folder