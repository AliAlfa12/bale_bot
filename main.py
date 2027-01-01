import os
import time
import requests
import signal
from urllib.parse import urlparse, unquote

from utils import (
    send_message, edit_message_text, send_document, send_bytes_as_document,
    create_inline_keyboard, remove_reply_keyboard, logger,
    download_file_with_headers, create_rar_parts, create_single_rar,
    clean_files_safe, sanitize_website_name, sanitize_filename,
    download_url_to_file
)
from features import owner_settings as owner
from features.user_settings import (
    get_user_settings, set_download_type, set_google_drive_folder,
    upload_to_google_drive, DOWNLOAD_TYPES
)
from features.menu import (
    show_main_menu, show_help, ask_for_repo_name, ask_for_command,
    ask_for_ai_question, ask_for_download_link, ask_for_website_url,
    ask_for_extract_links_url, ask_for_youtube_url,
    show_settings_menu, show_gdrive_settings,
    show_admin_panel, show_admin_modes, show_admin_users,
    show_tools_menu, show_history,
    ask_for_page_url, ask_for_rss_url, ask_for_torrent_url, ask_for_tool_input
)
from features.net_tools import (
    get_ip_info, dns_lookup, http_headers, check_port, speed_test
)
from features.tools import (
    text_hash, base64_encode, base64_decode, url_encode, url_decode, format_json
)
from features.page_reader import read_page_text
from features.rss_reader import fetch_rss
from features.torrent import download_torrent
from features.history import add_history, clear_history
from features.github import (
    search_github, get_user_repos, download_repo, get_releases,
    get_release_assets, download_release_asset
)
from features.shell import run_command
from features.ai import ask_gemini
from features.network_test import test_site_accessibility
from features.website_downloader import download_website
from features.link_extractor import extract_links_from_webpage
from features.youtube_downloader import download_youtube_video, download_youtube_audio

user_states = {}
DENIED_NOTIFIED = set()

# ✅ Global flag for graceful shutdown
SHUTDOWN_REQUESTED = False


def signal_handler(signum, frame):
    """✅ Handle shutdown signals gracefully"""
    global SHUTDOWN_REQUESTED
    logger.info(f"📢 Received signal {signum}, preparing to shutdown...")
    SHUTDOWN_REQUESTED = True


# Register signal handlers
signal.signal(signal.SIGTERM, signal_handler)
signal.signal(signal.SIGINT, signal_handler)


def get_updates(offset, timeout=25, limit=None):
    """دریافت آپدیت‌ها از Bale"""
    url = f"https://tapi.bale.ai/bot{os.environ['BALE_TOKEN']}/getUpdates"
    params = {"offset": offset, "timeout": timeout, "allowed_updates": ["message", "callback_query"]}
    if limit is not None:
        params["limit"] = limit

    try:
        resp = requests.get(url, params=params, timeout=max(10, timeout + 5))

        if resp.status_code == 200:
            data = resp.json()
            if data.get("ok"):
                return data.get("result", [])
            else:
                logger.warning(f"API error: {data.get('description', 'Unknown')}")

        elif resp.status_code in (502, 503):
            logger.warning(f"⚠️ Server {resp.status_code} - will retry")
            time.sleep(2)
            return []

        elif resp.status_code == 429:
            logger.warning("⚠️ Rate limited - waiting...")
            time.sleep(10)
            return []

        else:
            logger.error(f"HTTP {resp.status_code}")

    except requests.Timeout:
        logger.warning("⚠️ Timeout")
    except requests.ConnectionError:
        logger.warning("⚠️ Connection error")
    except Exception as e:
        logger.error(f"Error: {e}")

    return []


def save_offset(offset, offset_file="offset.txt"):
    try:
        with open(offset_file, "w") as f:
            f.write(str(offset))
    except Exception as e:
        logger.error(f"save_offset error: {e}")


def _update_timestamp(update):
    """استخراج زمان (unix) آپدیت در صورت وجود"""
    source = update.get("message")
    if not source and update.get("callback_query"):
        source = update["callback_query"].get("message")
    if not source and update.get("edited_message"):
        source = update.get("edited_message")
    if source and source.get("date"):
        try:
            return float(source["date"])
        except (TypeError, ValueError):
            return None
    return None


def drain_pending_updates(offset, grace_seconds=0, max_batches=1000):
    """
    رد کردن/تخلیه آپدیت‌های انباشته شده در زمان آفلاین بودن ربات.
    با فراخوانی getUpdates و جلو بردن offset، صف سرور خالی می‌شود.
    اگر grace_seconds > 0 باشد، پیام‌های جدیدتر از این مدت نگه داشته می‌شوند.
    خروجی: (offset, skipped_count, kept_updates)
    """
    skipped = 0
    kept = []
    cutoff = time.time() - grace_seconds
    batches = 0

    while batches < max_batches:
        updates = get_updates(offset, timeout=0, limit=100)
        if not updates:
            break
        batches += 1
        for upd in updates:
            update_id = upd.get("update_id")
            if update_id is not None and update_id >= offset:
                offset = update_id + 1
            keep = False
            if grace_seconds > 0:
                ts = _update_timestamp(upd)
                if ts is not None and ts >= cutoff:
                    keep = True
            if keep:
                kept.append(upd)
            else:
                skipped += 1
        # ذخیره offset هر چند دسته برای ایمنی
        if batches % 10 == 0:
            save_offset(offset)

    if batches >= max_batches:
        logger.warning(f"⚠️ Offline drain reached max batches ({max_batches}); remaining updates may still exist")

    return offset, skipped, kept


def _truncate(text, limit=3900):
    text = str(text)
    if len(text) > limit:
        return text[:limit] + "\n... (خروجی کوتاه شد)"
    return text


def _send_parts(chat_id, parts, description):
    """ارسال پارت‌های آماده و پاک‌سازی آن‌ها"""
    if not parts:
        send_message(chat_id, "❌ فایلی برای ارسال وجود ندارد")
        return False
    try:
        if len(parts) == 1:
            send_document(chat_id, parts[0], f"✅ {description}")
        else:
            send_message(chat_id, f"📦 {len(parts)} پارت RAR")
            for part_file in parts:
                send_document(chat_id, part_file, f"📎 {os.path.basename(part_file)}")
        add_history(chat_id, description, "download")
        return True
    finally:
        clean_files_safe(parts)


def handle_rar_download(chat_id, file_path, description, cleanup=True):
    """✅ RAR download - with Google Drive support and owner part-size cap"""
    try:
        user_settings = get_user_settings(chat_id)
        download_type = user_settings.get('download_type', 'direct')

        logger.info(f"Download type: {download_type}")

        # ✅ نوع 1: دانلود مستقیم (پارت‌بندی)
        if download_type == 'direct':
            logger.info(f"Direct download: {file_path}")
            base_name = sanitize_filename(os.path.splitext(os.path.basename(file_path))[0])
            parts = create_rar_parts(file_path, base_name)

            if cleanup:
                try:
                    os.remove(file_path)
                except Exception:
                    pass

            if not parts:
                send_message(chat_id, "❌ خطا در فشرده‌سازی")
                return False

            return _send_parts(chat_id, parts, description)

        # ✅ نوع 2: آپلود به Google Drive
        elif download_type == 'google_drive':
            logger.info(f"Google Drive upload: {file_path}")

            folder_id = user_settings.get('google_drive_folder_id')
            if not folder_id:
                send_message(chat_id, "❌ Folder ID تنظیم نشده است\n\nلطفاً تنظیمات را بررسی کنید")
                return False

            deploy_url = os.environ.get('GOOGLE_DRIVE_DEPLOY_URL')
            if not deploy_url:
                send_message(chat_id, "❌ Deploy URL تنظیم نشده است")
                logger.error("GOOGLE_DRIVE_DEPLOY_URL not set")
                return False

            send_message(chat_id, "⏳ در حال آپلود به Google Drive...")

            base_name = sanitize_filename(os.path.splitext(os.path.basename(file_path))[0])
            rar_file = create_single_rar(file_path, f"{base_name}.rar")
            if not rar_file:
                send_message(chat_id, "❌ خطا در فشرده‌سازی فایل")
                return False

            try:
                success, message = upload_to_google_drive(rar_file, folder_id, deploy_url)
                send_message(chat_id, message)
                if success:
                    add_history(chat_id, f"{description} (Google Drive)", "gdrive")
                return success
            finally:
                if cleanup:
                    clean_files_safe([file_path, rar_file])
            return False

        send_message(chat_id, "❌ نوع دانلود نامعتبر است")
        return False

    except Exception as e:
        logger.error(f"handle_rar_download error: {e}", exc_info=True)
        send_message(chat_id, f"❌ خطا: {str(e)[:150]}")
        return False


def _notify_denied(chat_id):
    if chat_id in DENIED_NOTIFIED:
        return
    DENIED_NOTIFIED.add(chat_id)
    send_message(chat_id, "⛔️ دسترسی شما به این ربات محدود شده است.\nبرای دریافت دسترسی با مالک ربات تماس بگیرید.")


def _handle_admin_callback(chat_id, data):
    """پردازش callback های پنل ادمین (فقط مالک)"""
    if data == "admin_panel":
        show_admin_panel(chat_id)
    elif data == "admin_modes":
        show_admin_modes(chat_id)
    elif data.startswith("admin_mode_"):
        mode = data[len("admin_mode_"):]
        if owner.set_access_mode(mode):
            send_message(chat_id, f"✅ حالت دسترسی تغییر کرد: {owner.ACCESS_MODES[mode]}")
        else:
            send_message(chat_id, "❌ حالت دسترسی نامعتبر است")
        show_admin_panel(chat_id)
    elif data == "admin_set_part":
        user_states[chat_id] = {"action": "waiting_for_admin_value", "context": "max_part_size"}
        send_message(chat_id, "📦 سقف حجم هر پارت RAR را به مگابایت وارد کنید (عدد صحیح، مثلاً 19):",
                     reply_markup=remove_reply_keyboard())
    elif data == "admin_set_maxdl":
        user_states[chat_id] = {"action": "waiting_for_admin_value", "context": "max_download_size"}
        send_message(chat_id, "📥 سقف حجم فایل دانلودی را به مگابایت وارد کنید (0 = بدون محدودیت):",
                     reply_markup=remove_reply_keyboard())
    elif data == "admin_users":
        show_admin_users(chat_id)
    elif data == "admin_add_user":
        user_states[chat_id] = {"action": "waiting_for_admin_value", "context": "add_user"}
        send_message(chat_id, "👤 شناسه عددی (chat_id) کاربر را وارد کنید:\n(کاربر با دستور `/id` می‌تواند شناسه خود را ببیند)",
                     reply_markup=remove_reply_keyboard())
    elif data.startswith("admin_del_user_"):
        target = data[len("admin_del_user_"):]
        if owner.remove_allowed_user(target):
            send_message(chat_id, f"✅ کاربر `{target}` حذف شد")
        else:
            send_message(chat_id, "❌ خطا در حذف کاربر")
        show_admin_users(chat_id)
    elif data == "admin_toggle_skip":
        new_value = not owner.get_skip_offline_updates()
        owner.set_skip_offline_updates(new_value)
        send_message(chat_id, f"⏭️ رد کردن پیام‌های زمان آفلاین: {'روشن ✅' if new_value else 'خاموش ❌'}")
        show_admin_panel(chat_id)


def process_callback(chat_id, message_id, data):
    """✅ پردازش callback ها"""
    logger.info(f"Callback: {data[:50]}")

    try:
        # ========== پنل ادمین ==========
        if data == "admin_panel" or data.startswith("admin_"):
            if not owner.is_owner(chat_id):
                send_message(chat_id, "⛔️ این بخش فقط برای مالک ربات است.")
                return
            _handle_admin_callback(chat_id, data)
            return

        # ========== منوی اصلی ==========
        if data == "menu_search":
            user_states[chat_id] = {"action": "waiting_for_repo", "context": "search"}
            ask_for_repo_name(chat_id)
        elif data == "menu_download":
            user_states[chat_id] = {"action": "waiting_for_repo", "context": "download"}
            ask_for_repo_name(chat_id)
        elif data == "menu_releases":
            user_states[chat_id] = {"action": "waiting_for_repo", "context": "releases"}
            ask_for_repo_name(chat_id)
        elif data == "menu_cli":
            user_states[chat_id] = {"action": "waiting_for_command"}
            ask_for_command(chat_id)
        elif data == "menu_ai":
            user_states[chat_id] = {"action": "waiting_for_ai"}
            ask_for_ai_question(chat_id)
        elif data == "menu_download_link":
            user_states[chat_id] = {"action": "waiting_for_download_link"}
            ask_for_download_link(chat_id)
        elif data == "menu_download_website":
            user_states[chat_id] = {"action": "waiting_for_website_url"}
            ask_for_website_url(chat_id)
        elif data == "menu_extract_links":
            user_states[chat_id] = {"action": "waiting_for_extract_links"}
            ask_for_extract_links_url(chat_id)
        elif data == "menu_youtube":
            user_states[chat_id] = {"action": "waiting_for_youtube"}
            ask_for_youtube_url(chat_id)
        elif data == "menu_page_reader":
            user_states[chat_id] = {"action": "waiting_for_page_url"}
            ask_for_page_url(chat_id)
        elif data == "menu_rss":
            user_states[chat_id] = {"action": "waiting_for_rss_url"}
            ask_for_rss_url(chat_id)
        elif data == "menu_torrent":
            user_states[chat_id] = {"action": "waiting_for_torrent"}
            ask_for_torrent_url(chat_id)
        elif data == "menu_tools":
            show_tools_menu(chat_id)
        elif data == "menu_history":
            show_history(chat_id)
        elif data == "history_clear":
            clear_history(chat_id)
            send_message(chat_id, "✅ تاریخچه پاک شد")
            show_history(chat_id)
        elif data == "tool_ip":
            send_message(chat_id, "⏳ در حال دریافت اطلاعات IP...")
            send_message(chat_id, _truncate(get_ip_info()), parse_mode=None)
            show_tools_menu(chat_id)
        elif data == "tool_speed":
            send_message(chat_id, "⏳ در حال تست سرعت دانلود (حدود 10MB)...")
            send_message(chat_id, _truncate(speed_test()), parse_mode=None)
            show_tools_menu(chat_id)
        elif data in ("tool_dns", "tool_headers", "tool_port", "tool_hash",
                      "tool_b64e", "tool_b64d", "tool_urle", "tool_urld", "tool_json"):
            tool_context = data[len("tool_"):]
            prompts = {
                "dns": "📡 دامنه یا آدرس سایت را وارد کنید (مثال: github.com):",
                "headers": "🔎 آدرس URL را وارد کنید (مثال: https://example.com):",
                "port": "🔌 آدرس و پورت را به صورت `host:port` وارد کنید (مثال: 1.1.1.1:443):",
                "hash": "🔐 متن مورد نظر را برای محاسبه MD5/SHA1/SHA256 وارد کنید:",
                "b64e": "🔒 متن مورد نظر را برای Base64 Encode وارد کنید:",
                "b64d": "🔓 متن Base64 را برای Decode وارد کنید:",
                "urle": "🔗 متن مورد نظر را برای URL Encode وارد کنید:",
                "urld": "🔗 متن URL Encoded را برای Decode وارد کنید:",
                "json": "📋 متن JSON را وارد کنید تا مرتب نمایش داده شود:",
            }
            user_states[chat_id] = {"action": "waiting_for_tool_input", "context": tool_context}
            ask_for_tool_input(chat_id, tool_context, prompts.get(tool_context, "متن را وارد کنید:"))

        elif data in ("menu_settings", "settings_menu"):
            show_settings_menu(chat_id)
        elif data == "settings_download_direct":
            set_download_type(chat_id, 'direct')
            send_message(chat_id, "✅ نوع دانلود: دانلود مستقیم (پارت‌بندی)")
            show_settings_menu(chat_id)
        elif data == "settings_download_gdrive":
            set_download_type(chat_id, 'google_drive')
            send_message(chat_id, "✅ نوع دانلود: آپلود به Google Drive")
            show_gdrive_settings(chat_id)
            user_states[chat_id] = {"action": "waiting_for_gdrive_folder_id"}

        elif data == "menu_network_test":
            test_site_accessibility(chat_id)
            show_main_menu(chat_id)
        elif data == "menu_help":
            show_help(chat_id)
            show_main_menu(chat_id)
        elif data == "back_to_menu":
            if chat_id in user_states:
                del user_states[chat_id]
            show_main_menu(chat_id)

        # ========== GitHub ==========
        elif data.startswith("github_repo_"):
            repo = data[12:]
            btns = [
                {"text": "📥 دانلود ریپو", "callback_data": f"download_repo_{repo}"},
                {"text": "🏷️ ریلیزها", "callback_data": f"releases_repo_{repo}"},
                {"text": "🔙 منو", "callback_data": "back_to_menu"}
            ]
            reply_markup = create_inline_keyboard(btns, columns=1)
            edit_message_text(chat_id, message_id, f"📦 **{repo}**", reply_markup)

        elif data.startswith("github_user_"):
            username = data[12:]
            keyboard, error = get_user_repos(username)
            if error:
                send_message(chat_id, error)
            else:
                edit_message_text(chat_id, message_id, f"📁 ریپوهای {username}:", keyboard)

        elif data.startswith("download_repo_"):
            repo = data[14:]
            edit_message_text(chat_id, message_id, f"⬇️ دانلود {repo}...", None)
            result = download_repo(repo)
            if isinstance(result, dict) and result.get("type") == "download":
                _send_parts(chat_id, result["parts"], repo)
            else:
                send_message(chat_id, result)
            show_main_menu(chat_id)

        elif data.startswith("releases_repo_"):
            repo = data[14:]
            keyboard, error = get_releases(repo)
            if error:
                send_message(chat_id, error)
            else:
                edit_message_text(chat_id, message_id, f"🏷️ ریلیزهای {repo}:", keyboard)

        elif data.startswith("github_release_assets_"):
            rest = data[len("github_release_assets_"):]
            parts = rest.split("|")
            if len(parts) == 2:
                repo, tag = parts
                keyboard, error = get_release_assets(repo, tag)
                if error:
                    send_message(chat_id, error)
                else:
                    edit_message_text(chat_id, message_id, f"📦 فایل‌های {tag}:", keyboard)

        elif data.startswith("github_download_asset_"):
            rest = data[len("github_download_asset_"):]
            parts = rest.split("|")
            if len(parts) == 3:
                repo, tag, asset_name = parts
                result = download_release_asset(repo, tag, asset_name)
                if isinstance(result, dict) and result.get("type") == "download":
                    _send_parts(chat_id, result["parts"], asset_name)
                else:
                    send_message(chat_id, result)
                show_main_menu(chat_id)

        # ========== YouTube ==========
        elif data in ("youtube_choice_video", "youtube_choice_audio"):
            state = user_states.get(chat_id, {})
            url = state.get("url")
            if not url:
                send_message(chat_id, "❌ لینک پیدا نشد؛ لطفاً دوباره از منو تلاش کنید.")
                show_main_menu(chat_id)
                return
            del user_states[chat_id]
            if data == "youtube_choice_video":
                file_path, result = download_youtube_video(url, chat_id, send_message)
            else:
                file_path, result = download_youtube_audio(url, chat_id, send_message)
            if file_path:
                handle_rar_download(chat_id, file_path, "🎬 ویدیو" if data == "youtube_choice_video" else "🎵 صدا")
            else:
                send_message(chat_id, result)
            show_main_menu(chat_id)

        # سازگاری با callback های قدیمی
        elif data.startswith("youtube_video_"):
            url = data[14:]
            file_path, result = download_youtube_video(url, chat_id, send_message)
            if file_path:
                handle_rar_download(chat_id, file_path, "🎬 ویدیو")
            else:
                send_message(chat_id, result)
            show_main_menu(chat_id)

        elif data.startswith("youtube_audio_"):
            url = data[15:]
            file_path, result = download_youtube_audio(url, chat_id, send_message)
            if file_path:
                handle_rar_download(chat_id, file_path, "🎵 صدا")
            else:
                send_message(chat_id, result)
            show_main_menu(chat_id)

    except Exception as e:
        logger.error(f"Callback error: {e}", exc_info=True)
        send_message(chat_id, f"❌ خطا: {str(e)[:150]}")


def process_message(chat_id, text):
    """✅ پردازش پیام‌ها"""
    try:
        if chat_id in user_states:
            state = user_states[chat_id]
            action = state.get("action")

            if action == "waiting_for_admin_value":
                if not owner.is_owner(chat_id):
                    del user_states[chat_id]
                    return
                value = text.strip()
                ctx = state.get("context")
                del user_states[chat_id]

                if ctx == "max_part_size":
                    if owner.set_max_part_size_mb(value):
                        send_message(chat_id, f"✅ سقف حجم هر پارت: {owner.get_max_part_size_mb()} MB")
                    else:
                        send_message(chat_id, "❌ عدد نامعتبر است (باید حداقل 1 باشد)")
                elif ctx == "max_download_size":
                    if owner.set_max_download_size_mb(value):
                        val = owner.get_max_download_size_mb()
                        send_message(chat_id, f"✅ سقف حجم دانلود: {'بدون محدودیت' if val == 0 else f'{val} MB'}")
                    else:
                        send_message(chat_id, "❌ عدد نامعتبر است (0 یا بیشتر وارد کنید)")
                elif ctx == "add_user":
                    if owner.add_allowed_user(value):
                        send_message(chat_id, f"✅ کاربر `{value}` به لیست مجاز اضافه شد")
                    else:
                        send_message(chat_id, "❌ شناسه کاربر نامعتبر است")
                show_admin_panel(chat_id)
                return

            if action == "waiting_for_repo":
                repo = text.strip()
                ctx = state.get("context", "search")
                del user_states[chat_id]

                if ctx == "search":
                    keyboard, err = search_github(repo)
                    if err:
                        send_message(chat_id, err)
                    else:
                        send_message(chat_id, "نتایج:", reply_markup=keyboard)
                elif ctx == "download":
                    result = download_repo(repo)
                    if isinstance(result, dict) and result.get("type") == "download":
                        _send_parts(chat_id, result["parts"], repo)
                    else:
                        send_message(chat_id, result)
                    show_main_menu(chat_id)
                elif ctx == "releases":
                    keyboard, err = get_releases(repo)
                    if err:
                        send_message(chat_id, err)
                    else:
                        send_message(chat_id, f"🏷️ ریلیزهای {repo}:", reply_markup=keyboard)
                    show_main_menu(chat_id)

            elif action == "waiting_for_command":
                cmd = text.strip()
                del user_states[chat_id]
                run_command(cmd, chat_id)
                show_main_menu(chat_id)

            elif action == "waiting_for_ai":
                q = text.strip()
                del user_states[chat_id]
                ask_gemini(q, chat_id)
                show_main_menu(chat_id)

            elif action == "waiting_for_download_link":
                url = text.strip()
                del user_states[chat_id]
                try:
                    if not url.startswith(('http://', 'https://')):
                        send_message(chat_id, "❌ لینک باید با http یا https شروع شود")
                    else:
                        fname = sanitize_filename(unquote(os.path.basename(urlparse(url).path)) or "file")
                        send_message(chat_id, "⏳ در حال دانلود...")
                        path, size, error = download_url_to_file(url, fname, timeout=60)
                        if path:
                            size_mb = size / (1024 * 1024)
                            handle_rar_download(chat_id, path, f"📁 {size_mb:.1f}MB")
                        else:
                            send_message(chat_id, f"❌ دانلود ناموفق: {error}")
                except Exception as e:
                    send_message(chat_id, f"❌ خطا: {str(e)[:150]}")
                show_main_menu(chat_id)

            elif action == "waiting_for_website_url":
                url = text.strip()
                del user_states[chat_id]
                result = download_website(url, chat_id)
                if isinstance(result, bytes):
                    website_name = sanitize_website_name(url)
                    filename = sanitize_filename(f"{website_name}.zip")
                    try:
                        with open(filename, "wb") as f:
                            f.write(result)
                        handle_rar_download(chat_id, filename, f"🌐 {url}")
                    except Exception as e:
                        logger.error(f"Website save error: {e}")
                        send_message(chat_id, f"❌ خطا در ذخیره فایل: {str(e)[:150]}")
                else:
                    send_message(chat_id, f"❌ {result}")
                show_main_menu(chat_id)

            elif action == "waiting_for_extract_links":
                url = text.strip()
                del user_states[chat_id]
                file_path, error = extract_links_from_webpage(url)
                if error:
                    send_message(chat_id, error)
                else:
                    send_document(chat_id, file_path, "🔗 لینک‌ها")
                    add_history(chat_id, f"استخراج لینک: {url}", "links")
                    try:
                        os.remove(file_path)
                    except Exception:
                        pass
                show_main_menu(chat_id)

            elif action == "waiting_for_page_url":
                url = text.strip()
                del user_states[chat_id]
                send_message(chat_id, "⏳ در حال دریافت و پردازش صفحه...")
                result = read_page_text(url)
                send_message(chat_id, _truncate(result), parse_mode=None)
                show_main_menu(chat_id)

            elif action == "waiting_for_rss_url":
                url = text.strip()
                del user_states[chat_id]
                send_message(chat_id, "⏳ در حال دریافت فید RSS...")
                result = fetch_rss(url)
                send_message(chat_id, _truncate(result), parse_mode=None)
                show_main_menu(chat_id)

            elif action == "waiting_for_torrent":
                url = text.strip()
                del user_states[chat_id]
                zip_path, error = download_torrent(url, chat_id, send_message)
                if zip_path:
                    handle_rar_download(chat_id, zip_path, "🧲 تورنت / مگنت")
                else:
                    send_message(chat_id, error or "❌ دانلود تورنت ناموفق بود")
                show_main_menu(chat_id)

            elif action == "waiting_for_tool_input":
                tool_context = state.get("context")
                del user_states[chat_id]
                value = text
                try:
                    if tool_context == "dns":
                        result = dns_lookup(value)
                    elif tool_context == "headers":
                        result = http_headers(value)
                    elif tool_context == "port":
                        result = check_port(value)
                    elif tool_context == "hash":
                        result = text_hash(value)
                    elif tool_context == "b64e":
                        result = base64_encode(value)
                    elif tool_context == "b64d":
                        result = base64_decode(value)
                    elif tool_context == "urle":
                        result = url_encode(value)
                    elif tool_context == "urld":
                        result = url_decode(value)
                    elif tool_context == "json":
                        result = format_json(value)
                    else:
                        result = "❌ ابزار نامعتبر است"
                except Exception as e:
                    result = f"❌ خطا: {str(e)[:150]}"
                send_message(chat_id, _truncate(result), parse_mode=None)
                show_tools_menu(chat_id)

            elif action == "waiting_for_gdrive_folder_id":
                folder_id = text.strip()
                del user_states[chat_id]

                if set_google_drive_folder(chat_id, folder_id):
                    send_message(chat_id, f"✅ Folder ID ذخیره شد: `{folder_id}`")
                    show_settings_menu(chat_id)
                else:
                    send_message(chat_id, "❌ خطا در ذخیره Folder ID")
                    show_main_menu(chat_id)

            elif action == "waiting_for_youtube":
                url = text.strip()
                # ذخیره URL در state تا callback_data از محدودیت طول رد نشود
                user_states[chat_id] = {"action": "waiting_for_youtube_choice", "url": url}
                btns = [
                    {"text": "🎬 ویدیو", "callback_data": "youtube_choice_video"},
                    {"text": "🎵 صدا", "callback_data": "youtube_choice_audio"},
                    {"text": "🔙 منو", "callback_data": "back_to_menu"}
                ]
                send_message(chat_id, "انتخاب کنید:", reply_markup=create_inline_keyboard(btns, columns=1))

            return

        if text == "/id":
            send_message(chat_id, f"🆔 شناسه چت شما: `{chat_id}`")
        elif text in ("/admin", "/panel"):
            if owner.is_owner(chat_id):
                show_admin_panel(chat_id)
            else:
                send_message(chat_id, "⛔️ این بخش فقط برای مالک ربات است.")
        elif text == "/start":
            show_main_menu(chat_id)
        elif text == "/help":
            show_help(chat_id)
            show_main_menu(chat_id)
        else:
            send_message(chat_id, "❓ از منو استفاده کنید")
            show_main_menu(chat_id)

    except Exception as e:
        logger.error(f"Message error: {e}", exc_info=True)
        send_message(chat_id, f"❌ خطا: {str(e)[:150]}")


def handle_update(upd):
    """پردازش یک آپدیت با بررسی دسترسی"""
    try:
        if "callback_query" in upd:
            cb = upd["callback_query"]
            msg = cb.get("message") or {}
            chat = msg.get("chat") or {}
            chat_id = chat.get("id")
            if chat_id is None:
                return
            message_id = msg.get("message_id")
            data = cb.get("data", "")

            try:
                requests.post(
                    f"https://tapi.bale.ai/bot{os.environ['BALE_TOKEN']}/answerCallbackQuery",
                    json={"callback_query_id": cb["id"]},
                    timeout=5
                )
            except Exception:
                pass

            # bootstrapping مالک از طریق /admin در پیام (نه callback)
            if not owner.is_authorized(chat_id):
                _notify_denied(chat_id)
                return

            process_callback(chat_id, message_id, data)

        elif "message" in upd:
            msg = upd["message"]
            chat_id = msg["chat"]["id"]
            text = msg.get("text") or ""
            if not text:
                return

            # /id برای همه در دسترس است تا کاربر بتواند شناسه خود را به مالک بدهد
            if text.strip() == "/id":
                send_message(chat_id, f"🆔 شناسه چت شما: `{chat_id}`")
                return

            # اگر مالکی تنظیم نشده باشد، اولین /admin مالک را ثبت می‌کند
            if text.strip() in ("/admin", "/panel"):
                owner.bind_owner(chat_id)

            if not owner.is_authorized(chat_id):
                _notify_denied(chat_id)
                return

            process_message(chat_id, text)

    except Exception as e:
        logger.error(f"Update error: {e}", exc_info=True)


def main():
    """✅ Main bot loop with graceful shutdown and offline backlog draining"""
    global SHUTDOWN_REQUESTED

    offset_file = "offset.txt"
    offset = 0
    if os.path.exists(offset_file):
        try:
            offset = int(open(offset_file).read().strip() or "0")
        except Exception:
            offset = 0

    logger.info("=" * 60)
    logger.info("🤖 BOT STARTED")
    logger.info(f"Offset: {offset}")
    logger.info(f"Access mode: {owner.get_access_mode()}")
    logger.info(f"Owner ID: {owner.get_owner_id()}")
    logger.info(f"Max part size: {owner.get_max_part_size_mb()} MB")
    logger.info("=" * 60)

    kept_updates = []
    if owner.get_skip_offline_updates():
        logger.info("⏭️ Draining updates accumulated while offline...")
        drain_start = time.time()
        offset, skipped, kept_updates = drain_pending_updates(
            offset, grace_seconds=owner.get_offline_grace_seconds()
        )
        save_offset(offset, offset_file)
        logger.info(
            f"✅ Offline drain done in {time.time() - drain_start:.1f}s | "
            f"skipped={skipped}, kept={len(kept_updates)}, offset={offset}"
        )

    start_time = time.time()
    MAX_RUNTIME = 330 * 60  # 330 دقیقه = 5.5 ساعت

    # پردازش پیام‌های اخیر نگه داشته شده (در صورت تنظیم grace)
    for upd in kept_updates:
        if SHUTDOWN_REQUESTED:
            break
        handle_update(upd)

    try:
        while (time.time() - start_time) < MAX_RUNTIME and not SHUTDOWN_REQUESTED:
            try:
                updates = get_updates(offset)

                if not updates:
                    time.sleep(1)
                    continue

                for upd in updates:
                    if SHUTDOWN_REQUESTED:
                        break

                    update_id = upd.get("update_id")
                    if update_id is not None and update_id >= offset:
                        offset = update_id + 1

                    handle_update(upd)
                    save_offset(offset, offset_file)

            except Exception as e:
                logger.error(f"Loop error: {e}")
                time.sleep(5)

    except KeyboardInterrupt:
        logger.info("💤 Interrupted")
    except Exception as e:
        logger.error(f"Fatal error: {e}")
    finally:
        save_offset(offset, offset_file)
        elapsed = (time.time() - start_time) / 60
        logger.info("=" * 60)
        logger.info("🤖 BOT STOPPED")
        logger.info(f"Runtime: {elapsed:.0f} minutes")
        logger.info(f"Offset: {offset}")
        logger.info("=" * 60)


if __name__ == "__main__":
    main()
