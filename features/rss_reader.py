"""خواندن فیدهای RSS و Atom"""

import requests
import xml.etree.ElementTree as ET
from utils import DEFAULT_HEADERS, logger


def fetch_rss(url, limit=8):
    url = url.strip()
    if not url.startswith(('http://', 'https://')):
        url = 'https://' + url
    try:
        r = requests.get(url, headers=DEFAULT_HEADERS, timeout=20)
        if r.status_code != 200:
            return f"❌ خطا در دریافت فید (HTTP {r.status_code})"
        root = ET.fromstring(r.content)

        items = []
        # RSS 2.0
        for item in root.findall('.//item')[:limit]:
            title = (item.findtext('title') or 'بدون عنوان').strip()
            link = (item.findtext('link') or '').strip()
            pub = (item.findtext('pubDate') or '').strip()
            items.append((title, link, pub))

        # Atom
        if not items:
            ns = {'a': 'http://www.w3.org/2005/Atom'}
            entries = root.findall('.//a:entry', ns)
            if not entries:
                # بدون namespace
                entries = root.findall('.//entry')
            for entry in entries[:limit]:
                title = (entry.findtext('{http://www.w3.org/2005/Atom}title') or entry.findtext('title') or 'بدون عنوان').strip()
                link = ''
                for l in entry.findall('{http://www.w3.org/2005/Atom}link'):
                    href = l.get('href')
                    if href and (l.get('rel') in (None, 'alternate')):
                        link = href
                        break
                if not link:
                    for l in entry.findall('link'):
                        link = l.get('href') or (l.text or '')
                        if link:
                            break
                updated = (entry.findtext('{http://www.w3.org/2005/Atom}updated') or entry.findtext('updated') or '').strip()
                items.append((title, link, updated))

        if not items:
            return "⚠️ آیتمی در این فید پیدا نشد (فید معتبر RSS/Atom نبود)."

        title_feed = (root.findtext('.//channel/title') or root.findtext('{http://www.w3.org/2005/Atom}title') or 'RSS').strip()
        lines = [f"📰 {title_feed}", "─" * 30]
        for i, (title, link, date) in enumerate(items, 1):
            lines.append(f"{i}. {title}")
            if date:
                lines.append(f"   🕒 {date}")
            if link:
                lines.append(f"   🔗 {link}")
            lines.append("")
        return "\n".join(lines).strip()
    except ET.ParseError:
        return "❌ محتوای برگشتی یک فید XML معتبر نیست"
    except requests.Timeout:
        return "❌ زمان دریافت فید تمام شد"
    except Exception as e:
        logger.error(f"fetch_rss error: {e}")
        return f"❌ خطا: {str(e)[:150]}"
