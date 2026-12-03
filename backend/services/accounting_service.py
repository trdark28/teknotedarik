"""Private enterprise accounting, expenses, partial customer payments, shop ledgers, and profit calculator."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

from ..config import ISTANBUL_TZ, compute_profit_margin_pct, money_str, new_uuid, now_iso, to_decimal, today_istanbul_str
from ..database import DatabaseManager
from ..security import AuthContext
from .audit_service import notify_staff_with_permission, record_audit_log


class AccountingService:
    """Strictly private financial & accounting engine using exact Decimal arithmetic."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    @staticmethod
    def resolve_date_range(preset: str = "this_month", start_date: str = "", end_date: str = "") -> tuple[str, str]:
        today = datetime.now(ISTANBUL_TZ).date()
        if preset == "today":
            s = e = today.isoformat()
        elif preset == "yesterday":
            y = (today - timedelta(days=1)).isoformat()
            s = e = y
        elif preset == "this_week":
            s = (today - timedelta(days=today.weekday())).isoformat()
            e = today.isoformat()
        elif preset == "this_month":
            s = today.replace(day=1).isoformat()
            e = today.isoformat()
        elif preset == "last_month":
            first_this = today.replace(day=1)
            last_prev = first_this - timedelta(days=1)
            s = last_prev.replace(day=1).isoformat()
            e = last_prev.isoformat()
        elif preset == "this_year":
            s = today.replace(month=1, day=1).isoformat()
            e = today.isoformat()
        elif preset == "all":
            s = "2020-01-01"
            e = "2099-12-31"
        elif preset == "custom" and start_date and end_date:
            s, e = start_date.strip(), end_date.strip()
        else:
            s = today.replace(day=1).isoformat()
            e = today.isoformat()
        return s, e

    def get_financial_dashboard(self, preset: str = "this_month", start_date: str = "", end_date: str = "") -> dict:
        s_date, e_date = self.resolve_date_range(preset, start_date, end_date)
        with self.db.read() as conn:
            txs = conn.execute(
                """SELECT transaction_type, amount FROM accounting_transactions
                   WHERE transaction_date >= ? AND transaction_date <= ?""",
                (s_date, e_date),
            ).fetchall()

            delivered_sales = Decimal("0.00")
            cogs = Decimal("0.00")
            for t in txs:
                amt = to_decimal(t["amount"])
                tt = t["transaction_type"]
                if tt == "sale_revenue":
                    delivered_sales += amt
                elif tt == "sale_return_reversal":
                    delivered_sales -= amt
                elif tt == "sale_cogs":
                    cogs += amt
                elif tt == "cogs_return_reversal":
                    cogs -= amt

            exp_rows = conn.execute(
                "SELECT amount FROM expenses WHERE expense_date >= ? AND expense_date <= ?",
                (s_date, e_date),
            ).fetchall()
            operating_expenses = sum((to_decimal(r["amount"]) for r in exp_rows), Decimal("0.00"))

            pay_rows = conn.execute(
                "SELECT amount FROM customer_payments WHERE payment_date >= ? AND payment_date <= ?",
                (s_date, e_date),
            ).fetchall()
            collected_payments = sum((to_decimal(r["amount"]) for r in pay_rows), Decimal("0.00"))

            gross_profit = (delivered_sales - cogs).quantize(Decimal("0.01"))
            net_profit = (gross_profit - operating_expenses).quantize(Decimal("0.01"))

            order_rows = conn.execute(
                "SELECT total_amount, paid_amount FROM orders WHERE status IN ('delivered', 'return_requested')"
            ).fetchall()
            outstanding_balances = sum(
                (max(Decimal("0.00"), to_decimal(o["total_amount"]) - to_decimal(o["paid_amount"])) for o in order_rows),
                Decimal("0.00"),
            )

            inv_rows = conn.execute(
                """SELECT i.current_stock, i.weighted_avg_cost, p.purchase_cost, p.wholesale_price
                   FROM inventory i JOIN products p ON p.id = i.product_id
                   WHERE p.status <> 'archived'"""
            ).fetchall()
            inv_purchase_value = Decimal("0.00")
            inv_potential_sales = Decimal("0.00")
            for inv in inv_rows:
                qty = max(0, int(inv["current_stock"]))
                wac = to_decimal(inv["weighted_avg_cost"] or inv["purchase_cost"])
                price = to_decimal(inv["wholesale_price"])
                inv_purchase_value += (wac * Decimal(qty)).quantize(Decimal("0.01"))
                inv_potential_sales += (price * Decimal(qty)).quantize(Decimal("0.01"))

            ledger = [
                dict(r)
                for r in conn.execute(
                    """SELECT at.*, COALESCE(b.shop_name, '') AS shop_name
                       FROM accounting_transactions at
                       LEFT JOIN businesses b ON b.id = at.business_id
                       WHERE at.transaction_date >= ? AND at.transaction_date <= ?
                       ORDER BY at.created_at DESC LIMIT 100""",
                    (s_date, e_date),
                ).fetchall()
            ]

            return {
                "date_range": {"preset": preset, "start_date": s_date, "end_date": e_date},
                "kpis": {
                    "total_delivered_sales": money_str(delivered_sales),
                    "total_purchase_costs": money_str(cogs),
                    "gross_profit": money_str(gross_profit),
                    "operating_expenses": money_str(operating_expenses),
                    "net_profit": money_str(net_profit),
                    "gross_margin_pct": money_str(compute_profit_margin_pct(delivered_sales, cogs)),
                    "total_collected_payments": money_str(collected_payments),
                    "outstanding_customer_balances": money_str(outstanding_balances),
                    "inventory_purchase_value": money_str(inv_purchase_value),
                    "potential_inventory_sales_value": money_str(inv_potential_sales),
                },
                "ledger": ledger,
            }

    def list_expense_categories(self) -> list[dict]:
        with self.db.read() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM expense_categories WHERE is_active = 1 ORDER BY name").fetchall()]

    def list_expenses(self, start_date: str = "", end_date: str = "", category_id: str = "") -> list[dict]:
        with self.db.read() as conn:
            sql = """
                SELECT e.*, ec.name AS category_name, ec.code AS category_code,
                       p.first_name || ' ' || p.last_name AS created_by_name
                FROM expenses e
                JOIN expense_categories ec ON ec.id = e.expense_category_id
                JOIN profiles p ON p.id = e.created_by
                WHERE 1=1
            """
            params: list = []
            if start_date:
                sql += " AND e.expense_date >= ?"
                params.append(start_date)
            if end_date:
                sql += " AND e.expense_date <= ?"
                params.append(end_date)
            if category_id:
                sql += " AND e.expense_category_id = ?"
                params.append(category_id)
            sql += " ORDER BY e.expense_date DESC, e.created_at DESC"
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def create_expense(self, auth: AuthContext, payload: dict) -> dict:
        title = str(payload.get("title", "")).strip()
        category_id = str(payload.get("expense_category_id", "")).strip()
        amount = to_decimal(payload.get("amount", "0.00"))
        expense_date = str(payload.get("expense_date") or today_istanbul_str()).strip()
        if not title or not category_id:
            raise ValueError("Gider başlığı ve kategorisi zorunludur.")
        if amount <= Decimal("0.00"):
            raise ValueError("Gider tutarı sıfırdan büyük olmalıdır.")

        now = now_iso()
        eid = new_uuid()
        with self.db.transaction() as conn:
            cat = conn.execute("SELECT id, name FROM expense_categories WHERE id = ?", (category_id,)).fetchone()
            if not cat:
                raise LookupError("Gider kategorisi bulunamadı.")
            conn.execute(
                """INSERT INTO expenses (
                    id, expense_category_id, title, amount, expense_date, description, receipt_url, created_by, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    eid, category_id, title, money_str(amount), expense_date,
                    str(payload.get("description", "")).strip(),
                    str(payload.get("receipt_url", "")).strip(),
                    auth.profile_id, now, now,
                ),
            )
            conn.execute(
                """INSERT INTO accounting_transactions (
                    id, transaction_type, direction, amount, currency, transaction_date,
                    reference_type, reference_id, description, created_by, created_at
                ) VALUES (?, 'operating_expense', 'debit', ?, 'TRY', ?, 'expense', ?, ?, ?, ?)""",
                (new_uuid(), money_str(amount), expense_date, eid, f"Gider ({cat['name']}): {title}", auth.profile_id, now),
            )
            record_audit_log(
                conn,
                actor_profile_id=auth.profile_id,
                actor_email=auth.email,
                action="EXPENSE_CREATED",
                entity_type="expense",
                entity_id=eid,
                new_data={"title": title, "amount": money_str(amount), "category": cat["name"]},
            )
        return self.list_expenses()[0]

    def list_payments(self, business_id: str = "", start_date: str = "", end_date: str = "") -> list[dict]:
        with self.db.read() as conn:
            sql = """
                SELECT cp.*, b.shop_name, COALESCE(o.order_number, '-') AS order_number,
                       p.first_name || ' ' || p.last_name AS recorded_by_name
                FROM customer_payments cp
                JOIN businesses b ON b.id = cp.business_id
                LEFT JOIN orders o ON o.id = cp.order_id
                JOIN profiles p ON p.id = cp.recorded_by
                WHERE 1=1
            """
            params: list = []
            if business_id:
                sql += " AND cp.business_id = ?"
                params.append(business_id)
            if start_date:
                sql += " AND cp.payment_date >= ?"
                params.append(start_date)
            if end_date:
                sql += " AND cp.payment_date <= ?"
                params.append(end_date)
            sql += " ORDER BY cp.payment_date DESC, cp.created_at DESC"
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def record_payment(self, auth: AuthContext, payload: dict) -> dict:
        business_id = str(payload.get("business_id", "")).strip()
        order_id = str(payload.get("order_id") or "").strip() or None
        amount = to_decimal(payload.get("amount", "0.00"))
        method = str(payload.get("payment_method", "bank_transfer")).strip()
        payment_date = str(payload.get("payment_date") or today_istanbul_str()).strip()
        if not business_id:
            raise ValueError("Müşteri dükkânı seçilmelidir.")
        if amount <= Decimal("0.00"):
            raise ValueError("Ödeme tutarı sıfırdan büyük olmalıdır.")
        if method not in ("cash", "bank_transfer", "other"):
            raise ValueError("Geçersiz ödeme yöntemi.")

        now = now_iso()
        pay_id = new_uuid()
        with self.db.transaction() as conn:
            biz = conn.execute("SELECT id, shop_name FROM businesses WHERE id = ?", (business_id,)).fetchone()
            if not biz:
                raise LookupError("Müşteri dükkânı bulunamadı.")

            order_num = ""
            if order_id:
                ord_row = conn.execute(
                    "SELECT * FROM orders WHERE id = ? AND business_id = ?", (order_id, business_id)
                ).fetchone()
                if not ord_row:
                    raise LookupError("Belirtilen sipariş bu müşteriye ait değil veya bulunamadı.")
                if ord_row["status"] == "cancelled":
                    raise ValueError("İptal edilmiş siparişe ödeme kaydedilemez.")
                new_paid = to_decimal(ord_row["paid_amount"]) + amount
                conn.execute(
                    "UPDATE orders SET paid_amount = ?, updated_at = ? WHERE id = ?",
                    (money_str(new_paid), now, order_id),
                )
                order_num = ord_row["order_number"]

            conn.execute(
                """INSERT INTO customer_payments (
                    id, business_id, order_id, amount, payment_date, payment_method,
                    reference_no, notes, recorded_by, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    pay_id, business_id, order_id, money_str(amount), payment_date, method,
                    str(payload.get("reference_no", "")).strip(),
                    str(payload.get("notes", "")).strip(),
                    auth.profile_id, now,
                ),
            )
            conn.execute(
                """INSERT INTO accounting_transactions (
                    id, transaction_type, direction, amount, currency, transaction_date,
                    reference_type, reference_id, business_id, description, created_by, created_at
                ) VALUES (?, 'customer_payment', 'credit', ?, 'TRY', ?, 'payment', ?, ?, ?, ?, ?)""",
                (
                    new_uuid(), money_str(amount), payment_date, pay_id, business_id,
                    f"Tahsilat - {biz['shop_name']}" + (f" ({order_num})" if order_num else ""),
                    auth.profile_id, now,
                ),
            )
            notify_staff_with_permission(
                conn,
                permission_code="accounting.view",
                event_type="payment_received",
                title="Yeni Tahsilat Kaydedildi",
                message=f"{biz['shop_name']} hesabından {money_str(amount)} ₺ tahsilat alındı.",
                link_url="#admin-payments",
            )
            record_audit_log(
                conn,
                actor_profile_id=auth.profile_id,
                actor_email=auth.email,
                action="PAYMENT_RECORDED",
                entity_type="customer_payment",
                entity_id=pay_id,
                new_data={"business_id": business_id, "order_id": order_id, "amount": money_str(amount), "method": method},
            )
        return self.list_payments(business_id=business_id)[0]

    def get_shop_financial_statement(self, business_id: str) -> dict:
        with self.db.read() as conn:
            biz = conn.execute(
                """SELECT b.*, p.first_name, p.last_name, p.email, p.phone
                   FROM businesses b JOIN profiles p ON p.id = b.owner_profile_id
                   WHERE b.id = ?""",
                (business_id,),
            ).fetchone()
            if not biz:
                raise LookupError("Dükkân bulunamadı.")

            orders = conn.execute(
                "SELECT * FROM orders WHERE business_id = ? ORDER BY created_at DESC",
                (business_id,),
            ).fetchall()
            payments = conn.execute(
                "SELECT * FROM customer_payments WHERE business_id = ? ORDER BY payment_date DESC, created_at DESC",
                (business_id,),
            ).fetchall()

            total_purchases = Decimal("0.00")
            total_delivered = Decimal("0.00")
            total_cogs = Decimal("0.00")
            total_returns = Decimal("0.00")
            for o in orders:
                amt = to_decimal(o["total_amount"])
                if o["status"] != "cancelled":
                    total_purchases += amt
                if o["status"] in ("delivered", "return_requested"):
                    total_delivered += amt
                    total_cogs += to_decimal(o["total_cost_snapshot"])
                elif o["status"] == "returned":
                    total_returns += amt

            total_payments = sum((to_decimal(p["amount"]) for p in payments), Decimal("0.00"))
            outstanding = max(Decimal("0.00"), total_delivered - total_payments)
            shop_profit = (total_delivered - total_cogs).quantize(Decimal("0.01"))

            return {
                "business": dict(biz),
                "summary": {
                    "total_purchases": money_str(total_purchases),
                    "total_delivered_sales": money_str(total_delivered),
                    "total_returns": money_str(total_returns),
                    "total_payments": money_str(total_payments),
                    "outstanding_balance": money_str(outstanding),
                    "shop_gross_profit": money_str(shop_profit),
                    "shop_profit_margin_pct": money_str(compute_profit_margin_pct(total_delivered, total_cogs)),
                },
                "orders": [dict(o) for o in orders],
                "returns": [dict(o) for o in orders if o["status"] in ("return_requested", "returned")],
                "payments": [dict(p) for p in payments],
            }

    @staticmethod
    def calculate_profit_simulation(payload: dict) -> dict:
        purchase_price = to_decimal(payload.get("purchase_price", "0.00"))
        selling_price = to_decimal(payload.get("selling_price", "0.00"))
        quantity = max(1, int(payload.get("quantity", 1) or 1))
        additional_costs = to_decimal(payload.get("additional_costs", "0.00"))

        total_revenue = (selling_price * Decimal(quantity)).quantize(Decimal("0.01"))
        product_total_cost = (purchase_price * Decimal(quantity)).quantize(Decimal("0.01"))
        total_cost = (product_total_cost + additional_costs).quantize(Decimal("0.01"))
        gross_profit = (total_revenue - product_total_cost).quantize(Decimal("0.01"))
        net_profit = (total_revenue - total_cost).quantize(Decimal("0.01"))
        profit_margin_pct = compute_profit_margin_pct(total_revenue, total_cost)
        profit_per_item = (net_profit / Decimal(quantity)).quantize(Decimal("0.01"))

        return {
            "purchase_price": money_str(purchase_price),
            "selling_price": money_str(selling_price),
            "quantity": quantity,
            "additional_costs": money_str(additional_costs),
            "total_revenue": money_str(total_revenue),
            "total_cost": money_str(total_cost),
            "gross_profit": money_str(gross_profit),
            "net_profit": money_str(net_profit),
            "profit_margin_pct": money_str(profit_margin_pct),
            "profit_per_item": money_str(profit_per_item),
        }

    def save_profit_calculator_note(self, auth: AuthContext, payload: dict) -> dict:
        calc = self.calculate_profit_simulation(payload)
        title = str(payload.get("title", "Kâr Hesaplama Notu")).strip() or "Kâr Hesaplama Notu"
        notes = str(payload.get("notes", "")).strip()
        nid = new_uuid()
        now = now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                """INSERT INTO profit_calculator_notes (
                    id, created_by, title, purchase_price, selling_price, quantity, additional_costs,
                    total_revenue, total_cost, gross_profit, net_profit, profit_margin_pct, profit_per_item, notes, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    nid, auth.profile_id, title, calc["purchase_price"], calc["selling_price"],
                    calc["quantity"], calc["additional_costs"], calc["total_revenue"], calc["total_cost"],
                    calc["gross_profit"], calc["net_profit"], calc["profit_margin_pct"], calc["profit_per_item"], notes, now,
                ),
            )
            return dict(conn.execute("SELECT * FROM profit_calculator_notes WHERE id = ?", (nid,)).fetchone())

    def list_profit_calculator_notes(self) -> list[dict]:
        with self.db.read() as conn:
            return [
                dict(r)
                for r in conn.execute(
                    """SELECT pcn.*, p.first_name || ' ' || p.last_name AS author_name
                       FROM profit_calculator_notes pcn
                       JOIN profiles p ON p.id = pcn.created_by
                       ORDER BY pcn.created_at DESC LIMIT 50"""
                ).fetchall()
            ]
