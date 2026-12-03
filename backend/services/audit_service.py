"""Audit logging and internal notification services."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from ..config import new_uuid, now_iso


def record_audit_log(
    conn: sqlite3.Connection,
    *,
    actor_profile_id: str | None,
    actor_email: str,
    action: str,
    entity_type: str,
    entity_id: str,
    old_data: Any = None,
    new_data: Any = None,
    ip_address: str = "",
    user_agent: str = "",
) -> str:
    """Append an immutable audit log entry inside the active DB transaction."""
    log_id = new_uuid()
    conn.execute(
        """INSERT INTO audit_logs (
            id, actor_profile_id, actor_email, action, entity_type, entity_id,
            old_data, new_data, ip_address, user_agent, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            log_id,
            actor_profile_id,
            actor_email,
            action,
            entity_type,
            str(entity_id),
            json.dumps(old_data, ensure_ascii=False) if old_data is not None else None,
            json.dumps(new_data, ensure_ascii=False) if new_data is not None else None,
            ip_address,
            user_agent,
            now_iso(),
        ),
    )
    return log_id


def create_notification(
    conn: sqlite3.Connection,
    *,
    recipient_profile_id: str,
    audience: str,
    event_type: str,
    title: str,
    message: str,
    link_url: str = "",
) -> str:
    """Insert an in-app notification for a customer or staff member."""
    nid = new_uuid()
    conn.execute(
        """INSERT INTO notifications (
            id, recipient_profile_id, audience, event_type, title, message, link_url, is_read, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)""",
        (nid, recipient_profile_id, audience, event_type, title, message, link_url, now_iso()),
    )
    return nid


def notify_staff_with_permission(
    conn: sqlite3.Connection,
    *,
    permission_code: str,
    event_type: str,
    title: str,
    message: str,
    link_url: str = "",
) -> None:
    """Notify all active staff users holding the given permission (or super_admin)."""
    rows = conn.execute(
        """SELECT DISTINCT p.id
           FROM profiles p
           JOIN roles r ON r.id = p.role_id
           LEFT JOIN role_permissions rp ON rp.role_id = r.id
           LEFT JOIN permissions perm ON perm.id = rp.permission_id
           WHERE p.is_staff = 1 AND p.is_active = 1
             AND (r.is_super_admin = 1 OR perm.code = ?)""",
        (permission_code,),
    ).fetchall()
    for row in rows:
        create_notification(
            conn,
            recipient_profile_id=row["id"],
            audience="admin",
            event_type=event_type,
            title=title,
            message=message,
            link_url=link_url,
        )
