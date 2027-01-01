"""ابزارهای شبکه: IP، DNS، HTTP Headers، بررسی پورت و تست سرعت"""

import socket
import time
import requests
from urllib.parse import urlparse
from utils import DEFAULT_HEADERS, logger


def get_ip_info():
    try:
        r = requests.get(
            "https://ipinfo.io/json",
            headers={"User-Agent": "curl/8.0"},
            timeout=10
        )
        if r.status_code != 200:
            return f"❌ خطا در دریافت اطلاعات IP (HTTP {r.status_code})"
        data = r.json()
        lines = [
            "🌍 اطلاعات IP ربات (خروجی اینترنت):",
            f"IP: {data.get('ip', '-')}",
            f"شهر: {data.get('city', '-')}",
            f"منطقه: {data.get('region', '-')}",
            f"کشور: {data.get('country', '-')}",
            f"ISP/Org: {data.get('org', '-')}",
            f"Location: {data.get('loc', '-')}",
            f"Timezone: {data.get('timezone', '-')}",
        ]
        return "\n".join(lines)
    except Exception as e:
        logger.error(f"get_ip_info error: {e}")
        return f"❌ خطا: {str(e)[:150]}"


def dns_lookup(domain):
    domain = domain.strip()
    for prefix in ("http://", "https://"):
        if domain.startswith(prefix):
            domain = urlparse(domain).netloc or domain
    if not domain:
        return "❌ دامنه نامعتبر است"
    try:
        hostname, aliases, ips = socket.gethostbyname_ex(domain)
        lines = [f"📡 نتایج DNS برای {domain}:", f"Hostname: {hostname}"]
        if aliases:
            lines.append(f"Aliases: {', '.join(aliases)}")
        lines.append("IPs:")
        for ip in ips:
            lines.append(f"  • {ip}")
        return "\n".join(lines)
    except socket.gaierror as e:
        return f"❌ دامنه پیدا نشد: {e}"
    except Exception as e:
        return f"❌ خطا: {str(e)[:150]}"


def http_headers(url):
    url = url.strip()
    if not url.startswith(('http://', 'https://')):
        url = 'https://' + url
    try:
        start = time.time()
        r = requests.get(url, headers=DEFAULT_HEADERS, timeout=15, allow_redirects=True, stream=True)
        elapsed = int((time.time() - start) * 1000)
        interesting = [
            'server', 'content-type', 'content-length', 'location',
            'via', 'cf-ray', 'x-powered-by', 'cache-control', 'last-modified',
            'strict-transport-security', 'x-frame-options', 'content-security-policy'
        ]
        lines = [
            f"🔎 بررسی HTTP: {url}",
            f"Status: {r.status_code} {r.reason}",
            f"زمان پاسخ: {elapsed} ms",
            f"آدرس نهایی: {r.url}",
            "",
            "Headers مهم:"
        ]
        headers_lower = {k.lower(): v for k, v in r.headers.items()}
        for key in interesting:
            if key in headers_lower:
                lines.append(f"  {key}: {headers_lower[key][:200]}")
        lines.append("")
        lines.append(f"تعداد کل هدرها: {len(headers_lower)}")
        r.close()
        return "\n".join(lines)
    except requests.Timeout:
        return "❌ زمان اتصال تمام شد"
    except requests.ConnectionError as e:
        return f"❌ خطا در اتصال: {str(e)[:120]}"
    except Exception as e:
        return f"❌ خطا: {str(e)[:150]}"


def check_port(host_port):
    text = host_port.strip().replace(" ", "")
    if ":" not in text:
        return "❌ فرمت را به صورت host:port وارد کنید (مثال: google.com:443)"
    host, port_str = text.rsplit(":", 1)
    try:
        port = int(port_str)
        if not (0 < port < 65536):
            raise ValueError
    except ValueError:
        return "❌ شماره پورت نامعتبر است"
    try:
        start = time.time()
        with socket.create_connection((host, port), timeout=5):
            elapsed = int((time.time() - start) * 1000)
            return f"✅ پورت {port} روی {host} باز است ({elapsed} ms)"
    except socket.timeout:
        return f"❌ اتصال به {host}:{port} timeout شد"
    except Exception as e:
        return f"❌ پورت {port} روی {host} بسته یا غیرقابل دسترس است: {str(e)[:100]}"


def speed_test():
    url = "https://speed.cloudflare.com/__down?bytes=10000000"
    try:
        start = time.time()
        downloaded = 0
        with requests.get(url, headers=DEFAULT_HEADERS, timeout=30, stream=True) as r:
            if r.status_code != 200:
                return f"❌ خطا در تست سرعت (HTTP {r.status_code})"
            for chunk in r.iter_content(chunk_size=64 * 1024):
                if chunk:
                    downloaded += len(chunk)
        elapsed = max(time.time() - start, 0.001)
        mbps = (downloaded * 8) / (elapsed * 1_000_000)
        mb = downloaded / (1024 * 1024)
        return f"🚀 تست سرعت دانلود:\nحجم: {mb:.1f} MB\nزمان: {elapsed:.2f} ثانیه\nسرعت: {mbps:.1f} Mbps"
    except Exception as e:
        logger.error(f"speed_test error: {e}")
        return f"❌ خطا در تست سرعت: {str(e)[:150]}"
