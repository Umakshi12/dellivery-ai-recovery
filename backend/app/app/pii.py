"""PII minimisation helpers.

Customer text is kept intact only in the request-local business logic path. Before
LLM inference, checkpoints, logs, or transcript persistence, call mask_pii().
"""
from __future__ import annotations

import re

_PATTERNS = [
    # Explicitly declared customer names
    (re.compile(r"(?i)\b(?:my name is|name is|this is|i am|mera naam)\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2}\b"), "[NAME]"),
    (re.compile(r"(?:मेरा नाम|என் பெயர்)\s*[\u0900-\u097F\u0B80-\u0BFF ]{2,30}"), "[NAME]"),
    # Email addresses
    (re.compile(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b"), "[EMAIL]"),
    # Indian mobile numbers, with optional +91 / 0 prefix and separators
    (re.compile(r"(?<!\d)(?:\+?91[\s-]?)?(?:0[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)"), "[PHONE]"),
    # Aadhaar-like 12 digit identifiers
    (re.compile(r"(?<!\d)\d{4}[ -]?\d{4}[ -]?\d{4}(?!\d)"), "[GOVT_ID]"),
    # PAN
    (re.compile(r"(?i)\b[A-Z]{5}\d{4}[A-Z]\b"), "[GOVT_ID]"),
    # Payment card-like sequences
    (re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)"), "[PAYMENT_ID]"),
    # Six digit postal PINs
    (re.compile(r"(?<!\d)\d{6}(?!\d)"), "[PIN]"),
]

_ADDRESS_CUE = re.compile(
    r"(?i)\b(flat|house|plot|door|address|street|road|lane|apartment|"
    r"pincode|pin code|landmark)\b|पता|मकान|फ्लैट|पिनकोड|முகவரி|வீடு"
)


def mask_pii(value: str | None) -> str:
    """Mask common identifiers and address-bearing messages for model/log use."""
    if not value:
        return ""
    masked = str(value)
    for pattern, replacement in _PATTERNS:
        masked = pattern.sub(replacement, masked)
    if _ADDRESS_CUE.search(masked) and (re.search(r"\d", str(value)) or re.search(r"(?i)\bnear\b|\blandmark\b|पास|नज़दीक|அருகில்", str(value))):
        # Redact address-bearing content, not ordinary agent phrases such as "address updated".
        masked = "[ADDRESS_DETAILS_REDACTED]"
    return masked[:2000]


def contains_pii(value: str | None) -> bool:
    if not value:
        return False
    original = str(value)
    return mask_pii(original) != original
