# Launch Content Pack — 100 Post Pronti (`AtoMic × VIVA × Hub v2.4.0`)

> **Playbook post-audit (cosa fa davvero esplodere i lanci come OpenCode / Browser-Use / Screenpipe / Cline):**
> 1. **Test dei 5 secondi:** GIF in cima al README + **1 comando copy-paste** (`python atomic_mcp.py --doctor` / `--connect claude-code`).
> 2. **Un solo primitivo nel titolo:** entra sempre con `AtoMic` (300 KB, 4.2 ms PDF RAG, 0-token UI skills, zero-code-exec hub). Fai scoprire VIVA & Hub *dentro*.
> 3. **Voce anti-marketing (confessione tecnica):** niente parole gonfiate (*"rivoluzionario"*), sì a bug reali (`except ValueError:` beccato dai red-team test) e limiti onesti (`NotSigned` EXE, solo Windows desktop).
> 4. **Giorno & prime 48h:** lancia `Show HN` di **martedì o mercoledì**, rispondi a *tutti* i commenti per 6–12h e rilascia una **mini-patch entro 48h** sui primi bug trovati → spinge su GitHub Trending.
> 5. **Zero spam:** 1–2 post mirati/giorno per canale, testi adattati alla community.
>
> **Asset video abbinati:** [`atomic_v2_master_en_1080p.mp4`](../demo_video/atomic_v2_master_en_1080p.mp4) · [`atomic_v2_master_it_studio_1080p.mp4`](../demo_video/atomic_v2_master_it_studio_1080p.mp4) · [`viva_hub_master_en_1080p.mp4`](../demo_video/viva_hub_master_en_1080p.mp4) · [`viva_hub_master_it_studio_1080p.mp4`](../demo_video/viva_hub_master_it_studio_1080p.mp4)
>
> **Link repo:** `https://github.com/mimmonicotin/AtoMic` · `https://github.com/mimmonicotin/Viva-Android` · `atomic-skills-hub`

---

## 1. X / Twitter — English (Post 01–20)

**01.** I got tired of paying $20/mo and running 631 MB Electron AI apps just to search my PDFs. So I built AtoMic: ~300 KB Python source, 4.2 ms local SQLite FTS5 RAG, 26 fail-closed MCP tools, MIT. Demo below 👇

**02.** Hot take: 80% of local PDF RAG setups don't need a vector database or a GPU. Built-in SQLite FTS5 + BM25 searches 80 real PDFs (1,051 pages) in 4.2 ms with 0 bytes leaving your laptop.

**03.** Most "AI agent skills" repos let strangers run arbitrary Python on your machine. Our `atomic-skills-hub` allows **zero executable code**: declarative JSON only, 10 fail-closed rules, homoglyph blocking, and a `revoked.json` kill switch.

**04.** Every time Claude Code / Cursor loads 38 tool schemas per turn, you're burning context tokens for nothing. AtoMic's `tool_router.py` routes to 4 dynamic toolboxes (38 → 8 tools): **-78.9% schema tokens** measured.

**05.** We benchmarked cold vs persistent warm MCP stdio workers on Windows: `199.4 ms` cold spawn → `4.2 ms` warm (**47.5× faster**). Small engineering > giant wrappers.

**06.** Built a self-healing `.atomic-skill` recorder for Windows: hit `● Rec`, perform a UI workflow once, replay forever at **0 tokens**. When a button changes label (`Export PDF` → `Export as PDF`), UIA matches & patches itself.

**07.** An AI desktop copilot should go blind when you open your bank or password manager. AtoMic enforces a hardware-level Privacy Shield (`WDA_EXCLUDEFROMCAPTURE` + capture block): 0 pixels leaked.

**08.** Stop giving random MCP servers shell execution rights. `atomic_mcp.py` exposes 26 tools and **permanently denies** `esegui_comando` and `chiudi_app`. Remote GUI actions require explicit human approval.

**09.** Measured on Windows 11 (1080p, no GPU): Electron AI copilot startup RAM `631.9 MB` (bundle `213.2 MB`). AtoMic core source: `~0.30 MB`. Fast-path commands: `0.04–0.59 ms`.

**10.** Why does a supply-chain audit for AI skills matter? Our red-team tests caught a real `except ValueError:` bug that swallowed `SkillSecurityError` on `https://127.0.0.1/admin`. Fixed + tested (33/33 pass) before shipping.

**11.** Connect AtoMic to your coding agent in one line: `python atomic_mcp.py --connect claude-code` (also works for `cursor`, `codex`, `opencode`). Instant 4.2 ms local PDF search + Windows UIA.

**12.** Snap a photo of a whiteboard on Android → arrives over TLS-pinned QR on Windows → offline `Windows.Media.Ocr` extracts text → auto-indexed into SQLite FTS5. Zero cloud. Zero USB.

**13.** GitHub as a Registry = `$0/mo` server cost. `atomic-skills-hub` validates every PR with CI: 10 payload rules, immutable `github_user_id` ownership, anti-typosquatting, account-age quarantine, and `T0–T3` trust tiers.

**14.** Anti-rug-pull rule for community AI skills: no silent auto-updates. Every version change runs a semantic diff (`safe → confirm`, new HTTPS domain, new tool) and resets `trusted: false` until you re-approve.

**15.** Prompt injection hides inside skill descriptions too. Before any LLM/MCP client reads community skill metadata, AtoMic wraps it in `<untrusted_community_data>` with control/bidi characters stripped.

**16.** Local episodic memory doesn't need 20 GB of continuous screen recordings. AtoMic keeps a tiny SQLite WAL + FTS5 event graph of state transitions only (a few KB, zero video, Privacy-Shielded).

**17.** Honest drawbacks of AtoMic v2.4.0 right now: Windows-only desktop (Android companion via VIVA), EXE is unsigned (SmartScreen warning on first launch), free-tier LLM APIs change rate limits. Still beats bloatware.

**18.** Built `AtoMic` (the hands on PC) + `VIVA Desktop` (local command console) + `VIVA Android` (Compose UI remote) + `atomic-skills-hub` (declarative skill registry). Each works completely standalone.

**19.** You don't have to cancel your frontier AI subscription. Keep it for hard reasoning — offload the repetitive 80% (PDF search, UI clicks, safe tab closing, OCR notes) to $0 local workflows.

**20.** `python atomic_mcp.py --doctor` + `--bench --share-card`. Open source (MIT), 33/33 AtoMic tests + 73/73 VIVA Desktop/Bridge tests passing. Feedback & PRs welcome!

---

## 2. X / Twitter — Italiano (Post 21–35)

**21.** Mi ero stufato di pagare 20 €/mese e tenere 631 MB di Electron aperti solo per cercare dentro i PDF. Ho costruito AtoMic: ~300 KB di sorgente, RAG locale in 4.2 ms, MIT, gratis. Video qui 👇

**22.** Non ti serve un database vettoriale né una GPU per cercare in 80 PDF (1.051 pagine). SQLite FTS5 locale trova la pagina esatta in 4.2 millisecondi e manda **0 byte sul cloud**.

**23.** Premi `● Rec` una volta, fai il giro di click su Windows, premi `■ Stop`. Da lì in poi lo ripeti a **0 token**. Se un bottone cambia nome, AtoMic lo ritrova e si aggiusta da solo.

**24.** Quando apri la banca, Bitwarden o Incognito, l'AI **non deve vedere nulla**. Il Privacy Shield di AtoMic blocca gli screenshot in automatico: 0 pixel inviati.

**25.** Quasi tutte le "AI skills" su GitHub ti fanno eseguire Python arbitrario dal primo sconosciuto. Il nostro Hub accetta **solo JSON dichiarativo**: 10 regole fail-closed, anti-omoglifi e kill switch `revoked.json`.

**26.** Usi Claude Code, Cursor o Codex? `tool_router.py` seleziona solo i tool utili (38 → 8 schemi): **-78.9% di token sprecati** per ogni singola chiamata.

**27.** Foto alla lavagna dal telefono Android → arriva al PC via QR TLS senza USB → OCR offline di Windows → subito cercabile nei tuoi PDF. Zero cloud, zero abbonamenti.

**28.** Cos'è **VIVA** in una frase? AtoMic è la mano sul PC. VIVA è il sistema nervoso che collega Desktop, telefono Android e Hub delle skill.

**29.** Su `VIVA Desktop` hai `Strumenti → AtoMic`: ricerca PDF istantanea, Sentinella PC, Privacy Shield, continuità, installer skill in `Dry Run` e `Abbina Android (QR TLS)` in un click.

**30.** Sicurezza Zero-Tolerance anche sugli **autori**: in `atomic-skills-hub` ogni skill è vincolata al `github_user_id` numerico immutabile, con tier `T0–T3`, quarantena per account nuovi e diff semantico anti-rug-pull.

**31.** L'infrastruttura del nostro Hub community costa **0 €/mese** perché usa GitHub come registry: PR → CI 10 regole → Author Audit → `registry.json v2`. Niente server, niente database da pagare.

**32.** Onestà totale sui limiti di `v2.4.0`: solo Windows (+ app Android), l'EXE non è ancora firmato (può uscire SmartScreen al primo avvio) e i free tier API esterne possono cambiare limiti. Il codice è tutto aperto (MIT).

**33.** Testato sul serio, non solo slide: `33/33` test AtoMic (inclusi red-team security payload + autori), `12/12` skill Hub verificate, `73/73` test VIVA Desktop & Bridge.

**34.** Non serve disdire ChatGPT o Claude se ti servono per ragionare. Lascia ad AtoMic gratis e offline tutto il lavoro noioso: cercare appunti, cliccare UI, chiudere schede, salvare bozze con Undo.

**35.** Ho caricato anche la versione inglese del video di lancio (palette Carbon / Ember / Cobalt + audio studio). Se ti piace il progetto una stella su GitHub aiuta tantissimo!

---

## 3. Reddit — Post ad alto valore, zero spam (Post 36–48)

**36. [`r/LocalLLaMA`]** *I replaced my heavy PDF RAG setup with built-in SQLite FTS5 (4.2 ms across 80 PDFs, 0 GPU) + a 26-tool fail-closed MCP server for Windows.* — Include measured table (`199.4 ms → 4.2 ms` warm MCP, `38 → 8` dynamic tool router `-78.9%`), explain exact trade-offs (`pypdf` cold indexing takes longer on 120 MB PDFs without optional `pymupdf`), link repo + demo video.

**37. [`r/ClaudeAI`]** *I built an open-source Windows MCP server that cuts schema tokens by 78.9% and gives Claude Code 4.2 ms local PDF search + Privacy Shield.* — Show exact `claude-code` JSON config, explain why `esegui_comando` and force-kill are permanently blocked, and ask which missing UIA tools people want next.

**38. [`r/windows`]** *Made a ~300 KB (source) AI copilot alternative for Windows with zero Electron, self-healing UI Automation skills, and automatic banking/Incognito Privacy Shield.* — Share honest RAM comparison (`631.9 MB` Electron vs no-Electron source), explicitly warn that the portable EXE is unsigned (SmartScreen), and provide SHA-256 checksums.

**39. [`r/opensource`]** *AtoMic v2.4.0 (MIT): Zero-code-execution community skills registry powered by GitHub Actions ($0 server cost).* — Walk through the 10-rule payload validator, the `authors.json` `github_user_id` binding, the `revoked.json` kill switch, and the real `except ValueError:` IP-jail bug caught by our red-team suite.

**40. [`r/cybersecurity`]** *Designing a zero-tolerance declarative registry for AI desktop skills (and the Python exception bug my own red-team test caught).* — Deep technical write-up of `SkillSecurityError(ValueError)` getting swallowed in `except ValueError:`, IPv4/IPv6 URL jail, Trojan Source bidi blocking, Cyrillic homoglyphs, and `<untrusted_community_data>` prompt-injection framing.

**41. [`r/selfhosted`]** *GitHub-as-a-Registry + TLS-pinned QR pairing: connecting Windows & Android locally with zero cloud servers.* — Show how `viva_desk/pairing.py` uses 5-minute single-use TLS-pinned invites without exposing the permanent router token, plus read-only `?mode=ro` SQLite FTS5 access.

**42. [`r/Cursor`]** *Slash MCP context bloat on Windows: how a 4-toolbox router cut our tool schema overhead from 38 → 8 tools (-78.9%).* — Paste `mcpServers` config for Cursor and share `route_tools` sample output.

**43. [`r/programming`]** *Lessons from shipping a 47.5× faster persistent MCP stdio worker in pure Python (199.4 ms → 4.2 ms).* — Explain cold subprocess spawn vs threaded persistent JSON-RPC reader, timeout handling, and clean teardown.

**44. [`r/AndroidDev`]** *Connecting a Jetpack Compose Android app (`AtomicPcActivity`) to a Windows desktop over TLS-pinned LAN QR without USB or cloud relays.* — Share architecture, `FLAG_SECURE`, zero extra permissions using `OpenDocument` picker for Spatial Drop, and unit test strategy.

**45. [`r/ItalyInformatica`]** *Ho costruito AtoMic + VIVA (MIT): co-pilota Windows leggero con RAG PDF in 4 ms, ponte Android via QR TLS e Hub skill zero-codice.* — Post trasparente in italiano con metriche reali, bug trovati dai test e richiesta feedback/PR su PC Windows diversi dal mio.

**46. [`r/universitaly`]** *Come cerco dentro 80 PDF di appunti (1.051 pagine) in 4 millisecondi gratis e offline, senza pagare abbonamenti AI.* — Spiegazione semplice zero-gergo, screenshot/video da 50s e link per scaricarlo (con nota trasparente su SmartScreen).

**47. [`r/productivity`]** *Record a boring Windows click workflow once, replay it forever at 0 tokens (and it self-heals when a button gets renamed).* — Focus on time saved, no coding needed, and automatic Undo for drafts.

**48. [`r/MachineLearning` or `r/AI_Agents`]** *Stop executing arbitrary Python from community agent skill packs — a declarative JSON architecture with T0–T3 trust tiers.* — Start a constructive discussion on standardizing safe, auditable agent skills.

---

## 4. LinkedIn — EN & IT (Post 49–60)

**49. (EN — Cost/ROI)** Teams spend thousands a month sending static PDFs to cloud LLMs. We built an open-source Windows layer that answers exact page lookups locally in 4.2 ms and replays repetitive UI workflows at 0 tokens. Frontier models stay reserved for real reasoning.

**50. (EN — Security)** If your team adopts AI desktop agents in 2026, supply-chain security is the bottleneck. That's why we designed `atomic-skills-hub` with zero executable code, immutable `github_user_id` ownership, anti-homoglyph checks, and instant SHA-256 revocation.

**51. (EN — Privacy)** Privacy shouldn't be a toggle buried in settings. When AtoMic detects banking, password managers, or Incognito windows, capture halts automatically (`Privacy Shield`). Zero pixels leave the device.

**52. (EN — Architecture)** Engineering minimalism wins: SQLite FTS5 instead of a bloated vector cluster, persistent stdio MCP instead of cold spawning (`47.5×` faster), GitHub Actions instead of a paid registry server (`$0/mo`).

**53. (EN — Ecosystem)** One ecosystem, zero lock-in: AtoMic (desktop automation), VIVA Desktop (local console), VIVA Android (TLS-pinned mobile companion), and an open declarative Hub — each works standalone.

**54. (EN — Build in public)** Most useful bug I caught this week wasn't a UI glitch: a Python `except ValueError:` silently swallowed my custom `SkillSecurityError` on private IPs. Red-team unit tests pay for themselves on day one.

**55. (IT — Produttività)** Studi e PMI pagano abbonamenti AI mensili per compiti che potrebbero girare in locale a 0 €. Con AtoMic + VIVA indicizzi i PDF in locale (4.2 ms), automatizzi i click ripetitivi a 0 token e tieni ogni dato sensibile dentro l'ufficio.

**56. (IT — Sicurezza)** Molti store di "AI skill" permettono di eseguire script Python arbitrari. Nel nostro Hub community (`atomic-skills-hub`) il codice eseguibile è letteralmente zero: solo JSON dichiarativo, 10 regole automatiche, tier `T0–T3` e kill switch istantaneo.

**57. (IT — Sostenibilità)** Come sta in piedi un progetto open-source a costo 0 € per gli utenti? Infra Hub su GitHub (`$0`), inferenza base locale (`0 €`), e in futuro solo servizi opzionali a valore aggiunto (relay E2E cloud, registry privati aziendali, pack verticali certificati).

**58. (IT — Tech)** Ridurre i costi AI non significa usare modelli peggiori: significa mandare meno rumore. Con il nostro dynamic tool router tagliamo il `78.9%` degli schemi inutili ad ogni chiamata MCP (da 38 a 8 tool).

**59. (IT — Mobile + Desktop)** Fotografare una lavagna o un documento cartaceo col telefono e trovarlo 3 secondi dopo già indicizzato nei PDF del PC — offline, via OCR di Windows, cifrato su rete privata con QR TLS. Questo è il tipo di continuità che mancava fuori dagli ecosistemi chiusi.

**60. (IT — Trasparenza)** Pubblichiamo anche i limiti, non solo i grafici belli: solo Windows + Android, firma Authenticode non ancora acquistata, dipendenza dai free tier se si usa AI cloud esterna. Se vuoi testare e contribuire, il repo è MIT.

---

## 5. Hook & Script per TikTok / Reels / YouTube Shorts (Post 61–75)

**61. (IT — PDF 4 ms)** *Hook:* "Smetti di pagare 20€ al mese per cercare nei PDF." → Mostra `80 PDF`, `4.2 ms`, `0 byte sul cloud` → CTA: "Link in bio, è open source."

**62. (IT — Privacy Shield)** *Hook:* "Ho aperto la banca davanti alla mia AI. Guarda cosa succede." → Scatta la saracinesca `PRIVACY SHIELD ATTIVO` → "0 pixel inviati."

**63. (IT — Self-Healing)** *Hook:* "E se cambi il nome del bottone mentre l'AI sta lavorando?" → `Esporta PDF` → `Esporta come PDF` → laser scan → `AUTO-HEALED`.

**64. (IT — Spatial Drop)** *Hook:* "Foto alla lavagna → dentro i miei PDF sul PC in 2 secondi." → Mostra il telefono Android + toast OCR offline.

**65. (IT — Red-Team)** *Hook:* "Ho provato a hackerare il mio stesso store di AI skill." → 6 blocchi rossi in raffica (`powershell.exe`, `127.0.0.1`, Unicode bidi, cirillico `аtomic-core`).

**66. (IT — Electron vs AtoMic)** *Hook:* "631 MB di RAM contro 300 KB di codice." → Gara split-screen `LENTO` vs `FATTO ✓`.

**67. (IT — Claude/Cursor)** *Hook:* "Perché la tua AI brucia il doppio dei token? Ecco il trucco." → Matrice 38 → 8 tool (`-78.9%`).

**68. (IT — VIVA Hub $0)** *Hook:* "Come ho costruito uno store di skill per AI spendendo 0 € di server." → Pipeline GitHub PR → CI → `registry.json v2`.

**69. (EN — PDF Speed)** *Hook:* "You don't need a vector DB to search 1,000 pages of PDFs." → `4.2 ms` SQLite FTS5, offline, MIT.

**70. (EN — Banking Shield)** *Hook:* "I gave my AI eyes — except when I open my bank." → `WDA_EXCLUDEFROMCAPTURE` shutter slam.

**71. (EN — Self-Heal)** *Hook:* "Record a click once. Never pay a token again." → Label drift → `AUTO-HEALED`.

**72. (EN — Token Slash)** *Hook:* "Cut 78.9% of MCP tool schema tokens with one router." → 38 → 8 blocks collapse.

**73. (EN — Zero Code Exec)** *Hook:* "Why every AI skill hub gets hacked (and how we blocked all 6 attacks)." → Barrage clip.

**74. (EN — 3-App Triad)** *Hook:* "PC, desktop console, and Android — zero cloud, zero USB." → QR TLS + Spatial Drop.

**75. (EN — Build in Public)** *Hook:* "One line of Python almost let `127.0.0.1` bypass my firewall." → `except ValueError:` bug lesson.

---

## 6. Directory, Hacker News & Product Hunt (Post 76–82)

**76. (`Show HN` Title — anti-marketing, post Martedì/Mercoledì):** `Show HN: AtoMic – 300 KB Windows MCP server with 4.2 ms SQLite PDF RAG and no-exec skills`

**77. (`Show HN` First Comment — confessione tecnica):**
> Built this because I got tired of running 631 MB Electron wrappers and uploading private PDFs just to search a page number.
>
> **How it works under the hood:**
> - **RAG without a vector DB:** SQLite FTS5 + BM25 (`?mode=ro`) searches 80 real PDFs / 1,051 pages in **4.2 ms** on a laptop with no GPU.
> - **MCP speed & context:** persistent warm stdio worker dropped latency from `199.4 ms` cold spawn to **`4.2 ms`** (`47.5×`). A 4-toolbox dynamic router trims `38 → 8` schemas (**`-78.9%`** tokens per call).
> - **Zero-code-exec community hub:** `.atomic-skill` files are declarative JSON only (10 fail-closed rules, `github_user_id` ownership binding, `T0–T3` tiers, homoglyph blocking, `revoked.json` kill switch, `<untrusted_community_data>` LLM framing).
> - **Real bug our red-team test caught:** `SkillSecurityError` subclassed `ValueError`, so an `except ValueError:` in our URL IP validator silently let `https://127.0.0.1/admin` pass. Fixed and locked in `33/33` tests (+ `73/73` on the optional VIVA Desktop/Android bridge).
>
> **Try in 5 seconds:** `python atomic_mcp.py --doctor` (or `--connect claude-code|cursor|codex|opencode`).
>
> **Honest caveats:** Windows-only desktop, portable EXE is unsigned (SmartScreen warning — run from Python source or verify `SHA256SUMS.txt`), cold indexing a 120 MB PDF with pure-Python `pypdf` takes ~55s once (cached in SQLite).
>
> Would love brutal feedback on `skill_security.py`, `author_security.py`, and edge cases across Windows DPI/AV setups.

**78. (Product Hunt Tagline):** `300 KB Windows AI copilot: 4 ms local PDF RAG, 0-token UI skills`

**79. (Product Hunt Maker First Comment):** Story of building AtoMic + VIVA to stop paying subscriptions for simple local tasks, keep banking private, and make community skills actually safe (no arbitrary Python execution).

**80. (`awesome-mcp-servers` 1-line PR):** `- [AtoMic](https://github.com/mimmonicotin/AtoMic) 🐍 🪟 - Lightweight Windows MCP server (26 fail-closed tools) with 4 ms local SQLite FTS5 PDF RAG, DPI-aware UI Automation X-Ray, Privacy Shield, and 0-token self-healing `.atomic-skill` replay.`

**81. (Glama / Smithery / `mcp.so` Description):** Pure-Python zero-dependency stdio MCP server for Windows exposing 26 fail-closed tools (shell execution and force-kill permanently denied), 4–6 ms local PDF RAG (`?mode=ro`), Privacy Shield screenshot blocking, dynamic tool routing (`-78.9%` schema tokens), and declarative community skills.

**82. (GitHub Repo About / Topics):** Description: `300 KB Windows MCP copilot: 5 ms local PDF RAG, 0-token self-healing UI skills & zero-code-execution community packages.` Topics: `mcp`, `windows`, `sqlite-fts5`, `ui-automation`, `privacy`, `local-first`, `python`, `claude-code`, `cursor`, `opencode`.

---

## 7. Risposte pronte alle obiezioni reali / FAQ (Post 83–92)

**83. "Perché non usare semplicemente ChatGPT?"** → Usa ChatGPT per il ragionamento pesante! AtoMic ti evita di caricare PDF privati sul cloud e di sprecare token per operazioni ripetitive da 0.04 ms / 4.2 ms.

**84. "Perché Windows mostra SmartScreen?"** → Perché `AtoMic.exe` è ancora `NotSigned` (un certificato Code Signing EV / Azure Trusted Signing costa centinaia di €/anno). Puoi verificare gli SHA-256 pubblicati o farlo girare direttamente da sorgente Python.

**85. "È davvero sicuro installare skill dalla community?"** → Niente è sicuro al 100%, ma rispetto a script Python arbitrari siamo su un altro pianeta: 0 codice eseguibile, 10 regole statiche, ownership `github_user_id`, tier `T0–T3`, diff semantico, import sempre `trusted: false` (Dry Run) e kill switch `revoked.json`.

**86. "Cosa succede se un account GitHub storico viene compromesso?"** → Non c'è auto-update silenzioso: qualsiasi cambio di hash mostra un diff e azzera `trusted`. Se scopriamo abuso, l'hash/autore entra in `revoked.json` e AtoMic rifiuta anche il replay locale.

**87. "Funziona su macOS o Linux?"** → Non ancora: UI Automation e `Windows.Media.Ocr` sono nativi Windows. L'app compagna `VIVA` è su Android (Jetpack Compose).

**88. "Devo per forza installare sia AtoMic che VIVA?"** → No! AtoMic funziona completamente standalone (anche senza chiavi API, in modalità Zero-Key). VIVA funziona senza AtoMic. Collegati insieme si potenziano a vicenda.

**89. "I miei PDF escono dal PC durante la ricerca?"** → Mai. L'indice `doc_index.db` è SQLite FTS5 100% locale; VIVA lo legge addirittura in sola lettura (`?mode=ro`).

**90. "Come funziona il collegamento Android senza USB?"** → Da `VIVA Desktop → Impostazioni → Abbina telefono (QR TLS)`: invito monouso da 5 minuti con certificato TLS pinnato. Il token non viene mai mostrato in chiaro.

**91. "Quanto costa l'Hub?"** → `0 €` per gli utenti e `0 €/mese` di server: gira interamente su GitHub Actions + JSON statico.

**92. "Come posso contribuire?"** → Apri una issue con bug su DPI/antivirus Windows diversi, proponi una skill dichiarativa `.atomic-skill` su `atomic-skills-hub`, o aiuta a testare su macchine pulite!

---

## 8. Discord, Telegram, Gruppi Uni & DM Outreach rispettose (Post 93–100)

**93. (Discord AI Dev EN)** Hey everyone — just wrapped up `AtoMic v2.4.0` (MIT), a lightweight Windows MCP server with 4.2 ms SQLite FTS5 PDF RAG, `-78.9%` schema-token routing, and declarative zero-code-exec skills. Looking for feedback from folks running Claude Code/Cursor on Windows!

**94. (Discord Python/OSS EN)** Built a pure-Python zero-dependency MCP server + a red-teamed declarative JSON validator (`33/33` tests). Would love a brutal code review on `skill_security.py` and `author_security.py`!

**95. (Telegram Uni / Studio IT)** Raga se qualcuno deve studiare da decine di PDF pesanti, ho fatto un tool open-source gratis per Windows che trova la pagina esatta in ~4 ms offline (niente cloud) + invia foto della lavagna dal telefono Android. Se volete testarlo ditemi com'è!

**96. (DM YouTuber Tech EN)** Hi [Name] — loved your video on [specific topic]. I built an open-source 300 KB Windows MCP copilot (`4.2 ms` local PDF RAG, self-healing UI skills, zero-code-exec hub). Happy to share the 50s demo film & SHA-256 checksums if it ever fits your tool roundups — no pressure!

**97. (DM YouTuber / Creator Tech IT)** Ciao [Nome], ho seguito il tuo video su [tema]. Ho rilasciato open-source AtoMic + VIVA (Windows + Android): RAG PDF locale in 4 ms, Privacy Shield automatico su banca/Incognito e Hub skill solo JSON. Ti lascio il video demo se vuoi dargli un occhio — zero impegno!

**98. (Commento newsletter AI/MCP)** Suggestion for the MCP tools section: AtoMic (MIT, Python) adds 26 fail-closed Windows tools, 4.2 ms local SQLite FTS5 PDF search, and a dynamic tool router (-78.9% schema tokens).

**99. (Aggiornamento v2.4.0 changelog post)** Shipped `v2.4.0`: Author supply-chain security (`T0–T3`, immutable `github_user_id` binding, homoglyph blocking, `revoked.json` kill switch, semantic diffs), `33/33` + `73/73` tests green, bilingual 1080p launch films ready.

**100. (Post "Call for First 10 Testers")** Cerco 10 tester reali con PC Windows diversi (DPI 100/125/150%, Windows 10/11, vari antivirus) per rompere AtoMic `v2.4.0` prima della v2.5 e aiutare a firmare le prime 20 skill ufficiali dell'Hub. Chi ci sta? 🙌
