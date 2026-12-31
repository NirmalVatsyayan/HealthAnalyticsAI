"""
Saves dashboards and notification campaigns as JSON files in the data folder.

A JSON file is the simplest possible store: easy to open and read, and nothing to install.
It suits one person using the app on their own computer. An app used by many people at once
would keep these in a database instead.
"""

import json
import threading
import uuid

from backend.db import PROJECT_FOLDER

DATA_FOLDER = PROJECT_FOLDER / "data"
_lock = threading.Lock()  # two requests at the same time must not write the same file at once


def load(name):
    """All items saved under this name, e.g. load("dashboards"). An empty list if there are none."""
    path = DATA_FOLDER / f"{name}.json"
    return json.loads(path.read_text()) if path.exists() else []


def save(name, items):
    # Write to a temporary file first, then rename it: a crash never leaves half a file behind.
    path = DATA_FOLDER / f"{name}.json"
    temporary = path.with_suffix(".tmp")
    with _lock:
        temporary.write_text(json.dumps(items, indent=1, ensure_ascii=False, default=str))
        temporary.replace(path)


def new_id():
    return uuid.uuid4().hex[:8]
