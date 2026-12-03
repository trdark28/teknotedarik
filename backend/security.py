"""Security, password hashing, HMAC session tokens, RBAC, and rate limiting."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from collections import defaultdict
from dataclasses import dataclass
from typing import Iterable


ALL_PERMISSIONS: list[tuple[str, str, str, str]] = [
    ("products.view", "Ürünler", "Ürün Listesini Görüntüle", "Toptan satış ürün kataloğunu yönetici panelinde görüntüler."),
    ("products.manage", "Ürünler", "Ürün Oluştur / Düzenle / Arşivle", "Ürün ekleme, güncelleme, toplu işlem ve arşivleme yetkisi."),
    ("products.view_cost", "Ürünler", "Alış Maliyetlerini Görüntüle", "Ürün alış fiyatlarını ve birim kârlılığı görüntüler."),
    ("categories.manage", "Kategoriler", "Kategorileri Yönet", "Dinamik kategori ekleme ve düzenleme yetkisi."),
    ("inventory.view", "Stok", "Stok ve Hareketleri Görüntüle", "Depo stok seviyelerini ve stok hareket geçmişini görüntüler."),
    ("inventory.manage", "Stok", "Stok Güncelle / Düzelt", "Manuel stok artışı/azaltması, hasar ve sayım düzeltmesi yapar."),
    ("inventory.allow_negative", "Stok", "Negatif Stok İzni Ver", "İstisnai durumlarda eksi stok çıkışına izin verir."),
    ("warehouses.manage", "Depolar", "Depoları Yönet", "Depo ekleme, düzenleme ve gelecek transfer hazırlığı."),
    ("purchasing.view", "Alımlar", "Alım ve Tedarikçileri Görüntüle", "Özel tedarikçi ve ürün alım kayıtlarını görüntüler."),
    ("purchasing.manage", "Alımlar", "Ürün Alımı ve Tedarikçi Yönet", "Tedarikçi kaydı ve stok girişli alım faturası oluşturur."),
    ("orders.view", "Siparişler", "Siparişleri Görüntüle", "Müşteri siparişlerini ve durumlarını görüntüler."),
    ("orders.manage", "Siparişler", "Sipariş ve Teslimat Yönet", "Sipariş onaylama, hazırlama, yüz yüze teslimat ve iptal."),
    ("customers.view", "Dükkânlar", "Müşteri Dükkânlarını Görüntüle", "Kayıtlı bayi ve perakende dükkânları görüntüler."),
    ("customers.manage", "Dükkânlar", "Müşteri Onay / Askıya Alma / Not", "Başvuruları onaylar, reddeder, askıya alır ve özel not ekler."),
    ("accounting.view", "Muhasebe", "Muhasebe ve Kârlılığı Görüntüle", "Satış cirosu, SMM, brüt kâr ve net kâr raporlarını görüntüler."),
    ("accounting.manage", "Muhasebe", "Gider ve Ödeme Kaydet", "İşletme giderleri ve müşteri tahsilatlarını kaydeder."),
    ("reports.view", "Raporlar", "İş Raporları ve Dışa Aktarım", "Satış, stok ve finansal raporları ve dışa aktarımları kullanır."),
    ("staff.manage", "Personel", "Personel ve Rol Yetkilerini Yönet", "Çalışan hesapları ve rol izin matrisini yönetir."),
    ("cms.manage", "Web Sitesi", "Web Sitesi İçeriklerini Yönet", "Duyuru bandı, banner, hakkımızda ve iletişim bilgilerini günceller."),
    ("settings.manage", "Ayarlar", "Şirket ve Sistem Ayarlarını Yönet", "Maliyet yöntemi, yedekleme ve genel ayarları yönetir."),
    ("audit.view", "Güvenlik", "Güvenlik ve İşlem Geçmişini Görüntüle", "Denetim kayıtlarını (audit logs) inceler."),
]


ROLE_DEFINITIONS: list[dict] = [
    {
        "code": "super_admin",
        "name": "Kurucu / Süper Yönetici",
        "description": "Sistemin tüm modülleri, finansal veriler, personel ve yetkiler üzerinde tam yetkili hesap.",
        "is_system": 1,
        "is_super_admin": 1,
        "permissions": [p[0] for p in ALL_PERMISSIONS],
    },
    {
        "code": "admin",
        "name": "Yönetici",
        "description": "Günlük operasyon, katalog, stok, sipariş, müşteri ve finans yönetimi.",
        "is_system": 1,
        "is_super_admin": 0,
        "permissions": [
            "products.view", "products.manage", "products.view_cost", "categories.manage",
            "inventory.view", "inventory.manage", "warehouses.manage",
            "purchasing.view", "purchasing.manage",
            "orders.view", "orders.manage", "customers.view", "customers.manage",
            "accounting.view", "accounting.manage", "reports.view", "cms.manage", "audit.view",
        ],
    },
    {
        "code": "sales_manager",
        "name": "Satış Müdürü",
        "description": "Müşteriler ve siparişleri yönetir; özel yetki verilmedikçe ürün alış maliyetlerini göremez.",
        "is_system": 1,
        "is_super_admin": 0,
        "permissions": [
            "products.view", "inventory.view",
            "orders.view", "orders.manage",
            "customers.view", "customers.manage",
        ],
    },
    {
        "code": "inventory_manager",
        "name": "Stok Sorumlusu",
        "description": "Stok seviyelerini ve hareketlerini yönetir; finansal kâr raporlarını göremez.",
        "is_system": 1,
        "is_super_admin": 0,
        "permissions": [
            "products.view", "inventory.view", "inventory.manage",
            "warehouses.manage", "purchasing.view", "purchasing.manage",
        ],
    },
    {
        "code": "accounting_staff",
        "name": "Muhasebe Personeli",
        "description": "Muhasebe, gider, ödeme ve satış raporlarını yönetir; personel yetkilerini değiştiremez.",
        "is_system": 1,
        "is_super_admin": 0,
        "permissions": [
            "products.view", "products.view_cost",
            "orders.view", "customers.view",
            "purchasing.view",
            "accounting.view", "accounting.manage", "reports.view",
        ],
    },
    {
        "code": "order_prep_staff",
        "name": "Sipariş Hazırlama Personeli",
        "description": "Sipariş hazırlama ve yüz yüze teslimat takibi yapar; maliyet ve kârlılığı göremez.",
        "is_system": 1,
        "is_super_admin": 0,
        "permissions": [
            "products.view", "inventory.view",
            "orders.view", "orders.manage",
            "customers.view",
        ],
    },
    {
        "code": "customer",
        "name": "Bayi / Dükkân Müşterisi",
        "description": "Onaylı perakende dükkân sahibi müşteri rolü.",
        "is_system": 1,
        "is_super_admin": 0,
        "permissions": [],
    },
]


def hash_password(password: str) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a random 16-byte salt."""
    if len(password) < 8:
        raise ValueError("Şifre en az 8 karakter olmalıdır.")
    salt = secrets.token_bytes(16)
    iterations = 180_000
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify password against stored PBKDF2-HMAC-SHA256 hash in constant time."""
    try:
        algo, iter_str, salt_b64, dk_b64 = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(dk_b64)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def create_session_token(
    profile_id: str,
    role_code: str,
    is_staff: bool,
    secret: str,
    ttl_seconds: int = 60 * 60 * 24 * 7,
) -> str:
    """Generate an HMAC-SHA256 signed session token."""
    payload = {
        "sub": profile_id,
        "role": role_code,
        "staff": bool(is_staff),
        "exp": int(time.time()) + ttl_seconds,
        "jti": secrets.token_hex(8),
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(secret.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def verify_session_token(token: str, secret: str) -> dict | None:
    """Validate token signature and expiration."""
    try:
        if not token or "." not in token:
            return None
        b64, sig = token.split(".", 1)
        expected_sig = hmac.new(secret.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            return None
        padded = b64 + "=" * (-len(b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


@dataclass
class AuthContext:
    """Resolved server-side identity and permissions for the active request."""

    profile_id: str
    email: str
    first_name: str
    last_name: str
    role_id: str
    role_code: str
    role_name: str
    is_staff: bool
    is_super_admin: bool
    permissions: set[str]
    business_id: str | None = None
    business_status: str | None = None
    shop_name: str | None = None

    def has_permission(self, perm_code: str) -> bool:
        if not self.is_staff:
            return False
        if self.is_super_admin:
            return True
        return perm_code in self.permissions

    def has_any_permission(self, perm_codes: Iterable[str]) -> bool:
        return any(self.has_permission(code) for code in perm_codes)


class SlidingWindowRateLimiter:
    """Simple in-memory sliding window rate limiter for sensitive auth endpoints."""

    def __init__(self, max_requests: int = 30, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, list[float]] = defaultdict(list)

    def check(self, key: str) -> bool:
        now = time.time()
        cutoff = now - self.window_seconds
        history = [ts for ts in self._hits[key] if ts > cutoff]
        if len(history) >= self.max_requests:
            self._hits[key] = history
            return False
        history.append(now)
        self._hits[key] = history
        return True
