import yt_dlp
import os
import time
import subprocess
import json
import tempfile
import shutil
from utils import ensure_ffmpeg, logger

ensure_ffmpeg()

COOKIES_FILE = "cookies.txt"


def check_cookies_file():
    """بررسی وجود فایل کوکی‌ها"""
    if os.path.exists(COOKIES_FILE):
        file_size = os.path.getsize(COOKIES_FILE)
        logger.info(f"✅ Cookies file found: {COOKIES_FILE} ({file_size} bytes)")
        return True
    else:
        logger.warning("⚠️ Cookies file not found")
        return False


def get_po_token():
    """✅ سعی برای دریافت PO Token"""
    logger.info("🔑 Trying to get PO Token...")
    try:
        subprocess.run(
            ['yt-dlp', '--extractor-args', 'youtube:po_token=', '--list-formats', 'https://www.youtube.com/watch?v=dQw4w9WgXcQ'],
            capture_output=True,
            timeout=10,
            text=True
        )
        logger.info("✅ PO Token extraction attempted")
        return True
    except Exception as e:
        logger.warning(f"⚠️ PO Token extraction failed: {e}")
        return False


def _make_workdir():
    return tempfile.mkdtemp(prefix="ytdl_")


def _finalize_download(workdir, file_type):
    """پیدا کردن فایل دانلود شده، انتقال به پوشه جاری و پاک‌سازی پوشه موقت"""
    found = find_downloaded_file(workdir, file_type)
    if not found:
        shutil.rmtree(workdir, ignore_errors=True)
        return None
    dest_name = os.path.basename(found)
    base, ext = os.path.splitext(dest_name)
    counter = 1
    while os.path.exists(dest_name):
        dest_name = f"{base}_{counter}{ext}"
        counter += 1
    shutil.move(found, dest_name)
    shutil.rmtree(workdir, ignore_errors=True)
    return dest_name


def download_youtube_video(url, chat_id, send_message_func):
    """دانلود ویدیو یوتیوب - با چند روش جایگزین"""
    send_message_func(chat_id, "🎬 در حال پردازش ویدیو...")

    try:
        logger.info("=" * 70)
        logger.info("🎬 YouTube Video Download Started")
        logger.info(f"URL: {url}")
        logger.info("=" * 70)

        cookies_available = check_cookies_file()
        if not cookies_available:
            logger.error("❌ Cookies not found")
            return None, "❌ کوکی‌های یوتیوب لازم است.\n\nدستور ایجاد کوکی:\n```\npython -m yt_dlp --cookies-from-browser firefox https://www.youtube.com\n```"

        # ✅ تلاش 1: تنظیمات استاندارد
        logger.info("🔄 Attempt 1: Standard settings with cookies")
        result = try_download_video(url, chat_id, send_message_func, method='standard')
        if result[0]:
            return result

        # ✅ تلاش 2: وب فقط
        logger.info("🔄 Attempt 2: Without mweb client")
        result = try_download_video(url, chat_id, send_message_func, method='web_only')
        if result[0]:
            return result

        # ✅ تلاش 3: فقط audio
        logger.info("🔄 Attempt 3: Audio only (workaround)")
        result = try_download_video(url, chat_id, send_message_func, method='audio_only')
        if result[0]:
            return result

        logger.error("❌ All download attempts failed")
        return None, "❌ متأسفانه این ویدیو با تنظیمات فعلی قابل دانلود نیست.\n\n**حل‌های ممکن:**\n1️⃣ کوکی‌های خود را refresh کنید\n2️⃣ از Firefox استفاده کنید\n3️⃣ بعداً دوباره تلاش کنید"

    except Exception as e:
        logger.error(f"❌ Unexpected error: {e}", exc_info=True)
        return None, f"❌ خطا: {str(e)[:150]}"


def try_download_video(url, chat_id, send_message_func, method='standard'):
    """سعی برای دانلود با روش‌های مختلف"""
    workdir = _make_workdir()
    try:
        logger.info(f"Using method: {method}")
        outtmpl = os.path.join(workdir, '%(title)s [%(id)s].%(ext)s')

        if method == 'standard':
            ydl_opts = {
                'format': 'b/best',
                'merge_output_format': 'mp4',
                'cookiefile': COOKIES_FILE,
                'outtmpl': outtmpl,
                'restrictfilenames': True,
                'quiet': False,
                'socket_timeout': 30,
                'retries': 3,
                'http_headers': {
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                },
                'extractor_args': {
                    'youtube': {
                        'player_client': ['web', 'mweb'],
                    }
                }
            }
        elif method == 'web_only':
            ydl_opts = {
                'format': 'b/best',
                'merge_output_format': 'mp4',
                'cookiefile': COOKIES_FILE,
                'outtmpl': outtmpl,
                'restrictfilenames': True,
                'quiet': False,
                'socket_timeout': 30,
                'retries': 3,
                'http_headers': {
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                },
                'extractor_args': {
                    'youtube': {
                        'player_client': ['web'],
                    }
                }
            }
        elif method == 'audio_only':
            ydl_opts = {
                'format': 'best[ext=m4a]/best[ext=webm]/best[ext=mp3]/best',
                'cookiefile': COOKIES_FILE,
                'outtmpl': outtmpl,
                'restrictfilenames': True,
                'quiet': False,
                'socket_timeout': 30,
                'retries': 3,
                'http_headers': {
                    'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36',
                },
                'extractor_args': {
                    'youtube': {
                        'player_client': ['web'],
                    }
                }
            }

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            logger.info(f"📥 Extracting video info ({method})...")
            info = ydl.extract_info(url, download=False)

            video_title = info.get('title', 'video')
            video_duration = info.get('duration') or 0

            logger.info(f"✅ Got info: {video_title}")
            send_message_func(
                chat_id,
                f"📹 **{video_title}**\n⏱️ مدت: {video_duration // 60}:{video_duration % 60:02d}\n\n⬇️ دانلود..."
            )

            logger.info("⬇️ Downloading...")
            ydl.download([url])

            downloaded_file = _finalize_download(workdir, 'video')
            if downloaded_file:
                logger.info(f"✅ Downloaded: {downloaded_file}")
                file_size_mb = os.path.getsize(downloaded_file) / (1024 * 1024)
                logger.info(f"📊 Size: {file_size_mb:.2f}MB")
                return (downloaded_file, video_title)
            logger.warning(f"⚠️ File not found ({method})")
            return (None, None)

    except Exception as e:
        logger.warning(f"⚠️ {method} failed: {str(e)[:100]}")
        shutil.rmtree(workdir, ignore_errors=True)
        return (None, None)


def download_youtube_audio(url, chat_id, send_message_func):
    """دانلود صدای یوتیوب (MP3)"""
    send_message_func(chat_id, "🎵 در حال پردازش صدا...")
    workdir = _make_workdir()

    try:
        logger.info("=" * 70)
        logger.info("🎵 YouTube Audio Download Started")
        logger.info(f"URL: {url}")
        logger.info("=" * 70)

        if not check_cookies_file():
            shutil.rmtree(workdir, ignore_errors=True)
            return None, "❌ کوکی‌های یوتیوب لازم است"

        logger.info("📝 Using cookies...")
        outtmpl = os.path.join(workdir, '%(title)s [%(id)s].%(ext)s')
        ydl_opts = {
            'format': 'bestaudio/best',
            'postprocessors': [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': '192',
            }],
            'cookiefile': COOKIES_FILE,
            'outtmpl': outtmpl,
            'restrictfilenames': True,
            'quiet': False,
            'socket_timeout': 30,
            'retries': 3,
            'http_headers': {
                'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36'
            },
            'extractor_args': {
                'youtube': {
                    'player_client': ['web'],
                }
            }
        }

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            logger.info("📥 Extracting audio info...")
            info = ydl.extract_info(url, download=False)
            audio_title = info.get('title', 'audio')
            video_duration = info.get('duration') or 0

            logger.info(f"✅ Got info: {audio_title}")
            send_message_func(
                chat_id,
                f"🎵 **{audio_title}**\n⏱️ مدت: {video_duration // 60}:{video_duration % 60:02d}\n\n⬇️ استخراج صدا..."
            )

            logger.info("⬇️ Downloading...")
            ydl.download([url])

            downloaded_file = _finalize_download(workdir, 'audio')
            if downloaded_file:
                logger.info(f"✅ Downloaded: {downloaded_file}")
                file_size_mb = os.path.getsize(downloaded_file) / (1024 * 1024)
                logger.info(f"📊 Size: {file_size_mb:.2f}MB")
                logger.info("=" * 70)
                return downloaded_file, audio_title
            logger.error("❌ Audio file not found")
            return None, "❌ فایل صوتی دانلود شده پیدا نشد"

    except yt_dlp.utils.DownloadError as e:
        error_msg = str(e)
        logger.error(f"❌ Download error: {error_msg[:300]}")
        shutil.rmtree(workdir, ignore_errors=True)
        if "Only images are available" in error_msg or "challenge solving failed" in error_msg.lower():
            return None, "❌ این ویدیو محافظت شده است.\n\nحل:\n• کوکی‌های خود را refresh کنید\n• بعداً دوباره تلاش کنید"
        return None, f"❌ خطا: {error_msg[:150]}"

    except Exception as e:
        logger.error(f"❌ Unexpected error: {e}", exc_info=True)
        shutil.rmtree(workdir, ignore_errors=True)
        return None, f"❌ خطا: {str(e)[:150]}"


def find_downloaded_file(title_or_dir, file_type, directory=None):
    """یافتن فایل دانلود شده در پوشه مشخص یا پوشه جاری"""
    if directory is None:
        # سازگاری با فراخوانی قدیمی find_downloaded_file(title, type)
        directory = title_or_dir if os.path.isdir(str(title_or_dir)) else '.'

    if file_type == 'video':
        extensions = ('.mp4', '.mkv', '.webm', '.mov', '.avi', '.flv', '.m4a')
    else:
        extensions = ('.mp3', '.m4a', '.webm', '.wav')

    found_files = []
    for root, _, files in os.walk(directory):
        for file in files:
            if file.lower().endswith(extensions):
                found_files.append(os.path.join(root, file))

    if not found_files:
        return None
    if len(found_files) == 1:
        return found_files[0]
    return max(found_files, key=lambda x: os.path.getmtime(x))
