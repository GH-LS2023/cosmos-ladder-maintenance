"""Deterministic redaction for incident evidence.

The redactor is intentionally conservative: a value that looks like a
credential, proxy URL, bearer token, or sensitive field is replaced before an
artifact can be copied to an alert or sent to Codex.
"""

import hashlib
import json
import re
from typing import Any, Mapping


REDACTED = "[REDACTED]"
REDACTED_URL = "[REDACTED_URL]"

_SENSITIVE_KEY_RE = re.compile(
    r"(?i)(?:password|passwd|token|secret|private[_-]?key|uuid|credential|cookie|authorization)"
)
_URL_RE = re.compile(
    r"(?i)(?:ss|ssr|vmess|vless|trojan|socks5?|https?)://[^\s<>'\"]+"
)
_BEARER_RE = re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._~+/=-]+")
_ASSIGNMENT_RE = re.compile(
    r"(?i)\b(password|passwd|token|secret|uuid|private[_ -]?key|authorization)\b"
    r"(\s*[:=]\s*)[^\s,;]+"
)


def redact_text(value: str) -> str:
    """Redact URLs and credential-like values from free-form text."""

    text = _URL_RE.sub(REDACTED_URL, value)
    text = _BEARER_RE.sub(r"\1" + REDACTED, text)
    return _ASSIGNMENT_RE.sub(lambda match: match.group(1) + match.group(2) + REDACTED, text)


def redact_data(value: Any) -> Any:
    """Return a JSON-compatible copy with sensitive fields and strings redacted."""

    if isinstance(value, Mapping):
        redacted = {}
        for key, item in value.items():
            key_text = str(key)
            redacted[key_text] = (
                REDACTED if _SENSITIVE_KEY_RE.search(key_text) else redact_data(item)
            )
        return redacted
    if isinstance(value, (list, tuple)):
        return [redact_data(item) for item in value]
    if isinstance(value, str):
        return redact_text(value)
    return value


def redact_json(value: Any) -> str:
    """Serialize a redacted object deterministically for evidence storage."""

    return json.dumps(
        redact_data(value),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def sha256_text(value: str) -> str:
    """Hash the already-redacted representation, never the raw secret payload."""

    return hashlib.sha256(value.encode("utf-8")).hexdigest()
