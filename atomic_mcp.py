"""
atomic_mcp.py — Lightweight MCP (Model Context Protocol) stdio server for AtoMic.
Pure Python, zero extra dependencies (line-delimited JSON-RPC 2.0 on stdin/stdout).

Lets Claude Code, Codex, Cursor, OpenCode, or any MCP host drive AtoMic's
native Windows UI Automation, screen capture, safe browser tab control,
and ultra-fast local SQLite FTS5 document RAG.

Safety: Destructive shell execution (`esegui_comando`) and force-killing apps
(`chiudi_app`) are intentionally excluded from unattended MCP exposure.

Usage:
    python atomic_mcp.py
    python atomic_mcp.py --print-config
    python atomic_mcp.py --connect <opencode|claude-code|codex|cursor>
    python atomic_mcp.py --doctor
    python atomic_mcp.py --bench
"""
import base64
import json
import sys
from pathlib import Path

_BASE = Path(__file__).resolve().parent
_LIBS = _BASE / "libs"
if _LIBS.exists() and str(_LIBS) not in sys.path:
    sys.path.insert(0, str(_LIBS))
if str(_BASE) not in sys.path:
    sys.path.insert(0, str(_BASE))

import win_tools

MCP_PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "atomic", "version": "2.5.0"}

# Privacy Shield: never send screenshots of banking, password managers, or incognito windows to remote callers.
_SENSITIVE_WINDOW_KEYWORDS = (
    "bitwarden", "1password", "keepass", "lastpass", "dashlane", "proton pass",
    "paypal", "revolut", "intesa sanpaolo", "unicredit", "fineco", "poste.it",
    "banking", "home banking", "carte di pagamento", "inprivate", "incognito",
    "navigazione in incognito", "windows security", "sicurezza di windows",
)


def is_sensitive_window(title: str) -> str | None:
    low = (title or "").lower()
    for kw in _SENSITIVE_WINDOW_KEYWORDS:
        if kw in low:
            return kw
    return None

# Safe curated MCP surface (fail-closed: no shell exec, no blind app kill)
MCP_TOOLS = [
    {
        "name": "observe_screen",
        "description": "Capture the active Windows screen (JPEG image) plus open window titles and clickable UI Automation controls.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "include_image": {"type": "boolean", "description": "Attach JPEG screenshot (default true)."},
                "ui_filter": {"type": "string", "description": "Optional substring filter for UI elements."},
            },
        },
    },
    {
        "name": "click_element",
        "description": "Locate a button, link, or tab by name via Windows UI Automation and click its exact center.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Visible label of the control."},
                "double": {"type": "boolean", "description": "Double-click (default false)."},
            },
            "required": ["name"],
        },
    },
    {
        "name": "click_screen",
        "description": "Click normalized screen coordinates (0..1000 x 0..1000).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "x_norm": {"type": "number"},
                "y_norm": {"type": "number"},
                "double": {"type": "boolean"},
                "right": {"type": "boolean"},
            },
            "required": ["x_norm", "y_norm"],
        },
    },
    {
        "name": "scroll_screen",
        "description": "Scroll up or down in the active window.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "direction": {"type": "string", "enum": ["up", "down", "su", "giu"]},
                "steps": {"type": "integer"},
            },
        },
    },
    {
        "name": "type_text",
        "description": "Type text into the currently focused field.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "enter": {"type": "boolean"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "press_keys",
        "description": "Send a keyboard shortcut (e.g. 'ctrl+r', 'ctrl+w', 'alt+left').",
        "inputSchema": {
            "type": "object",
            "properties": {"keys": {"type": "string"}},
            "required": ["keys"],
        },
    },
    {
        "name": "open_app_or_url",
        "description": "Open a local file, app, or URL (multiple PDFs/URLs separated by ';').",
        "inputSchema": {
            "type": "object",
            "properties": {"target": {"type": "string"}},
            "required": ["target"],
        },
    },
    {
        "name": "focus_window",
        "description": "Bring an already-open or minimized window to the front.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "maximize": {"type": "boolean"},
            },
            "required": ["title"],
        },
    },
    {
        "name": "close_tab",
        "description": "Close a single browser tab by title without killing the browser.",
        "inputSchema": {
            "type": "object",
            "properties": {"title": {"type": "string"}},
        },
    },
    {
        "name": "search_documents",
        "description": "Fast local SQLite FTS5 BM25 RAG search across PDF, DOCX, TXT, MD, and CSV files.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "folder": {"type": "string"},
                "top_k": {"type": "integer"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "read_document",
        "description": "Read text from a PDF, DOCX, or XLSX file (supports page jump and keyword search).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "start_page": {"type": "integer"},
                "search_text": {"type": "string"},
                "max_chars": {"type": "integer"},
            },
            "required": ["path"],
        },
    },
    {
        "name": "search_files",
        "description": "Fuzzy search files across Downloads, Desktop, and Documents.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "folder": {"type": "string"},
                "max_results": {"type": "integer"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "web_search",
        "description": "Quick live web search (DuckDuckGo Instant Answer + Wikipedia fallback).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "max_results": {"type": "integer"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "show_numbers",
        "description": "Overlay numbered hints on clickable controls in the active window.",
        "inputSchema": {
            "type": "object",
            "properties": {"filter": {"type": "string"}},
        },
    },
    {
        "name": "hide_numbers",
        "description": "Hide numbered control hints.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "pc_status",
        "description": "Report CPU, RAM, free disk, battery, and top processes.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "list_skills",
        "description": "List saved self-healing deterministic .atomic-skill workflows (0-token replay).",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "replay_skill",
        "description": "Replay a compiled .atomic-skill workflow deterministically at 0 tokens (dry_run supported; confirm steps stay fail-closed unattended).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "skill_id": {"type": "string"},
                "dry_run": {"type": "boolean"},
            },
            "required": ["skill_id"],
        },
    },
    {
        "name": "recall_memory",
        "description": "Search the lightweight local episodic event graph (zero video, Privacy-Shielded).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "kind": {"type": "string"},
                "since_hours": {"type": "number"},
                "limit": {"type": "integer"},
            },
        },
    },
    {
        "name": "memory_stats",
        "description": "Return episodic event graph statistics (event count, edges, size KB).",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_handoff",
        "description": "Pull the latest PC <-> Android Continuity state handoff snapshot.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "push_handoff",
        "description": "Save a live PC <-> Android Continuity state handoff snapshot (auto Privacy-Shielded).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "origin": {"type": "string", "enum": ["pc", "phone"]},
                "doc_name": {"type": "string"},
                "doc_page": {"type": "integer"},
                "highlight": {"type": "string"},
                "note": {"type": "string"},
                "draft_text": {"type": "string"},
                "focus_topic": {"type": "string"},
            },
        },
    },
    {
        "name": "read_clipboard",
        "description": "Read the current Windows text clipboard (automatically withheld on banking/password/incognito windows).",
        "inputSchema": {
            "type": "object",
            "properties": {"max_chars": {"type": "integer"}},
        },
    },
    {
        "name": "save_draft_md",
        "description": "Create a non-destructive Markdown draft in AtoMic drafts folder (recorded for 1-tap undo).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "content": {"type": "string"},
            },
            "required": ["title", "content"],
        },
    },
    {
        "name": "undo_last_write",
        "description": "Reversibly move the last AtoMic-created draft/CSV into .undo_trash/.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "route_tools",
        "description": "Select the optimal minimal tool subset (4 dynamic toolboxes) for a natural-language query.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "max_tools": {"type": "integer"},
            },
            "required": ["query"],
        },
    },
]


def _handle_tool(name: str, args: dict) -> list[dict]:
    if name == "observe_screen":
        wins = win_tools.quick_open_windows_summary()
        active_title = ""
        try:
            active_title = win_tools.get_active_window_title() if hasattr(win_tools, "get_active_window_title") else ""
        except Exception:
            active_title = ""
        # Check active window (or top listed title) against Privacy Shield
        shield_hit = is_sensitive_window(active_title) or (
            is_sensitive_window(wins.split("|")[0]) if wins else None
        )
        ui = win_tools.leggi_ui_app(args.get("ui_filter", ""))
        if shield_hit and args.get("include_image", True):
            return [{
                "type": "text",
                "text": (
                    f"[PRIVACY_SHIELD_ACTIVE: '{shield_hit}'] Screenshot withheld automatically to protect sensitive content.\n"
                    f"[OPEN WINDOWS]: {wins}"
                ),
            }]
        content: list[dict] = [{"type": "text", "text": f"[OPEN WINDOWS]: {wins}\n\n{ui}"}]
        if args.get("include_image", True):
            jpg, w, h = win_tools.capture_screen_jpeg(max_width=1280, quality=76)
            content.append({
                "type": "image",
                "data": base64.b64encode(jpg).decode("ascii"),
                "mimeType": "image/jpeg",
            })
        return content

    verified_actions = {"click_element", "focus_window", "close_tab", "open_app_or_url"}
    before_wins = win_tools.quick_open_windows_summary() if name in verified_actions else None

    mapping = {
        "click_element": lambda a: win_tools.clicca_elemento(a.get("name", ""), bool(a.get("double", False))),
        "click_screen": lambda a: win_tools.clicca_schermo(float(a.get("x_norm", 500)), float(a.get("y_norm", 500)), bool(a.get("double", False)), bool(a.get("right", False))),
        "scroll_screen": lambda a: win_tools.scrolla_schermo(a.get("direction", "down"), int(a.get("steps", 3))),
        "type_text": lambda a: win_tools.scrivi_testo(a.get("text", ""), bool(a.get("enter", False))),
        "press_keys": lambda a: win_tools.premi_tasti(a.get("keys", "")),
        "open_app_or_url": lambda a: win_tools.apri_app_o_url(a.get("target", "")),
        "focus_window": lambda a: win_tools.porta_in_primo_piano(a.get("title", ""), bool(a.get("maximize", False))),
        "close_tab": lambda a: win_tools.chiudi_scheda(a.get("title", "")),
        "search_documents": lambda a: win_tools.cerca_nei_documenti(a.get("query", ""), a.get("folder", ""), int(a.get("top_k", 5))),
        "read_document": lambda a: win_tools.leggi_documento(a.get("path", ""), int(a.get("max_chars", 4500)), int(a.get("start_page", 1)), a.get("search_text", "")),
        "search_files": lambda a: win_tools.cerca_file(a.get("query", ""), a.get("folder", "tutte"), int(a.get("max_results", 10))),
        "web_search": lambda a: win_tools.cerca_web(a.get("query", ""), int(a.get("max_results", 4))),
        "show_numbers": lambda a: win_tools.mostra_numeri(a.get("filter", "")),
        "hide_numbers": lambda _a: win_tools.nascondi_numeri(),
        "pc_status": lambda _a: win_tools.stato_pc(),
        "list_skills": lambda _a: _json_tool("atomic_skills", "list_skills"),
        "replay_skill": lambda a: _replay_skill_tool(a),
        "recall_memory": lambda a: _recall_memory_tool(a),
        "memory_stats": lambda _a: _json_tool("episodic_memory", "stats"),
        "get_handoff": lambda _a: _json_tool("continuity", "pull_handoff"),
        "push_handoff": lambda a: _push_handoff_tool(a),
        "read_clipboard": lambda a: _read_clipboard_tool(a),
        "save_draft_md": lambda a: _save_draft_tool(a),
        "undo_last_write": lambda _a: _json_tool("super_tools", "undo_last_write"),
        "route_tools": lambda a: _route_tools_tool(a),
    }
    fn = mapping.get(name)
    if not fn:
        raise ValueError(f"Unknown or disallowed MCP tool: {name}")
    out_text = str(fn(args or {}))
    if before_wins is not None:
        after_wins = win_tools.quick_open_windows_summary()
        changed = "YES" if after_wins != before_wins else "NO"
        out_text += f"\n[VERIFIED_STATE_CHANGE: {changed}]"
    if name in {"search_documents", "focus_window", "close_tab"}:
        _record_episodic(name, str(args.get("query") or args.get("title") or name))
    return [{"type": "text", "text": out_text}]


def _json_tool(mod_name: str, fn_name: str) -> str:
    mod = __import__(mod_name)
    out = getattr(mod, fn_name)()
    if mod_name == "atomic_skills" and fn_name == "list_skills" and isinstance(out, list):
        try:
            import author_security
            sanitized = []
            for sk in out:
                item = dict(sk)
                if item.get("source") == "hub" or item.get("trusted") is False:
                    item["name"] = author_security.wrap_untrusted_metadata(item.get("name"), 80)
                    item["description"] = author_security.wrap_untrusted_metadata(item.get("description"), 240)
                sanitized.append(item)
            out = sanitized
        except Exception:
            pass
    return json.dumps(out, ensure_ascii=False, indent=2)


def _replay_skill_tool(a: dict) -> str:
    import atomic_skills
    res = atomic_skills.replay_skill(
        str(a.get("skill_id") or ""),
        dry_run=bool(a.get("dry_run", False)),
        allow_confirm=False,  # fail-closed unattended MCP
    )
    _record_episodic("skill_run", f"Skill {res.get('skill_id')} ok={res.get('ok')} healed={len(res.get('healed_steps') or [])}")
    return json.dumps(res, ensure_ascii=False, indent=2)


def _recall_memory_tool(a: dict) -> str:
    import episodic_memory
    res = episodic_memory.recall(
        str(a.get("query") or ""),
        kind=str(a.get("kind") or ""),
        since_hours=float(a["since_hours"]) if a.get("since_hours") is not None else None,
        limit=int(a.get("limit", 15)),
    )
    return json.dumps(res, ensure_ascii=False, indent=2)


def _push_handoff_tool(a: dict) -> str:
    import continuity
    active = ""
    try:
        active = win_tools.quick_open_windows_summary().split("|")[0].strip()
    except Exception:
        active = ""
    res = continuity.push_handoff(
        origin=str(a.get("origin") or "pc"),
        active_window=active,
        doc_name=str(a.get("doc_name") or ""),
        doc_page=int(a.get("doc_page") or 0),
        highlight=str(a.get("highlight") or ""),
        note=str(a.get("note") or ""),
        draft_text=str(a.get("draft_text") or ""),
        focus_topic=str(a.get("focus_topic") or ""),
    )
    return json.dumps(res, ensure_ascii=False, indent=2)


def _read_clipboard_tool(a: dict) -> str:
    import super_tools
    return json.dumps(super_tools.read_clipboard(max_chars=int(a.get("max_chars", 4000))), ensure_ascii=False, indent=2)


def _save_draft_tool(a: dict) -> str:
    import super_tools
    res = super_tools.save_draft_md(str(a.get("title") or ""), str(a.get("content") or ""))
    _record_episodic("draft_saved", f"Bozza salvata: {res.get('name')}")
    return json.dumps(res, ensure_ascii=False, indent=2)


def _route_tools_tool(a: dict) -> str:
    import tool_router
    return json.dumps(tool_router.select_tool_names(str(a.get("query") or ""), max_tools=int(a.get("max_tools", 16))), ensure_ascii=False, indent=2)


def _record_episodic(kind: str, summary: str) -> None:
    try:
        import episodic_memory
        win = ""
        try:
            win = win_tools.quick_open_windows_summary().split("|")[0].strip()
        except Exception:
            win = ""
        episodic_memory.record_event(kind, summary, app="atomic_mcp", window_title=win, source="mcp")
    except Exception:
        pass


def _send(obj: dict):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _print_config():
    py = sys.executable
    script = str((_BASE / "atomic_mcp.py").resolve())
    cfg = {
        "opencode": {
            "mcp": {
                "atomic": {
                    "type": "local",
                    "command": [py, script],
                    "enabled": True,
                }
            }
        },
        "claude_code_cursor_codex": {
            "mcpServers": {
                "atomic": {
                    "command": py,
                    "args": [script],
                }
            }
        },
    }
    print(json.dumps(cfg, indent=2))


def serve():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception:
            continue
        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}

        # Notifications have no id
        if req_id is None:
            continue

        try:
            if method == "initialize":
                _send({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "protocolVersion": MCP_PROTOCOL_VERSION,
                        "capabilities": {"tools": {}},
                        "serverInfo": SERVER_INFO,
                    },
                })
            elif method == "ping":
                _send({"jsonrpc": "2.0", "id": req_id, "result": {}})
            elif method == "tools/list":
                _send({"jsonrpc": "2.0", "id": req_id, "result": {"tools": MCP_TOOLS}})
            elif method == "tools/call":
                name = params.get("name", "")
                args = params.get("arguments") or {}
                content = _handle_tool(name, args)
                _send({"jsonrpc": "2.0", "id": req_id, "result": {"content": content, "isError": False}})
            else:
                _send({"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}})
        except Exception as e:
            _send({"jsonrpc": "2.0", "id": req_id, "result": {"content": [{"type": "text", "text": f"Error: {e}"}], "isError": True}})


def _connect_host(host: str):
    """Safely registers AtoMic MCP inside OpenCode / Claude Code / Cursor / Codex config without wiping existing entries."""
    h = (host or "").strip().lower()
    py = sys.executable
    script = str((_BASE / "atomic_mcp.py").resolve())
    home = Path.home()

    if h == "opencode":
        cfg_path = home / ".config" / "opencode" / "opencode.json"
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        data = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}
        data.setdefault("mcp", {})["atomic"] = {
            "type": "local",
            "command": [py, script],
            "enabled": True,
        }
        cfg_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        print(f"[OK] Registered AtoMic MCP in {cfg_path}")
    elif h in ("claude-code", "claude"):
        cfg_path = home / ".claude.json"
        data = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}
        data.setdefault("mcpServers", {})["atomic"] = {"command": py, "args": [script]}
        cfg_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        print(f"[OK] Registered AtoMic MCP in {cfg_path}")
    elif h == "cursor":
        cfg_path = home / ".cursor" / "mcp.json"
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        data = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}
        data.setdefault("mcpServers", {})["atomic"] = {"command": py, "args": [script]}
        cfg_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        print(f"[OK] Registered AtoMic MCP in {cfg_path}")
    elif h == "codex":
        cfg_path = home / ".codex" / "config.toml"
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        existing = cfg_path.read_text(encoding="utf-8") if cfg_path.exists() else ""
        if "[mcp_servers.atomic]" not in existing:
            block = (
                f"\n[mcp_servers.atomic]\n"
                f'command = "{py.replace(chr(92), "/")}"\n'
                f'args = ["{script.replace(chr(92), "/")}"]\n'
            )
            cfg_path.write_text(existing + block, encoding="utf-8")
        print(f"[OK] Registered AtoMic MCP in {cfg_path}")
    else:
        print(f"Unsupported host '{host}'. Use: opencode | claude-code | codex | cursor")
        sys.exit(2)


def _run_doctor(as_json: bool = False):
    import ctypes
    import time
    import secure_vault

    u32 = ctypes.windll.user32
    sw, sh = u32.GetSystemMetrics(0), u32.GetSystemMetrics(1)
    t0 = time.perf_counter()
    jpg, cw, ch = win_tools.capture_screen_jpeg(max_width=1280, quality=76)
    cap_ms = round((time.perf_counter() - t0) * 1000, 1)

    t1 = time.perf_counter()
    title, items = win_tools._query_uia_elements("")
    uia_ms = round((time.perf_counter() - t1) * 1000, 1)

    vault_path = _BASE / "vault.dpapi"
    vault_keys = sorted(secure_vault.load_vault(vault_path).keys()) if vault_path.exists() else []

    try:
        import fitz  # noqa: F401
        pdf_engine = "PyMuPDF (fast C)"
    except Exception:
        pdf_engine = "pypdf (pure Python)"

    try:
        import viva_client
        viva_st = viva_client.viva_status(timeout=1.0)
        viva_line = (
            f"online (phone={'on' if viva_st['phone_online'] else 'off'}, "
            f"pending={viva_st['pending_actions']}, sentinella={viva_st['sentinella'].get('livello', 'unknown')})"
            if viva_st["router_online"]
            else f"standalone (sentinella={viva_st['sentinella'].get('livello', 'unknown')})"
        )
    except Exception:
        viva_line = "standalone"

    report = {
        "status": "ok",
        "version": SERVER_INFO["version"],
        "screen": f"{sw}x{sh} (captured {cw}x{ch}, {len(jpg)//1024} KB in {cap_ms} ms)",
        "uia_daemon": f"{uia_ms} ms ({len(items)} controls on '{title[:36]}')",
        "pdf_engine": pdf_engine,
        "dpapi_vault_present": vault_path.exists(),
        "dpapi_keys_configured": len(vault_keys),
        "mcp_tools": len(MCP_TOOLS),
        "total_native_tools": len(win_tools.TOOL_MAP),
        "viva_link": viva_line,
    }
    if as_json:
        print(json.dumps(report, indent=2))
    else:
        print("=== AtoMic Doctor ===")
        for k, v in report.items():
            print(f"  {k:24s}: {v}")


def _run_bench(share_card: bool = False):
    import time
    import local_router
    import doc_rag

    # 1. Screen capture p50/p95 (10 runs)
    win_tools.capture_screen_jpeg(max_width=1280, quality=76)
    cap_times = []
    size_kb = 0.0
    for _ in range(10):
        t0 = time.perf_counter()
        jpg, _, _ = win_tools.capture_screen_jpeg(max_width=1280, quality=76)
        cap_times.append((time.perf_counter() - t0) * 1000)
        size_kb = len(jpg) / 1024.0
    cap_times.sort()

    # 2. UIA warm query (3 runs)
    win_tools._query_uia_elements("")
    uia_times = []
    for _ in range(3):
        t0 = time.perf_counter()
        _, items = win_tools._query_uia_elements("")
        uia_times.append((time.perf_counter() - t0) * 1000)
    uia_times.sort()

    # 3. Fast-Path latency (0 LLM)
    orig_mn = win_tools.mostra_numeri
    win_tools.mostra_numeri = lambda _x="": "OK"
    t0 = time.perf_counter()
    local_router.try_local_command("mostra numeri")
    fast_ms = (time.perf_counter() - t0) * 1000
    win_tools.mostra_numeri = orig_mn

    # 4. Local FTS5 RAG query (without re-indexing)
    t0 = time.perf_counter()
    _ = doc_rag.search_documents("welfare", auto_index=False, top_k=3)
    rag_ms = (time.perf_counter() - t0) * 1000

    res = {
        "capture_p50_ms": round(cap_times[len(cap_times) // 2], 1),
        "capture_p95_ms": round(cap_times[-1], 1),
        "capture_jpeg_kb": round(size_kb, 1),
        "uia_warm_p50_ms": round(uia_times[len(uia_times) // 2], 1),
        "uia_controls_seen": len(items),
        "fast_path_ms": round(fast_ms, 2),
        "rag_fts5_ms": round(rag_ms, 1),
        "mcp_tools": len(MCP_TOOLS),
        "native_tools": len(win_tools.TOOL_MAP),
    }
    if share_card:
        print(
            "### AtoMic Local Benchmark\n\n"
            "| Metric | Result |\n"
            "| :--- | :---: |\n"
            f"| 1080p JPEG capture (`p50` / `p95`) | `{res['capture_p50_ms']} ms` / `{res['capture_p95_ms']} ms` ({res['capture_jpeg_kb']} KB) |\n"
            f"| Windows UIA X-Ray (warm) | `{res['uia_warm_p50_ms']} ms` ({res['uia_controls_seen']} controls) |\n"
            f"| Fast-Path (0 LLM) | `{res['fast_path_ms']} ms` |\n"
            f"| Local SQLite FTS5 RAG | `{res['rag_fts5_ms']} ms` |\n"
            f"| MCP / Native Tools | `{res['mcp_tools']}` fail-closed / `{res['native_tools']}` total |\n"
        )
    else:
        print(json.dumps(res, indent=2))


def main(argv: list[str] | None = None):
    args = sys.argv[1:] if argv is None else list(argv)
    if "--version" in args:
        print(f"atomic-mcp {SERVER_INFO['version']}")
    elif "--print-config" in args:
        _print_config()
    elif "--doctor" in args:
        _run_doctor(as_json="--json" in args)
    elif "--bench" in args:
        _run_bench(share_card="--share-card" in args)
    elif "--connect" in args:
        idx = args.index("--connect")
        target = args[idx + 1] if idx + 1 < len(args) else ""
        _connect_host(target)
    else:
        serve()


if __name__ == "__main__":
    main()
