# App1/utils/socials.py
import re

_BUILDERS = {
    "instagram":  lambda h: f"https://instagram.com/{h}",
    "facebook":   lambda h: f"https://facebook.com/{h}",
    "tiktok":     lambda h: f"https://tiktok.com/@{h}",
    "x_twitter":  lambda h: f"https://x.com/{h}",
    "youtube":    lambda h: f"https://www.youtube.com/@{h}",
    "linkedin":   lambda h: f"https://www.linkedin.com/in/{h}/",
    "telegram":   lambda h: f"https://t.me/{h}",
}

_URL_RE = re.compile(r"^https?://", re.I)

def normalize_url_or_handle(kind: str, value: str) -> str:
    v = (value or "").strip()
    if not v:
        return ""
    if _URL_RE.match(v):
        return re.sub(r"^http://", "https://", v, flags=re.I)
    h = v.lstrip("@").strip().strip("/").split("?")[0].split("#")[0]
    b = _BUILDERS.get(kind)
    return b(h) if b and h else ""
