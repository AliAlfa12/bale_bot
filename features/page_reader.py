"""خواندن متن قابل مطالعه یک صفحه وب"""

import requests
import re
from bs4 import BeautifulSoup
from utils import DEFAULT_HEADERS, logger

MAX_CHARS = 4000


def read_page_text(url):
    url = url.strip()
    if not url.startswith(('http://', 'https://')):
        url = 'https://' + url
    try:
        r = requests.get(url, headers=DEFAULT_HEADERS, timeout=20)
        if r.status_code != 200:
            return f"❌ خطا: وضعیت {r.status_code}"
        if not r.encoding or r.encoding.lower() == 'iso-8859-1':
            r.encoding = r.apparent_encoding or 'utf-8'

        soup = BeautifulSoup(r.text, 'html.parser')
        for tag in soup(['script', 'style', 'noscript', 'svg', 'nav', 'footer', 'header', 'aside', 'form']):
            tag.decompose()

        title = (soup.title.get_text(strip=True) if soup.title else '') or url
        description = ''
        meta_desc = soup.find('meta', attrs={'name': re.compile(r'^description$', re.I)})
        if meta_desc and meta_desc.get('content'):
            description = meta_desc.get('content', '').strip()

        paragraphs = []
        for elem in soup.find_all(['h1', 'h2', 'h3', 'h4', 'p', 'li', 'blockquote', 'pre']):
            text = elem.get_text(" ", strip=True)
            if text and len(text) > 1:
                if elem.name in ('h1', 'h2', 'h3', 'h4'):
                    paragraphs.append(f"\n## {text}")
                else:
                    paragraphs.append(text)

        body_text = "\n".join(paragraphs).strip()
        if not body_text:
            body_text = soup.get_text(" ", strip=True)

        body_text = re.sub(r'\n{3,}', '\n\n', body_text)
        truncated = len(body_text) > MAX_CHARS
        if truncated:
            body_text = body_text[:MAX_CHARS] + "\n\n... (متن طولانی‌تر است و کوتاه شده)"

        parts = [f"📄 {title}"]
        if description:
            parts.append(f"📝 {description[:500]}")
        parts.append(f"🔗 {url}")
        parts.append("─" * 30)
        parts.append(body_text)
        if truncated:
            parts.append("⚠️ متن کوتاه شده است")
        return "\n".join(parts)
    except requests.Timeout:
        return "❌ زمان دریافت صفحه تمام شد"
    except requests.ConnectionError as e:
        return f"❌ خطا در اتصال: {str(e)[:120]}"
    except Exception as e:
        logger.error(f"read_page_text error: {e}")
        return f"❌ خطا: {str(e)[:150]}"
