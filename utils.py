import os
import requests
import zipfile
import io
import time
import random
import logging
import subprocess
import shlex
import base64
import re
from urllib.parse import urlparse

# ========== تنظیمات لاگ ==========
logging.basicConfig(
    format='%(asctime)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ========== متغیرهای محیطی ==========
BALE_TOKEN = os.environ.get("BALE_TOKEN")
BASE_URL = f"https://tapi.bale.ai/bot{BALE_TOKEN}/"
GROUP_CHAT_ID = os.environ.get("CHAT_ID_GROUP")
ARCHIVE_PASSWORD = os.environ.get("ARCHIVE_PASSWORD")

# ✅ YouTube Cookies (Base64)
YOUTUBE_COOKIES_BASE64 = os.environ.get("YOUTUBE_COOKIES_BASE64")

# ========== هدرهای پیشرفته ==========
DEFAULT_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
    'Accept-Language': 'en-US,en;q=0.5',
    'Accept-Encoding': 'gzip, deflate, br',
    'DNT': '1',
    'Connection': 'keep-alive',
    'Upgrade-Insecure-Requests': '1',
}

# ========== Setup YouTube Cookies ==========
def setup_youtube_cookies():
    """
    ✅ Setup YouTube cookies from Base64 environment variable
    بهبود شده: اکنون Base64 را decode می‌کند و ذخیره می‌کند
    """
    cookies_file = "cookies.txt"
    
    logger.info("=" * 50)
    logger.info("🔐 YouTube Cookies Setup Started")
    logger.info("=" * 50)
    
    # Step 1: بررسی اگر Base64 موجود است
    if not YOUTUBE_COOKIES_BASE64:
        logger.warning("⚠️ YOUTUBE_COOKIES_BASE64 environment variable not found")
        logger.info("ℹ️ Bot will use OAuth2 (without cookies)")
        logger.info("=" * 50)
        return False
    
    logger.info(f"✅ YOUTUBE_COOKIES_BASE64 found ({len(YOUTUBE_COOKIES_BASE64)} chars)")
    
    # Step 2: Decode Base64
    try:
        logger.info("🔄 Decoding Base64...")
        
        # اگر Padding لازم است، اضافه کنید
        padding = 4 - (len(YOUTUBE_COOKIES_BASE64) % 4)
        if padding and padding != 4:
            padded_base64 = YOUTUBE_COOKIES_BASE64 + ('=' * padding)
            logger.debug(f"Added {padding} padding characters")
        else:
            padded_base64 = YOUTUBE_COOKIES_BASE64
        
        decoded = base64.b64decode(padded_base64)
        logger.info(f"✅ Base64 decoded successfully ({len(decoded)} bytes)")
        
        # Step 3: ذخیره در فایل
        logger.info(f"💾 Writing to {cookies_file}...")
        with open(cookies_file, 'wb') as f:
            f.write(decoded)
        
        # Step 4: بررسی فایل
        if os.path.exists(cookies_file):
            file_size = os.path.getsize(cookies_file)
            logger.info(f"✅ File created successfully: {cookies_file} ({file_size} bytes)")
            
            # نمونه از محتوا
            with open(cookies_file, 'rb') as f:
                content_sample = f.read(100)
                logger.debug(f"File header: {content_sample[:50]}")
            
            logger.info("=" * 50)
            logger.info("✅ YouTube Cookies Setup Complete")
            logger.info("=" * 50)
            return True
        else:
            logger.error(f"❌ File was not created: {cookies_file}")
            logger.info("=" * 50)
            return False
    
    except base64.binascii.Error as e:
        logger.error(f"❌ Base64 decoding error: {e}")
        logger.error(f"Hint: Make sure YOUTUBE_COOKIES_BASE64 is valid Base64")
        logger.info("=" * 50)
        return False
    except Exception as e:
        logger.error(f"❌ Unexpected error: {e}", exc_info=True)
        logger.info("=" * 50)
        return False

# ✅ Run at startup - اجرا شود زمانی که ماژول لود می‌شود
try:
    setup_result = setup_youtube_cookies()
    logger.info(f"Setup result: {'Success' if setup_result else 'Failed (will use OAuth2)'}")
except Exception as e:
    logger.error(f"❌ Fatal error during YouTube cookies setup: {e}", exc_info=True)

# ========== توابع اصلی ==========
def _is_parse_error(response):
    try:
        data = response.json()
        desc = str(data.get("description", "")).lower()
        return response.status_code == 400 and ("parse" in desc or "entity" in desc or "markdown" in desc or "can't find" in desc)
    except Exception:
        return False


def send_message(chat_id, text, reply_markup=None, parse_mode="Markdown"):
    url = BASE_URL + "sendMessage"
    payload = {"chat_id": chat_id, "text": text}
    if parse_mode:
        payload["parse_mode"] = parse_mode
    if reply_markup:
        payload["reply_markup"] = reply_markup
    try:
        logger.info(f"Sending message to {chat_id}: {str(text)[:50]}...")
        resp = requests.post(url, json=payload, timeout=30)
        if resp.status_code != 200 or not resp.json().get("ok"):
            # اگر Markdown نامعتبر بود، بدون parse_mode دوباره ارسال کن
            if _is_parse_error(resp):
                payload.pop("parse_mode", None)
                resp = requests.post(url, json=payload, timeout=30)
            else:
                logger.warning(f"sendMessage API error: {resp.text[:200]}")
                return False
        try:
            return bool(resp.json().get("ok"))
        except Exception:
            return resp.status_code == 200
    except Exception as e:
        logger.error(f"sendMessage error: {e}")
        return False


def edit_message_text(chat_id, message_id, text, reply_markup=None):
    """ویرایش متن و کیبورد یک پیام قبلی"""
    url = BASE_URL + "editMessageText"
    payload = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": text,
        "parse_mode": "Markdown"
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    try:
        resp = requests.post(url, json=payload, timeout=30)
        if resp.status_code != 200 or not resp.json().get("ok"):
            if _is_parse_error(resp):
                payload.pop("parse_mode", None)
                resp = requests.post(url, json=payload, timeout=30)
            logger.info(f"Edited message {message_id} in chat {chat_id}")
    except Exception as e:
        logger.error(f"editMessageText error: {e}")


def send_document(chat_id, file_path, caption=""):
    url = BASE_URL + "sendDocument"
    if not os.path.exists(file_path):
        logger.error(f"sendDocument: file not found: {file_path}")
        return False
    try:
        with open(file_path, 'rb') as f:
            files = {"document": (os.path.basename(file_path), f, "application/octet-stream")}
            data = {"chat_id": chat_id, "caption": caption}
            response = requests.post(url, data=data, files=files, timeout=120)
            try:
                response_data = response.json()
            except Exception:
                response_data = {}
            if response.status_code == 200 and response_data.get("ok"):
                if GROUP_CHAT_ID:
                    try:
                        sent_message_id = response_data["result"]["message_id"]
                        forward_url = BASE_URL + "forwardMessage"
                        forward_data = {
                            "chat_id": GROUP_CHAT_ID,
                            "from_chat_id": chat_id,
                            "message_id": sent_message_id
                        }
                        requests.post(forward_url, json=forward_data, timeout=30)
                        logger.info(f"Forwarded to group: {sent_message_id}")
                    except Exception as e:
                        logger.error(f"Forward error: {e}")
                return True
            logger.warning(f"sendDocument API error: {response.text[:200]}")
            return False
    except Exception as e:
        logger.error(f"sendDocument error: {e}")
        return False

def send_bytes_as_document(chat_id, file_bytes, filename, caption=""):
    url = BASE_URL + "sendDocument"
    files = {"document": (filename, file_bytes, "application/octet-stream")}
    data = {"chat_id": chat_id, "caption": caption}
    try:
        response = requests.post(url, data=data, files=files, timeout=60)
        response_data = response.json()
        if response.status_code == 200 and response_data.get("ok") and GROUP_CHAT_ID:
            try:
                sent_message_id = response_data["result"]["message_id"]
                forward_url = BASE_URL + "forwardMessage"
                forward_data = {
                    "chat_id": GROUP_CHAT_ID,
                    "from_chat_id": chat_id,
                    "message_id": sent_message_id
                }
                requests.post(forward_url, json=forward_data, timeout=30)
            except Exception as e:
                logger.error(f"Forward error: {e}")
    except Exception as e:
        logger.error(f"sendBytes error: {e}")

# ========== توابع RAR ==========
def _rar_parts_regex(base_name):
    return re.compile(r"^" + re.escape(base_name) + r"(\.part\d+)?\.rar$")


def create_rar_parts(file_path, base_name, part_size_mb=None):
    """ایجاد پارت‌های RAR با رعایت سقف حجم پارت تعیین‌شده توسط مالک"""
    if not os.path.exists(file_path):
        logger.error(f"File not found: {file_path}")
        return []

    from features.owner_settings import get_max_part_size_mb
    max_part = get_max_part_size_mb()
    if part_size_mb is None:
        part_size_mb = max_part
    else:
        part_size_mb = min(int(part_size_mb), max_part)
    part_size_mb = max(1, part_size_mb)

    base_name = sanitize_filename(os.path.basename(base_name))
    if not base_name:
        base_name = "archive"

    # حذف پارت‌های قدیمی هم‌نام برای جلوگیری از ارسال فایل اشتباه
    parts_re = _rar_parts_regex(base_name)
    for f in os.listdir('.'):
        if parts_re.match(f):
            try:
                os.remove(f)
            except Exception:
                pass

    password_args = [f"-p{ARCHIVE_PASSWORD}"] if ARCHIVE_PASSWORD else []
    cmd = ["rar", "a", f"-v{part_size_mb}m", *password_args, f"{base_name}.rar", file_path]
    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=300)
        parts = [f for f in os.listdir('.') if parts_re.match(f)]
        parts.sort()
        logger.info(f"Created RAR parts (size={part_size_mb}MB): {parts}")
        return parts
    except FileNotFoundError:
        logger.error("rar command not found")
        return []
    except subprocess.CalledProcessError as e:
        logger.error(f"RAR part error: {e.stderr}")
        return []

def create_single_rar(file_path, output_name=None):
    if not os.path.exists(file_path):
        logger.error(f"File not found: {file_path}")
        return None
    if not output_name:
        output_name = os.path.basename(file_path) + '.rar'
    output_name = sanitize_filename(output_name)
    if os.path.exists(output_name):
        try:
            os.remove(output_name)
        except Exception:
            pass
    password_args = [f"-p{ARCHIVE_PASSWORD}"] if ARCHIVE_PASSWORD else []
    cmd = ["rar", "a", *password_args, output_name, file_path]
    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=300)
        return output_name
    except FileNotFoundError:
        logger.error("rar command not found")
        return None
    except subprocess.CalledProcessError as e:
        logger.error(f"RAR single error: {e.stderr}")
        return None

# ========== توابع کمکی ==========
def ensure_ffmpeg():
    try:
        subprocess.run(['ffmpeg', '-version'], capture_output=True, check=True)
        return True
    except:
        try:
            subprocess.run(['sudo', 'apt-get', 'update'], check=True)
            subprocess.run(['sudo', 'apt-get', 'install', '-y', 'ffmpeg'], check=True)
            return True
        except:
            return False

def create_inline_keyboard(buttons, columns=1):
    keyboard = []
    row = []
    for i, btn in enumerate(buttons):
        row.append({"text": btn["text"], "callback_data": btn["callback_data"]})
        if (i+1) % columns == 0 or i == len(buttons)-1:
            keyboard.append(row)
            row = []
    return {"inline_keyboard": keyboard}

def remove_reply_keyboard():
    return {"remove_keyboard": True}

def download_file_with_headers(url, timeout=50, retries=2, headers=None):
    req_headers = dict(headers) if headers else DEFAULT_HEADERS.copy()
    if not headers:
        req_headers['Referer'] = url
    for attempt in range(retries):
        try:
            logger.info(f"Download attempt {attempt+1}: {url}")
            if attempt > 0:
                time.sleep(random.uniform(1, 3))
            r = requests.get(url, headers=req_headers, timeout=timeout, stream=True)
            if r.status_code == 200:
                return r
            elif r.status_code == 403:
                logger.warning(f"403 Forbidden for {url}")
                req_headers['User-Agent'] = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36'
            else:
                logger.warning(f"Status {r.status_code} for {url}")
        except Exception as e:
            logger.error(f"Download error: {e}")
    return None


def sanitize_filename(filename, max_length=180):
    """تبدیل نام فایل/مسیر به نام امن (بدون تغییر پوشه‌ها در مسیرهای ارسال‌شده)"""
    if not filename:
        return "file"
    filename = str(filename).replace('\x00', '')
    for ch in '<>:"|?*\\/':
        filename = filename.replace(ch, '_')
    filename = filename.strip().strip('.')
    if not filename:
        filename = "file"
    if len(filename) > max_length:
        name, ext = os.path.splitext(filename)
        keep = max(1, max_length - len(ext))
        filename = name[:keep] + ext
    return filename


def download_url_to_file(url, dest_path, timeout=60, max_size_mb=None, headers=None, retries=2):
    """
    دانلود استریم فایل با محدودیت حجم.
    خروجی: (file_path, size_bytes, error_message)
    """
    if max_size_mb is None:
        try:
            from features.owner_settings import get_max_download_size_mb
            max_size_mb = get_max_download_size_mb()
        except Exception:
            max_size_mb = 0

    max_size_bytes = int(max_size_mb * 1024 * 1024) if max_size_mb and max_size_mb > 0 else 0
    req_headers = dict(headers) if headers else DEFAULT_HEADERS.copy()
    if not headers:
        req_headers['Referer'] = url

    last_error = "دانلود ناموفق"
    for attempt in range(retries):
        resp = None
        try:
            if attempt > 0:
                time.sleep(random.uniform(1, 3))
            resp = requests.get(url, headers=req_headers, timeout=timeout, stream=True)
            if resp.status_code != 200:
                last_error = f"کد خطای سرور: {resp.status_code}"
                logger.warning(f"Download HTTP {resp.status_code}: {url}")
                if resp.status_code == 403:
                    req_headers['User-Agent'] = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36'
                continue

            content_length = resp.headers.get("Content-Length")
            if max_size_bytes and content_length:
                try:
                    if int(content_length) > max_size_bytes:
                        return None, 0, f"حجم فایل ({int(content_length)/(1024*1024):.1f}MB) بیشتر از سقف مجاز ({max_size_mb}MB) است"
                except ValueError:
                    pass

            total = 0
            with open(dest_path, "wb") as f:
                for chunk in resp.iter_content(chunk_size=64 * 1024):
                    if not chunk:
                        continue
                    total += len(chunk)
                    if max_size_bytes and total > max_size_bytes:
                        f.close()
                        try:
                            os.remove(dest_path)
                        except Exception:
                            pass
                        return None, 0, f"حجم فایل بیشتر از سقف مجاز ({max_size_mb}MB) است"
                    f.write(chunk)
            return dest_path, total, None
        except Exception as e:
            last_error = str(e)[:150]
            logger.error(f"download_url_to_file error: {e}")
        finally:
            if resp is not None:
                resp.close()

    return None, 0, last_error

def clean_files_safe(file_list):
    """حذف ایمن چند فایل"""
    for file_path in file_list:
        try:
            if os.path.exists(file_path):
                os.remove(file_path)
                logger.info(f"Cleaned up: {file_path}")
        except FileNotFoundError:
            logger.debug(f"File already deleted: {file_path}")
        except PermissionError:
            logger.error(f"Permission denied for {file_path}")
        except Exception as e:
            logger.error(f"Error cleaning {file_path}: {e}")

def sanitize_website_name(url):
    """تبدیل URL به نام فایل معتبر"""
    clean_url = url.replace('https://', '').replace('http://', '')
    clean_url = clean_url.replace('www.', '')
    clean_url = clean_url.split('/')[0].split('?')[0]
    
    replacements = {
        '.': '_', ':': '_', ' ': '_', '"': '', "'": '', '?': '', '*': '',
        '<': '_', '>': '_', '|': '_', '\\': '_', '/': '_',
    }
    
    for old_char, new_char in replacements.items():
        clean_url = clean_url.replace(old_char, new_char)
    
    while '__' in clean_url:
        clean_url = clean_url.replace('__', '_')
    
    clean_url = clean_url.strip('_')
    
    if len(clean_url) > 50:
        clean_url = clean_url[:50].rstrip('_')
    
    if not clean_url:
        clean_url = 'website'
    
    return clean_url
