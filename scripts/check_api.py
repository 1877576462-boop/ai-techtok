#!/usr/bin/env python3
"""Quickly verify relay API connectivity and available models."""
import json
import os
import urllib.error
import urllib.request
from pathlib import Path


def load_env(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())


def main() -> None:
    load_env(Path(__file__).resolve().parent.parent / ".env")
    base_url = os.environ["OPENAI_BASE_URL"].rstrip("/")
    api_key = os.environ["OPENAI_API_KEY"]
    model = os.environ["OPENAI_MODEL"]

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "User-Agent": "ai-techtok/1.0",
    }

    print(f"Checking models at {base_url}/models ...")
    req = urllib.request.Request(f"{base_url}/models", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            models = [m.get("id", "") for m in data.get("data", [])]
            print(f"Found {len(models)} models.")
            matches = [m for m in models if "astra" in m.lower() or "gpt" in m.lower()]
            print("Matching models:", matches[:40])
            if model in models:
                print(f"Exact match found for configured model: {model}")
            else:
                print(f"Configured model '{model}' NOT in /models list.")
    except Exception as e:
        print(f"/models check failed: {e}")

    print(f"\nTesting chat completion with model={model} ...")
    payload = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": "回复OK两个字即可"}],
        "max_tokens": 20,
    }).encode("utf-8")
    req2 = urllib.request.Request(f"{base_url}/chat/completions", data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req2, timeout=30) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            reply = body["choices"][0]["message"]["content"]
            print(f"Chat completion SUCCESS! Reply: {reply!r}")
    except urllib.error.HTTPError as e:
        print(f"HTTP Error {e.code}: {e.read().decode('utf-8', errors='replace')[:500]}")
    except Exception as e:
        print(f"Chat completion failed: {e}")


if __name__ == "__main__":
    main()
