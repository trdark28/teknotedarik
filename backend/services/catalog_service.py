"""Product catalog, dynamic categories, variations, bulk pricing, and CSV operations."""

from __future__ import annotations

import csv
import io
import json
from decimal import Decimal

from ..config import compute_profit_margin_pct, money_str, new_uuid, now_iso, slugify_tr, to_decimal
from ..database import DatabaseManager, build_product_svg_data_uri
from ..security import AuthContext
from .audit_service import record_audit_log


class CatalogService:
    """Manages categories, products, variants, images, and safe public/customer projections."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    # ------------------------------------------------------------------
    # Categories
    # ------------------------------------------------------------------
    def list_categories(self, include_inactive: bool = False) -> list[dict]:
        with self.db.read() as conn:
            sql = """
                SELECT c.*,
                       (SELECT COUNT(*) FROM products p WHERE p.category_id = c.id AND p.status = 'active') AS product_count
                FROM categories c
            """
            if not include_inactive:
                sql += " WHERE c.is_active = 1"
            sql += " ORDER BY c.sort_order ASC, c.name ASC"
            rows = conn.execute(sql).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["is_active"] = bool(d["is_active"])
                out.append(d)
            return out

    def create_category(self, auth: AuthContext, payload: dict) -> dict:
        name = str(payload.get("name", "")).strip()
        if not name:
            raise ValueError("Kategori adı zorunludur.")
        now = now_iso()
        cid = new_uuid()
        base_slug = slugify_tr(name)
        with self.db.transaction() as conn:
            slug = base_slug
            if conn.execute("SELECT 1 FROM categories WHERE slug = ?", (slug,)).fetchone():
                slug = f"{base_slug}-{cid[:6]}"
            max_order = conn.execute("SELECT COALESCE(MAX(sort_order), 0) AS m FROM categories").fetchone()["m"]
            conn.execute(
                """INSERT INTO categories (id, name, slug, description, icon, parent_id, sort_order, is_active, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?)""",
                (
                    cid,
                    name,
                    slug,
                    str(payload.get("description", "")).strip(),
                    str(payload.get("icon", "box")).strip() or "box",
                    payload.get("parent_id") or None,
                    int(payload.get("sort_order", max_order + 1)),
                    now,
                    now,
                ),
            )
            record_audit_log(
                conn,
                actor_profile_id=auth.profile_id,
                actor_email=auth.email,
                action="CATEGORY_CREATED",
                entity_type="category",
                entity_id=cid,
                new_data={"name": name},
            )
            return dict(conn.execute("SELECT * FROM categories WHERE id = ?", (cid,)).fetchone())

    def update_category(self, auth: AuthContext, category_id: str, payload: dict) -> dict:
        now = now_iso()
        with self.db.transaction() as conn:
            cat = conn.execute("SELECT * FROM categories WHERE id = ?", (category_id,)).fetchone()
            if not cat:
                raise LookupError("Kategori bulunamadı.")
            name = str(payload.get("name", cat["name"])).strip()
            conn.execute(
                """UPDATE categories SET name = ?, description = ?, icon = ?, sort_order = ?, is_active = ?, updated_at = ?
                   WHERE id = ?""",
                (
                    name,
                    str(payload.get("description", cat["description"])).strip(),
                    str(payload.get("icon", cat["icon"])).strip(),
                    int(payload.get("sort_order", cat["sort_order"])),
                    int(bool(payload.get("is_active", cat["is_active"]))),
                    now,
                    category_id,
                ),
            )
            record_audit_log(
                conn,
                actor_profile_id=auth.profile_id,
                actor_email=auth.email,
                action="CATEGORY_UPDATED",
                entity_type="category",
                entity_id=category_id,
                old_data={"name": cat["name"]},
                new_data={"name": name},
            )
            return dict(conn.execute("SELECT * FROM categories WHERE id = ?", (category_id,)).fetchone())

    # ------------------------------------------------------------------
    # Public & Customer Catalog (STRICTLY NO PURCHASE COSTS OR MARGINS)
    # ------------------------------------------------------------------
    def list_public_products(
        self,
        *,
        search: str = "",
        category_id: str = "",
        featured_only: bool = False,
        page: int = 1,
        page_size: int = 24,
        business_id: str | None = None,
    ) -> dict:
        page = max(1, int(page))
        page_size = min(100, max(1, int(page_size)))
        offset = (page - 1) * page_size

        with self.db.read() as conn:
            where = ["p.status = 'active'"]
            params: list = []
            if category_id:
                where.append("p.category_id = ?")
                params.append(category_id)
            if featured_only:
                where.append("p.is_featured = 1")
            if search.strip():
                q = f"%{search.strip()}%"
                where.append("(p.name LIKE ? OR p.sku LIKE ? OR p.barcode LIKE ? OR p.brand LIKE ? OR p.description LIKE ?)")
                params.extend([q, q, q, q, q])

            where_sql = " AND ".join(where)
            total = conn.execute(f"SELECT COUNT(*) AS c FROM products p WHERE {where_sql}", params).fetchone()["c"]

            rows = conn.execute(
                f"""SELECT
                       p.id, p.category_id, c.name AS category_name, p.name, p.slug, p.sku, p.barcode,
                       p.brand, p.description, p.main_image_url, p.wholesale_price, p.currency,
                       p.min_order_qty, p.max_order_qty, p.low_stock_threshold, p.status, p.is_featured,
                       p.created_at, p.updated_at,
                       COALESCE(SUM(inv.current_stock - inv.reserved_stock), 0) AS available_stock
                    FROM products p
                    JOIN categories c ON c.id = p.category_id
                    LEFT JOIN inventory inv ON inv.product_id = p.id
                    WHERE {where_sql}
                    GROUP BY p.id
                    ORDER BY p.is_featured DESC, p.created_at DESC
                    LIMIT ? OFFSET ?""",
                [*params, page_size, offset],
            ).fetchall()

            fav_ids: set[str] = set()
            if business_id:
                fav_rows = conn.execute(
                    "SELECT product_id FROM customer_favorites WHERE business_id = ?", (business_id,)
                ).fetchall()
                fav_ids = {f["product_id"] for f in fav_rows}

            items = []
            for r in rows:
                pid = r["id"]
                variants = [
                    {
                        "id": v["id"],
                        "sku_suffix": v["sku_suffix"],
                        "color": v["color"],
                        "size": v["size"],
                        "model": v["model"],
                        "connector_type": v["connector_type"],
                        "capacity": v["capacity"],
                        "extra_attributes": json.loads(v["extra_attributes"] or "{}"),
                        "price_override": v["price_override"],
                    }
                    for v in conn.execute(
                        "SELECT * FROM product_variants WHERE product_id = ? AND is_active = 1", (pid,)
                    ).fetchall()
                ]
                images = [
                    dict(img)
                    for img in conn.execute(
                        "SELECT id, image_url, alt_text, is_primary FROM product_images WHERE product_id = ? ORDER BY sort_order ASC",
                        (pid,),
                    ).fetchall()
                ]
                avail = int(r["available_stock"] or 0)
                if avail <= 0:
                    avail_label = "Stokta Yok"
                elif avail <= r["low_stock_threshold"]:
                    avail_label = f"Sınırlı Stok ({avail} Adet)"
                else:
                    avail_label = f"Stokta Var ({avail} Adet)"

                items.append({
                    "id": pid,
                    "category_id": r["category_id"],
                    "category_name": r["category_name"],
                    "name": r["name"],
                    "slug": r["slug"],
                    "sku": r["sku"],
                    "barcode": r["barcode"],
                    "brand": r["brand"],
                    "description": r["description"],
                    "main_image_url": r["main_image_url"],
                    "wholesale_price": r["wholesale_price"],
                    "currency": r["currency"],
                    "min_order_qty": r["min_order_qty"],
                    "max_order_qty": r["max_order_qty"],
                    "low_stock_threshold": r["low_stock_threshold"],
                    "available_stock": avail,
                    "availability_status": avail_label,
                    "is_featured": bool(r["is_featured"]),
                    "is_favorite": pid in fav_ids,
                    "variants": variants,
                    "images": images,
                    "created_at": r["created_at"],
                })

            return {
                "items": items,
                "total": total,
                "page": page,
                "page_size": page_size,
                "total_pages": max(1, (total + page_size - 1) // page_size),
            }

    def toggle_favorite(self, business_id: str, product_id: str) -> dict:
        with self.db.transaction() as conn:
            existing = conn.execute(
                "SELECT id FROM customer_favorites WHERE business_id = ? AND product_id = ?",
                (business_id, product_id),
            ).fetchone()
            if existing:
                conn.execute("DELETE FROM customer_favorites WHERE id = ?", (existing["id"],))
                return {"is_favorite": False}
            conn.execute(
                "INSERT INTO customer_favorites (id, business_id, product_id, created_at) VALUES (?, ?, ?, ?)",
                (new_uuid(), business_id, product_id, now_iso()),
            )
            return {"is_favorite": True}

    # ------------------------------------------------------------------
    # Admin Catalog Operations
    # ------------------------------------------------------------------
    def list_admin_products(
        self,
        *,
        include_costs: bool,
        search: str = "",
        category_id: str = "",
        status: str = "",
        page: int = 1,
        page_size: int = 50,
    ) -> dict:
        page = max(1, int(page))
        page_size = min(200, max(1, int(page_size)))
        offset = (page - 1) * page_size

        with self.db.read() as conn:
            where = ["1=1"]
            params: list = []
            if category_id:
                where.append("p.category_id = ?")
                params.append(category_id)
            if status:
                where.append("p.status = ?")
                params.append(status)
            if search.strip():
                q = f"%{search.strip()}%"
                where.append("(p.name LIKE ? OR p.sku LIKE ? OR p.barcode LIKE ? OR p.brand LIKE ?)")
                params.extend([q, q, q, q])
            where_sql = " AND ".join(where)

            total = conn.execute(f"SELECT COUNT(*) AS c FROM products p WHERE {where_sql}", params).fetchone()["c"]
            rows = conn.execute(
                f"""SELECT p.*, c.name AS category_name,
                           COALESCE(SUM(inv.current_stock), 0) AS current_stock,
                           COALESCE(SUM(inv.reserved_stock), 0) AS reserved_stock,
                           COALESCE(SUM(inv.current_stock - inv.reserved_stock), 0) AS available_stock,
                           COALESCE(MAX(inv.weighted_avg_cost), p.purchase_cost) AS weighted_avg_cost
                    FROM products p
                    JOIN categories c ON c.id = p.category_id
                    LEFT JOIN inventory inv ON inv.product_id = p.id
                    WHERE {where_sql}
                    GROUP BY p.id
                    ORDER BY p.created_at DESC
                    LIMIT ? OFFSET ?""",
                [*params, page_size, offset],
            ).fetchall()

            items = []
            for r in rows:
                pid = r["id"]
                price = to_decimal(r["wholesale_price"])
                cost = to_decimal(r["purchase_cost"])
                stock = int(r["current_stock"] or 0)
                unit_profit = (price - cost).quantize(Decimal("0.01"))
                margin = compute_profit_margin_pct(price, cost)
                variants = [
                    dict(v)
                    for v in conn.execute("SELECT * FROM product_variants WHERE product_id = ?", (pid,)).fetchall()
                ]
                item = {
                    "id": pid,
                    "category_id": r["category_id"],
                    "category_name": r["category_name"],
                    "name": r["name"],
                    "slug": r["slug"],
                    "sku": r["sku"],
                    "barcode": r["barcode"],
                    "brand": r["brand"],
                    "description": r["description"],
                    "main_image_url": r["main_image_url"],
                    "wholesale_price": money_str(price),
                    "currency": r["currency"],
                    "min_order_qty": r["min_order_qty"],
                    "max_order_qty": r["max_order_qty"],
                    "low_stock_threshold": r["low_stock_threshold"],
                    "status": r["status"],
                    "is_featured": bool(r["is_featured"]),
                    "allow_negative_stock": bool(r["allow_negative_stock"]),
                    "current_stock": stock,
                    "reserved_stock": int(r["reserved_stock"] or 0),
                    "available_stock": int(r["available_stock"] or 0),
                    "variants": variants,
                    "created_at": r["created_at"],
                    "updated_at": r["updated_at"],
                }
                if include_costs:
                    item["purchase_cost"] = money_str(cost)
                    item["weighted_avg_cost"] = money_str(r["weighted_avg_cost"] or cost)
                    item["unit_gross_profit"] = money_str(unit_profit)
                    item["profit_margin_pct"] = money_str(margin)
                    item["inventory_purchase_value"] = money_str(cost * max(0, stock))
                items.append(item)

            return {"items": items, "total": total, "page": page, "page_size": page_size}

    def create_product(self, auth: AuthContext, payload: dict) -> dict:
        name = str(payload.get("name", "")).strip()
        sku = str(payload.get("sku", "")).strip().upper()
        category_id = str(payload.get("category_id", "")).strip()
        if not name or not sku or not category_id:
            raise ValueError("Ürün adı, SKU ve kategori zorunludur.")

        purchase_cost = to_decimal(payload.get("purchase_cost", "0.00"))
        wholesale_price = to_decimal(payload.get("wholesale_price", "0.00"))
        if purchase_cost < 0 or wholesale_price < 0:
            raise ValueError("Fiyat ve maliyet negatif olamaz.")

        initial_stock = int(payload.get("initial_stock", 0) or 0)
        if initial_stock < 0:
            raise ValueError("Başlangıç stoğu negatif olamaz.")

        min_q = max(1, int(payload.get("min_order_qty", 1) or 1))
        max_q = max(min_q, int(payload.get("max_order_qty", 1000) or 1000))
        low_t = max(0, int(payload.get("low_stock_threshold", 10) or 10))
        brand = str(payload.get("brand", "TeknoTedarik")).strip()
        now = now_iso()
        pid = new_uuid()
        slug = slugify_tr(f"{name}-{sku}")
        main_img = str(payload.get("main_image_url", "")).strip() or build_product_svg_data_uri(name, f"{brand} • {sku}")

        with self.db.transaction() as conn:
            if not conn.execute("SELECT 1 FROM categories WHERE id = ?", (category_id,)).fetchone():
                raise LookupError("Seçilen kategori bulunamadı.")
            if conn.execute("SELECT 1 FROM products WHERE sku = ?", (sku,)).fetchone():
                raise ValueError(f"Bu SKU ({sku}) zaten kayıtlı.")

            wh = conn.execute("SELECT id FROM warehouses WHERE is_default = 1").fetchone()
            if not wh:
                raise RuntimeError("Varsayılan depo tanımlı değil.")
            wh_id = payload.get("warehouse_id") or wh["id"]

            conn.execute(
                """INSERT INTO products (
                    id, category_id, name, slug, sku, barcode, brand, description, main_image_url,
                    purchase_cost, wholesale_price, currency, min_order_qty, max_order_qty,
                    low_stock_threshold, status, is_featured, allow_negative_stock, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'TRY', ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    pid, category_id, name, slug, sku,
                    str(payload.get("barcode", "")).strip(),
                    brand,
                    str(payload.get("description", "")).strip(),
                    main_img,
                    money_str(purchase_cost),
                    money_str(wholesale_price),
                    min_q, max_q, low_t,
                    payload.get("status", "active"),
                    int(bool(payload.get("is_featured", False))),
                    int(bool(payload.get("allow_negative_stock", False))),
                    now, now,
                ),
            )
            conn.execute(
                "INSERT INTO product_images (id, product_id, image_url, alt_text, sort_order, is_primary, created_at) VALUES (?, ?, ?, ?, 0, 1, ?)",
                (new_uuid(), pid, main_img, name, now),
            )
            for idx, extra_url in enumerate(payload.get("additional_images", []) or [], start=1):
                if str(extra_url).strip():
                    conn.execute(
                        "INSERT INTO product_images (id, product_id, image_url, alt_text, sort_order, is_primary, created_at) VALUES (?, ?, ?, ?, ?, 0, ?)",
                        (new_uuid(), pid, str(extra_url).strip(), name, idx, now),
                    )

            conn.execute(
                """INSERT INTO inventory (
                    id, product_id, warehouse_id, current_stock, incoming_stock, outgoing_stock,
                    reserved_stock, damaged_stock, returned_stock, weighted_avg_cost, updated_at
                ) VALUES (?, ?, ?, ?, 0, 0, 0, 0, 0, ?, ?)""",
                (new_uuid(), pid, wh_id, initial_stock, money_str(purchase_cost), now),
            )
            if initial_stock > 0:
                conn.execute(
                    """INSERT INTO stock_movements (
                        id, product_id, warehouse_id, movement_type, quantity, unit_cost,
                        stock_before, stock_after, reference_type, reference_id, admin_profile_id, explanation, created_at
                    ) VALUES (?, ?, ?, 'manual_increase', ?, ?, 0, ?, 'product_init', ?, ?, 'İlk ürün açılış stoğu', ?)""",
                    (new_uuid(), pid, wh_id, initial_stock, money_str(purchase_cost), initial_stock, pid, auth.profile_id, now),
                )

            for idx, v in enumerate(payload.get("variants", []) or [], start=1):
                conn.execute(
                    """INSERT INTO product_variants (
                        id, product_id, sku_suffix, barcode, color, size, model, connector_type,
                        capacity, extra_attributes, price_override, cost_override, stock_allocation, is_active, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)""",
                    (
                        new_uuid(), pid,
                        str(v.get("sku_suffix", f"V{idx}")).strip(),
                        str(v.get("barcode", "")).strip(),
                        str(v.get("color", "")).strip(),
                        str(v.get("size", "")).strip(),
                        str(v.get("model", "")).strip(),
                        str(v.get("connector_type", "")).strip(),
                        str(v.get("capacity", "")).strip(),
                        json.dumps(v.get("extra_attributes", {}), ensure_ascii=False),
                        money_str(v["price_override"]) if v.get("price_override") not in (None, "") else None,
                        money_str(v["cost_override"]) if v.get("cost_override") not in (None, "") else None,
                        int(v.get("stock_allocation", 0) or 0),
                        now, now,
                    ),
                )

            record_audit_log(
                conn,
                actor_profile_id=auth.profile_id,
                actor_email=auth.email,
                action="PRODUCT_CREATED",
                entity_type="product",
                entity_id=pid,
                new_data={"sku": sku, "name": name, "wholesale_price": money_str(wholesale_price)},
            )
        return self.list_admin_products(include_costs=True, search=sku)["items"][0]

    def update_product(self, auth: AuthContext, product_id: str, payload: dict) -> dict:
        now = now_iso()
        with self.db.transaction() as conn:
            old = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
            if not old:
                raise LookupError("Ürün bulunamadı.")

            new_cost = to_decimal(payload["purchase_cost"]) if "purchase_cost" in payload else to_decimal(old["purchase_cost"])
            new_price = to_decimal(payload["wholesale_price"]) if "wholesale_price" in payload else to_decimal(old["wholesale_price"])
            if new_cost < 0 or new_price < 0:
                raise ValueError("Maliyet ve fiyat negatif olamaz.")

            if "purchase_cost" in payload and money_str(new_cost) != old["purchase_cost"] and not auth.has_permission("products.view_cost"):
                raise PermissionError("Alış maliyetini değiştirme yetkiniz yok.")

            new_min = max(1, int(payload.get("min_order_qty", old["min_order_qty"])))
            new_max = max(new_min, int(payload.get("max_order_qty", old["max_order_qty"])))

            conn.execute(
                """UPDATE products SET
                     category_id = ?, name = ?, barcode = ?, brand = ?, description = ?,
                     main_image_url = ?, purchase_cost = ?, wholesale_price = ?,
                     min_order_qty = ?, max_order_qty = ?, low_stock_threshold = ?,
                     status = ?, is_featured = ?, allow_negative_stock = ?, updated_at = ?
                   WHERE id = ?""",
                (
                    payload.get("category_id", old["category_id"]),
                    str(payload.get("name", old["name"])).strip(),
                    str(payload.get("barcode", old["barcode"])).strip(),
                    str(payload.get("brand", old["brand"])).strip(),
                    str(payload.get("description", old["description"])).strip(),
                    str(payload.get("main_image_url", old["main_image_url"])).strip(),
                    money_str(new_cost),
                    money_str(new_price),
                    new_min,
                    new_max,
                    max(0, int(payload.get("low_stock_threshold", old["low_stock_threshold"]))),
                    payload.get("status", old["status"]),
                    int(bool(payload.get("is_featured", old["is_featured"]))),
                    int(bool(payload.get("allow_negative_stock", old["allow_negative_stock"]))),
                    now,
                    product_id,
                ),
            )

            if "variants" in payload and isinstance(payload["variants"], list):
                conn.execute("DELETE FROM product_variants WHERE product_id = ?", (product_id,))
                for idx, v in enumerate(payload["variants"], start=1):
                    conn.execute(
                        """INSERT INTO product_variants (
                            id, product_id, sku_suffix, barcode, color, size, model, connector_type,
                            capacity, extra_attributes, price_override, cost_override, stock_allocation, is_active, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)""",
                        (
                            new_uuid(), product_id,
                            str(v.get("sku_suffix", f"V{idx}")).strip(),
                            str(v.get("barcode", "")).strip(),
                            str(v.get("color", "")).strip(),
                            str(v.get("size", "")).strip(),
                            str(v.get("model", "")).strip(),
                            str(v.get("connector_type", "")).strip(),
                            str(v.get("capacity", "")).strip(),
                            json.dumps(v.get("extra_attributes", {}), ensure_ascii=False),
                            money_str(v["price_override"]) if v.get("price_override") not in (None, "") else None,
                            money_str(v["cost_override"]) if v.get("cost_override") not in (None, "") else None,
                            int(v.get("stock_allocation", 0) or 0),
                            now, now,
                        ),
                    )

            if money_str(new_price) != old["wholesale_price"]:
                record_audit_log(
                    conn,
                    actor_profile_id=auth.profile_id,
                    actor_email=auth.email,
                    action="PRODUCT_PRICE_CHANGED",
                    entity_type="product",
                    entity_id=product_id,
                    old_data={"wholesale_price": old["wholesale_price"]},
                    new_data={"wholesale_price": money_str(new_price)},
                )
            if money_str(new_cost) != old["purchase_cost"]:
                record_audit_log(
                    conn,
                    actor_profile_id=auth.profile_id,
                    actor_email=auth.email,
                    action="PURCHASE_COST_CHANGED",
                    entity_type="product",
                    entity_id=product_id,
                    old_data={"purchase_cost": old["purchase_cost"]},
                    new_data={"purchase_cost": money_str(new_cost)},
                )
            if payload.get("status") != old["status"] and payload.get("status"):
                record_audit_log(
                    conn,
                    actor_profile_id=auth.profile_id,
                    actor_email=auth.email,
                    action="PRODUCT_STATUS_CHANGED",
                    entity_type="product",
                    entity_id=product_id,
                    old_data={"status": old["status"]},
                    new_data={"status": payload.get("status")},
                )

        with self.db.read() as conn:
            row = conn.execute("SELECT sku FROM products WHERE id = ?", (product_id,)).fetchone()
            return self.list_admin_products(include_costs=auth.has_permission("products.view_cost"), search=row["sku"])["items"][0]

    def duplicate_product(self, auth: AuthContext, product_id: str) -> dict:
        with self.db.read() as conn:
            orig = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
            if not orig:
                raise LookupError("Kopyalanacak ürün bulunamadı.")
            variants = [dict(v) for v in conn.execute("SELECT * FROM product_variants WHERE product_id = ?", (product_id,)).fetchall()]
        new_sku = f"{orig['sku']}-KPY-{new_uuid()[:4].upper()}"
        return self.create_product(
            auth,
            {
                "category_id": orig["category_id"],
                "name": f"{orig['name']} (Kopya)",
                "sku": new_sku,
                "barcode": "",
                "brand": orig["brand"],
                "description": orig["description"],
                "main_image_url": orig["main_image_url"],
                "purchase_cost": orig["purchase_cost"],
                "wholesale_price": orig["wholesale_price"],
                "min_order_qty": orig["min_order_qty"],
                "max_order_qty": orig["max_order_qty"],
                "low_stock_threshold": orig["low_stock_threshold"],
                "status": "draft",
                "is_featured": False,
                "initial_stock": 0,
                "variants": variants,
            },
        )

    def bulk_update_prices(self, auth: AuthContext, product_ids: list[str], mode: str, value: str) -> dict:
        """Update wholesale prices across selected products using exact Decimal math."""
        val = to_decimal(value)
        updated = 0
        now = now_iso()
        with self.db.transaction() as conn:
            for pid in product_ids:
                row = conn.execute("SELECT wholesale_price FROM products WHERE id = ?", (pid,)).fetchone()
                if not row:
                    continue
                old_p = to_decimal(row["wholesale_price"])
                if mode == "percent_increase":
                    new_p = (old_p * (Decimal("1") + val / Decimal("100"))).quantize(Decimal("0.01"))
                elif mode == "percent_decrease":
                    new_p = max(Decimal("0.00"), (old_p * (Decimal("1") - val / Decimal("100"))).quantize(Decimal("0.01")))
                elif mode == "fixed_add":
                    new_p = max(Decimal("0.00"), old_p + val)
                elif mode == "set_exact":
                    new_p = max(Decimal("0.00"), val)
                else:
                    raise ValueError("Geçersiz toplu fiyat güncelleme modu.")

                conn.execute("UPDATE products SET wholesale_price = ?, updated_at = ? WHERE id = ?", (money_str(new_p), now, pid))
                record_audit_log(
                    conn,
                    actor_profile_id=auth.profile_id,
                    actor_email=auth.email,
                    action="PRODUCT_PRICE_CHANGED",
                    entity_type="product",
                    entity_id=pid,
                    old_data={"wholesale_price": money_str(old_p)},
                    new_data={"wholesale_price": money_str(new_p), "bulk_mode": mode},
                )
                updated += 1
        return {"updated_count": updated}

    def import_products_csv(self, auth: AuthContext, csv_text: str) -> dict:
        reader = csv.DictReader(io.StringIO(csv_text.strip()))
        created = 0
        errors = []
        with self.db.read() as conn:
            cats = {c["name"].lower(): c["id"] for c in conn.execute("SELECT id, name FROM categories").fetchall()}
            default_cat = next(iter(cats.values()), "")
        for idx, row in enumerate(reader, start=2):
            try:
                cat_name = str(row.get("kategori", row.get("category", ""))).strip().lower()
                cid = cats.get(cat_name, default_cat)
                self.create_product(
                    auth,
                    {
                        "category_id": cid,
                        "name": row.get("urun_adi", row.get("name", "")),
                        "sku": row.get("sku", ""),
                        "barcode": row.get("barkod", row.get("barcode", "")),
                        "brand": row.get("marka", row.get("brand", "Genel")),
                        "description": row.get("aciklama", row.get("description", "")),
                        "purchase_cost": row.get("alis_maliyeti", row.get("purchase_cost", "0")),
                        "wholesale_price": row.get("toptan_fiyat", row.get("wholesale_price", "0")),
                        "initial_stock": int(row.get("stok", row.get("stock", 0)) or 0),
                        "min_order_qty": int(row.get("min_adet", 1) or 1),
                        "max_order_qty": int(row.get("max_adet", 1000) or 1000),
                    },
                )
                created += 1
            except Exception as exc:
                errors.append(f"Satır {idx}: {exc}")
        return {"created": created, "errors": errors}

    def export_products_csv(self, include_costs: bool) -> str:
        res = self.list_admin_products(include_costs=include_costs, page=1, page_size=200)
        buf = io.StringIO()
        headers = ["SKU", "Barkod", "Ürün Adı", "Kategori", "Marka", "Toptan Fiyat (TRY)", "Mevcut Stok", "Durum"]
        if include_costs:
            headers.extend(["Alış Maliyeti (TRY)", "Birim Brüt Kâr (TRY)", "Kâr Marjı (%)"])
        writer = csv.writer(buf)
        writer.writerow(headers)
        for item in res["items"]:
            row = [
                item["sku"], item["barcode"], item["name"], item["category_name"],
                item["brand"], item["wholesale_price"], item["current_stock"], item["status"],
            ]
            if include_costs:
                row.extend([item["purchase_cost"], item["unit_gross_profit"], item["profit_margin_pct"]])
            writer.writerow(row)
        return buf.getvalue()
