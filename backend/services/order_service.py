"""B2B Order lifecycle, stock reservation, in-person delivery, and historical profit snapshots."""

from __future__ import annotations

import json
from decimal import Decimal

from ..config import current_year_istanbul, money_str, new_uuid, now_iso, to_decimal, today_istanbul_str
from ..database import DatabaseManager
from ..security import AuthContext
from .audit_service import create_notification, notify_staff_with_permission, record_audit_log


VALID_ORDER_STATUSES = {
    "new",
    "confirmed",
    "preparing",
    "ready_for_pickup",
    "meeting_scheduled",
    "delivered",
    "cancelled",
    "return_requested",
    "returned",
}

ORDER_STATUS_LABELS_TR = {
    "new": "Yeni Sipariş",
    "confirmed": "Onaylandı",
    "preparing": "Hazırlanıyor",
    "ready_for_pickup": "Teslim Alınmaya Hazır",
    "meeting_scheduled": "Teslimat Randevusu Planlandı",
    "delivered": "Teslim Edildi",
    "cancelled": "İptal Edildi",
    "return_requested": "İade Talebi Oluşturuldu",
    "returned": "İade Tamamlandı",
}


class OrderService:
    """Handles B2B orders, stock reservations, in-person delivery, cancellations, and returns."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def _next_order_number(self, conn) -> str:
        year = current_year_istanbul()
        prefix = f"TT-{year}-"
        row = conn.execute(
            "SELECT order_number FROM orders WHERE order_number LIKE ? ORDER BY order_number DESC LIMIT 1",
            (f"{prefix}%",),
        ).fetchone()
        if not row:
            seq = 1
        else:
            try:
                seq = int(row["order_number"].split("-")[-1]) + 1
            except Exception:
                seq = 1
        return f"{prefix}{seq:06d}"

    def submit_order(self, auth: AuthContext, payload: dict) -> dict:
        if auth.is_staff or not auth.business_id:
            raise PermissionError("Sipariş yalnızca bayi/dükkân hesapları tarafından oluşturulabilir.")
        if auth.business_status != "approved":
            raise PermissionError("Hesabınız henüz onaylanmadı veya askıda. Yalnızca onaylı bayiler sipariş verebilir.")

        items = payload.get("items") or []
        if not isinstance(items, list) or len(items) == 0:
            raise ValueError("Sipariş sepeti boş olamaz.")

        customer_note = str(payload.get("customer_note", "")).strip()
        now = now_iso()
        oid = new_uuid()

        with self.db.transaction() as conn:
            biz = conn.execute("SELECT * FROM businesses WHERE id = ?", (auth.business_id,)).fetchone()
            if not biz or biz["status"] != "approved":
                raise PermissionError("Bayi onay durumu sipariş oluşturmaya uygun değil.")

            wh_id = str(payload.get("warehouse_id", "")).strip()
            if not wh_id:
                wh = conn.execute("SELECT id FROM warehouses WHERE is_default = 1").fetchone()
                if not wh:
                    raise RuntimeError("Varsayılan depo bulunamadı.")
                wh_id = wh["id"]

            pickup_setting = conn.execute(
                "SELECT setting_value FROM company_settings WHERE setting_key = 'default_pickup_location'"
            ).fetchone()
            default_pickup = "TeknoTedarik Merkez Depo"
            if pickup_setting:
                try:
                    default_pickup = json.loads(pickup_setting["setting_value"])
                except Exception:
                    pass

            costing_row = conn.execute(
                "SELECT setting_value FROM company_settings WHERE setting_key = 'costing_method'"
            ).fetchone()
            costing_method = "weighted_average"
            if costing_row:
                try:
                    costing_method = json.loads(costing_row["setting_value"])
                except Exception:
                    pass

            order_number = self._next_order_number(conn)
            conn.execute(
                """INSERT INTO orders (
                    id, order_number, business_id, warehouse_id, status, currency,
                    subtotal, discount_total, total_amount, total_cost_snapshot, gross_profit_snapshot,
                    paid_amount, customer_note, internal_admin_note, stock_reserved, stock_deducted,
                    accounting_posted, created_at, updated_at
                ) VALUES (?, ?, ?, ?, 'new', 'TRY', '0.00', '0.00', '0.00', '0.00', '0.00', '0.00', ?, '', 1, 0, 0, ?, ?)""",
                (oid, order_number, auth.business_id, wh_id, customer_note, now, now),
            )

            subtotal = Decimal("0.00")
            total_cost = Decimal("0.00")

            merged: dict[tuple[str, str], int] = {}
            for raw_item in items:
                pid = str(raw_item.get("product_id", "")).strip()
                vid = str(raw_item.get("variant_id") or "").strip()
                qty = int(raw_item.get("quantity", 0) or 0)
                if not pid or qty <= 0:
                    raise ValueError("Geçersiz ürün veya sipariş adedi.")
                merged[(pid, vid)] = merged.get((pid, vid), 0) + qty

            for (pid, vid), qty in merged.items():
                prod = conn.execute("SELECT * FROM products WHERE id = ? AND status = 'active'", (pid,)).fetchone()
                if not prod:
                    raise LookupError("Sepetteki ürün bulunamadı veya satışa kapalı.")

                if qty < prod["min_order_qty"]:
                    raise ValueError(f"{prod['name']} için minimum sipariş adedi {prod['min_order_qty']} adettir.")
                if qty > prod["max_order_qty"]:
                    raise ValueError(f"{prod['name']} için maksimum sipariş adedi {prod['max_order_qty']} adettir.")

                inv = conn.execute(
                    "SELECT * FROM inventory WHERE product_id = ? AND warehouse_id = ?",
                    (pid, wh_id),
                ).fetchone()
                avail = (inv["current_stock"] - inv["reserved_stock"]) if inv else 0
                if not inv or (avail < qty and not prod["allow_negative_stock"]):
                    raise ValueError(f"Yetersiz stok: {prod['name']} (Kullanılabilir: {max(0, avail)}, İstenen: {qty})")

                unit_price = to_decimal(prod["wholesale_price"])
                unit_cost = to_decimal(inv["weighted_avg_cost"] or prod["purchase_cost"])
                variant_label = ""
                variant_id_val = None

                if vid:
                    vrow = conn.execute(
                        "SELECT * FROM product_variants WHERE id = ? AND product_id = ? AND is_active = 1",
                        (vid, pid),
                    ).fetchone()
                    if vrow:
                        variant_id_val = vrow["id"]
                        parts = [vrow["color"], vrow["size"], vrow["model"], vrow["connector_type"], vrow["capacity"]]
                        variant_label = " / ".join([p for p in parts if p])
                        if vrow["price_override"] not in (None, ""):
                            unit_price = to_decimal(vrow["price_override"])
                        if vrow["cost_override"] not in (None, ""):
                            unit_cost = to_decimal(vrow["cost_override"])

                if costing_method == "fifo":
                    fifo_batches = conn.execute(
                        """SELECT id, remaining_fifo_qty, unit_purchase_cost
                           FROM purchase_items
                           WHERE product_id = ? AND remaining_fifo_qty > 0
                           ORDER BY created_at ASC""",
                        (pid,),
                    ).fetchall()
                    if fifo_batches:
                        rem = qty
                        fifo_cost_acc = Decimal("0.00")
                        for b in fifo_batches:
                            if rem <= 0:
                                break
                            take = min(rem, b["remaining_fifo_qty"])
                            fifo_cost_acc += Decimal(take) * to_decimal(b["unit_purchase_cost"])
                            rem -= take
                            conn.execute(
                                "UPDATE purchase_items SET remaining_fifo_qty = remaining_fifo_qty - ? WHERE id = ?",
                                (take, b["id"]),
                            )
                        if rem > 0:
                            fifo_cost_acc += Decimal(rem) * unit_cost
                        unit_cost = (fifo_cost_acc / Decimal(qty)).quantize(Decimal("0.01"))

                line_total = (unit_price * Decimal(qty)).quantize(Decimal("0.01"))
                line_cost = (unit_cost * Decimal(qty)).quantize(Decimal("0.01"))
                line_profit = (line_total - line_cost).quantize(Decimal("0.01"))

                conn.execute(
                    """UPDATE inventory
                       SET reserved_stock = reserved_stock + ?, outgoing_stock = outgoing_stock + ?, updated_at = ?
                       WHERE id = ?""",
                    (qty, qty, now, inv["id"]),
                )

                conn.execute(
                    """INSERT INTO order_items (
                        id, order_id, product_id, variant_id, product_name_snapshot, sku_snapshot,
                        variant_label_snapshot, quantity, unit_price_snapshot, unit_cost_snapshot,
                        line_total, line_cost_snapshot, line_gross_profit_snapshot, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        new_uuid(), oid, pid, variant_id_val, prod["name"], prod["sku"], variant_label,
                        qty, money_str(unit_price), money_str(unit_cost),
                        money_str(line_total), money_str(line_cost), money_str(line_profit), now,
                    ),
                )
                subtotal += line_total
                total_cost += line_cost

            gross_profit = (subtotal - total_cost).quantize(Decimal("0.01"))
            conn.execute(
                """UPDATE orders
                   SET subtotal = ?, total_amount = ?, total_cost_snapshot = ?, gross_profit_snapshot = ?, updated_at = ?
                   WHERE id = ?""",
                (money_str(subtotal), money_str(subtotal), money_str(total_cost), money_str(gross_profit), now, oid),
            )
            conn.execute(
                """INSERT INTO deliveries (
                    id, order_id, delivery_method, pickup_location, status, created_at, updated_at
                ) VALUES (?, ?, 'in_person_pickup', ?, 'pending', ?, ?)""",
                (new_uuid(), oid, default_pickup, now, now),
            )
            notify_staff_with_permission(
                conn,
                permission_code="orders.manage",
                event_type="new_order",
                title=f"Yeni Sipariş: {order_number}",
                message=f"{biz['shop_name']} tarafından {money_str(subtotal)} ₺ tutarında yeni sipariş oluşturuldu.",
                link_url="#admin-orders",
            )
            record_audit_log(
                conn,
                actor_profile_id=auth.profile_id,
                actor_email=auth.email,
                action="ORDER_SUBMITTED",
                entity_type="order",
                entity_id=oid,
                new_data={"order_number": order_number, "total_amount": money_str(subtotal)},
            )

        return self.get_customer_order(auth, oid)

    def _sanitize_order_for_customer(self, conn, row) -> dict:
        items = [
            {
                "id": it["id"],
                "product_id": it["product_id"],
                "product_name": it["product_name_snapshot"],
                "sku": it["sku_snapshot"],
                "variant_label": it["variant_label_snapshot"],
                "quantity": it["quantity"],
                "unit_price": it["unit_price_snapshot"],
                "line_total": it["line_total"],
            }
            for it in conn.execute("SELECT * FROM order_items WHERE order_id = ?", (row["id"],)).fetchall()
        ]
        delivery = conn.execute(
            """SELECT d.delivery_method, d.pickup_location, d.meeting_date, d.meeting_time,
                      d.delivery_instructions, d.status, d.confirmed_at, d.delivery_notes,
                      COALESCE(p.first_name || ' ' || p.last_name, '') AS assigned_employee_name
               FROM deliveries d
               LEFT JOIN profiles p ON p.id = d.assigned_employee_id
               WHERE d.order_id = ?""",
            (row["id"],),
        ).fetchone()
        remaining = max(Decimal("0.00"), to_decimal(row["total_amount"]) - to_decimal(row["paid_amount"]))
        return {
            "id": row["id"],
            "order_number": row["order_number"],
            "status": row["status"],
            "status_label": ORDER_STATUS_LABELS_TR.get(row["status"], row["status"]),
            "currency": row["currency"],
            "subtotal": row["subtotal"],
            "discount_total": row["discount_total"],
            "total_amount": row["total_amount"],
            "paid_amount": row["paid_amount"],
            "remaining_balance": money_str(remaining),
            "customer_note": row["customer_note"],
            "delivered_at": row["delivered_at"],
            "cancelled_at": row["cancelled_at"],
            "created_at": row["created_at"],
            "items": items,
            "delivery": dict(delivery) if delivery else None,
        }

    def list_customer_orders(self, auth: AuthContext) -> list[dict]:
        if not auth.business_id:
            return []
        with self.db.read() as conn:
            rows = conn.execute(
                "SELECT * FROM orders WHERE business_id = ? ORDER BY created_at DESC",
                (auth.business_id,),
            ).fetchall()
            return [self._sanitize_order_for_customer(conn, r) for r in rows]

    def get_customer_order(self, auth: AuthContext, order_id: str) -> dict:
        if not auth.business_id:
            raise PermissionError("Yetkisiz sipariş erişimi.")
        with self.db.read() as conn:
            row = conn.execute(
                "SELECT * FROM orders WHERE id = ? AND business_id = ?",
                (order_id, auth.business_id),
            ).fetchone()
            if not row:
                raise PermissionError("Sipariş bulunamadı veya bu siparişe erişim yetkiniz yok.")
            return self._sanitize_order_for_customer(conn, row)

    def request_customer_cancellation(self, auth: AuthContext, order_id: str, reason: str = "") -> dict:
        if not auth.business_id:
            raise PermissionError("Yetkisiz işlem.")
        now = now_iso()
        with self.db.transaction() as conn:
            order = conn.execute(
                "SELECT * FROM orders WHERE id = ? AND business_id = ?",
                (order_id, auth.business_id),
            ).fetchone()
            if not order:
                raise PermissionError("Sipariş bulunamadı veya erişim yetkiniz yok.")
            if order["status"] in ("delivered", "cancelled", "returned"):
                raise ValueError("Bu durumdaki sipariş için iptal talebi oluşturulamaz.")

            if order["status"] == "new":
                self._cancel_order_in_tx(conn, order, auth, reason or "Müşteri tarafından iptal edildi")
            else:
                note = (order["customer_note"] + f"\n[İptal Talebi]: {reason or 'Müşteri iptal talep etti'}").strip()
                conn.execute("UPDATE orders SET customer_note = ?, updated_at = ? WHERE id = ?", (note, now, order_id))
                notify_staff_with_permission(
                    conn,
                    permission_code="orders.manage",
                    event_type="cancellation_request",
                    title=f"İptal Talebi: {order['order_number']}",
                    message=f"Bayi sipariş iptal talebi gönderdi. Neden: {reason or 'Belirtilmedi'}",
                    link_url="#admin-orders",
                )
        return self.get_customer_order(auth, order_id)

    def request_customer_return(self, auth: AuthContext, order_id: str, reason: str = "") -> dict:
        if not auth.business_id:
            raise PermissionError("Yetkisiz işlem.")
        now = now_iso()
        with self.db.transaction() as conn:
            order = conn.execute(
                "SELECT * FROM orders WHERE id = ? AND business_id = ?",
                (order_id, auth.business_id),
            ).fetchone()
            if not order:
                raise PermissionError("Sipariş bulunamadı veya erişim yetkiniz yok.")
            if order["status"] != "delivered":
                raise ValueError("Yalnızca teslim edilmiş siparişler için iade talebi açılabilir.")
            note = (order["customer_note"] + f"\n[İade Talebi]: {reason or 'Müşteri iade talebi'}").strip()
            conn.execute(
                "UPDATE orders SET status = 'return_requested', customer_note = ?, updated_at = ? WHERE id = ?",
                (note, now, order_id),
            )
            notify_staff_with_permission(
                conn,
                permission_code="orders.manage",
                event_type="new_return_request",
                title=f"Yeni İade Talebi: {order['order_number']}",
                message=f"Teslim edilen sipariş için iade talebi oluşturuldu. Neden: {reason or '-'}",
                link_url="#admin-orders",
            )
        return self.get_customer_order(auth, order_id)

    def _serialize_order_for_admin(self, conn, row, include_profit: bool) -> dict:
        biz = conn.execute(
            """SELECT b.id, b.shop_name, b.city, b.district, b.shop_address, b.tax_office, b.tax_number,
                      p.first_name, p.last_name, p.email, p.phone
               FROM businesses b JOIN profiles p ON p.id = b.owner_profile_id
               WHERE b.id = ?""",
            (row["business_id"],),
        ).fetchone()
        items = []
        for it in conn.execute("SELECT * FROM order_items WHERE order_id = ?", (row["id"],)).fetchall():
            d = {
                "id": it["id"],
                "product_id": it["product_id"],
                "product_name": it["product_name_snapshot"],
                "sku": it["sku_snapshot"],
                "variant_label": it["variant_label_snapshot"],
                "quantity": it["quantity"],
                "unit_price": it["unit_price_snapshot"],
                "line_total": it["line_total"],
            }
            if include_profit:
                d["unit_cost_snapshot"] = it["unit_cost_snapshot"]
                d["line_cost_snapshot"] = it["line_cost_snapshot"]
                d["line_gross_profit_snapshot"] = it["line_gross_profit_snapshot"]
            items.append(d)

        delivery = conn.execute(
            """SELECT d.*, COALESCE(p.first_name || ' ' || p.last_name, '') AS assigned_employee_name
               FROM deliveries d
               LEFT JOIN profiles p ON p.id = d.assigned_employee_id
               WHERE d.order_id = ?""",
            (row["id"],),
        ).fetchone()

        remaining = max(Decimal("0.00"), to_decimal(row["total_amount"]) - to_decimal(row["paid_amount"]))
        out = {
            "id": row["id"],
            "order_number": row["order_number"],
            "business_id": row["business_id"],
            "warehouse_id": row["warehouse_id"],
            "business": dict(biz) if biz else None,
            "status": row["status"],
            "status_label": ORDER_STATUS_LABELS_TR.get(row["status"], row["status"]),
            "currency": row["currency"],
            "subtotal": row["subtotal"],
            "discount_total": row["discount_total"],
            "total_amount": row["total_amount"],
            "paid_amount": row["paid_amount"],
            "remaining_balance": money_str(remaining),
            "payment_status": "paid" if remaining == 0 and to_decimal(row["total_amount"]) > 0 else ("partial" if to_decimal(row["paid_amount"]) > 0 else "unpaid"),
            "customer_note": row["customer_note"],
            "internal_admin_note": row["internal_admin_note"],
            "stock_reserved": bool(row["stock_reserved"]),
            "stock_deducted": bool(row["stock_deducted"]),
            "accounting_posted": bool(row["accounting_posted"]),
            "delivered_at": row["delivered_at"],
            "cancelled_at": row["cancelled_at"],
            "returned_at": row["returned_at"],
            "created_at": row["created_at"],
            "items": items,
            "delivery": dict(delivery) if delivery else None,
        }
        if include_profit:
            out["total_cost_snapshot"] = row["total_cost_snapshot"]
            out["gross_profit_snapshot"] = row["gross_profit_snapshot"]
        return out

    def list_admin_orders(
        self, auth: AuthContext, *, status: str = "", search: str = "", business_id: str = ""
    ) -> list[dict]:
        include_profit = auth.has_any_permission(("accounting.view", "products.view_cost"))
        with self.db.read() as conn:
            sql = """
                SELECT o.*
                FROM orders o
                JOIN businesses b ON b.id = o.business_id
                WHERE 1=1
            """
            params: list = []
            if status:
                sql += " AND o.status = ?"
                params.append(status)
            if business_id:
                sql += " AND o.business_id = ?"
                params.append(business_id)
            if search.strip():
                q = f"%{search.strip()}%"
                sql += " AND (o.order_number LIKE ? OR b.shop_name LIKE ?)"
                params.extend([q, q])
            sql += " ORDER BY o.created_at DESC"
            rows = conn.execute(sql, params).fetchall()
            return [self._serialize_order_for_admin(conn, r, include_profit) for r in rows]

    def get_admin_order(self, auth: AuthContext, order_id: str) -> dict:
        include_profit = auth.has_any_permission(("accounting.view", "products.view_cost"))
        with self.db.read() as conn:
            row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
            if not row:
                raise LookupError("Sipariş bulunamadı.")
            return self._serialize_order_for_admin(conn, row, include_profit)

    def _cancel_order_in_tx(self, conn, order, auth: AuthContext, reason: str) -> None:
        now = now_iso()
        oid = order["id"]
        if order["status"] in ("cancelled", "returned"):
            return
        if order["status"] == "delivered":
            raise ValueError("Teslim edilmiş sipariş doğrudan iptal edilemez; iade (returned) süreci kullanılmalıdır.")

        items = conn.execute("SELECT * FROM order_items WHERE order_id = ?", (oid,)).fetchall()
        if order["stock_reserved"] and not order["stock_deducted"]:
            for it in items:
                inv = conn.execute(
                    "SELECT * FROM inventory WHERE product_id = ? AND warehouse_id = ?",
                    (it["product_id"], order["warehouse_id"]),
                ).fetchone()
                if inv:
                    new_res = max(0, inv["reserved_stock"] - it["quantity"])
                    new_out = max(0, inv["outgoing_stock"] - it["quantity"])
                    conn.execute(
                        "UPDATE inventory SET reserved_stock = ?, outgoing_stock = ?, updated_at = ? WHERE id = ?",
                        (new_res, new_out, now, inv["id"]),
                    )
                    conn.execute(
                        """INSERT INTO stock_movements (
                            id, product_id, warehouse_id, movement_type, quantity, unit_cost,
                            stock_before, stock_after, reference_type, reference_id, admin_profile_id, explanation, created_at
                        ) VALUES (?, ?, ?, 'order_cancellation', ?, ?, ?, ?, 'order', ?, ?, ?, ?)""",
                        (
                            new_uuid(), it["product_id"], order["warehouse_id"], it["quantity"], it["unit_cost_snapshot"],
                            inv["current_stock"], inv["current_stock"], oid, auth.profile_id,
                            f"Sipariş iptali rezerve çözümü ({order['order_number']}): {reason}", now,
                        ),
                    )

        conn.execute(
            """UPDATE orders
               SET status = 'cancelled', stock_reserved = 0, cancelled_at = ?,
                   internal_admin_note = TRIM(internal_admin_note || '\n[İptal]: ' || ?), updated_at = ?
               WHERE id = ?""",
            (now, reason, now, oid),
        )
        conn.execute("UPDATE deliveries SET status = 'cancelled', updated_at = ? WHERE order_id = ?", (now, oid))
        biz = conn.execute("SELECT owner_profile_id FROM businesses WHERE id = ?", (order["business_id"],)).fetchone()
        if biz:
            create_notification(
                conn,
                recipient_profile_id=biz["owner_profile_id"],
                audience="customer",
                event_type="order_cancelled",
                title=f"Sipariş İptal Edildi: {order['order_number']}",
                message=f"Siparişiniz iptal edildi. Açıklama: {reason}",
                link_url="#customer-orders",
            )
        record_audit_log(
            conn,
            actor_profile_id=auth.profile_id,
            actor_email=auth.email,
            action="ORDER_CANCELLED",
            entity_type="order",
            entity_id=oid,
            old_data={"status": order["status"]},
            new_data={"status": "cancelled", "reason": reason},
        )

    def _deliver_order_in_tx(self, conn, order, auth: AuthContext, delivery_notes: str = "") -> None:
        """Idempotent delivery transition: deducts stock ONCE and posts accounting entries ONCE."""
        oid = order["id"]
        if order["status"] == "delivered" and order["stock_deducted"] == 1 and order["accounting_posted"] == 1:
            return
        if order["status"] in ("cancelled", "returned"):
            raise ValueError("İptal edilmiş veya iade edilmiş sipariş teslim edilemez.")

        now = now_iso()
        today = today_istanbul_str()
        items = conn.execute("SELECT * FROM order_items WHERE order_id = ?", (oid,)).fetchall()

        if not order["stock_deducted"]:
            for it in items:
                inv = conn.execute(
                    "SELECT * FROM inventory WHERE product_id = ? AND warehouse_id = ?",
                    (it["product_id"], order["warehouse_id"]),
                ).fetchone()
                prod = conn.execute("SELECT name, sku, low_stock_threshold, allow_negative_stock FROM products WHERE id = ?", (it["product_id"],)).fetchone()
                if not inv:
                    raise LookupError(f"Stok kaydı bulunamadı: {it['product_name_snapshot']}")
                before = inv["current_stock"]
                after = before - it["quantity"]
                if after < 0 and not (prod and prod["allow_negative_stock"]):
                    raise ValueError(f"Teslimat sırasında yetersiz stok: {it['product_name_snapshot']}")

                new_res = max(0, inv["reserved_stock"] - (it["quantity"] if order["stock_reserved"] else 0))
                new_out = max(0, inv["outgoing_stock"] - (it["quantity"] if order["stock_reserved"] else 0))
                conn.execute(
                    """UPDATE inventory
                       SET current_stock = ?, reserved_stock = ?, outgoing_stock = ?, updated_at = ?
                       WHERE id = ?""",
                    (after, new_res, new_out, now, inv["id"]),
                )
                conn.execute(
                    """INSERT INTO stock_movements (
                        id, product_id, warehouse_id, movement_type, quantity, unit_cost,
                        stock_before, stock_after, reference_type, reference_id, admin_profile_id, explanation, created_at
                    ) VALUES (?, ?, ?, 'customer_order', ?, ?, ?, ?, 'order', ?, ?, ?, ?)""",
                    (
                        new_uuid(), it["product_id"], order["warehouse_id"], -it["quantity"], it["unit_cost_snapshot"],
                        before, after, oid, auth.profile_id, f"Sipariş teslimatı: {order['order_number']}", now,
                    ),
                )
                if prod and (after - new_res) <= prod["low_stock_threshold"]:
                    notify_staff_with_permission(
                        conn,
                        permission_code="inventory.view",
                        event_type="low_stock",
                        title="Düşük Stok Uyarısı",
                        message=f"{prod['name']} ({prod['sku']}) teslimat sonrası kritik stokta: {after - new_res} adet.",
                        link_url="#admin-inventory",
                    )

        if not order["accounting_posted"]:
            conn.execute(
                """INSERT OR IGNORE INTO accounting_transactions (
                    id, transaction_type, direction, amount, currency, transaction_date,
                    reference_type, reference_id, business_id, description, created_by, created_at
                ) VALUES (?, 'sale_revenue', 'credit', ?, 'TRY', ?, 'order', ?, ?, ?, ?, ?)""",
                (
                    new_uuid(), order["total_amount"], today, oid, order["business_id"],
                    f"Teslim Edilen Satış Geliri - {order['order_number']}", auth.profile_id, now,
                ),
            )
            conn.execute(
                """INSERT OR IGNORE INTO accounting_transactions (
                    id, transaction_type, direction, amount, currency, transaction_date,
                    reference_type, reference_id, business_id, description, created_by, created_at
                ) VALUES (?, 'sale_cogs', 'debit', ?, 'TRY', ?, 'order', ?, ?, ?, ?, ?)""",
                (
                    new_uuid(), order["total_cost_snapshot"], today, oid, order["business_id"],
                    f"Satılan Malın Maliyeti (SMMM) - {order['order_number']}", auth.profile_id, now,
                ),
            )

        conn.execute(
            """UPDATE orders
               SET status = 'delivered', stock_reserved = 0, stock_deducted = 1,
                   accounting_posted = 1, delivered_at = ?, updated_at = ?
               WHERE id = ?""",
            (now, now, oid),
        )
        conn.execute(
            """UPDATE deliveries
               SET status = 'delivered', confirmed_by = ?, confirmed_at = ?,
                   delivery_notes = CASE WHEN ? <> '' THEN ? ELSE delivery_notes END, updated_at = ?
               WHERE order_id = ?""",
            (auth.profile_id, now, delivery_notes.strip(), delivery_notes.strip(), now, oid),
        )

        biz = conn.execute("SELECT owner_profile_id FROM businesses WHERE id = ?", (order["business_id"],)).fetchone()
        if biz:
            create_notification(
                conn,
                recipient_profile_id=biz["owner_profile_id"],
                audience="customer",
                event_type="order_delivered",
                title=f"Siparişiniz Teslim Edildi: {order['order_number']}",
                message="Sipariş teslimatı onaylandı. Bizi tercih ettiğiniz için teşekkür ederiz.",
                link_url="#customer-orders",
            )
        record_audit_log(
            conn,
            actor_profile_id=auth.profile_id,
            actor_email=auth.email,
            action="ORDER_DELIVERED",
            entity_type="order",
            entity_id=oid,
            old_data={"status": order["status"]},
            new_data={"status": "delivered", "total_amount": order["total_amount"]},
        )

    def _return_order_in_tx(self, conn, order, auth: AuthContext, reason: str) -> None:
        oid = order["id"]
        if order["status"] == "returned":
            return
        if order["status"] not in ("delivered", "return_requested"):
            raise ValueError("Yalnızca teslim edilmiş veya iade talep edilmiş siparişler iade alınabilir.")

        now = now_iso()
        today = today_istanbul_str()
        items = conn.execute("SELECT * FROM order_items WHERE order_id = ?", (oid,)).fetchall()
        for it in items:
            inv = conn.execute(
                "SELECT * FROM inventory WHERE product_id = ? AND warehouse_id = ?",
                (it["product_id"], order["warehouse_id"]),
            ).fetchone()
            if inv:
                before = inv["current_stock"]
                after = before + it["quantity"]
                conn.execute(
                    "UPDATE inventory SET current_stock = ?, returned_stock = returned_stock + ?, updated_at = ? WHERE id = ?",
                    (after, it["quantity"], now, inv["id"]),
                )
                conn.execute(
                    """INSERT INTO stock_movements (
                        id, product_id, warehouse_id, movement_type, quantity, unit_cost,
                        stock_before, stock_after, reference_type, reference_id, admin_profile_id, explanation, created_at
                    ) VALUES (?, ?, ?, 'customer_return', ?, ?, ?, ?, 'order', ?, ?, ?, ?)""",
                    (
                        new_uuid(), it["product_id"], order["warehouse_id"], it["quantity"], it["unit_cost_snapshot"],
                        before, after, oid, auth.profile_id, f"Müşteri iadesi ({order['order_number']}): {reason}", now,
                    ),
                )

        conn.execute(
            """INSERT OR IGNORE INTO accounting_transactions (
                id, transaction_type, direction, amount, currency, transaction_date,
                reference_type, reference_id, business_id, description, created_by, created_at
            ) VALUES (?, 'sale_return_reversal', 'debit', ?, 'TRY', ?, 'order', ?, ?, ?, ?, ?)""",
            (
                new_uuid(), order["total_amount"], today, oid, order["business_id"],
                f"Satış İadesi Ters Kaydı - {order['order_number']}", auth.profile_id, now,
            ),
        )
        conn.execute(
            """INSERT OR IGNORE INTO accounting_transactions (
                id, transaction_type, direction, amount, currency, transaction_date,
                reference_type, reference_id, business_id, description, created_by, created_at
            ) VALUES (?, 'cogs_return_reversal', 'credit', ?, 'TRY', ?, 'order', ?, ?, ?, ?, ?)""",
            (
                new_uuid(), order["total_cost_snapshot"], today, oid, order["business_id"],
                f"SMMM İade Ters Kaydı - {order['order_number']}", auth.profile_id, now,
            ),
        )
        conn.execute(
            """UPDATE orders
               SET status = 'returned', returned_at = ?,
                   internal_admin_note = TRIM(internal_admin_note || '\n[İade]: ' || ?), updated_at = ?
               WHERE id = ?""",
            (now, reason or "İade onaylandı", now, oid),
        )
        record_audit_log(
            conn,
            actor_profile_id=auth.profile_id,
            actor_email=auth.email,
            action="ORDER_RETURNED",
            entity_type="order",
            entity_id=oid,
            old_data={"status": order["status"]},
            new_data={"status": "returned", "reason": reason},
        )

    def update_order_status(self, auth: AuthContext, order_id: str, new_status: str, note: str = "") -> dict:
        if new_status not in VALID_ORDER_STATUSES:
            raise ValueError("Geçersiz sipariş durumu.")

        now = now_iso()
        with self.db.transaction() as conn:
            order = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
            if not order:
                raise LookupError("Sipariş bulunamadı.")

            if new_status == "cancelled":
                self._cancel_order_in_tx(conn, order, auth, note or "Yönetici tarafından iptal edildi")
            elif new_status == "delivered":
                self._deliver_order_in_tx(conn, order, auth, delivery_notes=note)
            elif new_status == "returned":
                self._return_order_in_tx(conn, order, auth, reason=note or "İade kabul edildi")
            else:
                if order["status"] in ("cancelled", "returned"):
                    raise ValueError("İptal edilmiş veya iade edilmiş siparişin durumu değiştirilemez.")
                conn.execute(
                    "UPDATE orders SET status = ?, internal_admin_note = CASE WHEN ? <> '' THEN TRIM(internal_admin_note || '\n' || ?) ELSE internal_admin_note END, updated_at = ? WHERE id = ?",
                    (new_status, note.strip(), note.strip(), now, order_id),
                )
                if new_status == "ready_for_pickup":
                    conn.execute("UPDATE deliveries SET status = 'ready', updated_at = ? WHERE order_id = ?", (now, order_id))
                elif new_status == "meeting_scheduled":
                    conn.execute("UPDATE deliveries SET status = 'scheduled', updated_at = ? WHERE order_id = ?", (now, order_id))

                biz = conn.execute("SELECT owner_profile_id FROM businesses WHERE id = ?", (order["business_id"],)).fetchone()
                if biz:
                    create_notification(
                        conn,
                        recipient_profile_id=biz["owner_profile_id"],
                        audience="customer",
                        event_type=f"order_{new_status}",
                        title=f"Sipariş Durumu Güncellendi: {order['order_number']}",
                        message=f"Siparişinizin yeni durumu: {ORDER_STATUS_LABELS_TR.get(new_status, new_status)}",
                        link_url="#customer-orders",
                    )
                record_audit_log(
                    conn,
                    actor_profile_id=auth.profile_id,
                    actor_email=auth.email,
                    action="ORDER_STATUS_UPDATED",
                    entity_type="order",
                    entity_id=order_id,
                    old_data={"status": order["status"]},
                    new_data={"status": new_status},
                )
        return self.get_admin_order(auth, order_id)

    def update_delivery(self, auth: AuthContext, order_id: str, payload: dict) -> dict:
        now = now_iso()
        with self.db.transaction() as conn:
            order = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
            if not order:
                raise LookupError("Sipariş bulunamadı.")
            delivery = conn.execute("SELECT * FROM deliveries WHERE order_id = ?", (order_id,)).fetchone()
            if not delivery:
                raise LookupError("Teslimat kaydı bulunamadı.")

            delivery_method = payload.get("delivery_method", delivery["delivery_method"])
            if delivery_method not in ("in_person_pickup", "hand_delivery"):
                raise ValueError("İlk sürümde yalnızca elden teslim veya yüz yüze teslimat desteklenir.")

            pickup_location = str(payload.get("pickup_location", delivery["pickup_location"])).strip()
            meeting_date = str(payload.get("meeting_date", delivery["meeting_date"])).strip()
            meeting_time = str(payload.get("meeting_time", delivery["meeting_time"])).strip()
            instructions = str(payload.get("delivery_instructions", delivery["delivery_instructions"])).strip()
            assigned_emp = payload.get("assigned_employee_id") or delivery["assigned_employee_id"]
            delivery_notes = str(payload.get("delivery_notes", delivery["delivery_notes"])).strip()
            confirm_delivery = bool(payload.get("confirm_delivery", False))

            new_del_status = "scheduled" if (meeting_date and delivery["status"] == "pending") else delivery["status"]
            conn.execute(
                """UPDATE deliveries
                   SET delivery_method = ?, pickup_location = ?, meeting_date = ?, meeting_time = ?,
                       delivery_instructions = ?, assigned_employee_id = ?, delivery_notes = ?,
                       status = ?, updated_at = ?
                   WHERE order_id = ?""",
                (
                    delivery_method, pickup_location, meeting_date, meeting_time,
                    instructions, assigned_emp, delivery_notes, new_del_status, now, order_id,
                ),
            )

            if confirm_delivery:
                self._deliver_order_in_tx(conn, order, auth, delivery_notes=delivery_notes)
            elif meeting_date and order["status"] in ("new", "confirmed", "preparing", "ready_for_pickup"):
                conn.execute("UPDATE orders SET status = 'meeting_scheduled', updated_at = ? WHERE id = ?", (now, order_id))
                biz = conn.execute("SELECT owner_profile_id FROM businesses WHERE id = ?", (order["business_id"],)).fetchone()
                if biz:
                    create_notification(
                        conn,
                        recipient_profile_id=biz["owner_profile_id"],
                        audience="customer",
                        event_type="meeting_confirmed",
                        title=f"Teslimat Randevusu Onaylandı: {order['order_number']}",
                        message=f"Konum: {pickup_location} | Tarih: {meeting_date} {meeting_time}",
                        link_url="#customer-orders",
                    )

            if "internal_admin_note" in payload:
                conn.execute(
                    "UPDATE orders SET internal_admin_note = ?, updated_at = ? WHERE id = ?",
                    (str(payload["internal_admin_note"]).strip(), now, order_id),
                )
        return self.get_admin_order(auth, order_id)
