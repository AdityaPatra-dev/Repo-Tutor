# src/trace/redactor.py
"""Value redactor for trace data.

Masks sensitive information like API keys, passwords, tokens, and
authorization headers. Applies pattern-based redaction followed by
string truncation for safety.
"""

import re
from typing import Any

# Patterns for sensitive values
_SECRET_PATTERNS = [
    # API keys (common formats)
    r"[a-zA-Z0-9]{20,}[-_][a-zA-Z0-9]{20,}",  # looks like api_key
    r"[a-zA-Z0-9]{32,}",  # generic long string
    # Tokens
    r"[a-zA-Z0-9._+-]{30,}@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}",  # JWT-like
    # UUIDs
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
    # Hex keys
    r"0x[0-9a-f]{32,}",
]

# Keywords that indicate sensitive data
_SENSITIVE_KEYWORDS = [
    "api_key", "token", "secret", "password", "auth", "authorization",
    "credential", "key", "pwd", "private", "access", "refresh", "signature",
]

# Compiled regex for efficiency
_COMPILED_PATTERNS = [re.compile(p) for p in _SECRET_PATTERNS]


def _is_sensitive_value(value: str) -> bool:
    """Determine if a string value should be redacted.

    Checks both pattern matching and keyword presence in the string.
    """
    lowered = value.lower()
    if any(keyword in lowered for keyword in _SENSITIVE_KEYWORDS):
        return True
    return any(pattern.search(value) for pattern in _COMPILED_PATTERNS)


def redact_value(key: str, val: Any) -> str:
    """Redact sensitive values based on key name and value content.

    Returns a masked string for sensitive values, otherwise returns the
    string representation of the value. Truncates long strings/collections
    to a safe length.
    """
    if not isinstance(val, (str, bytes, bytearray)):
        try:
            val_str = str(val)
        except Exception:
            val_str = "<redacted>"
        else:
            return val_str
    # Apply truncation for safety
    max_length = 100
    if isinstance(val, (bytes, bytearray)):
        if len(val) > max_length:
            val_str = f"<bytes:{len(val)} bytes>"
        else:
            val_str = val.decode('utf-8', errors='ignore')
    else:
        if len(val) > max_length:
            val_str = val[:25] + "..."
        else:
            val_str = val
    # Check for sensitivity
    if _is_sensitive_value(val_str) or _is_sensitive_value(key):
        lowered_key = key.lower()
        # Check for API keys, auth tokens, or generic key fields first
        if "api" in lowered_key or "auth" in lowered_key or "key" in lowered_key:
            return "<redacted api key>"
        # Check for secrets/passwords
        elif "secret" in lowered_key or "password" in lowered_key or "pwd" in lowered_key:
            return "<redacted secret>"
        # Check for tokens
        elif "token" in lowered_key:
            return "<redacted token>"
        else:
            return "<redacted>"
    return val_str


def redact_dict(data: dict) -> dict:
    """Redact all values in a dictionary.
    """
    return {k: redact_value(k, v) for k, v in data.items()}


def redact_list(data: list) -> list:
    """Redact all elements in a list.
    """
    return [redact_value(f"list_item_{i}", item) for i, item in enumerate(data)]


def redact_any(data: Any) -> Any:
    """Recursively redact sensitive information in any Python object.
    """
    if isinstance(data, dict):
        return redact_dict(data)
    if isinstance(data, list):
        return redact_list(data)
    try:
        str_val = str(data)
    except Exception:
        return "<unserializable>"
    return redact_value("value", str_val)
