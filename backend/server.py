"""TeknoTedarik Enterprise HTTP/REST API Server (aiohttp) with strict RBAC & security."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

from aiohttp import web

from .config import AppConfig, new_uuid
from .database import DatabaseManager
from .security import AuthContext, SlidingWindowRateLimiter
from .services.accounting_service import AccountingService
from .services.auth_service import AuthService
from .services.catalog_service import CatalogService
from .services.inventory_service import InventoryService
from .services.order_service import OrderService
from .services.reporting_service import ReportingService


ALLOWED_UPLOAD_EXT = {".png", ".jpg", ".jpeg", ".webp", ".svg", ".pdf"}
MAX_UPLOAD_BYTES = 5 * 1024 * 1024


class TeknoTedarikApp:
    """Wires services, routes, RBAC enforcement, and static PWA delivery."""

    def __init__(self, root_dir: Path, db_path: Path | None = None) -> None:
        self.root_dir = root_dir
        self.frontend_dir = root_dir / "frontend"
        self.config = AppConfig(root_dir)
        if db_path is not None:
            self.config.db_path = db_path
        self.db = DatabaseManager(self.config.db_path, self.config)

        self.auth_svc = AuthService(self.db, self.config)
        self.catalog_svc = CatalogService(self.db)
        self.inventory_svc = InventoryService(self.db)
        self.order_svc = OrderService(self.db)
        self.accounting_svc = AccountingService(self.db)
        self.reporting_svc = ReportingService(self.db, self.config, self.accounting_svc)
        self.rate_limiter = SlidingWindowRateLimiter(max_requests=60, window_seconds=60)

    def _extract_token(self, request: web.Request) -> str | None:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            return auth_header[7:].strip()
        cookie_tok = request.cookies.get("tekno_session")
        if cookie_tok:
            return cookie_tok.strip()
        return None

    def _require_auth(self, request: web.Request) -> AuthContext:
        ctx = self.auth_svc.resolve_token(self._extract_token(request))
        if not ctx:
            raise web.HTTPUnauthorized(
                text=json.dumps({"error": "Oturumunuz geçersiz veya süresi dolmuş. Lütfen giriş yapın."}, ensure_ascii=False),
                content_type="application/json",
            )
        return ctx

    def _require_permission(self, request: web.Request, perm: str) -> AuthContext:
        ctx = self._require_auth(request)
        if not ctx.has_permission(perm):
            raise web.HTTPForbidden(
                text=json.dumps({"error": f"Bu işlem için yetkiniz bulunmuyor ({perm})."}, ensure_ascii=False),
                content_type="application/json",
            )
        return ctx

    def _require_any_permission(self, request: web.Request, perms: tuple[str, ...]) -> AuthContext:
        ctx = self._require_auth(request)
        if not ctx.has_any_permission(perms):
            raise web.HTTPForbidden(
                text=json.dumps({"error": "Bu alana erişim yetkiniz bulunmuyor."}, ensure_ascii=False),
                content_type="application/json",
            )
        return ctx

    @staticmethod
    async def _json_body(request: web.Request) -> dict[str, Any]:
        try:
            data = await request.json()
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    @staticmethod
    def _json_resp(data: Any, status: int = 200) -> web.Response:
        return web.Response(
            text=json.dumps(data, ensure_ascii=False),
            status=status,
            content_type="application/json",
        )

    @staticmethod
    def _client_ip(request: web.Request) -> str:
        return request.headers.get("X-Forwarded-For", request.remote or "").split(",")[0].strip()

    @web.middleware
    async def error_middleware(self, request: web.Request, handler):
        try:
            return await handler(request)
        except web.HTTPException:
            raise
        except PermissionError as exc:
            return self._json_resp({"error": str(exc)}, status=403)
        except LookupError as exc:
            return self._json_resp({"error": str(exc)}, status=404)
        except ValueError as exc:
            return self._json_resp({"error": str(exc)}, status=400)
        except Exception as exc:
            return self._json_resp({"error": f"Sunucu hatası: {exc}"}, status=500)

    def build_web_app(self) -> web.Application:
        app = web.Application(middlewares=[self.error_middleware], client_max_size=8 * 1024 * 1024)

        # Health & Public Endpoints
        app.router.add_get("/api/v1/health", self.handle_health)
        app.router.add_get("/api/v1/public/bootstrap", self.handle_public_bootstrap)
        app.router.add_get("/api/v1/public/products", self.handle_public_products)
        app.router.add_get("/api/v1/public/categories", self.handle_public_categories)

        # Auth & Initial Admin Setup
        app.router.add_get("/api/v1/auth/setup-status", self.handle_setup_status)
        app.router.add_post("/api/v1/auth/setup-admin", self.handle_setup_admin)
        app.router.add_post("/api/v1/auth/register", self.handle_register)
        app.router.add_post("/api/v1/auth/login", self.handle_login)
        app.router.add_post("/api/v1/auth/logout", self.handle_logout)
        app.router.add_get("/api/v1/auth/me", self.handle_me)
        app.router.add_post("/api/v1/auth/change-password", self.handle_change_password)
        app.router.add_post("/api/v1/auth/forgot-password", self.handle_forgot_password)
        app.router.add_post("/api/v1/auth/reset-password", self.handle_reset_password)

        # Customer Portal Endpoints
        app.router.add_put("/api/v1/customer/profile", self.handle_customer_profile_update)
        app.router.add_post("/api/v1/customer/favorites/{product_id}", self.handle_toggle_favorite)
        app.router.add_get("/api/v1/customer/orders", self.handle_customer_orders)
        app.router.add_post("/api/v1/customer/orders", self.handle_submit_order)
        app.router.add_get("/api/v1/customer/orders/{order_id}", self.handle_customer_order_detail)
        app.router.add_post("/api/v1/customer/orders/{order_id}/cancel", self.handle_customer_cancel)
        app.router.add_post("/api/v1/customer/orders/{order_id}/return", self.handle_customer_return)

        # Notifications (Customer + Staff)
        app.router.add_get("/api/v1/notifications", self.handle_list_notifications)
        app.router.add_post("/api/v1/notifications/read", self.handle_mark_notifications_read)

        # Admin: Overview & Catalog
        app.router.add_get("/api/v1/admin/overview", self.handle_admin_overview)
        app.router.add_get("/api/v1/admin/products", self.handle_admin_products)
        app.router.add_post("/api/v1/admin/products", self.handle_admin_create_product)
        app.router.add_put("/api/v1/admin/products/{product_id}", self.handle_admin_update_product)
        app.router.add_post("/api/v1/admin/products/{product_id}/duplicate", self.handle_admin_duplicate_product)
        app.router.add_post("/api/v1/admin/products/bulk-price", self.handle_admin_bulk_price)
        app.router.add_post("/api/v1/admin/products/import-csv", self.handle_admin_import_csv)
        app.router.add_get("/api/v1/admin/categories", self.handle_admin_categories)
        app.router.add_post("/api/v1/admin/categories", self.handle_admin_create_category)
        app.router.add_put("/api/v1/admin/categories/{category_id}", self.handle_admin_update_category)

        # Admin: Inventory & Warehouses
        app.router.add_get("/api/v1/admin/warehouses", self.handle_admin_warehouses)
        app.router.add_post("/api/v1/admin/warehouses", self.handle_admin_create_warehouse)
        app.router.add_post("/api/v1/admin/warehouses/transfer", self.handle_admin_warehouse_transfer)
        app.router.add_get("/api/v1/admin/inventory", self.handle_admin_inventory)
        app.router.add_post("/api/v1/admin/inventory/adjust", self.handle_admin_adjust_stock)
        app.router.add_get("/api/v1/admin/inventory/movements", self.handle_admin_movements)

        # Admin: Private Suppliers & Purchasing
        app.router.add_get("/api/v1/admin/suppliers", self.handle_admin_suppliers)
        app.router.add_post("/api/v1/admin/suppliers", self.handle_admin_create_supplier)
        app.router.add_get("/api/v1/admin/purchases", self.handle_admin_purchases)
        app.router.add_post("/api/v1/admin/purchases", self.handle_admin_record_purchase)

        # Admin: Orders & In-Person Delivery
        app.router.add_get("/api/v1/admin/orders", self.handle_admin_orders)
        app.router.add_get("/api/v1/admin/orders/{order_id}", self.handle_admin_order_detail)
        app.router.add_post("/api/v1/admin/orders/{order_id}/status", self.handle_admin_order_status)
        app.router.add_put("/api/v1/admin/orders/{order_id}/delivery", self.handle_admin_delivery_update)

        # Admin: Customers CRM
        app.router.add_get("/api/v1/admin/businesses", self.handle_admin_businesses)
        app.router.add_post("/api/v1/admin/businesses/{business_id}/status", self.handle_admin_business_status)
        app.router.add_get("/api/v1/admin/businesses/{business_id}/notes", self.handle_admin_business_notes)
        app.router.add_post("/api/v1/admin/businesses/{business_id}/notes", self.handle_admin_add_business_note)
        app.router.add_get("/api/v1/admin/businesses/{business_id}/statement", self.handle_admin_shop_statement)

        # Admin: Accounting, Expenses, Payments & Profit Calculator
        app.router.add_get("/api/v1/admin/accounting/summary", self.handle_admin_accounting_summary)
        app.router.add_get("/api/v1/admin/expenses/categories", self.handle_admin_expense_categories)
        app.router.add_get("/api/v1/admin/expenses", self.handle_admin_expenses)
        app.router.add_post("/api/v1/admin/expenses", self.handle_admin_create_expense)
        app.router.add_get("/api/v1/admin/payments", self.handle_admin_payments)
        app.router.add_post("/api/v1/admin/payments", self.handle_admin_record_payment)
        app.router.add_post("/api/v1/admin/profit-calculator", self.handle_admin_profit_calc)
        app.router.add_get("/api/v1/admin/profit-calculator/notes", self.handle_admin_profit_notes)
        app.router.add_post("/api/v1/admin/profit-calculator/notes", self.handle_admin_save_profit_note)

        # Admin: Reports, Exports, Backups, Staff/RBAC, CMS, Settings, Audit, Uploads
        app.router.add_get("/api/v1/admin/reports", self.handle_admin_reports)
        app.router.add_get("/api/v1/admin/export/{dataset}", self.handle_admin_export)
        app.router.add_post("/api/v1/admin/backups", self.handle_admin_backup)
        app.router.add_get("/api/v1/admin/staff", self.handle_admin_staff)
        app.router.add_post("/api/v1/admin/staff", self.handle_admin_create_staff)
        app.router.add_put("/api/v1/admin/staff/{staff_id}", self.handle_admin_update_staff)
        app.router.add_get("/api/v1/admin/roles", self.handle_admin_roles)
        app.router.add_post("/api/v1/admin/roles", self.handle_admin_create_role)
        app.router.add_put("/api/v1/admin/roles/{role_id}/permissions", self.handle_admin_update_role_perms)
        app.router.add_put("/api/v1/admin/cms/{section_key}", self.handle_admin_update_cms)
        app.router.add_get("/api/v1/admin/settings", self.handle_admin_get_settings)
        app.router.add_put("/api/v1/admin/settings", self.handle_admin_update_settings)
        app.router.add_get("/api/v1/admin/audit-logs", self.handle_admin_audit_logs)
        app.router.add_post("/api/v1/admin/uploads", self.handle_admin_upload)

        # Static PWA & Frontend Routes
        app.router.add_get("/", self.handle_index)
        app.router.add_get("/manifest.json", self.handle_manifest)
        app.router.add_get("/sw.js", self.handle_sw)
        app.router.add_static("/uploads", self.config.uploads_dir, show_index=False)
        if self.frontend_dir.exists():
            app.router.add_static("/css", self.frontend_dir / "css", show_index=False)
            app.router.add_static("/js", self.frontend_dir / "js", show_index=False)
            app.router.add_static("/assets", self.frontend_dir / "assets", show_index=False)

        return app

    # ------------------------------------------------------------------
    # Public & Auth Handlers
    # ------------------------------------------------------------------
    async def handle_health(self, request: web.Request) -> web.Response:
        return self._json_resp({
            "status": "ok",
            "service": "teknotedarik-enterprise-b2b",
            "currency": "TRY",
            "timezone": "Europe/Istanbul",
            "needs_admin_setup": self.auth_svc.needs_admin_setup(),
        })

    async def handle_public_bootstrap(self, request: web.Request) -> web.Response:
        token = self._extract_token(request)
        auth = self.auth_svc.resolve_token(token)
        cms = self.reporting_svc.get_public_cms()
        categories = self.catalog_svc.list_categories(include_inactive=False)
        products = self.catalog_svc.list_public_products(
            page=1,
            page_size=24,
            business_id=auth.business_id if auth else None,
        )
        user_ctx = self.auth_svc.get_user_context(auth.profile_id) if auth else None
        return self._json_resp({
            "cms": cms,
            "categories": categories,
            "products": products,
            "user": user_ctx,
            "needs_admin_setup": self.auth_svc.needs_admin_setup(),
        })

    async def handle_public_products(self, request: web.Request) -> web.Response:
        auth = self.auth_svc.resolve_token(self._extract_token(request))
        q = request.query
        data = self.catalog_svc.list_public_products(
            search=q.get("search", ""),
            category_id=q.get("category_id", ""),
            featured_only=q.get("featured", "") == "1",
            page=int(q.get("page", "1") or 1),
            page_size=int(q.get("page_size", "24") or 24),
            business_id=auth.business_id if auth else None,
        )
        return self._json_resp(data)

    async def handle_public_categories(self, request: web.Request) -> web.Response:
        return self._json_resp({"categories": self.catalog_svc.list_categories(include_inactive=False)})

    async def handle_setup_status(self, request: web.Request) -> web.Response:
        return self._json_resp({"needs_admin_setup": self.auth_svc.needs_admin_setup()})

    async def handle_setup_admin(self, request: web.Request) -> web.Response:
        if not self.rate_limiter.check(f"setup:{self._client_ip(request)}"):
            return self._json_resp({"error": "Çok fazla deneme. Lütfen biraz bekleyin."}, status=429)
        body = await self._json_body(request)
        res = self.auth_svc.setup_initial_admin(
            setup_token=str(body.get("setup_token", "")),
            first_name=str(body.get("first_name", "")),
            last_name=str(body.get("last_name", "")),
            email=str(body.get("email", "")),
            password=str(body.get("password", "")),
            phone=str(body.get("phone", "")),
            ip_address=self._client_ip(request),
        )
        resp = self._json_resp(res, status=201)
        resp.set_cookie("tekno_session", res["token"], httponly=True, samesite="Lax", path="/")
        return resp

    async def handle_register(self, request: web.Request) -> web.Response:
        if not self.rate_limiter.check(f"reg:{self._client_ip(request)}"):
            return self._json_resp({"error": "Çok fazla kayıt denemesi."}, status=429)
        body = await self._json_body(request)
        res = self.auth_svc.register_customer(body, ip_address=self._client_ip(request))
        resp = self._json_resp(res, status=201)
        resp.set_cookie("tekno_session", res["token"], httponly=True, samesite="Lax", path="/")
        return resp

    async def handle_login(self, request: web.Request) -> web.Response:
        if not self.rate_limiter.check(f"login:{self._client_ip(request)}"):
            return self._json_resp({"error": "Çok fazla giriş denemesi. Lütfen bekleyin."}, status=429)
        body = await self._json_body(request)
        res = self.auth_svc.login(
            str(body.get("email", "")),
            str(body.get("password", "")),
            staff_only=bool(body.get("staff_only", False)),
            ip_address=self._client_ip(request),
        )
        resp = self._json_resp(res)
        resp.set_cookie("tekno_session", res["token"], httponly=True, samesite="Lax", path="/")
        return resp

    async def handle_logout(self, request: web.Request) -> web.Response:
        resp = self._json_resp({"ok": True})
        resp.del_cookie("tekno_session", path="/")
        return resp

    async def handle_me(self, request: web.Request) -> web.Response:
        auth = self._require_auth(request)
        return self._json_resp({"user": self.auth_svc.get_user_context(auth.profile_id)})

    async def handle_change_password(self, request: web.Request) -> web.Response:
        auth = self._require_auth(request)
        body = await self._json_body(request)
        self.auth_svc.change_password(auth, str(body.get("current_password", "")), str(body.get("new_password", "")))
        return self._json_resp({"message": "Şifreniz başarıyla güncellendi."})

    async def handle_forgot_password(self, request: web.Request) -> web.Response:
        body = await self._json_body(request)
        res = self.auth_svc.request_password_reset(str(body.get("email", "")))
        return self._json_resp(res)

    async def handle_reset_password(self, request: web.Request) -> web.Response:
        body = await self._json_body(request)
        self.auth_svc.confirm_password_reset(
            str(body.get("email", "")), str(body.get("token", "")), str(body.get("new_password", ""))
        )
        return self._json_resp({"message": "Şifreniz sıfırlandı. Yeni şifrenizle giriş yapabilirsiniz."})

    # ------------------------------------------------------------------
    # Customer Portal Handlers
    # ------------------------------------------------------------------
    async def handle_customer_profile_update(self, request: web.Request) -> web.Response:
        auth = self._require_auth(request)
        body = await self._json_body(request)
        return self._json_resp({"user": self.auth_svc.update_customer_profile(auth, body)})

    async def handle_toggle_favorite(self, request: web.Request) -> web.Response:
        auth = self._require_auth(request)
        if not auth.business_id:
            raise PermissionError("Favori işlemi yalnızca bayi hesapları içindir.")
        res = self.catalog_svc.toggle_favorite(auth.business_id, request.match_info["product_id"])
        return self._json_resp(res)

    async def handle_customer_orders(self, request: web.Request) -> web.Response:
        auth = self._require_auth(request)
        if auth.is_staff:
            raise PermissionError("Bu uç nokta müşteri siparişleri içindir.")
        return self._json_resp({"orders": self.order_svc.list_customer_orders(auth)})

    async def handle_submit_order(self, request: web.Request) -> web.Response:
        auth = self._require_auth(request)
        body = await self._json_body(request)
        order = self.order_svc.submit_order(auth, body)
        return self._json_resp({"order": order}, status=201)

    async def handle_customer_order_detail(self, request: web.Request) -> web.Response:
        auth = self._require_auth(request)
        order = self.order_svc.get_customer_order(auth, request.match_info["order_id"])
        return self._json_resp({"order": order})

    async def handle_customer_cancel(self, request: web.Request) -> web.Response:
        auth = self._require_auth(request)
        body = await self._json_body(request)
        order = self.order_svc.request_customer_cancellation(auth, request.match_info["order_id"], str(body.get("reason", "")))
        return self._json_resp({"order": order})

    async def handle_customer_return(self, request: web.Request) -> web.Response:
        auth = self._require_auth(request)
        body = await self._json_body(request)
        order = self.order_svc.request_customer_return(auth, request.match_info["order_id"], str(body.get("reason", "")))
        return self._json_resp({"order": order})

    # ------------------------------------------------------------------
    # Notifications
    # ------------------------------------------------------------------
    async def handle_list_notifications(self, request: web.Request) -> web.Response:
        auth = self._require_auth(request)
        return self._json_resp({"notifications": self.reporting_svc.list_notifications(auth)})

    async def handle_mark_notifications_read(self, request: web.Request) -> web.Response:
        auth = self._require_auth(request)
        body = await self._json_body(request)
        return self._json_resp(self.reporting_svc.mark_notifications_read(auth, body.get("notification_id")))

    # ------------------------------------------------------------------
    # Admin Handlers
    # ------------------------------------------------------------------
    async def handle_admin_overview(self, request: web.Request) -> web.Response:
        auth = self._require_auth(request)
        if not auth.is_staff:
            raise PermissionError("Yönetici paneline erişim yetkiniz yok.")
        with self.db.read() as conn:
            pending_biz = conn.execute("SELECT COUNT(*) AS c FROM businesses WHERE status = 'pending'").fetchone()["c"]
            approved_biz = conn.execute("SELECT COUNT(*) AS c FROM businesses WHERE status = 'approved'").fetchone()["c"]
            new_orders = conn.execute("SELECT COUNT(*) AS c FROM orders WHERE status IN ('new','confirmed','preparing')").fetchone()["c"]
            delivered_orders = conn.execute("SELECT COUNT(*) AS c FROM orders WHERE status = 'delivered'").fetchone()["c"]
            active_products = conn.execute("SELECT COUNT(*) AS c FROM products WHERE status = 'active'").fetchone()["c"]
            low_stock = conn.execute(
                """SELECT COUNT(*) AS c FROM inventory i JOIN products p ON p.id = i.product_id
                   WHERE p.status = 'active' AND (i.current_stock - i.reserved_stock) <= p.low_stock_threshold"""
            ).fetchone()["c"]

        payload: dict[str, Any] = {
            "counts": {
                "pending_businesses": pending_biz,
                "approved_businesses": approved_biz,
                "active_orders": new_orders,
                "delivered_orders": delivered_orders,
                "active_products": active_products,
                "low_stock_alerts": low_stock,
            }
        }
        if auth.has_permission("accounting.view"):
            payload["financials"] = self.accounting_svc.get_financial_dashboard("this_month")["kpis"]
        return self._json_resp(payload)

    async def handle_admin_products(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "products.view")
        q = request.query
        data = self.catalog_svc.list_admin_products(
            include_costs=auth.has_permission("products.view_cost"),
            search=q.get("search", ""),
            category_id=q.get("category_id", ""),
            status=q.get("status", ""),
            page=int(q.get("page", "1") or 1),
            page_size=int(q.get("page_size", "50") or 50),
        )
        return self._json_resp(data)

    async def handle_admin_create_product(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "products.manage")
        body = await self._json_body(request)
        return self._json_resp({"product": self.catalog_svc.create_product(auth, body)}, status=201)

    async def handle_admin_update_product(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "products.manage")
        body = await self._json_body(request)
        return self._json_resp({"product": self.catalog_svc.update_product(auth, request.match_info["product_id"], body)})

    async def handle_admin_duplicate_product(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "products.manage")
        return self._json_resp({"product": self.catalog_svc.duplicate_product(auth, request.match_info["product_id"])}, status=201)

    async def handle_admin_bulk_price(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "products.manage")
        body = await self._json_body(request)
        return self._json_resp(
            self.catalog_svc.bulk_update_prices(
                auth, body.get("product_ids", []), str(body.get("mode", "")), str(body.get("value", "0"))
            )
        )

    async def handle_admin_import_csv(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "products.manage")
        body = await self._json_body(request)
        return self._json_resp(self.catalog_svc.import_products_csv(auth, str(body.get("csv_text", ""))))

    async def handle_admin_categories(self, request: web.Request) -> web.Response:
        self._require_any_permission(request, ("categories.manage", "products.view", "products.manage"))
        return self._json_resp({"categories": self.catalog_svc.list_categories(include_inactive=True)})

    async def handle_admin_create_category(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "categories.manage")
        body = await self._json_body(request)
        return self._json_resp({"category": self.catalog_svc.create_category(auth, body)}, status=201)

    async def handle_admin_update_category(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "categories.manage")
        body = await self._json_body(request)
        return self._json_resp({"category": self.catalog_svc.update_category(auth, request.match_info["category_id"], body)})

    async def handle_admin_warehouses(self, request: web.Request) -> web.Response:
        self._require_any_permission(request, ("warehouses.manage", "inventory.view"))
        return self._json_resp({"warehouses": self.inventory_svc.list_warehouses()})

    async def handle_admin_create_warehouse(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "warehouses.manage")
        body = await self._json_body(request)
        return self._json_resp({"warehouse": self.inventory_svc.create_warehouse(auth, body)}, status=201)

    async def handle_admin_warehouse_transfer(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "warehouses.manage")
        body = await self._json_body(request)
        return self._json_resp(
            self.inventory_svc.transfer_warehouse_stock(
                auth,
                product_id=str(body.get("product_id", "")),
                from_warehouse_id=str(body.get("from_warehouse_id", "")),
                to_warehouse_id=str(body.get("to_warehouse_id", "")),
                quantity=int(body.get("quantity", 0) or 0),
                explanation=str(body.get("explanation", "")),
            )
        )

    async def handle_admin_inventory(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "inventory.view")
        q = request.query
        items = self.inventory_svc.list_inventory(
            warehouse_id=q.get("warehouse_id", ""),
            low_stock_only=q.get("low_stock", "") == "1",
            include_costs=auth.has_permission("products.view_cost"),
        )
        return self._json_resp({"inventory": items})

    async def handle_admin_adjust_stock(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "inventory.manage")
        body = await self._json_body(request)
        items = self.inventory_svc.adjust_stock(auth, body)
        return self._json_resp({"inventory": items})

    async def handle_admin_movements(self, request: web.Request) -> web.Response:
        self._require_permission(request, "inventory.view")
        return self._json_resp({"movements": self.inventory_svc.list_stock_movements(request.query.get("product_id", ""))})

    async def handle_admin_suppliers(self, request: web.Request) -> web.Response:
        self._require_permission(request, "purchasing.view")
        return self._json_resp({"suppliers": self.inventory_svc.list_suppliers()})

    async def handle_admin_create_supplier(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "purchasing.manage")
        body = await self._json_body(request)
        return self._json_resp({"supplier": self.inventory_svc.create_supplier(auth, body)}, status=201)

    async def handle_admin_purchases(self, request: web.Request) -> web.Response:
        self._require_permission(request, "purchasing.view")
        return self._json_resp({"purchases": self.inventory_svc.list_purchases()})

    async def handle_admin_record_purchase(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "purchasing.manage")
        body = await self._json_body(request)
        return self._json_resp({"purchase": self.inventory_svc.record_purchase(auth, body)}, status=201)

    async def handle_admin_orders(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "orders.view")
        q = request.query
        return self._json_resp({
            "orders": self.order_svc.list_admin_orders(
                auth, status=q.get("status", ""), search=q.get("search", ""), business_id=q.get("business_id", "")
            )
        })

    async def handle_admin_order_detail(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "orders.view")
        return self._json_resp({"order": self.order_svc.get_admin_order(auth, request.match_info["order_id"])})

    async def handle_admin_order_status(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "orders.manage")
        body = await self._json_body(request)
        order = self.order_svc.update_order_status(
            auth, request.match_info["order_id"], str(body.get("status", "")), str(body.get("note", ""))
        )
        return self._json_resp({"order": order})

    async def handle_admin_delivery_update(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "orders.manage")
        body = await self._json_body(request)
        order = self.order_svc.update_delivery(auth, request.match_info["order_id"], body)
        return self._json_resp({"order": order})

    async def handle_admin_businesses(self, request: web.Request) -> web.Response:
        self._require_permission(request, "customers.view")
        q = request.query
        return self._json_resp({
            "businesses": self.auth_svc.list_businesses(status_filter=q.get("status", ""), search=q.get("search", ""))
        })

    async def handle_admin_business_status(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "customers.manage")
        body = await self._json_body(request)
        biz = self.auth_svc.update_business_status(
            auth, request.match_info["business_id"], str(body.get("status", "")), str(body.get("reason", ""))
        )
        return self._json_resp({"business": biz})

    async def handle_admin_business_notes(self, request: web.Request) -> web.Response:
        self._require_permission(request, "customers.view")
        return self._json_resp({"notes": self.auth_svc.get_business_notes(request.match_info["business_id"])})

    async def handle_admin_add_business_note(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "customers.manage")
        body = await self._json_body(request)
        note = self.auth_svc.add_customer_note(
            auth, request.match_info["business_id"], str(body.get("note", "")), bool(body.get("is_pinned", False))
        )
        return self._json_resp({"note": note}, status=201)

    async def handle_admin_shop_statement(self, request: web.Request) -> web.Response:
        self._require_permission(request, "accounting.view")
        return self._json_resp(self.accounting_svc.get_shop_financial_statement(request.match_info["business_id"]))

    async def handle_admin_accounting_summary(self, request: web.Request) -> web.Response:
        self._require_permission(request, "accounting.view")
        q = request.query
        return self._json_resp(
            self.accounting_svc.get_financial_dashboard(
                preset=q.get("preset", "this_month"),
                start_date=q.get("start_date", ""),
                end_date=q.get("end_date", ""),
            )
        )

    async def handle_admin_expense_categories(self, request: web.Request) -> web.Response:
        self._require_permission(request, "accounting.view")
        return self._json_resp({"categories": self.accounting_svc.list_expense_categories()})

    async def handle_admin_expenses(self, request: web.Request) -> web.Response:
        self._require_permission(request, "accounting.view")
        q = request.query
        return self._json_resp({
            "expenses": self.accounting_svc.list_expenses(
                start_date=q.get("start_date", ""), end_date=q.get("end_date", ""), category_id=q.get("category_id", "")
            )
        })

    async def handle_admin_create_expense(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "accounting.manage")
        body = await self._json_body(request)
        return self._json_resp({"expense": self.accounting_svc.create_expense(auth, body)}, status=201)

    async def handle_admin_payments(self, request: web.Request) -> web.Response:
        self._require_permission(request, "accounting.view")
        q = request.query
        return self._json_resp({
            "payments": self.accounting_svc.list_payments(
                business_id=q.get("business_id", ""), start_date=q.get("start_date", ""), end_date=q.get("end_date", "")
            )
        })

    async def handle_admin_record_payment(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "accounting.manage")
        body = await self._json_body(request)
        return self._json_resp({"payment": self.accounting_svc.record_payment(auth, body)}, status=201)

    async def handle_admin_profit_calc(self, request: web.Request) -> web.Response:
        self._require_permission(request, "accounting.view")
        body = await self._json_body(request)
        return self._json_resp({"calculation": self.accounting_svc.calculate_profit_simulation(body)})

    async def handle_admin_profit_notes(self, request: web.Request) -> web.Response:
        self._require_permission(request, "accounting.view")
        return self._json_resp({"notes": self.accounting_svc.list_profit_calculator_notes()})

    async def handle_admin_save_profit_note(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "accounting.view")
        body = await self._json_body(request)
        return self._json_resp({"note": self.accounting_svc.save_profit_calculator_note(auth, body)}, status=201)

    async def handle_admin_reports(self, request: web.Request) -> web.Response:
        self._require_permission(request, "reports.view")
        q = request.query
        return self._json_resp(
            self.reporting_svc.get_reports_bundle(
                preset=q.get("preset", "this_year"),
                start_date=q.get("start_date", ""),
                end_date=q.get("end_date", ""),
            )
        )

    async def handle_admin_export(self, request: web.Request) -> web.Response:
        auth = self._require_any_permission(request, ("reports.view", "products.view", "orders.view", "inventory.view", "customers.view"))
        dataset = request.match_info["dataset"]
        fmt = request.query.get("format", "csv")
        include_fin = auth.has_any_permission(("accounting.view", "products.view_cost"))
        data_bytes, ctype, filename = self.reporting_svc.export_dataset(dataset, fmt=fmt, include_financials=include_fin)
        return web.Response(
            body=data_bytes,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
            content_type=ctype.split(";")[0],
            charset="utf-8",
        )

    async def handle_admin_backup(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "settings.manage")
        return self._json_resp({"backup": self.reporting_svc.create_backup_snapshot(auth)}, status=201)

    async def handle_admin_staff(self, request: web.Request) -> web.Response:
        self._require_permission(request, "staff.manage")
        return self._json_resp({"staff": self.auth_svc.list_staff()})

    async def handle_admin_create_staff(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "staff.manage")
        body = await self._json_body(request)
        return self._json_resp({"staff": self.auth_svc.create_staff_account(auth, body)}, status=201)

    async def handle_admin_update_staff(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "staff.manage")
        body = await self._json_body(request)
        return self._json_resp({"staff": self.auth_svc.update_staff_member(auth, request.match_info["staff_id"], body)})

    async def handle_admin_roles(self, request: web.Request) -> web.Response:
        self._require_permission(request, "staff.manage")
        return self._json_resp(self.auth_svc.list_roles_and_permissions())

    async def handle_admin_create_role(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "staff.manage")
        body = await self._json_body(request)
        return self._json_resp({"role": self.auth_svc.create_custom_role(auth, body)}, status=201)

    async def handle_admin_update_role_perms(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "staff.manage")
        body = await self._json_body(request)
        return self._json_resp(
            self.auth_svc.update_role_permissions(auth, request.match_info["role_id"], body.get("permissions", []))
        )

    async def handle_admin_update_cms(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "cms.manage")
        body = await self._json_body(request)
        return self._json_resp({"section": self.reporting_svc.update_cms_section(auth, request.match_info["section_key"], body)})

    async def handle_admin_get_settings(self, request: web.Request) -> web.Response:
        self._require_permission(request, "settings.manage")
        return self._json_resp({"settings": self.reporting_svc.get_company_settings()})

    async def handle_admin_update_settings(self, request: web.Request) -> web.Response:
        auth = self._require_permission(request, "settings.manage")
        body = await self._json_body(request)
        return self._json_resp({"settings": self.reporting_svc.update_company_settings(auth, body)})

    async def handle_admin_audit_logs(self, request: web.Request) -> web.Response:
        self._require_permission(request, "audit.view")
        return self._json_resp({"logs": self.reporting_svc.list_audit_logs(action_filter=request.query.get("action", ""))})

    async def handle_admin_upload(self, request: web.Request) -> web.Response:
        self._require_any_permission(request, ("products.manage", "accounting.manage", "cms.manage"))
        body = await self._json_body(request)
        filename = Path(str(body.get("filename", "dosya.png"))).name
        ext = Path(filename).suffix.lower()
        if ext not in ALLOWED_UPLOAD_EXT:
            raise ValueError("Desteklenmeyen dosya formatı. İzin verilenler: PNG, JPG, WEBP, SVG, PDF.")
        b64_data = str(body.get("data_base64", ""))
        if "," in b64_data:
            b64_data = b64_data.split(",", 1)[1]
        raw = base64.b64decode(b64_data)
        if len(raw) > MAX_UPLOAD_BYTES:
            raise ValueError("Dosya boyutu 5 MB sınırını aşamaz.")
        safe_name = f"{new_uuid()}{ext}"
        (self.config.uploads_dir / safe_name).write_bytes(raw)
        return self._json_resp({"url": f"/uploads/{safe_name}"}, status=201)

    # ------------------------------------------------------------------
    # Static Frontend & PWA
    # ------------------------------------------------------------------
    async def handle_index(self, request: web.Request) -> web.FileResponse:
        return web.FileResponse(self.frontend_dir / "index.html")

    async def handle_manifest(self, request: web.Request) -> web.FileResponse:
        return web.FileResponse(self.frontend_dir / "manifest.json", headers={"Content-Type": "application/manifest+json"})

    async def handle_sw(self, request: web.Request) -> web.FileResponse:
        return web.FileResponse(self.frontend_dir / "sw.js", headers={"Content-Type": "application/javascript"})


def create_app(root_dir: Path, db_path: Path | None = None) -> web.Application:
    return TeknoTedarikApp(root_dir, db_path=db_path).build_web_app()


def run_server(root_dir: Path, host: str = "127.0.0.1", port: int = 8090) -> None:
    app = create_app(root_dir)
    web.run_app(app, host=host, port=port, print=None)
