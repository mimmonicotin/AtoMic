"""
engine_nvidia_omni.py — Motore VOCE + VISIONE + RAGIONAMENTO 100% GRATUITO su NVIDIA NIM.
Usa `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning`:
- Ascolta la voce nativamente (WAV via `input_audio` con VAD locale continuo + pre-roll)
- Vede lo schermo in alta qualità (`image_url`)
- Ragiona (Chain-of-Thought nativo) e usa tutti i 31 tool Windows (con verifica visiva post-azione)
- Risponde con voce neurale naturale italiana/inglese (`edge-tts` + Win32 MCI nativo)
"""
import asyncio
import base64
import collections
import ctypes
import io
import json
import os
import queue
import re
import tempfile
import threading
import time
import wave

import numpy as np
import requests
import sounddevice as sd

import win_tools
import local_router
from engine_nvidia import NVIDIA_ENDPOINT, OPENAI_TOOLS, COMPACT_TOOLS, build_system_prompt

OMNI_MODEL = "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"
GUI_TOOLS = {
    "clicca_schermo", "clicca_elemento", "clicca_numero", "scrolla_schermo",
    "trascina_schermo", "porta_in_primo_piano", "apri_app_o_url",
    "disponi_finestra", "premi_tasti", "chiudi_scheda",
}


def _strip_old_images(messages: list[dict]):
    """Mantiene SOLO l'ultimo screenshot in `messages` per evitare accumulo base64 (più velocità e meno errori)."""
    for m in messages:
        content = m.get("content")
        if not isinstance(content, list):
            continue
        new_parts = []
        changed = False
        for p in content:
            if isinstance(p, dict) and p.get("type") == "image_url":
                new_parts.append({"type": "text", "text": "[screenshot precedente sostituito da quello più recente]"})
                changed = True
            else:
                new_parts.append(p)
        if changed:
            m["content"] = new_parts


def _compact_ui_snapshot(max_items: int = 35) -> str:
    """Ritorna in ~120ms titolo finestra attiva + elementi cliccabili reali via UIA daemon."""
    try:
        title, items = win_tools._query_uia_elements("")
        if not title:
            return ""
        if not items:
            return f"FINESTRA ORA: '{title}' (nessun elemento UIA rilevato)"
        lines = [f"FINESTRA ORA: '{title}' — ELEMENTI CLICCABILI:"]
        for it in items[:max_items]:
            nm = (it.get("name") or "").replace("\n", " ")[:48]
            lines.append(f"- [{it.get('type', '?')}] \"{nm}\" @ ({it.get('xn', 0)},{it.get('yn', 0)})")
        return "\n".join(lines)
    except Exception:
        return ""

_winmm = ctypes.windll.winmm
_mci_lock = threading.Lock()
_mci_alias = "atomic_tts"


def _mci(cmd: str) -> str:
    buf = ctypes.create_unicode_buffer(256)
    _winmm.mciSendStringW(cmd, buf, 255, 0)
    return buf.value


def stop_neural_tts():
    with _mci_lock:
        _mci(f"stop {_mci_alias}")
        _mci(f"close {_mci_alias}")
    win_tools.stop_speaking()


def _clean_for_speech(text: str) -> str:
    # Rimuove markdown pesante (asterischi, backtick, link) per una lettura vocale naturale
    t = re.sub(r"```.*?```", " ", text, flags=re.S)
    t = re.sub(r"[*_`#>]+", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t[:750]


def _synth_mp3(sentence: str, voice: str, out_path: str) -> bool:
    import edge_tts

    async def _gen():
        comm = edge_tts.Communicate(sentence, voice, rate="+8%")
        await comm.save(out_path)

    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(_gen())
        return os.path.exists(out_path) and os.path.getsize(out_path) > 100
    except Exception:
        return False
    finally:
        loop.close()


def speak_neural_sync(text: str, lang: str = "auto", stop_evt: threading.Event = None):
    """Streaming TTS frase-per-frase in pipeline (riproduce la 1ª frase mentre sintetizza la 2ª!)."""
    clean = _clean_for_speech(text)
    if not clean:
        return
    voice = "en-US-AndrewNeural" if lang == "en" else "it-IT-DiegoNeural"
    # Divide in frasi naturali per iniziare a parlare subito (~0.8-1.2s prima!)
    sentences = [s.strip() for s in re.split(r"(?<=[.!?;])\s+", clean) if s.strip()]
    if not sentences:
        return

    tmp_dir = tempfile.gettempdir()
    pid = os.getpid()
    ready_q: queue.Queue = queue.Queue()

    def _producer():
        for idx, sent in enumerate(sentences):
            if stop_evt and stop_evt.is_set():
                break
            path = os.path.join(tmp_dir, f"atomic_tts_{pid}_{idx % 3}.mp3")
            ok = _synth_mp3(sent, voice, path)
            ready_q.put((ok, path, sent))
        ready_q.put(None)

    threading.Thread(target=_producer, daemon=True).start()

    try:
        while True:
            if stop_evt and stop_evt.is_set():
                stop_neural_tts()
                return
            try:
                item = ready_q.get(timeout=0.04)
            except queue.Empty:
                continue
            if item is None:
                break
            ok, mp3_path, sent = item
            if not ok:
                if not (stop_evt and stop_evt.is_set()):
                    win_tools.speak_windows(sent)
                continue
            if stop_evt and stop_evt.is_set():
                stop_neural_tts()
                return
            with _mci_lock:
                _mci(f"close {_mci_alias}")
                _mci(f'open "{mp3_path}" type mpegvideo alias {_mci_alias}')
                _mci(f"play {_mci_alias}")
            while True:
                if stop_evt and stop_evt.is_set():
                    stop_neural_tts()
                    return
                with _mci_lock:
                    mode = _mci(f"status {_mci_alias} mode").strip().lower()
                if mode != "playing":
                    break
                time.sleep(0.02)
            with _mci_lock:
                _mci(f"close {_mci_alias}")
    except Exception:
        win_tools.speak_windows(clean)


def _pcm_to_wav_b64(pcm_chunks: list[np.ndarray], samplerate: int = 16000) -> str:
    arr = np.concatenate(pcm_chunks).astype(np.float32)
    # Normalizza dolcemente il volume vocale così Omni sente nitidamente anche da lontano
    peak = float(np.max(np.abs(arr))) if len(arr) else 0.0
    if peak > 0.004:
        gain = min(4.5, 0.78 / peak)
        arr = arr * gain
    pcm16 = np.clip(arr * 32767.0, -32768, 32767).astype("<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(samplerate)
        wf.writeframes(pcm16)
    return base64.b64encode(buf.getvalue()).decode("ascii")


class NvidiaOmniEngine:
    """Motore vocale + visivo + reasoning continuo 100% NVIDIA NIM (Nemotron-3 Omni 30B)."""

    def __init__(
        self,
        api_key: str,
        model: str = "openai/gpt-oss-120b",
        endpoint: str = "https://api.groq.com/openai/v1/chat/completions",
        supports_vision: bool = False,
        gm_key: str = "",
        groq_key: str = "",
        on_status=None,
        on_transcript=None,
        lang: str = "auto",
        profile: str = "generale",
        confirm_tool=None,
    ):
        self.api_key = api_key.strip()
        self.endpoint = endpoint.strip()
        self.supports_vision = supports_vision
        self.gm_key = (gm_key or "").strip()
        self.groq_key = (groq_key or "").strip()
        self.model = model.strip() or "openai/gpt-oss-120b"
        self.on_status = on_status or (lambda _s: None)
        self.on_transcript = on_transcript or (lambda _role, _t: None)
        self.lang = lang
        self.profile = profile
        self.system_prompt = build_system_prompt(lang, profile)
        self._http = requests.Session()
        self.confirm_tool = confirm_tool
        self._stt_client = None
        if self.gm_key:
            try:
                from google import genai
                self._stt_client = genai.Client(api_key=self.gm_key, http_options={"api_version": "v1beta"})
            except Exception:
                pass

        self._stop_evt = threading.Event()
        self._tts_interrupt = threading.Event()
        self._muted = False
        self._vision_enabled = True
        self._speaking = False
        self._busy = False
        self._last_spk_ts = 0.0
        self._turn_id = 0
        self.running = False
        self.history: list[dict] = []
        self._req_q: queue.Queue = queue.Queue()

    def set_muted(self, muted: bool):
        self._muted = muted
        if muted:
            self.interrupt_speech()

    def set_vision_enabled(self, enabled: bool):
        self._vision_enabled = enabled

    def set_profile(self, profile: str):
        self.profile = profile
        self.system_prompt = build_system_prompt(self.lang, profile)

    def interrupt_speech(self):
        self._turn_id += 1
        self._tts_interrupt.set()
        stop_neural_tts()
        self._speaking = False

    def send_text(self, text: str):
        if text and text.strip():
            self.interrupt_speech()
            self._req_q.put(("text", text.strip(), None, self._turn_id))

    def send_snip(self, jpeg_bytes: bytes, prompt: str):
        if jpeg_bytes:
            self.interrupt_speech()
            self._req_q.put(("snip", prompt, jpeg_bytes, self._turn_id))

    def start(self):
        if self.running:
            return
        self._stop_evt.clear()
        self.running = True
        threading.Thread(target=self._vad_loop, daemon=True).start()
        threading.Thread(target=self._worker_loop, daemon=True).start()
        self.on_status("NVIDIA Omni · Ti ascolto")

    def stop(self):
        self._stop_evt.set()
        self.interrupt_speech()
        self.running = False

    def _vad_loop(self):
        """Microfono continuo con VAD locale: cattura frasi complete con 300ms pre-roll e zero eco."""
        sr = 16000
        block = 960  # 60ms
        pre_roll = collections.deque(maxlen=8)  # ~480ms pre-roll (non taglia mai l'inizio frase)
        recorded: list[np.ndarray] = []
        in_speech = False
        silent_frames = 0
        noise_floor = 0.006
        loud_barge = 0
        busy_barge = 0

        def cb(indata, _frames, _time_info, _status):
            nonlocal in_speech, silent_frames, noise_floor, loud_barge, busy_barge, recorded
            if self._stop_evt.is_set() or self._muted:
                in_speech = False
                recorded.clear()
                return
            mono = indata[:, 0].copy()
            rms = float(np.sqrt(np.mean(mono * mono)))
            now = time.monotonic()

            # Barge-in istantaneo mentre parla: appena parli a voce normale (rms > max(0.038, noise_floor*3.8) per 2 frame ~120ms),
            # stacca subito la voce (lock-free -> MCI si ferma in <25ms sul proprio thread) E inizia a registrarti!
            if self._speaking:
                self._last_spk_ts = now
                pre_roll.append(mono)
                barge_thr = max(0.036, noise_floor * 3.6)
                if rms > barge_thr:
                    loud_barge += 1
                    if loud_barge >= 2:
                        self._turn_id += 1
                        self._tts_interrupt.set()
                        self._speaking = False
                        loud_barge = 0
                        in_speech = True
                        silent_frames = 0
                        recorded = list(pre_roll)
                        self.on_status("Ti sento...")
                else:
                    loud_barge = 0
                return

            thresh = max(0.015, noise_floor * 2.5)
            if not in_speech:
                pre_roll.append(mono)
                # Mentre è occupato (self._busy), richiedi 4 frame consecutivi (~250ms) di voce chiara
                # così un colpo di tosse o click del mouse non cancella mai una task multi-step in corso!
                if self._busy:
                    if rms > max(thresh, 0.045):
                        busy_barge += 1
                        if busy_barge >= 4:
                            self._turn_id += 1
                            busy_barge = 0
                            in_speech = True
                            silent_frames = 0
                            recorded = list(pre_roll)
                            self.on_status("Ti sento...")
                    else:
                        busy_barge = 0
                elif rms > thresh:
                    busy_barge = 0
                    in_speech = True
                    silent_frames = 0
                    recorded = list(pre_roll)
                    self.on_status("Ti sento...")
                else:
                    busy_barge = 0
                    noise_floor = 0.96 * noise_floor + 0.04 * min(rms, 0.03)
            else:
                recorded.append(mono)
                if rms < thresh * 0.55:
                    silent_frames += 1
                else:
                    silent_frames = 0

                # Fine frase dopo ~1.35s di silenzio (22 frame) oppure max 25s
                if silent_frames >= 22 or len(recorded) >= 416:
                    in_speech = False
                    if len(recorded) >= 10:
                        self._turn_id += 1
                        wav_b64 = _pcm_to_wav_b64(recorded, sr)
                        self._req_q.put(("audio", wav_b64, None, self._turn_id))
                    else:
                        self.on_status(f"{self.model.split('/')[-1]} · Ti ascolto")
                    recorded = []
                    silent_frames = 0

        try:
            with sd.InputStream(samplerate=sr, channels=1, dtype="float32", blocksize=block, callback=cb):
                while not self._stop_evt.is_set():
                    time.sleep(0.15)
        except Exception as e:
            self.on_status(f"Errore microfono: {str(e)[:45]}")

    def _worker_loop(self):
        while not self._stop_evt.is_set():
            try:
                kind, data, extra_jpg, tid = self._req_q.get(timeout=0.15)
            except queue.Empty:
                continue
            if tid != self._turn_id:
                continue
            threading.Thread(
                target=self._run_turn_guarded,
                args=(kind, data, extra_jpg, tid),
                daemon=True,
            ).start()

    def _run_turn_guarded(self, kind: str, data: str, extra_jpg: bytes, tid: int):
        self._busy = True
        try:
            self._process_turn(kind, data, extra_jpg, tid)
        except Exception as e:
            if tid == self._turn_id:
                self.on_transcript("Azione", f"Errore: {str(e)[:120]}")
                self.on_status(f"{self.model.split('/')[-1]} · Ti ascolto")
        finally:
            if tid == self._turn_id:
                self._busy = False

    def set_model(self, model: str, label: str = "", endpoint: str = None, api_key: str = None, supports_vision: bool = None):
        self.model = model.strip()
        if endpoint is not None:
            self.endpoint = endpoint.strip()
        if api_key is not None:
            self.api_key = api_key.strip()
        if supports_vision is not None:
            self.supports_vision = supports_vision
        self.on_status(f"{label or self.model.split('/')[-1]} · Ti ascolto")

    def _refine_transcript(self, text: str) -> str:
        """Correzione STT conservativa (stile Claude/Codex): stesso provider dell'engine, solo errori chiari, guard inclusive."""
        if not text or os.environ.get("ATOMIC_STT_REFINE", "1") == "0":
            return text
        try:
            import transcribe
            model = "openai/gpt-oss-120b" if "groq.com" in (self.endpoint or "") else self.model
            headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

            def llm_fn(prompt: str) -> str:
                r = self._http.post(
                    self.endpoint,
                    headers=headers,
                    json={
                        "model": model,
                        "messages": [
                            {"role": "system", "content": transcribe.SYSTEM},
                            {"role": "user", "content": prompt},
                        ],
                        "max_tokens": 200,
                        "temperature": 0,
                    },
                    timeout=8,
                )
                if r.status_code != 200:
                    return ""
                return (((r.json().get("choices") or [{}])[0].get("message") or {}).get("content")) or ""

            import postproc
            return transcribe.correct_transcript(text, llm_fn, vocab=postproc.load_vocab())
        except Exception:
            return text

    def _transcribe_wav_b64(self, wav_b64: str) -> str:
        """Trascrizione fulminea (~0.18s) via Groq whisper-large-v3-turbo (priorità 1), fallback Gemini."""
        wav_bytes = base64.b64decode(wav_b64)
        # 1. Priorità: Groq whisper-large-v3-turbo (gratis, 0.18s, zero 429, precisione top italiano/inglese)
        if self.groq_key:
            try:
                import postproc
                data = {
                    "model": "whisper-large-v3-turbo",
                    "response_format": "json",
                    "temperature": 0,
                    "prompt": postproc.whisper_prompt(),
                }
                if self.lang in ("it", "en"):
                    data["language"] = self.lang
                r = self._http.post(
                    "https://api.groq.com/openai/v1/audio/transcriptions",
                    headers={"Authorization": f"Bearer {self.groq_key}"},
                    files={"file": ("speech.wav", wav_bytes, "audio/wav")},
                    data=data,
                    timeout=10,
                )
                if r.status_code == 200:
                    txt = (r.json().get("text") or "").strip()
                    if txt:
                        return txt
            except Exception:
                pass

        # 2. Fallback: Gemini Transcribe / Flash
        if self._stt_client:
            try:
                import postproc
                from google.genai import types
                for stt_m in ("gemini-3.5-transcribe", "gemini-3-flash-preview"):
                    try:
                        resp = self._stt_client.models.generate_content(
                            model=stt_m,
                            contents=[
                                f"Trascrivi ESATTAMENTE ciò che dice l'utente (preserva sigle, numeri, nomi file ed estensioni come .pdf, .py, .xlsx). {postproc.whisper_prompt()} Restituisci SOLO la trascrizione.",
                                types.Part.from_bytes(data=wav_bytes, mime_type="audio/wav"),
                            ],
                        )
                        if resp and resp.text and resp.text.strip():
                            return resp.text.strip()
                    except Exception:
                        continue
            except Exception:
                pass
        return ""

    def _speak_short(self, text: str, tid: int):
        """Breve conferma vocale immediata per i comandi Fast-Path locali."""
        short = (text or "").splitlines()[0].strip()
        if len(short) > 90:
            short = short[:90].rsplit(" ", 1)[0]
        if not short:
            return
        self._tts_interrupt.clear()
        self._speaking = True
        try:
            speak_neural_sync(short, lang=self.lang, stop_evt=self._tts_interrupt)
        finally:
            self._speaking = False
            self._last_spk_ts = time.monotonic()

    def _process_turn(self, kind: str, data: str, extra_jpg: bytes = None, tid: int = 0):
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        short_name = self.model.split("/")[-1]
        win_ctx = win_tools.quick_open_windows_summary()
        user_parts = []
        spoken_text = ""

        if kind == "audio":
            if "omni" in self.model.lower():
                self.on_status(f"Ragiono ({short_name})...")
                user_parts.append({"type": "text", "text": f"[FINESTRE APERTE ORA: {win_ctx}]\nAscolta il messaggio vocale dell'utente, guarda lo schermo e agisci in UN solo passaggio."})
                user_parts.append({"type": "input_audio", "input_audio": {"data": data, "format": "wav"}})
            else:
                self.on_status("Trascrivo...")
                spoken_text = self._transcribe_wav_b64(data)
                spoken_text = self._refine_transcript(spoken_text)  # correzione conservativa (solo errori chiari)
                cleaned_low = re.sub(r"[^a-zà-ù0-9\s]", "", (spoken_text or "").lower()).strip()
                whisper_ghosts = {
                    "grazie a tutti", "grazie", "grazie per la visione", "grazie per lascolto",
                    "sottotitoli", "sottotitoli creati dalla comunita amaraorg", "amaraorg",
                    "thank you", "thank you for watching", "thanks for watching", "you", "bye",
                }
                if not spoken_text or len(cleaned_low) < 2 or cleaned_low in whisper_ghosts:
                    self.on_status(f"{short_name} · Ti ascolto")
                    return
                # Mostra sempre cosa ha capito davvero Whisper!
                self.on_transcript("Tu", spoken_text)
                # FAST-PATH LOCALE (0 ms, 0 API, 0 rate limit!)
                handled, local_res = local_router.try_local_command(spoken_text)
                if handled:
                    if local_res == "__SILENT__":
                        # Esecutore: l'azione è avvenuta, nessuna conferma parlata (solo transcript + status).
                        self.on_transcript("Azione", f"[Fast-Path] {spoken_text} ✓ fatto in silenzio")
                        self.on_status("⚡ Fatto")
                        return
                    self.on_transcript("Azione", f"[Fast-Path] {spoken_text} → {local_res[:160]}")
                    self.on_status(f"⚡ {local_res.splitlines()[0][:44]}")
                    if not self._muted and tid == self._turn_id:
                        self._speak_short(local_res, tid)
                    return
                self.on_status(f"Ragiono ({short_name})...")
                user_parts.append({"type": "text", "text": f"[FINESTRE APERTE ORA: {win_ctx}]\nRichiesta utente: {spoken_text}"})
        else:
            spoken_text = str(data)
            # FAST-PATH LOCALE anche da testo!
            if not extra_jpg:
                handled, local_res = local_router.try_local_command(spoken_text)
                if handled:
                    if local_res == "__SILENT__":
                        self.on_transcript("Azione", f"[Fast-Path] {spoken_text} ✓ fatto in silenzio")
                        self.on_status("⚡ Fatto")
                        return
                    self.on_transcript("Azione", f"[Fast-Path] {spoken_text} → {local_res[:160]}")
                    self.on_status(f"⚡ {local_res.splitlines()[0][:44]}")
                    if not self._muted and tid == self._turn_id:
                        self._speak_short(local_res, tid)
                    return
            self.on_status(f"Ragiono ({short_name})...")
            user_parts.append({"type": "text", "text": f"[FINESTRE APERTE ORA: {win_ctx}]\n{spoken_text}"})

        if extra_jpg and self.supports_vision:
            b64_img = base64.b64encode(extra_jpg).decode("ascii")
            user_parts.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_img}"}})
        elif extra_jpg and not self.supports_vision:
            # Su modelli Groq 120B (testo+tool ultra-veloci), passa il ritaglio HD al Sistema 2 visivo!
            vis_desc = win_tools.ragiona_profondo(spoken_text or "Descrivi e spiega con precisione questa immagine ritagliata.")
            user_parts.append({"type": "text", "text": f"\n[ANALISI VISIVA HD DEL RITAGLIO]:\n{vis_desc}"})
        elif self._vision_enabled and self.supports_vision:
            try:
                jpg, _, _ = win_tools.capture_screen_jpeg(max_width=1280, quality=76)
                b64_img = base64.b64encode(jpg).decode("ascii")
                user_parts.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_img}"}})
            except Exception:
                pass

        # Se non ci sono immagini/audio, usa stringa piatta (compatibilità 100% con Groq GPT-OSS-120B!)
        user_content = user_parts if (len(user_parts) > 1 or user_parts[0].get("type") != "text") else user_parts[0]["text"]

        messages = [{"role": "system", "content": self.system_prompt}]
        messages.extend(self.history[-4:])
        messages.append({"role": "user", "content": user_content})

        # Dynamic Tool Router: invia solo le 1-2 cassette di tool rilevanti per questo turno (più precisione, meno token!)
        try:
            import tool_router
            base_tools = COMPACT_TOOLS if "groq.com" in self.endpoint else OPENAI_TOOLS
            max_t = 12 if "groq.com" in self.endpoint else 16
            tools_payload = tool_router.filter_openai_tools(spoken_text, base_tools, max_tools=max_t)
        except Exception:
            tools_payload = COMPACT_TOOLS if "groq.com" in self.endpoint else OPENAI_TOOLS
        active_model = self.model
        final_answer = ""
        last_action_sig = ""
        repeat_count = 0
        max_steps = 10
        actions_log: list[str] = []

        for _step in range(max_steps):
            if self._stop_evt.is_set() or tid != self._turn_id:
                return
            payload = {
                "model": active_model,
                "messages": messages,
                "tools": tools_payload,
                "tool_choice": "auto",
                "temperature": 0.15,
                "max_tokens": 650,
            }
            resp = self._http.post(self.endpoint, headers=headers, json=payload, timeout=30)
            if self._stop_evt.is_set() or tid != self._turn_id:
                return
            if resp.status_code == 429 and "groq.com" in self.endpoint and active_model == "openai/gpt-oss-120b":
                active_model = "openai/gpt-oss-20b"
                payload["model"] = active_model
                resp = self._http.post(self.endpoint, headers=headers, json=payload, timeout=30)
            if resp.status_code != 200:
                if tid == self._turn_id:
                    self.on_transcript("Azione", f"HTTP {resp.status_code}: {resp.text[:140]}")
                    self.on_status(f"{short_name} · Errore temporaneo")
                return

            msg = resp.json()["choices"][0]["message"]
            tool_calls = msg.get("tool_calls") or []
            if not tool_calls:
                final_answer = (msg.get("content") or "").strip()
                break

            messages.append(msg)
            gui_acted = False
            start_mouse = win_tools.get_cursor_pos()
            for tc in tool_calls:
                # Takeover fisico: se l'utente muove il mouse (>50px) tra un'azione e l'altra, ferma subito!
                if gui_acted:
                    mx, my = win_tools.get_cursor_pos()
                    if abs(mx - start_mouse[0]) > 50 or abs(my - start_mouse[1]) > 50:
                        self.on_transcript("Azione", "Stop immediato: hai mosso il mouse.")
                        self.on_status(f"{short_name} · Hai il controllo")
                        return
                fname = tc["function"]["name"]
                raw_args = tc["function"].get("arguments") or "{}"
                try:
                    fargs = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                except Exception:
                    fargs = {}

                sig = f"{fname}:{json.dumps(fargs, sort_keys=True, ensure_ascii=False)}"
                if sig == last_action_sig and fname in GUI_TOOLS:
                    repeat_count += 1
                else:
                    last_action_sig = sig
                    repeat_count = 0

                self.on_status(f"Step {_step + 1}/{max_steps} · {fname}...")
                if repeat_count >= 2:
                    res = (
                        f"BLOCCO ANTI-LOOP: hai già eseguito '{fname}' con gli stessi identici argomenti "
                        "senza cambiare pagina. NON ripeterlo: usa un altro elemento dalla lista UIA, scorri o chiedi aiuto."
                    )
                else:
                    res = win_tools.dispatch_tool(fname, fargs, confirm_cb=self.confirm_tool)
                actions_log.append(f"{fname} -> {str(res)[:100]}")
                self.on_transcript("Azione", f"{fname} → {str(res)[:180]}")
                if fname in GUI_TOOLS:
                    gui_acted = True
                    start_mouse = win_tools.get_cursor_pos()
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "name": fname,
                    "content": str(res)[:1800],
                })

            # Verifica visiva + stato UIA aggiornato (mantieni SOLO l'ultimo screenshot in memoria!)
            if gui_acted:
                time.sleep(0.28)
                _strip_old_images(messages)
                ui_snap = _compact_ui_snapshot(max_items=35)
                note = (
                    f"Step {_step + 1}/{max_steps} completato. Controlla se hai raggiunto l'obiettivo "
                    "dell'utente prima di rispondere; altrimenti prosegui col prossimo passo preciso."
                )
                if ui_snap:
                    note = f"{note}\n{ui_snap}"
                if self._vision_enabled and self.supports_vision:
                    try:
                        post_jpg, _, _ = win_tools.capture_screen_jpeg(max_width=1280, quality=76)
                        b64_post = base64.b64encode(post_jpg).decode("ascii")
                        messages.append({
                            "role": "user",
                            "content": [
                                {"type": "text", "text": note},
                                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_post}"}},
                            ],
                        })
                    except Exception:
                        messages.append({"role": "user", "content": note})
                else:
                    messages.append({"role": "user", "content": note})

            self.on_status(f"Ragiono ({short_name})...")

        # Se esaurisce i 10 step senza risposta finale, mai uscire in silenzio!
        if not final_answer and actions_log and tid == self._turn_id and not self._stop_evt.is_set():
            final_answer = (
                f"Mi sono fermato dopo {max_steps} passaggi senza completare del tutto. "
                f"Ultima azione: {actions_log[-1]}. Dimmi se continuo o se vuoi prendere il controllo."
            )

        if final_answer and tid == self._turn_id:
            if "NESSUN_AIUTO" in final_answer.upper():
                self.on_status(f"{short_name} · Ti ascolto")
                return
            user_hist = spoken_text or "(richiesta vocale)"
            self.history.append({"role": "user", "content": user_hist})
            self.history.append({"role": "assistant", "content": final_answer})
            self.on_transcript("AtoMic", final_answer)

            if not self._muted and tid == self._turn_id:
                self._tts_interrupt.clear()
                self._speaking = True
                self.on_status("Parlo...")
                try:
                    speak_neural_sync(final_answer, lang=self.lang, stop_evt=self._tts_interrupt)
                finally:
                    self._speaking = False
                    self._last_spk_ts = time.monotonic()

        if tid == self._turn_id:
            self.on_status(f"{short_name} · Ti ascolto")
