"""دانلود تورنت / مگنت با aria2c و بسته‌بندی خروجی در ZIP"""

import os
import shutil
import subprocess
import time
import zipfile
import requests
from utils import DEFAULT_HEADERS, logger
from features.owner_settings import get_max_download_size_mb


def _cleanup_dir(path):
    if path and os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)


def download_torrent(url, chat_id, send_message_func):
    """
    دانلود محتوای magnet یا فایل .torrent و برگرداندن مسیر فایل ZIP
    خروجی: (zip_path, error_message)
    """
    url = url.strip()
    if not (url.startswith('magnet:') or url.startswith(('http://', 'https://'))):
        return None, "❌ لینک نامعتبر است (باید magnet یا آدرس فایل .torrent باشد)"

    if not shutil.which('aria2c'):
        return None, "❌ ابزار aria2c روی سرور نصب نیست"

    stamp = int(time.time())
    workdir = os.path.join(os.getcwd(), f"torrent_{stamp}")
    tmp_torrent_dir = os.path.join(os.getcwd(), f".torrent_{stamp}")
    os.makedirs(workdir, exist_ok=True)

    try:
        target = url
        if not url.startswith('magnet:'):
            send_message_func(chat_id, "📥 در حال دریافت فایل torrent...")
            os.makedirs(tmp_torrent_dir, exist_ok=True)
            resp = requests.get(url, headers=DEFAULT_HEADERS, timeout=30)
            if resp.status_code != 200:
                return None, f"❌ خطا در دریافت فایل torrent (HTTP {resp.status_code})"
            torrent_path = os.path.join(tmp_torrent_dir, "input.torrent")
            with open(torrent_path, 'wb') as f:
                f.write(resp.content)
            target = torrent_path

        send_message_func(chat_id, "🧲 دانلود تورنت آغاز شد... (ممکن است چند دقیقه طول بکشد)")

        cmd = [
            'aria2c',
            '--dir', workdir,
            '--seed-time=0',
            '--bt-stop-timeout=120',
            '--max-connection-per-server=4',
            '--split=4',
            '--summary-interval=0',
            '--console-log-level=warn',
            '--download-result=hide',
            '--file-allocation=none',
            '--follow-torrent=mem',
            target,
        ]
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        except subprocess.TimeoutExpired:
            return None, "⏰ دانلود تورنت بیش از 10 دقیقه طول کشید و متوقف شد"

        # اگر فایل .torrent به صورت دانلود مستقیم ذخیره شد (با follow-torrent=mem نباید اتفاق بیفتد)
        if result.returncode != 0:
            err = (result.stderr or result.stdout or '').strip()
            logger.error(f"aria2c error: {err[:500]}")
            # اگر با این حال فایلی دانلود شده، ادامه بده
            files = [f for f in os.listdir(workdir) if not f.endswith('.aria2')]
            if not files:
                return None, f"❌ دانلود تورنت ناموفق بود\n{(err[-300:] if err else '')}"

        # حذف فایل‌های کنترل aria2 و فایل torrent احتمالی
        for root, _, files in os.walk(workdir):
            for f in files:
                if f.endswith('.aria2'):
                    try:
                        os.remove(os.path.join(root, f))
                    except Exception:
                        pass

        # محاسبه حجم و بررسی سقف مجاز
        total_size = 0
        for root, _, files in os.walk(workdir):
            for f in files:
                try:
                    total_size += os.path.getsize(os.path.join(root, f))
                except Exception:
                    pass
        if total_size == 0:
            return None, "❌ هیچ فایلی از تورنت دانلود نشد"

        max_mb = get_max_download_size_mb()
        if max_mb and max_mb > 0 and total_size > max_mb * 1024 * 1024:
            return None, f"❌ حجم محتوای تورنت ({total_size/(1024*1024):.1f}MB) بیشتر از سقف مجاز ({max_mb}MB) است"

        # بسته‌بندی در ZIP برای ارسال راحت‌تر (سپس پارت‌بندی RAR انجام می‌شود)
        send_message_func(chat_id, f"📦 دانلود کامل شد ({total_size/(1024*1024):.1f}MB)، در حال آماده‌سازی آرشیو...")
        zip_name = f"torrent_{stamp}.zip"
        zip_path = os.path.join(os.getcwd(), zip_name)
        if os.path.exists(zip_path):
            try:
                os.remove(zip_path)
            except Exception:
                pass
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_STORED) as zf:
            for root, _, files in os.walk(workdir):
                for f in files:
                    full = os.path.join(root, f)
                    arc = os.path.relpath(full, workdir)
                    zf.write(full, sanitize_arcname(arc))
        return zip_path, None

    except Exception as e:
        logger.error(f"download_torrent error: {e}", exc_info=True)
        return None, f"❌ خطا: {str(e)[:150]}"
    finally:
        _cleanup_dir(workdir)
        _cleanup_dir(tmp_torrent_dir)


def sanitize_arcname(name):
    parts = []
    for part in str(name).replace('\\', '/').split('/'):
        if part in ('', '.', '..'):
            continue
        parts.append(part.replace('\x00', ''))
    return '/'.join(parts) or 'file'
