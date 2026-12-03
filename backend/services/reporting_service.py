"""Business reporting center (15 reports), CSV/Excel XML exports, CMS, settings, notifications, and audit logs."""

from __future__ import annotations

import csv
import io
import json
import xml.sax.saxutils as xml_utils
from decimal import Decimal

from ..config import AppConfig, compute_profit_margin_pct, money_str, now_iso, to_decimal
from ..database import DatabaseManager
from ..security import AuthContext
from .accounting_service import AccountingService
from .audit_service import record_audit_log


class ReportingService:
    """Provides all 15 live business reports, Excel/CSV/JSON exports, CMS, settings, and audit queries."""

    def __init__(self, db: DatabaseManager, config: AppConfig, accounting: AccountingService) -> None:
        self.db = db
        self.config = config
        self.accounting = accounting

    def get_reports_bundle(self, preset: str = "this_year", start_date: str = "", end_date: str = "") -> dict:
        s_date, e_date = self.accounting.resolve_date_range(preset, start_date, end_date)
        with self.db.read() as conn:
            daily_sales = [
                dict(r)
                for r in conn.execute(
                    """SELECT transaction_date AS period,
                              ROUND(SUM(CASE WHEN transaction_type = 'sale_revenue' THEN CAST(amount AS REAL)
                                             WHEN transaction_type = 'sale_return_reversal' THEN -CAST(amount AS REAL) ELSE 0 END), 2) AS revenue,
                              ROUND(SUM(CASE WHEN transaction_type = 'sale_cogs' THEN CAST(amount AS REAL)
                                             WHEN transaction_type = 'cogs_return_reversal' THEN -CAST(amount AS REAL) ELSE 0 END), 2) AS cogs
                       FROM accounting_transactions
                       WHERE transaction_date >= ? AND transaction_date <= ?
                         AND transaction_type IN ('sale_revenue','sale_return_reversal','sale_cogs','cogs_return_reversal')
                       GROUP BY transaction_date
                       ORDER BY transaction_date ASC""",
                    (s_date, e_date),
                ).fetchall()
            ]
            weekly_sales = [
                dict(r)
                for r in conn.execute(
                    """SELECT strftime('%Y-W%W', transaction_date) AS period,
                              ROUND(SUM(CASE WHEN transaction_type = 'sale_revenue' THEN CAST(amount AS REAL)
                                             WHEN transaction_type = 'sale_return_reversal' THEN -CAST(amount AS REAL) ELSE 0 END), 2) AS revenue
                       FROM accounting_transactions
                       WHERE transaction_date >= ? AND transaction_date <= ?
                         AND transaction_type IN ('sale_revenue','sale_return_reversal')
                       GROUP BY strftime('%Y-W%W', transaction_date)
                       ORDER BY period ASC""",
                    (s_date, e_date),
                ).fetchall()
            ]
            monthly_sales = [
                dict(r)
                for r in conn.execute(
                    """SELECT substr(transaction_date, 1, 7) AS period,
                              ROUND(SUM(CASE WHEN transaction_type = 'sale_revenue' THEN CAST(amount AS REAL)
                                             WHEN transaction_type = 'sale_return_reversal' THEN -CAST(amount AS REAL) ELSE 0 END), 2) AS revenue,
                              ROUND(SUM(CASE WHEN transaction_type = 'sale_cogs' THEN CAST(amount AS REAL)
                                             WHEN transaction_type = 'cogs_return_reversal' THEN -CAST(amount AS REAL) ELSE 0 END), 2) AS cogs
                       FROM accounting_transactions
                       WHERE transaction_date >= ? AND transaction_date <= ?
                         AND transaction_type IN ('sale_revenue','sale_return_reversal','sale_cogs','cogs_return_reversal')
                       GROUP BY substr(transaction_date, 1, 7)
                       ORDER BY period ASC""",
                    (s_date, e_date),
                ).fetchall()
            ]
            annual_sales = [
                dict(r)
                for r in conn.execute(
                    """SELECT substr(transaction_date, 1, 4) AS period,
                              ROUND(SUM(CASE WHEN transaction_type = 'sale_revenue' THEN CAST(amount AS REAL)
                                             WHEN transaction_type = 'sale_return_reversal' THEN -CAST(amount AS REAL) ELSE 0 END), 2) AS revenue
                       FROM accounting_transactions
                       WHERE transaction_type IN ('sale_revenue','sale_return_reversal')
                       GROUP BY substr(transaction_date, 1, 4)
                       ORDER BY period ASC"""
                ).fetchall()
            ]

            prod_rows = conn.execute(
                """SELECT p.id, p.sku, p.name, p.brand,
                          COALESCE(SUM(CASE WHEN o.status = 'delivered' AND substr(o.delivered_at,1,10) >= ? AND substr(o.delivered_at,1,10) <= ? THEN oi.quantity ELSE 0 END), 0) AS qty_sold,
                          COALESCE(SUM(CASE WHEN o.status = 'delivered' AND substr(o.delivered_at,1,10) >= ? AND substr(o.delivered_at,1,10) <= ? THEN CAST(oi.line_total AS REAL) ELSE 0 END), 0) AS revenue,
                          COALESCE(SUM(CASE WHEN o.status = 'delivered' AND substr(o.delivered_at,1,10) >= ? AND substr(o.delivered_at,1,10) <= ? THEN CAST(oi.line_cost_snapshot AS REAL) ELSE 0 END), 0) AS cogs,
                          COALESCE(SUM(CASE WHEN o.status = 'delivered' AND substr(o.delivered_at,1,10) >= ? AND substr(o.delivered_at,1,10) <= ? THEN CAST(oi.line_gross_profit_snapshot AS REAL) ELSE 0 END), 0) AS gross_profit,
                          COALESCE((SELECT SUM(i.current_stock) FROM inventory i WHERE i.product_id = p.id), 0) AS current_stock
                   FROM products p
                   LEFT JOIN order_items oi ON oi.product_id = p.id
                   LEFT JOIN orders o ON o.id = oi.order_id
                   WHERE p.status <> 'archived'
                   GROUP BY p.id""",
                (s_date, e_date, s_date, e_date, s_date, e_date, s_date, e_date),
            ).fetchall()
            product_sales = []
            for r in prod_rows:
                rev = to_decimal(r["revenue"])
                cost = to_decimal(r["cogs"])
                gp = to_decimal(r["gross_profit"])
                product_sales.append({
                    "id": r["id"],
                    "sku": r["sku"],
                    "name": r["name"],
                    "brand": r["brand"],
                    "qty_sold": r["qty_sold"],
                    "current_stock": r["current_stock"],
                    "revenue": money_str(rev),
                    "cogs": money_str(cost),
                    "gross_profit": money_str(gp),
                    "margin_pct": money_str(compute_profit_margin_pct(rev, cost)),
                })

            best_selling = sorted(product_sales, key=lambda x: (-x["qty_sold"], -Decimal(x["revenue"])))[:10]
            slow_moving = sorted(product_sales, key=lambda x: (x["qty_sold"], -x["current_stock"]))[:10]
            product_profitability = sorted(product_sales, key=lambda x: -Decimal(x["gross_profit"]))

            cust_rows = conn.execute(
                """SELECT b.id, b.shop_name, b.city, b.status,
                          COALESCE(SUM(CASE WHEN o.status = 'delivered' THEN CAST(o.total_amount AS REAL) ELSE 0 END), 0) AS delivered_sales,
                          COALESCE(SUM(CASE WHEN o.status = 'delivered' THEN CAST(o.total_cost_snapshot AS REAL) ELSE 0 END), 0) AS cogs,
                          COALESCE(SUM(CASE WHEN o.status = 'delivered' THEN CAST(o.gross_profit_snapshot AS REAL) ELSE 0 END), 0) AS gross_profit,
                          COALESCE((SELECT SUM(CAST(cp.amount AS REAL)) FROM customer_payments cp WHERE cp.business_id = b.id), 0) AS total_paid
                   FROM businesses b
                   LEFT JOIN orders o ON o.business_id = b.id
                   GROUP BY b.id"""
            ).fetchall()
            customer_profitability = []
            outstanding_balances = []
            for c in cust_rows:
                sales = to_decimal(c["delivered_sales"])
                paid = to_decimal(c["total_paid"])
                bal = max(Decimal("0.00"), sales - paid)
                entry = {
                    "business_id": c["id"],
                    "shop_name": c["shop_name"],
                    "city": c["city"],
                    "delivered_sales": money_str(sales),
                    "cogs": money_str(c["cogs"]),
                    "gross_profit": money_str(c["gross_profit"]),
                    "total_paid": money_str(paid),
                    "outstanding_balance": money_str(bal),
                }
                customer_profitability.append(entry)
                if bal > Decimal("0.00"):
                    outstanding_balances.append(entry)
            customer_profitability.sort(key=lambda x: -Decimal(x["gross_profit"]))
            outstanding_balances.sort(key=lambda x: -Decimal(x["outstanding_balance"]))

            inv_val = [
                {
                    "sku": r["sku"],
                    "product_name": r["name"],
                    "warehouse_name": r["warehouse_name"],
                    "current_stock": r["current_stock"],
                    "weighted_avg_cost": money_str(r["weighted_avg_cost"]),
                    "wholesale_price": money_str(r["wholesale_price"]),
                    "purchase_value": money_str(to_decimal(r["weighted_avg_cost"]) * max(0, r["current_stock"])),
                    "potential_sales_value": money_str(to_decimal(r["wholesale_price"]) * max(0, r["current_stock"])),
                }
                for r in conn.execute(
                    """SELECT p.sku, p.name, w.name AS warehouse_name, i.current_stock,
                              i.weighted_avg_cost, p.wholesale_price
                       FROM inventory i
                       JOIN products p ON p.id = i.product_id
                       JOIN warehouses w ON w.id = i.warehouse_id
                       WHERE p.status <> 'archived'
                       ORDER BY p.name ASC"""
                ).fetchall()
            ]

            stock_movements = [
                dict(r)
                for r in conn.execute(
                    """SELECT sm.created_at, p.sku, p.name AS product_name, w.name AS warehouse_name,
                              sm.movement_type, sm.quantity, sm.stock_before, sm.stock_after, sm.explanation
                       FROM stock_movements sm
                       JOIN products p ON p.id = sm.product_id
                       JOIN warehouses w ON w.id = sm.warehouse_id
                       WHERE substr(sm.created_at, 1, 10) >= ? AND substr(sm.created_at, 1, 10) <= ?
                       ORDER BY sm.created_at DESC LIMIT 200""",
                    (s_date, e_date),
                ).fetchall()
            ]

            purchases = [
                dict(r)
                for r in conn.execute(
                    """SELECT ip.purchase_number, ip.purchase_date, ps.supplier_name, ip.invoice_reference,
                              ip.total_cost, ip.paid_amount, ip.payment_status
                       FROM inventory_purchases ip
                       JOIN private_suppliers ps ON ps.id = ip.supplier_id
                       WHERE ip.purchase_date >= ? AND ip.purchase_date <= ?
                       ORDER BY ip.purchase_date DESC""",
                    (s_date, e_date),
                ).fetchall()
            ]

            expenses_by_category = [
                dict(r)
                for r in conn.execute(
                    """SELECT ec.name AS category_name, COUNT(e.id) AS count,
                              ROUND(SUM(CAST(e.amount AS REAL)), 2) AS total_amount
                       FROM expenses e
                       JOIN expense_categories ec ON ec.id = e.expense_category_id
                       WHERE e.expense_date >= ? AND e.expense_date <= ?
                       GROUP BY ec.id
                       ORDER BY total_amount DESC""",
                    (s_date, e_date),
                ).fetchall()
            ]

            payments_by_method = [
                dict(r)
                for r in conn.execute(
                    """SELECT payment_method, COUNT(*) AS count,
                              ROUND(SUM(CAST(amount AS REAL)), 2) AS total_amount
                       FROM customer_payments
                       WHERE payment_date >= ? AND payment_date <= ?
                       GROUP BY payment_method""",
                    (s_date, e_date),
                ).fetchall()
            ]

            return {
                "date_range": {"preset": preset, "start_date": s_date, "end_date": e_date},
                "daily_sales": daily_sales,
                "weekly_sales": weekly_sales,
                "monthly_sales": monthly_sales,
                "annual_sales": annual_sales,
                "product_sales": product_sales,
                "best_selling": best_selling,
                "slow_moving": slow_moving,
                "product_profitability": product_profitability,
                "customer_profitability": customer_profitability,
                "inventory_valuation": inv_val,
                "stock_movements": stock_movements,
                "purchase_history": purchases,
                "expenses_by_category": expenses_by_category,
                "payments_by_method": payments_by_method,
                "outstanding_balances": outstanding_balances,
            }

    def export_dataset(self, dataset: str, fmt: str = "csv", include_financials: bool = True) -> tuple[bytes, str, str]:
        with self.db.read() as conn:
            if dataset == "products":
                rows = conn.execute(
                    """SELECT p.sku, p.barcode, p.name, c.name AS category, p.brand, p.wholesale_price,
                              p.purchase_cost, p.status, COALESCE(SUM(i.current_stock), 0) AS stock
                       FROM products p
                       JOIN categories c ON c.id = p.category_id
                       LEFT JOIN inventory i ON i.product_id = p.id
                       GROUP BY p.id ORDER BY p.name"""
                ).fetchall()
                headers = ["SKU", "Barkod", "Ürün Adı", "Kategori", "Marka", "Toptan Fiyat", "Stok", "Durum"]
                if include_financials:
                    headers.append("Alış Maliyeti")
                data = [
                    [r["sku"], r["barcode"], r["name"], r["category"], r["brand"], r["wholesale_price"], r["stock"], r["status"]]
                    + ([r["purchase_cost"]] if include_financials else [])
                    for r in rows
                ]
            elif dataset == "customers":
                rows = conn.execute(
                    """SELECT b.shop_name, p.first_name || ' ' || p.last_name AS owner, p.email, p.phone,
                              b.city, b.district, b.tax_office, b.tax_number, b.status, b.created_at
                       FROM businesses b JOIN profiles p ON p.id = b.owner_profile_id
                       ORDER BY b.created_at DESC"""
                ).fetchall()
                headers = ["Dükkân Adı", "Yetkili", "E-posta", "Telefon", "İl", "İlçe", "Vergi Dairesi", "Vergi No", "Durum", "Kayıt Tarihi"]
                data = [[r[k] for k in r.keys()] for r in rows]
            elif dataset == "orders":
                rows = conn.execute(
                    """SELECT o.order_number, b.shop_name, o.status, o.total_amount, o.paid_amount,
                              o.total_cost_snapshot, o.gross_profit_snapshot, o.created_at, o.delivered_at
                       FROM orders o JOIN businesses b ON b.id = o.business_id
                       ORDER BY o.created_at DESC"""
                ).fetchall()
                headers = ["Sipariş No", "Dükkân", "Durum", "Toplam Tutar", "Ödenen", "Oluşturulma", "Teslim Tarihi"]
                if include_financials:
                    headers.extend(["Maliyet (SMMM)", "Brüt Kâr"])
                data = [
                    [r["order_number"], r["shop_name"], r["status"], r["total_amount"], r["paid_amount"], r["created_at"], r["delivered_at"]]
                    + ([r["total_cost_snapshot"], r["gross_profit_snapshot"]] if include_financials else [])
                    for r in rows
                ]
            elif dataset == "inventory":
                rows = conn.execute(
                    """SELECT w.name AS warehouse, p.sku, p.name, i.current_stock, i.reserved_stock,
                              (i.current_stock - i.reserved_stock) AS available_stock, i.damaged_stock, i.weighted_avg_cost
                       FROM inventory i JOIN products p ON p.id = i.product_id JOIN warehouses w ON w.id = i.warehouse_id
                       ORDER BY w.name, p.name"""
                ).fetchall()
                headers = ["Depo", "SKU", "Ürün", "Mevcut Stok", "Rezerve", "Kullanılabilir", "Hasarlı"]
                if include_financials:
                    headers.append("Ağırlıklı Ort. Maliyet")
                data = [
                    [r["warehouse"], r["sku"], r["name"], r["current_stock"], r["reserved_stock"], r["available_stock"], r["damaged_stock"]]
                    + ([r["weighted_avg_cost"]] if include_financials else [])
                    for r in rows
                ]
            elif dataset == "financial":
                if not include_financials:
                    raise PermissionError("Finansal rapor dışa aktarma yetkiniz yok.")
                rows = conn.execute(
                    """SELECT transaction_date, transaction_type, direction, amount, currency, reference_type, description, created_at
                       FROM accounting_transactions ORDER BY transaction_date DESC, created_at DESC"""
                ).fetchall()
                headers = ["Tarih", "İşlem Tipi", "Yön", "Tutar", "Para Birimi", "Kaynak", "Açıklama", "Kayıt Zamanı"]
                data = [[r[k] for k in r.keys()] for r in rows]
            else:
                raise ValueError("Geçersiz dışa aktarma veri kümesi.")

        if fmt == "excel":
            xml_lines = [
                '<?xml version="1.0" encoding="UTF-8"?>',
                '<?mso-application progid="Excel.Sheet"?>',
                '<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet" xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">',
                f'<Worksheet ss:Name="{xml_utils.escape(dataset)}"><Table>',
                "<Row>" + "".join(f'<Cell><Data ss:Type="String">{xml_utils.escape(str(h))}</Data></Cell>' for h in headers) + "</Row>",
            ]
            for row in data:
                cells = "".join(f'<Cell><Data ss:Type="String">{xml_utils.escape(str(v if v is not None else ""))}</Data></Cell>' for v in row)
                xml_lines.append(f"<Row>{cells}</Row>")
            xml_lines.append("</Table></Worksheet></Workbook>")
            content = "\n".join(xml_lines).encode("utf-8")
            return content, "application/vnd.ms-excel; charset=utf-8", f"teknotedarik_{dataset}.xls"

        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(headers)
        writer.writerows(data)
        return ("\ufeff" + buf.getvalue()).encode("utf-8"), "text/csv; charset=utf-8", f"teknotedarik_{dataset}.csv"

    def create_backup_snapshot(self, auth: AuthContext) -> dict:
        tables = [
            "roles", "permissions", "role_permissions", "businesses", "categories", "products",
            "product_variants", "warehouses", "inventory", "stock_movements", "private_suppliers",
            "inventory_purchases", "purchase_items", "orders", "order_items", "deliveries",
            "customer_payments", "expense_categories", "expenses", "accounting_transactions",
            "customer_notes", "company_settings", "website_content",
        ]
        snapshot = {"generated_at": now_iso(), "generated_by": auth.email, "tables": {}}
        with self.db.read() as conn:
            for tbl in tables:
                snapshot["tables"][tbl] = [dict(r) for r in conn.execute(f"SELECT * FROM {tbl}").fetchall()]

        ts = now_iso().replace(":", "-").replace("+", "_")
        backup_file = self.config.backups_dir / f"teknotedarik_backup_{ts}.json"
        backup_file.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")

        with self.db.transaction() as conn:
            record_audit_log(
                conn,
                actor_profile_id=auth.profile_id,
                actor_email=auth.email,
                action="BACKUP_CREATED",
                entity_type="system",
                entity_id=backup_file.name,
                new_data={"file": backup_file.name, "table_count": len(tables)},
            )
        return {"filename": backup_file.name, "size_bytes": backup_file.stat().st_size, "generated_at": snapshot["generated_at"]}

    def get_public_cms(self) -> dict:
        with self.db.read() as conn:
            rows = conn.execute("SELECT section_key, title, subtitle, body_content FROM website_content WHERE is_published = 1").fetchall()
            out = {}
            for r in rows:
                out[r["section_key"]] = {
                    "title": r["title"],
                    "subtitle": r["subtitle"],
                    "body_content": json.loads(r["body_content"] or "{}"),
                }
            return out

    def update_cms_section(self, auth: AuthContext, section_key: str, payload: dict) -> dict:
        now = now_iso()
        with self.db.transaction() as conn:
            existing = conn.execute("SELECT * FROM website_content WHERE section_key = ?", (section_key,)).fetchone()
            if not existing:
                raise LookupError("CMS bölümü bulunamadı.")
            title = str(payload.get("title", existing["title"])).strip()
            subtitle = str(payload.get("subtitle", existing["subtitle"])).strip()
            body = payload.get("body_content")
            body_str = json.dumps(body, ensure_ascii=False) if body is not None else existing["body_content"]
            is_pub = int(bool(payload.get("is_published", existing["is_published"])))
            conn.execute(
                """UPDATE website_content SET title = ?, subtitle = ?, body_content = ?, is_published = ?, updated_by = ?, updated_at = ?
                   WHERE section_key = ?""",
                (title, subtitle, body_str, is_pub, auth.profile_id, now, section_key),
            )
            record_audit_log(
                conn,
                actor_profile_id=auth.profile_id,
                actor_email=auth.email,
                action="CMS_UPDATED",
                entity_type="website_content",
                entity_id=section_key,
                new_data={"title": title},
            )
        return self.get_public_cms()[section_key]

    def get_company_settings(self) -> dict:
        with self.db.read() as conn:
            rows = conn.execute("SELECT setting_key, setting_value FROM company_settings").fetchall()
            return {r["setting_key"]: json.loads(r["setting_value"]) for r in rows}

    def update_company_settings(self, auth: AuthContext, payload: dict) -> dict:
        now = now_iso()
        with self.db.transaction() as conn:
            for key, val in payload.items():
                if conn.execute("SELECT 1 FROM company_settings WHERE setting_key = ?", (key,)).fetchone():
                    conn.execute(
                        "UPDATE company_settings SET setting_value = ?, updated_by = ?, updated_at = ? WHERE setting_key = ?",
                        (json.dumps(val, ensure_ascii=False), auth.profile_id, now, key),
                    )
            record_audit_log(
                conn,
                actor_profile_id=auth.profile_id,
                actor_email=auth.email,
                action="SETTINGS_UPDATED",
                entity_type="company_settings",
                entity_id="global",
                new_data=payload,
            )
        return self.get_company_settings()

    def list_notifications(self, auth: AuthContext, limit: int = 50) -> list[dict]:
        with self.db.read() as conn:
            rows = conn.execute(
                """SELECT * FROM notifications
                   WHERE recipient_profile_id = ?
                   ORDER BY is_read ASC, created_at DESC LIMIT ?""",
                (auth.profile_id, limit),
            ).fetchall()
            return [dict(r) for r in rows]

    def mark_notifications_read(self, auth: AuthContext, notification_id: str | None = None) -> dict:
        now = now_iso()
        with self.db.transaction() as conn:
            if notification_id:
                conn.execute(
                    "UPDATE notifications SET is_read = 1, read_at = ? WHERE id = ? AND recipient_profile_id = ?",
                    (now, notification_id, auth.profile_id),
                )
            else:
                conn.execute(
                    "UPDATE notifications SET is_read = 1, read_at = ? WHERE recipient_profile_id = ? AND is_read = 0",
                    (now, auth.profile_id),
                )
        return {"ok": True}

    def list_audit_logs(self, limit: int = 150, action_filter: str = "") -> list[dict]:
        with self.db.read() as conn:
            sql = "SELECT * FROM audit_logs WHERE 1=1"
            params: list = []
            if action_filter:
                sql += " AND action = ?"
                params.append(action_filter)
            sql += " ORDER BY created_at DESC LIMIT ?"
            params.append(limit)
            rows = conn.execute(sql, params).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["old_data"] = json.loads(d["old_data"]) if d["old_data"] else None
                d["new_data"] = json.loads(d["new_data"]) if d["new_data"] else None
                out.append(d)
            return out
