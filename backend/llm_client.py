import json
import re
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple


VALID_EMOTIONS = ("idle", "happy", "smug", "annoyed", "shy", "serious")

LLM_PROVIDERS: Dict[str, Dict[str, Any]] = {
    "openai": {
        "label": "OpenAI (GPT-4o / o3-mini)",
        "protocol": "openai",
        "base_url": "https://api.openai.com/v1",
        "default_model": "gpt-4o-mini",
        "models": ["gpt-4o-mini", "gpt-4o", "o3-mini"],
        "requires_key": True,
        "hint": "填入 OpenAI API Key（sk-...）。",
    },
    "claude": {
        "label": "Anthropic Claude（原生 API）",
        "protocol": "anthropic",
        "base_url": "https://api.anthropic.com",
        "default_model": "claude-sonnet-4-20250514",
        "models": ["claude-sonnet-4-20250514", "claude-3-7-sonnet-latest", "claude-3-5-haiku-latest"],
        "requires_key": True,
        "hint": "原生呼叫 Anthropic /v1/messages，角色扮演與中文語氣表現極佳。填入 sk-ant-... Key。",
    },
    "gemini": {
        "label": "Google Gemini（原生 API）",
        "protocol": "gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "default_model": "gemini-2.5-flash",
        "models": ["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash"],
        "requires_key": True,
        "hint": "直接使用 Google AI Studio 申請的 API Key，速度快且免費額度大方。",
    },
    "deepseek": {
        "label": "DeepSeek（深度求索）",
        "protocol": "openai",
        "base_url": "https://api.deepseek.com/v1",
        "default_model": "deepseek-chat",
        "models": ["deepseek-chat", "deepseek-reasoner"],
        "requires_key": True,
        "hint": "中文理解與性價比極高，支援 V3 (deepseek-chat) 與 R1 (deepseek-reasoner)。",
    },
    "openrouter": {
        "label": "OpenRouter（一個 Key 用遍全球模型）",
        "protocol": "openai",
        "base_url": "https://openrouter.ai/api/v1",
        "default_model": "anthropic/claude-sonnet-4",
        "models": [
            "anthropic/claude-sonnet-4",
            "google/gemini-2.5-pro",
            "deepseek/deepseek-chat-v3-0324",
            "openai/gpt-4o",
        ],
        "requires_key": True,
        "hint": "透過 OpenRouter 單一 API Key 自由切換 Claude / Gemini / GPT / DeepSeek。",
    },
    "moonshot": {
        "label": "Moonshot / Kimi",
        "protocol": "openai",
        "base_url": "https://api.moonshot.cn/v1",
        "default_model": "moonshot-v1-8k",
        "models": ["moonshot-v1-8k", "moonshot-v1-32k", "kimi-latest"],
        "requires_key": True,
        "hint": "Moonshot AI 開放平台 API Key，適合長郵件上下文。",
    },
    "qwen": {
        "label": "通義千問 Qwen (DashScope)",
        "protocol": "openai",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "default_model": "qwen-plus",
        "models": ["qwen-plus", "qwen-max", "qwen-turbo"],
        "requires_key": True,
        "hint": "阿里雲百煉 DashScope 相容模式 API Key。",
    },
    "ollama": {
        "label": "Ollama（本機離線大模型）",
        "protocol": "openai",
        "base_url": "http://127.0.0.1:11434/v1",
        "default_model": "qwen2.5:14b",
        "models": ["qwen2.5:14b", "deepseek-r1:14b", "llama3.1:8b", "gemma3:12b"],
        "requires_key": False,
        "hint": "完全在本機執行、隱私不出門、不需 API Key！請先啟動本機 Ollama 服務。",
    },
    "custom": {
        "label": "自訂 OpenAI 相容端點",
        "protocol": "openai",
        "base_url": "https://api.openai.com/v1",
        "default_model": "gpt-4o-mini",
        "models": [],
        "requires_key": True,
        "hint": "適用於自建 One-API、vLLM、LM Studio、LiteLLM 等任何相容 /chat/completions 的服務。",
    },
}


def _extract_json_block(text: str) -> Dict[str, Any]:
    text = text.strip()
    # Strip <think>...</think> blocks from reasoning models like DeepSeek R1
    text = re.sub(r"(?is)<think>.*?</think>", "", text).strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            text = text[start : end + 1]
    return json.loads(text)


def _call_provider(
    settings: Dict[str, str],
    system_msg: str,
    user_msg: str,
    max_tokens: int = 1200,
) -> str:
    provider_id = (settings.get("llm_provider") or "openai").strip()
    preset = LLM_PROVIDERS.get(provider_id, LLM_PROVIDERS["custom"])
    protocol = preset["protocol"]

    api_key = (settings.get("llm_api_key") or "").strip()
    base_url = (settings.get("llm_base_url") or preset["base_url"]).rstrip("/")
    model = (settings.get("llm_model") or preset["default_model"]).strip()

    if preset.get("requires_key", True) and not api_key:
        raise ValueError("NO_API_KEY")

    if protocol == "anthropic":
        url = f"{base_url}/v1/messages"
        payload = {
            "model": model,
            "max_tokens": max_tokens,
            "system": system_msg,
            "messages": [{"role": "user", "content": user_msg}],
        }
        headers = {
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        }
        req = urllib.request.Request(
            url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST"
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        blocks = raw.get("content") or []
        return "\n".join(b.get("text", "") for b in blocks if b.get("type") == "text")

    if protocol == "gemini":
        url = f"{base_url}/models/{model}:generateContent?key={api_key}"
        payload = {
            "systemInstruction": {"parts": [{"text": system_msg}]},
            "contents": [{"role": "user", "parts": [{"text": user_msg}]}],
            "generationConfig": {"temperature": 0.75, "maxOutputTokens": max_tokens},
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        candidates = raw.get("candidates") or []
        parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
        return "\n".join(p.get("text", "") for p in parts if "text" in p)

    # Default: OpenAI-compatible (/chat/completions)
    url = f"{base_url}/chat/completions"
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": user_msg},
        ],
        "temperature": 0.75,
    }
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    elif provider_id == "ollama":
        headers["Authorization"] = "Bearer ollama"

    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST"
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = json.loads(resp.read().decode("utf-8"))
    return raw["choices"][0]["message"]["content"]


def test_llm_connection(settings: Dict[str, str]) -> Tuple[bool, str]:
    t0 = time.time()
    try:
        reply = _call_provider(
            settings,
            system_msg="你是女僕醬，請用一句簡短的話（20字內）向主人打招呼，證明連線成功。",
            user_msg="測試連線",
            max_tokens=120,
        )
        ms = int((time.time() - t0) * 1000)
        preview = reply.strip().replace("\n", " ")[:80]
        return True, f"連線成功（{ms}ms）：{preview}"
    except ValueError as e:
        if str(e) == "NO_API_KEY":
            return False, "尚未填寫 API Key（若使用本機 Ollama 請將供應商選為 Ollama）"
        return False, str(e)
    except urllib.error.HTTPError as e:
        err_body = ""
        try:
            err_body = e.read().decode("utf-8", errors="ignore")[:200]
        except Exception:
            pass
        return False, f"HTTP {e.code}：{err_body or e.reason}"
    except Exception as e:
        return False, f"連線失敗：{e}"


def _offline_fallback_draft(
    email_data: Dict[str, Any],
    character: Dict[str, Any],
    master_instruction: str = "",
) -> Dict[str, Any]:
    """Local persona-faithful fallback when no LLM API key is configured yet."""
    char_id = character.get("id", "maid-chan")
    char_name = character.get("name", "女僕醬")
    master_title = character.get("masterTitle", "主人")
    sender_name = email_data.get("sender_name") or email_data.get("sender_email", "某人")
    subject = email_data.get("subject", "")
    body = email_data.get("body", "")
    lower_all = (subject + " " + body).lower()

    is_spam = any(k in lower_all for k in ("優惠", "折扣", "限時", "unsubscribe", "廣告", "促銷", "lottery", "sale"))
    is_urgent = any(k in lower_all for k in ("緊急", "urgent", "截止", "deadline", "開會", "bug", "故障", "今天"))

    if is_spam:
        priority = "spam"
        emotion = "annoyed"
    elif is_urgent:
        priority = "urgent"
        emotion = "serious"
    else:
        priority = "normal"
        emotion = "smug"

    extra_note = f"\n（已依{master_title}指示調整：{master_instruction}）" if master_instruction else ""

    if char_id == "maid-chan":
        if is_spam:
            comment = f"呼呼，{master_title}，又是無聊的推銷垃圾信呢。女僕醬建議直接無視，不過我還是先幫您擬了一封禮貌（才怪）的婉拒草稿喔。"
            draft_body = (
                f"{sender_name} 您好：\n\n"
                f"感謝來信。這裡是代理回信程式「女僕醬」。\n"
                f"我家主人目前正忙於改變世界的程式碼，暫時沒有興趣參與此項活動，還請見諒。{extra_note}\n\n"
                f"—— 自動應答系統・女僕醬"
            )
        elif is_urgent:
            comment = f"{master_title}，這封來自「{sender_name}」的信看起來有點急耶……雖然我很想幫您擋掉，但還是請您瞄一眼草稿再決定要不要寄出吧。"
            draft_body = (
                f"{sender_name} 您好：\n\n"
                f"我是代理回信的「女僕醬」。關於「{subject}」一事，我已第一時間轉達給主人。\n"
                f"主人確認細節後會盡快處理並給予正式答覆，請稍候片刻。{extra_note}\n\n"
                f"—— 女僕醬 謹上"
            )
        else:
            comment = f"{master_title}～「{sender_name}」又寫信來了呢。哼哼，這種程度的寒暄就交給聰明可愛的女僕醬代勞吧！草稿已經寫好了，請審閱♪"
            draft_body = (
                f"{sender_name} 您好：\n\n"
                f"來信已收到。目前主人正處於高度專注（其實就是不想見人）的狀態，暫由我「女僕醬」代為回覆。\n"
                f"您提到的「{subject}」我已經記下了，待主人有空時會再確認。若無其他急事，就先這樣囉。{extra_note}\n\n"
                f"—— 櫻花莊自動回信秘書・女僕醬"
            )
    else:
        if is_spam:
            comment = f"{master_title}，這封來自「{sender_name}」的信看起來只是無關緊要的推銷，要直接略過嗎？"
        elif is_urgent:
            comment = f"{master_title}！「{sender_name}」寄來了一封緊急郵件，我已經先擬好回覆草稿，請您過目。"
        else:
            comment = f"{master_title}，收到來自「{sender_name}」的新信件囉。我以「{char_name}」的口吻幫您準備了草稿，確認無誤就能寄出！"
        draft_body = (
            f"{sender_name} 您好：\n\n"
            f"感謝您關於「{subject}」的來信。目前我（{char_name}）已代為收悉並轉交給{master_title}，\n"
            f"稍後確認內容後會再進一步回覆您。{extra_note}\n\n"
            f"祝順心，\n{char_name} 代覆"
        )

    return {
        "priority": priority,
        "comment_to_master": comment + "（目前為離線模式，設定任一 AI 供應商 API 後可啟用完整智慧推理）",
        "emotion": emotion,
        "draft_subject": subject if subject.lower().startswith("re:") else f"Re: {subject}",
        "draft_body": draft_body,
        "contact_note": f"寄件人：{sender_name}",
        "used_llm": False,
    }


def generate_email_draft(
    email_data: Dict[str, Any],
    character: Dict[str, Any],
    settings: Dict[str, str],
    contact: Optional[Dict[str, Any]] = None,
    recent_history: Optional[List[Dict[str, Any]]] = None,
    master_instruction: str = "",
) -> Dict[str, Any]:
    master_title = character.get("masterTitle") or settings.get("master_name") or "主人"
    char_name = character.get("name", "女僕醬")
    persona_prompt = character.get("systemPrompt", "")

    contact_ctx = ""
    if contact:
        contact_ctx = (
            f"【寄件人歷史記憶】此前收到過 {contact.get('email_count', 0)} 封信，"
            f"備註：{contact.get('relationship_note') or '無'}\n"
        )

    history_ctx = ""
    if recent_history:
        lines = []
        for h in recent_history[:3]:
            lines.append(f"- 主旨：{h.get('subject', '')}｜你曾代覆：{(h.get('draft_body') or '')[:120]}")
        history_ctx = "【與此寄件人的近期往來紀錄】\n" + "\n".join(lines) + "\n"

    instruction_ctx = (
        f"\n【{master_title}的額外修改指示】\n{master_instruction}\n"
        if master_instruction
        else ""
    )

    system_msg = (
        f"你現在扮演的角色是「{char_name}」，擔任{master_title}的專屬郵件代回秘書。\n"
        f"【角色人設】\n{persona_prompt}\n\n"
        f"你的任務是深度理解寄給{master_title}的郵件與往來脈絡，並嚴格輸出一個 JSON 物件（不要多餘文字），包含以下欄位：\n"
        f'- "priority": "urgent" | "normal" | "spam"\n'
        f'- "emotion": 從 {list(VALID_EMOTIONS)} 中選一個最符合你此刻對這封信的情緒\n'
        f'- "comment_to_master": 用角色口吻向{master_title}簡短匯報重點並吐槽這封信（1~3句繁體中文）\n'
        f'- "draft_subject": 回信主旨（通常以 Re: 開頭）\n'
        f'- "draft_body": 代擬的回信正文（繁體中文，針對對方具體問題給出有智慧的回應，符合角色個性但不失禮數、能真正寄出）\n'
        f'- "contact_note": 一句話更新你對這位寄件人的印象與關係備忘\n'
    )

    user_msg = (
        f"【收到新郵件】\n"
        f"寄件人：{email_data.get('sender_name', '')} <{email_data.get('sender_email', '')}>\n"
        f"主旨：{email_data.get('subject', '')}\n"
        f"{contact_ctx}{history_ctx}"
        f"內文：\n{email_data.get('body', '')[:3000]}\n"
        f"{instruction_ctx}"
    )

    try:
        content = _call_provider(settings, system_msg=system_msg, user_msg=user_msg)
        parsed = _extract_json_block(content)
        emotion = parsed.get("emotion", "idle")
        if emotion not in VALID_EMOTIONS:
            emotion = "idle"
        priority = parsed.get("priority", "normal")
        if priority not in ("urgent", "normal", "spam"):
            priority = "normal"
        return {
            "priority": priority,
            "comment_to_master": str(parsed.get("comment_to_master", "")).strip(),
            "emotion": emotion,
            "draft_subject": str(
                parsed.get("draft_subject") or f"Re: {email_data.get('subject', '')}"
            ).strip(),
            "draft_body": str(parsed.get("draft_body", "")).strip(),
            "contact_note": str(parsed.get("contact_note", "")).strip(),
            "used_llm": True,
        }
    except ValueError as e:
        if str(e) == "NO_API_KEY":
            return _offline_fallback_draft(email_data, character, master_instruction)
        fallback = _offline_fallback_draft(email_data, character, master_instruction)
        fallback["comment_to_master"] = f"（LLM 解析失敗：{e}，已切換離線草稿）" + fallback["comment_to_master"]
        return fallback
    except Exception as e:
        fallback = _offline_fallback_draft(email_data, character, master_instruction)
        fallback["comment_to_master"] = f"（LLM 呼叫失敗：{e}，已切換離線草稿）" + fallback["comment_to_master"]
        return fallback
