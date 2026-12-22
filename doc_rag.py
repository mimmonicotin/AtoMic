"""
doc_rag.py — Lightweight Local RAG for AtoMic (SQLite FTS5 BM25 + optional PyMuPDF).
Zero external vector DB, zero GPU, zero personal paths.
Indexes PDF, DOCX, TXT, MD, and CSV files incrementally into %LOCALAPPDATA%/AtoMic/doc_index.db
with content deduplication by (filename, file_size) and space-insensitive formula matching for OCR PDFs.
"""
import os
import re
import sqlite3
import tempfile
import time
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

_INDEX_EXTS = {".pdf", ".docx", ".txt", ".md", ".csv", ".xml", ".json"}
_SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "libs", "dist", "build", ".cache"}
_MAX_PAGES_PER_PDF = 120
_MAX_CHARS_PER_PAGE = 4500


def _default_db_path() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / "AtoMic"
    base.mkdir(parents=True, exist_ok=True)
    return base / "doc_index.db"


def _connect(db_path: Path | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path or _default_db_path()), timeout=10.0)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS docs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            path TEXT UNIQUE,
            name_low TEXT,
            size INTEGER,
            mtime REAL,
            total_pages INTEGER,
            indexed_at REAL
        )
        """
    )
    conn.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_docs_sig ON docs(name_low, size)
        """
    )
    conn.execute(
        """
        CREATE VIRTUAL TABLE IF NOT EXISTS pages_fts USING fts5(
            doc_id UNINDEXED,
            page_num UNINDEXED,
            path UNINDEXED,
            content,
            content_norm,
            tokenize='unicode61'
        )
        """
    )
    return conn


def _norm_compact(text: str) -> str:
    return re.sub(r"[\s_\-]+", "", (text or "").lower())


def _extract_pdf_pages(p: Path) -> tuple[int, list[str]]:
    """Extracts PDF page texts using PyMuPDF (fast C engine) when available, else pypdf."""
    try:
        import fitz  # PyMuPDF (optional, 20-40x faster on large PDFs)
        doc = fitz.open(str(p))
        total = len(doc)
        pages = []
        for i in range(min(total, _MAX_PAGES_PER_PDF)):
            try:
                pages.append((doc[i].get_text("text") or "").strip()[:_MAX_CHARS_PER_PAGE])
            except Exception:
                pages.append("")
        doc.close()
        return total, pages
    except ImportError:
        pass
    except Exception:
        pass

    from pypdf import PdfReader
    reader = PdfReader(str(p))
    total = len(reader.pages)
    pages = []
    for page in reader.pages[:_MAX_PAGES_PER_PDF]:
        try:
            pages.append((page.extract_text() or "").strip()[:_MAX_CHARS_PER_PAGE])
        except Exception:
            pages.append("")
    return total, pages


def _extract_pages(p: Path) -> tuple[int, list[str]]:
    ext = p.suffix.lower()
    if ext == ".pdf":
        return _extract_pdf_pages(p)
    if ext == ".docx":
        with zipfile.ZipFile(p, "r") as z:
            xml_bytes = z.read("word/document.xml")
        root = ET.fromstring(xml_bytes)
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        paras = ["".join(t.text or "" for t in para.findall(".//w:t", ns)).strip() for para in root.findall(".//w:p", ns)]
        txt = "\n".join(x for x in paras if x)
        chunks = [txt[i:i + _MAX_CHARS_PER_PAGE] for i in range(0, len(txt), _MAX_CHARS_PER_PAGE)] or [""]
        return len(chunks), chunks[:_MAX_PAGES_PER_PDF]
    # Plain text (.txt, .md, .csv)
    txt = p.read_text(encoding="utf-8", errors="ignore")
    chunks = [txt[i:i + _MAX_CHARS_PER_PAGE] for i in range(0, len(txt), _MAX_CHARS_PER_PAGE)] or [""]
    return len(chunks), chunks[:_MAX_PAGES_PER_PDF]


def _resolve_folder(folder: str) -> list[Path]:
    home = Path.home()
    std_roots = [home / "Downloads", home / "Desktop", home / "Documents"]
    raw = (folder or "").strip()
    if raw.lower() == "viva":
        viva_roots = [
            home / "Desktop" / "VIVA OS" / "studio" / "second-brain-viva-20261109" / "vault",
            home / "Desktop" / "VIVA OS" / "inbox" / "Telefono",
        ]
        found = [p for p in viva_roots if p.is_dir()]
        return found if found else [r for r in std_roots if r.exists()]
    if not raw or raw.lower() in ("tutte", "all", "*"):
        return [r for r in std_roots if r.exists()]
    p = Path(raw)
    if p.exists() and p.is_dir():
        return [p]
    norm_q = _norm_compact(raw)
    matched = []
    for root in std_roots:
        if not root.exists():
            continue
        for sub in root.iterdir():
            if sub.is_dir() and norm_q and norm_q in _norm_compact(sub.name):
                matched.append(sub)
    return matched if matched else [r for r in std_roots if r.exists()]


def index_folder(folder: str = "", max_files: int = 500, db_path: Path | None = None, ignore_sentinella: bool = False) -> dict:
    """Incrementally indexes supported documents in `folder`. Reuses pages when (name, size) matches.
    If VIVA Sentinella PC is running and reports 'rosso', heavy indexing is politely deferred.
    """
    if not ignore_sentinella:
        try:
            import viva_client
            allowed, level = viva_client.is_heavy_work_allowed()
            if not allowed:
                return {"indexed": 0, "reused": 0, "skipped": 0, "deferred": True, "reason": f"sentinella_{level}", "ms": 0.0}
        except Exception:
            pass
    roots = _resolve_folder(folder)
    conn = _connect(db_path)
    indexed = 0
    reused = 0
    skipped = 0
    t0 = time.perf_counter()
    try:
        candidates: list[Path] = []
        for root in roots:
            base_depth = len(root.parts)
            for dirpath, dirnames, filenames in os.walk(root):
                cur = Path(dirpath)
                if len(cur.parts) - base_depth >= 5:
                    dirnames[:] = []
                else:
                    dirnames[:] = [d for d in dirnames if d.lower() not in _SKIP_DIRS and not d.startswith(".")]
                for fn in filenames:
                    fp = cur / fn
                    if fp.suffix.lower() in _INDEX_EXTS:
                        candidates.append(fp)
                        if len(candidates) >= max_files:
                            break
                if len(candidates) >= max_files:
                    break

        for fp in candidates:
            try:
                st = fp.stat()
            except Exception:
                continue
            path_s = str(fp.resolve())
            name_low = fp.name.lower()
            row = conn.execute("SELECT id, size, mtime FROM docs WHERE path=?", (path_s,)).fetchone()
            if row and row[1] == st.st_size and abs(row[2] - st.st_mtime) < 1.0:
                skipped += 1
                continue

            # Deduplicate identical copies by (filename, size)
            dup = conn.execute(
                "SELECT id, total_pages FROM docs WHERE name_low=? AND size=? AND path<>? LIMIT 1",
                (name_low, st.st_size, path_s),
            ).fetchone()
            if dup:
                if row:
                    conn.execute("DELETE FROM pages_fts WHERE doc_id=?", (row[0],))
                    conn.execute("UPDATE docs SET mtime=?, total_pages=?, indexed_at=? WHERE id=?", (st.st_mtime, dup[1], time.time(), row[0]))
                    doc_id = row[0]
                else:
                    cur = conn.execute(
                        "INSERT INTO docs(path, name_low, size, mtime, total_pages, indexed_at) VALUES (?,?,?,?,?,?)",
                        (path_s, name_low, st.st_size, st.st_mtime, dup[1], time.time()),
                    )
                    doc_id = cur.lastrowid
                conn.execute(
                    "INSERT INTO pages_fts(doc_id, page_num, path, content, content_norm) "
                    "SELECT ?, page_num, ?, content, content_norm FROM pages_fts WHERE doc_id=?",
                    (doc_id, path_s, dup[0]),
                )
                reused += 1
                continue

            try:
                total_pages, pages = _extract_pages(fp)
            except Exception:
                continue
            if row:
                conn.execute("DELETE FROM pages_fts WHERE doc_id=?", (row[0],))
                conn.execute("UPDATE docs SET size=?, mtime=?, total_pages=?, indexed_at=? WHERE id=?", (st.st_size, st.st_mtime, total_pages, time.time(), row[0]))
                doc_id = row[0]
            else:
                cur = conn.execute(
                    "INSERT INTO docs(path, name_low, size, mtime, total_pages, indexed_at) VALUES (?,?,?,?,?,?)",
                    (path_s, name_low, st.st_size, st.st_mtime, total_pages, time.time()),
                )
                doc_id = cur.lastrowid
            batch = [(doc_id, i + 1, path_s, txt, _norm_compact(txt)) for i, txt in enumerate(pages) if txt]
            if batch:
                conn.executemany("INSERT INTO pages_fts(doc_id, page_num, path, content, content_norm) VALUES (?,?,?,?,?)", batch)
            indexed += 1
        conn.commit()
    finally:
        conn.close()
    return {
        "indexed": indexed,
        "reused": reused,
        "skipped": skipped,
        "ms": round((time.perf_counter() - t0) * 1000, 1),
    }


def index_single_file(file_path: Path | str, db_path: Path | None = None, ignore_sentinella: bool = False) -> dict:
    """Fast incremental index of a single file (used right after Spatial Drop + native OCR)."""
    p = Path(file_path)
    if not p.is_file() or p.suffix.lower() not in _INDEX_EXTS:
        return {"indexed": 0, "reason": "unsupported_or_missing"}
    if not ignore_sentinella:
        try:
            import viva_client
            allowed, level = viva_client.is_heavy_work_allowed()
            if not allowed:
                return {"indexed": 0, "deferred": True, "reason": f"sentinella_{level}"}
        except Exception:
            pass
    t0 = time.perf_counter()
    st = p.stat()
    path_s = str(p.resolve())
    name_low = p.name.lower()
    total_pages, pages = _extract_pages(p)
    conn = _connect(db_path)
    try:
        row = conn.execute("SELECT id FROM docs WHERE path=?", (path_s,)).fetchone()
        if row:
            doc_id = row[0]
            conn.execute("DELETE FROM pages_fts WHERE doc_id=?", (doc_id,))
            conn.execute(
                "UPDATE docs SET size=?, mtime=?, total_pages=?, indexed_at=? WHERE id=?",
                (st.st_size, st.st_mtime, total_pages, time.time(), doc_id),
            )
        else:
            cur = conn.execute(
                "INSERT INTO docs(path, name_low, size, mtime, total_pages, indexed_at) VALUES (?,?,?,?,?,?)",
                (path_s, name_low, st.st_size, st.st_mtime, total_pages, time.time()),
            )
            doc_id = cur.lastrowid
        batch = [(doc_id, i + 1, path_s, txt, _norm_compact(txt)) for i, txt in enumerate(pages) if txt]
        if batch:
            conn.executemany(
                "INSERT INTO pages_fts(doc_id, page_num, path, content, content_norm) VALUES (?,?,?,?,?)",
                batch,
            )
        conn.commit()
    finally:
        conn.close()
    return {"indexed": 1, "path": path_s, "pages": len(pages), "ms": round((time.perf_counter() - t0) * 1000, 1)}


def _fts_tokens(query: str) -> list[str]:
    raw = re.findall(r"[A-Za-zÀ-ÿ0-9]+", (query or "").lower())
    stop = {"il", "la", "lo", "le", "gli", "di", "da", "in", "su", "per", "con", "the", "and", "for", "that", "del", "della", "che"}
    toks = [t for t in raw if len(t) >= 2 and t not in stop]
    return list(dict.fromkeys(toks))[:10]


def search_documents(query: str, folder: str = "", top_k: int = 5, auto_index: bool = True, db_path: Path | None = None) -> str:
    """Searches indexed local documents using SQLite FTS5 BM25 + OCR-tolerant formula fallback."""
    q = (query or "").strip()
    if not q:
        return "Provide a search query."
    t0 = time.perf_counter()
    if auto_index and folder:
        index_folder(folder=folder, db_path=db_path)

    conn = _connect(db_path)
    try:
        cnt = conn.execute("SELECT COUNT(*) FROM pages_fts").fetchone()[0]
        if cnt == 0:
            conn.close()
            index_folder(folder=folder or "tutte", max_files=50, db_path=db_path)
            conn = _connect(db_path)

        toks = _fts_tokens(q)
        rows = []
        pool_limit = max(24, min(120, int(top_k or 5) * 10))
        folder_sql = ""
        folder_params: list = []
        if folder:
            f_like = f"%{folder.strip().lower()}%"
            folder_sql = " AND lower(p.path) LIKE ?"
            folder_params = [f_like]
        if toks:
            seen_keys: set[tuple[str, int]] = set()
            queries = []
            if len(toks) >= 2:
                queries.append(" AND ".join(f'"{t}"' for t in toks))
            queries.append(" OR ".join(f'"{t}"' for t in toks))
            for fq in queries:
                try:
                    found_rows = conn.execute(
                        f"""
                        SELECT p.path, p.page_num, d.total_pages, p.content, p.content_norm, bm25(pages_fts) AS rank
                        FROM pages_fts p
                        JOIN docs d ON d.id = p.doc_id
                        WHERE pages_fts MATCH ?{folder_sql}
                        ORDER BY rank ASC
                        LIMIT ?
                        """,
                        (fq, *folder_params, pool_limit),
                    ).fetchall()
                    for r in found_rows:
                        key = (r[0], r[1])
                        if key not in seen_keys:
                            seen_keys.add(key)
                            rows.append(r)
                except Exception:
                    continue
                if len(rows) >= pool_limit:
                    break

        q_compact = _norm_compact(q)
        # Re-rank with exact/formula boost using precomputed `content_norm`
        scored = []
        for path_s, pg, tot, content, c_norm, bm_rank in rows:
            c_low = content.lower()
            c_norm_s = c_norm or ""
            tok_hits = sum(1 for t in toks if t in c_low)
            boost = tok_hits * 2.5
            if q_compact and len(q_compact) >= 3 and q_compact in c_norm_s:
                boost += 8.0
            score = boost - float(bm_rank or 0.0)
            scored.append((score, path_s, pg, tot, content))

        if not scored and q_compact:
            # Fallback scan on content_norm for space-stripped OCR matches
            like = f"%{q_compact[:24]}%"
            fb = conn.execute(
                """
                SELECT p.path, p.page_num, d.total_pages, p.content
                FROM pages_fts p JOIN docs d ON d.id = p.doc_id
                WHERE p.content_norm LIKE ? LIMIT ?
                """,
                (like, max(1, min(8, int(top_k or 5)))),
            ).fetchall()
            for path_s, pg, tot, content in fb:
                scored.append((5.0, path_s, pg, tot, content))

        if folder:
            f_norm = _norm_compact(folder)
            filtered = [x for x in scored if f_norm in _norm_compact(x[1])]
            if filtered:
                scored = filtered

        scored.sort(key=lambda x: x[0], reverse=True)
        best = scored[: max(1, min(16, int(top_k or 5)))]
        ms = (time.perf_counter() - t0) * 1000
        if not best:
            return f"Nessun risultato in RAG locale per '{query}' ({ms:.0f} ms)."

        lines = [f"=== RAG LOCALE ({len(best)} risultati in {ms:.0f} ms) ==="]
        for sc, path_s, pg, tot, content in best:
            snippet = re.sub(r"\s+", " ", content).strip()[:420]
            lines.append(f"- {Path(path_s).name} [Pag {pg}/{tot}] ({path_s}) | score={sc:.1f}\n  {snippet}")
        return "\n".join(lines)
    finally:
        conn.close()
