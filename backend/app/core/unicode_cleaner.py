"""
SansTrace – Production-grade structural Unicode sanitizer.
Removes invisible / tracking / format characters while preserving
human-readable text and legitimate multilingual / emoji sequences.
"""

from __future__ import annotations

import re
import unicodedata
from typing import List, Tuple, Dict, Any, Set


# ---------------------------------------------------------------------------
# Character sets
# ---------------------------------------------------------------------------

# Always remove (high confidence tracking / invisible)
ALWAYS_REMOVE: Set[str] = {
    "\u200B",  # ZERO WIDTH SPACE
    "\u200C",  # ZERO WIDTH NON-JOINER
    "\u200E",  # LEFT-TO-RIGHT MARK
    "\u200F",  # RIGHT-TO-LEFT MARK
    "\u202A",  # LEFT-TO-RIGHT EMBEDDING
    "\u202B",  # RIGHT-TO-LEFT EMBEDDING
    "\u202C",  # POP DIRECTIONAL FORMATTING
    "\u202D",  # LEFT-TO-RIGHT OVERRIDE
    "\u202E",  # RIGHT-TO-LEFT OVERRIDE
    "\u2060",  # WORD JOINER
    "\u2061",  # FUNCTION APPLICATION
    "\u2062",  # INVISIBLE TIMES
    "\u2063",  # INVISIBLE SEPARATOR
    "\u2064",  # INVISIBLE PLUS
    "\u2066",  # LEFT-TO-RIGHT ISOLATE
    "\u2067",  # RIGHT-TO-LEFT ISOLATE
    "\u2068",  # FIRST STRONG ISOLATE
    "\u2069",  # POP DIRECTIONAL ISOLATE
    "\uFEFF",  # BOM / ZERO WIDTH NO-BREAK SPACE
    "\u00AD",  # SOFT HYPHEN
    "\u180E",  # MONGOLIAN VOWEL SEPARATOR
    "\u2028",  # LINE SEPARATOR
    "\u2029",  # PARAGRAPH SEPARATOR
}

# Unusual spaces → normal space
SPACE_MAP: Dict[str, str] = {
    "\u00A0": " ",   # NO-BREAK SPACE
    "\u2000": " ",   # EN QUAD
    "\u2001": " ",   # EM QUAD
    "\u2002": " ",   # EN SPACE
    "\u2003": " ",   # EM SPACE
    "\u2004": " ",   # THREE-PER-EM SPACE
    "\u2005": " ",   # FOUR-PER-EM SPACE
    "\u2006": " ",   # SIX-PER-EM SPACE
    "\u2007": " ",   # FIGURE SPACE
    "\u2008": " ",   # PUNCTUATION SPACE
    "\u2009": " ",   # THIN SPACE
    "\u200A": " ",   # HAIR SPACE
    "\u202F": " ",   # NARROW NO-BREAK SPACE
    "\u205F": " ",   # MEDIUM MATHEMATICAL SPACE
    "\u3000": " ",   # IDEOGRAPHIC SPACE
}

# ZWJ kept only inside likely emoji sequences
ZWJ = "\u200D"


def _is_emoji_or_symbol(char: str) -> bool:
    if not char:
        return False
    cat = unicodedata.category(char)
    # So = Other Symbol (covers most emoji), Sk = Modifier Symbol
    return cat in ("So", "Sk") or ord(char) >= 0x1F000


def is_invisible_or_format(char: str) -> bool:
    if char in ALWAYS_REMOVE or char in SPACE_MAP:
        return True
    cat = unicodedata.category(char)
    return cat in ("Cf", "Cc", "Cs")


def find_invisible_characters(text: str) -> List[Dict[str, Any]]:
    """Diagnostic report – does not modify text."""
    findings = []
    for i, char in enumerate(text):
        if is_invisible_or_format(char) or char == ZWJ:
            findings.append({
                "position": i,
                "char": char,
                "codepoint": f"U+{ord(char):04X}",
                "name": unicodedata.name(char, "UNKNOWN"),
                "category": unicodedata.category(char),
            })
    return findings


def clean_unicode(
    text: str,
    *,
    keep_emoji_zwj: bool = True,
    normalize_form: str = "NFC",
    collapse_whitespace: bool = True,
    replace_unusual_spaces: bool = True,
) -> Tuple[str, Dict[str, Any]]:
    """
    Production cleaner.
    Returns (cleaned_text, detailed_report).
    """
    original_len = len(text)
    removed: List[Dict[str, str]] = []
    result: List[str] = []

    i = 0
    n = len(text)
    while i < n:
        char = text[i]

        # Preserve ZWJ only between emoji/symbol characters
        if keep_emoji_zwj and char == ZWJ:
            prev_ok = i > 0 and _is_emoji_or_symbol(text[i - 1])
            next_ok = i + 1 < n and _is_emoji_or_symbol(text[i + 1])
            if prev_ok and next_ok:
                result.append(char)
                i += 1
                continue
            # otherwise treat as removable
            removed.append({
                "position": str(i),
                "codepoint": "U+200D",
                "name": "ZERO WIDTH JOINER",
            })
            i += 1
            continue

        if char in ALWAYS_REMOVE:
            removed.append({
                "position": str(i),
                "codepoint": f"U+{ord(char):04X}",
                "name": unicodedata.name(char, "UNKNOWN"),
            })
            i += 1
            continue

        if replace_unusual_spaces and char in SPACE_MAP:
            result.append(SPACE_MAP[char])
            removed.append({
                "position": str(i),
                "codepoint": f"U+{ord(char):04X}",
                "name": unicodedata.name(char, "UNKNOWN") + " → space",
            })
            i += 1
            continue

        # Strip other Cf/Cc that slipped through
        cat = unicodedata.category(char)
        if cat in ("Cf", "Cc"):
            removed.append({
                "position": str(i),
                "codepoint": f"U+{ord(char):04X}",
                "name": unicodedata.name(char, "UNKNOWN"),
            })
            i += 1
            continue

        result.append(char)
        i += 1

    cleaned = "".join(result)

    if normalize_form:
        cleaned = unicodedata.normalize(normalize_form, cleaned)

    if collapse_whitespace:
        cleaned = re.sub(r"[ \t]+", " ", cleaned)
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
        cleaned = cleaned.strip()

    report = {
        "original_length": original_len,
        "cleaned_length": len(cleaned),
        "removed_count": len(removed),
        "removed_samples": removed[:30],
        "normalization": normalize_form,
        "kept_emoji_zwj": keep_emoji_zwj,
    }
    return cleaned, report
