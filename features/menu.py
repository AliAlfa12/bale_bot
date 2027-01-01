from utils import send_message, create_inline_keyboard, remove_reply_keyboard
from features import owner_settings as os_

def show_main_menu(chat_id):
    """نمایش منوی اصلی"""
    text = """🤖 **ربات دانلودر پیشرفته**

لطفاً یکی از گزینه‌ها را انتخاب کنید:"""
    
    btns = [
        {"text": "🔍 جستجوی GitHub", "callback_data": "menu_search"},
        {"text": "📥 دانلود ریپو", "callback_data": "menu_download"},
        {"text": "🏷️ ریلیزها", "callback_data": "menu_releases"},
        {"text": "💻 دستورات Shell", "callback_data": "menu_cli"},
        {"text": "🤖 Gemini AI", "callback_data": "menu_ai"},
        {"text": "📁 دانلود فایل", "callback_data": "menu_download_link"},
        {"text": "🌐 دانلود وبسایت", "callback_data": "menu_download_website"},
        {"text": "🔗 استخراج لینک", "callback_data": "menu_extract_links"},
        {"text": "🎬 یوتیوب", "callback_data": "menu_youtube"},
        {"text": "📄 متن صفحه", "callback_data": "menu_page_reader"},
        {"text": "🧲 تورنت / مگنت", "callback_data": "menu_torrent"},
        {"text": "📰 خواندن RSS", "callback_data": "menu_rss"},
        {"text": "🧰 ابزارها", "callback_data": "menu_tools"},
        {"text": "⚙️ تنظیمات", "callback_data": "menu_settings"},
        {"text": "🌐 تست شبکه", "callback_data": "menu_network_test"},
        {"text": "❓ راهنما", "callback_data": "menu_help"},
    ]
    
    reply_markup = create_inline_keyboard(btns, columns=2)
    send_message(chat_id, text, reply_markup)

def show_settings_menu(chat_id):
    """منوی تنظیمات کاربر"""
    from features.user_settings import get_user_settings, DOWNLOAD_TYPES
    settings = get_user_settings(chat_id)
    current = DOWNLOAD_TYPES.get(settings.get('download_type', 'direct'), 'نامشخص')
    folder = settings.get('google_drive_folder_id') or 'تنظیم نشده'
    text = (
        "⚙️ **تنظیمات شما**\n\n"
        f"📥 نوع دانلود: {current}\n"
        f"📂 Folder ID گوگل درایو: `{folder}`\n\n"
        "یکی از گزینه‌ها را انتخاب کنید:"
    )
    btns = [
        {"text": "📦 دانلود مستقیم (پارت‌بندی)", "callback_data": "settings_download_direct"},
        {"text": "☁️ آپلود به Google Drive", "callback_data": "settings_download_gdrive"},
        {"text": "🕘 تاریخچه دانلودها", "callback_data": "menu_history"},
        {"text": "🔙 بازگشت", "callback_data": "back_to_menu"},
    ]
    send_message(chat_id, text, reply_markup=create_inline_keyboard(btns, columns=1))


def show_history(chat_id):
    from features.history import get_history
    items = get_history(chat_id, limit=10)
    if not items:
        text = "🕘 **تاریخچه دانلودها**\n\n_هنوز موردی ثبت نشده است._"
    else:
        lines = ["🕘 **آخرین دانلودها:**", ""]
        for i, item in enumerate(items, 1):
            lines.append(f"{i}. {item.get('title', '-')}  `{item.get('time', '')}`")
        text = "\n".join(lines)
    btns = [
        {"text": "🗑️ پاک کردن تاریخچه", "callback_data": "history_clear"},
        {"text": "🔙 بازگشت", "callback_data": "menu_settings"},
    ]
    send_message(chat_id, text, reply_markup=create_inline_keyboard(btns, columns=1))


def show_tools_menu(chat_id):
    text = (
        "🧰 **ابزارها**\n\n"
        "ابزار شبکه یا متن مورد نظر را انتخاب کنید:"
    )
    btns = [
        {"text": "🌍 IP و موقعیت ربات", "callback_data": "tool_ip"},
        {"text": "🚀 تست سرعت", "callback_data": "tool_speed"},
        {"text": "📡 DNS Lookup", "callback_data": "tool_dns"},
        {"text": "🔎 HTTP Headers", "callback_data": "tool_headers"},
        {"text": "🔌 بررسی پورت", "callback_data": "tool_port"},
        {"text": "🔐 هش متن", "callback_data": "tool_hash"},
        {"text": "🔒 Base64 Encode", "callback_data": "tool_b64e"},
        {"text": "🔓 Base64 Decode", "callback_data": "tool_b64d"},
        {"text": "🔗 URL Encode", "callback_data": "tool_urle"},
        {"text": "🔗 URL Decode", "callback_data": "tool_urld"},
        {"text": "📋 فرمت JSON", "callback_data": "tool_json"},
        {"text": "🔙 بازگشت", "callback_data": "back_to_menu"},
    ]
    send_message(chat_id, text, reply_markup=create_inline_keyboard(btns, columns=2))

def show_gdrive_settings(chat_id):
    text = "📂 لطفاً Folder ID پوشه Google Drive خود را وارد کنید:"
    send_message(chat_id, text, reply_markup=remove_reply_keyboard())

def show_help(chat_id):
    text = (
        "📚 **راهنمای ربات**\n\n"
        "🔍 جستجو در گیت‌هاب (با نام ریپو یا نام کاربری)\n"
        "📦 دانلود ریپو (با فرمت owner/repo)\n"
        "🏷️ مشاهده ریلیزها و دانلود نسخه خاص\n"
        "💻 اجرای دستورات لینوکسی (ls, ping -c 4, curl, ...)\n"
        "🤖 سوال از هوش مصنوعی (Gemini)\n"
        "📥 دانلود فایل از لینک مستقیم\n"
        "🌐 دانلود کامل وب‌سایت (HTML + assets)\n"
        "🔗 استخراج تمام لینک‌های یک وب‌سایت\n"
        "🎬 دانلود ویدیو و صدا از یوتیوب\n"
        "📄 خواندن متن قابل مطالعه صفحه وب\n"
        "🧲 دانلود تورنت / مگنت\n"
        "📰 خواندن فید RSS / Atom\n"
        "🧰 ابزارهای شبکه و متن (IP، DNS، پورت، سرعت، Base64، JSON، ...)\n"
        "📡 تست دسترسی به سایت‌های معروف\n\n"
        "🔐 دستورات مالک: `/admin` (پنل مدیریت)، `/id` (نمایش شناسه چت)\n"
        "⚠️ حجم پارت‌ها و سقف دانلود توسط مالک تعیین می‌شود\n"
        "⚠️ فایل‌های دانلود شده با رمز عبور (در صورت تنظیم) محافظت می‌شوند"
    )
    send_message(chat_id, text)

# ========== پنل ادمین (فقط مالک) ==========
def show_admin_panel(chat_id):
    s = os_.load_owner_settings()
    mode = os_.ACCESS_MODES.get(s['access_mode'], s['access_mode'])
    allowed_count = len(s['allowed_users'])
    skip_text = "✅ فعال" if s['skip_offline_updates'] else "❌ غیرفعال"
    max_dl = s['max_download_size_mb']
    max_dl_text = "بدون محدودیت" if max_dl == 0 else f"{max_dl} MB"
    text = (
        "🛠 **پنل مدیریت ربات**\n\n"
        f"👤 مالک: `{s['owner_id']}`\n"
        f"🔐 حالت دسترسی: {mode}\n"
        f"👥 کاربران مجاز: {allowed_count} نفر\n"
        f"📦 سقف حجم هر پارت RAR: {s['max_part_size_mb']} MB\n"
        f"📥 سقف حجم فایل دانلودی: {max_dl_text}\n"
        f"⏭️ رد کردن درخواست‌های زمان آفلاین: {skip_text}\n"
        f"⏱️ مهلت پردازش پیام‌های اخیر: {s['offline_grace_seconds']} ثانیه\n"
    )
    btns = [
        {"text": f"🔐 حالت دسترسی: {mode}", "callback_data": "admin_modes"},
        {"text": "📦 تغییر سقف حجم پارت", "callback_data": "admin_set_part"},
        {"text": "📥 تغییر سقف حجم دانلود", "callback_data": "admin_set_maxdl"},
        {"text": "👥 مدیریت کاربران مجاز", "callback_data": "admin_users"},
        {"text": f"⏭️ رد کردن پیام‌های آفلاین: {'روشن' if s['skip_offline_updates'] else 'خاموش'}",
         "callback_data": "admin_toggle_skip"},
        {"text": "🔙 بازگشت به منو", "callback_data": "back_to_menu"},
    ]
    send_message(chat_id, text, reply_markup=create_inline_keyboard(btns, columns=1))


def show_admin_modes(chat_id):
    current = os_.get_access_mode()
    btns = []
    for key, label in os_.ACCESS_MODES.items():
        mark = "✅ " if key == current else ""
        btns.append({"text": f"{mark}{label}", "callback_data": f"admin_mode_{key}"})
    btns.append({"text": "🔙 بازگشت", "callback_data": "admin_panel"})
    text = (
        "🔐 **حالت دسترسی را انتخاب کنید**\n\n"
        "🌐 همه: همه کاربران می‌توانند از ربات استفاده کنند\n"
        "✅ لیست مجاز: فقط مالک و کاربران لیست مجاز\n"
        "🔒 فقط ادمین: هیچ کاربر دیگری به امکانات ربات دسترسی ندارد (فقط پنل ادمین)"
    )
    send_message(chat_id, text, reply_markup=create_inline_keyboard(btns, columns=1))


def show_admin_users(chat_id):
    allowed = os_.get_allowed_users()
    if allowed:
        lines = "\n".join(f"• `{uid}`" for uid in allowed)
    else:
        lines = "_هیچ کاربر مجازی ثبت نشده است_"
    text = f"👥 **کاربران مجاز**\n\n{lines}"
    btns = []
    for uid in allowed[:20]:
        btns.append({"text": f"🗑️ حذف {uid}", "callback_data": f"admin_del_user_{uid}"})
    btns.append({"text": "➕ افزودن کاربر", "callback_data": "admin_add_user"})
    btns.append({"text": "🔙 بازگشت", "callback_data": "admin_panel"})
    send_message(chat_id, text, reply_markup=create_inline_keyboard(btns, columns=1))


# توابع ask_for_*
def ask_for_repo_name(chat_id):
    msg = "لطفاً عبارت جستجو را وارد کنید:\n- برای ریپوی دقیق: `owner/repo`\n- برای جستجوی کلی: یک کلمه (مثل `deltachat`)"
    send_message(chat_id, msg, reply_markup=remove_reply_keyboard())

def ask_for_command(chat_id):
    msg = "💻 لطفاً دستور لینوکسی خود را وارد کنید:\nمثال: `ls -la` یا `ping -c 4 google.com`\n⚠️ دستورات خطرناک مجاز نیستند."
    send_message(chat_id, msg, reply_markup=remove_reply_keyboard())

def ask_for_ai_question(chat_id):
    msg = "🤖 لطفاً سوال خود را از هوش مصنوعی بپرسید:"
    send_message(chat_id, msg, reply_markup=remove_reply_keyboard())

def ask_for_download_link(chat_id):
    msg = "📥 لطفاً لینک مستقیم فایل را وارد کنید:"
    send_message(chat_id, msg, reply_markup=remove_reply_keyboard())

def ask_for_website_url(chat_id):
    msg = "🌐 لطفاً آدرس وب‌سایت (مثال: https://example.com) را وارد کنید:"
    send_message(chat_id, msg, reply_markup=remove_reply_keyboard())

def ask_for_extract_links_url(chat_id):
    msg = "🔗 لطفاً آدرس وب‌سایت برای استخراج لینک‌ها را وارد کنید:"
    send_message(chat_id, msg, reply_markup=remove_reply_keyboard())

def ask_for_youtube_url(chat_id):
    msg = "🎬 لطفاً آدرس ویدیوی یوتیوب را وارد کنید:"
    send_message(chat_id, msg, reply_markup=remove_reply_keyboard())


def ask_for_page_url(chat_id):
    send_message(chat_id, "📄 لطفاً آدرس صفحه وب را برای خواندن متن وارد کنید:", reply_markup=remove_reply_keyboard())


def ask_for_rss_url(chat_id):
    send_message(chat_id, "📰 لطفاً آدرس فید RSS یا Atom را وارد کنید:", reply_markup=remove_reply_keyboard())


def ask_for_torrent_url(chat_id):
    send_message(
        chat_id,
        "🧲 لطفاً لینک magnet یا آدرس فایل `.torrent` را وارد کنید:\n"
        "⚠️ حجم خروجی از سقف تعیین‌شده توسط مالک بیشتر نباشد و دانلود حداکثر 10 دقیقه طول می‌کشد.",
        reply_markup=remove_reply_keyboard()
    )


def ask_for_tool_input(chat_id, context, prompt):
    send_message(chat_id, prompt, reply_markup=remove_reply_keyboard())
