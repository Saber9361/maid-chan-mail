#!/usr/bin/env python3
"""Download Live2D official Cubism 4 sample model (Mao) into models/Mao/."""
import json
import urllib.request
from pathlib import Path

ROOT_API = "https://api.github.com/repos/Live2D/CubismWebSamples/contents/Samples/Resources/Mao"
DEST = Path(__file__).resolve().parent / "Mao"


def download_dir(api_url: str, dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(api_url, headers={"User-Agent": "maid-chan-mail"})
    with urllib.request.urlopen(req, timeout=30) as r:
        items = json.loads(r.read().decode("utf-8"))
    for it in items:
        if it["type"] == "file":
            out = dest / it["name"]
            if not out.exists():
                print("Downloading:", out)
                urllib.request.urlretrieve(it["download_url"], str(out))
        elif it["type"] == "dir":
            download_dir(it["url"], dest / it["name"])


if __name__ == "__main__":
    download_dir(ROOT_API, DEST)
    print("✅ Mao sample model ready at:", DEST)
