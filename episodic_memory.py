"""
episodic_memory.py — Lightweight Episodic Event Graph for AtoMic (zero video, SQLite WAL + FTS5).

Stores compact semantic state transitions (window changes, RAG searches, skill runs/heals,
continuity handoffs, spatial drops) in a few KB/MB instead of gigabytes of video.
Strictly enforces Privacy Shield: sensitive windows (banking, password managers, incognito)
are NEVER recorded.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import sqlite3
import tempfile
import time
from pathlib import Path
from typing import Any

SCHEMA = "atomic.episodic.v1"

_SENSITIVE_KEYWORDS = (
    "bitwarden", "1password", "keepass", "lastpass", "dashlane", "proton pass",
    "paypal", "revolut", "intesa sanpaolo", "unicredit", "fineco", "poste.it",
    "banking", "home banking", "carte di pagamento", "inprivate", "incognito",
    "navigazione in incognito", "windows security", "sicurezza di windows",
    "password",
)


def default_db_path() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / "AtoMic"
    base.mkdir(parents=True, exist_ok=True)
    return base / "episodic.db"


def _is_sensitive(*texts: str) -> str | None:
    joined = " ".join(t or "" for t in texts).lower()
    for kw in _SENSITIVE_KEYWORDS:
        if kw in joined:
            return kw
    return None


def _connect(db_path: Path | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path or default_db_path()), timeout=5.0)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts REAL NOT NULL,
            ts_iso TEXT NOT NULL,
            kind TEXT NOT NULL,
            app TEXT NOT NULL,
            window_title TEXT NOT NULL,
            summary TEXT NOT NULL,
            detail_json TEXT NOT NULL,
            source TEXT NOT NULL,
            sha256 TEXT NOT NULL
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts DESC)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_events_kind ON events(kind)")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS edges (
            src_id INTEGER NOT NULL,
            dst_id INTEGER NOT NULL,
            rel TEXT NOT NULL,
            PRIMARY KEY (src_id, dst_id, rel)
        )
        """
    )
    conn.execute(
        """
        CREATE VIRTUAL TABLE IF NOT EXISTS events_fts USING fts5(
            event_id UNINDEXED,
            app,
            window_title,
            summary,
            detail_text,
            tokenize='unicode61'
        )
        """
    )
    return conn


def _fts_tokens(query: str) -> list[str]:
    raw = re.findall(r"[A-Za-zÀ-ÿ0-9]+", (query or "").lower())
    stop = {"il", "la", "lo", "le", "di", "da", "in", "su", "per", "con", "the", "and", "che", "del", "della"}
    return list(dict.fromkeys(t for t in raw if len(t) >= 2 and t not in stop))[:10]


def record_event(
    kind: str,
    summary: str,
    *,
    app: str = "",
    window_title: str = "",
    detail: dict[str, Any] | None = None,
    source: str = "atomic",
    dedup_window_s: float = 15.0,
    link_to_id: int | None = None,
    rel: str = "triggered_by",
    db_path: Path | None = None,
    now_ts: float | None = None,
) -> dict[str, Any]:
    """Records one compact episodic event unless Privacy Shield blocks it or it's a duplicate."""
    shield = _is_sensitive(app, window_title, summary)
    if shield:
        return {"recorded": False, "reason": "privacy_shield_active", "matched": shield}

    clean_kind = re.sub(r"[^a-z0-9_]+", "_", (kind or "event").lower()).strip("_")[:40] or "event"
    clean_app = (app or "")[:80]
    clean_win = (window_title or "")[:180]
    clean_sum = (summary or "").strip()[:320]
    if not clean_sum:
        return {"recorded": False, "reason": "empty_summary"}
    clean_detail = json.dumps(detail or {}, ensure_ascii=False, sort_keys=True)[:1200]
    ts = float(now_ts) if now_ts is not None else time.time()
    ts_iso = dt.datetime.fromtimestamp(ts, tz=dt.timezone.utc).isoformat().replace("+00:00", "Z")
    digest = hashlib.sha256(f"{clean_kind}|{clean_app}|{clean_win}|{clean_sum}|{ts_iso}".encode("utf-8")).hexdigest()[:16]

    conn = _connect(db_path)
    try:
        if dedup_window_s > 0:
            prev = conn.execute(
                "SELECT id, ts, kind, window_title, summary FROM events ORDER BY id DESC LIMIT 1"
            ).fetchone()
            if prev and prev[2] == clean_kind and prev[3] == clean_win and prev[4] == clean_sum and (ts - prev[1]) <= dedup_window_s:
                return {"recorded": False, "reason": "deduplicated", "event_id": prev[0]}
        else:
            prev = conn.execute("SELECT id FROM events ORDER BY id DESC LIMIT 1").fetchone()

        cur = conn.execute(
            "INSERT INTO events(ts, ts_iso, kind, app, window_title, summary, detail_json, source, sha256) VALUES (?,?,?,?,?,?,?,?,?)",
            (ts, ts_iso, clean_kind, clean_app, clean_win, clean_sum, clean_detail, (source or "atomic")[:32], digest),
        )
        eid = int(cur.lastrowid)
        conn.execute(
            "INSERT INTO events_fts(event_id, app, window_title, summary, detail_text) VALUES (?,?,?,?,?)",
            (eid, clean_app, clean_win, clean_sum, clean_detail),
        )
        if prev:
            conn.execute("INSERT OR IGNORE INTO edges(src_id, dst_id, rel) VALUES (?,?,?)", (int(prev[0]), eid, "next"))
        if link_to_id is not None:
            conn.execute("INSERT OR IGNORE INTO edges(src_id, dst_id, rel) VALUES (?,?,?)", (int(link_to_id), eid, (rel or "triggered_by")[:24]))
        conn.commit()
        return {"recorded": True, "event_id": eid, "sha256": digest, "ts_iso": ts_iso}
    finally:
        conn.close()


def recall(
    query: str = "",
    *,
    kind: str = "",
    since_hours: float | None = None,
    limit: int = 15,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Searches episodic memory using FTS5 BM25 + temporal filter and includes linked neighbor counts."""
    t0 = time.perf_counter()
    p = db_path or default_db_path()
    if not p.is_file():
        return {"schema": SCHEMA, "available": True, "ms": 0.0, "events": []}
    cap = max(1, min(50, int(limit or 15)))
    cutoff = (time.time() - float(since_hours) * 3600.0) if since_hours is not None else None
    conn = _connect(p)
    try:
        toks = _fts_tokens(query)
        rows = []
        if toks:
            q_or = " OR ".join(f'"{t}"' for t in toks)
            sql = (
                "SELECT e.id, e.ts_iso, e.kind, e.app, e.window_title, e.summary, e.detail_json, e.source, e.sha256 "
                "FROM events_fts f JOIN events e ON e.id = f.event_id WHERE events_fts MATCH ?"
            )
            params: list[Any] = [q_or]
            if kind:
                sql += " AND e.kind = ?"
                params.append(kind.strip().lower())
            if cutoff is not None:
                sql += " AND e.ts >= ?"
                params.append(cutoff)
            sql += " ORDER BY bm25(events_fts) ASC, e.ts DESC LIMIT ?"
            params.append(cap)
            try:
                rows = conn.execute(sql, params).fetchall()
            except sqlite3.Error:
                rows = []
        else:
            sql = "SELECT id, ts_iso, kind, app, window_title, summary, detail_json, source, sha256 FROM events WHERE 1=1"
            params = []
            if kind:
                sql += " AND kind = ?"
                params.append(kind.strip().lower())
            if cutoff is not None:
                sql += " AND ts >= ?"
                params.append(cutoff)
            sql += " ORDER BY ts DESC LIMIT ?"
            params.append(cap)
            rows = conn.execute(sql, params).fetchall()

        events = []
        for eid, ts_iso, ekind, app, win, summary, detail_json, src, sha in rows:
            deg = int(conn.execute("SELECT COUNT(*) FROM edges WHERE src_id=? OR dst_id=?", (eid, eid)).fetchone()[0])
            events.append({
                "id": eid,
                "ts_iso": ts_iso,
                "kind": ekind,
                "app": app,
                "window_title": win,
                "summary": summary,
                "source": src,
                "sha256": sha,
                "links": deg,
            })
        ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return {"schema": SCHEMA, "available": True, "ms": ms, "query": query, "events": events}
    finally:
        conn.close()


def stats(db_path: Path | None = None) -> dict[str, Any]:
    p = db_path or default_db_path()
    if not p.is_file():
        return {"schema": SCHEMA, "present": False, "events": 0, "edges": 0, "size_kb": 0.0}
    conn = _connect(p)
    try:
        ev_n = int(conn.execute("SELECT COUNT(*) FROM events").fetchone()[0])
        ed_n = int(conn.execute("SELECT COUNT(*) FROM edges").fetchone()[0])
        row = conn.execute("SELECT MIN(ts_iso), MAX(ts_iso) FROM events").fetchone()
        sz = round(p.stat().st_size / 1024.0, 1)
        return {
            "schema": SCHEMA,
            "present": True,
            "events": ev_n,
            "edges": ed_n,
            "size_kb": sz,
            "oldest": row[0] if row else None,
            "newest": row[1] if row else None,
        }
    finally:
        conn.close()


def prune(max_days: int = 30, db_path: Path | None = None) -> int:
    p = db_path or default_db_path()
    if not p.is_file():
        return 0
    cutoff = time.time() - max(1, int(max_days)) * 86400.0
    conn = _connect(p)
    try:
        old_ids = [r[0] for r in conn.execute("SELECT id FROM events WHERE ts < ?", (cutoff,)).fetchall()]
        if not old_ids:
            return 0
        ph = ",".join("?" for _ in old_ids)
        conn.execute(f"DELETE FROM events_fts WHERE event_id IN ({ph})", old_ids)
        conn.execute(f"DELETE FROM edges WHERE src_id IN ({ph}) OR dst_id IN ({ph})", old_ids + old_ids)
        conn.execute(f"DELETE FROM events WHERE id IN ({ph})", old_ids)
        conn.commit()
        return len(old_ids)
    finally:
        conn.close()


class EpisodicWatcher:
    """Lightweight daemon logging active window title transitions (zero video, Privacy-Shielded)."""

    def __init__(
        self,
        *,
        interval_s: float = 4.0,
        title_provider=None,
        db_path: Path | None = None,
    ):
        import threading
        self.interval_s = max(0.5, float(interval_s))
        self._title_provider = title_provider
        self._db_path = db_path
        self._stop_evt = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_title = ""
        self.recorded_count = 0
        self.shield_skipped = 0

    @staticmethod
    def _default_title() -> str:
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

    def poll_once(self) -> dict[str, Any]:
        fn = self._title_provider or self._default_title
        title = str(fn() or "").strip()
        if not title or title == self._last_title:
            return {"recorded": False, "reason": "unchanged"}
        self._last_title = title
        res = record_event(
            "window_changed",
            title[:200],
            app="desktop",
            window_title=title[:180],
            source="watcher",
            db_path=self._db_path,
        )
        if res.get("recorded"):
            self.recorded_count += 1
        elif res.get("reason") == "privacy_shield_active":
            self.shield_skipped += 1
        return res

    def start(self) -> None:
        import threading
        if self._thread and self._thread.is_alive():
            return
        self._stop_evt.clear()

        def _loop():
            while not self._stop_evt.is_set():
                try:
                    self.poll_once()
                except Exception:
                    pass
                self._stop_evt.wait(self.interval_s)

        self._thread = threading.Thread(target=_loop, name="atomic-episodic-watcher", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_evt.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)
