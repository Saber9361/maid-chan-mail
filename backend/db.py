import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "maid_mail.db"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS emails (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                uid TEXT UNIQUE,
                message_id TEXT,
                sender_name TEXT,
                sender_email TEXT NOT NULL,
                subject TEXT NOT NULL,
                body TEXT NOT NULL,
                received_at TEXT NOT NULL,
                is_simulated INTEGER DEFAULT 0,
                status TEXT DEFAULT 'pending_approval',
                priority TEXT DEFAULT 'normal',
                character_id TEXT,
                character_comment TEXT,
                character_emotion TEXT DEFAULT 'idle',
                draft_subject TEXT,
                draft_body TEXT,
                sent_at TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS contacts (
                email TEXT PRIMARY KEY,
                name TEXT,
                relationship_note TEXT DEFAULT '',
                email_count INTEGER DEFAULT 0,
                last_seen_at TEXT
            );

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )

    defaults = {
        "active_character_id": "maid-chan",
        "imap_host": "",
        "imap_port": "993",
        "imap_user": "",
        "imap_password": "",
        "imap_folder": "INBOX",
        "smtp_host": "",
        "smtp_port": "465",
        "smtp_user": "",
        "smtp_password": "",
        "smtp_use_ssl": "true",
        "llm_provider": "openai",
        "llm_base_url": "https://api.openai.com/v1",
        "llm_api_key": "",
        "llm_model": "gpt-4o-mini",
        "auto_poll_enabled": "false",
        "auto_poll_interval": "60",
        "master_name": "主人",
    }
    with get_conn() as conn:
        for k, v in defaults.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                (k, v),
            )


def get_settings(mask_secrets: bool = False) -> Dict[str, str]:
    with get_conn() as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
    data = {row["key"]: row["value"] for row in rows}
    if mask_secrets:
        for secret_key in ("imap_password", "smtp_password", "llm_api_key"):
            if data.get(secret_key):
                data[secret_key + "_configured"] = "true"
                data[secret_key] = "••••••••"
            else:
                data[secret_key + "_configured"] = "false"
    return data


def update_settings(updates: Dict[str, Any]) -> Dict[str, str]:
    with get_conn() as conn:
        for k, v in updates.items():
            if k.endswith("_configured"):
                continue
            val = str(v) if v is not None else ""
            # Don't overwrite secrets with masked placeholder
            if k in ("imap_password", "smtp_password", "llm_api_key") and val == "••••••••":
                continue
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (k, val),
            )
    return get_settings(mask_secrets=True)


def list_emails(status: Optional[str] = None) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        if status and status != "all":
            rows = conn.execute(
                "SELECT * FROM emails WHERE status = ? ORDER BY id DESC",
                (status,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM emails ORDER BY id DESC").fetchall()
    return [dict(r) for r in rows]


def get_email(email_id: int) -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM emails WHERE id = ?", (email_id,)).fetchone()
    return dict(row) if row else None


def get_recent_emails_by_sender(sender_email: str, exclude_id: Optional[int] = None, limit: int = 3) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        if exclude_id is not None:
            rows = conn.execute(
                "SELECT subject, body, draft_body, status, received_at FROM emails "
                "WHERE lower(sender_email) = ? AND id != ? ORDER BY id DESC LIMIT ?",
                (sender_email.lower(), exclude_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT subject, body, draft_body, status, received_at FROM emails "
                "WHERE lower(sender_email) = ? ORDER BY id DESC LIMIT ?",
                (sender_email.lower(), limit),
            ).fetchall()
    return [dict(r) for r in rows]


def email_exists_by_uid(uid: str) -> bool:
    with get_conn() as conn:
        row = conn.execute("SELECT 1 FROM emails WHERE uid = ?", (uid,)).fetchone()
    return row is not None


def insert_email(data: Dict[str, Any]) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO emails (
                uid, message_id, sender_name, sender_email, subject, body,
                received_at, is_simulated, status, priority, character_id,
                character_comment, character_emotion, draft_subject, draft_body,
                created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data.get("uid"),
                data.get("message_id", ""),
                data.get("sender_name", ""),
                data["sender_email"],
                data["subject"],
                data["body"],
                data.get("received_at") or utc_now(),
                1 if data.get("is_simulated") else 0,
                data.get("status", "pending_approval"),
                data.get("priority", "normal"),
                data.get("character_id", "maid-chan"),
                data.get("character_comment", ""),
                data.get("character_emotion", "idle"),
                data.get("draft_subject", f"Re: {data['subject']}"),
                data.get("draft_body", ""),
                utc_now(),
            ),
        )
        return int(cur.lastrowid)


def update_email(email_id: int, fields: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if not fields:
        return get_email(email_id)
    cols = ", ".join(f"{k} = ?" for k in fields.keys())
    vals = list(fields.values()) + [email_id]
    with get_conn() as conn:
        conn.execute(f"UPDATE emails SET {cols} WHERE id = ?", vals)
    return get_email(email_id)


def get_contact(email_addr: str) -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM contacts WHERE email = ?", (email_addr.lower(),)
        ).fetchone()
    return dict(row) if row else None


def upsert_contact(email_addr: str, name: str, note: Optional[str] = None) -> None:
    addr = email_addr.lower()
    now = utc_now()
    existing = get_contact(addr)
    with get_conn() as conn:
        if existing:
            new_note = note if note else existing["relationship_note"]
            conn.execute(
                """
                UPDATE contacts
                SET name = ?, relationship_note = ?, email_count = email_count + 1, last_seen_at = ?
                WHERE email = ?
                """,
                (name or existing["name"], new_note, now, addr),
            )
        else:
            conn.execute(
                """
                INSERT INTO contacts (email, name, relationship_note, email_count, last_seen_at)
                VALUES (?, ?, ?, 1, ?)
                """,
                (addr, name, note or "", now),
            )


def get_stats() -> Dict[str, int]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT status, COUNT(*) as cnt FROM emails GROUP BY status"
        ).fetchall()
    counts = {r["status"]: r["cnt"] for r in rows}
    return {
        "pending_approval": counts.get("pending_approval", 0),
        "sent": counts.get("sent", 0),
        "ignored": counts.get("ignored", 0),
        "total": sum(counts.values()),
    }
