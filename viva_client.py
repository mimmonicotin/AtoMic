"""
viva_client.py — Optional, zero-dependency bridge from AtoMic to VIVA Desktop & pc_router.py.

AtoMic always runs 100% standalone. When VIVA OS is installed and running locally
(default: http://127.0.0.1:8090), this helper lets AtoMic:
  - Read Sentinella PC health (.tools/sentinella/stato.json) before heavy indexing.
  - Query VIVA status (/health, /comms/relay, /azioni/richieste) for Fast-Path & HUD.
  - Optionally route LLM completions through VIVA pc_router (/v1/chat/completions)
    with unified failover across configured providers.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_ROUTER_URL = "http://127.0.0.1:8090"
SENTINELLA_FRESH_S = 120.0


def find_viva_root(env: dict[str, str] | None = None) -> Path | None:
    src = env if env is not None else os.environ
    explicit = (src.get("VIVA_OS_DIR") or "").strip()
    candidates = [Path(explicit)] if explicit else []
    home = Path.home()
    candidates.extend([home / "Desktop" / "VIVA OS", home / "VIVA OS"])
    for cand in candidates:
        try:
            if (cand / "viva-android-integration" / "tools" / "pc_router.py").is_file() or (cand / ".tools" / "sentinella").is_dir():
                return cand.resolve()
        except OSError:
            continue
    return None


def router_url(env: dict[str, str] | None = None) -> str:
    src = env if env is not None else os.environ
    return (src.get("VIVA_ROUTER_URL") or DEFAULT_ROUTER_URL).rstrip("/")


def read_router_token(viva_root: Path | None = None, env: dict[str, str] | None = None) -> str | None:
    src = env if env is not None else os.environ
    tok = (src.get("VIVA_ROUTER_TOKEN") or "").strip()
    if tok:
        return tok
    root = viva_root or find_viva_root(src)
    if root is None:
        return None
    for rel in (
        Path("recovery") / "orchestration" / "router.token",
        Path("viva-android-integration") / "recovery" / "orchestration" / "router.token",
    ):
        p = root / rel
        try:
            if p.is_file():
                val = p.read_text(encoding="utf-8").strip()
                if val:
                    return val
        except OSError:
            continue
    return None


def sentinella_status(viva_root: Path | None = None, now: float | None = None) -> dict:
    """Returns Sentinella PC state. Never blocks AtoMic if VIVA is not installed."""
    root = viva_root or find_viva_root()
    if root is None:
        return {"present": False, "fresh": False, "livello": "unknown"}
    path = root / ".tools" / "sentinella" / "stato.json"
    if not path.is_file():
        return {"present": False, "fresh": False, "livello": "unknown"}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"present": True, "fresh": False, "livello": "unknown"}
    ts_raw = str(data.get("ts") or "")
    age_s = None
    fresh = False
    if ts_raw:
        try:
            parsed = dt.datetime.fromisoformat(ts_raw.replace("Z", "+00:00"))
            ref = now if now is not None else time.time()
            age_s = max(0.0, ref - parsed.timestamp())
            fresh = age_s <= SENTINELLA_FRESH_S
        except ValueError:
            fresh = False
    return {
        "present": True,
        "fresh": fresh,
        "age_s": round(age_s, 1) if age_s is not None else None,
        "livello": str(data.get("livello") or "unknown") if fresh else "stale",
        "ramPct": data.get("ramPct"),
        "cpu": data.get("cpu"),
        "motivi": data.get("motivi") or [],
    }


def is_heavy_work_allowed(viva_root: Path | None = None, now: float | None = None) -> tuple[bool, str]:
    """Checks whether Sentinella permits heavy indexing. Standalone PCs default to allowed."""
    st = sentinella_status(viva_root, now=now)
    if not st["present"] or not st["fresh"]:
        return True, st["livello"]
    if st["livello"] == "rosso":
        reasons = ", ".join(str(x) for x in st.get("motivi", [])[:3])
        return False, f"rosso ({reasons})" if reasons else "rosso"
    return True, st["livello"]


def _get_json(url: str, token: str | None = None, timeout: float = 2.0) -> tuple[int, dict]:
    headers = {"User-Agent": "AtoMic/1.0"}
    if token:
        headers["X-Viva-Token"] = token
    req = urllib.request.Request(url, method="GET", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return resp.status, json.loads(raw or "{}")
    except urllib.error.HTTPError as e:
        return e.code, {"error": f"http_{e.code}"}
    except Exception:
        return 0, {"error": "offline"}


def viva_status(timeout: float = 2.0) -> dict:
    """Compact status of optional VIVA router + phone relay + pending approvals + Sentinella."""
    root = find_viva_root()
    base = router_url()
    tok = read_router_token(root)
    sent = sentinella_status(root)
    h_code, health = _get_json(f"{base}/health", token=None, timeout=timeout)
    online = h_code == 200
    phone_online = False
    relay_count = 0
    pending_actions = 0
    if online and tok:
        r_code, relay = _get_json(f"{base}/comms/relay", token=tok, timeout=timeout)
        if r_code == 200:
            phone_online = bool(relay.get("phone_online"))
            relay_count = len(relay.get("items") or [])
        a_code, acts = _get_json(f"{base}/azioni/richieste", token=tok, timeout=timeout)
        if a_code == 200:
            pending_actions = len(acts.get("richieste") or [])
    return {
        "viva_root_found": root is not None,
        "router_url": base,
        "router_online": online,
        "token_configured": bool(tok),
        "phone_online": phone_online,
        "relay_messages": relay_count,
        "pending_actions": pending_actions,
        "sentinella": sent,
        "health": health if online else None,
    }


def format_status_summary(st: dict | None = None) -> str:
    s = st if st is not None else viva_status()
    if not s.get("router_online"):
        sent = s.get("sentinella") or {}
        if sent.get("present"):
            return f"VIVA Router offline ({s.get('router_url')}). Sentinella: {sent.get('livello', 'unknown')}."
        return "VIVA non collegato (modalità standalone attiva)."
    parts = [
        "VIVA Router ONLINE",
        f"Telefono: {'online' if s.get('phone_online') else 'offline'}",
        f"Messaggi relay: {s.get('relay_messages', 0)}",
        f"Approvazioni in attesa: {s.get('pending_actions', 0)}",
        f"Sentinella: {(s.get('sentinella') or {}).get('livello', 'unknown')}",
    ]
    return " | ".join(parts)


def format_pending_approvals(timeout: float = 2.0) -> str:
    root = find_viva_root()
    base = router_url()
    tok = read_router_token(root)
    if not tok:
        return "VIVA non configurato o token assente."
    code, doc = _get_json(f"{base}/azioni/richieste", token=tok, timeout=timeout)
    if code != 200:
        return f"VIVA Router non raggiungibile ({doc.get('error', code)})."
    items = doc.get("richieste") or []
    if not items:
        return "Nessuna approvazione in attesa su VIVA."
    lines = [f"Approvazioni in attesa ({len(items)}):"]
    for it in items[:8]:
        lines.append(f"- [{it.get('id', '?')}] {it.get('agente', '?')}: {it.get('azione', '?')} — {str(it.get('perche', ''))[:80]}")
    return "\n".join(lines)


def _post_json(url: str, body: dict, token: str | None = None, timeout: float = 20.0) -> tuple[int, dict]:
    headers = {"User-Agent": "AtoMic/2.2", "Content-Type": "application/json"}
    if token:
        headers["X-Viva-Token"] = token
    req = urllib.request.Request(
        url,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers=headers,
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return resp.status, json.loads(raw or "{}")
    except urllib.error.HTTPError as e:
        return e.code, {"error": f"http_{e.code}"}
    except Exception:
        return 0, {"error": "offline"}


def router_chat(
    messages: list[dict],
    *,
    max_tokens: int = 512,
    temperature: float = 0.2,
    timeout: float = 25.0,
) -> tuple[bool, str, str]:
    """Routes a chat completion through VIVA pc_router.py (/v1/chat/completions) for unified failover.
    Returns (ok, reply_text_or_error, model_label). Falls back cleanly when router is offline.
    """
    base = router_url()
    tok = read_router_token(find_viva_root())
    code, doc = _post_json(
        f"{base}/v1/chat/completions",
        {"messages": messages, "max_tokens": int(max_tokens), "temperature": float(temperature)},
        token=tok,
        timeout=timeout,
    )
    if code != 200:
        return False, str(doc.get("error") or f"http_{code}"), "viva-router"
    try:
        text = str(doc["choices"][0]["message"]["content"] or "").strip()
        model = str(doc.get("model") or "viva-router")
        return True, text, model
    except (KeyError, IndexError, TypeError):
        return False, "bad_response", "viva-router"


def push_relay_alert(title: str, text: str, *, timeout: float = 2.5) -> dict:
    """Best-effort push notification into VIVA CommsRelay for the phone companion."""
    base = router_url()
    tok = read_router_token(find_viva_root())
    if not tok:
        return {"ok": False, "reason": "no_token"}
    body = {
        "from": "AtoMic",
        "text": f"[{str(title or 'AtoMic')[:40]}] {str(text or '')[:220]}",
    }
    code, doc = _post_json(f"{base}/comms/relay/reply", body, token=tok, timeout=timeout)
    if code == 200:
        return {"ok": True, "relay": doc}
    return {"ok": False, "reason": str(doc.get("error") or f"http_{code}")}
