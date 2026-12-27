import re
import phonenumbers
from phonenumbers import PhoneNumberFormat

def normalize_indian_phone(value: str) -> str:
    """Normalize customer-supplied number; this does not prove ownership."""
    parsed = phonenumbers.parse(value, "IN")
    if not phonenumbers.is_valid_number(parsed) or phonenumbers.region_code_for_number(parsed) != "IN":
        raise ValueError("Enter a valid Indian mobile number")
    return phonenumbers.format_number(parsed, PhoneNumberFormat.E164)

def validate_indian_pincode_format(value: str) -> str:
    """Syntax only. Postal existence and carrier serviceability are separate checks."""
    digits = re.sub(r"\D", "", value or "")
    if not re.fullmatch(r"[1-9][0-9]{5}", digits):
        raise ValueError("PIN code must contain six valid digits")
    return digits

def validate_customer_name(value: str) -> str:
    normalized = " ".join((value or "").split())
    if not 2 <= len(normalized) <= 120 or any(ch.isdigit() for ch in normalized):
        raise ValueError("Enter a valid customer name")
    return normalized
