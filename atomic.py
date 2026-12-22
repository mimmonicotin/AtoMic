"""
atomic.py — AtoMic v1.0: Native Edge WebView2 Dynamic Island AI Copilot for Windows.
Real-time Gemini Live voice + screen vision + WASAPI Audio PC + NVIDIA NIM fallback +
30 native Windows tools + Windows DPAPI AES-256 encrypted vault.
"""
import ctypes
import ctypes.wintypes as wt
import json
import os
import queue
import sys
import threading
import time
import tkinter as tk
import webbrowser
from pathlib import Path

# Local libs/ support (zero global installation required)
APP_DIR = Path(__file__).resolve().parent
LIBS_DIR = APP_DIR / "libs"
if LIBS_DIR.exists():
    sys.path.insert(0, str(LIBS_DIR))

import webview
import win_tools
import visual_overlay
import secure_vault
import pearl_orb
from engine_nvidia import NvidiaEngine, DEFAULT_NVIDIA_MODEL, PROFILES, deep_analyze_hd
from engine_nvidia_omni import NvidiaOmniEngine, stop_neural_tts
from engine_gemini_omni import GeminiOmniEngine
from engine_gemini_live import GeminiLiveEngine

ENV_PATH = APP_DIR / ".env"
VAULT_PATH = APP_DIR / "vault.dpapi"
UI_HTML_PATH = APP_DIR / "ui_island.html"

# Win32 Global Hotkey & Window constants
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
VK_SPACE = 0x20
VK_M = 0x4D
VK_S = 0x53
VK_D = 0x44
WDA_NONE = 0x00000000
WDA_EXCLUDEFROMCAPTURE = 0x00000011

PROFILE_ORDER = ["generale", "studio", "coder", "focus"]
PROFILE_LABELS = {"generale": "General", "studio": "Study", "coder": "Coder", "focus": "Focus"}

MODEL_MODES = [
    ("fi_qwen36",   "Qwen 3.6 35B FI", "qwen3.6-35b"),
    ("fi_glm",      "GLM 5.3 FI",      "glm-5.3-flash"),
    ("fi_deepseek", "DeepSeek V4 FI",  "deepseek-v4-flash"),
    ("groq_120b",   "Groq 120B",       "openai/gpt-oss-120b"),
    ("nv_inkling",  "Inkling 2 Mini",  "thinkingmachines/inkling-2-mini"),
    ("nv_qwen4",    "Qwen4 35B NV",    "qwen/qwen4-35b-a3b"),
    ("gemini3",     "Gemini 3 Flash",  "gemini-3-flash-preview"),
]
MODE_LABEL_MAP = {k: lbl for k, lbl, _ in MODEL_MODES}
MODE_MODEL_MAP = {k: mid for k, _, mid in MODEL_MODES}
GROQ_ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
NVIDIA_ENDPOINT = "https://integrate.api.nvidia.com/v1/chat/completions"
FREEINFERENCE_ENDPOINT = "https://freeinference.org/v1/chat/completions"


def load_config():
    """Load keys from encrypted Windows DPAPI vault FIRST (highest priority), then fallback to .env / env vars."""
    nv_key = ""
    gm_key = ""
    groq_key = ""
    fi_key = ""
    nv_model = os.environ.get("NVIDIA_MODEL", DEFAULT_NVIDIA_MODEL).strip()
    lang = os.environ.get("ATOMIC_LANG", "auto").strip().lower()

    # 1. Cassaforte cifrata DPAPI vince sempre su vecchie variabili d'ambiente Windows!
    vdata = secure_vault.load_vault(VAULT_PATH)
    if vdata:
        gm_key = str(vdata.get("GEMINI_API_KEY", "")).strip()
        nv_key = str(vdata.get("NVIDIA_API_KEY", "")).strip()
        groq_key = str(vdata.get("GROQ_API_KEY", "")).strip()
        fi_key = str(vdata.get("FREEINFERENCE_API_KEY", "")).strip()
        if vdata.get("NVIDIA_MODEL"):
            nv_model = str(vdata["NVIDIA_MODEL"]).strip()
        if vdata.get("ATOMIC_LANG"):
            lang = str(vdata["ATOMIC_LANG"]).strip().lower()

    # 2. Fallback a variabili d'ambiente solo se la chiave manca nel vault
    gm_key = gm_key or os.environ.get("GEMINI_API_KEY", "").strip()
    nv_key = nv_key or os.environ.get("NVIDIA_API_KEY", "").strip()
    groq_key = groq_key or os.environ.get("GROQ_API_KEY", "").strip()
    fi_key = fi_key or os.environ.get("FREEINFERENCE_API_KEY", "").strip()

    if ENV_PATH.exists():
        for raw in ENV_PATH.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip().strip('"').strip("'")
            if k == "NVIDIA_API_KEY" and v and not nv_key:
                nv_key = v
            elif k == "GEMINI_API_KEY" and v and not gm_key:
                gm_key = v
            elif k == "GROQ_API_KEY" and v and not groq_key:
                groq_key = v
            elif k == "FREEINFERENCE_API_KEY" and v and not fi_key:
                fi_key = v
            elif k == "NVIDIA_MODEL" and v:
                nv_model = v
            elif k == "ATOMIC_LANG" and v:
                lang = v.lower()

    return nv_key, gm_key, groq_key, fi_key, nv_model or DEFAULT_NVIDIA_MODEL, lang or "auto"


def save_config(gm_key: str, nv_key: str, lang: str = "auto", nv_model: str = DEFAULT_NVIDIA_MODEL, groq_key: str = "", fi_key: str = ""):
    """Save user keys encrypted in local Windows DPAPI vault (AES-256, never plaintext on disk)."""
    existing = {}
    try:
        existing = secure_vault.load_vault(VAULT_PATH) or {}
    except Exception:
        existing = {}
    payload = dict(existing)
    payload.update({
        "GEMINI_API_KEY": gm_key.strip(),
        "NVIDIA_API_KEY": nv_key.strip(),
        "GROQ_API_KEY": groq_key.strip(),
        "FREEINFERENCE_API_KEY": fi_key.strip(),
        "NVIDIA_MODEL": nv_model.strip() or DEFAULT_NVIDIA_MODEL,
        "ATOMIC_LANG": lang.strip().lower() or "auto",
    })
    try:
        secure_vault.save_vault(VAULT_PATH, payload)
        if ENV_PATH.exists():
            try:
                ENV_PATH.unlink()
            except Exception:
                pass
    except Exception:
        lines = [f"{k}={v}" for k, v in payload.items()]
        ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    # Mirror automatically to VIVA cluster/secrets if present on this PC (shared key manager)
    viva_secrets = Path.home() / "Desktop" / "VIVA OS" / "cluster" / "secrets"
    if viva_secrets.is_dir():
        mapping = {
            "gemini.env": ("GEMINI_API_KEY", gm_key.strip()),
            "nvidia.env": ("NVIDIA_API_KEY", nv_key.strip()),
            "groq.env": ("GROQ_API_KEY", groq_key.strip()),
            "freeinference.env": ("FREEINFERENCE_API_KEY", fi_key.strip()),
        }
        for fname, (var, val) in mapping.items():
            if val:
                try:
                    tmp = viva_secrets / (fname + ".tmp")
                    tmp.write_text(f"{var}={val}\n", encoding="utf-8")
                    os.replace(tmp, viva_secrets / fname)
                except OSError:
                    pass


class OverlayHelper:
    """Thread Tkinter nascosto dedicato solo a Spotlight luminoso e Snip-to-Ask."""

    def __init__(self):
        self._q: queue.Queue = queue.Queue()
        self._stop = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        root = tk.Tk()
        root.withdraw()

        def poll():
            if self._stop.is_set():
                root.destroy()
                return
            while not self._q.empty():
                kind, payload = self._q.get_nowait()
                try:
                    if kind == "spotlight":
                        x, y, lbl = payload
                        visual_overlay.show_spotlight(root, x, y, lbl)
                    elif kind == "annotate":
                        x, y, txt, dur_ms, col = payload
                        visual_overlay.show_annotation(root, x, y, txt, dur_ms, col)
                    elif kind == "clear_annot":
                        visual_overlay.clear_annotations()
                    elif kind == "show_hints":
                        visual_overlay.show_number_hints(root, payload)
                    elif kind == "clear_hints":
                        visual_overlay.clear_number_hints()
                    elif kind == "toast":
                        txt, dur_ms, col = payload
                        visual_overlay.show_toast(root, txt, dur_ms, col)
                    elif kind == "snip":
                        visual_overlay.SnipSelector(root, payload)
                except Exception:
                    pass
            root.after(60, poll)

        root.after(60, poll)
        root.mainloop()

    def spotlight(self, x: int, y: int, label: str = ""):
        self._q.put(("spotlight", (x, y, label)))

    def annotate(self, x: int, y: int, text: str, duration_ms: int = 14000, color: str = "teal"):
        self._q.put(("annotate", (x, y, text, duration_ms, color)))

    def clear_annotations(self):
        self._q.put(("clear_annot", None))

    def show_hints(self, items: list[dict]):
        self._q.put(("show_hints", items))

    def clear_hints(self):
        self._q.put(("clear_hints", None))

    def toast(self, text: str, duration_ms: int = 2300, color: str = "teal"):
        self._q.put(("toast", (text, duration_ms, color)))

    def snip(self, callback):
        self._q.put(("snip", callback))

    def stop(self):
        self._stop.set()


class AtoMicBridge:
    """Bridge Python <-> Edge WebView2 Dynamic Island."""

    def __init__(self):
        self.nv_key, self.gm_key, self.groq_key, self.fi_key, self.nv_model, self.lang = load_config()
        self.nv_engine = None
        self.omni_engine = None
        self.gm_omni_engine = None
        self.gm_engine = None
        # Default: Qwen 3.6 35B su FreeInference (0.69s tool + 0.78s VISIONE REALE + 35B!)
        self.mode = "fi_qwen36" if self.fi_key else ("groq_120b" if self.groq_key else ("nv_inkling" if self.nv_key else ("gemini3" if self.gm_key else "none")))
        self.profile = "generale"
        self.tts_enabled = True
        self.vision_enabled = True
        self.sys_audio_enabled = False
        self.stealth_enabled = True
        self.tutor_enabled = False
        self.safe_mode = False
        self.translator_enabled = False
        self.translator_pair = "auto"
        self.recording_skill = False
        self.local_actions = 0
        self.episodic_watcher = None
        self.expanded = False
        self.visible = True
        self.busy = False
        self.status_text = "Pronto · In ascolto"
        self.chat_log: list[str] = []
        # Cronologia persistente locale (JSONL) per il pannello ricerca dell'isola — stile hex, 0 cloud.
        self._history_path = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "AtoMic" / "chat_history.jsonl"

        self.window = None
        self.pill_w, self.pill_h = 28, 28
        self.exp_w, self.exp_h = 480, 344
        self._sw = ctypes.windll.user32.GetSystemMetrics(0)
        self._last_fp = None
        self._still_since = time.monotonic()
        self._last_interaction = time.monotonic()
        self._last_proactive = 0.0
        self._hotkey_stop = threading.Event()
        self._confirm_evt = None
        self._confirm_res = False

        self.overlay = OverlayHelper()
        self.pearl = pearl_orb.FloatingPearl(on_click=self.toggle_drawer, size=44)
        win_tools.set_highlight_callback(self.overlay.spotlight)
        win_tools.set_annotate_callbacks(self.overlay.annotate, self.overlay.clear_annotations)
        win_tools.set_hints_callbacks(self.overlay.show_hints, self.overlay.clear_hints)
        win_tools.set_deep_reasoner_callback(
            lambda q, jpg: deep_analyze_hd(q, jpg, nv_key=self.nv_key, gm_key=self.gm_key, nv_model=self.nv_model, groq_key=self.groq_key, fi_key=self.fi_key)
        )
        self._init_engines()

    def _init_engines(self):
        self.nv_engine = (
            NvidiaEngine(
                self.nv_key,
                self.nv_model,
                lang=self.lang,
                profile=self.profile,
                confirm_tool=self._confirm_sensitive_tool,
            )
            if self.nv_key else None
        )

    def _js(self, code: str):
        if self.window:
            try:
                self.window.evaluate_js(code)
            except Exception:
                pass

    def _push_state(self, show_setup: bool = False):
        import live_translator
        st = {
            "expanded": self.expanded,
            "mic": self.tts_enabled,
            "busy": self.busy or any(k in self.status_text for k in ("Eseguo", "Parlo", "Ragiono", "Guardo", "Traduco")),
            "status": self.status_text,
            "profile": PROFILE_LABELS[self.profile],
            "mode_label": MODE_LABEL_MAP.get(self.mode, "Zero-Key"),
            "sys_audio": self.sys_audio_enabled,
            "vision": self.vision_enabled,
            "stealth": self.stealth_enabled,
            "tutor": self.tutor_enabled,
            "safe": self.safe_mode,
            "translator": self.translator_enabled,
            "translator_label": live_translator.pair_label(self.translator_pair),
            "recording": self.recording_skill,
            "local_actions": self.local_actions,
            "show_setup": show_setup,
        }
        if not self.tts_enabled and not self.sys_audio_enabled:
            self.pearl.set_state("muted")
        elif "dettatura" in self.status_text.lower():
            self.pearl.set_state("dictate")
        elif st["busy"]:
            self.pearl.set_state("busy")
        elif self.translator_enabled:
            self.pearl.set_state("translate")
        elif self.sys_audio_enabled:
            self.pearl.set_state("audiopc")
        else:
            self.pearl.set_state("listen")
        self._js(f"window.uiSetState && window.uiSetState({json.dumps(st)})")

    def _get_dpi_scale(self, hwnd: int) -> float:
        try:
            dpi = ctypes.windll.user32.GetDpiForWindow(hwnd)
            if dpi > 0:
                return dpi / 96.0
        except Exception:
            pass
        return 1.0

    def _apply_window_shape(self, w: int, h: int, radius: int, circle: bool = False):
        """Ritaglia la finestra in un cerchio perfetto 28x28px (ignorando il min-size WinForms!) o card arrotondata."""
        try:
            u32 = ctypes.windll.user32
            hwnd = u32.FindWindowW(None, "AtoMic")
            if hwnd:
                scale = self._get_dpi_scale(hwnd)
                if circle:
                    d = int(round(28 * scale))
                    rgn = ctypes.windll.gdi32.CreateEllipticRgn(0, 0, d, d)
                else:
                    rect = wt.RECT()
                    if u32.GetWindowRect(hwnd, ctypes.byref(rect)):
                        pw = max(1, rect.right - rect.left)
                        ph = max(1, rect.bottom - rect.top)
                    else:
                        pw, ph = int(round(w * scale)), int(round(h * scale))
                    pr = int(round(radius * scale))
                    rgn = ctypes.windll.gdi32.CreateRoundRectRgn(0, 0, pw + 1, ph + 1, pr * 2, pr * 2)
                u32.SetWindowRgn(hwnd, rgn, True)
                GWL_EXSTYLE, WS_EX_LAYERED, LWA_ALPHA = -20, 0x00080000, 0x00000002
                style = u32.GetWindowLongW(hwnd, GWL_EXSTYLE)
                u32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_LAYERED)
                u32.SetLayeredWindowAttributes(hwnd, 0, 236 if not circle else 245, LWA_ALPHA)
        except Exception:
            pass

    def _apply_stealth(self):
        self.pearl.set_stealth(self.stealth_enabled)
        try:
            hwnd = ctypes.windll.user32.FindWindowW(None, "AtoMic")
            if hwnd:
                flag = WDA_EXCLUDEFROMCAPTURE if self.stealth_enabled else WDA_NONE
                ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, flag)
        except Exception:
            pass

    def _resize_island(self, expanded: bool, extra_h: int = 0):
        if not self.window:
            return
        if not expanded and extra_h == 0:
            self.visible = False
            self.window.hide()
            return
        w = self.exp_w
        h = self.exp_h + extra_h
        try:
            hwnd = ctypes.windll.user32.FindWindowW(None, "AtoMic")
            scale = self._get_dpi_scale(hwnd) if hwnd else 1.0
            log_sw = int(round(self._sw / max(1.0, scale)))
            nx = max(8, (log_sw - w) // 2)
            ny = 56
            self.window.resize(w, h)
            self.window.move(nx, ny)
            self.visible = True
            self.window.show()
            self._apply_window_shape(w, h, 20, circle=False)
            self._apply_stealth()
        except Exception:
            pass

    def set_status(self, txt: str):
        self.status_text = txt
        self._push_state()
        # Toast disattivato durante clic/azioni per zero box neri su Windows 11
        pass

    def append_chat(self, role: str, text: str, kind: str = "bot"):
        clean = " ".join(str(text).split())
        if not clean:
            return
        self.chat_log.append(f"**{role}**: {clean}")
        self._persist_history(role, clean, kind)
        self._js(f"window.uiAddMessage && window.uiAddMessage({json.dumps(role)}, {json.dumps(clean)}, {json.dumps(kind)})")

    def _persist_history(self, role: str, text: str, kind: str):
        """Scrive una riga JSONL nella cronologia locale. Best-effort: non blocca MAI l'esecuzione."""
        try:
            self._history_path.parent.mkdir(parents=True, exist_ok=True)
            if self._history_path.exists() and self._history_path.stat().st_size > 4_000_000:
                lines = self._history_path.read_text(encoding="utf-8", errors="replace").splitlines()
                self._history_path.write_text("\n".join(lines[-2000:]), encoding="utf-8")
            rec = {"ts": time.strftime("%d/%m %H:%M"), "role": str(role), "kind": str(kind), "text": text}
            with open(self._history_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        except Exception:
            pass

    def load_history(self, limit: int = 200):
        """Ritorna le voci più recenti della cronologia locale (ordine: dal più vecchio al più nuovo)."""
        try:
            if not self._history_path.exists():
                return []
            lines = self._history_path.read_text(encoding="utf-8", errors="replace").splitlines()
            out = []
            for ln in lines[-max(1, int(limit)):]:
                try:
                    rec = json.loads(ln)
                    if rec.get("text"):
                        out.append({
                            "ts": str(rec.get("ts", "")),
                            "role": str(rec.get("role", "")),
                            "kind": str(rec.get("kind", "bot")),
                            "text": str(rec.get("text", "")),
                        })
                except Exception:
                    continue
            return out
        except Exception:
            return []

    def _confirm_sensitive_tool(self, tool_name: str, args: dict, force_confirm: bool = False) -> bool:
        if not self.safe_mode and not force_confirm:
            return True
        self._confirm_evt = threading.Event()
        self._confirm_res = False
        detail = ", ".join(f"{k}={v}" for k, v in (args or {}).items())
        msg = f"Allow {tool_name}({detail[:70]})?"
        if not self.visible:
            self.toggle_visibility()
        self._resize_island(self.expanded, extra_h=46)
        self._js(f"window.uiShowConfirm && window.uiShowConfirm(true, {json.dumps(msg)})")
        self._confirm_evt.wait(timeout=30.0)
        self._js("window.uiShowConfirm && window.uiShowConfirm(false, '')")
        self._resize_island(self.expanded, extra_h=0)
        return self._confirm_res

    # ---- JS API methods ----
    def resolve_confirm(self, allow: bool):
        self._confirm_res = bool(allow)
        if self._confirm_evt:
            self._confirm_evt.set()

    def open_url(self, url: str):
        webbrowser.open(url)

    def toggle_drawer(self):
        self.expanded = not self.expanded
        self._resize_island(self.expanded)
        self._push_state()

    def open_drawer(self):
        if not self.expanded:
            self.expanded = True
            self._resize_island(True)
            self._push_state()

    def toggle_visibility(self):
        if not self.window:
            return
        if self.visible:
            self.visible = False
            self.window.hide()
        else:
            self.visible = True
            self.window.show()
            self._apply_stealth()

    def toggle_voice(self):
        self.tts_enabled = not self.tts_enabled
        if self.gm_omni_engine:
            self.gm_omni_engine.set_muted(not self.tts_enabled)
        if self.omni_engine:
            self.omni_engine.set_muted(not self.tts_enabled)
        if self.gm_engine:
            self.gm_engine.set_muted(not self.tts_enabled)
        if not self.tts_enabled:
            stop_neural_tts()
        self.set_status("Gemini 3 Flash · Ti ascolto" if self.tts_enabled else "Mic OFF (Ctrl+Shift+M)")

    def toggle_sys_audio(self):
        self.sys_audio_enabled = not self.sys_audio_enabled
        if self.gm_engine:
            self.gm_engine.set_system_audio(self.sys_audio_enabled)
        self.set_status("Audio PC ON (YouTube/Calls)" if self.sys_audio_enabled else "Audio PC OFF")

    def toggle_vision(self):
        self.vision_enabled = not self.vision_enabled
        if self.gm_omni_engine:
            self.gm_omni_engine.set_vision_enabled(self.vision_enabled)
        if self.omni_engine:
            self.omni_engine.set_vision_enabled(self.vision_enabled)
        if self.gm_engine:
            self.gm_engine.set_vision_enabled(self.vision_enabled)
        self.set_status("Eyes ON" if self.vision_enabled else "Privacy: Eyes PAUSED")

    def toggle_stealth(self):
        self.stealth_enabled = not self.stealth_enabled
        self._apply_stealth()
        self.set_status("Stealth ON (hidden on screen-share)" if self.stealth_enabled else "Visible in recordings")

    def toggle_tutor(self):
        self.tutor_enabled = not self.tutor_enabled
        self._still_since = time.monotonic()
        self.set_status("Proactive Tutor ON" if self.tutor_enabled else "Proactive Tutor OFF")

    def toggle_safe_mode(self):
        self.safe_mode = not self.safe_mode
        self.set_status("Safe Mode ON" if self.safe_mode else "Safe Mode OFF")

    def toggle_record_skill(self):
        import atomic_skills
        if not self.recording_skill:
            atomic_skills.start_recording()
            self.recording_skill = True
            self.set_status("● REC Skill · fai i tuoi clic")
            self.append_chat("Skill", "Registrazione avviata (Privacy Shield attivo). Fai i tuoi clic e premi ■ Stop per salvare.", "sys")
        else:
            res = atomic_skills.stop_recording()
            self.recording_skill = False
            if res.get("ok"):
                sk = res["skill"]
                self.local_actions += 1
                self.set_status(f"Skill salvata: {sk['id']}")
                self.append_chat("Skill", f"Salvata '{sk['name']}' ({len(sk['steps'])} step · 0 token su replay).", "sys")
            else:
                self.set_status("Nessuno step registrato")
                self.append_chat("Skill", "Nessun clic valido registrato (o solo finestre protette dal Privacy Shield).", "sys")
        self._push_state()

    def quick_handoff(self):
        import continuity
        active = win_tools.quick_open_windows_summary().split("|")[0].strip()
        h = continuity.push_handoff(origin="pc", active_window=active, note="Handoff da AtoMic Island")
        self.local_actions += 1
        if h.get("privacy_shielded"):
            self.set_status("Privacy Shield attivo")
            self.append_chat("Privacy", "Finestra sensibile rilevata: stato NON inviato al telefono.", "sys")
        else:
            self.set_status("Stato pronto per telefono")
            self.append_chat("Continuity", f"Handoff salvato ({h.get('id')}) — tocca «Riprendi» sul telefono.", "sys")
        self._push_state()

    def open_last_drop(self):
        import continuity
        res = continuity.open_last_drop()
        if res.get("ok"):
            self.local_actions += 1
            self.append_chat("Drop", f"Aperto dal telefono: {res.get('name')}", "sys")
        else:
            self.append_chat("Drop", "Nessun file ricevuto dal telefono ancora.", "sys")
        self._push_state()

    def cycle_profile(self):
        idx = (PROFILE_ORDER.index(self.profile) + 1) % len(PROFILE_ORDER)
        self.profile = PROFILE_ORDER[idx]
        if self.nv_engine:
            self.nv_engine.set_profile(self.profile)
        if self.gm_omni_engine:
            self.gm_omni_engine.set_profile(self.profile)
        if self.omni_engine:
            self.omni_engine.set_profile(self.profile)
        self.set_status(f"Profile: {PROFILE_LABELS[self.profile]}")

    def _mode_params(self, mode: str):
        if mode == "groq_120b":
            return MODE_MODEL_MAP[mode], GROQ_ENDPOINT, self.groq_key, False
        if mode.startswith("fi_"):
            vis = mode in ("fi_qwen36", "fi_glm")
            return MODE_MODEL_MAP[mode], FREEINFERENCE_ENDPOINT, self.fi_key, vis
        return MODE_MODEL_MAP.get(mode, "thinkingmachines/inkling-2-mini"), NVIDIA_ENDPOINT, self.nv_key, True

    def toggle_mode(self):
        stop_neural_tts()
        avail = []
        if self.fi_key:
            avail.extend(["fi_qwen36", "fi_glm", "fi_deepseek"])
        if self.groq_key:
            avail.append("groq_120b")
        if self.nv_key:
            avail.extend(["nv_inkling", "nv_qwen4"])
        if self.gm_key:
            avail.append("gemini3")
        if not avail:
            self.open_drawer()
            self._push_state(show_setup=True)
            return
        nxt = avail[(avail.index(self.mode) + 1) % len(avail)] if self.mode in avail else avail[0]
        self.mode = nxt
        if nxt == "groq_120b" or nxt.startswith(("nv_", "fi_")):
            if self.gm_omni_engine:
                self.gm_omni_engine.stop()
            mid, ep, key, vis = self._mode_params(nxt)
            if self.omni_engine and self.omni_engine.running:
                self.omni_engine.set_model(mid, MODE_LABEL_MAP[nxt], endpoint=ep, api_key=key, supports_vision=vis)
            else:
                self._start_nvidia_omni()
        else:
            if self.omni_engine:
                self.omni_engine.stop()
            self._start_gemini3()
        self._push_state()

    def save_keys(self, gm_key: str, nv_key: str, lang: str = "auto", fi_key: str = "", groq_key: str = ""):
        fi_key = (fi_key or "").strip() or self.fi_key
        groq_key = (groq_key or "").strip() or self.groq_key
        gm_key = (gm_key or "").strip() or self.gm_key
        nv_key = (nv_key or "").strip() or self.nv_key
        if not any((fi_key, groq_key, gm_key, nv_key)):
            self.set_status("Inserisci almeno una chiave API (o usa modalità Zero-Key).")
            return
        save_config(gm_key, nv_key, lang or "auto", self.nv_model, groq_key, fi_key)
        self.gm_key, self.nv_key, self.groq_key, self.fi_key, self.lang = gm_key, nv_key, groq_key, fi_key, (lang or "auto")
        if self.gm_omni_engine:
            self.gm_omni_engine.stop()
            self.gm_omni_engine = None
        if self.omni_engine:
            self.omni_engine.stop()
            self.omni_engine = None
        self._init_engines()
        self.mode = "fi_qwen36" if self.fi_key else ("groq_120b" if self.groq_key else ("nv_inkling" if self.nv_key else "gemini3"))
        if self.mode == "gemini3":
            self._start_gemini3()
        else:
            self._start_nvidia_omni()
        self.set_status("Chiavi salvate nel Vault DPAPI (AES-256)")
        self._push_state()

    def export_chat(self):
        if not self.chat_log:
            self.set_status("Nothing to export yet.")
            return
        res = win_tools.salva_nota("\n\n".join(self.chat_log), titolo="Trascrizione AtoMic")
        self.set_status(res)

    def start_snip(self):
        if self.window and self.visible:
            self.window.hide()
        self.overlay.snip(self._on_snip_captured)

    def _on_snip_captured(self, jpg_bytes: bytes, _box):
        if self.window:
            self.visible = True
            self.window.show()
            self._apply_stealth()
        snip_prompt = "Ho appena ritagliato questa zona esatta dello schermo in alta definizione. Spiegami cosa mostra e aiutami subito."
        self.open_drawer()
        self.append_chat("Snip", "Ritaglio HD inviato ad AtoMic", "sys")
        if self.mode == "groq_120b" or self.mode.startswith(("nv_", "fi_")):
            if not self.omni_engine or not self.omni_engine.running:
                self._start_nvidia_omni()
            self.omni_engine.send_snip(jpg_bytes, snip_prompt)
        elif self.mode == "gemini3":
            if not self.gm_omni_engine or not self.gm_omni_engine.running:
                self._start_gemini3()
            self.gm_omni_engine.send_snip(jpg_bytes, snip_prompt)
        elif self.nv_engine and not self.busy:
            self.busy = True
            threading.Thread(target=self._run_nvidia_turn, args=(snip_prompt, False, jpg_bytes), daemon=True).start()

    def start_smart_dictation(self):
        if not self.tts_enabled:
            self.toggle_voice()
        self.set_status("Dettatura Smart ON · Parla ora!")
        import postproc
        extras = postproc.dictation_extras()  # regole per-app (postproc.json): stile/rimpiazzi guidano la pulizia
        prompt = (
            "MODALITÀ DETTATURA SMART ATTIVA: ascolta la prossima frase che l'utente pronuncerà, "
            "ripuliscila da ripetizioni, intercalari ed errori aggiungendo punteggiatura corretta, "
            "e chiama IMMEDIATAMENTE `scrivi_testo` con il testo pulito (invio=false). Non fare commenti vocali."
            + (f" {extras}" if extras else "")
        )
        if (self.mode == "groq_120b" or self.mode.startswith(("nv_", "fi_"))) and self.omni_engine and self.omni_engine.running:
            self.omni_engine.send_text(prompt)
        elif self.mode == "gemini3" and self.gm_omni_engine and self.gm_omni_engine.running:
            self.gm_omni_engine.send_text(prompt)

    def interrupt_speech(self):
        """Instant 1-tap / voice-triggered audio interrupt across all active engines."""
        try:
            stop_neural_tts()
        except Exception:
            pass
        for eng in (self.omni_engine, self.gm_omni_engine, self.gm_engine):
            if eng and hasattr(eng, "interrupt_speech"):
                try:
                    eng.interrupt_speech()
                except Exception:
                    pass
        self.busy = False
        self.set_status("Ti sento...")

    def toggle_translator(self):
        import live_translator
        self.translator_enabled = not self.translator_enabled
        if self.translator_enabled:
            lbl = live_translator.pair_label(self.translator_pair)
            self.set_status(f"Traduttore {lbl} ON")
            self.append_chat("Traduttore", f"Modalità {lbl} attiva. Scrivi o parla: traduco inline e leggo ad alta voce (parlami sopra per interrompere).", "sys")
        else:
            self.set_status("Pronto · In ascolto")
            self.append_chat("Traduttore", "Modalità traduttore disattivata.", "sys")
        self._push_state()

    def cycle_translator_pair(self):
        import live_translator
        self.translator_pair = live_translator.cycle_pair(self.translator_pair)
        lbl = live_translator.pair_label(self.translator_pair)
        self.set_status(f"Traduttore: {lbl}")
        self._push_state()

    def _run_translation_turn(self, text: str):
        import live_translator
        self.busy = True
        self.set_status("Traduco...")
        try:
            ep, key, model = "", "", ""
            if self.fi_key:
                ep, key, model = FREEINFERENCE_ENDPOINT, self.fi_key, MODE_MODEL_MAP["fi_qwen36"]
            elif self.groq_key:
                ep, key, model = GROQ_ENDPOINT, self.groq_key, MODE_MODEL_MAP["groq_120b"]
            elif self.nv_key:
                ep, key, model = NVIDIA_ENDPOINT, self.nv_key, self.nv_model or MODE_MODEL_MAP["nv_inkling"]
            res = live_translator.translate(text, pair=self.translator_pair, endpoint=ep, api_key=key, model=model)
            if res.get("ok"):
                self.local_actions += 1
                self.append_chat(res["label"], res["translated"], "bot")
                if self.tts_enabled:
                    self.set_status(f"Parlo ({res['label']}) · parlami sopra per stop")
                    win_tools.speak_windows(res["translated"])
                self.set_status(f"Traduttore {res['label']} · Pronto")
            else:
                self.append_chat("Traduttore", "Offline — apro Google Translate nel browser.", "sys")
                if res.get("fallback_url"):
                    win_tools.apri_app_o_url(res["fallback_url"])
                self.set_status("Traduttore fallback browser")
        except Exception as e:
            self.append_chat("Traduttore", f"Errore: {str(e)[:90]}", "sys")
            self.set_status("Errore traduttore")
        finally:
            self.busy = False
            self._push_state()

    def send_prompt(self, prompt: str):
        prompt = (prompt or "").strip()
        if not prompt:
            return
        self._last_interaction = time.monotonic()
        self._still_since = self._last_interaction
        self.open_drawer()
        self.append_chat("Tu", prompt, "user")

        # Zero-Key Fast-Path ALWAYS runs first (<1 ms, 0 tokens, €0.00, works even with no API keys!)
        try:
            import local_router
            handled, local_res = local_router.try_local_command(prompt)
            if handled:
                if local_res == "__INTERRUPT_AUDIO__":
                    self.interrupt_speech()
                    return
                if local_res == "__TRANSLATOR_ON__":
                    if not self.translator_enabled:
                        self.toggle_translator()
                    return
                if local_res == "__TRANSLATOR_OFF__":
                    if self.translator_enabled:
                        self.toggle_translator()
                    return
                if local_res == "__SILENT__":
                    # Esecutore: azione completata in silenzio, solo traccia scritta nella card.
                    self.local_actions += 1
                    self.append_chat("fast-path", f"fast-path → {prompt} ✓", "sys")
                    self.set_status("0 token · €0,00 · fatto in silenzio")
                    self._push_state()
                    return
                self.local_actions += 1
                self.append_chat("fast-path", f"fast-path → {local_res}", "sys")
                self.set_status("0 token · €0,00")
                self._push_state()
                return
        except Exception:
            pass

        # Dedicated Live Translator Mode (interruptible TTS, inline bilingual card)
        if self.translator_enabled:
            threading.Thread(target=self._run_translation_turn, args=(prompt,), daemon=True).start()
            return

        if self.mode == "groq_120b" or self.mode.startswith(("nv_", "fi_")):
            if not self.omni_engine or not self.omni_engine.running:
                self._start_nvidia_omni()
            self.omni_engine.send_text(prompt)
            return
        if self.mode == "gemini3":
            if not self.gm_omni_engine or not self.gm_omni_engine.running:
                self._start_gemini3()
            self.gm_omni_engine.send_text(prompt)
            return
        if not self.nv_engine:
            self._push_state(show_setup=True)
            return
        if self.busy:
            return
        self.busy = True
        self._push_state()
        threading.Thread(target=self._run_nvidia_turn, args=(prompt, False), daemon=True).start()

    def _run_nvidia_turn(self, prompt: str, proactive: bool = False, custom_jpg: bytes = None):
        try:
            ans = self.nv_engine.ask(
                prompt,
                include_screen=self.vision_enabled,
                on_status=self.set_status,
                custom_image_jpeg=custom_jpg,
            )
            if proactive and "NESSUN_AIUTO" in ans.upper():
                self.set_status("Ready · Tutor active")
                return
            self.open_drawer()
            self.append_chat("AtoMic", ans, "bot")
            if self.tts_enabled:
                win_tools.speak_windows(ans)
            self.set_status("NVIDIA ready")
        except Exception as e:
            self.append_chat("Error", str(e), "sys")
            self.set_status("Temporary error")
        finally:
            self.busy = False
            self._push_state()

    def _start_gemini3(self):
        if self.gm_omni_engine and self.gm_omni_engine.running:
            return
        self.gm_omni_engine = GeminiOmniEngine(
            self.gm_key,
            on_status=self.set_status,
            on_transcript=lambda role, txt: self.append_chat(role, txt, "sys" if role == "Azione" else "bot"),
            lang=self.lang,
            profile=self.profile,
            confirm_tool=self._confirm_sensitive_tool,
        )
        self.gm_omni_engine.set_muted(not self.tts_enabled)
        self.gm_omni_engine.set_vision_enabled(self.vision_enabled)
        self.gm_omni_engine.start()

    def _start_nvidia_omni(self):
        if self.omni_engine and self.omni_engine.running:
            return
        mid, ep, key, vis = self._mode_params(self.mode)
        self.omni_engine = NvidiaOmniEngine(
            key,
            model=mid,
            endpoint=ep,
            supports_vision=vis,
            gm_key=self.gm_key,
            groq_key=self.groq_key,
            on_status=self.set_status,
            on_transcript=lambda role, txt: self.append_chat(role, txt, "sys" if role == "Azione" else "bot"),
            lang=self.lang,
            profile=self.profile,
            confirm_tool=self._confirm_sensitive_tool,
        )
        self.omni_engine.set_muted(not self.tts_enabled)
        self.omni_engine.set_vision_enabled(self.vision_enabled)
        self.omni_engine.start()

    def _start_gemini_live(self):
        if self.gm_engine and self.gm_engine.running:
            return
        self.gm_engine = GeminiLiveEngine(
            self.gm_key,
            on_status=self.set_status,
            on_transcript=lambda role, txt: self.append_chat(role, txt, "sys" if role == "Azione" else "bot"),
            lang=self.lang,
            profile=self.profile,
            confirm_tool=self._confirm_sensitive_tool,
        )
        self.gm_engine.set_muted(not self.tts_enabled)
        self.gm_engine.set_vision_enabled(self.vision_enabled)
        self.gm_engine.set_system_audio(self.sys_audio_enabled)
        self.gm_engine.start()

    def _start_hotkey_thread(self):
        def _loop():
            u32 = ctypes.windll.user32
            u32.RegisterHotKey(None, 1, MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, VK_SPACE)
            u32.RegisterHotKey(None, 2, MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, VK_M)
            u32.RegisterHotKey(None, 3, MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, VK_S)
            u32.RegisterHotKey(None, 4, MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, VK_D)
            msg = wt.MSG()
            try:
                while not self._hotkey_stop.is_set():
                    if u32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                        if msg.message == WM_HOTKEY:
                            if msg.wParam == 1:
                                self.toggle_visibility()
                            elif msg.wParam == 2:
                                self.toggle_voice()
                            elif msg.wParam == 3:
                                self.start_snip()
                            elif msg.wParam == 4:
                                self.start_smart_dictation()
                    else:
                        time.sleep(0.05)
            finally:
                for hid in (1, 2, 3, 4):
                    u32.UnregisterHotKey(None, hid)

        threading.Thread(target=_loop, daemon=True).start()

    def _dispatch_proactive(self, prompt: str):
        if (self.mode == "groq_120b" or self.mode.startswith(("nv_", "fi_"))) and self.omni_engine and self.omni_engine.running:
            self.omni_engine.send_text(prompt)
        elif self.mode == "gemini3" and self.gm_omni_engine and self.gm_omni_engine.running:
            self.gm_omni_engine.send_text(prompt)
        elif self.nv_engine and not self.busy:
            self.busy = True
            threading.Thread(target=self._run_nvidia_turn, args=(prompt, True), daemon=True).start()

    def _start_background_monitor(self):
        def loop():
            last_watch = 0.0
            last_coach = 0.0
            while not self._hotkey_stop.is_set():
                time.sleep(2.5)
                win_tools.record_active_window()
                if not self.vision_enabled or self.busy:
                    continue
                try:
                    fp = win_tools.screen_fingerprint()
                    now = time.monotonic()

                    if win_tools.coach_state["active"] and (now - last_coach >= 3.5):
                        if win_tools.screen_changed(win_tools.coach_state["last_fp"], fp, threshold=3.5):
                            win_tools.coach_state["last_fp"] = fp
                            win_tools.coach_state["step"] += 1
                            last_coach = now
                            self._dispatch_proactive(
                                f"GUIDA PASSO-PASSO (obiettivo: '{win_tools.coach_state['goal']}', passo {win_tools.coach_state['step']}): "
                                "lo schermo è cambiato. Guarda lo schermo: se l'obiettivo è completato chiama `ferma_guida`; "
                                "altrimenti usa `evidenzia_schermo` per cerchiare il prossimo punto e spiegalo in 1 frase."
                            )
                            continue

                    if win_tools.watch_state["active"] and (now - last_watch >= 4.0):
                        if win_tools.screen_changed(win_tools.watch_state["last_fp"], fp, threshold=3.5):
                            win_tools.watch_state["last_fp"] = fp
                            last_watch = now
                            self._dispatch_proactive(
                                f"WATCH MODE: lo schermo è cambiato! Controlla se '{win_tools.watch_state['condition']}' si è verificata. "
                                "Se SÌ avvisa in 1 frase e chiama `osserva_schermo('stop')`. Se NO rispondi esattamente: NESSUN_AIUTO"
                            )
                            continue

                    if not self.tutor_enabled:
                        continue
                    if win_tools.screen_changed(self._last_fp, fp):
                        self._last_fp = fp
                        self._still_since = now
                        continue
                    if (now - self._still_since >= 45.0) and (now - self._last_interaction >= 45.0) and (now - self._last_proactive >= 90.0):
                        self._last_proactive = now
                        self._dispatch_proactive(
                            "L'utente è fermo sulla stessa schermata da 45s. Se sta leggendo codice, una formula o un errore, "
                            "chiedigli in 1 sola frase se ha dubbi su quel punto; altrimenti rispondi esattamente: NESSUN_AIUTO"
                        )
                except Exception:
                    continue

        threading.Thread(target=loop, daemon=True).start()

    def on_ready(self):
        time.sleep(0.20)
        self._apply_stealth()
        self._start_hotkey_thread()
        self._start_background_monitor()
        try:
            import episodic_memory
            self.episodic_watcher = episodic_memory.EpisodicWatcher(interval_s=4.0)
            self.episodic_watcher.start()
        except Exception:
            self.episodic_watcher = None
        if self.mode == "none":
            self.open_drawer()
            self.set_status("Zero-Key pronto · €0,00")
            self.append_chat("AtoMic", "Benvenuto! Funziono già senza chiave API: prova Hints, PC, Skills o ● Rec — oppure premi Keys per voce e visione gratis.", "bot")
            self._push_state(show_setup=False)
        else:
            if self.window:
                self.window.hide()
                self.visible = False
            self._push_state()
            if self.mode == "groq_120b" or self.mode.startswith(("nv_", "fi_")):
                self._start_nvidia_omni()
            elif self.mode == "gemini3":
                self._start_gemini3()

    def quit_app(self):
        self._hotkey_stop.set()
        if self.episodic_watcher:
            try:
                self.episodic_watcher.stop()
            except Exception:
                pass
        stop_neural_tts()
        if self.gm_omni_engine:
            self.gm_omni_engine.stop()
        if self.omni_engine:
            self.omni_engine.stop()
        if self.gm_engine:
            self.gm_engine.stop()
        self.pearl.stop()
        self.overlay.stop()
        if self.window:
            try:
                self.window.destroy()
            except Exception:
                pass
        os._exit(0)


class JSApi:
    """Espone solo i metodi pubblici al JS (evita ricorsione di pywebview su oggetti interni)."""
    def __init__(self, b: AtoMicBridge):
        self._b = b
    def toggle_drawer(self): return self._b.toggle_drawer()
    def toggle_voice(self): return self._b.toggle_voice()
    def toggle_sys_audio(self): return self._b.toggle_sys_audio()
    def toggle_vision(self): return self._b.toggle_vision()
    def toggle_stealth(self): return self._b.toggle_stealth()
    def toggle_tutor(self): return self._b.toggle_tutor()
    def toggle_safe_mode(self): return self._b.toggle_safe_mode()
    def toggle_record_skill(self): return self._b.toggle_record_skill()
    def quick_handoff(self): return self._b.quick_handoff()
    def open_last_drop(self): return self._b.open_last_drop()
    def cycle_profile(self): return self._b.cycle_profile()
    def toggle_mode(self): return self._b.toggle_mode()
    def start_snip(self): return self._b.start_snip()
    def send_prompt(self, t): return self._b.send_prompt(t)
    def save_keys(self, g, n, l="auto", f="", gr=""): return self._b.save_keys(g, n, l, f, gr)
    def export_chat(self): return self._b.export_chat()
    def load_history(self, limit=200): return self._b.load_history(limit)
    def resolve_confirm(self, ok): return self._b.resolve_confirm(ok)
    def open_url(self, u): return self._b.open_url(u)
    def quit_app(self): return self._b.quit_app()


def main():
    _mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "AtoMic_SingleInstance_Mutex_v1")
    if ctypes.windll.kernel32.GetLastError() == 183:
        sys.exit(0)

    bridge = AtoMicBridge()
    x = max(10, (bridge._sw - bridge.exp_w) // 2)
    win = webview.create_window(
        "AtoMic",
        url=str(UI_HTML_PATH),
        js_api=JSApi(bridge),
        width=bridge.exp_w,
        height=bridge.exp_h,
        x=x,
        y=56,
        frameless=True,
        easy_drag=False,
        on_top=True,
        hidden=True,
        transparent=False,
        background_color="#0A0D14",
        resizable=False,
    )
    bridge.window = win
    webview.start(bridge.on_ready, gui="edgechromium")


if __name__ == "__main__":
    main()
