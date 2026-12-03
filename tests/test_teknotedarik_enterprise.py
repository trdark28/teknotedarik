"""Comprehensive 21-Point Enterprise Test Suite for TeknoTedarik B2B Platform."""

from __future__ import annotations

import asyncio
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from aiohttp.test_utils import TestClient, TestServer

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.server import TeknoTedarikApp  # noqa: E402


class TeknoTedarikEnterpriseTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "test_teknotedarik.db"
        self.tekno = TeknoTedarikApp(ROOT_DIR, db_path=self.db_path)
        self.app = self.tekno.build_web_app()
        self.server = TestServer(self.app)
        self.client = TestClient(self.server)
        await self.client.start_server()

    async def asyncTearDown(self) -> None:
        await self.client.close()
        self.tmp_dir.cleanup()

    async def _req(self, method: str, path: str, token: str | None = None, json_body: dict | None = None):
        headers = {}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        resp = await self.client.request(method, path, headers=headers, json=json_body)
        ctype = resp.headers.get("Content-Type", "")
        if "application/json" in ctype:
            data = await resp.json()
        else:
            data = await resp.text()
        return resp.status, data

    async def test_all_21_enterprise_workflows_and_security(self) -> None:
        # 1 & 4. Initial Admin Setup Security + Administrator Access
        st, data = await self._req("GET", "/api/v1/auth/setup-status")
        self.assertEqual(st, 200)
        self.assertTrue(data["needs_admin_setup"])

        # Wrong setup token must fail
        st, _ = await self._req(
            "POST",
            "/api/v1/auth/setup-admin",
            json_body={
                "setup_token": "wrong-token",
                "first_name": "Ahmet",
                "last_name": "Yılmaz",
                "email": "kurucu@teknotedarik.test",
                "password": "StrongAdminPassword!1",
            },
        )
        self.assertEqual(st, 403)

        # Correct setup token creates Super Admin
        st, admin_res = await self._req(
            "POST",
            "/api/v1/auth/setup-admin",
            json_body={
                "setup_token": self.tekno.config.admin_setup_token,
                "first_name": "Ahmet",
                "last_name": "Yılmaz",
                "email": "kurucu@teknotedarik.test",
                "password": "StrongAdminPassword!1",
            },
        )
        self.assertEqual(st, 201)
        admin_token = admin_res["token"]

        # Second admin setup attempt must be blocked
        st, _ = await self._req(
            "POST",
            "/api/v1/auth/setup-admin",
            json_body={
                "setup_token": self.tekno.config.admin_setup_token,
                "first_name": "Saldırgan",
                "last_name": "Kullanıcı",
                "email": "hacker@teknotedarik.test",
                "password": "StrongPassword!123",
            },
        )
        self.assertEqual(st, 403)

        # 2 & 3. Registration (pending) + Login + Pending blocked + Admin approval
        st, reg_a = await self._req(
            "POST",
            "/api/v1/auth/register",
            json_body={
                "first_name": "Mehmet",
                "last_name": "Kaya",
                "email": "shopa@bayi.test",
                "password": "ShopAPassword!1",
                "phone": "05321112233",
                "shop_name": "Kaya İletişim",
                "shop_address": "Atatürk Cad. No:12",
                "city": "İstanbul",
                "district": "Kadıköy",
            },
        )
        self.assertEqual(st, 201)
        self.assertEqual(reg_a["user"]["business"]["status"], "pending")
        shop_a_token = reg_a["token"]
        shop_a_biz_id = reg_a["user"]["business"]["id"]

        # Register Shop B for tenant isolation test
        st, reg_b = await self._req(
            "POST",
            "/api/v1/auth/register",
            json_body={
                "first_name": "Ayşe",
                "last_name": "Demir",
                "email": "shopb@bayi.test",
                "password": "ShopBPassword!1",
                "phone": "05334445566",
                "shop_name": "Demir Teknoloji",
                "shop_address": "Cumhuriyet Bulv. No:8",
                "city": "Ankara",
                "district": "Çankaya",
            },
        )
        self.assertEqual(st, 201)
        shop_b_token = reg_b["token"]
        shop_b_biz_id = reg_b["user"]["business"]["id"]

        # Customer cannot use staff-only login
        st, _ = await self._req(
            "POST",
            "/api/v1/auth/login",
            json_body={"email": "shopa@bayi.test", "password": "ShopAPassword!1", "staff_only": True},
        )
        self.assertEqual(st, 403)

        # Valid customer login succeeds
        st, login_a = await self._req(
            "POST",
            "/api/v1/auth/login",
            json_body={"email": "shopa@bayi.test", "password": "ShopAPassword!1"},
        )
        self.assertEqual(st, 200)
        shop_a_token = login_a["token"]

        # 5. Staff RBAC Permissions (create inventory, sales, accounting staff)
        for fname, lname, email, role_code in [
            ("Stok", "Personeli", "stok@teknotedarik.test", "inventory_manager"),
            ("Satış", "Müdürü", "satis@teknotedarik.test", "sales_manager"),
            ("Muhasebe", "Personeli", "muhasebe@teknotedarik.test", "accounting_staff"),
        ]:
            st, _ = await self._req(
                "POST",
                "/api/v1/admin/staff",
                token=admin_token,
                json_body={
                    "first_name": fname,
                    "last_name": lname,
                    "email": email,
                    "password": "StaffPassword!123",
                    "role_code": role_code,
                },
            )
            self.assertEqual(st, 201)

        _, inv_login = await self._req("POST", "/api/v1/auth/login", json_body={"email": "stok@teknotedarik.test", "password": "StaffPassword!123", "staff_only": True})
        _, sales_login = await self._req("POST", "/api/v1/auth/login", json_body={"email": "satis@teknotedarik.test", "password": "StaffPassword!123", "staff_only": True})
        _, acc_login = await self._req("POST", "/api/v1/auth/login", json_body={"email": "muhasebe@teknotedarik.test", "password": "StaffPassword!123", "staff_only": True})
        inv_token = inv_login["token"]
        sales_token = sales_login["token"]
        acc_token = acc_login["token"]

        # Inventory staff cannot view financial accounting
        st, _ = await self._req("GET", "/api/v1/admin/accounting/summary", token=inv_token)
        self.assertEqual(st, 403)
        # Accounting staff cannot change staff permissions
        st, _ = await self._req("GET", "/api/v1/admin/roles", token=acc_token)
        self.assertEqual(st, 403)
        # Sales manager cannot see product purchase_cost
        st, sales_prods = await self._req("GET", "/api/v1/admin/products", token=sales_token)
        self.assertEqual(st, 200)
        self.assertNotIn("purchase_cost", sales_prods["items"][0])

        # 6. Dynamic Category & Product Creation with Variations & Decimal Pricing
        st, cat_res = await self._req(
            "POST",
            "/api/v1/admin/categories",
            token=admin_token,
            json_body={"name": "Araç İçi Elektronik", "description": "FM Transmitter ve araç şarjları"},
        )
        self.assertEqual(st, 201)
        cat_id = cat_res["category"]["id"]

        st, prod_res = await self._req(
            "POST",
            "/api/v1/admin/products",
            token=admin_token,
            json_body={
                "category_id": cat_id,
                "name": "Test GaN 65W Şarj Adaptörü",
                "sku": "TT-TEST-65W",
                "barcode": "8689990001112",
                "brand": "Baseus",
                "purchase_cost": "100.10",
                "wholesale_price": "150.30",
                "initial_stock": 20,
                "min_order_qty": 2,
                "max_order_qty": 50,
                "low_stock_threshold": 5,
                "variants": [{"color": "Siyah", "connector_type": "Type-C PD"}],
            },
        )
        self.assertEqual(st, 201)
        prod_id = prod_res["product"]["id"]
        self.assertEqual(prod_res["product"]["purchase_cost"], "100.10")

        # 8. Purchase cost privacy on public & customer endpoints
        st, pub_res = await self._req("GET", "/api/v1/public/products?search=TT-TEST-65W")
        self.assertEqual(st, 200)
        pub_item = pub_res["items"][0]
        self.assertNotIn("purchase_cost", pub_item)
        self.assertNotIn("unit_gross_profit", pub_item)
        self.assertEqual(pub_item["wholesale_price"], "150.30")

        # Pending Shop A cannot submit order
        st, _ = await self._req(
            "POST",
            "/api/v1/customer/orders",
            token=shop_a_token,
            json_body={"items": [{"product_id": prod_id, "quantity": 5}]},
        )
        self.assertEqual(st, 403)

        # Customer cannot access private accounting or suppliers
        st, _ = await self._req("GET", "/api/v1/admin/accounting/summary", token=shop_a_token)
        self.assertEqual(st, 403)
        st, _ = await self._req("GET", "/api/v1/admin/suppliers", token=shop_a_token)
        self.assertEqual(st, 403)

        # Approve Shop A and Shop B
        for bid in (shop_a_biz_id, shop_b_biz_id):
            st, _ = await self._req("POST", f"/api/v1/admin/businesses/{bid}/status", token=admin_token, json_body={"status": "approved"})
            self.assertEqual(st, 200)

        # 9 & 10. Inventory update + Negative stock guard
        st, _ = await self._req(
            "POST",
            "/api/v1/admin/inventory/adjust",
            token=inv_token,
            json_body={"product_id": prod_id, "movement_type": "manual_decrease", "quantity": 500, "explanation": "Aşırı düşüş testi"},
        )
        self.assertEqual(st, 400)

        # 10 & 11. Order Submission (reserves stock) + Order Cancellation (releases reserved stock)
        st, cancel_ord_res = await self._req(
            "POST",
            "/api/v1/customer/orders",
            token=shop_a_token,
            json_body={"items": [{"product_id": prod_id, "quantity": 5}], "customer_note": "İptal edilecek deneme"},
        )
        self.assertEqual(st, 201)
        cancel_order_id = cancel_ord_res["order"]["id"]
        self.assertTrue(cancel_ord_res["order"]["order_number"].startswith("TT-"))
        self.assertNotIn("unit_cost_snapshot", cancel_ord_res["order"]["items"][0])

        # Verify stock reserved: current=20, reserved=5, available=15
        _, inv_check = await self._req("GET", "/api/v1/admin/inventory", token=inv_token)
        prod_inv = next(x for x in inv_check["inventory"] if x["product_id"] == prod_id)
        self.assertEqual(prod_inv["current_stock"], 20)
        self.assertEqual(prod_inv["reserved_stock"], 5)
        self.assertEqual(prod_inv["available_stock"], 15)

        # Cancel order by admin -> reserved returns to 0
        st, _ = await self._req(
            "POST",
            f"/api/v1/admin/orders/{cancel_order_id}/status",
            token=admin_token,
            json_body={"status": "cancelled", "note": "Müşteri vazgeçti"},
        )
        self.assertEqual(st, 200)
        _, inv_check2 = await self._req("GET", "/api/v1/admin/inventory", token=inv_token)
        prod_inv2 = next(x for x in inv_check2["inventory"] if x["product_id"] == prod_id)
        self.assertEqual(prod_inv2["reserved_stock"], 0)
        self.assertEqual(prod_inv2["available_stock"], 20)

        # Submit real Order 1 for Shop A: 10 units @ 150.30 = 1503.00, cost @ 100.10 = 1001.00, gross profit = 502.00
        st, ord1_res = await self._req(
            "POST",
            "/api/v1/customer/orders",
            token=shop_a_token,
            json_body={"items": [{"product_id": prod_id, "quantity": 10}], "customer_note": "Öğleden sonra teslim alacağım"},
        )
        self.assertEqual(st, 201)
        ord1_id = ord1_res["order"]["id"]
        self.assertEqual(ord1_res["order"]["total_amount"], "1503.00")

        # 20. Customer Data Isolation: Shop B cannot read or cancel Shop A's order
        st, _ = await self._req("GET", f"/api/v1/customer/orders/{ord1_id}", token=shop_b_token)
        self.assertEqual(st, 403)
        st, _ = await self._req("POST", f"/api/v1/customer/orders/{ord1_id}/cancel", token=shop_b_token, json_body={"reason": "Yetkisiz"})
        self.assertEqual(st, 403)

        # Schedule in-person delivery & Deliver Order 1
        st, deliv_res = await self._req(
            "PUT",
            f"/api/v1/admin/orders/{ord1_id}/delivery",
            token=admin_token,
            json_body={
                "delivery_method": "in_person_pickup",
                "pickup_location": "İstoç Merkez Depo Peron 2",
                "meeting_date": "2026-12-03",
                "meeting_time": "14:00",
                "delivery_instructions": "Girişte sipariş numarasını belirtiniz.",
            },
        )
        self.assertEqual(st, 200)
        self.assertEqual(deliv_res["order"]["status"], "meeting_scheduled")

        # 13 & 14. Deliver order and attempt duplicate delivery -> stock deducted ONCE, accounting posted ONCE
        st, _ = await self._req("POST", f"/api/v1/admin/orders/{ord1_id}/status", token=admin_token, json_body={"status": "delivered"})
        self.assertEqual(st, 200)
        st, _ = await self._req("POST", f"/api/v1/admin/orders/{ord1_id}/status", token=admin_token, json_body={"status": "delivered"})
        self.assertEqual(st, 200)

        _, inv_after_deliv = await self._req("GET", "/api/v1/admin/inventory", token=inv_token)
        prod_inv3 = next(x for x in inv_after_deliv["inventory"] if x["product_id"] == prod_id)
        self.assertEqual(prod_inv3["current_stock"], 10)  # 20 - 10 = 10 (NOT 0!)
        self.assertEqual(prod_inv3["reserved_stock"], 0)

        # 7 & 16. Change Product Price & Purchase Cost AFTER Order 1 -> Historical order & profit MUST NOT change!
        st, _ = await self._req(
            "PUT",
            f"/api/v1/admin/products/{prod_id}",
            token=admin_token,
            json_body={"wholesale_price": "220.00", "purchase_cost": "140.00"},
        )
        self.assertEqual(st, 200)

        st, ord1_admin_res = await self._req("GET", f"/api/v1/admin/orders/{ord1_id}", token=admin_token)
        self.assertEqual(st, 200)
        ord1_admin = ord1_admin_res["order"]
        self.assertEqual(ord1_admin["total_amount"], "1503.00")
        self.assertEqual(ord1_admin["total_cost_snapshot"], "1001.00")
        self.assertEqual(ord1_admin["gross_profit_snapshot"], "502.00")

        # Private supplier & purchase batch updates stock and WAC
        st, sup_res = await self._req(
            "POST",
            "/api/v1/admin/suppliers",
            token=admin_token,
            json_body={"supplier_name": "Anadolu İthalat Elektronik", "contact_person": "Ali Veli", "phone": "02120001122"},
        )
        self.assertEqual(st, 201)
        sup_id = sup_res["supplier"]["id"]

        st, pur_res = await self._req(
            "POST",
            "/api/v1/admin/purchases",
            token=admin_token,
            json_body={
                "supplier_id": sup_id,
                "invoice_reference": "FAT-2026-991",
                "payment_status": "paid",
                "items": [{"product_id": prod_id, "quantity": 10, "unit_purchase_cost": "120.00"}],
            },
        )
        self.assertEqual(st, 201)
        self.assertEqual(pur_res["purchase"]["total_cost"], "1200.00")

        # 18. Record Expense
        st, exp_cats = await self._req("GET", "/api/v1/admin/expenses/categories", token=acc_token)
        fuel_cat = next(c for c in exp_cats["categories"] if c["code"] == "fuel")
        st, _ = await self._req(
            "POST",
            "/api/v1/admin/expenses",
            token=acc_token,
            json_body={"expense_category_id": fuel_cat["id"], "title": "Dağıtım Aracı Yakıt", "amount": "102.00"},
        )
        self.assertEqual(st, 201)

        # 19. Partial Payment (delivered order is NOT auto-paid!)
        st, acc_before_pay = await self._req("GET", "/api/v1/admin/accounting/summary?preset=this_month", token=acc_token)
        self.assertEqual(st, 200)
        self.assertEqual(acc_before_pay["kpis"]["outstanding_customer_balances"], "1503.00")

        st, _ = await self._req(
            "POST",
            "/api/v1/admin/payments",
            token=acc_token,
            json_body={"business_id": shop_a_biz_id, "order_id": ord1_id, "amount": "503.00", "payment_method": "bank_transfer", "reference_no": "HAV-001"},
        )
        self.assertEqual(st, 201)

        # 17. Verify Exact Decimal Profit Calculations & Partial Outstanding Balance
        st, acc_summary = await self._req("GET", "/api/v1/admin/accounting/summary?preset=this_month", token=acc_token)
        kpis = acc_summary["kpis"]
        self.assertEqual(kpis["total_delivered_sales"], "1503.00")
        self.assertEqual(kpis["total_purchase_costs"], "1001.00")
        self.assertEqual(kpis["gross_profit"], "502.00")
        self.assertEqual(kpis["operating_expenses"], "102.00")
        self.assertEqual(kpis["net_profit"], "400.00")
        self.assertEqual(kpis["total_collected_payments"], "503.00")
        self.assertEqual(kpis["outstanding_customer_balances"], "1000.00")

        # 15. Return flow on a second delivered order -> verify reversal accounting entries
        st, ord2_res = await self._req(
            "POST",
            "/api/v1/customer/orders",
            token=shop_b_token,
            json_body={"items": [{"product_id": prod_id, "quantity": 2}]},
        )
        self.assertEqual(st, 201)
        ord2_id = ord2_res["order"]["id"]
        await self._req("POST", f"/api/v1/admin/orders/{ord2_id}/status", token=admin_token, json_body={"status": "delivered"})
        await self._req("POST", f"/api/v1/admin/orders/{ord2_id}/status", token=admin_token, json_body={"status": "returned", "note": "Müşteri iadesi"})

        st, acc_after_ret = await self._req("GET", "/api/v1/admin/accounting/summary?preset=this_month", token=acc_token)
        self.assertEqual(acc_after_ret["kpis"]["total_delivered_sales"], "1503.00")
        self.assertEqual(acc_after_ret["kpis"]["net_profit"], "400.00")

        # Suspend Shop A and verify audit logs recorded all critical actions
        st, _ = await self._req("POST", f"/api/v1/admin/businesses/{shop_a_biz_id}/status", token=admin_token, json_body={"status": "suspended", "reason": "Deneme askıya alma"})
        self.assertEqual(st, 200)

        st, roles_data = await self._req("GET", "/api/v1/admin/roles", token=admin_token)
        sales_role = next(r for r in roles_data["roles"] if r["code"] == "sales_manager")
        await self._req("PUT", f"/api/v1/admin/roles/{sales_role['id']}/permissions", token=admin_token, json_body={"permissions": sales_role["permissions"]})

        st, audit_res = await self._req("GET", "/api/v1/admin/audit-logs", token=admin_token)
        self.assertEqual(st, 200)
        actions = {log["action"] for log in audit_res["logs"]}
        for required_action in [
            "PRODUCT_PRICE_CHANGED",
            "PURCHASE_COST_CHANGED",
            "ORDER_CANCELLED",
            "PAYMENT_RECORDED",
            "EXPENSE_CREATED",
            "USER_SUSPENDED",
            "STAFF_PERMISSIONS_CHANGED",
            "ORDER_DELIVERED",
            "ORDER_RETURNED",
        ]:
            self.assertIn(required_action, actions)

        # Verify Reports & CSV/Excel Exports work cleanly
        st, rep_res = await self._req("GET", "/api/v1/admin/reports", token=acc_token)
        self.assertEqual(st, 200)
        self.assertIn("best_selling", rep_res)
        st, csv_text = await self._req("GET", "/api/v1/admin/export/orders?format=csv", token=acc_token)
        self.assertEqual(st, 200)
        self.assertIn("TT-", csv_text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
