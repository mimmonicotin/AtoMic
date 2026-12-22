"""
engine_gemini_live.py — Backend VOCE + SCHERMO IN TEMPO REALE via Gemini Live API (WebSocket).
Usa l'SDK ufficiale google-genai con:
- Audio bidirezionale (microfono 16kHz -> speaker 24kHz) stile OpenAI Skydive
- Streaming continuo dello schermo (1 frame JPEG ogni 2s)
- Tool calling Windows reale (lista/chiudi processi anche in background, leggi file, clic)
- Trascrizione in tempo reale per i popup dell'overlay AtoMic
"""
import asyncio
import collections
import queue
import threading
import time

import numpy as np
import sounddevice as sd
from google import genai
from google.genai import types

import win_tools
from engine_nvidia import build_system_prompt

# Modelli Live provati in ordine di preferenza
LIVE_MODEL_CANDIDATES = [
    "gemini-2.5-flash-native-audio-latest",
    "gemini-2.5-flash-native-audio-preview-12-2025",
    "gemini-3.8-live",
]

GEMINI_TOOL_DECLS = [
    types.Tool(
        function_declarations=[
            types.FunctionDeclaration(
                name="lista_app_e_processi",
                description="Elenca finestre aperte (anche ridotte a icona) e processi in background su Windows.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={"filtro": types.Schema(type=types.Type.STRING, description="Filtro opzionale")},
                ),
            ),
            types.FunctionDeclaration(
                name="chiudi_app",
                description="Chiude un'intera applicazione aperta su Windows (es. stata, powerpoint). NON usare per una singola scheda browser: usa chiudi_scheda.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={"nome_app": types.Schema(type=types.Type.STRING, description="Nome dell'app o processo")},
                    required=["nome_app"],
                ),
            ),
            types.FunctionDeclaration(
                name="chiudi_scheda",
                description="Chiude UNA singola scheda (tab/pagina) del browser lasciando aperte le altre schede e il browser.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={"titolo": types.Schema(type=types.Type.STRING, description="Parte del titolo della scheda (vuoto = scheda attiva)")},
                ),
            ),
            types.FunctionDeclaration(
                name="porta_in_primo_piano",
                description="Porta in primo piano una finestra aperta o ridotta a icona; massimizza=True la mette subito a schermo intero in 1 passo.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "titolo_o_app": types.Schema(type=types.Type.STRING, description="Nome finestra o app"),
                        "massimizza": types.Schema(type=types.Type.BOOLEAN, description="True per schermo intero"),
                    },
                    required=["titolo_o_app"],
                ),
            ),
            types.FunctionDeclaration(
                name="apri_app_o_url",
                description="Apre un'applicazione, un file o un URL in Windows.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={"target": types.Schema(type=types.Type.STRING, description="Percorso, URL o app")},
                    required=["target"],
                ),
            ),
            types.FunctionDeclaration(
                name="leggi_file",
                description="Legge righe di un file locale (.do, .py, .md, .txt, .csv).",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "percorso": types.Schema(type=types.Type.STRING),
                        "riga_inizio": types.Schema(type=types.Type.INTEGER),
                        "num_righe": types.Schema(type=types.Type.INTEGER),
                    },
                    required=["percorso"],
                ),
            ),
            types.FunctionDeclaration(
                name="clicca_schermo",
                description="Clicca sullo schermo usando coordinate normalizzate 0..1000.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "x_norm": types.Schema(type=types.Type.NUMBER),
                        "y_norm": types.Schema(type=types.Type.NUMBER),
                        "doppio": types.Schema(type=types.Type.BOOLEAN),
                        "destro": types.Schema(type=types.Type.BOOLEAN),
                    },
                    required=["x_norm", "y_norm"],
                ),
            ),
            types.FunctionDeclaration(
                name="scrivi_testo",
                description="Digita testo nella finestra attiva. USARE SOLO se l'utente chiede esplicitamente di scrivere o digitare qualcosa.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "testo": types.Schema(type=types.Type.STRING),
                        "invio": types.Schema(type=types.Type.BOOLEAN),
                    },
                    required=["testo"],
                ),
            ),
            types.FunctionDeclaration(
                name="leggi_appunti",
                description="Legge il testo attualmente copiato negli appunti (clipboard) di Windows.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={"max_chars": types.Schema(type=types.Type.INTEGER)},
                ),
            ),
            types.FunctionDeclaration(
                name="copia_negli_appunti",
                description="Copia testo negli appunti (clipboard) di Windows.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={"testo": types.Schema(type=types.Type.STRING)},
                    required=["testo"],
                ),
            ),
            types.FunctionDeclaration(
                name="premi_tasti",
                description="Invia una scorciatoia tastiera o tasto media (es. 'ctrl+z', 'alt+tab', 'play_pause', 'next_track').",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={"combinazione": types.Schema(type=types.Type.STRING)},
                    required=["combinazione"],
                ),
            ),
            types.FunctionDeclaration(
                name="controlla_volume",
                description="Controlla il volume di Windows: 'alza', 'abbassa' o 'muto'.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "azione": types.Schema(type=types.Type.STRING),
                        "passi": types.Schema(type=types.Type.INTEGER),
                    },
                    required=["azione"],
                ),
            ),
            types.FunctionDeclaration(
                name="evidenzia_schermo",
                description="Disegna un cerchio luminoso sullo schermo (0..1000) per indicare un bottone, una formula o una riga.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "x_norm": types.Schema(type=types.Type.NUMBER),
                        "y_norm": types.Schema(type=types.Type.NUMBER),
                        "etichetta": types.Schema(type=types.Type.STRING),
                    },
                    required=["x_norm", "y_norm"],
                ),
            ),
            types.FunctionDeclaration(
                name="disponi_finestra",
                description="Posiziona/ridimensiona una finestra: sinistra, destra, massimizza, minimizza, centro, desktop.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "titolo_o_app": types.Schema(type=types.Type.STRING),
                        "posizione": types.Schema(type=types.Type.STRING),
                    },
                    required=["posizione"],
                ),
            ),
            types.FunctionDeclaration(
                name="salva_nota",
                description="Salva una nota o riassunto in Markdown nelle note di sessione.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "testo": types.Schema(type=types.Type.STRING),
                        "titolo": types.Schema(type=types.Type.STRING),
                    },
                    required=["testo"],
                ),
            ),
            types.FunctionDeclaration(
                name="stato_pc",
                description="Mostra CPU, RAM, disco libero, batteria e top 5 processi pesanti.",
                parameters=types.Schema(type=types.Type.OBJECT, properties={}),
            ),
            types.FunctionDeclaration(
                name="cerca_web",
                description="Esegue una ricerca web veloce in tempo reale.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "query": types.Schema(type=types.Type.STRING),
                        "max_risultati": types.Schema(type=types.Type.INTEGER),
                    },
                    required=["query"],
                ),
            ),
            types.FunctionDeclaration(
                name="gestisci_macro",
                description="Gestisce routine multi-app salvate: lista, salva, esegui, elimina.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "azione": types.Schema(type=types.Type.STRING),
                        "nome": types.Schema(type=types.Type.STRING),
                        "comandi": types.Schema(type=types.Type.STRING),
                    },
                    required=["azione"],
                ),
            ),
            types.FunctionDeclaration(
                name="scrolla_schermo",
                description="Scorre su o giù nella finestra attiva (PDF, web, codice).",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "direzione": types.Schema(type=types.Type.STRING),
                        "passi": types.Schema(type=types.Type.INTEGER),
                    },
                ),
            ),
            types.FunctionDeclaration(
                name="trascina_schermo",
                description="Trascina col mouse da (x1_norm, y1_norm) a (x2_norm, y2_norm) in coordinate 0..1000.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "x1_norm": types.Schema(type=types.Type.NUMBER),
                        "y1_norm": types.Schema(type=types.Type.NUMBER),
                        "x2_norm": types.Schema(type=types.Type.NUMBER),
                        "y2_norm": types.Schema(type=types.Type.NUMBER),
                    },
                    required=["x1_norm", "y1_norm", "x2_norm", "y2_norm"],
                ),
            ),
            types.FunctionDeclaration(
                name="leggi_ui_app",
                description="Legge bottoni, menu, tab e campi reali della finestra attiva via Windows UI Automation.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={"filtro": types.Schema(type=types.Type.STRING)},
                ),
            ),
            types.FunctionDeclaration(
                name="clicca_elemento",
                description="Trova un bottone, tab o menu per nome via Windows UI Automation e clicca al centro esatto.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "nome_elemento": types.Schema(type=types.Type.STRING),
                        "doppio": types.Schema(type=types.Type.BOOLEAN),
                    },
                    required=["nome_elemento"],
                ),
            ),
            types.FunctionDeclaration(
                name="cerca_file",
                description="Cerca file rapidamente su Desktop, Downloads e Documents per nome o estensione.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "query": types.Schema(type=types.Type.STRING),
                        "cartella": types.Schema(type=types.Type.STRING),
                        "max_risultati": types.Schema(type=types.Type.INTEGER),
                    },
                    required=["query"],
                ),
            ),
            types.FunctionDeclaration(
                name="cerca_nei_documenti",
                description="Ricerca locale istantanea SQLite FTS5 BM25 dentro PDF, DOCX, TXT, MD e CSV (anche formule).",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "query": types.Schema(type=types.Type.STRING),
                        "cartella": types.Schema(type=types.Type.STRING),
                        "max_risultati": types.Schema(type=types.Type.INTEGER),
                    },
                    required=["query"],
                ),
            ),
            types.FunctionDeclaration(
                name="esegui_comando",
                description="Esegue un comando PowerShell rapido (chiede sempre conferma all'utente).",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={"comando": types.Schema(type=types.Type.STRING)},
                    required=["comando"],
                ),
            ),
            types.FunctionDeclaration(
                name="cronologia_sessione",
                description="Mostra le ultime finestre/app usate in questa sessione (memoria breve solo RAM).",
                parameters=types.Schema(type=types.Type.OBJECT, properties={}),
            ),
            types.FunctionDeclaration(
                name="osserva_schermo",
                description="Attiva Watch Mode: osserva lo schermo a costo zero e avvisa appena cambia per verificare la condizione (o 'stop').",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={"condizione": types.Schema(type=types.Type.STRING)},
                    required=["condizione"],
                ),
            ),
            types.FunctionDeclaration(
                name="avvia_guida_interattiva",
                description="Attiva la Guida Passo-Passo Live: cerchia ogni step con evidenzia_schermo e avanza appena l'utente clicca.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={"obiettivo": types.Schema(type=types.Type.STRING)},
                    required=["obiettivo"],
                ),
            ),
            types.FunctionDeclaration(
                name="ferma_guida",
                description="Termina la Guida Passo-Passo Live quando l'obiettivo è completato.",
                parameters=types.Schema(type=types.Type.OBJECT, properties={}),
            ),
            types.FunctionDeclaration(
                name="scegli_monitor",
                description="Elenca i monitor (numero=0) o seleziona il monitor attivo (1, 2, ...).",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={"numero": types.Schema(type=types.Type.INTEGER)},
                ),
            ),
            types.FunctionDeclaration(
                name="leggi_documento",
                description="Legge testo da un file PDF, Word (.docx) o Excel (.xlsx) anche se chiuso.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "percorso": types.Schema(type=types.Type.STRING),
                        "max_chars": types.Schema(type=types.Type.INTEGER),
                    },
                    required=["percorso"],
                ),
            ),
            types.FunctionDeclaration(
                name="ragiona_profondo",
                description="Sistema 2 (Full-HD 1920px): per leggere formule matematiche/PDF e fare dimostrazioni complesse.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={"domanda": types.Schema(type=types.Type.STRING)},
                    required=["domanda"],
                ),
            ),
            types.FunctionDeclaration(
                name="annota_schermo",
                description="Scrive una nota/formula flottante stile Skydive direttamente sopra un punto preciso dello schermo (0..1000).",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "x_norm": types.Schema(type=types.Type.NUMBER),
                        "y_norm": types.Schema(type=types.Type.NUMBER),
                        "testo": types.Schema(type=types.Type.STRING),
                        "durata_sec": types.Schema(type=types.Type.INTEGER),
                        "colore": types.Schema(type=types.Type.STRING),
                        "ancora": types.Schema(type=types.Type.STRING),
                    },
                    required=["x_norm", "y_norm", "testo"],
                ),
            ),
            types.FunctionDeclaration(
                name="pulisci_annotazioni",
                description="Rimuove tutte le annotazioni flottanti dallo schermo.",
                parameters=types.Schema(type=types.Type.OBJECT, properties={}),
            ),
            types.FunctionDeclaration(
                name="mostra_numeri",
                description="Mostra badge numerati [1] [2] [3]... sopra i bottoni/link reali della finestra attiva.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={"filtro": types.Schema(type=types.Type.STRING)},
                ),
            ),
            types.FunctionDeclaration(
                name="nascondi_numeri",
                description="Nasconde l'overlay numerico sullo schermo.",
                parameters=types.Schema(type=types.Type.OBJECT, properties={}),
            ),
            types.FunctionDeclaration(
                name="clicca_numero",
                description="Clicca esattamente l'elemento numerato #N mostrato da `mostra_numeri`.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "numero": types.Schema(type=types.Type.INTEGER),
                        "doppio": types.Schema(type=types.Type.BOOLEAN),
                    },
                    required=["numero"],
                ),
            ),
            types.FunctionDeclaration(
                name="affianca_pdf",
                description="Apre e affianca due PDF/documenti fianco a fianco (sinistra e destra).",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "file_sinistra": types.Schema(type=types.Type.STRING),
                        "file_destra": types.Schema(type=types.Type.STRING),
                    },
                    required=["file_sinistra", "file_destra"],
                ),
            ),
        ]
    )
]

# Aggiunge automaticamente eventuali plugin community da ./plugins/*.py
try:
    import plugin_loader
    if getattr(win_tools, "PLUGIN_SPECS", None):
        GEMINI_TOOL_DECLS[0].function_declarations.extend(
            plugin_loader.to_gemini_declarations(win_tools.PLUGIN_SPECS, types)
        )
except Exception:
    pass


class GeminiLiveEngine:
    """Gestisce una sessione vocale + video live su thread asyncio dedicato con auto-reconnect."""

    def __init__(self, api_key: str, on_status=None, on_transcript=None, lang: str = "auto", profile: str = "generale", confirm_tool=None):
        self.api_key = api_key.strip()
        self.on_status = on_status or (lambda _s: None)
        self.on_transcript = on_transcript or (lambda _role, _t: None)
        self.system_prompt = build_system_prompt(lang, profile)
        self.confirm_tool = confirm_tool
        self._stop_evt = threading.Event()
        self._muted = False
        self._vision_enabled = True
        self._sys_audio_enabled = False
        self._text_q: queue.Queue[str] = queue.Queue()
        self._img_q: queue.Queue[bytes] = queue.Queue()
        self._thread = None
        self.running = False
        self.active_model = None

    def set_muted(self, muted: bool):
        self._muted = muted

    def set_vision_enabled(self, enabled: bool):
        self._vision_enabled = enabled

    def set_system_audio(self, enabled: bool):
        self._sys_audio_enabled = enabled

    def send_text(self, text: str):
        if self.running and text.strip():
            self._text_q.put(text.strip())

    def send_snip(self, jpeg_bytes: bytes, prompt: str):
        if self.running and jpeg_bytes:
            self._img_q.put(jpeg_bytes)
            if prompt:
                self._text_q.put(prompt)

    def start(self):
        if self.running:
            return
        self._stop_evt.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def interrupt_speech(self):
        """Immediately clears buffered Live audio so the user can interrupt mid-sentence."""
        if hasattr(self, "_manual_interrupt_evt"):
            self._manual_interrupt_evt.set()

    def stop(self):
        self._stop_evt.set()
        self.interrupt_speech()
        self.running = False

    def _run_loop(self):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._session_main())
        except Exception as e:
            self.on_status(f"Errore Gemini Live: {str(e)[:80]}")
        finally:
            self.running = False
            loop.close()

    async def _session_main(self):
        client = genai.Client(api_key=self.api_key, http_options={"api_version": "v1beta"})
        config = types.LiveConnectConfig(
            response_modalities=[types.Modality.AUDIO],
            system_instruction=types.Content(parts=[types.Part(text=self.system_prompt)]),
            tools=GEMINI_TOOL_DECLS,
            output_audio_transcription=types.AudioTranscriptionConfig(),
            realtime_input_config=types.RealtimeInputConfig(
                automatic_activity_detection=types.AutomaticActivityDetection(
                    disabled=False,
                    start_of_speech_sensitivity=types.StartSensitivity.START_SENSITIVITY_LOW,
                    end_of_speech_sensitivity=types.EndSensitivity.END_SENSITIVITY_HIGH,
                    prefix_padding_ms=120,
                    silence_duration_ms=550,
                )
            ),
        )

        # Auto-reconnect trasparente in caso di timeout WebSocket o caduta temporanea di rete
        backoff = 1.5
        while not self._stop_evt.is_set():
            last_err = None
            connected = False
            candidates = [self.active_model] if self.active_model else LIVE_MODEL_CANDIDATES
            for cand in candidates:
                if self._stop_evt.is_set():
                    return
                try:
                    self.on_status(f"Connessione Live ({cand.split('-')[1]})...")
                    async with client.aio.live.connect(model=cand, config=config) as session:
                        self.active_model = cand
                        self.running = True
                        connected = True
                        backoff = 1.5
                        self.on_status("Live attivo · Ti ascolto")
                        await self._drive_session(session)
                        break
                except Exception as e:
                    last_err = e
                    continue

            if self._stop_evt.is_set():
                return
            if not connected:
                self.active_model = None
                self.on_status(f"Riconnessione tra {int(backoff)}s... ({str(last_err)[:50]})")
            else:
                self.on_status("Sessione scaduta · Riconnessione automatica...")
            await asyncio.sleep(backoff)
            backoff = min(6.0, backoff * 1.5)

    async def _drive_session(self, session):
        in_q: asyncio.Queue[bytes] = asyncio.Queue(maxsize=80)
        spk_buf = bytearray()
        spk_lock = threading.Lock()
        barge_state = {"loud_frames": 0, "suppress_until": 0.0, "last_spk_ts": 0.0, "noise_floor": 0.006}
        pre_roll: collections.deque[bytes] = collections.deque(maxlen=10)  # ~320ms so first syllable is never clipped
        self._manual_interrupt_evt = threading.Event()
        loop = asyncio.get_running_loop()

        def _push_pcm(raw_pcm: bytes):
            try:
                loop.call_soon_threadsafe(in_q.put_nowait, raw_pcm)
            except Exception:
                pass

        def mic_cb(indata, _frames, _time_info, _status):
            if self._muted or self._stop_evt.is_set():
                return
            mono = indata[:, 0]
            now = time.monotonic()
            rms = float(np.sqrt(np.mean(mono * mono)))
            pcm = np.clip(mono * 32767.0, -32768, 32767).astype("<i2").tobytes()

            if self._manual_interrupt_evt.is_set():
                self._manual_interrupt_evt.clear()
                with spk_lock:
                    spk_buf.clear()
                barge_state["suppress_until"] = now + 0.35
                barge_state["loud_frames"] = 0
                self.on_status("Ti sento...")

            with spk_lock:
                is_speaking = len(spk_buf) > 0
            if is_speaking:
                barge_state["last_spk_ts"] = now
                pre_roll.append(pcm)
                # Adaptive barge-in: cuts speaker immediately when user speaks naturally over AtoMic
                # and flushes pre_roll so the very first word is transmitted intact!
                barge_thr = max(0.055, barge_state["noise_floor"] * 4.5)
                if rms > barge_thr:
                    barge_state["loud_frames"] += 1
                    if barge_state["loud_frames"] >= 2:
                        with spk_lock:
                            spk_buf.clear()
                        barge_state["suppress_until"] = now + 0.22
                        barge_state["loud_frames"] = 0
                        self.on_status("Ti sento...")
                        for chunk in list(pre_roll):
                            _push_pcm(chunk)
                        pre_roll.clear()
                        return
                    return
                barge_state["loud_frames"] = 0
                return
            elif (now - barge_state["last_spk_ts"]) < 0.16:
                pre_roll.append(pcm)
                return
            else:
                barge_state["loud_frames"] = 0
                if rms < 0.03:
                    barge_state["noise_floor"] = 0.96 * barge_state["noise_floor"] + 0.04 * rms
                pre_roll.append(pcm)

            _push_pcm(pcm)

        def spk_cb(outdata, frames, _time_info, _status):
            needed = frames * 2
            with spk_lock:
                avail = len(spk_buf)
                if avail >= needed:
                    raw = bytes(spk_buf[:needed])
                    del spk_buf[:needed]
                elif avail > 0:
                    raw = bytes(spk_buf) + b"\x00" * (needed - avail)
                    spk_buf.clear()
                else:
                    raw = None
            if raw is None:
                outdata.fill(0.0)
            else:
                outdata[:, 0] = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0

        async def send_audio():
            while not self._stop_evt.is_set():
                try:
                    pcm = await asyncio.wait_for(in_q.get(), timeout=0.2)
                    await session.send_realtime_input(
                        audio=types.Blob(data=pcm, mime_type="audio/pcm;rate=16000")
                    )
                except asyncio.TimeoutError:
                    continue
                except Exception:
                    break

        def sys_audio_worker():
            """Cattura l'audio di sistema Windows (WASAPI Loopback: YouTube, lezioni, Teams, Zoom)."""
            try:
                import pyaudiowpatch as pyaudio
            except Exception:
                return
            pa = None
            stream = None
            src_rate = 48000
            channels = 2
            try:
                while not self._stop_evt.is_set():
                    if not self._sys_audio_enabled:
                        if stream is not None:
                            try:
                                stream.stop_stream()
                                stream.close()
                            except Exception:
                                pass
                            stream = None
                        time.sleep(0.25)
                        continue

                    if stream is None:
                        if pa is None:
                            pa = pyaudio.PyAudio()
                        wasapi = pa.get_host_api_info_by_type(pyaudio.paWASAPI)
                        default_spk = pa.get_device_info_by_index(wasapi["defaultOutputDevice"])
                        lb = next(
                            (d for d in pa.get_loopback_device_info_generator() if default_spk["name"] in d["name"]),
                            None,
                        )
                        if not lb:
                            time.sleep(1.0)
                            continue
                        src_rate = int(lb["defaultSampleRate"])
                        channels = max(1, int(lb["maxInputChannels"]))
                        stream = pa.open(
                            format=pyaudio.paInt16,
                            channels=channels,
                            rate=src_rate,
                            frames_per_buffer=int(src_rate * 0.1),
                            input=True,
                            input_device_index=lb["index"],
                        )

                    raw = stream.read(int(src_rate * 0.1), exception_on_overflow=False)
                    # Anti-eco: evita di reinviare a Gemini la sua stessa voce mentre parla
                    with spk_lock:
                        if len(spk_buf) > 0:
                            continue
                    arr = np.frombuffer(raw, dtype="<i2").astype(np.float32)
                    if channels > 1:
                        arr = arr.reshape(-1, channels).mean(axis=1)
                    if np.max(np.abs(arr)) < 180.0:
                        continue
                    if src_rate != 16000:
                        n_out = int(round(len(arr) * 16000 / src_rate))
                        x_old = np.linspace(0.0, 1.0, len(arr), endpoint=False)
                        x_new = np.linspace(0.0, 1.0, n_out, endpoint=False)
                        arr = np.interp(x_new, x_old, arr)
                    pcm16 = np.clip(arr, -32768, 32767).astype("<i2").tobytes()
                    try:
                        loop.call_soon_threadsafe(in_q.put_nowait, pcm16)
                    except Exception:
                        pass
            except Exception:
                pass
            finally:
                if stream is not None:
                    try:
                        stream.stop_stream()
                        stream.close()
                    except Exception:
                        pass
                if pa is not None:
                    try:
                        pa.terminate()
                    except Exception:
                        pass

        sys_thread = threading.Thread(target=sys_audio_worker, daemon=True)
        sys_thread.start()

        async def send_screen_and_text():
            last_frame = 0.0
            while not self._stop_evt.is_set():
                # 1. Eventuali ritagli HD (Snip-to-Ask) inviati dall'utente
                while not self._img_q.empty():
                    snip_jpg = self._img_q.get_nowait()
                    await session.send_realtime_input(
                        video=types.Blob(data=snip_jpg, mime_type="image/jpeg")
                    )
                # 2. Eventuali messaggi di testo o prompt proattivi
                while not self._text_q.empty():
                    txt = self._text_q.get_nowait()
                    await session.send_realtime_input(text=txt)
                # 3. Un frame dello schermo ogni 2s (eseguito in thread separato per non bloccare mai l'audio!)
                now = time.monotonic()
                active_listening = (not self._muted) or self._sys_audio_enabled
                if self._vision_enabled and active_listening and (now - last_frame >= 2.0):
                    last_frame = now
                    try:
                        jpg, _, _ = await asyncio.to_thread(win_tools.capture_screen_jpeg, 1280, 72)
                        await session.send_realtime_input(
                            video=types.Blob(data=jpg, mime_type="image/jpeg")
                        )
                    except Exception:
                        pass
                await asyncio.sleep(0.12)

        async def recv_loop():
            buf_out_txt = []
            while not self._stop_evt.is_set():
                try:
                    async for resp in session.receive():
                        if self._stop_evt.is_set():
                            break
                        sc = getattr(resp, "server_content", None)
                        if sc:
                            if getattr(sc, "interrupted", False):
                                with spk_lock:
                                    spk_buf.clear()
                                buf_out_txt.clear()
                                self.on_status("Live attivo · Ti ascolto")
                            mt = getattr(sc, "model_turn", None)
                            if mt and mt.parts:
                                for part in mt.parts:
                                    if part.inline_data and part.inline_data.data:
                                        if time.monotonic() < barge_state["suppress_until"]:
                                            continue
                                        self.on_status("Parlo...")
                                        with spk_lock:
                                            spk_buf.extend(part.inline_data.data)
                            ot = getattr(sc, "output_transcription", None)
                            if ot and getattr(ot, "text", None):
                                buf_out_txt.append(ot.text)
                            if getattr(sc, "turn_complete", False):
                                if buf_out_txt:
                                    clean_out = " ".join("".join(buf_out_txt).split())
                                    if clean_out:
                                        self.on_transcript("AtoMic", clean_out)
                                    buf_out_txt.clear()
                                self.on_status("Live attivo · Ti ascolto")

                        tc = getattr(resp, "tool_call", None)
                        if tc and tc.function_calls:
                            f_resps = []
                            gui_acted = False
                            for fc in tc.function_calls:
                                self.on_status(f"Eseguo: {fc.name}...")
                                res = await asyncio.to_thread(
                                    win_tools.dispatch_tool,
                                    fc.name,
                                    dict(fc.args or {}),
                                    self.confirm_tool,
                                )
                                self.on_transcript("Azione", f"{fc.name} → {res[:180]}")
                                if fc.name in (
                                    "clicca_schermo", "clicca_elemento", "scrolla_schermo",
                                    "trascina_schermo", "porta_in_primo_piano", "apri_app_o_url",
                                    "disponi_finestra", "premi_tasti",
                                ):
                                    gui_acted = True
                                f_resps.append(
                                    types.FunctionResponse(
                                        id=fc.id,
                                        name=fc.name,
                                        response={"result": res[:3000]},
                                    )
                                )
                            # Verifica visiva immediata post-azione: invia uno screenshot nitido PRIMA che il modello risponda!
                            if gui_acted and self._vision_enabled:
                                await asyncio.sleep(0.35)
                                try:
                                    post_jpg, _, _ = await asyncio.to_thread(win_tools.capture_screen_jpeg, 1280, 76)
                                    await session.send_realtime_input(
                                        video=types.Blob(data=post_jpg, mime_type="image/jpeg")
                                    )
                                except Exception:
                                    pass
                            await session.send_tool_response(function_responses=f_resps)
                except Exception as e:
                    if not self._stop_evt.is_set():
                        self.on_status(f"Riconnessione Live... ({str(e)[:40]})")
                    break

        with sd.InputStream(samplerate=16000, channels=1, dtype="float32", blocksize=960, callback=mic_cb), \
             sd.OutputStream(samplerate=24000, channels=1, dtype="float32", blocksize=1200, callback=spk_cb):
            tasks = [
                asyncio.create_task(send_audio()),
                asyncio.create_task(send_screen_and_text()),
                asyncio.create_task(recv_loop()),
            ]
            while not self._stop_evt.is_set() and not any(t.done() for t in tasks):
                await asyncio.sleep(0.15)
            for t in tasks:
                t.cancel()
