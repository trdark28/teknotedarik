"""Configuration, Turkish locale helpers, and Decimal-safe financial utilities."""

from __future__ import annotations

import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

try:
    ISTANBUL_TZ = ZoneInfo("Europe/Istanbul")
except ZoneInfoNotFoundError:
    ISTANBUL_TZ = timezone(timedelta(hours=3), name="Europe/Istanbul")
QUANT_2 = Decimal("0.01")


def load_env_file(root_dir: Path) -> None:
    """Load key=value pairs from .env if present without overwriting existing env vars."""
    for filename in (".env", ".env.local"):
        env_path = root_dir / filename
        if not env_path.exists():
            continue
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val


class AppConfig:
    """Central runtime configuration loaded from environment variables."""

    def __init__(self, root_dir: Path | None = None) -> None:
        self.root_dir = root_dir or Path(__file__).resolve().parent.parent
        load_env_file(self.root_dir)
        self.data_dir = self.root_dir / "data"
        self.uploads_dir = self.data_dir / "uploads"
        self.backups_dir = self.data_dir / "backups"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        self.backups_dir.mkdir(parents=True, exist_ok=True)

        db_env = os.environ.get("TEKNOTEDARIK_DB_PATH", "")
        if db_env:
            p = Path(db_env)
            self.db_path = p if p.is_absolute() else (self.root_dir / p)
        else:
            self.db_path = self.data_dir / "teknotedarik.db"

        self.host = os.environ.get("TEKNOTEDARIK_HOST", "127.0.0.1")
        self.port = int(os.environ.get("TEKNOTEDARIK_PORT", "8090"))
        self.session_secret = self._resolve_secret("SESSION_SECRET", self.data_dir / ".session_secret")
        self.admin_setup_token = self._resolve_secret(
            "ADMIN_SETUP_TOKEN", self.data_dir / ".admin_setup_token", length=24
        )

    @staticmethod
    def _resolve_secret(env_name: str, file_path: Path, length: int = 32) -> str:
        env_val = os.environ.get(env_name, "").strip()
        if env_val and not env_val.startswith("degistir-"):
            return env_val
        if file_path.exists():
            stored = file_path.read_text(encoding="utf-8").strip()
            if stored:
                return stored
        generated = secrets.token_urlsafe(length)
        file_path.write_text(generated, encoding="utf-8")
        return generated


def new_uuid() -> str:
    return str(uuid.uuid4())


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def now_iso() -> str:
    return datetime.now(ISTANBUL_TZ).isoformat(timespec="seconds")


def today_istanbul_str() -> str:
    return datetime.now(ISTANBUL_TZ).strftime("%Y-%m-%d")


def current_year_istanbul() -> str:
    return datetime.now(ISTANBUL_TZ).strftime("%Y")


def to_decimal(value: object, default: str = "0.00") -> Decimal:
    """Convert any numeric or string input cleanly to a 2-decimal Decimal."""
    if value is None or value == "":
        return Decimal(default).quantize(QUANT_2, rounding=ROUND_HALF_UP)
    if isinstance(value, Decimal):
        return value.quantize(QUANT_2, rounding=ROUND_HALF_UP)
    try:
        cleaned = str(value).strip().replace(",", ".") if isinstance(value, str) and "." not in str(value) else str(value).strip()
        return Decimal(cleaned).quantize(QUANT_2, rounding=ROUND_HALF_UP)
    except Exception as exc:
        raise ValueError(f"Geçersiz parasal değer: {value}") from exc


def money_str(value: object) -> str:
    """Serialize Decimal as fixed 2-decimal string for SQLite NUMERIC storage."""
    return f"{to_decimal(value):.2f}"


def money_float(value: object) -> float:
    """Return rounded numeric float solely for JSON chart payloads when required."""
    return float(to_decimal(value))


def format_try(value: object) -> str:
    """Format amount in Turkish locale format e.g. 12.345,67 ₺."""
    d = to_decimal(value)
    sign = "-" if d < 0 else ""
    d_abs = abs(d)
    whole, frac = f"{d_abs:.2f}".split(".")
    parts = []
    while whole:
        parts.append(whole[-3:])
        whole = whole[:-3]
    whole_tr = ".".join(reversed(parts)) if parts else "0"
    return f"{sign}{whole_tr},{frac} ₺"


def compute_profit_margin_pct(selling_price: Decimal, purchase_cost: Decimal) -> Decimal:
    """Return gross profit margin percentage relative to selling price."""
    if selling_price <= Decimal("0.00"):
        return Decimal("0.00")
    margin = ((selling_price - purchase_cost) / selling_price) * Decimal("100")
    return margin.quantize(QUANT_2, rounding=ROUND_HALF_UP)


def slugify_tr(text: str) -> str:
    """Create URL-safe slug handling Turkish characters cleanly."""
    tr_map = str.maketrans({
        "ç": "c", "Ç": "c",
        "ğ": "g", "Ğ": "g",
        "ı": "i", "İ": "i",
        "ö": "o", "Ö": "o",
        "ş": "s", "Ş": "s",
        "ü": "u", "Ü": "u",
    })
    cleaned = text.translate(tr_map).lower()
    out = []
    prev_dash = False
    for ch in cleaned:
        if ch.isalnum():
            out.append(ch)
            prev_dash = False
        elif not prev_dash:
            out.append("-")
            prev_dash = True
    return "".join(out).strip("-") or "oge"
