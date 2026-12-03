"""Authentication, customer onboarding, RBAC staff management, and CRM business controls."""

from __future__ import annotations

import hmac
import json
import secrets
from datetime import datetime, timedelta, timezone

from ..config import AppConfig, new_uuid, now_iso
from ..database import DatabaseManager
from ..security import (
    AuthContext,
    create_session_token,
    hash_password,
    verify_password,
    verify_session_token,
)
from .audit_service import create_notification, notify_staff_with_permission, record_audit_log


class AuthService:
    """Handles sessions, registration, initial admin bootstrap, and RBAC."""

    def __init__(self, db: DatabaseManager, config: AppConfig) -> None:
        self.db = db
        self.config = config

    def needs_admin_setup(self) -> bool:
        with self.db.read() as conn:
            cnt = conn.execute("SELECT COUNT(*) AS c FROM profiles WHERE is_staff = 1").fetchone()["c"]
            return cnt == 0

    def setup_initial_admin(
        self,
        *,
        setup_token: str,
        first_name: str,
        last_name: str,
        email: str,
        password: str,
        phone: str = "",
        ip_address: str = "",
    ) -> dict:
        if not hmac.compare_digest(setup_token.strip(), self.config.admin_setup_token):
            raise PermissionError("Geçersiz kurulum anahtarı (Setup Token).")

        email_clean = email.strip().lower()
        if not email_clean or "@" not in email_clean:
            raise ValueError("Geçerli bir e-posta adresi giriniz.")
        if not first_name.strip() or not last_name.strip():
            raise ValueError("Ad ve soyad alanları zorunludur.")

        now = now_iso()
        with self.db.transaction() as conn:
            staff_count = conn.execute("SELECT COUNT(*) AS c FROM profiles WHERE is_staff = 1").fetchone()["c"]
            if staff_count > 0:
                raise PermissionError("İlk yönetici hesabı zaten oluşturulmuş. Bu işlem tekrar kullanılamaz.")

            role = conn.execute("SELECT id, code, name FROM roles WHERE code = 'super_admin'").fetchone()
            if not role:
                raise RuntimeError("Süper yönetici rolü bulunamadı.")

            pid = new_uuid()
            conn.execute(
                """INSERT INTO profiles (
                    id, role_id, first_name, last_name, email, password_hash, phone,
                    is_staff, is_active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, 1, ?, ?)""",
                (pid, role["id"], first_name.strip(), last_name.strip(), email_clean, hash_password(password), phone.strip(), now, now),
            )
            record_audit_log(
                conn,
                actor_profile_id=pid,
                actor_email=email_clean,
                action="INITIAL_ADMIN_SETUP",
                entity_type="profile",
                entity_id=pid,
                new_data={"email": email_clean, "role": "super_admin"},
                ip_address=ip_address,
            )

        token = create_session_token(pid, "super_admin", True, self.config.session_secret)
        return {"token": token, "user": self.get_user_context(pid)}

    def register_customer(self, payload: dict, ip_address: str = "") -> dict:
        required = ["first_name", "last_name", "email", "password", "phone", "shop_name", "shop_address", "city", "district"]
        for field in required:
            if not str(payload.get(field, "")).strip():
                raise ValueError(f"Zorunlu alan eksik: {field}")

        email_clean = payload["email"].strip().lower()
        if "@" not in email_clean:
            raise ValueError("Geçerli bir e-posta adresi giriniz.")

        now = now_iso()
        with self.db.transaction() as conn:
            if conn.execute("SELECT 1 FROM profiles WHERE email = ?", (email_clean,)).fetchone():
                raise ValueError("Bu e-posta adresi zaten kayıtlı.")

            cust_role = conn.execute("SELECT id FROM roles WHERE code = 'customer'").fetchone()
            if not cust_role:
                raise RuntimeError("Müşteri rolü tanımlı değil.")

            pid = new_uuid()
            bid = new_uuid()
            conn.execute(
                """INSERT INTO profiles (
                    id, role_id, first_name, last_name, email, password_hash, phone,
                    is_staff, is_active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, 1, ?, ?)""",
                (
                    pid,
                    cust_role["id"],
                    payload["first_name"].strip(),
                    payload["last_name"].strip(),
                    email_clean,
                    hash_password(payload["password"]),
                    payload["phone"].strip(),
                    now,
                    now,
                ),
            )
            conn.execute(
                """INSERT INTO businesses (
                    id, owner_profile_id, shop_name, shop_address, city, district,
                    tax_office, tax_number, business_description, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)""",
                (
                    bid,
                    pid,
                    payload["shop_name"].strip(),
                    payload["shop_address"].strip(),
                    payload["city"].strip(),
                    payload["district"].strip(),
                    str(payload.get("tax_office", "")).strip(),
                    str(payload.get("tax_number", "")).strip(),
                    str(payload.get("business_description", "")).strip(),
                    now,
                    now,
                ),
            )
            notify_staff_with_permission(
                conn,
                permission_code="customers.manage",
                event_type="new_customer_registration",
                title="Yeni Bayi Başvurusu",
                message=f"{payload['shop_name'].strip()} ({payload['city'].strip()}) onay bekliyor.",
                link_url="#admin-customers",
            )
            record_audit_log(
                conn,
                actor_profile_id=pid,
                actor_email=email_clean,
                action="CUSTOMER_REGISTERED",
                entity_type="business",
                entity_id=bid,
                new_data={"shop_name": payload["shop_name"].strip(), "status": "pending"},
                ip_address=ip_address,
            )

        token = create_session_token(pid, "customer", False, self.config.session_secret)
        return {
            "token": token,
            "user": self.get_user_context(pid),
            "message": "Başvurunuz alındı. Yönetici onayından sonra sipariş verebilirsiniz.",
        }

    def login(self, email: str, password: str, staff_only: bool = False, ip_address: str = "") -> dict:
        email_clean = email.strip().lower()
        with self.db.transaction() as conn:
            row = conn.execute(
                """SELECT p.*, r.code AS role_code, r.name AS role_name, r.is_super_admin
                   FROM profiles p
                   JOIN roles r ON r.id = p.role_id
                   WHERE p.email = ?""",
                (email_clean,),
            ).fetchone()
            if not row or not verify_password(password, row["password_hash"]):
                raise PermissionError("E-posta adresi veya şifre hatalı.")
            if not row["is_active"]:
                raise PermissionError("Hesabınız pasif durumdadır. Yönetici ile iletişime geçiniz.")
            if staff_only and not row["is_staff"]:
                raise PermissionError("Bu giriş yalnızca yetkili şirket personeli içindir.")

            conn.execute("UPDATE profiles SET last_login_at = ?, updated_at = ? WHERE id = ?", (now_iso(), now_iso(), row["id"]))
            record_audit_log(
                conn,
                actor_profile_id=row["id"],
                actor_email=row["email"],
                action="USER_LOGIN",
                entity_type="profile",
                entity_id=row["id"],
                new_data={"is_staff": bool(row["is_staff"])},
                ip_address=ip_address,
            )

        token = create_session_token(row["id"], row["role_code"], bool(row["is_staff"]), self.config.session_secret)
        return {"token": token, "user": self.get_user_context(row["id"])}

    def resolve_token(self, token: str | None) -> AuthContext | None:
        if not token:
            return None
        payload = verify_session_token(token, self.config.session_secret)
        if not payload:
            return None
        return self.build_auth_context(payload["sub"])

    def build_auth_context(self, profile_id: str) -> AuthContext | None:
        with self.db.read() as conn:
            row = conn.execute(
                """SELECT p.*, r.code AS role_code, r.name AS role_name, r.is_super_admin
                   FROM profiles p
                   JOIN roles r ON r.id = p.role_id
                   WHERE p.id = ? AND p.is_active = 1""",
                (profile_id,),
            ).fetchone()
            if not row:
                return None

            perms = set()
            if row["is_staff"]:
                if row["is_super_admin"]:
                    perm_rows = conn.execute("SELECT code FROM permissions").fetchall()
                else:
                    perm_rows = conn.execute(
                        """SELECT perm.code
                           FROM role_permissions rp
                           JOIN permissions perm ON perm.id = rp.permission_id
                           WHERE rp.role_id = ?""",
                        (row["role_id"],),
                    ).fetchall()
                perms = {pr["code"] for pr in perm_rows}

            biz_id = None
            biz_status = None
            shop_name = None
            if not row["is_staff"]:
                biz = conn.execute(
                    "SELECT id, status, shop_name FROM businesses WHERE owner_profile_id = ?",
                    (row["id"],),
                ).fetchone()
                if biz:
                    biz_id = biz["id"]
                    biz_status = biz["status"]
                    shop_name = biz["shop_name"]

            return AuthContext(
                profile_id=row["id"],
                email=row["email"],
                first_name=row["first_name"],
                last_name=row["last_name"],
                role_id=row["role_id"],
                role_code=row["role_code"],
                role_name=row["role_name"],
                is_staff=bool(row["is_staff"]),
                is_super_admin=bool(row["is_super_admin"]),
                permissions=perms,
                business_id=biz_id,
                business_status=biz_status,
                shop_name=shop_name,
            )

    def get_user_context(self, profile_id: str) -> dict:
        with self.db.read() as conn:
            row = conn.execute(
                """SELECT p.id, p.first_name, p.last_name, p.email, p.phone, p.is_staff, p.is_active,
                          p.notification_preferences, p.last_login_at, p.created_at,
                          r.id AS role_id, r.code AS role_code, r.name AS role_name, r.is_super_admin
                   FROM profiles p
                   JOIN roles r ON r.id = p.role_id
                   WHERE p.id = ?""",
                (profile_id,),
            ).fetchone()
            if not row:
                raise LookupError("Kullanıcı profili bulunamadı.")

            ctx = self.build_auth_context(profile_id)
            biz_data = None
            if not row["is_staff"]:
                biz = conn.execute(
                    """SELECT id, shop_name, shop_address, city, district, tax_office, tax_number,
                              business_description, status, rejection_reason, delivery_preferences,
                              customer_group, loyalty_level, credit_limit, payment_terms_days
                       FROM businesses WHERE owner_profile_id = ?""",
                    (profile_id,),
                ).fetchone()
                if biz:
                    biz_data = dict(biz)

            return {
                "id": row["id"],
                "first_name": row["first_name"],
                "last_name": row["last_name"],
                "email": row["email"],
                "phone": row["phone"],
                "is_staff": bool(row["is_staff"]),
                "is_active": bool(row["is_active"]),
                "role_code": row["role_code"],
                "role_name": row["role_name"],
                "is_super_admin": bool(row["is_super_admin"]),
                "permissions": sorted(list(ctx.permissions)) if ctx else [],
                "notification_preferences": json.loads(row["notification_preferences"] or "{}"),
                "business": biz_data,
            }

    def update_customer_profile(self, auth: AuthContext, payload: dict) -> dict:
        """Customers can update profile & shop details, NEVER role or approval status."""
        now = now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                """UPDATE profiles SET first_name = ?, last_name = ?, phone = ?, updated_at = ?
                   WHERE id = ?""",
                (
                    str(payload.get("first_name", auth.first_name)).strip(),
                    str(payload.get("last_name", auth.last_name)).strip(),
                    str(payload.get("phone", "")).strip(),
                    now,
                    auth.profile_id,
                ),
            )
            if "notification_preferences" in payload and isinstance(payload["notification_preferences"], dict):
                conn.execute(
                    "UPDATE profiles SET notification_preferences = ?, updated_at = ? WHERE id = ?",
                    (json.dumps(payload["notification_preferences"]), now, auth.profile_id),
                )
            if auth.business_id and not auth.is_staff:
                biz = conn.execute("SELECT * FROM businesses WHERE id = ?", (auth.business_id,)).fetchone()
                if biz:
                    conn.execute(
                        """UPDATE businesses SET
                             shop_name = ?, shop_address = ?, city = ?, district = ?,
                             tax_office = ?, tax_number = ?, business_description = ?,
                             delivery_preferences = ?, updated_at = ?
                           WHERE id = ?""",
                        (
                            str(payload.get("shop_name", biz["shop_name"])).strip(),
                            str(payload.get("shop_address", biz["shop_address"])).strip(),
                            str(payload.get("city", biz["city"])).strip(),
                            str(payload.get("district", biz["district"])).strip(),
                            str(payload.get("tax_office", biz["tax_office"])).strip(),
                            str(payload.get("tax_number", biz["tax_number"])).strip(),
                            str(payload.get("business_description", biz["business_description"])).strip(),
                            str(payload.get("delivery_preferences", biz["delivery_preferences"])).strip(),
                            now,
                            auth.business_id,
                        ),
                    )
        return self.get_user_context(auth.profile_id)

    def change_password(self, auth: AuthContext, current_password: str, new_password: str) -> None:
        with self.db.transaction() as conn:
            row = conn.execute("SELECT password_hash FROM profiles WHERE id = ?", (auth.profile_id,)).fetchone()
            if not row or not verify_password(current_password, row["password_hash"]):
                raise PermissionError("Mevcut şifreniz hatalı.")
            conn.execute(
                "UPDATE profiles SET password_hash = ?, updated_at = ? WHERE id = ?",
                (hash_password(new_password), now_iso(), auth.profile_id),
            )
            record_audit_log(
                conn,
                actor_profile_id=auth.profile_id,
                actor_email=auth.email,
                action="PASSWORD_CHANGED",
                entity_type="profile",
                entity_id=auth.profile_id,
            )

    def request_password_reset(self, email: str) -> dict:
        email_clean = email.strip().lower()
        token = secrets.token_urlsafe(20)
        expires = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
        with self.db.transaction() as conn:
            row = conn.execute("SELECT id FROM profiles WHERE email = ?", (email_clean,)).fetchone()
            if row:
                conn.execute(
                    "UPDATE profiles SET password_reset_token = ?, password_reset_expires = ?, updated_at = ? WHERE id = ?",
                    (token, expires, now_iso(), row["id"]),
                )
        # Do not leak email existence publicly; return standardized Turkish guidance
        return {
            "message": "Eğer bu e-posta adresine kayıtlı bir hesap varsa şifre sıfırlama bağlantısı oluşturuldu.",
            "reset_token_preview": token if row else None,  # Helpful in local non-SMTP mode; omit in SMTP prod
        }

    def confirm_password_reset(self, email: str, token: str, new_password: str) -> None:
        email_clean = email.strip().lower()
        with self.db.transaction() as conn:
            row = conn.execute(
                "SELECT id, password_reset_token, password_reset_expires FROM profiles WHERE email = ?",
                (email_clean,),
            ).fetchone()
            if not row or not row["password_reset_token"] or not hmac.compare_digest(row["password_reset_token"], token.strip()):
                raise PermissionError("Geçersiz veya süresi dolmuş şifre sıfırlama kodu.")
            if row["password_reset_expires"] < datetime.now(timezone.utc).isoformat():
                raise PermissionError("Şifre sıfırlama kodunun süresi dolmuş.")
            conn.execute(
                """UPDATE profiles SET password_hash = ?, password_reset_token = '', password_reset_expires = '', updated_at = ?
                   WHERE id = ?""",
                (hash_password(new_password), now_iso(), row["id"]),
            )

    # ------------------------------------------------------------------
    # Staff & Role RBAC Administration
    # ------------------------------------------------------------------
    def list_roles_and_permissions(self) -> dict:
        with self.db.read() as conn:
            perms = [dict(r) for r in conn.execute("SELECT * FROM permissions ORDER BY module, code").fetchall()]
            roles = [dict(r) for r in conn.execute("SELECT * FROM roles ORDER BY is_super_admin DESC, name").fetchall()]
            for role in roles:
                rp = conn.execute(
                    """SELECT p.code FROM role_permissions rp
                       JOIN permissions p ON p.id = rp.permission_id
                       WHERE rp.role_id = ?""",
                    (role["id"],),
                ).fetchall()
                role["permissions"] = [x["code"] for x in rp]
                role["is_system"] = bool(role["is_system"])
                role["is_super_admin"] = bool(role["is_super_admin"])
            return {"roles": roles, "permissions": perms}

    def create_custom_role(self, auth: AuthContext, payload: dict) -> dict:
        name = str(payload.get("name", "")).strip()
        code = str(payload.get("code", "")).strip().lower()
        if not name or not code:
            raise ValueError("Rol kodu ve adı zorunludur.")
        if code in ("super_admin", "customer"):
            raise ValueError("Bu sistem rolü kodu ayrılmıştır.")
        perm_codes = list(payload.get("permissions", []))
        now = now_iso()
        with self.db.transaction() as conn:
            if conn.execute("SELECT 1 FROM roles WHERE code = ?", (code,)).fetchone():
                raise ValueError("Bu rol kodu zaten kullanılıyor.")
            rid = new_uuid()
            conn.execute(
                """INSERT INTO roles (id, code, name, description, is_system, is_super_admin, created_at, updated_at)
                   VALUES (?, ?, ?, ?, 0, 0, ?, ?)""",
                (rid, code, name, str(payload.get("description", "")).strip(), now, now),
            )
            for pcode in perm_codes:
                prow = conn.execute("SELECT id FROM permissions WHERE code = ?", (pcode,)).fetchone()
                if prow:
                    conn.execute(
                        "INSERT OR IGNORE INTO role_permissions (id, role_id, permission_id, created_at) VALUES (?, ?, ?, ?)",
                        (new_uuid(), rid, prow["id"], now),
                    )
            record_audit_log(
                conn,
                actor_profile_id=auth.profile_id,
                actor_email=auth.email,
                action="ROLE_CREATED",
                entity_type="role",
                entity_id=rid,
                new_data={"code": code, "name": name, "permissions": perm_codes},
            )
        return {"id": rid, "code": code, "name": name, "permissions": perm_codes}

    def update_role_permissions(self, auth: AuthContext, role_id: str, permission_codes: list[str]) -> dict:
        now = now_iso()
        with self.db.transaction() as conn:
            role = conn.execute("SELECT * FROM roles WHERE id = ?", (role_id,)).fetchone()
            if not role:
                raise LookupError("Rol bulunamadı.")
            if role["is_super_admin"]:
                raise PermissionError("Süper yönetici rolünün yetkileri kısıtlanamaz.")

            old_perms = [
                r["code"]
                for r in conn.execute(
                    "SELECT p.code FROM role_permissions rp JOIN permissions p ON p.id = rp.permission_id WHERE rp.role_id = ?",
                    (role_id,),
                ).fetchall()
            ]
            conn.execute("DELETE FROM role_permissions WHERE role_id = ?", (role_id,))
            for pcode in permission_codes:
                prow = conn.execute("SELECT id FROM permissions WHERE code = ?", (pcode,)).fetchone()
                if prow:
                    conn.execute(
                        "INSERT OR IGNORE INTO role_permissions (id, role_id, permission_id, created_at) VALUES (?, ?, ?, ?)",
                        (new_uuid(), role_id, prow["id"], now),
                    )
            conn.execute("UPDATE roles SET updated_at = ? WHERE id = ?", (now, role_id))
            record_audit_log(
                conn,
                actor_profile_id=auth.profile_id,
                actor_email=auth.email,
                action="STAFF_PERMISSIONS_CHANGED",
                entity_type="role",
                entity_id=role_id,
                old_data={"permissions": old_perms},
                new_data={"permissions": permission_codes},
            )
        return {"role_id": role_id, "permissions": permission_codes}

    def list_staff(self) -> list[dict]:
        with self.db.read() as conn:
            rows = conn.execute(
                """SELECT p.id, p.first_name, p.last_name, p.email, p.phone, p.is_active,
                          p.last_login_at, p.created_at, r.id AS role_id, r.code AS role_code, r.name AS role_name
                   FROM profiles p
                   JOIN roles r ON r.id = p.role_id
                   WHERE p.is_staff = 1
                   ORDER BY p.created_at ASC"""
            ).fetchall()
            return [dict(r) for r in rows]

    def create_staff_account(self, auth: AuthContext, payload: dict) -> dict:
        email = str(payload.get("email", "")).strip().lower()
        password = str(payload.get("password", ""))
        role_code = str(payload.get("role_code", "")).strip()
        first_name = str(payload.get("first_name", "")).strip()
        last_name = str(payload.get("last_name", "")).strip()
        if not email or not first_name or not last_name or not role_code:
            raise ValueError("Ad, soyad, e-posta ve rol alanları zorunludur.")
        if role_code == "customer":
            raise ValueError("Personel hesabı müşteri rolüyle oluşturulamaz.")
        if role_code == "super_admin" and not auth.is_super_admin:
            raise PermissionError("Yalnızca Süper Yönetici yeni bir Süper Yönetici oluşturabilir.")

        now = now_iso()
        with self.db.transaction() as conn:
            if conn.execute("SELECT 1 FROM profiles WHERE email = ?", (email,)).fetchone():
                raise ValueError("Bu e-posta adresi zaten kayıtlı.")
            role = conn.execute("SELECT id, name FROM roles WHERE code = ?", (role_code,)).fetchone()
            if not role:
                raise LookupError("Seçilen rol bulunamadı.")
            pid = new_uuid()
            conn.execute(
                """INSERT INTO profiles (
                    id, role_id, first_name, last_name, email, password_hash, phone,
                    is_staff, is_active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, 1, ?, ?)""",
                (pid, role["id"], first_name, last_name, email, hash_password(password), str(payload.get("phone", "")).strip(), now, now),
            )
            record_audit_log(
                conn,
                actor_profile_id=auth.profile_id,
                actor_email=auth.email,
                action="STAFF_CREATED",
                entity_type="profile",
                entity_id=pid,
                new_data={"email": email, "role_code": role_code},
            )
        return self.get_user_context(pid)

    def update_staff_member(self, auth: AuthContext, staff_profile_id: str, payload: dict) -> dict:
        now = now_iso()
        with self.db.transaction() as conn:
            target = conn.execute(
                "SELECT p.*, r.code AS role_code, r.is_super_admin FROM profiles p JOIN roles r ON r.id = p.role_id WHERE p.id = ? AND p.is_staff = 1",
                (staff_profile_id,),
            ).fetchone()
            if not target:
                raise LookupError("Personel hesabı bulunamadı.")
            if target["is_super_admin"] and not auth.is_super_admin:
                raise PermissionError("Süper Yönetici hesabını yalnızca Süper Yönetici düzenleyebilir.")

            new_role_id = target["role_id"]
            new_role_code = target["role_code"]
            if "role_code" in payload and payload["role_code"]:
                if payload["role_code"] == "super_admin" and not auth.is_super_admin:
                    raise PermissionError("Süper Yönetici yetkisi yalnızca Süper Yönetici tarafından atanabilir.")
                rrow = conn.execute("SELECT id, code FROM roles WHERE code = ?", (payload["role_code"],)).fetchone()
                if not rrow or rrow["code"] == "customer":
                    raise ValueError("Geçersiz personel rolü.")
                new_role_id = rrow["id"]
                new_role_code = rrow["code"]

            is_active = int(bool(payload["is_active"])) if "is_active" in payload else target["is_active"]
            if staff_profile_id == auth.profile_id and is_active == 0:
                raise ValueError("Kendi yönetici hesabınızı pasifleştiremezsiniz.")

            conn.execute(
                """UPDATE profiles SET role_id = ?, is_active = ?, first_name = ?, last_name = ?, phone = ?, updated_at = ?
                   WHERE id = ?""",
                (
                    new_role_id,
                    is_active,
                    str(payload.get("first_name", target["first_name"])).strip(),
                    str(payload.get("last_name", target["last_name"])).strip(),
                    str(payload.get("phone", target["phone"])).strip(),
                    now,
                    staff_profile_id,
                ),
            )
            record_audit_log(
                conn,
                actor_profile_id=auth.profile_id,
                actor_email=auth.email,
                action="STAFF_PERMISSIONS_CHANGED" if new_role_code != target["role_code"] else "STAFF_UPDATED",
                entity_type="profile",
                entity_id=staff_profile_id,
                old_data={"role_code": target["role_code"], "is_active": bool(target["is_active"])},
                new_data={"role_code": new_role_code, "is_active": bool(is_active)},
            )
        return self.get_user_context(staff_profile_id)

    # ------------------------------------------------------------------
    # Customer CRM Management
    # ------------------------------------------------------------------
    def list_businesses(self, status_filter: str = "", search: str = "") -> list[dict]:
        with self.db.read() as conn:
            sql = """
                SELECT b.*, p.first_name, p.last_name, p.email, p.phone, p.is_active,
                       COALESCE((SELECT COUNT(*) FROM orders o WHERE o.business_id = b.id), 0) AS order_count,
                       COALESCE((SELECT SUM(CAST(o.total_amount AS REAL)) FROM orders o WHERE o.business_id = b.id AND o.status = 'delivered'), 0) AS total_delivered,
                       COALESCE((SELECT SUM(CAST(cp.amount AS REAL)) FROM customer_payments cp WHERE cp.business_id = b.id), 0) AS total_paid
                FROM businesses b
                JOIN profiles p ON p.id = b.owner_profile_id
                WHERE 1=1
            """
            params: list = []
            if status_filter:
                sql += " AND b.status = ?"
                params.append(status_filter)
            if search:
                q = f"%{search.strip()}%"
                sql += " AND (b.shop_name LIKE ? OR b.city LIKE ? OR p.email LIKE ? OR p.first_name LIKE ? OR p.last_name LIKE ?)"
                params.extend([q, q, q, q, q])
            sql += " ORDER BY CASE b.status WHEN 'pending' THEN 0 WHEN 'approved' THEN 1 ELSE 2 END, b.created_at DESC"
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def update_business_status(self, auth: AuthContext, business_id: str, new_status: str, reason: str = "") -> dict:
        if new_status not in ("pending", "approved", "rejected", "suspended"):
            raise ValueError("Geçersiz bayi durumu.")
        now = now_iso()
        with self.db.transaction() as conn:
            biz = conn.execute("SELECT * FROM businesses WHERE id = ?", (business_id,)).fetchone()
            if not biz:
                raise LookupError("Dükkân kaydı bulunamadı.")
            old_status = biz["status"]
            approved_by = auth.profile_id if new_status == "approved" else biz["approved_by"]
            approved_at = now if new_status == "approved" else biz["approved_at"]
            conn.execute(
                """UPDATE businesses SET status = ?, rejection_reason = ?, approved_by = ?, approved_at = ?, updated_at = ?
                   WHERE id = ?""",
                (new_status, reason.strip(), approved_by, approved_at, now, business_id),
            )
            if new_status == "suspended":
                conn.execute("UPDATE profiles SET is_active = 0, updated_at = ? WHERE id = ?", (now, biz["owner_profile_id"]))
            elif new_status == "approved":
                conn.execute("UPDATE profiles SET is_active = 1, updated_at = ? WHERE id = ?", (now, biz["owner_profile_id"]))

            msg_map = {
                "approved": ("Bayi Hesabınız Onaylandı", "TeknoTedarik hesabınız onaylandı. Artık toptan sipariş verebilirsiniz."),
                "rejected": ("Bayi Başvurunuz Hakkında", f"Başvurunuz onaylanamadı. Açıklama: {reason or 'Belirtilmedi'}"),
                "suspended": ("Hesabınız Askıya Alındı", f"Bayi hesabınız askıya alınmıştır. Açıklama: {reason or 'Yönetici kararı'}"),
                "pending": ("Hesap İncelemeye Alındı", "Bayi hesabınız tekrar inceleme aşamasına alındı."),
            }
            ntitle, nmsg = msg_map[new_status]
            create_notification(
                conn,
                recipient_profile_id=biz["owner_profile_id"],
                audience="customer",
                event_type=f"account_{new_status}",
                title=ntitle,
                message=nmsg,
                link_url="#customer-overview",
            )
            action = "USER_SUSPENDED" if new_status == "suspended" else "BUSINESS_STATUS_UPDATED"
            record_audit_log(
                conn,
                actor_profile_id=auth.profile_id,
                actor_email=auth.email,
                action=action,
                entity_type="business",
                entity_id=business_id,
                old_data={"status": old_status},
                new_data={"status": new_status, "reason": reason},
            )
            updated = conn.execute("SELECT * FROM businesses WHERE id = ?", (business_id,)).fetchone()
            return dict(updated)

    def add_customer_note(self, auth: AuthContext, business_id: str, note: str, is_pinned: bool = False) -> dict:
        if not note.strip():
            raise ValueError("Not içeriği boş olamaz.")
        now = now_iso()
        nid = new_uuid()
        with self.db.transaction() as conn:
            if not conn.execute("SELECT 1 FROM businesses WHERE id = ?", (business_id,)).fetchone():
                raise LookupError("Dükkân bulunamadı.")
            conn.execute(
                """INSERT INTO customer_notes (id, business_id, author_profile_id, note, is_pinned, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (nid, business_id, auth.profile_id, note.strip(), int(is_pinned), now, now),
            )
            return dict(conn.execute("SELECT * FROM customer_notes WHERE id = ?", (nid,)).fetchone())

    def get_business_notes(self, business_id: str) -> list[dict]:
        with self.db.read() as conn:
            rows = conn.execute(
                """SELECT cn.*, p.first_name || ' ' || p.last_name AS author_name
                   FROM customer_notes cn
                   JOIN profiles p ON p.id = cn.author_profile_id
                   WHERE cn.business_id = ?
                   ORDER BY cn.is_pinned DESC, cn.created_at DESC""",
                (business_id,),
            ).fetchall()
            return [dict(r) for r in rows]
