"""
engine_gemini_omni.py — Motore principale VELOCE + INTELLIGENTE di AtoMic:
Usa `gemini-3-flash-preview` (v1beta, ~1.95s, gratuito su aistudio.google.com):
- Ascolta la voce nativamente (WAV con VAD locale tarato + pre-roll 480ms + normalizzazione)
- Vede lo schermo nitido (1280px JPEG)
- Intelligenza piena Gemini 3 (matematica, economia, codice, termini tecnici, tutti i 31 tool Windows)
- Verifica visiva automatica post-azione + evidenziazione schermo
- Voce neurale naturale italiana/inglese (`edge-tts` + Win32 MCI nativo, zero eco)
"""
import collections
import io
import queue
import threading
import time
import wave

import numpy as np
import sounddevice as sd
from google import genai
from google.genai import types

import win_tools
from engine_nvidia import build_system_prompt
from engine_nvidia_omni import GUI_TOOLS, speak_neural_sync, stop_neural_tts
from engine_gemini_live import GEMINI_TOOL_DECLS

GEMINI_OMNI_MODEL = "gemini-3-flash-preview"


def _pcm_to_wav_bytes(pcm_chunks: list[np.ndarray], samplerate: int = 16000) -> bytes:
    arr = np.concatenate(pcm_chunks).astype(np.float32)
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
    return buf.getvalue()


class GeminiOmniEngine:
    """Motore vocale + visivo + tool calling su Gemini 3 Flash (~1.95s/turno, gratuito)."""

    def __init__(
        self,
        api_key: str,
        model: str = GEMINI_OMNI_MODEL,
        on_status=None,
        on_transcript=None,
        lang: str = "auto",
        profile: str = "generale",
        confirm_tool=None,
    ):
        self.api_key = api_key.strip()
        self.model = model.strip() or GEMINI_OMNI_MODEL
        self.on_status = on_status or (lambda _s: None)
        self.on_transcript = on_transcript or (lambda _role, _t: None)
        self.lang = lang
        self.profile = profile
        self.system_prompt = build_system_prompt(lang, profile)
        self.confirm_tool = confirm_tool

        self.client = genai.Client(api_key=self.api_key, http_options={"api_version": "v1beta"})
        self._stop_evt = threading.Event()
        self._tts_interrupt = threading.Event()
        self._muted = False
        self._vision_enabled = True
        self._speaking = False
        self._busy = False
        self._last_spk_ts = 0.0
        self._turn_id = 0
        self.running = False
        self.history: list[types.Content] = []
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
            self._req_q.put(("text", text.strip(), None))

    def send_snip(self, jpeg_bytes: bytes, prompt: str):
        if jpeg_bytes:
            self.interrupt_speech()
            self._req_q.put(("snip", prompt, jpeg_bytes))

    def start(self):
        if self.running:
            return
        self._stop_evt.clear()
        self.running = True
        threading.Thread(target=self._vad_loop, daemon=True).start()
        threading.Thread(target=self._worker_loop, daemon=True).start()
        self.on_status("Gemini 3 Flash · Ti ascolto")

    def stop(self):
        self._stop_evt.set()
        self.interrupt_speech()
        self.running = False

    def _vad_loop(self):
        """VAD locale tarato (pre-roll 480ms, pausa naturale 1.55s, anti-eco)."""
        sr = 16000
        block = 960  # 60ms
        pre_roll = collections.deque(maxlen=8)
        recorded: list[np.ndarray] = []
        in_speech = False
        silent_frames = 0
        noise_floor = 0.006
        loud_barge = 0

        def cb(indata, _frames, _time_info, _status):
            nonlocal in_speech, silent_frames, noise_floor, loud_barge, recorded
            if self._stop_evt.is_set() or self._muted:
                in_speech = False
                recorded.clear()
                return
            mono = indata[:, 0].copy()
            rms = float(np.sqrt(np.mean(mono * mono)))
            now = time.monotonic()

            if self._speaking:
                self._last_spk_ts = now
                pre_roll.append(mono)
                barge_thr = max(0.042, noise_floor * 3.8)
                if rms > barge_thr:
                    loud_barge += 1
                    if loud_barge >= 2:
                        self.interrupt_speech()
                        loud_barge = 0
                        in_speech = True
                        silent_frames = 0
                        recorded = list(pre_roll)
                        self.on_status("Ti sento...")
                else:
                    loud_barge = 0
                return
            if (now - self._last_spk_ts) < 0.18 or self._busy:
                pre_roll.append(mono)
                return

            thresh = max(0.012, noise_floor * 2.2)
            if not in_speech:
                pre_roll.append(mono)
                if rms > thresh:
                    in_speech = True
                    silent_frames = 0
                    recorded = list(pre_roll)
                    self.on_status("Ti sento...")
                else:
                    noise_floor = 0.96 * noise_floor + 0.04 * min(rms, 0.03)
            else:
                recorded.append(mono)
                if rms < thresh * 0.55:
                    silent_frames += 1
                else:
                    silent_frames = 0

                if silent_frames >= 26 or len(recorded) >= 416:
                    in_speech = False
                    if len(recorded) >= 12:
                        wav_bytes = _pcm_to_wav_bytes(recorded, sr)
                        self._req_q.put(("audio", wav_bytes, None))
                    else:
                        self.on_status("Gemini 3 Flash · Ti ascolto")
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
                kind, data, extra_jpg = self._req_q.get(timeout=0.2)
            except queue.Empty:
                continue
            self._busy = True
            try:
                self._process_turn(kind, data, extra_jpg)
            except Exception as e:
                self.on_transcript("Azione", f"Errore Gemini 3: {str(e)[:120]}")
                self.on_status("Gemini 3 Flash · Ti ascolto")
            finally:
                self._busy = False

    def _process_turn(self, kind: str, data, extra_jpg: bytes = None):
        win_ctx = win_tools.quick_open_windows_summary()
        user_parts = []
        if kind == "audio":
            self.on_status("Ragiono (Gemini 3)...")
            user_parts.append(types.Part(text=f"[FINESTRE APERTE ORA: {win_ctx}]\nAscolta il messaggio vocale dell'utente, guarda lo schermo e agisci in UN solo passaggio usando i tool Windows."))
            user_parts.append(types.Part.from_bytes(data=data, mime_type="audio/wav"))
        else:
            self.on_status("Ragiono (Gemini 3)...")
            user_parts.append(types.Part(text=f"[FINESTRE APERTE ORA: {win_ctx}]\n{data}"))

        if extra_jpg:
            user_parts.append(types.Part.from_bytes(data=extra_jpg, mime_type="image/jpeg"))
        elif self._vision_enabled:
            try:
                jpg, _, _ = win_tools.capture_screen_jpeg(max_width=1280, quality=78)
                user_parts.append(types.Part.from_bytes(data=jpg, mime_type="image/jpeg"))
            except Exception:
                pass

        contents = list(self.history[-8:])
        contents.append(types.Content(role="user", parts=user_parts))

        cfg = types.GenerateContentConfig(
            system_instruction=self.system_prompt,
            tools=GEMINI_TOOL_DECLS,
            temperature=0.2,
        )

        final_answer = ""
        for _step in range(5):
            if self._stop_evt.is_set():
                return
            resp = self.client.models.generate_content(
                model=self.model,
                contents=contents,
                config=cfg,
            )
            cand = resp.candidates[0] if resp.candidates else None
            if not cand or not cand.content or not cand.content.parts:
                break

            model_content = cand.content
            fcs = [p.function_call for p in model_content.parts if p.function_call]
            if not fcs:
                texts = [p.text for p in model_content.parts if p.text]
                final_answer = " ".join(texts).strip()
                break

            contents.append(model_content)
            resp_parts = []
            gui_acted = False
            for fc in fcs:
                fname = fc.name
                fargs = dict(fc.args or {})
                self.on_status(f"Eseguo: {fname}...")
                res = win_tools.dispatch_tool(fname, fargs, confirm_cb=self.confirm_tool)
                self.on_transcript("Azione", f"{fname} → {str(res)[:180]}")
                if fname in GUI_TOOLS:
                    gui_acted = True
                resp_parts.append(
                    types.Part.from_function_response(
                        name=fname,
                        response={"result": str(res)[:3500]},
                    )
                )

            if gui_acted and self._vision_enabled:
                time.sleep(0.35)
                try:
                    post_jpg, _, _ = win_tools.capture_screen_jpeg(max_width=1280, quality=78)
                    resp_parts.append(types.Part.from_bytes(data=post_jpg, mime_type="image/jpeg"))
                except Exception:
                    pass

            contents.append(types.Content(role="user", parts=resp_parts))
            self.on_status("Ragiono (Gemini 3)...")

        if final_answer:
            if "NESSUN_AIUTO" in final_answer.upper():
                self.on_status("Gemini 3 Flash · Ti ascolto")
                return
            hist_user = str(data) if kind != "audio" else "(richiesta vocale)"
            self.history.append(types.Content(role="user", parts=[types.Part(text=hist_user)]))
            self.history.append(types.Content(role="model", parts=[types.Part(text=final_answer)]))
            self.on_transcript("AtoMic", final_answer)

            if not self._muted:
                self._tts_interrupt.clear()
                self._speaking = True
                self.on_status("Parlo...")
                try:
                    speak_neural_sync(final_answer, lang=self.lang, stop_evt=self._tts_interrupt)
                finally:
                    self._speaking = False
                    self._last_spk_ts = time.monotonic()

        self.on_status("Gemini 3 Flash · Ti ascolto")
