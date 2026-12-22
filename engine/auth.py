"""Extension pairing token helpers."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

DATA = Path(os.getenv("FIELDNOTE_DATA") or Path(__file__).resolve().parent.parent / "data")
TOKEN_FILE = DATA / "extension-token"


def get_extension_token() -> str:
    env = (os.getenv("FIELDNOTE_EXTENSION_TOKEN") or "").strip()
    if env:
        return env
    DATA.mkdir(parents=True, exist_ok=True)
    if TOKEN_FILE.is_file():
        value = TOKEN_FILE.read_text(encoding="utf-8").strip()
        if value:
            return value
    value = secrets.token_urlsafe(24)
    TOKEN_FILE.write_text(value, encoding="utf-8")
    return value


def check_extension_token(header: str | None) -> bool:
    if not header:
        return False
    expected = get_extension_token()
    if header.startswith("Bearer "):
        provided = header[7:].strip()
    else:
        provided = header.strip()
    return bool(provided) and secrets.compare_digest(provided, expected)
