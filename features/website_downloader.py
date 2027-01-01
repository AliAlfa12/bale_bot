import io
import zipfile
import requests
import os
import time
import random
import re
import posixpath
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse, urldefrag
from utils import DEFAULT_HEADERS, logger


def sanitize_filename(filename):
    filename = filename.replace('\x00', '').replace('<', '_').replace('>', '_').replace(':', '_').replace('"', '_').replace('|', '_').replace('?', '_').replace('*', '_').replace('\\', '_').replace('/', '_')
    if len(filename) > 200:
        name, ext = os.path.splitext(filename)
        filename = name[:190] + ext
    return filename


def sanitize_zip_path(path):
    """پاک‌سازی مسیر داخل ZIP با حفظ ساختار پوشه‌ها"""
    parts = []
    for part in str(path).replace('\\', '/').split('/'):
        if part in ('', '.', '..'):
            continue
        parts.append(sanitize_filename(part))
    return '/'.join(parts) or 'file'

def download_website(url, chat_id=None):
    if not url.startswith(('http://', 'https://')):
        url = 'http://' + url

    logger.info(f"Starting website download: {url}")

    if chat_id:
        from utils import send_message
        send_message(chat_id, f"🌐 شروع دانلود وب‌سایت: {url}")

    try:
        logger.info(f"Fetching website HTML from: {url}")
        headers = DEFAULT_HEADERS.copy()
        r = requests.get(url, headers=headers, timeout=20)

        if r.status_code != 200:
            error_msg = f"❌ خطا: وضعیت {r.status_code}\n\nجزئیات: سرور پاسخ داده ولی بدون موفقیت"
            logger.error(f"Website fetch failed - Status: {r.status_code}, URL: {url}")
            return error_msg

        logger.info(f"HTML fetched successfully ({len(r.content)} bytes)")
        # جلوگیری از خطای decode در برخی صفحات
        if not r.encoding or r.encoding.lower() == 'iso-8859-1':
            r.encoding = r.apparent_encoding or 'utf-8'
        soup = BeautifulSoup(r.text, 'html.parser')
        asset_mapping = {}
        used_paths = set()
        css_sources = {}
        assets = []

        # استخراج CSS
        logger.info("Extracting CSS files...")
        for link in soup.find_all('link', rel='stylesheet', href=True):
            assets.append(('css', urljoin(url, link['href']), link))
        logger.info(f"Found {len([a for a in assets if a[0] == 'css'])} CSS files")

        # استخراج JavaScript
        logger.info("Extracting JavaScript files...")
        for script in soup.find_all('script', src=True):
            assets.append(('js', urljoin(url, script['src']), script))
        logger.info(f"Found {len([a for a in assets if a[0] == 'js'])} JS files")

        # استخراج تصاویر
        logger.info("Extracting images...")
        for img in soup.find_all('img'):
            img_src = img.get('src') or img.get('data-src') or img.get('data-lazy-src')
            if img_src:
                assets.append(('image', urljoin(url, img_src), img))
        logger.info(f"Found {len([a for a in assets if a[0] == 'image'])} images")

        # استخراج تصاویر پس‌زمینه
        logger.info("Extracting background images...")
        for elem in soup.find_all(style=re.compile(r'background.*url')):
            style = elem.get('style', '')
            urls = re.findall(r'url\([\'"]?(.*?)[\'"]?\)', style)
            for img_url in urls:
                if img_url and not img_url.startswith('data:'):
                    assets.append(('image', urljoin(url, img_url), elem))

        # استخراج ویدیوها
        logger.info("Extracting videos...")
        for video in soup.find_all('video'):
            if video.get('src'):
                assets.append(('video', urljoin(url, video['src']), video))
            for source in video.find_all('source', src=True):
                assets.append(('video', urljoin(url, source['src']), source))
        logger.info(f"Found {len([a for a in assets if a[0] == 'video'])} videos")

        # استخراج صوت‌ها
        logger.info("Extracting audio files...")
        for audio in soup.find_all('audio'):
            if audio.get('src'):
                assets.append(('audio', urljoin(url, audio['src']), audio))
            for source in audio.find_all('source', src=True):
                assets.append(('audio', urljoin(url, source['src']), source))
        logger.info(f"Found {len([a for a in assets if a[0] == 'audio'])} audio files")

        # حذف تکراری‌ها بر اساس URL (نگه‌داشتن همه تگ‌های ارجاع‌دهنده برای اصلاح HTML)
        unique_assets = {}
        for asset_type, asset_url, tag in assets:
            if asset_url not in unique_assets:
                unique_assets[asset_url] = (asset_type, [tag])
            else:
                unique_assets[asset_url][1].append(tag)

        logger.info(f"Total unique assets: {len(unique_assets)}")
        
        try:
            from features.owner_settings import get_max_download_size_mb
            max_total_bytes = get_max_download_size_mb() * 1024 * 1024
        except Exception:
            max_total_bytes = 0
        total_asset_bytes = 0

        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
            downloaded_count = 0
            failed_count = 0
            
            for idx, (asset_url, (asset_type, tag)) in enumerate(unique_assets.items(), 1):
                try:
                    asset_url, _ = urldefrag(asset_url)
                    
                    if asset_url.startswith('data:'):
                        logger.debug(f"Skipping data URL: {asset_url[:50]}")
                        continue
                    
                    parsed = urlparse(asset_url)
                    path = parsed.path
                    
                    if not path or path == '/':
                        logger.warning(f"Invalid path for: {asset_url}")
                        continue
                    
                    if path.startswith('/'):
                        path = path[1:]
                    
                    # تعیین نوع پوشه
                    if asset_type == 'css':
                        zip_path = f"assets/css/{path}"
                    elif asset_type == 'js':
                        zip_path = f"assets/js/{path}"
                    elif asset_type == 'image':
                        zip_path = f"assets/images/{path}"
                    elif asset_type == 'video':
                        zip_path = f"assets/videos/{path}"
                    elif asset_type == 'audio':
                        zip_path = f"assets/audios/{path}"
                    else:
                        zip_path = f"assets/other/{path}"
                    
                    zip_path = sanitize_zip_path(zip_path)
                    
                    # تکرار چک
                    if zip_path in asset_mapping.values():
                        base, ext = os.path.splitext(zip_path)
                        counter = 1
                        while f"{base}_{counter}{ext}" in asset_mapping.values():
                            counter += 1
                        zip_path = f"{base}_{counter}{ext}"
                    
                    # دانلود
                    time.sleep(random.uniform(0.1, 0.3))
                    logger.debug(f"[{idx}/{len(unique_assets)}] Downloading: {asset_url[:80]}")
                    
                    asset_resp = requests.get(
                        asset_url, 
                        headers=DEFAULT_HEADERS.copy(),
                        timeout=15,
                        allow_redirects=True
                    )
                    
                    if asset_resp.status_code == 200:
                        content_size_mb = len(asset_resp.content) / (1024 * 1024)
                        
                        if content_size_mb > 50:
                            logger.warning(f"File too large ({content_size_mb:.2f}MB), skipping: {asset_url}")
                            failed_count += 1
                            continue

                        if max_total_bytes and (total_asset_bytes + len(asset_resp.content)) > max_total_bytes:
                            logger.warning(f"Total download size limit reached, skipping: {asset_url}")
                            failed_count += 1
                            continue

                        total_asset_bytes += len(asset_resp.content)
                        zf.writestr(zip_path, asset_resp.content)
                        asset_mapping[asset_url] = zip_path
                        downloaded_count += 1
                        logger.debug(f"Downloaded: {asset_url} ({content_size_mb:.2f}MB)")
                        
                        # تصحیح در HTML
                        if tag and hasattr(tag, 'name'):
                            if tag.name == 'link':
                                tag['href'] = zip_path
                            elif tag.name == 'script':
                                tag['src'] = zip_path
                            elif tag.name == 'img':
                                tag['src'] = zip_path
                                if 'data-src' in tag.attrs:
                                    del tag['data-src']
                                if 'data-lazy-src' in tag.attrs:
                                    del tag['data-lazy-src']
                            elif tag.name in ('source', 'video', 'audio'):
                                tag['src'] = zip_path
                    else:
                        logger.warning(f"Failed to download {asset_url} - Status: {asset_resp.status_code}")
                        failed_count += 1
                
                except requests.Timeout:
                    logger.warning(f"Timeout downloading: {asset_url}")
                    failed_count += 1
                    continue

                content = asset_resp.content
                content_size_mb = len(content) / (1024 * 1024)

                if content_size_mb > 50:
                    logger.warning(f"File too large ({content_size_mb:.2f}MB), skipping: {asset_url}")
                    failed_count += 1
                    continue

                if max_total_bytes and (total_asset_bytes + len(content)) > max_total_bytes:
                    logger.warning(f"Total download size limit reached, skipping: {asset_url}")
                    failed_count += 1
                    continue

                total_asset_bytes += len(content)
                entries[zip_path] = content
                used_paths.add(zip_path)
                asset_mapping[clean_url] = zip_path
                if asset_type == 'css':
                    css_sources[zip_path] = clean_url
                downloaded_count += 1

                # تصحیح لینک‌ها در HTML (همه تگ‌های ارجاع‌دهنده به این منبع)
                for tag in tags:
                    if tag is None or not hasattr(tag, 'name'):
                        continue
                    if tag.name == 'link':
                        tag['href'] = zip_path
                    elif tag.name == 'script':
                        tag['src'] = zip_path
                    elif tag.name == 'img':
                        tag['src'] = zip_path
                        tag.attrs.pop('data-src', None)
                        tag.attrs.pop('data-lazy-src', None)
                    elif tag.name in ('source', 'video', 'audio'):
                        tag['src'] = zip_path

            except requests.Timeout:
                logger.warning(f"Timeout downloading: {asset_url}")
                failed_count += 1
            except requests.ConnectionError as e:
                logger.warning(f"Connection error for {asset_url}: {e}")
                failed_count += 1
            except Exception as e:
                logger.warning(f"Error downloading {asset_url}: {e}")
                failed_count += 1
                continue

        logger.info(f"Asset download summary - Success: {downloaded_count}, Failed: {failed_count}, Total: {len(unique_assets)}")

        # تصحیح URL ها در CSS
        logger.info("Processing CSS files...")
        url_pattern = re.compile(r'url\([\'"]?(.*?)[\'"]?\)')
        for zip_path, css_bytes in list(entries.items()):
            if not zip_path.startswith('assets/css/'):
                continue
            try:
                css_content = css_bytes.decode('utf-8', errors='ignore')
                css_base_url = css_sources.get(zip_path, url)

                def replacer(match):
                    orig = match.group(1).strip()
                    if not orig or orig.startswith('data:'):
                        return match.group(0)
                    abs_url = urljoin(css_base_url, orig)
                    abs_url, _ = urldefrag(abs_url)
                    if abs_url in asset_mapping:
                        # مسیر نسبی درست از فایل CSS به فایل مقصد
                        target = asset_mapping[abs_url]
                        rel = posixpath.relpath(target, posixpath.dirname(zip_path))
                        return f"url('{rel}')"
                    return match.group(0)

                new_css = url_pattern.sub(replacer, css_content)
                entries[zip_path] = new_css.encode('utf-8')
            except Exception as e:
                logger.warning(f"Error processing CSS {zip_path}: {e}")

        # نوشتن HTML و فایل اطلاعات
        logger.info("Saving HTML file...")
        entries['index.html'] = str(soup).encode('utf-8')
        info_text = f"""تعداد منابع دانلود شده: {downloaded_count}/{len(unique_assets)}
تعداد ناموفق: {failed_count}
آدرس: {url}

نکات:
- تمام عکس‌ها، فایل‌های CSS و JavaScript در پوشه assets موجود است
- فایل index.html نقطه شروع است
- اگر برخی عکس‌ها لود نشد، ممکن است به دلیل CORS یا سرور باشد
- برای باز کردن: index.html را در مرورگر باز کنید"""
        entries['info.txt'] = info_text.encode('utf-8')

        # ساخت ZIP در یک مرحله بدون رکورد تکراری
        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
            for name, content in entries.items():
                zf.writestr(name, content)

        result_size_mb = len(zip_buffer.getvalue()) / (1024 * 1024)
        logger.info(f"Website download completed - Size: {result_size_mb:.2f}MB, Assets: {downloaded_count}")
        return zip_buffer.getvalue()

    except requests.Timeout:
        error_msg = "❌ خطا: زمان مجاز برای دانلود وب‌سایت تمام شد\n\nلطفا دوباره تلاش کنید یا یک وب‌سایت کوچک‌تر را انتخاب کنید"
        logger.error(f"Website download timeout: {url}")
        return error_msg
    except requests.ConnectionError as e:
        error_msg = f"❌ خطا در اتصال به وب‌سایت:\n{str(e)[:100]}\n\nلطفا آدرس را بررسی کنید"
        logger.error(f"Website download connection error: {e}")
        return error_msg
    except Exception as e:
        error_msg = f"❌ خطا در دانلود وب‌سایت:\n{str(e)[:150]}"
        logger.error(f"download_website error: {e}", exc_info=True)
        return error_msg
