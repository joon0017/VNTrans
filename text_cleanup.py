"""Explicit display-only cleanup; never writes back into game data."""
import re


UNOFFICIAL_LABEL_PATTERN = (
    r"[\u200b\ufeff]*[【（(\[][\s\u200b]*非公式翻訳[\s\u200b]*/"
    r"[\s\u200b]*Unofficial[\s\u200b]+Translation[\s\u200b]*[】）)\]]"
    r"[\u200b\ufeff]*"
)
_LABEL = re.compile(UNOFFICIAL_LABEL_PATTERN, re.IGNORECASE)


def remove_unofficial_label(text: str) -> str:
    lines = []
    for line in text.splitlines(keepends=True):
        cleaned = _LABEL.sub("", line)
        if cleaned != line and not cleaned.strip():
            continue
        lines.append(cleaned)
    return "".join(lines)
