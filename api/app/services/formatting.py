"""Platform formatting: turns canonical post content into what each network receives.

- Instagram: caption, CTA, blank line, full hashtag block (≤30).
- Facebook: caption, CTA, and only the 3 most relevant hashtags (hashtag-heavy FB posts underperform).
"""

from app.models import Platform

FB_HASHTAGS = 3


def format_for_platform(platform: str, caption: str, cta: str, hashtags: list[str]) -> dict:
    p = Platform(platform)
    tags = hashtags[:30] if p == Platform.INSTAGRAM else hashtags[:FB_HASHTAGS]
    body = caption.strip()
    if cta:
        body += f"\n\n{cta.strip()}"
    text = body + (("\n\n" if p == Platform.INSTAGRAM else "\n") + " ".join(tags) if tags else "")
    return {"text": text, "hashtags": tags, "char_count": len(text)}


def build_variants(platforms: list[str], caption: str, cta: str, hashtags: list[str]) -> dict:
    return {p: format_for_platform(p, caption, cta, hashtags) for p in platforms}
