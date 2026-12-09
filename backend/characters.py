import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
CHARACTERS_DIR = BASE_DIR / "characters"
MODELS_DIR = BASE_DIR / "models"


def list_characters() -> List[Dict[str, Any]]:
    CHARACTERS_DIR.mkdir(parents=True, exist_ok=True)
    items: List[Dict[str, Any]] = []
    for path in sorted(CHARACTERS_DIR.glob("*.json")):
        try:
            with path.open("r", encoding="utf-8") as f:
                data = json.load(f)
                data.setdefault("id", path.stem)
                items.append(data)
        except Exception:
            continue
    return items


def get_character(char_id: str) -> Optional[Dict[str, Any]]:
    path = CHARACTERS_DIR / f"{char_id}.json"
    if not path.exists():
        # fallback to scanning all
        for c in list_characters():
            if c.get("id") == char_id:
                return c
        return None
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_character(payload: Dict[str, Any]) -> Dict[str, Any]:
    CHARACTERS_DIR.mkdir(parents=True, exist_ok=True)
    raw_id = payload.get("id") or payload.get("name") or "custom-char"
    char_id = re.sub(r"[^a-zA-Z0-9_-]", "-", raw_id.strip().lower()).strip("-") or "custom-char"
    payload["id"] = char_id

    # Ensure standard Live2D interface block exists
    live2d = payload.get("live2d") or {}
    payload["live2d"] = {
        "renderer": live2d.get("renderer", "live2d" if live2d.get("modelUrl") else "svg-maid"),
        "modelUrl": live2d.get("modelUrl", ""),
        "scale": float(live2d.get("scale", 0.25)),
        "offsetX": float(live2d.get("offsetX", 0)),
        "offsetY": float(live2d.get("offsetY", 0)),
        "emotionMap": live2d.get(
            "emotionMap",
            {
                "idle": {"expression": "", "motion": "Idle"},
                "happy": {"expression": "happy", "motion": "Tap"},
                "smug": {"expression": "smug", "motion": "Tap"},
                "annoyed": {"expression": "angry", "motion": "Shake"},
                "shy": {"expression": "shy", "motion": "Tap"},
                "serious": {"expression": "serious", "motion": "Idle"},
            },
        ),
    }

    path = CHARACTERS_DIR / f"{char_id}.json"
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return payload


def delete_character(char_id: str) -> bool:
    if char_id == "maid-chan":
        return False  # Protect default character
    path = CHARACTERS_DIR / f"{char_id}.json"
    if path.exists():
        path.unlink()
        return True
    return False


def scan_local_live2d_models() -> List[Dict[str, str]]:
    """Scan models/ directory for .model3.json (Cubism 4) or .model.json (Cubism 2)."""
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    found: List[Dict[str, str]] = []
    for pattern, version in (("**/*.model3.json", "cubism4"), ("**/*.model.json", "cubism2")):
        for p in sorted(MODELS_DIR.glob(pattern)):
            rel = p.relative_to(MODELS_DIR).as_posix()
            found.append(
                {
                    "name": p.parent.name if p.parent != MODELS_DIR else p.stem,
                    "version": version,
                    "url": f"/models/{rel}",
                }
            )
    return found
