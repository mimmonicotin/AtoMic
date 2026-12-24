"""transcribe.py — Precisione STT stile Claude/Codex: correzione conservativa della trascrizione.

Whisper (veloce, ~0.18s) può sbagliare omofoni, nomi e termini tecnici. Questo modulo aggiunge
una passata di correzione CONSERVATIVA via LLM (stesso provider già configurato nell'engine,
zero chiavi nuove, zero cloud extra): corregge solo errori chiari, mai il senso.

Guard inclusive: correzione vuota, sospettamente lunga o eccezione ⇒ torna il testo grezzo.
Disattivabile con ATOMIC_STT_REFINE=0.
"""
from __future__ import annotations

SYSTEM = (
    "Sei un correggitore della trascrizione Whisper di comandi vocali per un assistente desktop Windows.\n"
    "Regole: correggi SOLO errori chiari (omofoni, nomi sbagliati, termini tecnici storpiati) usando i nomi noti e il vocabolario.\n"
    "NON riscrivere il senso, NON tradurre, NON aggiungere nulla, NON togliere nulla.\n"
    "Se la trascrizione è già corretta, restituiscila identica. Rispondi SOLO con il testo corretto, senza virgolette né spiegazioni."
)

# Nomi che Whisper sbaglia più spesso (accento italiano + misto inglese), oltre al vocabolario base.
_TRICKY_NAMES = (
    "Stata", "MetaTrader", "TradingView", "VS Code", "Visual Studio Code", "PowerPoint",
    "WhatsApp", "YouTube", "YouTube Music", "GitHub", "GitLab", "ChatGPT", "Spotify",
    "Discord", "Telegram", "Excel", "Word", "Chrome", "Edge", "Firefox", "VLC", "Steam",
    "Notepad", "PowerShell", "Gmail", "Google Drive", "LinkedIn", "Netflix", "TikTok",
    "Reddit", "Instagram", "Pinterest", "Twitch", "wordreference", "Treccani", "Canva", "Figma",
)


def correction_prompt(raw: str, vocab=(), extra_names=()) -> str:
    """Contenuto utente della passata di correzione: testo grezzo + nomi noti + vocabolario utente."""
    names = list(dict.fromkeys([*(extra_names or ()), *_TRICKY_NAMES]))[:70]
    v = list(dict.fromkeys(vocab or []))[:30]
    parts = ["Trascrizione grezza:", f'"{raw}"']
    if names:
        parts.append("Nomi noti (app/siti/tool): " + ", ".join(names) + ".")
    if v:
        parts.append("Vocabolario utente: " + ", ".join(v) + ".")
    parts.append("Testo corretto:")
    return "\n".join(parts)


def correct_transcript(raw: str, llm_fn, vocab=(), extra_names=(), max_ratio: float = 2.2) -> str:
    """Correzione conservativa: applica la risposta LLM solo se plausibile, altrimenti tiene l'originale."""
    text = (raw or "").strip()
    if not text or llm_fn is None or len(text) < 3:
        return text
    try:
        out = (llm_fn(correction_prompt(text, vocab, extra_names)) or "").strip()
    except Exception:
        return text
    out = out.strip().strip('"').strip()
    if not out:
        return text
    # Guard: una "correzione" molto più lunga del grezzo è sospetta (ripetizioni, sproloqui) → tiene l'originale.
    if len(out) > max(len(text) * max_ratio, len(text) + 40):
        return text
    return out