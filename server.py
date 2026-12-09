#!/usr/bin/env python3
import argparse
import json
import mimetypes
import threading
import time
import uuid
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, unquote, urlparse

from backend import characters, db, llm_client, mail_client

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
MODELS_DIR = BASE_DIR / "models"

SIMULATED_SAMPLES = [
    {
        "sender_name": "神田空太",
        "sender_email": "sorata@sakurasou.jp",
        "subject": "龍之介！關於遊戲企劃的程式架構想請教你",
        "body": "龍之介你好，我知道你現在肯定又鎖在房間裡不出來，但我正在寫遊戲企劃的原型，角色移動的狀態機一直卡關。方便的話能不能給我一點建議？拜託了！（如果又是女僕醬回信，請轉告他我帶了番茄汁放在門口！）",
    },
    {
        "sender_name": "麗塔・愛因茲沃斯",
        "sender_email": "rita.ainsworth@london-art.co.uk",
        "subject": "Dragon! When are you going to reply to me yourself?!",
        "body": "Ryunosuke! Stop hiding behind Maid-chan and answer my email yourself! I'm flying back to Japan next week to visit Mashiro, and I definitely want to see you too. Don't you dare ignore this!",
    },
    {
        "sender_name": "秋葉原番茄特賣會",
        "sender_email": "promo@tomato-paradise.jp",
        "subject": "【限時優惠】頂級有機完熟番茄箱購 7 折！",
        "body": "親愛的會員您好，本週限時促銷！來自熊本的頂級有機完熟番茄限時 7 折優惠，滿額免運費。點擊連結立即搶購，若不想再收到廣告請點擊 unsubscribe。",
    },
    {
        "sender_name": "專案經理",
        "sender_email": "pm@studio-example.com",
        "subject": "【緊急】明天上午 10:00 版本發布前確認",
        "body": "你好，明天上午 10 點前需要確認 API 介接文件與測試環境的部署狀態，目前有一筆登入逾時的 bug 需要今天確認修復進度，麻煩回覆一下目前狀況，謝謝！",
    },
]


def _get_active_character() -> Dict[str, Any]:
    settings = db.get_settings(mask_secrets=False)
    char_id = settings.get("active_character_id", "maid-chan")
    char = characters.get_character(char_id)
    if not char:
        all_chars = characters.list_characters()
        char = all_chars[0] if all_chars else {"id": "maid-chan", "name": "女僕醬", "masterTitle": "主人"}
    return char


def sync_imap_once() -> Dict[str, Any]:
    settings = db.get_settings(mask_secrets=False)
    active_char = _get_active_character()
    raw_emails = mail_client.fetch_recent_emails(settings, limit=10)
    imported = []
    for item in raw_emails:
        if db.email_exists_by_uid(item["uid"]):
            continue
        contact = db.get_contact(item["sender_email"])
        history = db.get_recent_emails_by_sender(item["sender_email"])
        draft = llm_client.generate_email_draft(
            item, active_char, settings, contact=contact, recent_history=history
        )
        item.update(
            {
                "status": "pending_approval",
                "priority": draft["priority"],
                "character_id": active_char["id"],
                "character_comment": draft["comment_to_master"],
                "character_emotion": draft["emotion"],
                "draft_subject": draft["draft_subject"],
                "draft_body": draft["draft_body"],
            }
        )
        new_id = db.insert_email(item)
        db.upsert_contact(item["sender_email"], item["sender_name"], draft.get("contact_note"))
        imported.append(db.get_email(new_id))
    return {"fetched": len(raw_emails), "imported": len(imported), "emails": imported}


class AutoPollWorker(threading.Thread):
    def __init__(self) -> None:
        super().__init__(daemon=True)
        self.last_poll = 0.0

    def run(self) -> None:
        while True:
            time.sleep(5)
            try:
                settings = db.get_settings(mask_secrets=False)
                if settings.get("auto_poll_enabled") != "true":
                    continue
                interval = max(15, int(settings.get("auto_poll_interval") or 60))
                if time.time() - self.last_poll >= interval:
                    self.last_poll = time.time()
                    if settings.get("imap_host") and settings.get("imap_user") and settings.get("imap_password"):
                        sync_imap_once()
            except Exception:
                pass


class MaidMailHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return  # Keep terminal output clean

    def _send_json(self, data: Any, status: int = 200) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def _serve_file(self, root: Path, rel_path: str) -> None:
        clean_rel = unquote(rel_path).lstrip("/")
        target = (root / clean_rel).resolve()
        if not str(target).startswith(str(root.resolve())) or not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return
        mime, _ = mimetypes.guess_type(str(target))
        if target.suffix == ".js":
            mime = "application/javascript; charset=utf-8"
        elif target.suffix == ".css":
            mime = "text/css; charset=utf-8"
        elif target.suffix == ".json" or target.name.endswith(".model3.json"):
            mime = "application/json; charset=utf-8"
        elif target.suffix == ".moc3":
            mime = "application/octet-stream"
        data = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == "/":
            return self._serve_file(STATIC_DIR, "index.html")
        if path == "/pet":
            return self._serve_file(STATIC_DIR, "pet.html")
        if path.startswith("/static/"):
            return self._serve_file(STATIC_DIR, path[len("/static/"):])
        if path.startswith("/models/"):
            return self._serve_file(MODELS_DIR, path[len("/models/"):])

        if path == "/api/state":
            return self._send_json(
                {
                    "activeCharacter": _get_active_character(),
                    "characters": characters.list_characters(),
                    "localModels": characters.scan_local_live2d_models(),
                    "settings": db.get_settings(mask_secrets=True),
                    "presets": mail_client.MAIL_PRESETS,
                    "llmProviders": llm_client.LLM_PROVIDERS,
                    "stats": db.get_stats(),
                }
            )

        if path == "/api/emails":
            status = qs.get("status", ["all"])[0]
            return self._send_json({"emails": db.list_emails(status=status), "stats": db.get_stats()})

        if path == "/api/characters":
            return self._send_json(
                {
                    "characters": characters.list_characters(),
                    "localModels": characters.scan_local_live2d_models(),
                }
            )

        if path == "/api/settings":
            return self._send_json({"settings": db.get_settings(mask_secrets=True), "presets": mail_client.MAIL_PRESETS})

        self._send_json({"error": "Not found"}, status=404)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        try:
            body = self._read_json()
        except Exception as e:
            return self._send_json({"error": f"Invalid JSON: {e}"}, status=400)

        if path == "/api/emails/sync":
            try:
                res = sync_imap_once()
                res["stats"] = db.get_stats()
                return self._send_json(res)
            except Exception as e:
                return self._send_json({"error": str(e)}, status=400)

        if path == "/api/emails/simulate":
            sample_idx = body.get("sampleIndex")
            if sample_idx is not None and 0 <= int(sample_idx) < len(SIMULATED_SAMPLES):
                src = SIMULATED_SAMPLES[int(sample_idx)]
            elif body.get("subject") and body.get("body"):
                src = {
                    "sender_name": body.get("sender_name") or "神秘寄件人",
                    "sender_email": body.get("sender_email") or "guest@example.com",
                    "subject": body["subject"],
                    "body": body["body"],
                }
            else:
                # Pick next unseen sample cyclically
                count = db.get_stats()["total"]
                src = SIMULATED_SAMPLES[count % len(SIMULATED_SAMPLES)]

            settings = db.get_settings(mask_secrets=False)
            active_char = _get_active_character()
            contact = db.get_contact(src["sender_email"])
            history = db.get_recent_emails_by_sender(src["sender_email"])
            draft = llm_client.generate_email_draft(
                src, active_char, settings, contact=contact, recent_history=history
            )

            email_id = db.insert_email(
                {
                    "uid": f"sim:{uuid.uuid4().hex}",
                    "message_id": f"<sim-{uuid.uuid4().hex}@maid-chan.local>",
                    "sender_name": src["sender_name"],
                    "sender_email": src["sender_email"],
                    "subject": src["subject"],
                    "body": src["body"],
                    "is_simulated": True,
                    "status": "pending_approval",
                    "priority": draft["priority"],
                    "character_id": active_char["id"],
                    "character_comment": draft["comment_to_master"],
                    "character_emotion": draft["emotion"],
                    "draft_subject": draft["draft_subject"],
                    "draft_body": draft["draft_body"],
                }
            )
            db.upsert_contact(src["sender_email"], src["sender_name"], draft.get("contact_note"))
            return self._send_json({"email": db.get_email(email_id), "stats": db.get_stats()})

        if path.startswith("/api/emails/") and path.endswith("/draft"):
            email_id = int(path.split("/")[3])
            em = db.get_email(email_id)
            if not em:
                return self._send_json({"error": "Email not found"}, status=404)
            settings = db.get_settings(mask_secrets=False)
            active_char = _get_active_character()
            contact = db.get_contact(em["sender_email"])
            history = db.get_recent_emails_by_sender(em["sender_email"], exclude_id=email_id)
            instruction = body.get("instruction", "")
            draft = llm_client.generate_email_draft(
                em,
                active_char,
                settings,
                contact=contact,
                recent_history=history,
                master_instruction=instruction,
            )
            updated = db.update_email(
                email_id,
                {
                    "priority": draft["priority"],
                    "character_id": active_char["id"],
                    "character_comment": draft["comment_to_master"],
                    "character_emotion": draft["emotion"],
                    "draft_subject": draft["draft_subject"],
                    "draft_body": draft["draft_body"],
                },
            )
            return self._send_json({"email": updated})

        if path.startswith("/api/emails/") and path.endswith("/approve"):
            email_id = int(path.split("/")[3])
            em = db.get_email(email_id)
            if not em:
                return self._send_json({"error": "Email not found"}, status=404)

            draft_subject = body.get("draft_subject", em["draft_subject"])
            draft_body = body.get("draft_body", em["draft_body"])
            settings = db.get_settings(mask_secrets=False)

            if em["is_simulated"]:
                send_msg = "模擬郵件已批准送出（未經真實 SMTP）"
            else:
                ok, send_msg = mail_client.send_reply_email(
                    settings=settings,
                    to_email=em["sender_email"],
                    subject=draft_subject,
                    body=draft_body,
                    in_reply_to=em.get("message_id", ""),
                )
                if not ok:
                    return self._send_json({"error": send_msg}, status=400)

            updated = db.update_email(
                email_id,
                {
                    "draft_subject": draft_subject,
                    "draft_body": draft_body,
                    "status": "sent",
                    "sent_at": db.utc_now(),
                },
            )
            return self._send_json({"email": updated, "message": send_msg, "stats": db.get_stats()})

        if path.startswith("/api/emails/") and path.endswith("/ignore"):
            email_id = int(path.split("/")[3])
            updated = db.update_email(email_id, {"status": "ignored"})
            if not updated:
                return self._send_json({"error": "Email not found"}, status=404)
            return self._send_json({"email": updated, "stats": db.get_stats()})

        if path == "/api/characters":
            saved = characters.save_character(body)
            return self._send_json({"character": saved, "characters": characters.list_characters()})

        if path == "/api/characters/active":
            char_id = body.get("characterId")
            if not char_id or not characters.get_character(char_id):
                return self._send_json({"error": "Character not found"}, status=404)
            db.update_settings({"active_character_id": char_id})
            return self._send_json({"activeCharacter": characters.get_character(char_id)})

        if path == "/api/settings":
            updated = db.update_settings(body)
            return self._send_json({"settings": updated})

        if path == "/api/settings/test-mail":
            merged = db.get_settings(mask_secrets=False)
            for k, v in body.items():
                if v != "••••••••" and v is not None:
                    merged[k] = str(v)
            return self._send_json(mail_client.test_mail_connection(merged))

        if path == "/api/settings/test-llm":
            merged = db.get_settings(mask_secrets=False)
            for k, v in body.items():
                if v != "••••••••" and v is not None:
                    merged[k] = str(v)
            ok, msg = llm_client.test_llm_connection(merged)
            return self._send_json({"ok": ok, "message": msg})

        self._send_json({"error": "Not found"}, status=404)

    def do_PUT(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            body = self._read_json()
        except Exception as e:
            return self._send_json({"error": f"Invalid JSON: {e}"}, status=400)

        if path.startswith("/api/emails/") and path.endswith("/draft"):
            email_id = int(path.split("/")[3])
            updated = db.update_email(
                email_id,
                {
                    "draft_subject": body.get("draft_subject", ""),
                    "draft_body": body.get("draft_body", ""),
                },
            )
            if not updated:
                return self._send_json({"error": "Email not found"}, status=404)
            return self._send_json({"email": updated})

        self._send_json({"error": "Not found"}, status=404)

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if path.startswith("/api/characters/"):
            char_id = path.split("/")[3]
            ok = characters.delete_character(char_id)
            if not ok:
                return self._send_json({"error": "無法刪除預設女僕醬或角色不存在"}, status=400)
            return self._send_json({"ok": True, "characters": characters.list_characters()})
        self._send_json({"error": "Not found"}, status=404)


def main() -> None:
    parser = argparse.ArgumentParser(description="Maid-chan Mail System (赤坂龍之介風格郵件系統)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    db.init_db()
    AutoPollWorker().start()

    server = ThreadingHTTPServer((args.host, args.port), MaidMailHandler)
    print(f"🌸 女僕醬郵件系統已啟動：http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n系統已關閉。")


if __name__ == "__main__":
    main()
