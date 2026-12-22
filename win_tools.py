"""
win_tools.py — Motore Windows nativo ultra-leggero (Win32 ctypes + mss + psutil).
Fornisce agli agenti AtoMic "occhi" (screenshot 15ms), "sistema" (finestre, processi
in background, file) e "mani" (clic DPI-aware, tastiera, scorciatoie).
"""
import base64
import ctypes
import ctypes.wintypes as wt
import difflib
import html
import io
import json
import os
import re
import subprocess
import threading
import time
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime
from pathlib import Path

import mss
import psutil
import requests
from PIL import Image

# Abilita DPI awareness per coordinate 100% esatte anche con scaling 125% / 150%
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

user32 = ctypes.windll.user32

# =========================================================================
# 1. CATTURA SCHERMO VELOCE MULTI-MONITOR (mss + PIL JPEG)
# =========================================================================
_active_monitor = 1


def _get_monitor_rect(sct) -> dict:
    idx = _active_monitor
    if idx < 1 or idx >= len(sct.monitors):
        idx = 1
    return sct.monitors[idx]


def scegli_monitor(numero: int = 0) -> str:
    """Se numero=0 elenca tutti i monitor collegati; altrimenti seleziona il monitor 1..N."""
    global _active_monitor
    with mss.mss() as sct:
        count = len(sct.monitors) - 1
        if not numero or int(numero) <= 0:
            lines = [f"Monitor collegati ({count}), attivo = Monitor {_active_monitor}:"]
            for i in range(1, len(sct.monitors)):
                m = sct.monitors[i]
                mark = " [ATTIVO]" if i == _active_monitor else ""
                lines.append(f"- Monitor {i}: {m['width']}x{m['height']} (x={m['left']}, y={m['top']}){mark}")
            return "\n".join(lines)
        n = int(numero)
        if 1 <= n <= count:
            _active_monitor = n
            m = sct.monitors[n]
            return f"Monitor attivo cambiato su Monitor {n} ({m['width']}x{m['height']})."
        return f"Monitor {n} non trovato (disponibili: 1..{count})."


def capture_screen_jpeg(max_width: int = 1280, quality: int = 72) -> tuple[bytes, int, int]:
    """Cattura il monitor attivo e restituisce (jpeg_bytes, screen_w, screen_h)."""
    with mss.mss() as sct:
        mon = _get_monitor_rect(sct)
        raw = sct.grab(mon)
        img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
        sw, sh = img.size
        if sw > max_width:
            ratio = max_width / sw
            img = img.resize((max_width, int(sh * ratio)), Image.Resampling.BILINEAR)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality, optimize=True)
        return buf.getvalue(), sw, sh


def screen_fingerprint() -> bytes:
    """Miniatura 32x18 in scala di grigi per rilevare se lo schermo è fermo."""
    with mss.mss() as sct:
        mon = _get_monitor_rect(sct)
        raw = sct.grab(mon)
        img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX").convert("L")
        img = img.resize((32, 18), Image.Resampling.BILINEAR)
        return img.tobytes()


def screen_changed(fp_a: bytes, fp_b: bytes, threshold: float = 3.0) -> bool:
    if not fp_a or not fp_b or len(fp_a) != len(fp_b):
        return True
    diff = sum(abs(a - b) for a, b in zip(fp_a, fp_b)) / len(fp_a)
    return diff > threshold


# =========================================================================
# 2. FINESTRE E PROCESSI WINDOWS (anche ridotti a icona / in background!)
# =========================================================================
def _enum_visible_windows():
    windows = []
    EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)

    def cb(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                title = buf.value.strip()
                if title:
                    pid = wt.DWORD()
                    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                    minimized = bool(user32.IsIconic(hwnd))
                    windows.append({
                        "hwnd": hwnd,
                        "pid": pid.value,
                        "title": title,
                        "minimized": minimized,
                    })
        return True

    user32.EnumWindows(EnumWindowsProc(cb), 0)
    return windows


def lista_app_e_processi(filtro: str = "") -> str:
    """Elenca finestre aperte (anche ridotte a icona) e principali processi utente in background."""
    f = (filtro or "").strip().lower()
    wins = _enum_visible_windows()
    pid_to_name = {}
    bg_procs = {}
    for p in psutil.process_iter(["pid", "name", "memory_info"]):
        try:
            name = p.info["name"] or ""
            pid = p.info["pid"]
            pid_to_name[pid] = name
            mem_mb = (p.info["memory_info"].rss / (1024 * 1024)) if p.info["memory_info"] else 0.0
            key = name.lower()
            if f and f not in key:
                continue
            if key not in bg_procs:
                bg_procs[key] = {"name": name, "count": 0, "mem_mb": 0.0, "pids": []}
            bg_procs[key]["count"] += 1
            bg_procs[key]["mem_mb"] += mem_mb
            bg_procs[key]["pids"].append(pid)
        except Exception:
            continue

    lines = ["=== FINESTRE APERTE ==="]
    win_hits = 0
    for w in wins:
        pname = pid_to_name.get(w["pid"], "?")
        if f and (f not in w["title"].lower() and f not in pname.lower()):
            continue
        state = " [RIDOTTA A ICONA]" if w["minimized"] else ""
        lines.append(f"- {w['title']}  (app: {pname}, PID: {w['pid']}){state}")
        win_hits += 1
    if win_hits == 0:
        lines.append("(nessuna finestra corrispondente)")

    lines.append("\n=== PROCESSI ATTIVI / BACKGROUND (ordinati per RAM) ===")
    top_procs = sorted(bg_procs.values(), key=lambda x: x["mem_mb"], reverse=True)[:30]
    for pr in top_procs:
        lines.append(f"- {pr['name']}  ({pr['count']} istanze, {pr['mem_mb']:.0f} MB, PID: {pr['pids'][:3]})")
    return "\n".join(lines)


# Alias comuni italiani/inglesi -> nomi eseguibili Windows
APP_ALIASES = {
    "stata": ["statase", "statamp", "stataic", "stata"],
    "powerpoint": ["powerpnt"],
    "word": ["winword"],
    "excel": ["excel"],
    "metatrader": ["terminal64", "terminal", "metatrader", "mt5", "mt4"],
    "chrome": ["chrome"],
    "edge": ["msedge"],
    "firefox": ["firefox"],
    "deskdive": ["deskdive"],
    "notepad": ["notepad"],
    "vscode": ["code"],
}


_BROWSER_PROCS = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe"}
_BROWSER_NAMES = {"chrome", "google chrome", "edge", "microsoft edge", "firefox", "brave", "opera", "vivaldi"}


def chiudi_scheda(titolo: str = "") -> str:
    """Chiude UNA singola scheda (tab) del browser senza chiudere le altre schede né il browser intero."""
    q = (titolo or "").strip()
    if not q:
        hwnd = user32.GetForegroundWindow()
        buf = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, buf, 256)
        title = buf.value.strip()
        if not title:
            return "Nessuna finestra attiva trovata per chiudere la scheda."
        premi_tasti("ctrl+w")
        return f"Chiusa la scheda attiva in '{title}' (altre schede lasciate aperte)."

    # Assicurati di interrogare una finestra browser se la finestra attiva è un'altra app
    hwnd = user32.GetForegroundWindow()
    buf = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(hwnd, buf, 256)
    cur_title = buf.value.strip()
    if not cur_title or cur_title.lower().startswith("atomic"):
        for bname in ("chrome", "edge", "firefox", "brave"):
            wins = [w for w in _enum_visible_windows() if bname in w["title"].lower() and not w["title"].lower().startswith("atomic")]
            if wins:
                porta_in_primo_piano(wins[0]["title"][:25], massimizza=False)
                time.sleep(0.12)
                break

    title, items = _query_uia_elements("")
    tabs = [it for it in items if it.get("type") == "TabItem"]
    if not tabs:
        return f"Nessuna scheda (TabItem) trovata in '{title or 'finestra attiva'}'. Non ho chiuso il browser."

    ql = q.lower()
    q_tokens = set(re.findall(r"[a-zà-ù0-9]+", ql))
    scored = []
    for it in tabs:
        nl = it["name"].lower()
        if ql in nl:
            scored.append((10.0, it))
            continue
        n_tokens = set(re.findall(r"[a-zà-ù0-9]+", nl))
        overlap = len(q_tokens & n_tokens)
        ratio = difflib.SequenceMatcher(None, ql, nl).ratio()
        if overlap > 0 or ratio >= 0.45:
            scored.append((overlap * 1.5 + ratio, it))

    if not scored:
        avail = ", ".join(f'"{t["name"][:40]}"' for t in tabs[:10])
        return f"Scheda '{q}' non trovata. NON ho chiuso il browser. Schede aperte: {avail}"

    scored.sort(key=lambda x: x[0], reverse=True)
    chosen = scored[0][1]
    x, y = int(chosen["x"]), int(chosen["y"])
    _glide_ai_cursor(x, y, click_ripple=False, duration_ms=90)
    user32.SetCursorPos(x, y)
    time.sleep(0.03)
    user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
    time.sleep(0.10)
    premi_tasti("ctrl+w")
    return f"Scheda '{chosen['name']}' chiusa (altre schede e browser lasciati aperti)."


def chiudi_app(nome_app: str) -> str:
    """Chiude tutte le finestre e i processi in background corrispondenti al nome indicato.
    Protezione browser: se 'nome_app' matcha solo il TITOLO di una scheda browser (es. 'esse3'),
    chiude SOLO quella scheda invece di uccidere tutto Chrome/Edge/Firefox."""
    q = (nome_app or "").strip().lower()
    if not q:
        return "Errore: specifica il nome dell'applicazione o del processo da chiudere."
    # Protezione processi critici di sistema
    protected = {"explorer.exe", "csrss.exe", "wininit.exe", "lsass.exe", "services.exe", "svchost.exe", "system", "dwm.exe"}
    targets = APP_ALIASES.get(q, [q])
    is_explicit_browser = q in _BROWSER_NAMES

    # Mappa finestre per match anche sul titolo
    win_pids = set()
    browser_title_match = False
    for w in _enum_visible_windows():
        tl = w["title"].lower()
        if any(t in tl for t in targets):
            try:
                pname = (psutil.Process(w["pid"]).name() or "").lower()
            except Exception:
                pname = ""
            if pname in _BROWSER_PROCS and not is_explicit_browser:
                browser_title_match = True
                continue
            win_pids.add(w["pid"])

    if browser_title_match and not win_pids:
        return chiudi_scheda(nome_app)

    killed = []
    for p in psutil.process_iter(["pid", "name"]):
        try:
            pname = (p.info["name"] or "").lower()
            if pname in protected or p.pid == os.getpid():
                continue
            if p.pid in win_pids or any(t in pname for t in targets):
                if pname in _BROWSER_PROCS and not is_explicit_browser:
                    continue
                p.terminate()
                killed.append(f"{p.info['name']} (PID {p.pid})")
        except Exception:
            continue

    if not killed:
        if not is_explicit_browser:
            res_tab = chiudi_scheda(nome_app)
            if res_tab.startswith("Scheda '"):
                return res_tab
        return f"Nessun processo o finestra trovato per '{nome_app}'."

    # Attendi 0.8s e forza kill se ancora vivo
    time.sleep(0.8)
    for p in psutil.process_iter(["pid", "name"]):
        try:
            pname = (p.info["name"] or "").lower()
            if pname in protected or p.pid == os.getpid():
                continue
            if p.pid in win_pids or any(t in pname for t in targets):
                if pname in _BROWSER_PROCS and not is_explicit_browser:
                    continue
                p.kill()
        except Exception:
            continue
    return f"Chiuso con successo: {', '.join(killed)}."


def quick_open_windows_summary() -> str:
    """Restituisce in ~3ms l'elenco compatto delle finestre aperte/minimizzate (per esecuzione 1-pass Zenit)."""
    try:
        wins = _enum_visible_windows()
        items = []
        for w in wins:
            t = w["title"]
            if not t or t.lower().startswith("atomic") or t in ("Program Manager", "Settings"):
                continue
            tag = " [minimizzata]" if w["minimized"] else ""
            items.append(f'"{t[:55]}"{tag}')
            if len(items) >= 12:
                break
        return " | ".join(items) if items else "nessuna finestra utente"
    except Exception:
        return ""


def _force_foreground(hwnd: int, massimizza: bool = False) -> bool:
    """Forza una finestra Windows in primo piano superando il focus-stealing lock di Windows 11."""
    try:
        SW_MAXIMIZE = 3
        SW_SHOW = 5
        SW_RESTORE = 9
        HWND_TOPMOST = -1
        HWND_NOTOPMOST = -2
        SWP_NOMOVE = 0x0002
        SWP_NOSIZE = 0x0001
        SWP_SHOWWINDOW = 0x0040
        VK_MENU = 0x12
        KEYEVENTF_KEYUP = 0x0002

        if massimizza:
            user32.ShowWindow(hwnd, SW_MAXIMIZE)
        elif user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE)
        else:
            user32.ShowWindow(hwnd, SW_SHOW)

        fg_hwnd = user32.GetForegroundWindow()
        cur_tid = ctypes.windll.kernel32.GetCurrentThreadId()
        fg_tid = user32.GetWindowThreadProcessId(fg_hwnd, None) if fg_hwnd else 0
        target_tid = user32.GetWindowThreadProcessId(hwnd, None)

        attached_fg = False
        attached_tgt = False
        try:
            if fg_tid and fg_tid != cur_tid:
                attached_fg = bool(user32.AttachThreadInput(cur_tid, fg_tid, True))
            if target_tid and target_tid != cur_tid:
                attached_tgt = bool(user32.AttachThreadInput(cur_tid, target_tid, True))
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
        finally:
            if attached_tgt:
                user32.AttachThreadInput(cur_tid, target_tid, False)
            if attached_fg:
                user32.AttachThreadInput(cur_tid, fg_tid, False)

        if user32.GetForegroundWindow() != hwnd:
            # Fallback Win11: tap Alt + z-order pulse topmost->notopmost
            user32.keybd_event(VK_MENU, 0, 0, 0)
            user32.keybd_event(VK_MENU, 0, KEYEVENTF_KEYUP, 0)
            user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
            user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)

        return user32.GetForegroundWindow() == hwnd
    except Exception:
        return False


def porta_in_primo_piano(titolo_o_app: str, massimizza: bool = False) -> str:
    """Ripristina e porta in primo piano una finestra aperta o ridotta a icona (opzionale: massimizza in 1 passo)."""
    q = (titolo_o_app or "").strip().lower()
    targets = APP_ALIASES.get(q, [q])
    wins = _enum_visible_windows()
    for w in wins:
        try:
            pname = psutil.Process(w["pid"]).name().lower()
        except Exception:
            pname = ""
        if any(t in w["title"].lower() or t in pname for t in targets):
            hwnd = w["hwnd"]
            ok = _force_foreground(hwnd, massimizza=massimizza)
            extra = " e massimizzata a schermo intero" if massimizza else ""
            if ok:
                return f"Finestra portata in primo piano{extra}: {w['title']}"
            return f"Finestra trovata ma Windows ha bloccato il focus{extra}: {w['title']}"
    return f"Nessuna finestra aperta trovata per '{titolo_o_app}'."


def apri_app_o_url(target: str) -> str:
    """Apre una o più app, file o URL (separati da ';'). I PDF/URL si aprono insieme come schede nella stessa finestra di Chrome."""
    raw = (target or "").strip()
    if not raw:
        return "Errore: target vuoto."
    items = [x.strip().strip('"') for x in raw.split(";") if x.strip()]
    chrome_exe = next(
        (p for p in (
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            str(Path.home() / r"AppData\Local\Google\Chrome\Application\chrome.exe"),
        ) if os.path.exists(p)),
        None,
    )
    opened = []
    pdf_or_urls = []
    others = []
    missing = []
    _DOC_EXTS = (".pdf", ".docx", ".xlsx", ".pptx", ".txt", ".md", ".csv", ".py", ".do")

    for it in items:
        low = it.lower()
        if low.startswith(("http://", "https://")):
            pdf_or_urls.append(it)
            continue
        looks_like_file = (
            any(low.endswith(ext) for ext in _DOC_EXTS)
            or ":\\" in it
            or ":/" in it
            or it.startswith("\\\\")
        )
        if looks_like_file:
            if os.path.exists(it):
                resolved = Path(it)
            else:
                want_name = Path(it).name or it
                cand = _resolve_single_file(want_name, prefer_docs=True)
                want_stem = re.sub(r"[\s_\-]+", "", Path(want_name).stem.lower())
                cand_stem = re.sub(r"[\s_\-]+", "", cand.stem.lower()) if cand else ""
                sim = difflib.SequenceMatcher(None, want_stem, cand_stem).ratio() if (want_stem and cand_stem) else 0.0
                resolved = cand if (cand and (want_stem in cand_stem or cand_stem in want_stem or sim >= 0.60)) else None
            if not resolved or not resolved.exists():
                missing.append(it)
                continue
            it = str(resolved)
            if it.lower().endswith(".pdf"):
                pdf_or_urls.append(it)
            else:
                others.append(it)
        else:
            others.append(it)

    if missing and not pdf_or_urls and not others:
        return f"Errore: file non trovato sul PC ({', '.join(missing)}). Non ho aperto pagine vuote; usa cerca_file."

    if pdf_or_urls and chrome_exe:
        try:
            subprocess.Popen([chrome_exe] + pdf_or_urls, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            opened.extend(pdf_or_urls)
            time.sleep(0.30)
            porta_in_primo_piano("chrome", massimizza=False)
        except Exception as e:
            return f"Errore apertura in Chrome: {e}"
    elif pdf_or_urls:
        others = pdf_or_urls + others

    for it in others:
        try:
            os.startfile(it)
            opened.append(it)
        except Exception as e:
            return f"Impossibile aprire '{it}': {e}"
    note_miss = f" (non trovati: {', '.join(missing)})" if missing else ""
    return f"Aperto: {', '.join(Path(x).name if os.path.exists(x) else x for x in opened)}{note_miss}."


# =========================================================================
# 3. LETTURA FILE LOCALI (per studiare codice/tesi insieme senza OCR!)
# =========================================================================
def leggi_file(percorso: str, riga_inizio: int = 1, num_righe: int = 120) -> str:
    """Legge righe di un file di testo (.do, .py, .md, .txt, .csv, .json) dal PC."""
    p = Path(os.path.expanduser(percorso))
    if not p.exists():
        return f"File non trovato: {p}"
    if p.is_dir():
        items = [x.name for x in sorted(p.iterdir())[:40]]
        return f"Cartella {p}:\n" + "\n".join(f"- {i}" for i in items)
    try:
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        start = max(1, int(riga_inizio))
        end = min(len(lines), start + int(num_righe) - 1)
        out = [f"File: {p} (righe {start}-{end} di {len(lines)})"]
        for idx in range(start, end + 1):
            out.append(f"{idx:4d}: {lines[idx - 1]}")
        return "\n".join(out)
    except Exception as e:
        return f"Errore lettura {p}: {e}"


# =========================================================================
# 4. CONTROLLO GUI (MOUSE + TASTIERA NATIVI WIN32, DPI-AWARE)
# =========================================================================
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_WHEEL = 0x0800


def scrolla_schermo(direzione: str = "giu", passi: int = 3) -> str:
    """Scorre delicatamente la rotella del mouse verso l'alto o verso il basso nella finestra attiva.
    passi=2..3 scorre un po' (circa 1/3 di pagina); passi=5..6 scorre mezza/una pagina.
    """
    d = (direzione or "giu").strip().lower()
    sign = 1 if d in ("su", "up", "alto", "+") else -1
    n = max(1, min(10, int(passi or 3)))
    # 75 unità per scatto invece di 120: scroll fluido e controllato (evita salti eccessivi su YouTube/web)
    delta = ctypes.c_uint32(sign * 75).value
    for _ in range(n):
        user32.mouse_event(MOUSEEVENTF_WHEEL, 0, 0, delta, 0)
        time.sleep(0.04)
    return f"Scroll controllato eseguito ({'su' if sign > 0 else 'giù'}, {n} tacche). Controlla ora lo schermo aggiornato."


def trascina_schermo(x1_norm: float, y1_norm: float, x2_norm: float, y2_norm: float) -> str:
    """Trascina con il tasto sinistro da (x1, y1) a (x2, y2) in coordinate normalizzate 0..1000."""
    sw = user32.GetSystemMetrics(0)
    sh = user32.GetSystemMetrics(1)
    x1 = max(0, min(sw - 1, int(round(x1_norm / 1000.0 * sw))))
    y1 = max(0, min(sh - 1, int(round(y1_norm / 1000.0 * sh))))
    x2 = max(0, min(sw - 1, int(round(x2_norm / 1000.0 * sw))))
    y2 = max(0, min(sh - 1, int(round(y2_norm / 1000.0 * sh))))
    user32.SetCursorPos(x1, y1)
    time.sleep(0.05)
    user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    steps = 12
    for i in range(1, steps + 1):
        xi = int(x1 + (x2 - x1) * i / steps)
        yi = int(y1 + (y2 - y1) * i / steps)
        user32.SetCursorPos(xi, yi)
        time.sleep(0.015)
    user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
    return f"Trascinamento completato da ({x1}, {y1}) a ({x2}, {y2})."


def _glide_ai_cursor(x: int, y: int, click_ripple: bool = False, duration_ms: int = 110):
    """Fa scivolare velocemente il cursore AI virtuale (UpdateLayeredWindow per-pixel alpha, ZERO box neri)."""
    try:
        import ai_cursor
        threading.Thread(
            target=ai_cursor.get_cursor().glide_to,
            args=(int(x), int(y), int(duration_ms), click_ripple),
            daemon=True,
        ).start()
    except Exception:
        pass


def clicca_schermo(x_norm: float, y_norm: float, doppio: bool = False, destro: bool = False) -> str:
    """Clicca alle coordinate normalizzate 0..1000 (0,0 = alto-sinistra; 1000,1000 = basso-destra)."""
    sw = user32.GetSystemMetrics(0)
    sh = user32.GetSystemMetrics(1)
    x = max(0, min(sw - 1, int(round(x_norm / 1000.0 * sw))))
    y = max(0, min(sh - 1, int(round(y_norm / 1000.0 * sh))))
    _glide_ai_cursor(x, y, click_ripple=False)
    user32.SetCursorPos(x, y)
    time.sleep(0.03)
    down = MOUSEEVENTF_RIGHTDOWN if destro else MOUSEEVENTF_LEFTDOWN
    up = MOUSEEVENTF_RIGHTUP if destro else MOUSEEVENTF_LEFTUP
    user32.mouse_event(down, 0, 0, 0, 0)
    user32.mouse_event(up, 0, 0, 0, 0)
    if doppio and not destro:
        time.sleep(0.07)
        user32.mouse_event(down, 0, 0, 0, 0)
        user32.mouse_event(up, 0, 0, 0, 0)
    time.sleep(0.25)
    after_buf = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(user32.GetForegroundWindow(), after_buf, 256)
    return f"Clic eseguito a ({x}, {y}) [norm {x_norm:.0f}, {y_norm:.0f}]. FINESTRA DOPO: '{after_buf.value.strip()}'."


def scrivi_testo(testo: str, invio: bool = False) -> str:
    """Digita testo nella finestra attiva usando la clipboard + Ctrl+V (veloce e gestisce accenti)."""
    try:
        subprocess.run(["clip"], input=testo.encode("utf-16-le"), check=True)
        VK_CONTROL, VK_V, VK_RETURN = 0x11, 0x56, 0x0D
        KEYEVENTF_KEYUP = 0x0002
        user32.keybd_event(VK_CONTROL, 0, 0, 0)
        user32.keybd_event(VK_V, 0, 0, 0)
        user32.keybd_event(VK_V, 0, KEYEVENTF_KEYUP, 0)
        user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)
        if invio:
            time.sleep(0.05)
            user32.keybd_event(VK_RETURN, 0, 0, 0)
            user32.keybd_event(VK_RETURN, 0, KEYEVENTF_KEYUP, 0)
        return f"Testo inserito ({len(testo)} caratteri)."
    except Exception as e:
        return f"Errore digitazione: {e}"


# =========================================================================
# 4B. APPUNTI (CLIPBOARD), SCORCIATOIE TASTIERA E MEDIA/VOLUME (WIN32 NATIVO)
# =========================================================================
CF_UNICODETEXT = 13
kernel32 = ctypes.windll.kernel32
kernel32.GlobalLock.argtypes = [wt.HGLOBAL]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [wt.HGLOBAL]
user32.GetClipboardData.argtypes = [wt.UINT]
user32.GetClipboardData.restype = wt.HGLOBAL


def leggi_appunti(max_chars: int = 4000) -> str:
    """Legge il testo attualmente presente negli appunti di Windows."""
    if not user32.OpenClipboard(0):
        return "Impossibile accedere agli appunti."
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return "Gli appunti non contengono testo."
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return "Impossibile leggere gli appunti."
        try:
            text = ctypes.wstring_at(ptr)
        finally:
            kernel32.GlobalUnlock(handle)
        if len(text) > max_chars:
            return text[:max_chars] + f"\n... [troncato, {len(text)} caratteri totali]"
        return text or "Appunti vuoti."
    except Exception as e:
        return f"Errore lettura appunti: {e}"
    finally:
        user32.CloseClipboard()


def copia_negli_appunti(testo: str) -> str:
    """Copia un testo negli appunti di Windows (pronto per Ctrl+V)."""
    try:
        subprocess.run(["clip"], input=(testo or "").encode("utf-16-le"), check=True)
        return f"Copiato negli appunti ({len(testo or '')} caratteri)."
    except Exception as e:
        return f"Errore copia negli appunti: {e}"


VK_MAP = {
    "ctrl": 0x11, "control": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B,
    "enter": 0x0D, "return": 0x0D, "invio": 0x0D, "tab": 0x09, "esc": 0x1B,
    "escape": 0x1B, "space": 0x20, "spazio": 0x20, "backspace": 0x08,
    "delete": 0x2E, "del": 0x2E, "canc": 0x2E, "up": 0x26, "down": 0x28,
    "left": 0x25, "right": 0x27, "home": 0x24, "end": 0x23,
    "pgup": 0x21, "pgdn": 0x22,
    "play_pause": 0xB3, "play": 0xB3, "pause": 0xB3, "pausa": 0xB3,
    "next_track": 0xB0, "next": 0xB0, "prev_track": 0xB1, "prev": 0xB1,
    "mute": 0xAD, "vol_up": 0xAF, "vol_down": 0xAE,
    "f1": 0x70, "f2": 0x71, "f3": 0x72, "f4": 0x73, "f5": 0x74, "f6": 0x75,
    "f7": 0x76, "f8": 0x77, "f9": 0x78, "f10": 0x79, "f11": 0x7A, "f12": 0x7B,
}


def premi_tasti(combinazione: str) -> str:
    """Invia una combinazione di tasti o tasto media (es. 'ctrl+z', 'alt+tab', 'play_pause', 'ctrl+w')."""
    raw = (combinazione or "").strip().lower()
    if not raw:
        return "Specificare una combinazione di tasti."
    parts = [p.strip() for p in raw.replace("-", "+").split("+") if p.strip()]
    vks = []
    for p in parts:
        if p in VK_MAP:
            vks.append(VK_MAP[p])
        elif len(p) == 1 and p.isalnum():
            vks.append(ord(p.upper()))
        else:
            return f"Tasto non riconosciuto: '{p}'."
    KEYEVENTF_KEYUP = 0x0002
    for vk in vks:
        user32.keybd_event(vk, 0, 0, 0)
        time.sleep(0.02)
    for vk in reversed(vks):
        user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(0.02)
    return f"Scorciatoia eseguita: {raw}"


def controlla_volume(azione: str, passi: int = 5) -> str:
    """Controlla il volume di Windows: azione = 'alza' | 'abbassa' | 'muto' (o 'up' | 'down' | 'mute')."""
    act = (azione or "").strip().lower()
    KEYEVENTF_KEYUP = 0x0002
    if act in ("muto", "mute", "toggle"):
        user32.keybd_event(0xAD, 0, 0, 0)
        user32.keybd_event(0xAD, 0, KEYEVENTF_KEYUP, 0)
        return "Volume mutato/riattivato."
    vk = 0xAF if act in ("alza", "up", "su", "piu", "+") else (0xAE if act in ("abbassa", "down", "giu", "meno", "-") else None)
    if vk is None:
        return "Azione volume non valida. Usa: alza, abbassa, muto."
    n = max(1, min(25, int(passi or 5)))
    for _ in range(n):
        user32.keybd_event(vk, 0, 0, 0)
        user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(0.015)
    return f"Volume {'alzato' if vk == 0xAF else 'abbassato'} di {n} tacche."


# =========================================================================
# 4C. WINDOW TILING, NOTE, STATO PC, RICERCA WEB, MACRO E SPOTLIGHT VISIVO
# =========================================================================
APP_DIR = Path(__file__).resolve().parent
NOTES_DIR = APP_DIR / "notes"
MACROS_FILE = APP_DIR / "macros.json"

_highlight_cb = None
_annotate_cb = None
_clear_annot_cb = None
_hints_cb = None
_clear_hints_cb = None
_last_ui_hints: dict[int, dict] = {}
_deep_reasoner_cb = None


def set_highlight_callback(cb):
    """Registra la callback UI per disegnare l'anello luminoso sullo schermo."""
    global _highlight_cb
    _highlight_cb = cb


def set_hints_callbacks(show_cb, clear_cb):
    """Registra le callback UI per l'overlay numerico [1] [2] [3]... stile Opensky / Vimium."""
    global _hints_cb, _clear_hints_cb
    _hints_cb = show_cb
    _clear_hints_cb = clear_cb


def get_cursor_pos() -> tuple[int, int]:
    """Restituisce la posizione corrente del mouse fisico (per takeover istantaneo)."""
    pt = wt.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return int(pt.x), int(pt.y)


def _resolve_single_file(query: str, prefer_docs: bool = False) -> Path | None:
    """Risolve un percorso o nome file (anche fuzzy, es. 'pset 1' o 'ps71') al file reale più vicino."""
    raw = (query or "").strip().strip('"')
    if not raw:
        return None
    p = Path(raw)
    if p.exists() and p.is_file():
        return p
    txt = cerca_file(raw, "tutte", 8)
    cands = []
    for line in txt.splitlines():
        if line.startswith("- "):
            cand = Path(line[2:].strip())
            if cand.exists() and cand.is_file():
                cands.append(cand)
    if not cands:
        return None
    if prefer_docs:
        doc = next((c for c in cands if c.suffix.lower() in (".pdf", ".docx", ".xlsx")), None)
        if doc:
            return doc
    return cands[0]


def affianca_pdf(file_sinistra: str, file_destra: str) -> str:
    """Apre due PDF/documenti fianco a fianco (sinistra e destra dello schermo) e restituisce un breve riassunto di entrambi."""
    p_left = _resolve_single_file(file_sinistra, prefer_docs=True)
    p_right = _resolve_single_file(file_destra, prefer_docs=True)
    if not p_left or not p_right:
        return f"Non trovati: sinistra={p_left or file_sinistra}, destra={p_right or file_destra}."

    chrome_exe = next(
        (c for c in (
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            str(Path.home() / r"AppData\Local\Google\Chrome\Application\chrome.exe"),
        ) if os.path.exists(c)),
        None,
    )
    l, t, r, b = _get_work_area()
    hw = (r - l) // 2
    h = b - t

    try:
        if chrome_exe:
            subprocess.Popen([chrome_exe, "--new-window", str(p_left)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(0.55)
            subprocess.Popen([chrome_exe, "--new-window", str(p_right)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(0.85)
            wins = _enum_visible_windows()
            wl = next((w for w in wins if p_left.stem.lower()[:12] in w["title"].lower()), None)
            wr = next((w for w in wins if p_right.stem.lower()[:12] in w["title"].lower()), None)
            if wl:
                user32.ShowWindow(wl["hwnd"], 9)  # SW_RESTORE (obbligatorio prima di MoveWindow se massimizzata!)
                user32.MoveWindow(wl["hwnd"], l, t, hw, h, True)
                _force_foreground(wl["hwnd"], massimizza=False)
            if wr:
                user32.ShowWindow(wr["hwnd"], 9)
                user32.MoveWindow(wr["hwnd"], l + hw, t, hw, h, True)
                _force_foreground(wr["hwnd"], massimizza=False)
        else:
            os.startfile(str(p_left))
            os.startfile(str(p_right))
    except Exception as e:
        return f"Errore affiancamento PDF: {e}"

    return (
        f"Affiancati: SINISTRA={p_left.name} | DESTRA={p_right.name}.\n"
        f"Usa `leggi_documento` se vuoi leggere il contenuto esatto di entrambi."
    )


def mostra_numeri(filtro: str = "") -> str:
    """Etichetta gli elementi interattivi della finestra attiva con numeri [1] [2] [3]... per clic al 100% esatti."""
    global _last_ui_hints
    title, items = _query_uia_elements(filtro)
    if not items:
        return f"Nessun elemento interattivo trovato in '{title or 'finestra attiva'}'."
    shown = items[:40]
    _last_ui_hints = {i: it for i, it in enumerate(shown, 1)}
    if _hints_cb:
        try:
            _hints_cb(shown)
        except Exception:
            pass
    return f"Mostrati {len(shown)} numeri su '{title}'. Dì 'clicca N' per premere l'elemento esatto!"


def nascondi_numeri() -> str:
    """Nasconde l'overlay numerico sullo schermo."""
    if _clear_hints_cb:
        try:
            _clear_hints_cb()
        except Exception:
            pass
    return "Overlay numerico nascosto."


def clicca_numero(numero: int, doppio: bool = False) -> str:
    """Clicca esattamente al centro dell'elemento numerato #N mostrato da `mostra_numeri` (veloce, zero box neri)."""
    n = int(numero)
    item = _last_ui_hints.get(n)
    if not item:
        return f"Numero {n} non trovato. Dì prima 'mostra numeri'."
    x, y = int(item["x"]), int(item["y"])
    name = item.get("name", f"elemento {n}")
    nascondi_numeri()
    _glide_ai_cursor(x, y, click_ripple=False)
    user32.SetCursorPos(x, y)
    time.sleep(0.03)
    user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
    if doppio:
        time.sleep(0.07)
        user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
        user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
    return f"Cliccato [{n}] \"{name}\" a ({x}, {y})."


def set_annotate_callbacks(annot_cb, clear_cb):
    """Registra le callback UI per scrivere annotazioni flottanti stile Skydive sullo schermo."""
    global _annotate_cb, _clear_annot_cb
    _annotate_cb = annot_cb
    _clear_annot_cb = clear_cb


def annota_schermo(x_norm: float, y_norm: float, testo: str, durata_sec: int = 14, colore: str = "teal", ancora: str = "") -> str:
    """Scrive una spiegazione/formula flottante stile Skydive direttamente in un punto preciso dello schermo (0..1000).
    Se `ancora` è specificato, cerca la posizione reale del testo/bottone via UI Automation (Auto-Grounding!).
    """
    sw = user32.GetSystemMetrics(0)
    sh = user32.GetSystemMetrics(1)
    x = max(0, min(sw - 1, int(round(x_norm / 1000.0 * sw))))
    y = max(0, min(sh - 1, int(round(y_norm / 1000.0 * sh))))
    grounded = ""
    if ancora and ancora.strip():
        _t, els = _query_uia_elements(ancora.strip())
        if els:
            x, y = int(els[0]["x"]) + 18, int(els[0]["y"])
            grounded = f" [ancorato a '{els[0]['name'][:28]}']"
    _glide_ai_cursor(x, y, click_ripple=False)
    dur = max(4, min(30, int(durata_sec or 14))) * 1000
    if _annotate_cb:
        try:
            _annotate_cb(x, y, (testo or "").strip(), dur, (colore or "teal").strip())
            return f"Annotazione scritta sullo schermo a ({x}, {y}){grounded}: '{testo[:50]}'."
        except Exception as e:
            return f"Errore annotazione: {e}"
    return f"Annotazione preparata{grounded}: {testo[:50]}"


def pulisci_annotazioni() -> str:
    """Rimuove subito tutte le annotazioni flottanti dallo schermo."""
    if _clear_annot_cb:
        try:
            _clear_annot_cb()
            return "Annotazioni rimosse dallo schermo."
        except Exception as e:
            return f"Errore pulizia annotazioni: {e}"
    return "Nessuna annotazione attiva."


def set_deep_reasoner_callback(cb):
    """Registra la callback Sistema 2 (NVIDIA Nemotron-VL-120B / Gemini Pro su screenshot Full-HD 1920px)."""
    global _deep_reasoner_cb
    _deep_reasoner_cb = cb


def ragiona_profondo(domanda: str) -> str:
    """Sistema 2: cattura screenshot Full-HD (1920px, q=94) e usa NVIDIA Nemotron-3.5-Super-VL-120B
    (fallback Gemini 2.5 Pro/Flash) per leggere formule matematiche/PDF/codice al 100% e fare dimostrazioni rigorose.
    """
    q = (domanda or "").strip()
    if not q:
        return "Specificare la domanda o l'esercizio da analizzare."
    if not _deep_reasoner_cb:
        return "Sistema 2 non configurato."
    try:
        jpg, sw, sh = capture_screen_jpeg(max_width=1920, quality=94)
        return _deep_reasoner_cb(q, jpg)
    except Exception as e:
        return f"Errore Sistema 2: {e}"


def evidenzia_schermo(x_norm: float, y_norm: float, etichetta: str = "") -> str:
    """Disegna un cerchio luminoso click-through sullo schermo per indicare un punto all'utente."""
    sw = user32.GetSystemMetrics(0)
    sh = user32.GetSystemMetrics(1)
    x = max(0, min(sw - 1, int(round(x_norm / 1000.0 * sw))))
    y = max(0, min(sh - 1, int(round(y_norm / 1000.0 * sh))))
    if _highlight_cb:
        try:
            _highlight_cb(x, y, (etichetta or "").strip())
            return f"Punto evidenziato sullo schermo a ({x}, {y}) {('— ' + etichetta) if etichetta else ''}."
        except Exception as e:
            return f"Errore spotlight: {e}"
    return f"Coordinate individuate: ({x}, {y})."


def _get_work_area() -> tuple[int, int, int, int]:
    """Restituisce (left, top, right, bottom) dell'area utile (esclusa barra applicazioni)."""
    rect = wt.RECT()
    SPI_GETWORKAREA = 0x0030
    if user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0):
        return rect.left, rect.top, rect.right, rect.bottom
    return 0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)


def disponi_finestra(titolo_o_app: str, posizione: str) -> str:
    """Ridimensiona/posiziona una finestra: 'sinistra', 'destra', 'massimizza', 'minimizza', 'centro', 'desktop'."""
    pos = (posizione or "").strip().lower()
    if pos in ("desktop", "mostra_desktop", "minimizza_tutto"):
        return premi_tasti("win+d")

    q = (titolo_o_app or "").strip().lower()
    if not q or q in ("attiva", "corrente", "questa", "active", "current"):
        hwnd = user32.GetForegroundWindow()
        title = "finestra attiva"
    else:
        wins = _enum_visible_windows()
        target = next((w for w in wins if q in w["title"].lower()), None)
        if not target:
            return f"Nessuna finestra trovata per '{titolo_o_app}'."
        hwnd = target["hwnd"]
        title = target["title"]

    if not hwnd:
        return "Nessuna finestra valida trovata."

    SW_RESTORE, SW_MAXIMIZE, SW_MINIMIZE = 9, 3, 6
    l, t, r, b = _get_work_area()
    w, h = r - l, b - t

    if pos in ("minimizza", "minimize", "icona"):
        user32.ShowWindow(hwnd, SW_MINIMIZE)
        return f"Finestra ridotta a icona: {title}"
    if pos in ("massimizza", "maximize", "schermo_intero", "full"):
        user32.ShowWindow(hwnd, SW_MAXIMIZE)
        user32.SetForegroundWindow(hwnd)
        return f"Finestra massimizzata: {title}"

    user32.ShowWindow(hwnd, SW_RESTORE)
    user32.SetForegroundWindow(hwnd)
    if pos in ("sinistra", "left"):
        user32.MoveWindow(hwnd, l, t, w // 2, h, True)
    elif pos in ("destra", "right"):
        user32.MoveWindow(hwnd, l + w // 2, t, w // 2, h, True)
    elif pos in ("alto", "top"):
        user32.MoveWindow(hwnd, l, t, w, h // 2, True)
    elif pos in ("basso", "bottom"):
        user32.MoveWindow(hwnd, l, t + h // 2, w, h // 2, True)
    elif pos in ("centro", "center"):
        cw, ch = int(w * 0.72), int(h * 0.78)
        user32.MoveWindow(hwnd, l + (w - cw) // 2, t + (h - ch) // 2, cw, ch, True)
    else:
        return f"Posizione '{posizione}' non valida. Usa: sinistra, destra, massimizza, minimizza, centro, desktop."
    return f"Finestra '{title}' posizionata: {pos}."


def salva_nota(testo: str, titolo: str = "") -> str:
    """Salva una nota rapida in Markdown dentro notes/YYYY-MM-DD.md."""
    content = (testo or "").strip()
    if not content:
        return "Testo nota vuoto."
    NOTES_DIR.mkdir(parents=True, exist_ok=True)
    today = datetime.now().strftime("%Y-%m-%d")
    now_hm = datetime.now().strftime("%H:%M")
    fpath = NOTES_DIR / f"{today}.md"
    header = f"## [{now_hm}] {titolo.strip()}\n" if titolo and titolo.strip() else f"## [{now_hm}] Nota\n"
    with fpath.open("a", encoding="utf-8") as f:
        f.write(f"\n{header}{content}\n")
    return f"Nota salvata in {fpath.name}."


def stato_pc() -> str:
    """Restituisce diagnostica rapida del PC: CPU, RAM, disco, batteria e top 5 processi."""
    cpu = psutil.cpu_percent(interval=0.25)
    vm = psutil.virtual_memory()
    disk = psutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\")
    batt = psutil.sensors_battery()
    batt_str = f"{batt.percent:.0f}% ({'in carica' if batt.power_plugged else 'batteria'})" if batt else "N/D (desktop)"

    procs = []
    for p in psutil.process_iter(["name", "memory_info"]):
        try:
            mb = p.info["memory_info"].rss / (1024 * 1024)
            procs.append((mb, p.info["name"] or "?"))
        except Exception:
            continue
    procs.sort(reverse=True)
    top5 = ", ".join(f"{name} ({mb:.0f} MB)" for mb, name in procs[:5])

    return (
        f"CPU: {cpu:.0f}% | RAM: {vm.used / (1024**3):.1f}/{vm.total / (1024**3):.1f} GB ({vm.percent:.0f}%) | "
        f"Disco libero: {disk.free / (1024**3):.1f} GB | Batteria: {batt_str}\n"
        f"Top RAM: {top5}"
    )


def cerca_web(query: str, max_risultati: int = 4) -> str:
    """Ricerca web leggera (Wikipedia API + DuckDuckGo Instant Answer, zero API key, zero CAPTCHA)."""
    q = (query or "").strip()
    if not q:
        return "Query di ricerca vuota."
    out = []
    # 1. DuckDuckGo Instant Answer JSON (veloce, zero blocchi HTML/202)
    try:
        r = requests.get(
            "https://api.duckduckgo.com/",
            params={"q": q, "format": "json", "no_html": "1", "skip_disambig": "1"},
            headers={"User-Agent": "AtoMic/1.0"},
            timeout=8,
        )
        if r.status_code == 200:
            data = r.json()
            if data.get("AbstractText"):
                out.append(f"1. {data.get('Heading', q)}: {data['AbstractText'][:320]}")
            for rt in data.get("RelatedTopics", []):
                if isinstance(rt, dict) and rt.get("Text"):
                    out.append(f"{len(out)+1}. {rt['Text'][:200]}")
                if len(out) >= max_risultati:
                    break
    except Exception:
        pass
    # 2. Fallback Wikipedia IT/EN search API (sempre pulita, zero CAPTCHA)
    if not out:
        for lang in ("it", "en"):
            try:
                rw = requests.get(
                    f"https://{lang}.wikipedia.org/w/api.php",
                    params={"action": "query", "list": "search", "srsearch": q, "format": "json", "srlimit": max_risultati},
                    headers={"User-Agent": "AtoMic/1.0"},
                    timeout=8,
                )
                if rw.status_code == 200:
                    hits = rw.json().get("query", {}).get("search", [])
                    for h in hits[:max_risultati]:
                        snip = html.unescape(re.sub(r"<[^>]+>", "", h.get("snippet", ""))).strip()
                        out.append(f"{len(out)+1}. {h.get('title', '')}: {snip}")
                    if out:
                        break
            except Exception:
                continue
    return "\n".join(out[:max_risultati]) if out else f"Nessun risultato immediato trovato per '{q}'."


def _load_macros() -> dict:
    if MACROS_FILE.exists():
        try:
            return json.loads(MACROS_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def gestisci_macro(azione: str, nome: str = "", comandi: str = "") -> str:
    """Gestisce routine multi-step salvate in macros.json.
    azione: 'lista' | 'salva' | 'esegui' | 'elimina'
    comandi (per 'salva'): elenco separato da ';' di app/URL da aprire (es. 'notepad; https://github.com').
    """
    act = (azione or "lista").strip().lower()
    macros = _load_macros()
    key = (nome or "").strip().lower()

    if act in ("lista", "list"):
        if not macros:
            return "Nessuna routine/macro salvata. Puoi crearne una dicendo es. 'Crea routine studio con notepad e https://scholar.google.com'."
        return "Routine salvate:\n" + "\n".join(f"- {k}: {', '.join(v)}" for k, v in macros.items())
    if act in ("salva", "save", "crea", "create"):
        if not key or not (comandi or "").strip():
            return "Specifica il nome della routine e i comandi separati da ';'."
        items = [c.strip() for c in comandi.split(";") if c.strip()]
        macros[key] = items
        MACROS_FILE.write_text(json.dumps(macros, indent=2, ensure_ascii=False), encoding="utf-8")
        return f"Routine '{key}' salvata con {len(items)} azioni."
    if act in ("elimina", "delete", "rimuovi"):
        if key in macros:
            del macros[key]
            MACROS_FILE.write_text(json.dumps(macros, indent=2, ensure_ascii=False), encoding="utf-8")
            return f"Routine '{key}' eliminata."
        return f"Routine '{key}' non trovata."
    if act in ("esegui", "run", "avvia"):
        if key not in macros:
            return f"Routine '{key}' non trovata. Disponibili: {', '.join(macros.keys()) or 'nessuna'}."
        res = []
        for item in macros[key]:
            res.append(apri_app_o_url(item))
            time.sleep(0.2)
        return f"Routine '{key}' avviata:\n" + "\n".join(res)
    return "Azione macro non valida. Usa: lista, salva, esegui, elimina."


# =========================================================================
# 4D. WINDOWS UI AUTOMATION (RAGGI X APP), RICERCA FILE E COMANDI POWERSHELL
# =========================================================================
# Persistent Windows UI Automation Worker (da ~625ms -> ~35ms!)
_UIA_DAEMON_SCRIPT = r"""
$ErrorActionPreference = 'SilentlyContinue'
Add-Type -TypeDefinition 'using System.Runtime.InteropServices; public class DpiFix { [DllImport("user32.dll")] public static extern bool SetProcessDPIAware(); }'
[DpiFix]::SetProcessDPIAware() | Out-Null
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$allowed = @('Hyperlink','Button','TabItem','MenuItem','Edit','CheckBox','RadioButton','ComboBox','ListItem')
$cond = [System.Windows.Automation.Condition]::TrueCondition
while ($true) {
    $line = [Console]::In.ReadLine()
    if ($null -eq $line) { break }
    try {
        $req = $line | ConvertFrom-Json
        $hwnd = [IntPtr]::new([int64]$req.hwnd)
        $flt = ($req.flt + '').Trim().ToLower()
        $sw = [double]$req.sw
        $sh = [double]$req.sh
        $root = [System.Windows.Automation.AutomationElement]::FromHandle($hwnd)
        if (-not $root) { [Console]::Out.WriteLine('[]'); [Console]::Out.Flush(); continue }
        $all = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond)
        $out = @()
        $seen = @{}
        for ($i = 0; $i -lt $all.Count -and $out.Count -lt 65; $i++) {
            $el = $all.Item($i)
            $ct = ($el.Current.ControlType.ProgrammaticName -replace '^ControlType\.', '')
            if ($allowed -notcontains $ct) { continue }
            $name = ($el.Current.Name + '').Trim()
            if (-not $name -or $name.Length -lt 2) { continue }
            if ($flt -and ($name.ToLower() -notlike "*$flt*")) { continue }
            $r = $el.Current.BoundingRectangle
            if ([double]::IsInfinity($r.X) -or $r.Width -le 4 -or $r.Height -le 4) { continue }
            if ($r.X -lt -10 -or $r.Y -lt -10 -or $r.X -gt $sw -or $r.Y -gt $sh) { continue }
            if (-not $flt -and $r.Y -lt 85 -and $ct -eq 'Button' -and $out.Count -gt 8) { continue }
            $cx = [int]($r.X + $r.Width / 2)
            $cy = [int]($r.Y + $r.Height / 2)
            $k = "$ct|$name|$($cx -shr 4)|$($cy -shr 4)"
            if ($seen.ContainsKey($k)) { continue }
            $seen[$k] = $true
            $xn = [int][math]::Round($cx * 1000.0 / $sw)
            $yn = [int][math]::Round($cy * 1000.0 / $sh)
            $out += [PSCustomObject]@{ name = $name.Substring(0, [math]::Min(65, $name.Length)); type = $ct; x = $cx; y = $cy; xn = $xn; yn = $yn }
        }
        $json = if ($out.Count -eq 0) { '[]' } else { ($out | ConvertTo-Json -Compress) }
        if ($json.StartsWith('{')) { $json = "[$json]" }
        [Console]::Out.WriteLine($json)
        [Console]::Out.Flush()
    } catch {
        [Console]::Out.WriteLine('[]')
        [Console]::Out.Flush()
    }
}
"""

_uia_proc = None
_uia_lock = threading.Lock()


def _ensure_uia_worker():
    global _uia_proc
    if _uia_proc is not None and _uia_proc.poll() is None:
        return _uia_proc
    _uia_proc = subprocess.Popen(
        ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", _UIA_DAEMON_SCRIPT],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        bufsize=1,
    )
    return _uia_proc


def _query_uia_elements(filtro: str = "") -> tuple[str, list[dict]]:
    """Interroga l'albero UI nativo via daemon PowerShell persistente (~35ms dopo il 1° avvio!)."""
    hwnd = user32.GetForegroundWindow()
    buf = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(hwnd, buf, 256)
    title = buf.value.strip()
    if not hwnd or title.lower().startswith("atomic"):
        wins = [w for w in _enum_visible_windows() if not w["minimized"] and not w["title"].lower().startswith("atomic")]
        if not wins:
            return "", []
        hwnd = wins[0]["hwnd"]
        title = wins[0]["title"]

    req = json.dumps({
        "hwnd": int(hwnd),
        "flt": filtro or "",
        "sw": max(1, user32.GetSystemMetrics(0)),
        "sh": max(1, user32.GetSystemMetrics(1)),
    })
    with _uia_lock:
        for _attempt in range(2):
            try:
                proc = _ensure_uia_worker()
                proc.stdin.write(req + "\n")
                proc.stdin.flush()
                raw = (proc.stdout.readline() or "").strip()
                if not raw:
                    raise RuntimeError("Empty UIA response")
                data = json.loads(raw)
                return title, (data if isinstance(data, list) else [data])
            except Exception:
                global _uia_proc
                try:
                    if _uia_proc:
                        _uia_proc.kill()
                except Exception:
                    pass
                _uia_proc = None
    return title, []


def leggi_ui_app(filtro: str = "") -> str:
    """Legge link, bottoni, menu, tab e campi reali della finestra/pagina attiva via Windows UI Automation."""
    title, items = _query_uia_elements(filtro)
    if not title:
        return "Nessuna finestra applicativa attiva trovata."
    if not items:
        return f"Nessun elemento UI trovato in '{title}' (filtro='{filtro}')."
    lines = [f"=== ELEMENTI INTERATTIVI IN '{title}' (coordinate 0..1000) ==="]
    for it in items[:50]:
        lines.append(f"- [{it['type']}] \"{it['name']}\" @ norm({it['xn']}, {it['yn']})")
    return "\n".join(lines)


def clicca_elemento(nome_elemento: str, doppio: bool = False) -> str:
    """Trova un bottone/tab/menu/icona per nome tramite Windows UI Automation (fuzzy + word overlap) e ci clicca al centro esatto."""
    q = (nome_elemento or "").strip()
    if not q:
        return "Specificare il nome dell'elemento da cliccare."
    title, items = _query_uia_elements(q)
    if not items:
        # Fallback: scarica tutti gli elementi visibili e scegli il miglior match fuzzy / per parole in comune
        title, all_items = _query_uia_elements("")
        if not all_items:
            return f"Elemento '{q}' non trovato in '{title or 'finestra attiva'}'."
        q_tokens = set(re.findall(r"[a-zà-ù0-9]+", q.lower()))
        scored = []
        for it in all_items:
            nl = it["name"].lower()
            n_tokens = set(re.findall(r"[a-zà-ù0-9]+", nl))
            overlap = len(q_tokens & n_tokens)
            ratio = difflib.SequenceMatcher(None, q.lower(), nl).ratio()
            sc = overlap * 1.2 + ratio
            if overlap > 0 or ratio >= 0.45:
                scored.append((sc, it))
        if not scored:
            return f"Elemento '{q}' non trovato in '{title}'."
        scored.sort(key=lambda x: x[0], reverse=True)
        items = [scored[0][1]]
    ql = q.lower()
    # Preferisce link/bottoni dentro la pagina rispetto a TabItem della barra schede del browser!
    page_items = [it for it in items if it.get("type") != "TabItem"]
    pool = page_items if page_items else items
    chosen = next((it for it in pool if it["name"].lower() == ql), pool[0])
    x, y = int(chosen["x"]), int(chosen["y"])
    # Zero overlay Tkinter prima del clic: evita sia il box nero che la chiusura dei menu a tendina!
    _glide_ai_cursor(x, y, click_ripple=False)
    user32.SetCursorPos(x, y)
    time.sleep(0.03)
    user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
    if doppio:
        time.sleep(0.07)
        user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
        user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
    time.sleep(0.25)
    after_buf = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(user32.GetForegroundWindow(), after_buf, 256)
    after_title = after_buf.value.strip()
    changed = "SÌ" if after_title != title else "NO (pagina non cambiata!)"
    return f"Cliccato [{chosen['type']}] \"{chosen['name']}\" a ({x}, {y}). CAMBIO FINESTRA: {changed} | TITOLO DOPO: '{after_title}'."


def cerca_file(query: str, cartella: str = "tutte", max_risultati: int = 12) -> str:
    """Cerca file rapidamente in Downloads, Desktop e Documents con:
    1) Risoluzione automatica del nome cartella (es. cartella='courses' -> Downloads\\courses)
    2) Match esatto/normalizzato + Fuzzy Matching (difflib) per gestire errori di battitura o dettatura (es. 'ps71' -> 'pset_1.pdf').
    """
    q = (query or "").strip().lower()
    q_norm = re.sub(r"[\s_\-]+", "", q)
    q_tokens = [t for t in re.split(r"[\s_\-]+", q) if t]

    home = Path.home()
    std_roots = [home / "Downloads", home / "Desktop", home / "Documents"]
    folder_map = {
        "downloads": [home / "Downloads"],
        "download": [home / "Downloads"],
        "desktop": [home / "Desktop"],
        "documenti": [home / "Documents"],
        "documents": [home / "Documents"],
        "tutte": std_roots,
        "": std_roots,
    }
    c_raw = (cartella or "tutte").strip()
    c_low = c_raw.lower()
    roots = folder_map.get(c_low)
    explicit_folder = False

    if not roots:
        p = Path(c_raw)
        if p.exists() and p.is_dir():
            roots = [p]
            explicit_folder = True
        else:
            # Risolve il nome cartella dentro Downloads/Desktop/Documents (anche con fuzzy match!)
            c_norm = re.sub(r"[\s_\-]+", "", c_low)
            matched_dirs = []
            for r in std_roots:
                if not r.exists():
                    continue
                for sub in r.iterdir():
                    if sub.is_dir():
                        sn = re.sub(r"[\s_\-]+", "", sub.name.lower())
                        if c_norm in sn or difflib.SequenceMatcher(None, c_norm, sn).ratio() >= 0.62:
                            matched_dirs.append(sub)
            if matched_dirs:
                roots = matched_dirs
                explicit_folder = True
            else:
                roots = std_roots

    hits = []
    all_candidates = []
    skip_dirs = {".git", "node_modules", "__pycache__", ".venv", "venv", "libs", "dist", "build", ".cache"}
    for root in roots:
        if not root.exists():
            continue
        base_depth = len(root.parts)
        root_scanned = 0
        for dirpath, dirnames, filenames in os.walk(root):
            cur_p = Path(dirpath)
            depth = len(cur_p.parts) - base_depth
            if depth >= 3:
                dirnames[:] = []
            else:
                dirnames[:] = [d for d in dirnames if d.lower() not in skip_dirs and not d.startswith(".")]

            dir_norm = re.sub(r"[\s_\-]+", "", cur_p.name.lower())
            dir_match = bool(q_norm) and ((q_norm in dir_norm) or (len(q_tokens) > 1 and all(t in cur_p.name.lower() for t in q_tokens)))
            for fn in filenames:
                root_scanned += 1
                fp = cur_p / fn
                fn_low = fn.lower()
                fn_norm = re.sub(r"[\s_\-]+", "", fn_low)
                try:
                    mtime = fp.stat().st_mtime
                except Exception:
                    mtime = 0.0
                all_candidates.append((mtime, fn_norm, str(fp)))
                fn_exact = bool(q_norm) and (q_norm in fn_norm)
                fn_all_tok = bool(q_tokens) and len(q_tokens) > 1 and all(t in fn_low for t in q_tokens)
                fn_stem = re.sub(r"[\s_\-]+", "", fp.stem.lower())
                stem_score = 3 if (q_norm and q_norm == fn_stem) else (2 if fn_exact else (1 if fn_all_tok else 0))
                if not q_norm or q in ("*", "tutti", "all") or dir_match or fn_exact or fn_all_tok:
                    hits.append((stem_score, mtime, str(fp)))
            if root_scanned > 8000:
                break

    n = max(1, min(18, int(max_risultati or 12)))
    if hits:
        hits.sort(key=lambda x: (x[0], x[1]), reverse=True)
        return "File trovati (miglior corrispondenza sul nome prima):\n" + "\n".join(f"- {path}" for _, _, path in hits[:n])

    # Fallback 1: Fuzzy Matching sui nomi file (gestisce refusi/trascrizioni tipo 'ps71' -> 'pset_1.pdf')
    if q_norm and all_candidates:
        scored = []
        for mtime, fn_norm, path in all_candidates:
            stem_norm = re.sub(r"\.[a-z0-9]{1,5}$", "", fn_norm)
            score = max(
                difflib.SequenceMatcher(None, q_norm, stem_norm).ratio(),
                difflib.SequenceMatcher(None, q_norm, fn_norm).ratio(),
            )
            if score >= 0.48:
                scored.append((score, mtime, path))
        if scored:
            scored.sort(reverse=True)
            return f"File più simili a '{query}':\n" + "\n".join(f"- {path}" for _, _, path in scored[:min(n, 8)])

    # Fallback 2: se l'utente aveva indicato una cartella precisa, elenca comunque i file dentro quella cartella!
    if explicit_folder and all_candidates:
        all_candidates.sort(reverse=True)
        return f"Nessun match esatto per '{query}', ma ecco tutti i file nella cartella '{c_raw}':\n" + "\n".join(
            f"- {path}" for _, _, path in all_candidates[:n]
        )

    return f"Nessun file trovato per '{query}'."


def esegui_comando(comando: str) -> str:
    """Esegue un comando PowerShell rapido (richiede SEMPRE conferma utente) e restituisce l'output."""
    cmd = (comando or "").strip()
    if not cmd:
        return "Comando vuoto."
    try:
        p = subprocess.run(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", cmd],
            capture_output=True,
            text=True,
            timeout=15,
        )
        out = (p.stdout or "").strip()
        err = (p.stderr or "").strip()
        combined = out + (f"\n[STDERR] {err}" if err else "")
        return (combined[:2500] or f"Comando completato (exit code {p.returncode}).")
    except subprocess.TimeoutExpired:
        return "Comando interrotto: timeout (15s)."
    except Exception as e:
        return f"Errore esecuzione comando: {e}"


# =========================================================================
# 4E. WATCH MODE, GUIDA PASSO-PASSO INTERATTIVA E MEMORIA SESSIONE (SOLO RAM)
# =========================================================================
_session_history: list[tuple[str, str]] = []  # [(HH:MM:SS, window_title)] — mai salvata su disco!
watch_state = {"active": False, "condition": "", "last_fp": None}
coach_state = {"active": False, "goal": "", "step": 1, "last_fp": None}


def record_active_window():
    """Registra in RAM il titolo della finestra attiva se è cambiata (max 20 voci, privacy 100%)."""
    try:
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return
        buf = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, buf, 256)
        title = buf.value.strip()
        if not title or title.lower().startswith("atomic"):
            return
        if _session_history and _session_history[-1][1] == title:
            return
        _session_history.append((datetime.now().strftime("%H:%M:%S"), title))
        if len(_session_history) > 20:
            del _session_history[0]
    except Exception:
        pass


def cronologia_sessione() -> str:
    """Restituisce le ultime finestre/app usate in questa sessione (solo RAM, cancellata alla chiusura)."""
    if not _session_history:
        return "Nessuna cronologia di sessione ancora registrata."
    return "Ultime finestre/app della sessione (solo RAM):\n" + "\n".join(
        f"- [{ts}] {title}" for ts, title in reversed(_session_history)
    )


def osserva_schermo(condizione: str) -> str:
    """Attiva Watch Mode: osserva lo schermo a costo zero e avvisa appena cambia per verificare la condizione."""
    c = (condizione or "").strip()
    if not c or c.lower() in ("stop", "ferma", "off", "annulla"):
        watch_state["active"] = False
        watch_state["condition"] = ""
        return "Watch Mode disattivato."
    watch_state["active"] = True
    watch_state["condition"] = c
    try:
        watch_state["last_fp"] = screen_fingerprint()
    except Exception:
        watch_state["last_fp"] = None
    return f"Watch Mode ATTIVO: ti avviserò a voce appena rilevo cambiamenti per '{c}'."


def avvia_guida_interattiva(obiettivo: str) -> str:
    """Attiva la modalità Guida Passo-Passo Live: cerchia ogni step sullo schermo e avanza appena l'utente clicca."""
    g = (obiettivo or "").strip()
    if not g:
        return "Specifica l'obiettivo della guida passo-passo."
    coach_state["active"] = True
    coach_state["goal"] = g
    coach_state["step"] = 1
    try:
        coach_state["last_fp"] = screen_fingerprint()
    except Exception:
        coach_state["last_fp"] = None
    return (
        f"Guida Passo-Passo ATTIVA per: '{g}'. "
        "Usa subito `evidenzia_schermo` per cerchiare il Passo 1 e spiegalo in 1 frase! "
        "Quando l'utente cliccherà, ti avviserò automaticamente per il Passo 2."
    )


def ferma_guida() -> str:
    """Termina la modalità Guida Passo-Passo Live."""
    coach_state["active"] = False
    coach_state["goal"] = ""
    return "Guida Passo-Passo terminata."


_pdf_text_cache: dict[tuple[str, float, int], tuple[int, list[str]]] = {}


def cerca_nei_documenti(query: str, cartella: str = "", top_k: int = 5) -> str:
    """Ricerca RAG locale (SQLite FTS5 BM25 + OCR formula boost) su tutti i PDF/DOCX/TXT/MD/CSV di una cartella."""
    try:
        import doc_rag
        return doc_rag.search_documents(query=query, folder=cartella, top_k=int(top_k or 5))
    except Exception as e:
        return f"Errore RAG locale: {e}"


def _extract_pdf_pages_cached(p: Path) -> tuple[int, list[str]]:
    """Estrae e mette in cache (RAM + disco in TEMP) le pagine di un PDF.
    Chiavato su (nome_file, size) così copie duplicate condividono la stessa cache."""
    import hashlib, tempfile
    st = p.stat()
    key = (p.name.lower(), st.st_size)
    if key in _pdf_text_cache:
        return _pdf_text_cache[key]

    h = hashlib.sha256(f"{key[0]}|{key[1]}".encode("utf-8", "ignore")).hexdigest()[:20]
    cache_file = Path(tempfile.gettempdir()) / f"atomic_pdf_cache_{h}.json"
    if cache_file.exists():
        try:
            data = json.loads(cache_file.read_text(encoding="utf-8"))
            res = (int(data["total"]), list(data["pages"]))
            _pdf_text_cache[key] = res
            return res
        except Exception:
            pass

    try:
        import doc_rag
        total, pages = doc_rag._extract_pdf_pages(p)
    except Exception:
        from pypdf import PdfReader
        reader = PdfReader(str(p))
        total = len(reader.pages)
        pages = []
        for page in reader.pages[:120]:
            try:
                pages.append((page.extract_text() or "").strip())
            except Exception:
                pages.append("")
    if len(_pdf_text_cache) >= 4:
        _pdf_text_cache.pop(next(iter(_pdf_text_cache)))
    _pdf_text_cache[key] = (total, pages)
    try:
        cache_file.write_text(json.dumps({"total": total, "pages": pages}, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return total, pages


def leggi_documento(percorso: str, max_chars: int = 4500, pagina_inizio: int = 1, cerca_testo: str = "") -> str:
    """Legge testo direttamente da file PDF, Word (.docx) o Excel (.xlsx) anche se chiusi.
    Per PDF grandi supporta `pagina_inizio` e `cerca_testo` con ranking multi-pagina (space-insensitive per OCR) e cache."""
    raw_p = (percorso or "").strip().strip('"')
    p = Path(raw_p)
    if not p.exists() or not p.is_file():
        auto_p = _resolve_single_file(p.name or raw_p, prefer_docs=True)
        if auto_p and auto_p.exists():
            p = auto_p
        else:
            return f"Documento non trovato: {p}"
    ext = p.suffix.lower()
    cap = max(500, min(12000, int(max_chars or 4500)))
    try:
        if ext == ".pdf":
            size_mb = p.stat().st_size / (1024 * 1024)
            total_pages, pages = _extract_pdf_pages_cached(p)
            q = (cerca_testo or "").strip().lower()
            if q:
                q_norm = re.sub(r"[\s_\-]+", "", q)
                q_tokens = [re.sub(r"[\s]+", "", t) for t in re.split(r"[,;\s]+", q) if len(t) >= 2]
                scored = []
                any_text = False
                for i, txt in enumerate(pages):
                    if not txt:
                        continue
                    any_text = True
                    tl = txt.lower()
                    tnorm = re.sub(r"[\s_\-]+", "", tl)
                    score = 0
                    if q_norm and q_norm in tnorm:
                        score += 10
                    for tok in q_tokens:
                        tok_norm = re.sub(r"[\s_\-]+", "", tok)
                        if tok in tl:
                            score += 3
                        elif tok_norm and tok_norm in tnorm:
                            score += 2
                    if score > 0:
                        scored.append((score, i, txt))
                if not any_text:
                    return (
                        f"Il PDF '{p.name}' ({total_pages} pagine, {size_mb:.1f} MB) sembra SCANSIONATO (solo immagini, "
                        "nessun testo estraibile via pypdf). Apri il PDF a schermo e usa la visione / ragiona_profondo per leggerlo."
                    )
                if scored:
                    scored.sort(key=lambda x: (x[0], -x[1]), reverse=True)
                    matched_chunks = []
                    for sc, i, txt in scored[:4]:
                        matched_chunks.append(f"--- Pagina {i + 1}/{total_pages} (match={sc}) ---\n{txt}")
                        if sum(len(c) for c in matched_chunks) >= cap:
                            break
                    out = "\n\n".join(matched_chunks)
                    return out[:cap] + (f"\n... [{total_pages} pagine totali]" if len(out) > cap else "")
                return (
                    f"Nessuna pagina con '{cerca_testo}' trovata nelle prime {len(pages)}/{total_pages} pagine di '{p.name}'. "
                    "Riprova con termini/formule esatti nella lingua del PDF (es. 'exercise', '1-q', 'social welfare', 'cournot', 'bertrand')."
                )

            start_idx = max(0, min(total_pages - 1, int(pagina_inizio or 1) - 1))
            chunks = []
            for i in range(start_idx, min(len(pages), start_idx + 20)):
                txt = pages[i]
                if txt:
                    chunks.append(f"--- Pagina {i + 1}/{total_pages} ---\n{txt}")
                if sum(len(c) for c in chunks) >= cap:
                    break
            if not chunks:
                return (
                    f"Il PDF '{p.name}' ({total_pages} pagine, {size_mb:.1f} MB) non contiene testo estraibile "
                    f"nelle pagine {start_idx + 1}–{min(total_pages, start_idx + 20)} (probabile PDF scansionato / immagini). "
                    "Aprilo a schermo per leggerlo visivamente."
                )
            out = "\n\n".join(chunks)
            return out[:cap] + (f"\n... [{total_pages} pagine totali]" if len(out) > cap else "")
        if ext == ".docx":
            with zipfile.ZipFile(p, "r") as z:
                xml_bytes = z.read("word/document.xml")
            root = ET.fromstring(xml_bytes)
            ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
            paras = []
            for para in root.findall(".//w:p", ns):
                txt = "".join(t.text or "" for t in para.findall(".//w:t", ns)).strip()
                if txt:
                    paras.append(txt)
            out = "\n".join(paras)
            return out[:cap] + ("\n... [troncato]" if len(out) > cap else "")
        if ext == ".xlsx":
            with zipfile.ZipFile(p, "r") as z:
                shared = []
                if "xl/sharedStrings.xml" in z.namelist():
                    sr = ET.fromstring(z.read("xl/sharedStrings.xml"))
                    for si in sr:
                        shared.append("".join(el.text or "" for el in si.iter() if el.tag.endswith("}t")))
                sheets = sorted(n for n in z.namelist() if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
                if not sheets:
                    return "Nessun foglio trovato nel file Excel."
                sh_root = ET.fromstring(z.read(sheets[0]))
                rows = []
                for row in sh_root.iter():
                    if not row.tag.endswith("}row"):
                        continue
                    vals = []
                    for c in row:
                        if not c.tag.endswith("}c"):
                            continue
                        t = c.attrib.get("t", "")
                        v_el = next((ch for ch in c if ch.tag.endswith("}v")), None)
                        if v_el is None or v_el.text is None:
                            vals.append("")
                        elif t == "s" and v_el.text.isdigit() and int(v_el.text) < len(shared):
                            vals.append(shared[int(v_el.text)])
                        else:
                            vals.append(v_el.text)
                    if any(vals):
                        rows.append(" | ".join(vals[:12]))
                    if len(rows) >= 60:
                        break
                out = "\n".join(rows)
                return out[:cap] + ("\n... [prime 60 righe]" if len(rows) >= 60 else "")
        return leggi_file(str(p), 1, 120)
    except Exception as e:
        return f"Errore lettura documento {p.name}: {e}"


# =========================================================================
# 5. SINTESI VOCALE WINDOWS NATIVA (ZERO DIPENDENZE, ISTANTANEA)
# =========================================================================
_tts_proc = None


def speak_windows(text: str):
    """Legge a voce il testo usando Microsoft SAPI5 integrato in Windows (passaggio sicuro via env var)."""
    global _tts_proc
    stop_speaking()
    clean = " ".join(str(text or "").split())
    if not clean:
        return
    if len(clean) > 600:
        clean = clean[:600] + "..."
    env = os.environ.copy()
    env["ATOMIC_TTS"] = clean
    ps = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$s.Rate = 1; "
        "$s.Speak($env:ATOMIC_TTS)"
    )
    _tts_proc = subprocess.Popen(
        ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=env,
    )


def stop_speaking():
    global _tts_proc
    if _tts_proc and _tts_proc.poll() is None:
        try:
            _tts_proc.terminate()
        except Exception:
            pass
    _tts_proc = None


# Tool che in Safe Mode richiedono conferma rapida dell'utente
SENSITIVE_TOOLS = {"chiudi_app", "scrivi_testo", "premi_tasti"}
# Tool che richiedono SEMPRE conferma esplicita dell'utente (anche se Safe Mode è spento)
ALWAYS_CONFIRM_TOOLS = {"esegui_comando"}

# Dispatcher unico per entrambi i backend (NVIDIA NIM e Gemini Live)
TOOL_MAP = {
    "lista_app_e_processi": lambda args: lista_app_e_processi(args.get("filtro", "")),
    "chiudi_app": lambda args: chiudi_app(args.get("nome_app", "")),
    "chiudi_scheda": lambda args: chiudi_scheda(args.get("titolo", "")),
    "porta_in_primo_piano": lambda args: porta_in_primo_piano(
        args.get("titolo_o_app", ""),
        bool(args.get("massimizza", False)),
    ),
    "apri_app_o_url": lambda args: apri_app_o_url(args.get("target", "")),
    "leggi_file": lambda args: leggi_file(
        args.get("percorso", ""),
        args.get("riga_inizio", 1),
        args.get("num_righe", 120),
    ),
    "clicca_schermo": lambda args: clicca_schermo(
        float(args.get("x_norm", 500)),
        float(args.get("y_norm", 500)),
        bool(args.get("doppio", False)),
        bool(args.get("destro", False)),
    ),
    "scrolla_schermo": lambda args: scrolla_schermo(args.get("direzione", "giu"), int(args.get("passi", 5))),
    "trascina_schermo": lambda args: trascina_schermo(
        float(args.get("x1_norm", 500)),
        float(args.get("y1_norm", 500)),
        float(args.get("x2_norm", 500)),
        float(args.get("y2_norm", 500)),
    ),
    "scrivi_testo": lambda args: scrivi_testo(args.get("testo", ""), bool(args.get("invio", False))),
    "leggi_appunti": lambda args: leggi_appunti(int(args.get("max_chars", 4000))),
    "copia_negli_appunti": lambda args: copia_negli_appunti(args.get("testo", "")),
    "premi_tasti": lambda args: premi_tasti(args.get("combinazione", "")),
    "controlla_volume": lambda args: controlla_volume(args.get("azione", "muto"), int(args.get("passi", 5))),
    "evidenzia_schermo": lambda args: evidenzia_schermo(
        float(args.get("x_norm", 500)),
        float(args.get("y_norm", 500)),
        args.get("etichetta", ""),
    ),
    "disponi_finestra": lambda args: disponi_finestra(args.get("titolo_o_app", "attiva"), args.get("posizione", "centro")),
    "salva_nota": lambda args: salva_nota(args.get("testo", ""), args.get("titolo", "")),
    "stato_pc": lambda _args: stato_pc(),
    "cerca_web": lambda args: cerca_web(args.get("query", ""), int(args.get("max_risultati", 4))),
    "gestisci_macro": lambda args: gestisci_macro(
        args.get("azione", "lista"),
        args.get("nome", ""),
        args.get("comandi", ""),
    ),
    "leggi_ui_app": lambda args: leggi_ui_app(args.get("filtro", "")),
    "clicca_elemento": lambda args: clicca_elemento(args.get("nome_elemento", ""), bool(args.get("doppio", False))),
    "cerca_file": lambda args: cerca_file(args.get("query", ""), args.get("cartella", "tutte"), int(args.get("max_risultati", 8))),
    "esegui_comando": lambda args: esegui_comando(args.get("comando", "")),
    "cronologia_sessione": lambda _args: cronologia_sessione(),
    "osserva_schermo": lambda args: osserva_schermo(args.get("condizione", "")),
    "avvia_guida_interattiva": lambda args: avvia_guida_interattiva(args.get("obiettivo", "")),
    "ferma_guida": lambda _args: ferma_guida(),
    "scegli_monitor": lambda args: scegli_monitor(int(args.get("numero", 0))),
    "cerca_nei_documenti": lambda args: cerca_nei_documenti(
        args.get("query", ""),
        args.get("cartella", ""),
        int(args.get("top_k", 5)),
    ),
    "leggi_documento": lambda args: leggi_documento(
        args.get("percorso", ""),
        int(args.get("max_chars", 4500)),
        int(args.get("pagina_inizio", 1)),
        args.get("cerca_testo", ""),
    ),
    "ragiona_profondo": lambda args: ragiona_profondo(args.get("domanda", "")),
    "annota_schermo": lambda args: annota_schermo(
        float(args.get("x_norm", 500)),
        float(args.get("y_norm", 500)),
        args.get("testo", ""),
        int(args.get("durata_sec", 14)),
        args.get("colore", "teal"),
        args.get("ancora", ""),
    ),
    "pulisci_annotazioni": lambda _args: pulisci_annotazioni(),
    "mostra_numeri": lambda args: mostra_numeri(args.get("filtro", "")),
    "nascondi_numeri": lambda _args: nascondi_numeri(),
    "clicca_numero": lambda args: clicca_numero(int(args.get("numero", 1)), bool(args.get("doppio", False))),
    "affianca_pdf": lambda args: affianca_pdf(args.get("file_sinistra", ""), args.get("file_destra", "")),
}

# Carica automaticamente eventuali plugin community da ./plugins/*.py
try:
    import plugin_loader
    PLUGIN_SPECS, _PLUGIN_HANDLERS = plugin_loader.load_plugins()
    TOOL_MAP.update(_PLUGIN_HANDLERS)
except Exception:
    PLUGIN_SPECS = []


def dispatch_tool(name: str, args: dict, confirm_cb=None) -> str:
    fn = TOOL_MAP.get(name)
    if not fn:
        return f"Tool sconosciuto: {name}"
    args = args or {}
    must_confirm = (name in ALWAYS_CONFIRM_TOOLS) or (name in SENSITIVE_TOOLS)
    if confirm_cb is not None and must_confirm:
        try:
            if not confirm_cb(name, args, name in ALWAYS_CONFIRM_TOOLS):
                return f"Azione '{name}' annullata dall'utente."
        except Exception:
            return f"Azione '{name}' annullata (errore conferma)."
    elif name in ALWAYS_CONFIRM_TOOLS and confirm_cb is None:
        return f"Azione '{name}' bloccata: richiede conferma esplicita."
    try:
        return fn(args)
    except Exception as e:
        return f"Errore in {name}: {e}"
