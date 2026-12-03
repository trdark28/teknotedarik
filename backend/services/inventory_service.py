"""Warehouse-aware inventory management, stock movements, alerts, and private purchasing."""

from __future__ import annotations

from decimal import Decimal

from ..config import current_year_istanbul, money_str, new_uuid, now_iso, to_decimal, today_istanbul_str
from ..database import DatabaseManager
from ..security import AuthContext
from .audit_service import notify_staff_with_permission, record_audit_log


class InventoryService:
    """Centralized inventory, warehouse, stock movement, and private supplier purchasing service."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    # ------------------------------------------------------------------
    # Warehouses (Multi-warehouse ready from day 1)
    # ------------------------------------------------------------------
    def list_warehouses(self) -> list[dict]:
        with self.db.read() as conn:
            rows = conn.execute(
                """SELECT w.*,
                          COALESCE(SUM(i.current_stock), 0) AS total_units,
                          COALESCE(SUM(i.reserved_stock), 0) AS reserved_units
                   FROM warehouses w
                   LEFT JOIN inventory i ON i.warehouse_id = w.id
                   GROUP BY w.id
                   ORDER BY w.is_default DESC, w.name ASC"""
            ).fetchall()
            return [dict(r) for r in rows]

    def create_warehouse(self, auth: AuthContext, payload: dict) -> dict:
        name = str(payload.get("name", "")).strip()
        code = str(payload.get("code", "")).strip().upper()
        if not name or not code:
            raise ValueError("Depo kodu ve adı zorunludur.")
        now = now_iso()
        wid = new_uuid()
        with self.db.transaction() as conn:
            if conn.execute("SELECT 1 FROM warehouses WHERE code = ?", (code,)).fetchone():
                raise ValueError("Bu depo kodu zaten kullanımda.")
            conn.execute(
                """INSERT INTO warehouses (id, code, name, city, address, branch_name, is_default, is_active, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, 0, 1, ?, ?)""",
                (
                    wid, code, name,
                    str(payload.get("city", "İstanbul")).strip(),
                    str(payload.get("address", "")).strip(),
                    str(payload.get("branch_name", "")).strip(),
                    now, now,
                ),
            )
            # Initialize zero-stock inventory rows for active products so warehouse reports stay consistent
            products = conn.execute("SELECT id, purchase_cost FROM products").fetchall()
            for p in products:
                conn.execute(
                    """INSERT OR IGNORE INTO inventory (
                        id, product_id, warehouse_id, current_stock, incoming_stock, outgoing_stock,
                        reserved_stock, damaged_stock, returned_stock, weighted_avg_cost, updated_at
                    ) VALUES (?, ?, ?, 0, 0, 0, 0, 0, 0, ?, ?)""",
                    (new_uuid(), p["id"], wid, p["purchase_cost"], now),
                )
            record_audit_log(
                conn,
                actor_profile_id=auth.profile_id,
                actor_email=auth.email,
                action="WAREHOUSE_CREATED",
                entity_type="warehouse",
                entity_id=wid,
                new_data={"code": code, "name": name},
            )
            return dict(conn.execute("SELECT * FROM warehouses WHERE id = ?", (wid,)).fetchone())

    def transfer_warehouse_stock(
        self, auth: AuthContext, *, product_id: str, from_warehouse_id: str, to_warehouse_id: str, quantity: int, explanation: str = ""
    ) -> dict:
        if quantity <= 0 or from_warehouse_id == to_warehouse_id:
            raise ValueError("Geçerli miktar ve farklı kaynak/hedef depolar seçiniz.")
        now = now_iso()
        with self.db.transaction() as conn:
            src = conn.execute(
                "SELECT * FROM inventory WHERE product_id = ? AND warehouse_id = ?",
                (product_id, from_warehouse_id),
            ).fetchone()
            if not src or (src["current_stock"] - src["reserved_stock"]) < quantity:
                raise ValueError("Kaynak depoda yeterli kullanılabilir stok yok.")
            dst = conn.execute(
                "SELECT * FROM inventory WHERE product_id = ? AND warehouse_id = ?",
                (product_id, to_warehouse_id),
            ).fetchone()
            if not dst:
                dst_id = new_uuid()
                conn.execute(
                    """INSERT INTO inventory (
                        id, product_id, warehouse_id, current_stock, incoming_stock, outgoing_stock,
                        reserved_stock, damaged_stock, returned_stock, weighted_avg_cost, updated_at
                    ) VALUES (?, ?, ?, 0, 0, 0, 0, 0, 0, ?, ?)""",
                    (dst_id, product_id, to_warehouse_id, src["weighted_avg_cost"], now),
                )
                dst_before = 0
            else:
                dst_before = dst["current_stock"]

            src_before = src["current_stock"]
            conn.execute(
                "UPDATE inventory SET current_stock = current_stock - ?, updated_at = ? WHERE id = ?",
                (quantity, now, src["id"]),
            )
            conn.execute(
                "UPDATE inventory SET current_stock = current_stock + ?, updated_at = ? WHERE product_id = ? AND warehouse_id = ?",
                (quantity, now, product_id, to_warehouse_id),
            )
            note = explanation.strip() or "Depolar arası stok transferi"
            conn.execute(
                """INSERT INTO stock_movements (
                    id, product_id, warehouse_id, movement_type, quantity, unit_cost,
                    stock_before, stock_after, reference_type, reference_id, admin_profile_id, explanation, created_at
                ) VALUES (?, ?, ?, 'inventory_correction', ?, ?, ?, ?, 'warehouse_transfer', ?, ?, ?, ?)""",
                (new_uuid(), product_id, from_warehouse_id, -quantity, src["weighted_avg_cost"], src_before, src_before - quantity, to_warehouse_id, auth.profile_id, f"Çıkış: {note}", now),
            )
            conn.execute(
                """INSERT INTO stock_movements (
                    id, product_id, warehouse_id, movement_type, quantity, unit_cost,
                    stock_before, stock_after, reference_type, reference_id, admin_profile_id, explanation, created_at
                ) VALUES (?, ?, ?, 'inventory_correction', ?, ?, ?, ?, 'warehouse_transfer', ?, ?, ?, ?)""",
                (new_uuid(), product_id, to_warehouse_id, quantity, src["weighted_avg_cost"], dst_before, dst_before + quantity, from_warehouse_id, auth.profile_id, f"Giriş: {note}", now),
            )
            return {"transferred": quantity}

    # ------------------------------------------------------------------
    # Inventory Snapshot, Alerts & Movements
    # ------------------------------------------------------------------
    def list_inventory(self, warehouse_id: str = "", low_stock_only: bool = False, include_costs: bool = False) -> list[dict]:
        with self.db.read() as conn:
            sql = """
                SELECT i.*, (i.current_stock - i.reserved_stock) AS available_stock,
                       p.name AS product_name, p.sku, p.brand, p.low_stock_threshold,
                       p.wholesale_price, p.purchase_cost, p.status AS product_status,
                       w.name AS warehouse_name, w.code AS warehouse_code
                FROM inventory i
                JOIN products p ON p.id = i.product_id
                JOIN warehouses w ON w.id = i.warehouse_id
                WHERE 1=1
            """
            params: list = []
            if warehouse_id:
                sql += " AND i.warehouse_id = ?"
                params.append(warehouse_id)
            if low_stock_only:
                sql += " AND (i.current_stock - i.reserved_stock) <= p.low_stock_threshold AND p.status = 'active'"
            sql += " ORDER BY (i.current_stock - i.reserved_stock) ASC, p.name ASC"
            rows = conn.execute(sql, params).fetchall()
            out = []
            for r in rows:
                d = {
                    "id": r["id"],
                    "product_id": r["product_id"],
                    "product_name": r["product_name"],
                    "sku": r["sku"],
                    "brand": r["brand"],
                    "warehouse_id": r["warehouse_id"],
                    "warehouse_name": r["warehouse_name"],
                    "warehouse_code": r["warehouse_code"],
                    "current_stock": r["current_stock"],
                    "incoming_stock": r["incoming_stock"],
                    "outgoing_stock": r["outgoing_stock"],
                    "reserved_stock": r["reserved_stock"],
                    "available_stock": r["available_stock"],
                    "damaged_stock": r["damaged_stock"],
                    "returned_stock": r["returned_stock"],
                    "low_stock_threshold": r["low_stock_threshold"],
                    "is_low_stock": r["available_stock"] <= r["low_stock_threshold"],
                    "wholesale_price": r["wholesale_price"],
                    "product_status": r["product_status"],
                    "updated_at": r["updated_at"],
                }
                if include_costs:
                    wac = to_decimal(r["weighted_avg_cost"] or r["purchase_cost"])
                    d["weighted_avg_cost"] = money_str(wac)
                    d["inventory_value"] = money_str(wac * max(0, r["current_stock"]))
                out.append(d)
            return out

    def adjust_stock(self, auth: AuthContext, payload: dict) -> dict:
        product_id = str(payload.get("product_id", "")).strip()
        warehouse_id = str(payload.get("warehouse_id", "")).strip()
        movement_type = str(payload.get("movement_type", "")).strip()
        quantity = int(payload.get("quantity", 0) or 0)
        explanation = str(payload.get("explanation", "")).strip()

        allowed = {"manual_increase", "manual_decrease", "damaged_stock", "inventory_correction"}
        if movement_type not in allowed:
            raise ValueError("Geçersiz stok hareket tipi.")
        if quantity == 0:
            raise ValueError("Miktar sıfır olamaz.")
        if not explanation:
            raise ValueError("Stok hareketi açıklaması zorunludur.")

        now = now_iso()
        with self.db.transaction() as conn:
            if not warehouse_id:
                wh = conn.execute("SELECT id FROM warehouses WHERE is_default = 1").fetchone()
                warehouse_id = wh["id"]

            prod = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
            if not prod:
                raise LookupError("Ürün bulunamadı.")

            inv = conn.execute(
                "SELECT * FROM inventory WHERE product_id = ? AND warehouse_id = ?",
                (product_id, warehouse_id),
            ).fetchone()
            if not inv:
                raise LookupError("Depo stok kaydı bulunamadı.")

            delta = abs(quantity) if movement_type == "manual_increase" else (-abs(quantity) if movement_type in ("manual_decrease", "damaged_stock") else quantity)
            before = inv["current_stock"]
            after = before + delta
            available_after = after - inv["reserved_stock"]

            if available_after < 0:
                if not (prod["allow_negative_stock"] and auth.has_permission("inventory.allow_negative")):
                    raise ValueError(
                        f"Negatif stok engellendi. Mevcut kullanılabilir stok: {before - inv['reserved_stock']}, istenen düşüş: {abs(delta)}"
                    )

            damaged_delta = abs(quantity) if movement_type == "damaged_stock" else 0
            conn.execute(
                """UPDATE inventory
                   SET current_stock = ?, damaged_stock = damaged_stock + ?, updated_at = ?
                   WHERE id = ?""",
                (after, damaged_delta, now, inv["id"]),
            )
            conn.execute(
                """INSERT INTO stock_movements (
                    id, product_id, warehouse_id, movement_type, quantity, unit_cost,
                    stock_before, stock_after, reference_type, reference_id, admin_profile_id, explanation, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'manual', ?, ?, ?, ?)""",
                (new_uuid(), product_id, warehouse_id, movement_type, delta, inv["weighted_avg_cost"], before, after, inv["id"], auth.profile_id, explanation, now),
            )
            if available_after <= prod["low_stock_threshold"]:
                notify_staff_with_permission(
                    conn,
                    permission_code="inventory.view",
                    event_type="low_stock",
                    title="Düşük Stok Uyarısı",
                    message=f"{prod['name']} ({prod['sku']}) kritik stok seviyesinde: {available_after} adet kaldı.",
                    link_url="#admin-inventory",
                )
            record_audit_log(
                conn,
                actor_profile_id=auth.profile_id,
                actor_email=auth.email,
                action="STOCK_ADJUSTED",
                entity_type="inventory",
                entity_id=inv["id"],
                old_data={"current_stock": before, "product_id": product_id},
                new_data={"current_stock": after, "movement_type": movement_type, "explanation": explanation},
            )
        return self.list_inventory(warehouse_id=warehouse_id, include_costs=auth.has_permission("products.view_cost"))

    def list_stock_movements(self, product_id: str = "", limit: int = 100) -> list[dict]:
        with self.db.read() as conn:
            sql = """
                SELECT sm.*, p.name AS product_name, p.sku, w.name AS warehouse_name,
                       COALESCE(pr.first_name || ' ' || pr.last_name, 'Sistem') AS admin_name
                FROM stock_movements sm
                JOIN products p ON p.id = sm.product_id
                JOIN warehouses w ON w.id = sm.warehouse_id
                LEFT JOIN profiles pr ON pr.id = sm.admin_profile_id
                WHERE 1=1
            """
            params: list = []
            if product_id:
                sql += " AND sm.product_id = ?"
                params.append(product_id)
            sql += " ORDER BY sm.created_at DESC LIMIT ?"
            params.append(limit)
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    # ------------------------------------------------------------------
    # Private Suppliers & Product Purchasing (STRICTLY ADMIN INTERNAL)
    # ------------------------------------------------------------------
    def list_suppliers(self) -> list[dict]:
        with self.db.read() as conn:
            rows = conn.execute(
                """SELECT s.*,
                          COUNT(ip.id) AS purchase_count,
                          COALESCE(SUM(CAST(ip.total_cost AS REAL)), 0) AS total_purchased
                   FROM private_suppliers s
                   LEFT JOIN inventory_purchases ip ON ip.supplier_id = s.id
                   GROUP BY s.id
                   ORDER BY s.supplier_name ASC"""
            ).fetchall()
            return [dict(r) for r in rows]

    def create_supplier(self, auth: AuthContext, payload: dict) -> dict:
        name = str(payload.get("supplier_name", "")).strip()
        if not name:
            raise ValueError("Tedarikçi adı zorunludur.")
        now = now_iso()
        sid = new_uuid()
        with self.db.transaction() as conn:
            conn.execute(
                """INSERT INTO private_suppliers (
                    id, supplier_name, contact_person, phone, email, address, tax_number, notes, is_active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)""",
                (
                    sid, name,
                    str(payload.get("contact_person", "")).strip(),
                    str(payload.get("phone", "")).strip(),
                    str(payload.get("email", "")).strip(),
                    str(payload.get("address", "")).strip(),
                    str(payload.get("tax_number", "")).strip(),
                    str(payload.get("notes", "")).strip(),
                    now, now,
                ),
            )
            record_audit_log(
                conn,
                actor_profile_id=auth.profile_id,
                actor_email=auth.email,
                action="SUPPLIER_CREATED",
                entity_type="private_supplier",
                entity_id=sid,
                new_data={"supplier_name": name},
            )
            return dict(conn.execute("SELECT * FROM private_suppliers WHERE id = ?", (sid,)).fetchone())

    def record_purchase(self, auth: AuthContext, payload: dict) -> dict:
        supplier_id = str(payload.get("supplier_id", "")).strip()
        items = payload.get("items") or []
        if not supplier_id or not items:
            raise ValueError("Tedarikçi ve en az bir alım kalemi gereklidir.")

        purchase_date = str(payload.get("purchase_date") or today_istanbul_str()).strip()
        invoice_ref = str(payload.get("invoice_reference", "")).strip()
        payment_status = str(payload.get("payment_status", "unpaid")).strip()
        if payment_status not in ("unpaid", "partial", "paid"):
            raise ValueError("Geçersiz tedarikçi ödeme durumu.")

        now = now_iso()
        pid = new_uuid()
        with self.db.transaction() as conn:
            if not conn.execute("SELECT 1 FROM private_suppliers WHERE id = ?", (supplier_id,)).fetchone():
                raise LookupError("Özel tedarikçi kaydı bulunamadı.")

            warehouse_id = str(payload.get("warehouse_id", "")).strip()
            if not warehouse_id:
                wh = conn.execute("SELECT id FROM warehouses WHERE is_default = 1").fetchone()
                warehouse_id = wh["id"]

            year = current_year_istanbul()
            seq = conn.execute(
                "SELECT COUNT(*) AS c FROM inventory_purchases WHERE purchase_number LIKE ?",
                (f"ALM-{year}-%",),
            ).fetchone()["c"] + 1
            purchase_number = f"ALM-{year}-{seq:06d}"

            total_cost = Decimal("0.00")
            conn.execute(
                """INSERT INTO inventory_purchases (
                    id, supplier_id, warehouse_id, purchase_number, invoice_reference, purchase_date,
                    total_cost, currency, payment_status, paid_amount, notes, created_by, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, '0.00', 'TRY', ?, ?, ?, ?, ?, ?)""",
                (
                    pid, supplier_id, warehouse_id, purchase_number, invoice_ref, purchase_date,
                    payment_status, money_str(payload.get("paid_amount", "0.00")),
                    str(payload.get("notes", "")).strip(), auth.profile_id, now, now,
                ),
            )

            for item in items:
                prod_id = str(item.get("product_id", "")).strip()
                qty = int(item.get("quantity", 0) or 0)
                unit_cost = to_decimal(item.get("unit_purchase_cost", "0.00"))
                if qty <= 0 or unit_cost < 0:
                    raise ValueError("Alım adedi pozitif, birim maliyet sıfır veya pozitif olmalıdır.")

                prod = conn.execute("SELECT * FROM products WHERE id = ?", (prod_id,)).fetchone()
                if not prod:
                    raise LookupError(f"Ürün bulunamadı: {prod_id}")

                inv = conn.execute(
                    "SELECT * FROM inventory WHERE product_id = ? AND warehouse_id = ?",
                    (prod_id, warehouse_id),
                ).fetchone()
                if not inv:
                    inv_id = new_uuid()
                    conn.execute(
                        """INSERT INTO inventory (
                            id, product_id, warehouse_id, current_stock, incoming_stock, outgoing_stock,
                            reserved_stock, damaged_stock, returned_stock, weighted_avg_cost, updated_at
                        ) VALUES (?, ?, ?, 0, 0, 0, 0, 0, 0, '0.00', ?)""",
                        (inv_id, prod_id, warehouse_id, now),
                    )
                    old_stock = 0
                    old_wac = Decimal("0.00")
                else:
                    inv_id = inv["id"]
                    old_stock = max(0, int(inv["current_stock"]))
                    old_wac = to_decimal(inv["weighted_avg_cost"] or prod["purchase_cost"])

                # Weighted Average Cost (Ağırlıklı Ortalama Maliyet) calculation using Decimal
                new_stock = int(inv["current_stock"] if inv else 0) + qty
                if (old_stock + qty) > 0:
                    new_wac = (((Decimal(old_stock) * old_wac) + (Decimal(qty) * unit_cost)) / Decimal(old_stock + qty)).quantize(Decimal("0.01"))
                else:
                    new_wac = unit_cost

                line_total = (unit_cost * Decimal(qty)).quantize(Decimal("0.01"))
                total_cost += line_total

                conn.execute(
                    """INSERT INTO purchase_items (
                        id, purchase_id, product_id, quantity, remaining_fifo_qty, unit_purchase_cost, line_total_cost, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (new_uuid(), pid, prod_id, qty, qty, money_str(unit_cost), money_str(line_total), now),
                )

                conn.execute(
                    """UPDATE inventory
                       SET current_stock = ?, incoming_stock = incoming_stock + ?, weighted_avg_cost = ?, updated_at = ?
                       WHERE id = ?""",
                    (new_stock, qty, money_str(new_wac), now, inv_id),
                )
                # Update product's active purchase_cost to weighted average (or latest cost depending on setting)
                costing_row = conn.execute("SELECT setting_value FROM company_settings WHERE setting_key = 'costing_method'").fetchone()
                costing_method = "weighted_average"
                if costing_row:
                    try:
                        import json
                        costing_method = json.loads(costing_row["setting_value"])
                    except Exception:
                        pass
                effective_cost = new_wac if costing_method == "weighted_average" else unit_cost
                conn.execute(
                    "UPDATE products SET purchase_cost = ?, updated_at = ? WHERE id = ?",
                    (money_str(effective_cost), now, prod_id),
                )
                conn.execute(
                    """INSERT INTO stock_movements (
                        id, product_id, warehouse_id, movement_type, quantity, unit_cost,
                        stock_before, stock_after, reference_type, reference_id, admin_profile_id, explanation, created_at
                    ) VALUES (?, ?, ?, 'purchase_received', ?, ?, ?, ?, 'purchase', ?, ?, ?, ?)""",
                    (
                        new_uuid(), prod_id, warehouse_id, qty, money_str(unit_cost),
                        old_stock, new_stock, pid, auth.profile_id,
                        f"Ürün alımı: {purchase_number} (Fatura: {invoice_ref or '-'})", now,
                    ),
                )

            paid_amt = total_cost if payment_status == "paid" else to_decimal(payload.get("paid_amount", "0.00"))
            conn.execute(
                "UPDATE inventory_purchases SET total_cost = ?, paid_amount = ?, updated_at = ? WHERE id = ?",
                (money_str(total_cost), money_str(paid_amt), now, pid),
            )
            conn.execute(
                """INSERT INTO accounting_transactions (
                    id, transaction_type, direction, amount, currency, transaction_date,
                    reference_type, reference_id, description, created_by, created_at
                ) VALUES (?, 'inventory_purchase', 'debit', ?, 'TRY', ?, 'purchase', ?, ?, ?, ?)""",
                (new_uuid(), money_str(total_cost), purchase_date, pid, f"Stok Alımı - {purchase_number}", auth.profile_id, now),
            )
            record_audit_log(
                conn,
                actor_profile_id=auth.profile_id,
                actor_email=auth.email,
                action="PURCHASE_RECORDED",
                entity_type="inventory_purchase",
                entity_id=pid,
                new_data={"purchase_number": purchase_number, "total_cost": money_str(total_cost)},
            )
        return self.list_purchases()[0]

    def list_purchases(self) -> list[dict]:
        with self.db.read() as conn:
            rows = conn.execute(
                """SELECT ip.*, ps.supplier_name, w.name AS warehouse_name,
                          pr.first_name || ' ' || pr.last_name AS created_by_name
                   FROM inventory_purchases ip
                   JOIN private_suppliers ps ON ps.id = ip.supplier_id
                   JOIN warehouses w ON w.id = ip.warehouse_id
                   JOIN profiles pr ON pr.id = ip.created_by
                   ORDER BY ip.created_at DESC"""
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                items = [
                    dict(it)
                    for it in conn.execute(
                        """SELECT pi.*, p.name AS product_name, p.sku
                           FROM purchase_items pi
                           JOIN products p ON p.id = pi.product_id
                           WHERE pi.purchase_id = ?""",
                        (r["id"],),
                    ).fetchall()
                ]
                d["items"] = items
                out.append(d)
            return out
