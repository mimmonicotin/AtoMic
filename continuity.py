"""
continuity.py — Open-Source State Handoff & Spatial Drop between Windows PC and Android.

Transfers *living work state* (active doc/page, highlight, draft text, focus note, open URLs)
rather than just raw files. Strictly Privacy-Shielded on sensitive windows.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Any

SCHEMA = "atomic.continuity.v1"

MAX_DROP_BYTES = 16 * 1024 * 1024
ALLOWED_DROP_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".pdf", ".txt", ".md", ".csv"})

_SENSITIVE_KEYWORDS = (
    "bitwarden", "1password", "keepass", "lastpass", "dashlane", "proton pass",
    "paypal", "revolut", "intesa sanpaolo", "unicredit", "fineco", "poste.it",
    "banking", "home banking", "carte di pagamento", "inprivate", "incognito",
    "navigazione in incognito", "windows security", "sicurezza di windows",
)


def default_state_path() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / "AtoMic"
    base.mkdir(parents=True, exist_ok=True)
    return base / "continuity_state.json"


def default_inbox_dir() -> Path:
    viva_inbox = Path.home() / "Desktop" / "VIVA OS" / "inbox" / "Telefono"
    if viva_inbox.parent.parent.is_dir():
        viva_inbox.mkdir(parents=True, exist_ok=True)
        return viva_inbox
    local_inbox = Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / "AtoMic" / "inbox"
    local_inbox.mkdir(parents=True, exist_ok=True)
    return local_inbox


def _is_sensitive(text: str) -> bool:
    low = (text or "").lower()
    return any(kw in low for kw in _SENSITIVE_KEYWORDS)


def _safe_filename(name: str) -> str:
    base = Path(name or "drop.txt").name
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", base).strip().rstrip(". ")[:100].rstrip(". ")
    if not cleaned or cleaned.startswith("."):
        raise ValueError("invalid_filename")
    ext = Path(cleaned).suffix.lower()
    if ext not in ALLOWED_DROP_EXTS:
        raise ValueError("unsupported_file_type")
    return cleaned


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")


def push_handoff(
    *,
    origin: str = "pc",
    active_window: str = "",
    doc_path: str = "",
    doc_name: str = "",
    doc_page: int = 0,
    highlight: str = "",
    note: str = "",
    draft_text: str = "",
    open_urls: list[str] | None = None,
    focus_topic: str = "",
    state_path: Path | None = None,
    episodic_db: Path | None = None,
) -> dict[str, Any]:
    """Saves the latest cross-device live work snapshot atomically."""
    shielded = _is_sensitive(active_window) or _is_sensitive(doc_name)
    ts = time.time()
    hid = "h" + hashlib.sha256(f"{origin}|{ts}|{note}".encode("utf-8")).hexdigest()[:12]
    safe_urls = [] if shielded else [
        str(u)[:300] for u in (open_urls or []) if isinstance(u, str) and u.startswith(("http://", "https://"))
    ][:6]

    doc: dict[str, Any] = {
        "schema": SCHEMA,
        "id": hid,
        "ts": ts,
        "ts_iso": _now_iso(),
        "origin": "phone" if str(origin).lower() == "phone" else "pc",
        "privacy_shielded": shielded,
        "active_window": "" if shielded else str(active_window or "")[:160],
        "doc_path": "" if shielded else str(doc_path or "")[:260],
        "doc_name": "" if shielded else str(doc_name or (Path(doc_path).name if doc_path else ""))[:120],
        "doc_page": 0 if shielded else max(0, int(doc_page or 0)),
        "highlight": "" if shielded else str(highlight or "")[:500],
        "note": str(note or "")[:500],
        "draft_text": "" if shielded else str(draft_text or "")[:1500],
        "open_urls": safe_urls,
        "focus_topic": str(focus_topic or "")[:120],
    }
    raw = json.dumps(doc, indent=2, ensure_ascii=False)
    doc["sha256"] = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]

    dest = state_path or default_state_path()
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, dest)

    if not shielded:
        try:
            import episodic_memory
            episodic_memory.record_event(
                "handoff_sent",
                f"Handoff {doc['origin']}: {doc['doc_name'] or doc['focus_topic'] or doc['note'] or 'stato aggiornato'}"[:200],
                app="continuity",
                window_title=doc["active_window"],
                detail={"id": hid, "page": doc["doc_page"]},
                source=doc["origin"],
                db_path=episodic_db,
            )
        except Exception:
            pass
    return doc


def pull_handoff(state_path: Path | None = None) -> dict[str, Any]:
    """Reads the latest cross-device live work snapshot."""
    p = state_path or default_state_path()
    if not p.is_file():
        return {"schema": SCHEMA, "available": False, "reason": "no_handoff_yet"}
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
        doc["available"] = True
        return doc
    except (OSError, ValueError):
        return {"schema": SCHEMA, "available": False, "reason": "handoff_unreadable"}


def _notify_windows(title: str, message: str) -> None:
    """Non-blocking Windows notification for Spatial Drop (best-effort, zero extra deps)."""
    if os.name != "nt":
        return
    try:
        import subprocess
        safe_t = (title or "AtoMic").replace("'", "''")[:60]
        safe_m = (message or "").replace("'", "''")[:140]
        ps = (
            "Add-Type -AssemblyName System.Windows.Forms; "
            "$n = New-Object System.Windows.Forms.NotifyIcon; "
            "$n.Icon = [System.Drawing.SystemIcons]::Information; "
            "$n.Visible = $true; "
            f"$n.ShowBalloonTip(4500, '{safe_t}', '{safe_m}', [System.Windows.Forms.ToolTipIcon]::Info); "
            "Start-Sleep -Seconds 5; $n.Dispose()"
        )
        subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception:
        pass


def open_last_drop(state_path: Path | None = None) -> dict[str, Any]:
    """Opens the most recent Continuity / Spatial Drop file on the PC."""
    h = pull_handoff(state_path=state_path)
    p = Path(str(h.get("doc_path") or "")) if h.get("available") else None
    if p is None or not p.is_file():
        return {"ok": False, "reason": "drop_file_missing"}
    if os.name == "nt":
        os.startfile(str(p))  # noqa: S606 - owner-triggered local preview
    return {"ok": True, "path": str(p), "name": p.name}


def spatial_drop(
    filename: str,
    data: bytes,
    *,
    note: str = "",
    inbox_dir: Path | None = None,
    state_path: Path | None = None,
    episodic_db: Path | None = None,
    notify: bool = True,
    auto_ocr: bool = True,
    rag_db: Path | None = None,
) -> dict[str, Any]:
    """Receives a phone photo/PDF/note safely, stores it in inbox, optionally runs native offline OCR
    into doc_rag FTS5, and updates Continuity handoff.
    """
    if not isinstance(data, (bytes, bytearray)) or len(data) == 0 or len(data) > MAX_DROP_BYTES:
        raise ValueError("invalid_drop_size")
    safe_name = _safe_filename(filename)
    inbox = (inbox_dir or default_inbox_dir()).resolve()
    inbox.mkdir(parents=True, exist_ok=True)
    stem = Path(safe_name).stem
    ext = Path(safe_name).suffix
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = (inbox / f"{stamp}_{stem}{ext}").resolve()
    if dest.parent != inbox:
        raise ValueError("path_escape")

    tmp = dest.with_suffix(ext + ".tmp")
    tmp.write_bytes(bytes(data))
    os.replace(tmp, dest)
    sha = hashlib.sha256(bytes(data)).hexdigest()[:16]

    # Native offline Windows OCR + instant single-file FTS5 indexing for images & PDFs
    ocr_info: dict[str, Any] = {"ran": False}
    indexed_path: Path | None = dest if ext.lower() == ".pdf" or ext.lower() in {".txt", ".md", ".csv"} else None
    ocr_preview = ""
    if auto_ocr and ext.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
        try:
            import win_ocr
            ores = win_ocr.extract_text(dest)
            if ores.get("ok") and ores.get("text"):
                ocr_txt_path = dest.with_suffix(ext + ".ocr.txt")
                ocr_txt_path.write_text(ores["text"], encoding="utf-8")
                indexed_path = ocr_txt_path
                ocr_preview = ores["text"][:280]
                ocr_info = {"ran": True, "ok": True, "chars": len(ores["text"]), "ocr_file": str(ocr_txt_path)}
            else:
                ocr_info = {"ran": True, "ok": False, "reason": ores.get("reason", "empty")}
        except Exception:
            ocr_info = {"ran": True, "ok": False, "reason": "ocr_error"}

    if indexed_path is not None:
        try:
            import doc_rag
            doc_rag.index_single_file(indexed_path, db_path=rag_db)
        except Exception:
            pass

    push_handoff(
        origin="phone",
        doc_path=str(dest),
        doc_name=dest.name,
        highlight=ocr_preview,
        note=note or f"Spatial Drop dal telefono ({safe_name})",
        focus_topic="spatial_drop",
        state_path=state_path,
        episodic_db=episodic_db,
    )
    try:
        import episodic_memory
        episodic_memory.record_event(
            "spatial_drop",
            f"Drop dal telefono: {safe_name}" + (f" (OCR {ocr_info.get('chars', 0)} ch)" if ocr_info.get("ok") else ""),
            app="continuity",
            window_title=dest.name,
            detail={"size": len(data), "sha256": sha, "ocr": ocr_info.get("ok", False)},
            source="phone",
            db_path=episodic_db,
        )
    except Exception:
        pass
    if notify:
        extra = f" · OCR indicizzato ({ocr_info['chars']} ch)" if ocr_info.get("ok") else ""
        _notify_windows("AtoMic · Spatial Drop ricevuto", f"{safe_name} ({len(data)//1024} KB){extra}")

    return {
        "schema": SCHEMA,
        "ok": True,
        "name": dest.name,
        "path": str(dest),
        "size": len(data),
        "sha256": sha,
        "ocr": ocr_info,
    }
