"""SQLite relational database schema (27 tables), ACID transaction context, and initial reference seed."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .config import AppConfig, money_str, new_uuid, now_iso, slugify_tr
from .security import ALL_PERMISSIONS, ROLE_DEFINITIONS, hash_password


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

-- 1. roles
CREATE TABLE IF NOT EXISTS roles (
  id TEXT PRIMARY KEY,
  code TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  description TEXT DEFAULT '',
  is_system INTEGER NOT NULL DEFAULT 0,
  is_super_admin INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

-- 2. permissions
CREATE TABLE IF NOT EXISTS permissions (
  id TEXT PRIMARY KEY,
  code TEXT NOT NULL UNIQUE,
  module TEXT NOT NULL,
  name TEXT NOT NULL,
  description TEXT DEFAULT '',
  created_at TEXT NOT NULL
);

-- 3. role_permissions
CREATE TABLE IF NOT EXISTS role_permissions (
  id TEXT PRIMARY KEY,
  role_id TEXT NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
  permission_id TEXT NOT NULL REFERENCES permissions(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL,
  UNIQUE(role_id, permission_id)
);

-- 4. profiles
CREATE TABLE IF NOT EXISTS profiles (
  id TEXT PRIMARY KEY,
  role_id TEXT NOT NULL REFERENCES roles(id),
  first_name TEXT NOT NULL,
  last_name TEXT NOT NULL,
  email TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  phone TEXT NOT NULL DEFAULT '',
  is_staff INTEGER NOT NULL DEFAULT 0,
  is_active INTEGER NOT NULL DEFAULT 1,
  notification_preferences TEXT NOT NULL DEFAULT '{"in_app":true,"push":false,"email":false}',
  password_reset_token TEXT DEFAULT '',
  password_reset_expires TEXT DEFAULT '',
  last_login_at TEXT DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

-- 5. businesses
CREATE TABLE IF NOT EXISTS businesses (
  id TEXT PRIMARY KEY,
  owner_profile_id TEXT NOT NULL UNIQUE REFERENCES profiles(id) ON DELETE RESTRICT,
  shop_name TEXT NOT NULL,
  shop_address TEXT NOT NULL,
  city TEXT NOT NULL,
  district TEXT NOT NULL,
  tax_office TEXT DEFAULT '',
  tax_number TEXT DEFAULT '',
  business_description TEXT DEFAULT '',
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected', 'suspended')),
  rejection_reason TEXT DEFAULT '',
  delivery_preferences TEXT DEFAULT '',
  customer_group TEXT DEFAULT 'standard',
  loyalty_level TEXT DEFAULT 'bronze',
  credit_limit TEXT NOT NULL DEFAULT '0.00',
  payment_terms_days INTEGER NOT NULL DEFAULT 0,
  approved_by TEXT REFERENCES profiles(id),
  approved_at TEXT DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

-- 6. customer_notes
CREATE TABLE IF NOT EXISTS customer_notes (
  id TEXT PRIMARY KEY,
  business_id TEXT NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
  author_profile_id TEXT NOT NULL REFERENCES profiles(id),
  note TEXT NOT NULL,
  is_pinned INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

-- 7. categories
CREATE TABLE IF NOT EXISTS categories (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  slug TEXT NOT NULL UNIQUE,
  description TEXT DEFAULT '',
  icon TEXT DEFAULT 'box',
  parent_id TEXT REFERENCES categories(id) ON DELETE SET NULL,
  sort_order INTEGER NOT NULL DEFAULT 0,
  is_active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

-- 8. products
CREATE TABLE IF NOT EXISTS products (
  id TEXT PRIMARY KEY,
  category_id TEXT NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
  name TEXT NOT NULL,
  slug TEXT NOT NULL UNIQUE,
  sku TEXT NOT NULL UNIQUE,
  barcode TEXT DEFAULT '',
  brand TEXT NOT NULL DEFAULT '',
  description TEXT DEFAULT '',
  main_image_url TEXT DEFAULT '',
  purchase_cost TEXT NOT NULL DEFAULT '0.00',
  wholesale_price TEXT NOT NULL DEFAULT '0.00',
  currency TEXT NOT NULL DEFAULT 'TRY',
  min_order_qty INTEGER NOT NULL DEFAULT 1 CHECK (min_order_qty >= 1),
  max_order_qty INTEGER NOT NULL DEFAULT 1000 CHECK (max_order_qty >= min_order_qty),
  low_stock_threshold INTEGER NOT NULL DEFAULT 10 CHECK (low_stock_threshold >= 0),
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'draft', 'archived')),
  is_featured INTEGER NOT NULL DEFAULT 0,
  allow_negative_stock INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

-- 9. product_variants
CREATE TABLE IF NOT EXISTS product_variants (
  id TEXT PRIMARY KEY,
  product_id TEXT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
  sku_suffix TEXT NOT NULL DEFAULT '',
  barcode TEXT DEFAULT '',
  color TEXT DEFAULT '',
  size TEXT DEFAULT '',
  model TEXT DEFAULT '',
  connector_type TEXT DEFAULT '',
  capacity TEXT DEFAULT '',
  extra_attributes TEXT NOT NULL DEFAULT '{}',
  price_override TEXT,
  cost_override TEXT,
  stock_allocation INTEGER NOT NULL DEFAULT 0,
  is_active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

-- 10. product_images
CREATE TABLE IF NOT EXISTS product_images (
  id TEXT PRIMARY KEY,
  product_id TEXT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
  image_url TEXT NOT NULL,
  alt_text TEXT DEFAULT '',
  sort_order INTEGER NOT NULL DEFAULT 0,
  is_primary INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);

-- 11. warehouses
CREATE TABLE IF NOT EXISTS warehouses (
  id TEXT PRIMARY KEY,
  code TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  city TEXT NOT NULL DEFAULT 'İstanbul',
  address TEXT DEFAULT '',
  branch_name TEXT DEFAULT 'Merkez',
  is_default INTEGER NOT NULL DEFAULT 0,
  is_active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

-- 12. inventory
CREATE TABLE IF NOT EXISTS inventory (
  id TEXT PRIMARY KEY,
  product_id TEXT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
  warehouse_id TEXT NOT NULL REFERENCES warehouses(id) ON DELETE RESTRICT,
  current_stock INTEGER NOT NULL DEFAULT 0,
  incoming_stock INTEGER NOT NULL DEFAULT 0,
  outgoing_stock INTEGER NOT NULL DEFAULT 0,
  reserved_stock INTEGER NOT NULL DEFAULT 0 CHECK (reserved_stock >= 0),
  damaged_stock INTEGER NOT NULL DEFAULT 0 CHECK (damaged_stock >= 0),
  returned_stock INTEGER NOT NULL DEFAULT 0 CHECK (returned_stock >= 0),
  weighted_avg_cost TEXT NOT NULL DEFAULT '0.00',
  updated_at TEXT NOT NULL,
  UNIQUE(product_id, warehouse_id)
);

-- 13. stock_movements
CREATE TABLE IF NOT EXISTS stock_movements (
  id TEXT PRIMARY KEY,
  product_id TEXT NOT NULL REFERENCES products(id) ON DELETE RESTRICT,
  warehouse_id TEXT NOT NULL REFERENCES warehouses(id) ON DELETE RESTRICT,
  movement_type TEXT NOT NULL CHECK (movement_type IN (
    'purchase_received',
    'customer_order',
    'order_cancellation',
    'customer_return',
    'manual_increase',
    'manual_decrease',
    'damaged_stock',
    'inventory_correction'
  )),
  quantity INTEGER NOT NULL,
  unit_cost TEXT NOT NULL DEFAULT '0.00',
  stock_before INTEGER NOT NULL,
  stock_after INTEGER NOT NULL,
  reference_type TEXT DEFAULT '',
  reference_id TEXT DEFAULT '',
  admin_profile_id TEXT REFERENCES profiles(id),
  explanation TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL
);

-- 14. private_suppliers
CREATE TABLE IF NOT EXISTS private_suppliers (
  id TEXT PRIMARY KEY,
  supplier_name TEXT NOT NULL,
  contact_person TEXT DEFAULT '',
  phone TEXT DEFAULT '',
  email TEXT DEFAULT '',
  address TEXT DEFAULT '',
  tax_number TEXT DEFAULT '',
  notes TEXT DEFAULT '',
  is_active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

-- 15. inventory_purchases
CREATE TABLE IF NOT EXISTS inventory_purchases (
  id TEXT PRIMARY KEY,
  supplier_id TEXT NOT NULL REFERENCES private_suppliers(id) ON DELETE RESTRICT,
  warehouse_id TEXT NOT NULL REFERENCES warehouses(id) ON DELETE RESTRICT,
  purchase_number TEXT NOT NULL UNIQUE,
  invoice_reference TEXT DEFAULT '',
  purchase_date TEXT NOT NULL,
  total_cost TEXT NOT NULL DEFAULT '0.00',
  currency TEXT NOT NULL DEFAULT 'TRY',
  payment_status TEXT NOT NULL DEFAULT 'unpaid' CHECK (payment_status IN ('unpaid', 'partial', 'paid')),
  paid_amount TEXT NOT NULL DEFAULT '0.00',
  notes TEXT DEFAULT '',
  created_by TEXT NOT NULL REFERENCES profiles(id),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

-- 16. purchase_items
CREATE TABLE IF NOT EXISTS purchase_items (
  id TEXT PRIMARY KEY,
  purchase_id TEXT NOT NULL REFERENCES inventory_purchases(id) ON DELETE CASCADE,
  product_id TEXT NOT NULL REFERENCES products(id) ON DELETE RESTRICT,
  quantity INTEGER NOT NULL CHECK (quantity > 0),
  remaining_fifo_qty INTEGER NOT NULL DEFAULT 0 CHECK (remaining_fifo_qty >= 0),
  unit_purchase_cost TEXT NOT NULL,
  line_total_cost TEXT NOT NULL,
  created_at TEXT NOT NULL
);

-- 17. orders
CREATE TABLE IF NOT EXISTS orders (
  id TEXT PRIMARY KEY,
  order_number TEXT NOT NULL UNIQUE,
  business_id TEXT NOT NULL REFERENCES businesses(id) ON DELETE RESTRICT,
  warehouse_id TEXT NOT NULL REFERENCES warehouses(id) ON DELETE RESTRICT,
  status TEXT NOT NULL DEFAULT 'new' CHECK (status IN (
    'new',
    'confirmed',
    'preparing',
    'ready_for_pickup',
    'meeting_scheduled',
    'delivered',
    'cancelled',
    'return_requested',
    'returned'
  )),
  currency TEXT NOT NULL DEFAULT 'TRY',
  subtotal TEXT NOT NULL DEFAULT '0.00',
  discount_total TEXT NOT NULL DEFAULT '0.00',
  total_amount TEXT NOT NULL DEFAULT '0.00',
  total_cost_snapshot TEXT NOT NULL DEFAULT '0.00',
  gross_profit_snapshot TEXT NOT NULL DEFAULT '0.00',
  paid_amount TEXT NOT NULL DEFAULT '0.00',
  customer_note TEXT DEFAULT '',
  internal_admin_note TEXT DEFAULT '',
  stock_reserved INTEGER NOT NULL DEFAULT 0,
  stock_deducted INTEGER NOT NULL DEFAULT 0,
  accounting_posted INTEGER NOT NULL DEFAULT 0,
  delivered_at TEXT DEFAULT '',
  cancelled_at TEXT DEFAULT '',
  returned_at TEXT DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

-- 18. order_items
CREATE TABLE IF NOT EXISTS order_items (
  id TEXT PRIMARY KEY,
  order_id TEXT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
  product_id TEXT NOT NULL REFERENCES products(id) ON DELETE RESTRICT,
  variant_id TEXT REFERENCES product_variants(id) ON DELETE SET NULL,
  product_name_snapshot TEXT NOT NULL,
  sku_snapshot TEXT NOT NULL,
  variant_label_snapshot TEXT DEFAULT '',
  quantity INTEGER NOT NULL CHECK (quantity > 0),
  unit_price_snapshot TEXT NOT NULL,
  unit_cost_snapshot TEXT NOT NULL DEFAULT '0.00',
  line_total TEXT NOT NULL,
  line_cost_snapshot TEXT NOT NULL DEFAULT '0.00',
  line_gross_profit_snapshot TEXT NOT NULL DEFAULT '0.00',
  created_at TEXT NOT NULL
);

-- 19. deliveries
CREATE TABLE IF NOT EXISTS deliveries (
  id TEXT PRIMARY KEY,
  order_id TEXT NOT NULL UNIQUE REFERENCES orders(id) ON DELETE CASCADE,
  delivery_method TEXT NOT NULL DEFAULT 'in_person_pickup' CHECK (delivery_method IN ('in_person_pickup', 'hand_delivery')),
  pickup_location TEXT NOT NULL DEFAULT 'TeknoTedarik Merkez Depo',
  meeting_date TEXT DEFAULT '',
  meeting_time TEXT DEFAULT '',
  delivery_instructions TEXT DEFAULT '',
  assigned_employee_id TEXT REFERENCES profiles(id),
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'scheduled', 'ready', 'delivered', 'cancelled')),
  confirmed_by TEXT REFERENCES profiles(id),
  confirmed_at TEXT DEFAULT '',
  delivery_notes TEXT DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

-- 20. customer_payments
CREATE TABLE IF NOT EXISTS customer_payments (
  id TEXT PRIMARY KEY,
  business_id TEXT NOT NULL REFERENCES businesses(id) ON DELETE RESTRICT,
  order_id TEXT REFERENCES orders(id) ON DELETE RESTRICT,
  amount TEXT NOT NULL,
  payment_date TEXT NOT NULL,
  payment_method TEXT NOT NULL CHECK (payment_method IN ('cash', 'bank_transfer', 'other')),
  reference_no TEXT DEFAULT '',
  notes TEXT DEFAULT '',
  recorded_by TEXT NOT NULL REFERENCES profiles(id),
  created_at TEXT NOT NULL
);

-- 21. expense_categories
CREATE TABLE IF NOT EXISTS expense_categories (
  id TEXT PRIMARY KEY,
  code TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  description TEXT DEFAULT '',
  is_active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL
);

-- 22. expenses
CREATE TABLE IF NOT EXISTS expenses (
  id TEXT PRIMARY KEY,
  expense_category_id TEXT NOT NULL REFERENCES expense_categories(id) ON DELETE RESTRICT,
  title TEXT NOT NULL,
  amount TEXT NOT NULL,
  expense_date TEXT NOT NULL,
  description TEXT DEFAULT '',
  receipt_url TEXT DEFAULT '',
  created_by TEXT NOT NULL REFERENCES profiles(id),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

-- 23. accounting_transactions
CREATE TABLE IF NOT EXISTS accounting_transactions (
  id TEXT PRIMARY KEY,
  transaction_type TEXT NOT NULL CHECK (transaction_type IN (
    'sale_revenue',
    'sale_cogs',
    'sale_return_reversal',
    'cogs_return_reversal',
    'customer_payment',
    'operating_expense',
    'inventory_purchase'
  )),
  direction TEXT NOT NULL CHECK (direction IN ('credit', 'debit')),
  amount TEXT NOT NULL,
  currency TEXT NOT NULL DEFAULT 'TRY',
  transaction_date TEXT NOT NULL,
  reference_type TEXT NOT NULL,
  reference_id TEXT NOT NULL,
  business_id TEXT REFERENCES businesses(id),
  description TEXT NOT NULL,
  created_by TEXT REFERENCES profiles(id),
  created_at TEXT NOT NULL,
  UNIQUE(reference_type, reference_id, transaction_type)
);

-- 24. notifications
CREATE TABLE IF NOT EXISTS notifications (
  id TEXT PRIMARY KEY,
  recipient_profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  audience TEXT NOT NULL DEFAULT 'customer' CHECK (audience IN ('admin', 'customer')),
  event_type TEXT NOT NULL,
  title TEXT NOT NULL,
  message TEXT NOT NULL,
  link_url TEXT DEFAULT '',
  is_read INTEGER NOT NULL DEFAULT 0,
  read_at TEXT DEFAULT '',
  created_at TEXT NOT NULL
);

-- 25. audit_logs
CREATE TABLE IF NOT EXISTS audit_logs (
  id TEXT PRIMARY KEY,
  actor_profile_id TEXT REFERENCES profiles(id),
  actor_email TEXT DEFAULT '',
  action TEXT NOT NULL,
  entity_type TEXT NOT NULL,
  entity_id TEXT NOT NULL,
  old_data TEXT,
  new_data TEXT,
  ip_address TEXT DEFAULT '',
  user_agent TEXT DEFAULT '',
  created_at TEXT NOT NULL
);

-- 26. company_settings
CREATE TABLE IF NOT EXISTS company_settings (
  id TEXT PRIMARY KEY,
  setting_key TEXT NOT NULL UNIQUE,
  setting_value TEXT NOT NULL,
  description TEXT DEFAULT '',
  updated_by TEXT REFERENCES profiles(id),
  updated_at TEXT NOT NULL
);

-- 27. website_content
CREATE TABLE IF NOT EXISTS website_content (
  id TEXT PRIMARY KEY,
  section_key TEXT NOT NULL UNIQUE,
  title TEXT NOT NULL DEFAULT '',
  subtitle TEXT DEFAULT '',
  body_content TEXT NOT NULL DEFAULT '{}',
  is_published INTEGER NOT NULL DEFAULT 1,
  updated_by TEXT REFERENCES profiles(id),
  updated_at TEXT NOT NULL
);

-- Additional customer convenience tables linked cleanly (favorites & profit calculator notes)
CREATE TABLE IF NOT EXISTS customer_favorites (
  id TEXT PRIMARY KEY,
  business_id TEXT NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
  product_id TEXT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL,
  UNIQUE(business_id, product_id)
);

CREATE TABLE IF NOT EXISTS profit_calculator_notes (
  id TEXT PRIMARY KEY,
  created_by TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  title TEXT NOT NULL,
  purchase_price TEXT NOT NULL,
  selling_price TEXT NOT NULL,
  quantity INTEGER NOT NULL,
  additional_costs TEXT NOT NULL DEFAULT '0.00',
  total_revenue TEXT NOT NULL,
  total_cost TEXT NOT NULL,
  gross_profit TEXT NOT NULL,
  net_profit TEXT NOT NULL,
  profit_margin_pct TEXT NOT NULL,
  profit_per_item TEXT NOT NULL,
  notes TEXT DEFAULT '',
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_profiles_email ON profiles(email);
CREATE INDEX IF NOT EXISTS idx_businesses_status ON businesses(status);
CREATE INDEX IF NOT EXISTS idx_products_category_status ON products(category_id, status);
CREATE INDEX IF NOT EXISTS idx_products_sku ON products(sku);
CREATE INDEX IF NOT EXISTS idx_inventory_wh_prod ON inventory(warehouse_id, product_id);
CREATE INDEX IF NOT EXISTS idx_stock_movements_prod ON stock_movements(product_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_orders_business ON orders(business_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
CREATE INDEX IF NOT EXISTS idx_accounting_date_type ON accounting_transactions(transaction_date DESC, transaction_type);
CREATE INDEX IF NOT EXISTS idx_notifications_recipient ON notifications(recipient_profile_id, is_read, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_logs_created ON audit_logs(created_at DESC);
"""


DEFAULT_CATEGORIES = [
    ("Şarj Kabloları", "Type-C, Lightning ve Micro-USB hızlı şarj ve veri kabloları", "cable"),
    ("Şarj Adaptörleri", "PD hızlı şarj, GaN ve araç içi şarj adaptörleri", "zap"),
    ("Powerbank", "10.000 mAh, 20.000 mAh ve MagSafe taşınabilir bataryalar", "battery"),
    ("Bluetooth Kulaklıklar", "TWS kablosuz kulak içi ve kulak üstü modeller", "headphones"),
    ("Kablolu Kulaklıklar", "3.5mm ve Type-C dijital mikrofonlu kablolu kulaklıklar", "earphones"),
    ("Bluetooth Hoparlörler", "Taşınabilir su geçirmez RGB ve yüksek bass hoparlörler", "speaker"),
    ("Telefon Aksesuarları", "Kılıf, kırılmaz cam, araç tutucu ve masaüstü stantlar", "smartphone"),
    ("Bilgisayar Aksesuarları", "USB-C Hub, kablosuz mouse, klavye ve soğutucular", "laptop"),
    ("Akıllı Saatler", "AMOLED ekranlı akıllı saatler ve spor bileklikler", "watch"),
    ("Oyun Aksesuarları", "Oyuncu kulaklık, RGB mouse, gamepad ve parmaklıklar", "gamepad"),
    ("Diğer Elektronik", "LED aydınlatma, uzatma priz ve yardımcı elektronikler", "cpu"),
]

DEFAULT_EXPENSE_CATEGORIES = [
    ("transportation", "Ulaşım", "Şehir içi ve şehirler arası lojistik ulaşım giderleri"),
    ("fuel", "Yakıt", "Şirket araçları akaryakıt harcamaları"),
    ("packaging", "Paketleme", "Koli, bant, balonlu naylon ve etiket giderleri"),
    ("warehouse", "Depo", "Depo kira, bakım ve raf düzenleme giderleri"),
    ("electricity", "Elektrik", "Depo ve ofis elektrik faturaları"),
    ("internet", "İnternet", "Fiber internet ve iletişim abonelik giderleri"),
    ("employee", "Personel Giderleri", "Maaş, yemek, yol ve SGK giderleri"),
    ("office_supplies", "Ofis Malzemeleri", "Kırtasiye, yazıcı toneri ve kâğıt giderleri"),
    ("equipment", "Ekipman", "Barkod okuyucu, el terminali ve depo ekipmanları"),
    ("other", "Diğer", "Diğer işletme ve genel yönetim giderleri"),
]


def build_product_svg_data_uri(title: str, subtitle: str, bg: str = "#0A1128", accent: str = "#0066FF") -> str:
    """Create a crisp inline vector product placeholder with no external asset dependencies."""
    import urllib.parse

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="480" height="360" viewBox="0 0 480 360">'
        f'<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0%" stop-color="{bg}"/><stop offset="100%" stop-color="#13224A"/>'
        f'</linearGradient></defs>'
        f'<rect width="480" height="360" rx="20" fill="url(#g)"/>'
        f'<circle cx="400" cy="70" r="90" fill="{accent}" opacity="0.18"/>'
        f'<rect x="175" y="75" width="130" height="130" rx="24" fill="{accent}" opacity="0.22" stroke="{accent}" stroke-width="2"/>'
        f'<path d="M220 120h40v45h-40zM232 104h16v16h-16z" fill="#FFFFFF" opacity="0.9"/>'
        f'<text x="240" y="255" text-anchor="middle" font-family="Inter,Segoe UI,Arial" font-size="18" font-weight="700" fill="#FFFFFF">{title[:32]}</text>'
        f'<text x="240" y="285" text-anchor="middle" font-family="Inter,Segoe UI,Arial" font-size="13" fill="#94A3B8">{subtitle[:36]}</text>'
        f'<text x="240" y="325" text-anchor="middle" font-family="Inter,Segoe UI,Arial" font-size="11" font-weight="600" fill="#60A5FA">TEKNOTEDARİK TOPTAN</text>'
        f'</svg>'
    )
    return "data:image/svg+xml;utf8," + urllib.parse.quote(svg)


class DatabaseManager:
    """Thread-safe SQLite repository manager with explicit ACID transactions."""

    def __init__(self, db_path: Path, config: AppConfig | None = None) -> None:
        self.db_path = db_path
        self.config = config
        self._lock = threading.RLock()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, isolation_level=None, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA busy_timeout = 10000;")
        return conn

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Execute multi-step database mutations inside an ACID IMMEDIATE transaction."""
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                yield conn
                conn.execute("COMMIT;")
            except Exception:
                try:
                    conn.execute("ROLLBACK;")
                except Exception:
                    pass
                raise
            finally:
                conn.close()

    @contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        """Acquire a consistent read connection."""
        with self._lock:
            conn = self._connect()
            try:
                yield conn
            finally:
                conn.close()

    def _initialize(self) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.executescript(SCHEMA_SQL)
            finally:
                conn.close()
        self._seed_reference_data()
        self._bootstrap_env_admin_if_configured()

    def _seed_reference_data(self) -> None:
        """Seed only structural RBAC roles/permissions, default warehouse, expense categories, CMS, and initial catalog."""
        now = now_iso()
        with self.transaction() as conn:
            # 1. Permissions
            perm_id_by_code: dict[str, str] = {}
            for code, module, name, desc in ALL_PERMISSIONS:
                row = conn.execute("SELECT id FROM permissions WHERE code = ?", (code,)).fetchone()
                if row:
                    perm_id_by_code[code] = row["id"]
                else:
                    pid = new_uuid()
                    conn.execute(
                        "INSERT INTO permissions (id, code, module, name, description, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                        (pid, code, module, name, desc, now),
                    )
                    perm_id_by_code[code] = pid

            # 2. Roles & Role Permissions
            for rdef in ROLE_DEFINITIONS:
                row = conn.execute("SELECT id FROM roles WHERE code = ?", (rdef["code"],)).fetchone()
                if row:
                    rid = row["id"]
                else:
                    rid = new_uuid()
                    conn.execute(
                        """INSERT INTO roles (id, code, name, description, is_system, is_super_admin, created_at, updated_at)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                        (rid, rdef["code"], rdef["name"], rdef["description"], rdef["is_system"], rdef["is_super_admin"], now, now),
                    )
                    for pcode in rdef["permissions"]:
                        pid = perm_id_by_code.get(pcode)
                        if pid:
                            conn.execute(
                                "INSERT OR IGNORE INTO role_permissions (id, role_id, permission_id, created_at) VALUES (?, ?, ?, ?)",
                                (new_uuid(), rid, pid, now),
                            )

            # 3. Default Warehouse (multi-warehouse ready)
            wh = conn.execute("SELECT id FROM warehouses WHERE is_default = 1").fetchone()
            if not wh:
                wh_id = new_uuid()
                conn.execute(
                    """INSERT INTO warehouses (id, code, name, city, address, branch_name, is_default, is_active, created_at, updated_at)
                       VALUES (?, 'WH-IST-01', 'Merkez Depo - İstanbul', 'İstanbul', 'İstoç Ticaret Merkezi, Bağcılar / İstanbul', 'Merkez Şube', 1, 1, ?, ?)""",
                    (wh_id, now, now),
                )
            else:
                wh_id = wh["id"]

            # 4. Expense Categories
            for code, name, desc in DEFAULT_EXPENSE_CATEGORIES:
                if not conn.execute("SELECT 1 FROM expense_categories WHERE code = ?", (code,)).fetchone():
                    conn.execute(
                        "INSERT INTO expense_categories (id, code, name, description, is_active, created_at) VALUES (?, ?, ?, ?, 1, ?)",
                        (new_uuid(), code, name, desc, now),
                    )

            # 5. Company Settings
            default_settings = {
                "company_name": "TeknoTedarik Elektronik Toptan Ticaret Ltd. Şti.",
                "currency": "TRY",
                "timezone": "Europe/Istanbul",
                "costing_method": "weighted_average",
                "allow_negative_stock_global": False,
                "default_pickup_location": "TeknoTedarik Merkez Depo - İstoç Ticaret Merkezi, Bağcılar / İstanbul",
                "order_prefix": "TT",
                "tax_number": "1234567890",
                "tax_office": "İkitelli Vergi Dairesi",
            }
            for key, val in default_settings.items():
                if not conn.execute("SELECT 1 FROM company_settings WHERE setting_key = ?", (key,)).fetchone():
                    conn.execute(
                        "INSERT INTO company_settings (id, setting_key, setting_value, description, updated_at) VALUES (?, ?, ?, ?, ?)",
                        (new_uuid(), key, json.dumps(val, ensure_ascii=False), key, now),
                    )

            # 6. Website CMS Content
            default_cms = [
                (
                    "announcement_banner",
                    "Yeni Sezon GaN Hızlı Şarj Adaptörleri ve TWS Kulaklık Serileri Stokta!",
                    "Onaylı bayilerimize özel toptan fiyat avantajlarını hemen inceleyin.",
                    {"enabled": True, "badge": "DUYURU", "link_text": "Ürünleri İncele", "link_target": "catalog"},
                ),
                (
                    "hero_banner",
                    "Elektronik Ürünlerde Güvenilir Toptan Tedarikçiniz.",
                    "Perakende mağazalar ve cep telefonu bayileri için doğrudan stoktan hızlı teslimat, şeffaf toptan fiyatlandırma ve garantili elektronik aksesuarlar.",
                    {"cta_primary": "Kataloğu İncele", "cta_secondary": "Bayi Başvurusu Yap", "highlight_badge": "B2B TOPTAN ELEKTRONİK TEDARİK PLATFORMU"},
                ),
                (
                    "wholesale_advantages",
                    "Neden TeknoTedarik?",
                    "B2B iş ortaklarımız için sürdürülebilir kârlılık ve kesintisiz stok.",
                    {
                        "items": [
                            {"title": "Doğrudan Stoktan Tedarik", "desc": "Aracısız, tek satıcılı kurumsal tedarik yapısı ile rekabetçi toptan maliyetler."},
                            {"title": "Gerçek Zamanlı Stok Takibi", "desc": "Web üzerinden canlı depo mevcudunu ve minimum sipariş adetlerini anlık görün."},
                            {"title": "Yüz Yüze Hızlı Teslimat", "desc": "Siparişleriniz merkez depomuzda hazırlanır, randevulu teslimat ile elden güvenle teslim edilir."},
                            {"title": "Şeffaf Cari ve Ödeme Takibi", "desc": "Bayi panelinizden tüm sipariş geçmişinizi, teslimat randevularınızı ve notlarınızı izleyin."},
                        ]
                    },
                ),
                (
                    "how_ordering_works",
                    "Sipariş Süreci Nasıl İşler?",
                    "4 adımda güvenli toptan elektronik tedariği.",
                    {
                        "steps": [
                            {"step": "1", "title": "Bayi Başvurusu", "desc": "Dükkân bilgilerinizle kayıt olun. Başvurunuz yönetim ekibimizce hızlıca onaylanır."},
                            {"step": "2", "title": "Ürün Seçimi ve Sepet", "desc": "Canlı toptan fiyatları ve stok durumunu görerek siparişinizi oluşturun."},
                            {"step": "3", "title": "Hazırlık ve Randevu", "desc": "Depo ekibimiz ürünleri hazırlar ve yüz yüze teslimat / elden teslim saatini planlar."},
                            {"step": "4", "title": "Güvenli Teslimat", "desc": "Ürünlerinizi kontrol ederek teslim alın ve mağazanızda hemen satışa başlayın."},
                        ]
                    },
                ),
                (
                    "about_company",
                    "TeknoTedarik Hakkında",
                    "Türkiye'nin dört bir yanındaki perakende teknoloji mağazalarına güvenilir toptan çözüm ortağı.",
                    {
                        "body": "TeknoTedarik; şarj kabloları, GaN adaptörler, powerbank, Bluetooth ses sistemleri, akıllı saatler ve mobil aksesuar gruplarında doğrudan kendi stoğundan satış yapan kurumsal bir B2B toptan tedarik firmasıdır. Tüm ürünler kalite kontrol süreçlerimizden geçerek mağazalarınıza ulaştırılır."
                    },
                ),
                (
                    "contact_details",
                    "İletişim ve Merkez Depo",
                    "Bayi başvuruları, toplu sipariş ve randevulu teslimat için bize ulaşın.",
                    {
                        "phone": "+90 (212) 555 01 99",
                        "email": "satis@teknotedarik.com.tr",
                        "address": "İstoç Ticaret Merkezi 24. Ada No: 42, Bağcılar / İstanbul",
                        "working_hours": "Pazartesi - Cumartesi: 09:00 - 18:30",
                    },
                ),
                (
                    "faq_content",
                    "Sıkça Sorulan Sorular",
                    "Toptan üyelik ve teslimat süreçleri hakkında bilgiler.",
                    {
                        "items": [
                            {"q": "Fiyatları görmek için üye olmam gerekir mi?", "a": "Hayır, tüm toptan ürün fiyatlarımız herkese açık şekilde görüntülenebilir. Ancak sipariş oluşturmak için onaylı bayi hesabına sahip olmanız gerekir."},
                            {"q": "Teslimat nasıl yapılmaktadır?", "a": "İlk sürümümüzde siparişleriniz İstanbul merkez depomuzdan elden teslim veya yüz yüze randevulu teslimat yöntemiyle gerçekleştirilmektedir."},
                            {"q": "Minimum sipariş adedi nedir?", "a": "Her ürünün katalog kartında belirtilen minimum ve maksimum sipariş adetleri dahilinde dilediğiniz miktarda sepet oluşturabilirsiniz."},
                        ]
                    },
                ),
                (
                    "legal_terms",
                    "Kullanım Koşulları ve Satış Şartları",
                    "TeknoTedarik B2B Toptan Ticaret Portalı Kullanım Koşulları",
                    {"text": "TeknoTedarik platformu yalnızca ticari işletmelere (perakende dükkân ve bayilere) yönelik B2B toptan satış portalıdır. Onaylanan siparişlerdeki fiyatlar sipariş anında sabitlenir."},
                ),
                (
                    "legal_privacy",
                    "Gizlilik Politikası ve KVKK Aydınlatma Metni",
                    "6698 Sayılı Kişisel Verilerin Korunması Kanunu Kapsamında Bilgilendirme",
                    {"text": "Üyelik sırasında paylaşılan ticari unvan, vergi dairesi, vergi numarası ve iletişim bilgileri yalnızca B2B sipariş, teslimat ve muhasebe süreçlerinin yürütülmesi amacıyla güvenli veritabanımızda saklanır."},
                ),
            ]
            for sec_key, title, subtitle, body_obj in default_cms:
                if not conn.execute("SELECT 1 FROM website_content WHERE section_key = ?", (sec_key,)).fetchone():
                    conn.execute(
                        """INSERT INTO website_content (id, section_key, title, subtitle, body_content, is_published, updated_at)
                           VALUES (?, ?, ?, ?, ?, 1, ?)""",
                        (new_uuid(), sec_key, title, subtitle, json.dumps(body_obj, ensure_ascii=False), now),
                    )

            # 7. Categories & Initial Electronic Product Catalog (only if products table is empty)
            cat_count = conn.execute("SELECT COUNT(*) AS c FROM categories").fetchone()["c"]
            cat_ids: dict[str, str] = {}
            if cat_count == 0:
                for idx, (cname, cdesc, icon) in enumerate(DEFAULT_CATEGORIES, start=1):
                    cid = new_uuid()
                    slug = slugify_tr(cname)
                    conn.execute(
                        """INSERT INTO categories (id, name, slug, description, icon, sort_order, is_active, created_at, updated_at)
                           VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)""",
                        (cid, cname, slug, cdesc, icon, idx, now, now),
                    )
                    cat_ids[cname] = cid
            else:
                for row in conn.execute("SELECT id, name FROM categories").fetchall():
                    cat_ids[row["name"]] = row["id"]

            prod_count = conn.execute("SELECT COUNT(*) AS c FROM products").fetchone()["c"]
            if prod_count == 0 and cat_ids:
                starter_catalog = [
                    ("Şarj Kabloları", "TT-KBL-101", "8680001001011", "Baseus", "Baseus 100W Örgülü Type-C to Type-C Hızlı Şarj Kablosu 1.2m", "95.00", "165.00", 180, 10, 500, 25, 1,
                     [{"color": "Siyah", "connector_type": "Type-C to Type-C", "capacity": "100W"}]),
                    ("Şarj Adaptörleri", "TT-ADP-201", "8680001002018", "Anker", "Anker Nano 45W GaN PD Type-C Hızlı Şarj Adaptörü", "340.00", "520.00", 95, 5, 200, 15, 1,
                     [{"color": "Beyaz", "connector_type": "USB-C PD", "capacity": "45W"}]),
                    ("Powerbank", "TT-PWB-301", "8680001003015", "Xiaomi", "Redmi 20.000 mAh 18W Çift Çıkışlı Hızlı Powerbank", "460.00", "690.00", 72, 4, 150, 12, 1,
                     [{"color": "Siyah", "capacity": "20.000 mAh", "connector_type": "USB-A + Type-C"}]),
                    ("Bluetooth Kulaklıklar", "TT-BTH-401", "8680001004012", "QCY", "QCY T13 ANC Aktif Gürültü Engelleyicili TWS Bluetooth Kulaklık", "410.00", "640.00", 110, 5, 200, 15, 1,
                     [{"color": "Mat Siyah", "model": "T13 ANC", "connector_type": "Bluetooth 5.3"}]),
                    ("Bluetooth Hoparlörler", "TT-HOP-501", "8680001005019", "JBL", "JBL Go 4 IP67 Su Geçirmez Taşınabilir Bluetooth Hoparlör", "1120.00", "1580.00", 40, 2, 100, 8, 1,
                     [{"color": "Lacivert", "capacity": "7 Saat Pil", "connector_type": "Bluetooth 5.3"}]),
                    ("Akıllı Saatler", "TT-SAT-601", "8680001006016", "Haylou", "Haylou Solar Neo AMOLED Ekran Bluetooth Aramalı Akıllı Saat", "890.00", "1290.00", 48, 2, 80, 10, 1,
                     [{"color": "Koyu Gri", "size": "46mm", "model": "Solar Neo"}]),
                    ("Bilgisayar Aksesuarları", "TT-PC-701", "8680001007013", "Ugreen", "Ugreen 6-in-1 4K HDMI PD100W Alüminyum Type-C Hub", "510.00", "780.00", 60, 3, 120, 10, 0,
                     [{"color": "Uzay Grisi", "connector_type": "USB-C 6-in-1"}]),
                    ("Telefon Aksesuarları", "TT-TEL-801", "8680001008010", "Spigen", "MagSafe Uyumlu Mıknatıslı Araç İçi Havalandırma Telefon Tutucu", "195.00", "325.00", 140, 5, 300, 20, 0,
                     [{"color": "Siyah", "model": "MagFit Pro"}]),
                    ("Kablolu Kulaklıklar", "TT-KBL-901", "8680001009017", "Samsung", "AKG Tuned Type-C Dijital DAC Mikrofonlu Kablolu Kulaklık", "145.00", "245.00", 160, 10, 400, 25, 0,
                     [{"color": "Siyah", "connector_type": "Type-C DAC"}]),
                    ("Oyun Aksesuarları", "TT-GAM-951", "8680001009512", "Rampage", "RGB 7200 DPI Makrolu Kablolu Oyuncu Mouse", "235.00", "390.00", 55, 4, 150, 10, 0,
                     [{"color": "Siyah RGB", "model": "SMX-R44"}]),
                ]
                for cname, sku, barcode, brand, pname, cost, price, stock, min_q, max_q, low_t, feat, variants in starter_catalog:
                    cid = cat_ids.get(cname) or next(iter(cat_ids.values()))
                    pid = new_uuid()
                    img_uri = build_product_svg_data_uri(pname, f"{brand} • {sku}")
                    conn.execute(
                        """INSERT INTO products (
                            id, category_id, name, slug, sku, barcode, brand, description, main_image_url,
                            purchase_cost, wholesale_price, currency, min_order_qty, max_order_qty,
                            low_stock_threshold, status, is_featured, allow_negative_stock, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'TRY', ?, ?, ?, 'active', ?, 0, ?, ?)""",
                        (
                            pid, cid, pname, slugify_tr(f"{pname}-{sku}"), sku, barcode, brand,
                            f"{brand} marka orijinal toptan paketli {pname}. Perakende satışa hazır ambalajlı ürün.",
                            img_uri, money_str(cost), money_str(price), min_q, max_q, low_t, feat, now, now
                        ),
                    )
                    conn.execute(
                        "INSERT INTO product_images (id, product_id, image_url, alt_text, sort_order, is_primary, created_at) VALUES (?, ?, ?, ?, 0, 1, ?)",
                        (new_uuid(), pid, img_uri, pname, now),
                    )
                    conn.execute(
                        """INSERT INTO inventory (
                            id, product_id, warehouse_id, current_stock, incoming_stock, outgoing_stock,
                            reserved_stock, damaged_stock, returned_stock, weighted_avg_cost, updated_at
                        ) VALUES (?, ?, ?, ?, 0, 0, 0, 0, 0, ?, ?)""",
                        (new_uuid(), pid, wh_id, stock, money_str(cost), now),
                    )
                    for idx, var in enumerate(variants, start=1):
                        conn.execute(
                            """INSERT INTO product_variants (
                                id, product_id, sku_suffix, barcode, color, size, model, connector_type,
                                capacity, extra_attributes, stock_allocation, is_active, created_at, updated_at
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '{}', ?, 1, ?, ?)""",
                            (
                                new_uuid(), pid, f"V{idx}", barcode,
                                var.get("color", ""), var.get("size", ""), var.get("model", ""),
                                var.get("connector_type", ""), var.get("capacity", ""), stock, now, now
                            ),
                        )

    def _bootstrap_env_admin_if_configured(self) -> None:
        """Optionally initialize the first Super Admin from environment variables (never hardcoded)."""
        email = os.environ.get("TEKNO_INIT_ADMIN_EMAIL", "").strip().lower()
        password = os.environ.get("TEKNO_INIT_ADMIN_PASSWORD", "").strip()
        full_name = os.environ.get("TEKNO_INIT_ADMIN_NAME", "Sistem Yöneticisi").strip()
        if not email or not password:
            return
        with self.transaction() as conn:
            existing = conn.execute("SELECT COUNT(*) AS c FROM profiles WHERE is_staff = 1").fetchone()["c"]
            if existing > 0:
                return
            role_row = conn.execute("SELECT id FROM roles WHERE code = 'super_admin'").fetchone()
            if not role_row:
                return
            parts = full_name.split(" ", 1)
            first_name = parts[0]
            last_name = parts[1] if len(parts) > 1 else "Yönetici"
            now = now_iso()
            conn.execute(
                """INSERT INTO profiles (
                    id, role_id, first_name, last_name, email, password_hash, phone,
                    is_staff, is_active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, '', 1, 1, ?, ?)""",
                (new_uuid(), role_row["id"], first_name, last_name, email, hash_password(password), now, now),
            )
