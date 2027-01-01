"""تاریخچه دانلودهای هر کاربر (ذخیره در download_history.json)"""

import json
import os
import tempfile
from datetime import datetime
from utils import logger

HISTORY_FILE = "download_history.json"
MAX_PER_USER = 20


def _load():
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
        except Exception as e:
            logger.error(f"Error loading history: {e}")
    return {}


def _save(data):
    try:
        directory = os.path.dirname(os.path.abspath(HISTORY_FILE))
        fd, temp_path = tempfile.mkstemp(prefix=".history_", suffix=".json", dir=directory)
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(temp_path, HISTORY_FILE)
    except Exception as e:
        logger.error(f"Error saving history: {e}")


def add_history(chat_id, title, kind="file"):
    try:
        data = _load()
        key = str(chat_id)
        items = data.get(key, [])
        items.insert(0, {
            "title": str(title)[:200],
            "kind": kind,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M")
        })
        data[key] = items[:MAX_PER_USER]
        _save(data)
    except Exception as e:
        logger.error(f"add_history error: {e}")


def get_history(chat_id, limit=10):
    data = _load()
    return data.get(str(chat_id), [])[:limit]


def clear_history(chat_id):
    data = _load()
    data.pop(str(chat_id), None)
    _save(data)
