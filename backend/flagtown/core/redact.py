"""Secret masking for logs and CLI output (A5): show `ser.ab…f9`, never a whole key."""

from __future__ import annotations

import re

# Longest prefixes first, so `sk-proj-…` keeps its full prefix when masked.
_KNOWN_PREFIXES = (
    "sk-or-v1-",
    "sk-proj-",
    "ser.",
    "sk-",
    "gsk_",
    "ghp_",
    "gho_",
    "ghu_",
    "ghs_",
    "ghr_",
)

SECRET_PATTERN = re.compile(
    r"\bser\.[A-Za-z0-9]{8,}"
    r"|\bsk-[A-Za-z0-9_\-]{16,}"
    r"|\bgsk_[A-Za-z0-9]{16,}"
    r"|\bgh[pousr]_[A-Za-z0-9]{20,}"
    r"|(?<=Api-Key )[A-Za-z0-9._\-]{16,}"
    r"|(?<=Token )[A-Za-z0-9]{24,}"
    r"|(?<=Bearer )[A-Za-z0-9._\-]{24,}"
)


def mask(value: str) -> str:
    """`ser.abcdefgh…xyz9` → `ser.ab…z9`. Short values are fully hidden."""
    for prefix in _KNOWN_PREFIXES:
        if value.startswith(prefix) and len(value) > len(prefix) + 4:
            body = value[len(prefix) :]
            return f"{prefix}{body[:2]}…{body[-2:]}"
    if len(value) <= 8:
        return "•" * len(value)
    return f"{value[:2]}…{value[-2:]}"


def mask_secrets(text: str) -> str:
    """Mask every key-shaped substring in free text (log lines, error messages, CLI output)."""
    return SECRET_PATTERN.sub(lambda match: mask(match.group(0)), text)
