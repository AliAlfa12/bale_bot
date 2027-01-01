"""ابزارهای متنی: هش، Base64، URL Encode/Decode، JSON Formatter"""

import base64
import hashlib
import json
from urllib.parse import quote, unquote


def text_hash(text):
    data = text.encode('utf-8')
    md5 = hashlib.md5(data).hexdigest()
    sha1 = hashlib.sha1(data).hexdigest()
    sha256 = hashlib.sha256(data).hexdigest()
    return f"MD5: {md5}\nSHA1: {sha1}\nSHA256: {sha256}"


def base64_encode(text):
    try:
        return base64.b64encode(text.encode('utf-8')).decode('ascii')
    except Exception as e:
        return f"❌ خطا: {e}"


def base64_decode(text):
    try:
        s = text.strip()
        padding = (-len(s)) % 4
        if padding:
            s += '=' * padding
        return base64.b64decode(s).decode('utf-8', errors='replace')
    except Exception as e:
        return f"❌ خطا در دیکد Base64: {e}"


def url_encode(text):
    return quote(text, safe='')


def url_decode(text):
    return unquote(text)


def format_json(text):
    try:
        obj = json.loads(text)
        return json.dumps(obj, indent=2, ensure_ascii=False)
    except Exception as e:
        return f"❌ JSON نامعتبر است: {e}"
