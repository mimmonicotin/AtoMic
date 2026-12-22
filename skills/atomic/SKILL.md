# AtoMic Skill (MCP Setup)

Install and connect **AtoMic** — the lightweight Windows AI desktop copilot with a `4–6 ms` local SQLite FTS5 document RAG, DPI-aware UI Automation X-Ray, safe browser tab control (`close_tab`), and zero Electron bloat.

## Quick Setup (Windows 10/11, Python 3.10+)

1. Clone and install dependencies into a local `./libs` directory:
   ```bat
   git clone https://github.com/mimmonicotin/AtoMic.git
   cd AtoMic
   install.bat
   ```
2. Verify desktop health (no API key required):
   ```bat
   python atomic_mcp.py --doctor
   python atomic_mcp.py --bench
   ```
3. Register AtoMic MCP with your coding agent without overwriting existing servers:
   ```bat
   python atomic_mcp.py --connect opencode
   python atomic_mcp.py --connect claude-code
   python atomic_mcp.py --connect cursor
   python atomic_mcp.py --connect codex
   ```

## Exposed MCP Tools (16, Fail-Closed)

- Screen & UIA: `observe_screen`, `click_element`, `click_screen`, `scroll_screen`, `type_text`, `press_keys`, `show_numbers`, `hide_numbers`
- Windows & Browser: `open_app_or_url`, `focus_window`, `close_tab` (never force-kills browsers)
- Local RAG & Files: `search_documents` (SQLite FTS5 BM25), `read_document`, `search_files`, `web_search`, `pc_status`

Shell execution (`esegui_comando`) and process force-kill (`chiudi_app`) are intentionally excluded from unattended MCP access.
