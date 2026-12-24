# AtoMic

<p align="center">
  <img src="assets/demo_video/atomic_v2_preview_en.gif" alt="AtoMic v2.4.0 — 300 KB Windows MCP Copilot: 4.2 ms Local PDF RAG, 0-Token Self-Healing UI Skills & Zero-Code-Execution Hub" width="900" />
</p>

**300 KB Windows MCP copilot: 4.2 ms local PDF RAG, 0-token self-healing UI skills, and zero-code-execution community packages (`v2.4.0`).** · [Italiano](README.it.md) · [Contributing](CONTRIBUTING.md)

### Try It in 5 Seconds (Zero Vector DB · Zero GPU · Fail-Closed)
```bat
git clone https://github.com/mimmonicotin/AtoMic.git && cd AtoMic
python atomic_mcp.py --doctor
python atomic_mcp.py --connect claude-code   # or: cursor | codex | opencode
```
*(26 fail-closed MCP tools · `esegui_comando` and force-kill permanently denied · Works 100% standalone or with optional [VIVA Desktop & Android](https://github.com/mimmonicotin/Viva-Android).)*

### Honest Trade-offs (Anti-Marketing Notes)
- **Windows-only desktop** (companion app `VIVA` is Android Jetpack Compose; no macOS/Linux UIA yet).
- **Portable EXE is blocked by Windows 11 Smart App Control until signed** (`WinError 4551` on unsigned binaries — SignPath Foundation application pending). Use the Python source command above (zero Smart App Control block!) and verify `SHA256SUMS.txt` when using the EXE.
- **Free-tier LLM keys change rate limits** — deterministic fast-path (`0.04–0.59 ms`), FTS5 PDF RAG (`4.2 ms`), and compiled `.atomic-skill` replay (`0 tokens`) run locally forever without any key.
- **Security confession:** our own red-team suite caught an `except ValueError:` bug swallowing `SkillSecurityError` on `https://127.0.0.1/admin` before release — fixed and locked with `33/33` unit + red-team tests.

*Optional bonus:* Voice + screen vision (BYO keys), **Open-Source Continuity (`PC ↔ Android` via TLS-pinned QR)**, **Zero-Video Episodic Memory**, and **Privacy Shield** (`WDA_EXCLUDEFROMCAPTURE`).

### Why AtoMic vs Paid Subscriptions?
Keep your paid subscriptions only for frontier reasoning — let AtoMic handle **85% of your daily desktop & document work at \$0**:
- **Deterministic Fast-Path (`<1 ms`) + Compiled `.atomic-skill` replay (`0 tokens`)** run locally forever, even offline and even if a free-tier API rate-limits.
- **Free-tier AI stack (`FreeInference`, `Groq`, `Gemini free`, `NVIDIA NIM`)** covers voice, vision, and single-step self-healing (note: free-tier limits/models change over time; BYO keys work seamlessly).
- **MCP Bridge (`26` fail-closed tools)** plugs directly into **Claude Code, Cursor, Codex, and OpenCode**, cutting token waste on PDFs and adding native Windows UI Automation + Privacy Shield.

---

## Benchmarks (Measured Locally on Windows 11, No GPU)

Real measurements from this repository on a standard laptop (1920×1080 @ 125% DPI, Python 3.12, free-tier APIs):

| Workload | Result | Latency |
| :--- | :---: | :---: |
| **Fast-Path local commands** (`mostra numeri`, `chiudi la pagina ...`, direct Google Translate URL) | 0 LLM / 0 API | **`0.04 – 0.59 ms`** |
| **Local RAG search (`doc_rag.py` — SQLite FTS5 BM25 + OCR formula boost)** across 18 real PDFs (incl. 120 MB) | Top-k pages + snippets | **`4.2 – 5.9 ms`** |
| **Windows UI Automation daemon** (persistent PowerShell worker, DPI-aware) | 54 elements (Chrome/YouTube) | `~570 ms` cold / **`127 ms` warm** |
| **Single-turn tool calling** (`freeinference / qwen3.6-35b`, 39 tools) | 4/4 correct | **`0.88 – 1.18 s`** |
| **Multi-step cross-PDF task #1** (read Problem Set 1 Ex. 2 → locate matching notes in 120 MB PDF → solve) | 10→**2 steps** (with RAG) | `15.07 s` → **`3.54 s`** (**4.3× faster**) |
| **Multi-step cross-PDF task #2** (read Problem Set 2 Ex. 1 → locate matching lecture slide) | 5→**4 steps** (with RAG) | `63.54 s` → **`4.63 s`** (**13.7× faster**) |
| **Multi-step doc + live web search** (syllabus check + Wikipedia/DDG search + summary) | OK | **`4.96 s`** (3 steps) |

*Note: first-time cold indexing of a 120 MB PDF with pure-Python `pypdf` takes ~55–60s once (cached on disk in `%LOCALAPPDATA%\AtoMic\doc_index.db`, deduplicated by `(filename, size)`). Installing optional `pymupdf` accelerates cold indexing significantly.*

---

## Honest Competitor Comparison (Measured Dec 19, 2026 on Windows 11, 1920×1080 @ 125% DPI)

| Metric / Capability | **AtoMic** | DeskDive `v0.4.0` (Rust) | Opensky `v0.9.3` (Electron) | Opendive `v0.4.0` (Electron) |
| :--- | :---: | :---: | :---: | :---: |
| **License / Cost** | **MIT · \$0 (free tiers)** | MIT / Apache-2.0 · BYO | MIT · Free / BYO / local | MIT · BYO |
| **Windows package / source size** | **`0.30 MB` source** (+ `libs/`) | **`7.3 MB` ZIP / `17.8 MB` bin** | `213.2 MB` ZIP / `444.8 MB` extr. | `118.4 MB` Setup *(exp.)* |
| **Startup RAM (5s, measured)** | **`274.6 MB`** *(py + WebView2)* | CLI / daemon | `631.9 MB` *(6 Electron procs)* | Not installed *(NSIS)* |
| **1080p screen capture (`p50`)** | **`50.1 ms`** *(incl. JPEG 1280px)* | **`31.2 ms`** *(p95 `33.6 ms`)* | — | — |
| **Authenticode signing** | NotSigned | NotSigned | **`Valid`** | NotSigned |
| **Local Fast-Path (0 LLM)** | **Yes (`0.04 – 0.59 ms`)** | No (5-role routing) | Yes | Yes |
| **Local SQLite FTS5 Document RAG** | **Yes (`4.2 – 5.9 ms`, 0 GPU)** | **No** | **No** | **No** |
| **Windows UIA X-Ray + Tab Safety Guard** | **Yes (`127 ms`, `chiudi_scheda`)** | Visual | Local targeting | AT-SPI (Linux) |
| **MCP stdio Server (Codex/OpenCode/Cursor)** | **Yes (`atomic_mcp.py`, 16 tools)** | Yes (6 tools) | No | No |
| **Stealth Screen-Share (`WDA_EXCLUDEFROMCAPTURE`)** | **Yes (1-click toggle)** | Excluded from capture | Partial | Excluded |
| **DPAPI Encrypted Key Vault (AES-256)** | **Yes (`vault.dpapi`)** | Local creds | OS keyring | Electron `safeStorage` |
| **Continuous Full-Duplex Video+Audio** | Turn-by-turn HTTP / Gemini Live | Turn-by-turn / Live | Turn-by-turn / Live | Live WS |

*Measured locally with SHA-256 verified release archives (`DeskDive v0.4.0`, `Opensky v0.9.3`, `Opendive v0.4.0`). OpenAI Skydive uses proprietary `GPT-6.1 Terra` native continuous streaming and requires a paid ChatGPT plan.*

---

## Use with OpenCode, Claude Code, Codex & Cursor (MCP)

AtoMic ships a pure-Python **MCP stdio server** ([atomic_mcp.py](atomic_mcp.py), zero extra dependencies, fail-closed: excludes shell execution and force-kill app tools).

One-command auto-registration (or print config manually):
```bat
python atomic_mcp.py --connect opencode
python atomic_mcp.py --connect claude-code
python atomic_mcp.py --connect cursor
python atomic_mcp.py --connect codex
python atomic_mcp.py --doctor
python atomic_mcp.py --bench --share-card
```

### Works with VIVA Desktop & Android (Optional)

AtoMic never depends on VIVA, and VIVA never depends on AtoMic. When both are installed on the same PC:
- **Unified 4–6 ms RAG:** VIVA Desktop (`GET /api/atomic/search`) and `pc_router.py` (`GET /atomic/search`) read AtoMic's SQLite FTS5 index in read-only mode (`?mode=ro`) for instant textbook/PDF search from desktop or phone.
- **Fail-closed Remote PC Bridge:** `pc_router.py` exposes `POST /atomic/read` (read-only allowlist only) and `POST /atomic/action` (GUI actions only after owner approval via `/azioni/richieste` → `/azioni/esito`). Shell execution and app force-kill are permanently denied.
- **Sentinella-aware Indexing:** `doc_rag.py` reads `.tools/sentinella/stato.json` and automatically defers heavy indexing when the PC reports `rosso`.
- **Fast-Path Status:** Say `"stato viva"` or `"approvazioni viva"` to check phone online status, relay messages, and pending approvals at 0 ms / 0 LLM.

See [CONTRIBUTING.md](CONTRIBUTING.md) and the companion repo [Viva-Android](https://github.com/mimmonicotin/Viva-Android).

See also [skills/atomic/SKILL.md](skills/atomic/SKILL.md) for agent self-setup.

**OpenCode (`opencode.json`)**:
```json
{
  "mcp": {
    "atomic": {
      "type": "local",
      "command": ["python", "C:/path/to/AtoMic/atomic_mcp.py"],
      "enabled": true
    }
  }
}
```

**Claude Code / Codex / Cursor**:
```json
{
  "mcpServers": {
    "atomic": {
      "command": "python",
      "args": ["C:/path/to/AtoMic/atomic_mcp.py"]
    }
  }
}
```

Exposed tools (26, fail-closed): `observe_screen` (**Privacy Shield**), `click_element`, `click_screen`, `scroll_screen`, `type_text`, `press_keys`, `open_app_or_url`, `focus_window`, `close_tab`, `search_documents` (**SQLite FTS5 RAG**), `read_document`, `search_files`, `web_search`, `show_numbers`, `hide_numbers`, `pc_status`, `list_skills`, `replay_skill` (**`.atomic-skill` 0-token replay**), `recall_memory`, `memory_stats` (**zero-video episodic graph**), `get_handoff`, `push_handoff` (**PC ↔ Android Continuity**), plus `route_tools` (**`-78.9%` schema tokens**), `read_clipboard` (**Privacy Shield**), `save_draft_md`, and `undo_last_write`.

### Zero-Tolerance Community Skills Hub (`atomic-skills-hub`)

Community `.atomic-skill` files are **100% declarative JSON** (zero Python, zero shell, zero executables). Every export, import, and PR is fail-closed by [`skill_security.py`](skill_security.py) (10 rules):
1. Strict schema & allowed keys only (`<= 16 KB`, `1–15` steps).
2. Declarative allowlist only (shell exec and blind app kill permanently denied).
3. HTTPS URL jail (no `http://`, `file://`, `javascript:`, private/raw IPs incl. IPv6, shorteners, URL credentials, or executables).
4. Hotkey & typing guard (blocks `win+r`, `alt+f4`, `ctrl+shift+esc`, shell metacharacters).
5. Privacy & secret guard (blocks `C:\Users\<name>`, emails, API keys, hex tokens, banking/password-manager titles).
6. Canonical SHA-256 verification (rejects tampering).
7. Risk honesty lock (rejects claiming `safe` when any step is `confirm`).
8. Dangerous click-label blocker (pay/delete account/uninstall/Defender/admin grants).
9. Control-char & Unicode Trojan Source (bidi/zero-width) blocker.
10. Sanitized exports + untrusted-by-default imports (`trusted: false` until owner reviews).

**Author & Supply-Chain Layer ([`author_security.py`](author_security.py)):**
- Immutable ownership binding via numeric `github_user_id` (`authors.json`), preventing username-rename/takeover hijacks.
- Anti-typosquatting & Unicode homoglyph/confusable blocking (Cyrillic/Greek/leet lookalikes + edit distance).
- Account-age policy (`< 7d` hard block, `< 30d` quarantine `T0`) & trust tiers (`T0 Unverified` → `T1 Community` → `T2 Verified Creator` → `T3 Official Core`).
- Instant kill switch (`revoked.json` disables revoked SHA-256 hashes & authors at import and replay time).
- Semantic diff & capability pinning (shows exact tools/domains & risk escalations on every update, resets `trusted: false`).
- Untrusted-data framing (`<untrusted_community_data>`) before community metadata reaches MCP/LLM callers.

---

## Key Features

- **STT Precision à la Claude/Codex**: Whisper (`temperature 0`, enriched vocabulary prompt) + **conservative LLM correction pass** (only obvious errors — homophones, names, tech terms — with fail-open guards: empty/suspicious/failed ⇒ raw text kept) + **fuzzy matching** over 151 apps/sites, so residual transcription errors ("apri youtub", "apri statase") still resolve silently. Disable with `ATOMIC_STT_REFINE=0`.
- **Micro-Pearl UI (`pearl_orb.py`) + Dark Glass Island (`ui_island.html`)**: 44×44px borderless Win32 per-pixel-alpha pearl (emerald=listen, amber=busy/speak, blue=Audio PC, violet=dictate, red=muted) + expandable dark glass card with **color-coded tool/RAG execution timeline**.
- **Smooth AI Cursor (`ai_cursor.py`)**: 64-bit-safe Win32 `UpdateLayeredWindow` gliding cursor (pre-drawn before show — zero black boxes, click-through, `WS_EX_NOACTIVATE`, never dismisses dropdown menus).
- **Multi-Step Agent Loop (`engine_nvidia_omni.py`)**: 10-step ceiling, **persistent `requests.Session()` keep-alive**, sliding-window screenshot replacement (keeps only the latest frame), automatic compact UIA snapshot after every GUI action, anti-loop guard, and physical mouse takeover (>50 px).
- **Browser Tab Safety Guard (`chiudi_scheda` + `chiudi_app`)**: Closing a specific tab never kills Chrome/Edge/Firefox — even if the LLM mistakenly calls `chiudi_app("<tab title>")`, it automatically redirects to `chiudi_scheda`.
- **Lightweight Local RAG (`doc_rag.py`)**: Zero vector DB, zero GPU, zero extra services. Built-in SQLite FTS5 BM25 + OCR-tolerant space-insensitive formula matching + `(filename, size)` deduplication.
- **39 Native Windows Tools** (`win_tools.py`): UIA X-Ray, Show Numbers hints, local RAG, PDF/DOCX/XLSX reader with page jump & keyword search, fuzzy file search, side-by-side PDF tiling, live web search (DDG IA + Wikipedia), WASAPI Audio PC loopback, Snip-to-Ask HD, Smart Dictation, macros, notes, PC diagnostics, and drop-in `./plugins/*.py`.
- **Windows DPAPI Key Vault (`secure_vault.py`)**: Stores `FREEINFERENCE_API_KEY`, `GROQ_API_KEY`, `GEMINI_API_KEY`, and `NVIDIA_API_KEY` encrypted per Windows user (`vault.dpapi`, gitignored) — vault always takes precedence over stale OS env vars.
- **Stealth Screen-Share (`WDA_EXCLUDEFROMCAPTURE`)**: Invisible in Zoom/Teams/Meet/OBS/screenshots (1-click toggle).

---

## Global Hotkeys

- `Ctrl + Shift + Space` — Show / hide AtoMic from any app
- `Ctrl + Shift + M` — Toggle microphone (`Mic ON` / `Mic OFF`)
- `Ctrl + Shift + S` — Snip-to-Ask HD region capture
- `Ctrl + Shift + D` — Smart Dictation anywhere (cleans speech & pastes at cursor)
- `Esc` × 2 — Instant emergency stop

---

## Quick Start — Zero-Key Friendly (Windows 10/11, Python 3.10+)

```bat
git clone https://github.com/mimmonicotin/AtoMic.git
cd AtoMic
install.bat
python atomic_mcp.py --doctor
```

No API key is required to use local Fast-Path commands, UI Automation hints, local SQLite FTS5 RAG (`doc_rag.py`), or the MCP server (`atomic_mcp.py`).

When you want voice + vision + reasoning, add a free-tier key (encrypted locally with Windows DPAPI):
```bat
python save_freeinference_key.py
Launch_AtoMic.cmd
```

To build a portable standalone executable (CI builds on GitHub Actions also attach `SHA256SUMS.txt` and `SHA512SUMS.txt`):
```bat
build_exe.bat
```

---

## Architecture

```text
AtoMic/
├── atomic.py                 # WebView2 dark glass card, Win32 hotkeys, DPAPI config, mutex
├── ui_island.html            # Dark glass UI with color-coded tool/RAG timeline
├── pearl_orb.py              # Native Win32 32-bit per-pixel-alpha Micro-Pearl
├── ai_cursor.py              # 64-bit-safe Win32 gliding AI cursor (zero black boxes)
├── visual_overlay.py         # Click-through annotations, hints & Snip-to-Ask HD
├── atomic_mcp.py             # Zero-dependency MCP stdio server (26 fail-closed tools, Privacy Shield)
├── atomic_skills.py          # Self-Healing Deterministic .atomic-skill engine (0-token replay + 1-step heal)
├── skill_security.py         # 10-rule Zero-Tolerance declarative skill payload validator
├── author_security.py        # Author binding (github_user_id), T0-T3 tiers, kill switch & semantic diff
├── live_translator.py        # Interruptible live IT<->EN translator (LLM / MyMemory / URL fallback)
├── tool_router.py            # 4-toolbox dynamic router (-78.9% MCP/tool schema tokens)
├── win_ocr.py                # Offline Windows.Media.Ocr wrapper
├── super_tools.py            # Privacy-shielded clipboard, non-destructive drafts/CSV & 1-tap Undo
├── episodic_memory.py        # Zero-video SQLite WAL + FTS5 episodic event graph (Privacy-Shielded)
├── continuity.py             # PC <-> Android Continuity state handoff + Spatial Drop
├── viva_client.py            # Optional VIVA router / Sentinella PC bridge (100% standalone when absent)
├── pyproject.toml            # Standard packaging for pip / uvx atomic-mcp
├── local_router.py           # < 1 ms deterministic Fast-Path (0 LLM, 151 apps/sites + fuzzy)
├── postproc.py               # Hex-style local pipeline: vocabulary + per-app rules (Smart Dictation)
├── transcribe.py             # Conservative STT correction (Claude/Codex-style, fail-open guards)
├── doc_rag.py                # Lightweight SQLite FTS5 BM25 local RAG (PDF/DOCX/TXT/MD/CSV)
├── win_tools.py              # 39 native Windows tools + persistent DPI-aware UIA daemon
├── engine_nvidia_omni.py     # FreeInference/Groq/NVIDIA multi-step voice+vision+tools engine
├── engine_nvidia.py          # Shared prompts, 39 tool schemas & System 2 HD analysis
├── engine_gemini_live.py     # Gemini Live WebSocket engine + WASAPI Audio PC loopback
├── engine_gemini_omni.py     # Gemini Omni turn-by-turn engine
├── secure_vault.py           # Native Windows DPAPI encrypted secret vault
├── save_freeinference_key.py # Interactive DPAPI key setup helper
├── plugin_loader.py          # Auto-discovery loader for ./plugins/*.py
└── plugins/example_timer.py  # Sample 25-line community plugin
```

---

## Security

See [SECURITY.md](SECURITY.md). All secrets stay encrypted in `vault.dpapi` (excluded from Git). Sensitive actions (`esegui_comando` always; `chiudi_app`, `scrivi_testo`, `premi_tasti` in Safe Mode) require explicit user confirmation.

### Code signing policy
Free code signing provided by [SignPath.io](https://signpath.io/), certificate by [SignPath Foundation](https://signpath.org/).
- **Committers / Reviewers / Approvers:** `@mimmonicotin` (project maintainer).
- **Build origin:** Reproducible releases built solely on public GitHub Actions (`.github/workflows/build.yml`) from tagged commits on `main`.
- **Privacy:** This program will not transfer any information to other networked systems unless specifically requested by the user or the person installing or operating it (e.g., user-configured LLM API keys, user-initiated translation, or optional local LAN pairing).

## License

MIT License — see [LICENSE](LICENSE).
