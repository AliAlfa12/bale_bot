"""
تنظیمات مالک (Owner) ربات
- سقف حجم پارت‌های RAR
- سقف حجم فایل دانلودی
- محدودیت دسترسی کاربران (open / allowlist / admin_only)
- رد کردن درخواست‌های انباشته شده در زمان آفلاین بودن ربات
- مدیریت لیست کاربران مجاز
"""

import json
import logging
import os
import tempfile

logger = logging.getLogger(__name__)

OWNER_SETTINGS_FILE = "owner_settings.json"

ACCESS_MODES = {
    "open": "🌐 همه کاربران",
    "allowlist": "✅ فقط کاربران مجاز",
    "admin_only": "🔒 فقط پنل ادمین (مالک)",
}

DEFAULTS = {
    "owner_id": None,
    "access_mode": "open",
    "allowed_users": [],
    "max_part_size_mb": 19,
    "max_download_size_mb": 0,  # 0 = بدون محدودیت
    "skip_offline_updates": True,
    "offline_grace_seconds": 0,  # 0 = همه درخواست‌های زمان آفلاین رد شوند
}


def _to_int(value, default=None):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _to_bool(value, default=False):
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def _env_settings():
    """مقادیر اولیه از متغیرهای محیطی (برای اجرای GitHub Actions)"""
    data = {}
    if os.environ.get("OWNER_ID"):
        val = _to_int(os.environ.get("OWNER_ID"))
        if val is not None:
            data["owner_id"] = val

    mode = os.environ.get("ACCESS_MODE", "").strip().lower()
    if mode in ACCESS_MODES:
        data["access_mode"] = mode

    allowed = os.environ.get("ALLOWED_USERS", "").strip()
    if allowed:
        ids = []
        for item in allowed.replace(" ", ",").split(","):
            item = item.strip()
            if item:
                parsed = _to_int(item)
                if parsed is not None:
                    ids.append(parsed)
        data["allowed_users"] = ids

    if os.environ.get("MAX_PART_SIZE_MB"):
        val = _to_int(os.environ.get("MAX_PART_SIZE_MB"))
        if val and val > 0:
            data["max_part_size_mb"] = val

    if os.environ.get("MAX_DOWNLOAD_SIZE_MB"):
        val = _to_int(os.environ.get("MAX_DOWNLOAD_SIZE_MB"))
        if val is not None and val >= 0:
            data["max_download_size_mb"] = val

    if os.environ.get("SKIP_OFFLINE_UPDATES") is not None:
        data["skip_offline_updates"] = _to_bool(os.environ.get("SKIP_OFFLINE_UPDATES"), True)

    if os.environ.get("OFFLINE_GRACE_SECONDS"):
        val = _to_int(os.environ.get("OFFLINE_GRACE_SECONDS"))
        if val is not None and val >= 0:
            data["offline_grace_seconds"] = val

    return data


def _normalize(data):
    settings = dict(DEFAULTS)
    settings.update(data or {})

    owner_id = _to_int(settings.get("owner_id"))
    settings["owner_id"] = owner_id

    mode = str(settings.get("access_mode", "open")).strip().lower()
    settings["access_mode"] = mode if mode in ACCESS_MODES else "open"

    allowed = settings.get("allowed_users") or []
    if not isinstance(allowed, list):
        allowed = str(allowed).split(",")
    clean_allowed = []
    for item in allowed:
        parsed = _to_int(item)
        if parsed is not None and parsed not in clean_allowed:
            clean_allowed.append(parsed)
    settings["allowed_users"] = clean_allowed

    part_size = _to_int(settings.get("max_part_size_mb"), 19)
    settings["max_part_size_mb"] = max(1, min(part_size or 19, 2000))

    max_dl = _to_int(settings.get("max_download_size_mb"), 0)
    settings["max_download_size_mb"] = max(0, max_dl or 0)

    settings["skip_offline_updates"] = _to_bool(settings.get("skip_offline_updates"), True)

    grace = _to_int(settings.get("offline_grace_seconds"), 0)
    settings["offline_grace_seconds"] = max(0, grace or 0)

    return settings


def load_owner_settings():
    data = {}
    if os.path.exists(OWNER_SETTINGS_FILE):
        try:
            with open(OWNER_SETTINGS_FILE, "r", encoding="utf-8") as f:
                file_data = json.load(f)
            if isinstance(file_data, dict):
                data.update(file_data)
        except Exception as e:
            logger.error(f"Error loading owner settings: {e}")
    # متغیرهای محیطی (در صورت تنظیم) اولویت دارند
    data.update(_env_settings())
    return _normalize(data)


def save_owner_settings(settings):
    """ذخیره اتمیک تنظیمات تا در صورت قطع اجرا فایل خراب نشود"""
    settings = _normalize(settings)
    try:
        directory = os.path.dirname(os.path.abspath(OWNER_SETTINGS_FILE))
        fd, temp_path = tempfile.mkstemp(prefix=".owner_settings_", suffix=".json", dir=directory)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=2, ensure_ascii=False)
        os.replace(temp_path, OWNER_SETTINGS_FILE)
        logger.info("Owner settings saved")
    except Exception as e:
        logger.error(f"Error saving owner settings: {e}")
    return settings


def update_owner_settings(patch):
    settings = load_owner_settings()
    settings.update(patch or {})
    settings = _normalize(settings)
    save_owner_settings(settings)
    return settings


# ========== Owner / Admin ==========
def get_owner_id():
    return load_owner_settings().get("owner_id")


def is_owner(chat_id):
    owner_id = get_owner_id()
    return owner_id is not None and _to_int(chat_id) == owner_id


def bind_owner(chat_id):
    """اگر OWNER_ID تنظیم نشده باشد، اولین /admin مالک را ثبت می‌کند"""
    chat_id = _to_int(chat_id)
    if chat_id is None:
        return False
    current = get_owner_id()
    if current is not None and current != chat_id:
        return False
    if current is None:
        logger.warning(f"No OWNER_ID configured; binding chat {chat_id} as owner")
        update_owner_settings({"owner_id": chat_id})
        return True
    return current == chat_id


# ========== Access Control ==========
def get_access_mode():
    return load_owner_settings()["access_mode"]


def set_access_mode(mode):
    mode = str(mode).strip().lower()
    if mode not in ACCESS_MODES:
        return False
    update_owner_settings({"access_mode": mode})
    return True


def get_allowed_users():
    return load_owner_settings()["allowed_users"]


def add_allowed_user(chat_id):
    chat_id = _to_int(chat_id)
    if chat_id is None:
        return False
    allowed = get_allowed_users()
    if chat_id not in allowed:
        allowed.append(chat_id)
    update_owner_settings({"allowed_users": allowed})
    return True


def remove_allowed_user(chat_id):
    chat_id = _to_int(chat_id)
    if chat_id is None:
        return False
    allowed = [u for u in get_allowed_users() if u != chat_id]
    update_owner_settings({"allowed_users": allowed})
    return True


def is_authorized(chat_id):
    # مالک همیشه دسترسی کامل دارد (از جمله پنل ادمین)
    if is_owner(chat_id):
        return True

    settings = load_owner_settings()
    mode = settings["access_mode"]

    if mode == "admin_only":
        return False
    if mode == "open":
        return True
    # allowlist
    return _to_int(chat_id) in settings["allowed_users"]


# ========== Download limits ==========
def get_max_part_size_mb():
    return load_owner_settings()["max_part_size_mb"]


def set_max_part_size_mb(size_mb):
    size_mb = _to_int(size_mb)
    if size_mb is None or size_mb < 1:
        return False
    update_owner_settings({"max_part_size_mb": size_mb})
    return True


def get_max_download_size_mb():
    return load_owner_settings()["max_download_size_mb"]


def set_max_download_size_mb(size_mb):
    size_mb = _to_int(size_mb)
    if size_mb is None or size_mb < 0:
        return False
    update_owner_settings({"max_download_size_mb": size_mb})
    return True


# ========== Offline updates ==========
def get_skip_offline_updates():
    return load_owner_settings()["skip_offline_updates"]


def set_skip_offline_updates(enabled):
    update_owner_settings({"skip_offline_updates": bool(enabled)})
    return True


def get_offline_grace_seconds():
    return load_owner_settings()["offline_grace_seconds"]
