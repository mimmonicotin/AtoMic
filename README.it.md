# AtoMic (Italiano)

<p align="center">
  <img src="assets/demo_video/atomic_v2_preview_en.gif" alt="AtoMic v2.4.0 — Co-pilota MCP Windows da 300 KB" width="900" />
</p>

[Read in English](README.md) · [Contribuire](CONTRIBUTING.md)

**Co-pilota MCP Windows da ~300 KB: RAG PDF locale in 4.2 ms, skill UI self-healing a 0 token e pacchetti community senza codice eseguibile (`v2.4.0`).**

### Provalo in 5 secondi (zero vector DB · zero GPU · fail-closed)
```bat
git clone https://github.com/mimmonicotin/AtoMic.git && cd AtoMic
python atomic_mcp.py --doctor
python atomic_mcp.py --connect claude-code   # oppure: cursor | codex | opencode
```

### Limiti dichiarati (zero marketing)
- Desktop **solo Windows** (app compagna `VIVA` su Android; niente macOS/Linux).
- **L'EXE portabile viene bloccato da Windows 11 Smart App Control finché non è firmato** (`WinError 4551`, trovato dal nostro test sandbox). Usa il comando Python da sorgente qui sopra (zero blocchi) in attesa della firma gratuita SignPath Foundation.
- I free tier API esterne cambiano limiti, ma comandi fast-path, RAG PDF (`4.2 ms`) e replay `.atomic-skill` (`0 token`) restano locali e gratuiti per sempre anche senza chiavi.

### Perché usarlo (i 3 pilastri esclusivi `v2.0.0`)
- **Self-Healing Skills (`.atomic-skill`):** compila una volta un flusso UIA, rieseguilo in `<1 s` a **0 token**, con verifica `[VERIFIED_STATE_CHANGE]` e auto-riparazione se un bottone cambia etichetta.
- **Continuity Open-Source (`PC ↔ Telefono`):** passa lo **stato vivo** (`documento`, `pagina`, `nota`, `bozza`) e manda foto/PDF dal telefono al PC con **Spatial Drop**.
- **Memoria Episodica Locale (0 video):** grafo SQLite WAL + FTS5 da pochi KB che ricorda le transizioni di stato, protetto dal **Privacy Shield**.
- **Community Skills Hub Zero-Tolerance (`atomic-skills-hub`):** skill dichiarative JSON a 0 codice eseguibile, validate da [`skill_security.py`](skill_security.py) (10 regole fail-closed) + [`author_security.py`](author_security.py) (`authors.json` legato a `github_user_id`, anti-typosquatting/omoglifi, tier `T0–T3`, kill switch `revoked.json`, diff semantico anti-rug-pull, framing `<untrusted_community_data>` contro prompt injection).
- **Subito utile anche senza chiave API (Zero-Key):** comandi locali istantanei (`local_router.py`), `Show Numbers`, **RAG locale SQLite FTS5** (`4–6 ms`), **26 tool MCP fail-closed** (`atomic_mcp.py`), `tool_router.py` (`-78.9%` token schema), `win_ocr.py`, `super_tools.py` (appunti con Privacy Shield, bozze/CSV non distruttivi, Undo).
- **Voce + Visione gratis:** supporta i free tier di FreeInference, Groq, Gemini Live e NVIDIA NIM con chiavi cifrate localmente in `vault.dpapi` (Windows DPAPI).
- **Leggero e discreto:** micro-perla Win32 44×44 px, cursore AI fluido, modalità invisibile in condivisione schermo (`WDA_EXCLUDEFROMCAPTURE`).
- **Opzionalmente collegato a [VIVA Desktop & Android](https://github.com/mimmonicotin/Viva-Android):**
  - `pc_router.py` e `viva_desk` leggono l'indice FTS5 di AtoMic in sola lettura (`GET /atomic/search`) e chiamano i tool read-only (`POST /atomic/read`).
  - Le azioni GUI dal telefono (`POST /atomic/action`) richiedono sempre approvazione esplicita nella coda `/azioni/richieste` → `/azioni/esito`.
  - Esecuzione shell (`esegui_comando`) e chiusura forzata app (`chiudi_app`) sono sempre bloccate da remoto.
  - `doc_rag.py` rispetta automaticamente la **Sentinella PC** se VIVA è installato.

### Avvio rapido
```bat
git clone https://github.com/mimmonicotin/AtoMic.git
cd AtoMic
install.bat
python atomic_mcp.py --doctor
python atomic_mcp.py --bench --share-card
```

Per collegarlo al tuo coding agent:
```bat
python atomic_mcp.py --connect claude-code
python atomic_mcp.py --connect cursor
python atomic_mcp.py --connect codex
python atomic_mcp.py --connect opencode
```
