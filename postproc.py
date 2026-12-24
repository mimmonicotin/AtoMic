"""postproc.py — Pipeline locale stile hex: vocabolario + regole di output per app (0 cloud, fail-open).

Tutto vive in %LOCALAPPDATA%\\AtoMic\\ e non lascia MAI il PC:
- vocabolario.txt : nomi/termini che la trascrizione (Whisper/Gemini) deve riconoscere,
                    uno per riga (# = commento). Letto come prompt di trascrizione.
- postproc.json   : regole di stile/rimpiazzi per app, iniettate nel prompt della Dettatura Smart:

    {
      "global": {"notes": "tono formale", "replacements": {"xke": "che"}},
      "apps": {
        "whatsapp": {"notes": "testo breve, niente markdown"},
        "excel":    {"replacements": {"foglio": "foglio"}}
      }
    }

Le chiavi di apps sono matchizzate per sottostringa normalizzata (es. "WhatsApp — Mario" → "whatsapp").
Ogni funzione è fail-open: file mancanti/corrotti ⇒ comportamento neutro, mai crash.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

# Termini base sempre presenti nel prompt di trascrizione (nomi app/tool che Whisper sbaglia di solito).
_BASE_VOCAB = "Chrome, YouTube, VS Code, Excel, PowerPoint, PDF, PowerShell, WhatsApp, Spotify, GitHub, ChatGPT, Stata, MetaTrader, TradingView, TikTok, Reddit, Netflix, Twitch, Canva, Figma, wordreference"


def app_dir() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "AtoMic"


def vocab_path() -> Path:
    return app_dir() / "vocabolario.txt"


def rules_path() -> Path:
    return app_dir() / "postproc.json"


def load_vocab(limit: int = 60) -> list[str]:
    """Termini dell'utente (uno per riga, # = commento), deduplicati. Limite duro: il prompt è un suggerimento, non una licenza."""
    terms: list[str] = []
    seen: set[str] = set()
    try:
        raw = vocab_path().read_text(encoding="utf-8", errors="replace")
    except Exception:
        return terms
    for line in raw.splitlines():
        t = line.strip()
        if not t or t.startswith("#"):
            continue
        key = t.lower()
        if key in seen:
            continue
        seen.add(key)
        terms.append(t)
        if len(terms) >= max(1, min(limit, 60)):
            break
    return terms


def whisper_prompt() -> str:
    """Prompt per la trascrizione: termini base + vocabolario utente (≤ 400 caratteri)."""
    prompt = f"Italiano e termini tecnici: {_BASE_VOCAB}."
    terms = load_vocab()
    if terms:
        prompt += " Nomi propri e termini ricorrenti: " + ", ".join(terms) + "."
    return prompt[:400]


def load_rules() -> dict:
    try:
        data = json.loads(rules_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _normalize(s: str) -> str:
    return " ".join("".join(ch for ch in (s or "").lower() if ch.isalnum() or ch.isspace()).split())


def app_rules_for(app_title: str) -> dict:
    """Regole dell'app attiva: match per sottostringa normalizzata, vince la chiave più lunga (più specifica)."""
    title = _normalize(app_title)
    if not title:
        return {}
    match_key = ""
    match_val: dict = {}
    for key, val in (load_rules().get("apps") or {}).items():
        k = _normalize(str(key))
        if not k or not isinstance(val, dict):
            continue
        if k in title or title in k:
            if len(k) > len(match_key):
                match_key, match_val = k, val
    return match_val


def apply_text_rules(text: str, app_title: str = "") -> str:
    """Rimpiazzi deterministici: prima globali, poi quelli dell'app attiva."""
    out = text or ""
    rules = load_rules()
    for scope in (rules.get("global") or {}, app_rules_for(app_title) or {}):
        for src, dst in (scope.get("replacements") or {}).items():
            if src:
                out = out.replace(str(src), str(dst))
    return out


def foreground_title() -> str:
    """Titolo della finestra attiva (best-effort: fail-open a stringa vuota)."""
    try:
        import ctypes
        u32 = ctypes.windll.user32
        buf = ctypes.create_unicode_buffer(256)
        u32.GetWindowTextW(u32.GetForegroundWindow(), buf, 256)
        return (buf.value or "").strip()
    except Exception:
        return ""


def dictation_extras(app_title: str = "") -> str:
    """Frammento da aggiungere al prompt della Dettatura Smart: app attiva + regole di stile/rimpiazzi."""
    title = (app_title or "").strip()
    if not title:
        title = foreground_title()
    if not title or title.lower().startswith("atomic"):
        return ""
    rules = load_rules()
    g = rules.get("global") if isinstance(rules.get("global"), dict) else {}
    a = app_rules_for(title)
    notes = [str(x["notes"]) for x in (g, a) if isinstance(x, dict) and x.get("notes")]
    reps = {}
    reps.update((g.get("replacements") or {}) if isinstance(g.get("replacements"), dict) else {})
    reps.update((a.get("replacements") or {}) if isinstance(a.get("replacements"), dict) else {})
    if not notes and not reps:
        return ""  # Nessuna regola configurata: zero rumore nel prompt
    parts = [f"App attiva: {title[:60]}."]
    if notes:
        parts.append("Regole di stile per questo output: " + " · ".join(notes) + ".")
    if reps:
        pretty = "; ".join(f"«{k}»→«{v}»" for k, v in list(reps.items())[:10])
        parts.append(f"Rimpiazzi da applicare: {pretty}.")
    return " ".join(parts)