import email
import imaplib
import re
import smtplib
import ssl
from email.header import decode_header, make_header
from email.message import EmailMessage
from email.utils import parseaddr, parsedate_to_datetime
from html import unescape
from typing import Any, Dict, List, Tuple


MAIL_PRESETS = {
    "gmail": {
        "label": "Gmail",
        "imap_host": "imap.gmail.com",
        "imap_port": "993",
        "smtp_host": "smtp.gmail.com",
        "smtp_port": "465",
        "smtp_use_ssl": "true",
        "hint": "請使用 Google 帳戶的「應用程式密碼 (App Password)」，而非一般登入密碼。",
    },
    "outlook": {
        "label": "Outlook / Hotmail",
        "imap_host": "outlook.office365.com",
        "imap_port": "993",
        "smtp_host": "smtp.office365.com",
        "smtp_port": "587",
        "smtp_use_ssl": "false",
        "hint": "Outlook 使用 STARTTLS (587)，部分帳號需開啟 IMAP/SMTP 並使用應用程式密碼。",
    },
    "qq": {
        "label": "QQ 郵箱",
        "imap_host": "imap.qq.com",
        "imap_port": "993",
        "smtp_host": "smtp.qq.com",
        "smtp_port": "465",
        "smtp_use_ssl": "true",
        "hint": "請在 QQ 郵箱設置 -> 帳戶中開啟 IMAP/SMTP 服務並填入「授權碼」。",
    },
    "163": {
        "label": "網易 163 郵箱",
        "imap_host": "imap.163.com",
        "imap_port": "993",
        "smtp_host": "smtp.163.com",
        "smtp_port": "465",
        "smtp_use_ssl": "true",
        "hint": "請在 163 郵箱設置中開啟 IMAP/SMTP 並使用「授權密碼」。",
    },
    "icloud": {
        "label": "iCloud Mail",
        "imap_host": "imap.mail.me.com",
        "imap_port": "993",
        "smtp_host": "smtp.mail.me.com",
        "smtp_port": "587",
        "smtp_use_ssl": "false",
        "hint": "請在 appleid.apple.com 生成「App 專用密碼」。",
    },
}


def _decode_mime_str(value: str) -> str:
    if not value:
        return ""
    try:
        return str(make_header(decode_header(value)))
    except Exception:
        return value


def _html_to_text(html: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", "", html)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</p\s*>", "\n\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = unescape(text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _extract_body(msg: email.message.Message) -> str:
    plain_parts: List[str] = []
    html_parts: List[str] = []

    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            disp = str(part.get("Content-Disposition") or "").lower()
            if "attachment" in disp:
                continue
            payload = part.get_payload(decode=True)
            if payload is None:
                continue
            charset = part.get_content_charset() or "utf-8"
            try:
                decoded = payload.decode(charset, errors="replace")
            except LookupError:
                decoded = payload.decode("utf-8", errors="replace")
            if ctype == "text/plain":
                plain_parts.append(decoded)
            elif ctype == "text/html":
                html_parts.append(decoded)
    else:
        payload = msg.get_payload(decode=True)
        if payload is not None:
            charset = msg.get_content_charset() or "utf-8"
            try:
                decoded = payload.decode(charset, errors="replace")
            except LookupError:
                decoded = payload.decode("utf-8", errors="replace")
            if msg.get_content_type() == "text/html":
                html_parts.append(decoded)
            else:
                plain_parts.append(decoded)

    if plain_parts:
        return "\n".join(plain_parts).strip()
    if html_parts:
        return _html_to_text("\n".join(html_parts))
    return "(無內文)"


def test_mail_connection(settings: Dict[str, str]) -> Dict[str, Any]:
    results: Dict[str, Any] = {"imap": {"ok": False, "message": ""}, "smtp": {"ok": False, "message": ""}}

    imap_host = settings.get("imap_host", "").strip()
    imap_port = int(settings.get("imap_port") or 993)
    imap_user = settings.get("imap_user", "").strip()
    imap_pass = settings.get("imap_password", "")

    if imap_host and imap_user and imap_pass:
        try:
            with imaplib.IMAP4_SSL(imap_host, imap_port, timeout=15) as imap:
                imap.login(imap_user, imap_pass)
                imap.select(settings.get("imap_folder") or "INBOX", readonly=True)
                results["imap"] = {"ok": True, "message": "IMAP 連線與登入成功"}
        except Exception as e:
            results["imap"] = {"ok": False, "message": f"IMAP 連線失敗：{e}"}
    else:
        results["imap"] = {"ok": False, "message": "尚未填寫完整 IMAP 設定"}

    smtp_host = settings.get("smtp_host", "").strip()
    smtp_port = int(settings.get("smtp_port") or 465)
    smtp_user = settings.get("smtp_user", "").strip() or imap_user
    smtp_pass = settings.get("smtp_password", "") or imap_pass
    use_ssl = str(settings.get("smtp_use_ssl", "true")).lower() == "true"

    if smtp_host and smtp_user and smtp_pass:
        try:
            ctx = ssl.create_default_context()
            if use_ssl:
                with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=15, context=ctx) as server:
                    server.login(smtp_user, smtp_pass)
            else:
                with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
                    server.ehlo()
                    server.starttls(context=ctx)
                    server.ehlo()
                    server.login(smtp_user, smtp_pass)
            results["smtp"] = {"ok": True, "message": "SMTP 連線與認證成功"}
        except Exception as e:
            results["smtp"] = {"ok": False, "message": f"SMTP 連線失敗：{e}"}
    else:
        results["smtp"] = {"ok": False, "message": "尚未填寫完整 SMTP 設定"}

    return results


def fetch_recent_emails(settings: Dict[str, str], limit: int = 10) -> List[Dict[str, Any]]:
    imap_host = settings.get("imap_host", "").strip()
    imap_port = int(settings.get("imap_port") or 993)
    imap_user = settings.get("imap_user", "").strip()
    imap_pass = settings.get("imap_password", "")
    folder = settings.get("imap_folder") or "INBOX"

    if not (imap_host and imap_user and imap_pass):
        raise ValueError("尚未設定 IMAP 帳號與密碼，請先在「系統設定」中配置真實信箱。")

    fetched: List[Dict[str, Any]] = []
    with imaplib.IMAP4_SSL(imap_host, imap_port, timeout=20) as imap:
        imap.login(imap_user, imap_pass)
        status, _ = imap.select(folder, readonly=True)
        if status != "OK":
            raise RuntimeError(f"無法開啟資料夾：{folder}")

        # Prefer UNSEEN first; if empty, fall back to latest ALL
        typ, data = imap.uid("search", None, "UNSEEN")
        uids = data[0].split() if typ == "OK" and data and data[0] else []
        if not uids:
            typ, data = imap.uid("search", None, "ALL")
            uids = data[0].split() if typ == "OK" and data and data[0] else []

        target_uids = uids[-limit:]
        for raw_uid in reversed(target_uids):
            uid_str = raw_uid.decode("utf-8", errors="ignore")
            typ, msg_data = imap.uid("fetch", raw_uid, "(RFC822)")
            if typ != "OK" or not msg_data or not isinstance(msg_data[0], tuple):
                continue
            raw_bytes = msg_data[0][1]
            msg = email.message_from_bytes(raw_bytes)

            raw_from = _decode_mime_str(msg.get("From", ""))
            sender_name, sender_email = parseaddr(raw_from)
            sender_name = sender_name or sender_email.split("@")[0]
            subject = _decode_mime_str(msg.get("Subject", "(無主旨)"))
            message_id = (msg.get("Message-ID") or "").strip()

            raw_date = msg.get("Date")
            try:
                received_at = parsedate_to_datetime(raw_date).isoformat() if raw_date else ""
            except Exception:
                received_at = ""

            body = _extract_body(msg)
            fetched.append(
                {
                    "uid": f"{imap_user}:{folder}:{uid_str}",
                    "message_id": message_id,
                    "sender_name": sender_name,
                    "sender_email": sender_email or "unknown@unknown",
                    "subject": subject,
                    "body": body[:6000],
                    "received_at": received_at,
                    "is_simulated": False,
                }
            )
    return fetched


def send_reply_email(
    settings: Dict[str, str],
    to_email: str,
    subject: str,
    body: str,
    in_reply_to: str = "",
) -> Tuple[bool, str]:
    smtp_host = settings.get("smtp_host", "").strip()
    smtp_port = int(settings.get("smtp_port") or 465)
    smtp_user = settings.get("smtp_user", "").strip() or settings.get("imap_user", "").strip()
    smtp_pass = settings.get("smtp_password", "") or settings.get("imap_password", "")
    use_ssl = str(settings.get("smtp_use_ssl", "true")).lower() == "true"

    if not (smtp_host and smtp_user and smtp_pass):
        return False, "尚未配置 SMTP 伺服器與帳號密碼"

    msg = EmailMessage()
    msg["From"] = smtp_user
    msg["To"] = to_email
    msg["Subject"] = subject
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = in_reply_to
    msg.set_content(body, subtype="plain", charset="utf-8")

    try:
        ctx = ssl.create_default_context()
        if use_ssl:
            with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=20, context=ctx) as server:
                server.login(smtp_user, smtp_pass)
                server.send_message(msg)
        else:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as server:
                server.ehlo()
                server.starttls(context=ctx)
                server.ehlo()
                server.login(smtp_user, smtp_pass)
                server.send_message(msg)
        return True, "郵件已透過 SMTP 成功寄出"
    except Exception as e:
        return False, f"SMTP 寄信失敗：{e}"
