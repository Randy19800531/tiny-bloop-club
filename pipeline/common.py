"""Shared helpers: paths, config, logging, history, Claude API client."""
import json
import logging
import os
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = ROOT / "out"
ASSETS = ROOT / "assets"
HISTORY_FILE = DATA / "history.json"
TRENDS_FILE = DATA / "trends.json"

log = logging.getLogger("kidstube")


def setup_logging():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


def load_config():
    with open(ROOT / "config.yaml", "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def now():
    return datetime.now(timezone.utc)


def load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(path, obj):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    tmp = str(path) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


# ---------------------------------------------------------------- history
def load_history():
    return load_json(HISTORY_FILE, {"videos": []})


def add_history(entry):
    h = load_history()
    h["videos"].append(entry)
    save_json(HISTORY_FILE, h)


def recent_uploads(days):
    cutoff = now() - timedelta(days=days)
    out = []
    for v in load_history()["videos"]:
        try:
            t = datetime.fromisoformat(v["created"])
        except (KeyError, ValueError):
            continue
        if t >= cutoff and v.get("uploaded"):
            out.append(v)
    return out


def recent_themes(days):
    cutoff = now() - timedelta(days=days)
    themes = []
    for v in load_history()["videos"]:
        try:
            t = datetime.fromisoformat(v["created"])
        except (KeyError, ValueError):
            continue
        if t >= cutoff:
            themes.append(v.get("theme", ""))
    return [t for t in themes if t]


def recent_formats(n=6):
    return [v.get("formats", []) for v in load_history()["videos"][-n:]]


# ---------------------------------------------------------------- LLM (plain REST, FREE providers by default)
# provider is chosen in config.yaml (ai.provider): gemini (free tier) | groq (free tier) | anthropic (paid, optional)
def _call_gemini(system, user, model, max_tokens, temperature):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is not set (free key: https://aistudio.google.com/apikey)")
    r = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        params={"key": key}, timeout=120,
        json={"systemInstruction": {"parts": [{"text": system}]},
              "contents": [{"role": "user", "parts": [{"text": user}]}],
              "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens,
                                   "responseMimeType": "application/json"}})
    if r.status_code in (429, 500, 502, 503):
        raise RuntimeError(f"transient HTTP {r.status_code}")
    r.raise_for_status()
    parts = r.json()["candidates"][0]["content"]["parts"]
    return "".join(p.get("text", "") for p in parts)


def _call_groq(system, user, model, max_tokens, temperature):
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        raise RuntimeError("GROQ_API_KEY is not set (free key: https://console.groq.com/keys)")
    r = requests.post("https://api.groq.com/openai/v1/chat/completions", timeout=120,
                      headers={"Authorization": f"Bearer {key}"},
                      json={"model": model, "max_tokens": max_tokens, "temperature": temperature,
                            "response_format": {"type": "json_object"},
                            "messages": [{"role": "system", "content": system},
                                         {"role": "user", "content": user}]})
    if r.status_code in (429, 500, 502, 503):
        raise RuntimeError(f"transient HTTP {r.status_code}")
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def _call_anthropic(system, user, model, max_tokens, temperature):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set")
    r = requests.post("https://api.anthropic.com/v1/messages", timeout=120,
                      headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                      json={"model": model, "max_tokens": max_tokens, "temperature": temperature,
                            "system": system, "messages": [{"role": "user", "content": user}]})
    if r.status_code in (429, 500, 502, 503, 529):
        raise RuntimeError(f"transient HTTP {r.status_code}")
    r.raise_for_status()
    return "".join(b.get("text", "") for b in r.json()["content"] if b.get("type") == "text")


_PROVIDERS = {"gemini": _call_gemini, "groq": _call_groq, "anthropic": _call_anthropic}


def llm(system, user, model=None, max_tokens=2500, temperature=0.9):
    ai = load_config()["ai"]
    fn = _PROVIDERS[os.environ.get("LLM_PROVIDER") or ai["provider"]]
    model = os.environ.get("LLM_MODEL") or ai["model"]
    last = None
    for attempt in range(5):
        try:
            return fn(system, user, model, max_tokens, temperature)
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 ** attempt * 4)      # free tiers rate-limit; back off patiently
    raise RuntimeError(f"LLM call failed: {last}")


claude = llm  # backwards-compatible name used by the other modules


def extract_json(text):
    """Pull the first JSON object/array out of a model reply (tolerates code fences)."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.M)
    start = min([i for i in (text.find("{"), text.find("[")) if i != -1], default=-1)
    if start == -1:
        raise ValueError("no JSON in model reply")
    opener = text[start]
    closer = "}" if opener == "{" else "]"
    end = text.rfind(closer)
    return json.loads(text[start:end + 1])
