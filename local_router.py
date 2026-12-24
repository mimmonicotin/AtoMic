"""
local_router.py — Fast-Path locale a 0 ms (ZERO API, ZERO rate limit) stile Opensky.
Intercetta i comandi diretti in italiano e inglese e li esegue all'istante via win_tools
senza aspettare il giro sul cloud LLM.
"""
import difflib
import re
import urllib.parse
import win_tools

_LANG_CODES = {
    "italiano": "it", "italian": "it",
    "inglese": "en", "english": "en",
    "portoghese": "pt", "portuguese": "pt",
    "spagnolo": "es", "spanish": "es",
    "francese": "fr", "french": "fr",
    "tedesco": "de", "german": "de",
    "cinese": "zh-CN", "chinese": "zh-CN",
    "giapponese": "ja", "japanese": "ja",
    "russo": "ru", "russian": "ru",
    "arabo": "ar", "arabic": "ar",
}

# "apri X" → app/siti noti: apertura istantanea 0 LLM, SILENZIOSA (niente conferma vocale: è un esecutore).
# Le chiavi sono già minuscole e senza punteggiatura (come `t` in try_local_command).
# Solo URL ufficiali noti: MAI URL inventati (regola esecutore n.4 del system prompt).
_OPEN_APPS = {
    # --- Browser ---
    "chrome": "chrome", "google chrome": "chrome", "edge": "msedge", "microsoft edge": "msedge",
    "firefox": "firefox", "brave": "brave", "opera": "opera", "vivaldi": "vivaldi",
    # --- Office & scrittura ---
    "word": "winword", "excel": "excel", "powerpoint": "powerpnt",
    "notepad": "notepad", "blocco note": "notepad",
    "vscode": "code", "vs code": "code", "visual studio code": "code",
    # --- Sistema Windows ---
    "esplora risorse": "explorer", "explorer": "explorer", "cartelle": "explorer",
    "impostazioni": "ms-settings:", "settings": "ms-settings:",
    "gestione attività": "taskmgr", "task manager": "taskmgr",
    "calcolatrice": "calc", "calculator": "calc", "paint": "mspaint",
    "prompt dei comandi": "cmd", "cmd": "cmd", "prompt": "cmd",
    "terminale": "cmd", "terminal": "cmd", "powershell": "powershell",
    "pannello di controllo": "control",
    # --- Media, comunicazione & gaming (app native) ---
    "spotify": "spotify", "vlc": "vlc", "discord": "discord", "telegram": "telegram",
    "whatsapp": "whatsapp", "steam": "steam",
    # --- Studio & trading (app native) ---
    "stata": "stata", "metatrader": "terminal64", "mt5": "terminal64", "mt4": "terminal",
    # --- Google ---
    "google": "https://www.google.com",
    "google maps": "https://maps.google.com", "maps": "https://maps.google.com",
    "youtube": "https://www.youtube.com", "youtube music": "https://music.youtube.com",
    "gmail": "https://mail.google.com",
    "drive": "https://drive.google.com", "google drive": "https://drive.google.com",
    "calendario": "https://calendar.google.com", "google calendar": "https://calendar.google.com", "calendar": "https://calendar.google.com",
    "keep": "https://keep.google.com", "google keep": "https://keep.google.com",
    "google foto": "https://photos.google.com", "google photos": "https://photos.google.com", "photos": "https://photos.google.com",
    "meet": "https://meet.google.com", "google meet": "https://meet.google.com",
    "traduttore": "https://translate.google.com", "google traduttore": "https://translate.google.com", "translate": "https://translate.google.com",
    "notizie": "https://news.google.com", "google news": "https://news.google.com",
    "google voli": "https://www.google.com/travel/flights", "google flights": "https://www.google.com/travel/flights",
    "colab": "https://colab.research.google.com",
    # --- AI ---
    "chatgpt": "https://chatgpt.com", "gemini": "https://gemini.google.com",
    "claude": "https://claude.ai", "copilot": "https://copilot.microsoft.com",
    "perplexity": "https://www.perplexity.ai", "grok": "https://grok.com",
    "deepseek": "https://chat.deepseek.com", "notebooklm": "https://notebooklm.google.com",
    "huggingface": "https://huggingface.co", "hugging face": "https://huggingface.co",
    # --- Social ---
    "facebook": "https://www.facebook.com", "instagram": "https://www.instagram.com",
    "twitter": "https://twitter.com", "x": "https://x.com", "tiktok": "https://www.tiktok.com",
    "linkedin": "https://www.linkedin.com", "reddit": "https://www.reddit.com",
    "pinterest": "https://www.pinterest.com",
    "whatsapp web": "https://web.whatsapp.com", "telegram web": "https://web.telegram.org",
    # --- Streaming & media ---
    "netflix": "https://www.netflix.com",
    "prime video": "https://www.primevideo.com", "amazon prime": "https://www.primevideo.com",
    "disney": "https://www.disneyplus.com", "disney plus": "https://www.disneyplus.com", "disney+": "https://www.disneyplus.com",
    "twitch": "https://www.twitch.tv", "now tv": "https://www.nowtv.it",
    # --- Sviluppo ---
    "github": "https://github.com", "gitlab": "https://gitlab.com",
    "stackoverflow": "https://stackoverflow.com", "stack overflow": "https://stackoverflow.com",
    "mdn": "https://developer.mozilla.org", "npm": "https://www.npmjs.com", "pypi": "https://pypi.org",
    # --- Shopping (IT) ---
    "amazon": "https://www.amazon.it", "ebay": "https://www.ebay.it", "subito": "https://www.subito.it",
    "aliexpress": "https://www.aliexpress.com", "mediamarket": "https://www.mediamarket.it",
    "unieuro": "https://www.unieuro.it", "euronics": "https://www.euronics.it", "tronyx": "https://www.tronyx.it",
    # --- Viaggi ---
    "booking": "https://www.booking.com", "airbnb": "https://www.airbnb.it",
    "italotreno": "https://www.italotreno.it", "trenitalia": "https://www.trenitalia.com",
    "ryanair": "https://www.ryanair.com", "easyjet": "https://www.easyjet.com",
    # --- News (IT) ---
    "rainews": "https://www.rainews.it", "repubblica": "https://www.repubblica.it",
    "corriere": "https://www.corriere.it",
    "il sole": "https://www.ilsole24ore.com", "sole": "https://www.ilsole24ore.com", "sole24ore": "https://www.ilsole24ore.com",
    "ansa": "https://www.ansa.it", "fanpage": "https://www.fanpage.it", "open": "https://www.open.online",
    # --- Studio & dizionari ---
    "wikipedia": "https://it.wikipedia.org", "wiki": "https://it.wikipedia.org",
    "treccani": "https://www.treccani.it", "wordreference": "https://www.wordreference.com",
    "udemy": "https://www.udemy.com", "coursera": "https://www.coursera.org", "duolingo": "https://www.duolingo.com",
    # --- Finanza ---
    "tradingview": "https://www.tradingview.com", "investing": "https://www.investing.com",
    # --- Cloud, file & meeting ---
    "onedrive": "https://onedrive.live.com", "dropbox": "https://www.dropbox.com", "mega": "https://mega.nz",
    "outlook": "https://outlook.live.com",
    "teams": "https://teams.microsoft.com", "microsoft teams": "https://teams.microsoft.com",
    "zoom": "https://zoom.us",
    # --- Servizi IT ---
    "poste": "https://www.poste.it",
    # --- Motori di ricerca ---
    "bing": "https://www.bing.com", "duckduckgo": "https://duckduckgo.com", "ddg": "https://duckduckgo.com",
    # --- Design & immagini ---
    "canva": "https://www.canva.com", "figma": "https://www.figma.com",
    "unsplash": "https://unsplash.com", "pexels": "https://www.pexels.com",
}


def try_local_command(text: str) -> tuple[bool, str]:
    """Se `text` è un comando locale deterministico, lo esegue subito e ritorna (True, risultato).
    Altrimenti ritorna (False, "") e il turno prosegue normalmente verso l'LLM.
    """
    raw = (text or "").strip()
    if not raw:
        return False, ""

    # 0. Scorciatoia diretta Google Traduttore (100% esatta, zero menu a tendina sbagliati!)
    m_tr = re.search(
        r"(?:traduci|translate)\s+[\"“”']?(.+?)[\"“”']?\s+(?:in|to)\s+([a-zà-ù]+)\b",
        raw,
        flags=re.I,
    )
    if m_tr:
        phrase = m_tr.group(1).strip().strip('"\'“”')
        lang_word = m_tr.group(2).strip().lower()
        tl = _LANG_CODES.get(lang_word)
        if tl and phrase:
            url = f"https://translate.google.com/?sl=auto&tl={tl}&text={urllib.parse.quote(phrase)}&op=translate"
            return True, win_tools.apri_app_o_url(url) + f" (Traduzione in {lang_word})"

    t = re.sub(r"[.!?,;:]+", "", raw.lower()).strip()
    # Scarta frasi complesse / multi-richiesta o domande di ragionamento (lasciale all'LLM!)
    if len(t.split()) > 6:
        return False, ""
    if any(k in t for k in ("spiega", "perche", "perché", "dimostra", "leggi", "confronta", "riassumi", "explain", "why", "read", "summarize", " e ")):
        return False, ""

    # 1. Overlay Numeri (stile Opensky / Vimium), Interrupt Audio, Traduttore Live & Ascolta Traduzione
    if t in ("ferma", "ferma audio", "zitto", "basta", "stop audio", "shut up", "stop speaking"):
        return True, "__INTERRUPT_AUDIO__"
    if t in ("attiva traduttore", "modalita traduttore", "modalità traduttore", "traduttore", "traduttore on", "translator on"):
        return True, "__TRANSLATOR_ON__"
    if t in ("disattiva traduttore", "spegni traduttore", "chiudi traduttore", "traduttore off", "translator off"):
        return True, "__TRANSLATOR_OFF__"
    if any(p in t for p in ("ascolta la traduzione", "ascolta traduzione", "fammi sentire la traduzione", "fammi sentire", "leggi la traduzione", "pronuncia")):
        return True, win_tools.clicca_elemento("Ascolta la traduzione")
    if t in ("mostra numeri", "numeri", "etichetta", "show numbers", "hints", "show hints"):
        return True, win_tools.mostra_numeri("")
    if t in ("nascondi numeri", "togli numeri", "chiudi numeri", "hide numbers", "hide hints"):
        return True, win_tools.nascondi_numeri()
    m = re.fullmatch(r"(?:clicca|click|premi|press|numero|vai al)\s+(?:il\s+|sul\s+|numero\s+|number\s+)?(\d{1,2})", t)
    if m:
        return True, win_tools.clicca_numero(int(m.group(1)))

    # 2. Pulizia annotazioni / overlay schermo
    if t in ("pulisci schermo", "pulisci annotazioni", "togli annotazioni", "clear screen", "clear annotations", "pulisci"):
        win_tools.nascondi_numeri()
        return True, win_tools.pulisci_annotazioni()

    # 3. Scroll istantaneo
    if re.fullmatch(r"(?:scorri|scrolla|vai|scendi|scroll)\s+(?:un po\s+)?(?:in\s+)?(?:giu|giù|down|basso)", t) or t in ("giu", "giù", "scendi", "scroll down"):
        return True, win_tools.scrolla_schermo("giu", 3)
    if re.fullmatch(r"(?:scorri|scrolla|vai|sali|scroll)\s+(?:un po\s+)?(?:in\s+)?(?:su|up|alto)", t) or t in ("su", "sali", "scroll up"):
        return True, win_tools.scrolla_schermo("su", 3)

    # 4. Volume & Media
    if t in ("alza volume", "volume su", "alza il volume", "volume up", "piu volume", "più volume"):
        return True, win_tools.controlla_volume("alza", 5)
    if t in ("abbassa volume", "volume giu", "volume giù", "abbassa il volume", "volume down", "meno volume"):
        return True, win_tools.controlla_volume("abbassa", 5)
    if t in ("muto", "togli audio", "silenzio", "mute", "unmute"):
        return True, win_tools.controlla_volume("muto", 1)
    if t in ("pausa", "play", "ferma musica", "riprendi musica", "pause", "play pause"):
        return True, win_tools.premi_tasti("play_pause")
    if t in ("prossima canzone", "prossima traccia", "avanti traccia", "next track", "skip"):
        return True, win_tools.premi_tasti("next_track")
    if t in ("canzone precedente", "traccia precedente", "previous track"):
        return True, win_tools.premi_tasti("prev_track")

    # 5. Browser / Finestre istantanee
    if t in ("torna indietro", "indietro", "pagina prima", "go back", "back"):
        return True, win_tools.premi_tasti("alt+left")
    if t in ("vai avanti", "avanti", "go forward"):
        return True, win_tools.premi_tasti("alt+right")
    if t in ("ricarica", "ricarica pagina", "aggiorna", "refresh", "reload"):
        return True, win_tools.premi_tasti("ctrl+r")
    if t in ("nuova scheda", "new tab"):
        return True, win_tools.premi_tasti("ctrl+t")
    if t in ("chiudi scheda", "close tab"):
        return True, win_tools.premi_tasti("ctrl+w")
    if t in ("schermo intero", "massimizza", "fullscreen", "maximize"):
        return True, win_tools.disponi_finestra("attiva", "massimizza")
    if t in ("minimizza", "riduci a icona", "minimize"):
        return True, win_tools.disponi_finestra("attiva", "minimizza")
    if t in ("mostra desktop", "desktop", "show desktop"):
        return True, win_tools.disponi_finestra("attiva", "desktop")
    if t in ("metti a sinistra", "finestra a sinistra", "snap left"):
        return True, win_tools.disponi_finestra("attiva", "sinistra")
    if t in ("metti a destra", "finestra a destra", "snap right"):
        return True, win_tools.disponi_finestra("attiva", "destra")

    # 6. Diagnostica PC istantanea, stato VIVA, Skill, Memoria Episodica & Continuità (0 LLM)
    if t in ("stato pc", "come sta il pc", "com'è messo il pc", "cpu", "ram", "batteria", "pc health", "system status"):
        return True, win_tools.stato_pc()
    if t in ("stato viva", "viva status", "viva", "sentinella"):
        import viva_client
        return True, viva_client.format_status_summary()
    if t in ("approvazioni", "approvazioni viva", "pending approvals", "richieste viva"):
        import viva_client
        return True, viva_client.format_pending_approvals()
    if t in ("lista skill", "le mie skill", "skill", "skills", "list skills"):
        import atomic_skills
        items = atomic_skills.list_skills()
        if not items:
            return True, "Nessuna skill salvata."
        return True, "Skill (.atomic-skill):\n" + "\n".join(
            f"- {s['id']} ({s['risk']}, runs={s['run_count']}, heals={s['heal_count']}): {s['name']}" for s in items
        )
    if t in ("registra skill", "avvia registrazione", "record skill", "start recording"):
        import atomic_skills
        atomic_skills.start_recording()
        return True, "Registrazione skill avviata (● REC). Fai i tuoi clic e dì 'ferma registrazione'."
    m_stop_rec = re.fullmatch(r"(?:ferma registrazione|stop registrazione|stop recording|salva skill)(?:\s+(.+))?", t)
    if m_stop_rec:
        import atomic_skills
        nm = (m_stop_rec.group(1) or "").strip()
        res = atomic_skills.stop_recording(name=nm)
        if not res.get("ok"):
            return True, "Nessun passaggio registrato (o solo finestre protette)."
        sk = res["skill"]
        return True, f"Skill salvata: {sk['name']} ({sk['id']}, {len(sk['steps'])} step, 0 token su replay)."
    if t in ("apri ultimo drop", "apri drop", "open drop"):
        import continuity
        res = continuity.open_last_drop()
        return True, (f"Aperto: {res['name']}" if res.get("ok") else "Nessun file ricevuto dal telefono.")
    if t in ("annulla ultima azione", "annulla bozza", "annulla", "undo"):
        import super_tools
        res = super_tools.undo_last_write()
        return True, (f"Annullato: {res['undone']} spostato in .undo_trash" if res.get("ok") else f"Nulla da annullare ({res.get('reason')}).")
    if t in ("leggi appunti", "appunti", "clipboard", "read clipboard"):
        import super_tools
        res = super_tools.read_clipboard(max_chars=1200)
        if not res.get("ok"):
            return True, f"Appunti non letti ({res.get('reason')})."
        return True, f"Appunti ({res['chars']} ch):\n{res['text']}"
    m_alert = re.fullmatch(r"(?:avvisa telefono|notifica telefono|notify phone)\s+(.+)", t)
    if m_alert:
        import viva_client
        res = viva_client.push_relay_alert("AtoMic", m_alert.group(1).strip())
        return True, ("Notifica inviata al telefono." if res.get("ok") else f"Relay non disponibile ({res.get('reason')}).")
    m_route = re.fullmatch(r"(?:router tool|tool router)\s+(.+)", t)
    if m_route:
        import tool_router
        plan = tool_router.select_tool_names(m_route.group(1).strip())
        return True, f"Toolboxes: {plan['toolboxes']} · {plan['count']}/{plan['total_catalog']} tool (-{plan['saved_schema_pct']}% schema)"
    if t in ("continua sul telefono", "passa al telefono", "handoff", "send to phone"):
        import continuity
        active = win_tools.quick_open_windows_summary().split("|")[0].strip()
        h = continuity.push_handoff(origin="pc", active_window=active, note="Handoff rapido da AtoMic")
        if h.get("privacy_shielded"):
            return True, "Privacy Shield attivo: stato sensibile non inviato al telefono."
        return True, f"Stato salvato per il telefono ({h.get('id')})."
    if t in ("riprendi", "ultimo stato", "ultimo handoff", "resume"):
        import continuity
        h = continuity.pull_handoff()
        if not h.get("available"):
            return True, "Nessuno stato di continuità salvato."
        return True, f"Ultimo stato ({h.get('origin')}): {h.get('doc_name') or h.get('active_window') or h.get('note')}"
    m_mem = re.fullmatch(r"(?:ricorda|memoria|cosa stavo guardando|recall)\s+(.+)", t)
    if m_mem:
        import episodic_memory
        res = episodic_memory.recall(m_mem.group(1).strip(), limit=5)
        evs = res.get("events") or []
        if not evs:
            return True, f"Nessun ricordo locale trovato per '{m_mem.group(1).strip()}'."
        return True, f"Memoria episodica ({res.get('ms')} ms):\n" + "\n".join(
            f"- [{e['kind']}] {e['summary']} ({e['ts_iso'][:16]})" for e in evs
        )

    # 7. Chiudi scheda specifica o app nota (0 LLM)
    m_tab = re.fullmatch(r"(?:chiudi|close)\s+(?:la\s+)?(?:scheda|pagina|tab)\s+(.+)", t)
    if m_tab:
        return True, win_tools.chiudi_scheda(m_tab.group(1).strip())
    m_close = re.fullmatch(r"(?:chiudi|close|uccidi|termina)\s+(.+)", t)
    if m_close:
        app = m_close.group(1).strip()
        if app in win_tools.APP_ALIASES:
            return True, win_tools.chiudi_app(app)

    # 8. Apri / porta davanti finestra GIÀ aperta (0 LLM, 1 passo!)
    m_open = re.fullmatch(r"(?:apri|avvia|lancia|open|launch|start|porta davanti|focus|switch to)\s+(.+?)(?:\s+a schermo intero|\s+fullscreen)?", t)
    if m_open:
        target = m_open.group(1).strip()
        want_max = "schermo intero" in t or "fullscreen" in t
        if target in ("downloads", "download"):
            return True, win_tools.apri_app_o_url(str(win_tools.Path.home() / "Downloads"))
        if target in ("desktop",):
            return True, win_tools.apri_app_o_url(str(win_tools.Path.home() / "Desktop"))
        if target in ("documenti", "documents"):
            return True, win_tools.apri_app_o_url(str(win_tools.Path.home() / "Documents"))
        # Se c'è una finestra già aperta con quel nome, portala subito davanti!
        wins_summary = win_tools.quick_open_windows_summary().lower()
        if target in wins_summary and len(target) >= 3:
            res = win_tools.porta_in_primo_piano(target, massimizza=want_max)
            if res.startswith("Finestra portata"):
                return True, res
        # App o sito noto → apri in SILENZIO (0 LLM, 0 token, nessuna conferma vocale)
        launch = _OPEN_APPS.get(target)
        if launch is None and len(target) >= 4:
            # Fuzzy difflib: errori di trascrizione residui ("youtub", "statase", "whatsap") si risolvono comunque.
            near = difflib.get_close_matches(target, list(_OPEN_APPS.keys()), n=1, cutoff=0.82)
            if near:
                launch = _OPEN_APPS[near[0]]
        if launch:
            res = win_tools.apri_app_o_url(launch)
            if res.startswith("Aperto"):
                return True, "__SILENT__"
            return True, res  # Errore breve: va parlato, l'utente deve saperlo

    return False, ""
