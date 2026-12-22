"""
super_tools.py — Everyday high-leverage tools for AtoMic with 1-tap safe Undo.

- read_clipboard(): safe, Privacy-Shielded clipboard read.
- save_draft_md(): non-destructive Markdown draft writer (never overwrites).
- save_csv_safe(): non-destructive CSV table writer.
- undo_last_write(): moves the last created draft/CSV to .undo_trash/ (reversible rollback).
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

_SENSITIVE_WINDOW_KEYWORDS = (
    "bitwarden", "1password", "keepass", "lastpass", "dashlane", "proton pass",
    "paypal", "revolut", "intesa sanpaolo", "unicredit", "fineco", "poste.it",
    "banking", "home banking", "carte di pagamento", "inprivate", "incognito",
    "navigazione in incognito", "windows security", "sicurezza di windows",
)


def _base_dir() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / "AtoMic"
    base.mkdir(parents=True, exist_ok=True)
    return base


def _default_drafts_dir() -> Path:
    d = _base_dir() / "drafts"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _journal_path() -> Path:
    return _base_dir() / "undo_journal.json"


def _slug(value: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9_-]+", "_", (value or "bozza").strip()).strip("_")
    return s[:64] or "bozza"


def _active_window_title() -> str:
    if os.name != "nt":
        return ""
    try:
        import ctypes
        u32 = ctypes.windll.user32
        hwnd = u32.GetForegroundWindow()
        if not hwnd:
            return ""
        n = u32.GetWindowTextLengthW(hwnd)
        if n <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(n + 1)
        u32.GetWindowTextW(hwnd, buf, n + 1)
        return buf.value.strip()
    except Exception:
        return ""


def _is_sensitive_title(title: str) -> str | None:
    low = (title or "").lower()
    for kw in _SENSITIVE_WINDOW_KEYWORDS:
        if kw in low:
            return kw
    return None


def read_clipboard(*, window_title: str | None = None, max_chars: int = 4000) -> dict[str, Any]:
    """Reads text clipboard on Windows, automatically withheld on sensitive windows."""
    win = window_title if window_title is not None else _active_window_title()
    shield = _is_sensitive_title(win)
    if shield:
        return {"ok": False, "reason": "privacy_shield_active", "matched": shield, "text": ""}
    if os.name != "nt":
        return {"ok": False, "reason": "windows_only", "text": ""}
    try:
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
             "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; Get-Clipboard -Raw"],
            capture_output=True,
            timeout=4.0,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        txt = proc.stdout.decode("utf-8", errors="replace").rstrip("\r\n")
        return {"ok": True, "chars": len(txt), "text": txt[:max(1, min(16000, int(max_chars)))]}
    except Exception:
        return {"ok": False, "reason": "clipboard_unreadable", "text": ""}


def _push_undo(entry: dict[str, Any], journal: Path | None = None) -> None:
    jp = journal or _journal_path()
    items = []
    if jp.is_file():
        try:
            items = json.loads(jp.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            items = []
    if not isinstance(items, list):
        items = []
    items.append(entry)
    items = items[-50:]
    jp.parent.mkdir(parents=True, exist_ok=True)
    tmp = jp.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, jp)


def _unique_path(directory: Path, stem: str, ext: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    cand = directory / f"{stem}{ext}"
    n = 2
    while cand.exists():
        cand = directory / f"{stem}_{n}{ext}"
        n += 1
    return cand


def save_draft_md(
    title: str,
    content: str,
    *,
    out_dir: Path | None = None,
    journal_path: Path | None = None,
) -> dict[str, Any]:
    """Writes a non-destructive Markdown draft file and logs it to the 1-tap Undo journal."""
    clean_title = (title or "Bozza AtoMic").strip()[:100]
    body = (content or "").strip()
    if not body:
        raise ValueError("empty_content")
    target_dir = (out_dir or _default_drafts_dir()).resolve()
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = _unique_path(target_dir, f"{stamp}_{_slug(clean_title)}", ".md")
    md = f"# {clean_title}\n\n{body}\n"
    dest.write_text(md, encoding="utf-8")
    sha = hashlib.sha256(md.encode("utf-8")).hexdigest()[:16]
    _push_undo(
        {"action": "create_file", "path": str(dest), "sha256": sha, "ts": dt.datetime.now(dt.timezone.utc).isoformat()},
        journal=journal_path,
    )
    return {"ok": True, "path": str(dest), "name": dest.name, "sha256": sha}


def _csv_cell_safe(val: Any) -> str:
    """Neutralizes spreadsheet formula injection (=, +, -, @, tab, CR) on text cells while keeping real numbers."""
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return str(val)
    s = str(val)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def save_csv_safe(
    title: str,
    rows: list[list[Any]],
    *,
    out_dir: Path | None = None,
    journal_path: Path | None = None,
) -> dict[str, Any]:
    """Writes a non-destructive CSV table (formula-injection safe) and logs it to the 1-tap Undo journal."""
    if not isinstance(rows, list) or not rows:
        raise ValueError("empty_rows")
    buf = io.StringIO()
    writer = csv.writer(buf)
    for row in rows[:2000]:
        if isinstance(row, (list, tuple)):
            writer.writerow([_csv_cell_safe(c) for c in row])
    data = buf.getvalue()
    target_dir = (out_dir or _default_drafts_dir()).resolve()
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = _unique_path(target_dir, f"{stamp}_{_slug(title or 'tabella')}", ".csv")
    dest.write_text(data, encoding="utf-8", newline="")
    sha = hashlib.sha256(data.encode("utf-8")).hexdigest()[:16]
    _push_undo(
        {"action": "create_file", "path": str(dest), "sha256": sha, "ts": dt.datetime.now(dt.timezone.utc).isoformat()},
        journal=journal_path,
    )
    return {"ok": True, "path": str(dest), "name": dest.name, "rows": len(rows), "sha256": sha}


def undo_last_write(*, journal_path: Path | None = None, trash_dir: Path | None = None) -> dict[str, Any]:
    """Reversibly moves the last created draft/CSV into .undo_trash/."""
    jp = journal_path or _journal_path()
    if not jp.is_file():
        return {"ok": False, "reason": "nothing_to_undo"}
    try:
        items = json.loads(jp.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"ok": False, "reason": "journal_unreadable"}
    if not isinstance(items, list) or not items:
        return {"ok": False, "reason": "nothing_to_undo"}

    entry = items.pop()
    tmp = jp.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, jp)

    src = Path(str(entry.get("path") or ""))
    if not src.is_file():
        return {"ok": False, "reason": "file_already_missing", "path": str(src)}
    trash = (trash_dir or (src.parent / ".undo_trash")).resolve()
    trash.mkdir(parents=True, exist_ok=True)
    dst = _unique_path(trash, src.stem, src.suffix)
    shutil.move(str(src), str(dst))
    return {"ok": True, "undone": src.name, "moved_to": str(dst)}
