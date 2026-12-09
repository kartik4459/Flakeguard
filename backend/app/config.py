"""Local configuration. Only the supported launchers read the repository .env."""
import os
import re
from pathlib import Path

from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parents[2]
OPTIONS = {"FLAKEGUARD_DATA_DIR", "FLAKEGUARD_FERNET_KEY", "FLAKEGUARD_FRONTEND_ORIGINS",
           "FLAKEGUARD_OPENAI_API_KEY", "FLAKEGUARD_OPENAI_MODEL", "FLAKEGUARD_AI_PROVIDER",
           "FLAKEGUARD_GEMINI_API_KEY", "FLAKEGUARD_GEMINI_MODEL"}
LOCAL_AUTHORITY = re.compile(r"(?:localhost|127\.0\.0\.1|\[::1\])(?::([0-9]{1,5}))?", re.I)
DEFAULT_ORIGINS = "http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:4173,http://localhost:4173"


def load_settings(path=None):
    path = path or ROOT / ".env"
    if path.is_file():
        for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            name, separator, value = line.partition("=")
            name = name.strip()
            if not separator or name not in OPTIONS:
                raise ValueError(f"Unsupported .env entry on line {number}.")
            if value.strip():
                os.environ.setdefault(name, value.strip())
    key = os.environ.get("FLAKEGUARD_FERNET_KEY")
    if key:
        try:
            Fernet(key.encode())
        except (TypeError, ValueError):
            raise ValueError("Invalid FLAKEGUARD_FERNET_KEY. Restore the persistent key.") from None
    frontend_origins()


def local_authority(value):
    match = LOCAL_AUTHORITY.fullmatch(value)
    return bool(match and (match[1] is None or 1 <= int(match[1]) <= 65535))


def frontend_origins():
    origins = [item.strip() for item in (os.environ.get("FLAKEGUARD_FRONTEND_ORIGINS") or DEFAULT_ORIGINS).split(",")]
    if any(not origin.startswith(("http://", "https://")) or not local_authority(origin.split("://", 1)[1])
           for origin in origins):
        raise ValueError("FLAKEGUARD_FRONTEND_ORIGINS requires exact loopback HTTP(S) origins.")
    return origins
