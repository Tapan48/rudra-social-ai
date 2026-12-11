"""Deterministic, rule-based guard against unsupported business claims.

Runs on every AI generation *and* every manual edit (no LLM needed), so a user
cannot approve content that invents guarantees, medical/financial promises,
superlatives, prices, discounts or statistics the business hasn't verified.

A claim is allowed when it is backed by one of the business's `verified_facts`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

Severity = str  # "low" | "medium" | "high"


@dataclass(frozen=True)
class Rule:
    pattern: re.Pattern[str]
    reason: str
    severity: Severity


def _r(p: str) -> re.Pattern[str]:
    return re.compile(p, re.IGNORECASE)


RULES: list[Rule] = [
    Rule(_r(r"\bguarantee(?:d|s)?\b|\brisk[- ]free\b|\bno[- ]risk\b"), "Absolute guarantee", "high"),
    Rule(
        _r(
            r"\bcures?\b|\bheals?\b|\bclinically\b|\bscientifically proven\b|"
            r"\bdoctor[- ]recommended\b"
        ),
        "Medical / scientific claim",
        "high",
    ),
    Rule(
        _r(r"\blose\s+\d+\s*(?:kg|kgs|kilos|lbs?|pounds)\b|\bweight[- ]loss\b"),
        "Health outcome promise",
        "high",
    ),
    Rule(_r(r"(?<!\w)#1\b|\bno\.?\s?1\b|\bnumber\s+one\b"), "Ranking claim (#1)", "high"),
    Rule(
        _r(r"\b(?:double|triple)\s+your\b|\bget rich\b|\bguaranteed returns?\b|\bearn\s+\S*\d"),
        "Financial outcome promise",
        "high",
    ),
    Rule(
        _r(
            r"\b(?:the\s+)?(?:best|greatest|cheapest|fastest|finest|top[- ]rated|award[- ]winning|"
            r"world[- ]class|unbeatable|unmatched|most\s+(?:popular|trusted|loved))\b"
        ),
        "Unverifiable superlative",
        "medium",
    ),
    Rule(
        _r(r"\b(?:only|first)\s+\w+(?:\s+\w+)?\s+in\s+(?:town|the city|india|the world)\b"),
        "Exclusivity claim",
        "medium",
    ),
    Rule(
        _r(r"\b(?:always|never)\s+(?:fail|late|wrong|disappoint)s?\b|\b100\s*%"), "Absolute claim", "medium"
    ),
]

# Numbers that usually represent offers, prices or statistics.
NUMERIC_CLAIM = re.compile(
    r"(?:[₹$€£]\s?\d[\d,]*(?:\.\d+)?|\d[\d,]*(?:\.\d+)?\s?(?:%|percent|off\b)|"
    r"\b\d[\d,]{2,}\+?\s+(?:customers|clients|members|users|reviews|people|orders)|"
    r"\b\d(?:\.\d)?\s?(?:-|\s)?stars?\b)",
    re.IGNORECASE,
)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower()).strip()


def _digits(s: str) -> str:
    return re.sub(r"[^\d.]", "", s)


def _backed_by_facts(snippet: str, facts: list[str]) -> bool:
    snip = _norm(snippet)
    nums = _digits(snippet)
    for fact in facts:
        f = _norm(fact)
        if snip and snip in f:
            return True
        if nums and nums in _digits(fact) and any(w in f for w in snip.split() if len(w) > 3):
            return True
        if nums and nums == _digits(fact):
            return True
    return False


def _context(text: str, start: int, end: int, pad: int = 30) -> str:
    s = max(0, start - pad)
    e = min(len(text), end + pad)
    return ("…" if s > 0 else "") + text[s:e].strip() + ("…" if e < len(text) else "")


def validate_claims(text: str, verified_facts: list[str]) -> list[dict]:
    """Return a list of {text, reason, severity, source="rules"} flags (deduplicated)."""
    flags: list[dict] = []
    seen: set[str] = set()

    def add(match_text: str, reason: str, severity: Severity, ctx: str) -> None:
        key = f"{_norm(match_text)}|{reason}"
        if key in seen:
            return
        seen.add(key)
        flags.append(
            {
                "text": ctx,
                "reason": f"{reason}: “{match_text.strip()}”",
                "severity": severity,
                "source": "rules",
            }
        )

    for rule in RULES:
        for m in rule.pattern.finditer(text):
            if not _backed_by_facts(m.group(0), verified_facts):
                add(m.group(0), rule.reason, rule.severity, _context(text, m.start(), m.end()))

    for m in NUMERIC_CLAIM.finditer(text):
        if not _backed_by_facts(m.group(0), verified_facts):
            add(
                m.group(0),
                "Price, discount or statistic not in verified facts",
                "high",
                _context(text, m.start(), m.end()),
            )
    return flags


def has_blocking_flags(flags: list[dict]) -> bool:
    return any(f.get("severity") == "high" for f in flags)
