"""
live_translator.py — Fast, Interruptible Live Translator (IT ⇄ EN / auto) for AtoMic.

Works in three progressive tiers:
  1. Fast configured OpenAI-compatible LLM (FreeInference / Groq / NVIDIA) — natural, idiomatic translation.
  2. Lightweight zero-key HTTPS fallback (`translate.googleapis.com/translate_a/single`, strict timeout).
  3. Offline URL fallback (`https://translate.google.com/...`) if no network is reachable.
"""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from typing import Callable

LANG_NAMES = {
    "it": "Italiano",
    "en": "English",
    "es": "Español",
    "fr": "Français",
    "de": "Deutsch",
    "pt": "Português",
}

_IT_HINTS = {
    "il", "lo", "la", "i", "gli", "le", "di", "del", "della", "che", "non", "sono",
    "una", "uno", "per", "con", "su", "tra", "fra", "come", "dove", "quando", "perché",
    "ciao", "grazie", "prego", "buongiorno", "vorrei", "posso", "puoi", "anche", "molto",
    "questo", "questa", "quello", "quella", "essere", "avere", "fare", "oggi", "domani",
}
_EN_HINTS = {
    "the", "and", "is", "are", "was", "were", "have", "has", "with", "for", "that",
    "this", "from", "you", "your", "can", "could", "would", "should", "what", "where",
    "when", "why", "how", "hello", "thanks", "please", "want", "need", "about", "into",
    "very", "good", "just", "today", "tomorrow", "not", "don't", "it's", "i'm",
}

_PAIRS = ("auto", "it->en", "en->it", "it->es", "it->fr", "it->de")


def cycle_pair(current: str) -> str:
    cur = (current or "auto").lower()
    if cur not in _PAIRS:
        return _PAIRS[0]
    return _PAIRS[(_PAIRS.index(cur) + 1) % len(_PAIRS)]


def pair_label(pair: str) -> str:
    return {
        "auto": "IT ⇄ EN",
        "it->en": "IT → EN",
        "en->it": "EN → IT",
        "it->es": "IT → ES",
        "it->fr": "IT → FR",
        "it->de": "IT → DE",
    }.get((pair or "auto").lower(), "IT ⇄ EN")


def detect_lang(text: str) -> str:
    """Lightweight deterministic IT vs EN detector (zero network, zero tokens)."""
    low = (text or "").lower()
    if any(ch in low for ch in ("à", "è", "é", "ì", "ò", "ù")):
        return "it"
    words = re.findall(r"[a-z']+", low)
    if not words:
        return "it"
    it_score = sum(1 for w in words if w in _IT_HINTS)
    en_score = sum(1 for w in words if w in _EN_HINTS)
    if en_score > it_score:
        return "en"
    if it_score > en_score:
        return "it"
    # Fallback: Italian words commonly end in vowels; English in consonants
    vowel_end = sum(1 for w in words if len(w) >= 3 and w[-1] in "aeiou")
    return "it" if vowel_end >= len(words) * 0.62 else "en"


def resolve_langs(text: str, pair: str = "auto") -> tuple[str, str]:
    p = (pair or "auto").lower()
    if "->" in p:
        src, tgt = p.split("->", 1)
        if src in LANG_NAMES and tgt in LANG_NAMES:
            return src, tgt
    src = detect_lang(text)
    tgt = "en" if src == "it" else "it"
    return src, tgt


def _translate_via_llm(
    text: str,
    src: str,
    tgt: str,
    *,
    llm_fn: Callable[[str, str, str], str] | None = None,
    endpoint: str = "",
    api_key: str = "",
    model: str = "",
) -> str | None:
    src_name = LANG_NAMES.get(src, src)
    tgt_name = LANG_NAMES.get(tgt, tgt)
    if llm_fn is not None:
        out = (llm_fn(text, src, tgt) or "").strip()
        return out or None
    if not (endpoint and api_key and model):
        return None
    body = json.dumps({
        "model": model,
        "temperature": 0.1,
        "max_tokens": 280,
        "messages": [
            {
                "role": "system",
                "content": (
                    f"You are a precise real-time interpreter. Translate the user text from {src_name} to {tgt_name}. "
                    "Return ONLY the natural, accurate translation with no quotes, notes, or explanations."
                ),
            },
            {"role": "user", "content": text},
        ],
    }).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": "AtoMic-Translator/2.5",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=8.0) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    content = (((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
    content = re.sub(r"<think>.*?</think>", "", content, flags=re.S).strip()
    return content.strip('"\'') or None


def _translate_via_mymemory(text: str, src: str, tgt: str) -> str | None:
    """Reliable zero-key public translation fallback (clean JSON, no auth required)."""
    url = f"https://api.mymemory.translated.net/get?q={urllib.parse.quote(text)}&langpair={src}|{tgt}"
    req = urllib.request.Request(url, headers={"User-Agent": "AtoMic/2.5"})
    with urllib.request.urlopen(req, timeout=6.0) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    status = int(data.get("responseStatus") or 0)
    ans = ((data.get("responseData") or {}).get("translatedText") or "").strip()
    if status == 200 and ans:
        return ans
    return None


def _translate_via_public_gtx(text: str, src: str, tgt: str) -> str | None:
    q = urllib.parse.quote(text)
    url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl={src}&tl={tgt}&dt=t&q={q}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=6.0) as resp:
        raw = json.loads(resp.read().decode("utf-8", errors="replace"))
    parts = []
    if isinstance(raw, list) and raw and isinstance(raw[0], list):
        for seg in raw[0]:
            if isinstance(seg, list) and seg and seg[0]:
                parts.append(str(seg[0]))
    out = "".join(parts).strip()
    return out or None


def translate(
    text: str,
    pair: str = "auto",
    *,
    llm_fn: Callable[[str, str, str], str] | None = None,
    endpoint: str = "",
    api_key: str = "",
    model: str = "",
    allow_public_fallback: bool = True,
) -> dict:
    clean = (text or "").strip()
    if not clean:
        return {"ok": False, "reason": "empty", "source": "", "translated": ""}
    src, tgt = resolve_langs(clean, pair)

    # Tier 1: Fast configured LLM
    try:
        ans = _translate_via_llm(clean, src, tgt, llm_fn=llm_fn, endpoint=endpoint, api_key=api_key, model=model)
        if ans:
            return {
                "ok": True,
                "engine": "llm",
                "src": src,
                "tgt": tgt,
                "label": f"{src.upper()} → {tgt.upper()}",
                "source": clean,
                "translated": ans,
                "tts_lang": tgt,
            }
    except Exception:
        pass

    # Tier 2: Zero-key lightweight HTTPS translation (MyMemory first, then Google gtx fallback)
    if allow_public_fallback:
        for eng_name, fn in (("mymemory_free", _translate_via_mymemory), ("gtx_free", _translate_via_public_gtx)):
            try:
                ans = fn(clean, src, tgt)
                if ans:
                    return {
                        "ok": True,
                        "engine": eng_name,
                        "src": src,
                        "tgt": tgt,
                        "label": f"{src.upper()} → {tgt.upper()}",
                        "source": clean,
                        "translated": ans,
                        "tts_lang": tgt,
                    }
            except Exception:
                continue

    # Tier 3: Offline URL fallback
    url = f"https://translate.google.com/?sl={src}&tl={tgt}&text={urllib.parse.quote(clean)}&op=translate"
    return {
        "ok": False,
        "engine": "url_fallback",
        "reason": "offline_or_unavailable",
        "src": src,
        "tgt": tgt,
        "label": f"{src.upper()} → {tgt.upper()}",
        "source": clean,
        "translated": "",
        "fallback_url": url,
    }
