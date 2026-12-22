#!/usr/bin/env python3
"""
Builds studio-grade bilingual Launch Films (Carbon / Atomic Ember / Cobalt):
  - Broadcast vocal polish chain (warmth EQ + presence + gentle compression + limiter)
  - Upgrades IT film with best natural voice -> atomic_v2_master_it_studio_1080p.mp4
  - Creates full EN film + script + GIF ->
      scene_v2_en.html
      atomic_v2_sfx_only_en_1080p.mp4
      atomic_v2_master_en_1080p.mp4
      atomic_v2_preview_en.gif
      voiceover_script_v2_en.md
"""
from __future__ import annotations

import asyncio
import json
import re
import shutil
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

DIR = Path(__file__).resolve().parent
ATOMIC_LIBS = DIR.parents[1] / "libs"
if ATOMIC_LIBS.exists() and str(ATOMIC_LIBS) not in sys.path:
    sys.path.insert(0, str(ATOMIC_LIBS))

SCRATCH_FFMPEG = Path(
    r"C:\Users\tobia\.gemini\antigravity\brain\fd5b7da1-345a-497b-993f-6c16d06610eb\scratch\vidvenv\Scripts\python.exe"
)

FPS = 30
SR = 44100
VOCAL_CHAIN = (
    "highpass=f=85,"
    "equalizer=f=210:t=q:w=1.2:g=2.4,"
    "equalizer=f=3600:t=q:w=1.4:g=2.2,"
    "acompressor=threshold=-18dB:ratio=3:attack=5:release=65:makeup=2,"
    "alimiter=limit=0.95"
)

IT_VOICE = sys.argv[1] if len(sys.argv) > 1 else "en-US-AndrewMultilingualNeural"
EN_VOICE = sys.argv[2] if len(sys.argv) > 2 else "en-US-AndrewMultilingualNeural"

IT_TEXTS = [
    "Mi ero stufato di app AI da seicento mega solo per cercare nei PDF. AtoMic è trecento kilobyte: quattro millisecondi, zero euro.",
    "Vede ogni bottone su Windows in centoventisette millisecondi. Registra una volta: se cambia nome, si aggiusta da solo.",
    "Collegato a Claude Code o Cursor, taglia il settantanove percento dei token e risponde quarantasette volte più veloce.",
    "PC, VIVA Desktop e Android lavorano insieme. Apri la banca e si oscura. Foto dal telefono: già indicizzata nei PDF.",
    "Sei attacchi reali bloccati all'istante, incluso un bug trovato dal nostro red-team. Zero codice eseguibile nell'Hub.",
    "Provalo in cinque secondi da sorgente Python: un solo comando, licenza MIT, checksum verificati.",
]

EN_TEXTS = [
    "I got tired of six-hundred-megabyte AI apps just to search my PDFs. AtoMic is three hundred kilobytes: four milliseconds, zero dollars.",
    "It maps every Windows button in one hundred twenty-seven milliseconds. Record once: if a label shifts, it heals itself.",
    "Plug it into Claude Code or Cursor to slash seventy-nine percent of schema tokens and run forty-seven times faster.",
    "PC, VIVA Desktop, and Android move as one. Open banking and it goes blind. Snap a whiteboard: indexed straight into your PDFs.",
    "Six real attacks blocked cold, including a bug our own red-team test caught before launch. Zero executable code in the hub.",
    "Try it in five seconds from Python source: one command, MIT licensed, SHA-256 verified.",
]


def get_ffmpeg() -> str:
    return subprocess.check_output(
        [str(SCRATCH_FFMPEG), "-c", "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"],
        text=True,
    ).strip()


def probe_duration(ffmpeg: str, path: Path) -> float:
    proc = subprocess.run([ffmpeg, "-i", str(path)], capture_output=True, text=True)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", proc.stderr)
    if not m:
        return 4.5
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))


def make_en_html() -> Path:
    src = (DIR / "scene_v2.html").read_text(encoding="utf-8")
    repls = [
        ('lang="it"', 'lang="en"'),
        ("AtoMic v2.4.0 — Launch Film v2 (Carbon / Ember / Cobalt)", "AtoMic v2.4.0 — English Launch Film (Carbon / Ember / Cobalt)"),
        ("Il confronto senza filtri", "The Unfiltered Benchmark"),
        ("Stesso lavoro.", "Same work."),
        ("3.500×", "3,500×"),
        ("meno attrito.", "less friction."),
        ("RAM all'avvio", "Startup RAM"),
        ("Dimensione bundle", "Bundle size"),
        ("Token / mese", "Tokens / month"),
        ("20.00 €+", "$20.00+"),
        ("LENTO", "SLOW"),
        ("100% Locale", "100% Local"),
        ("Sorgente core", "Core source"),
        ("PDF FTS5 (80 doc / 1.051 pag)", "PDF FTS5 (80 docs / 1,051 pages)"),
        ("Costo replay skill", "Skill replay cost"),
        ("0.00 €", "$0.00"),
        ("FATTO ✓", "DONE ✓"),
        ("Controllo nativo Windows UI Automation", "Native Windows UI Automation"),
        ("Guarda un", "Watch a"),
        ("AI desktop", "desktop AI"),
        ("che si ripara da solo.", "heal itself live."),
        ("Equilibrio di Nash", "Nash Equilibrium"),
        ("Copia<span", "Copy<span"),
        ("Evidenzia<span", "Highlight<span"),
        ("Esporta come PDF", "Export as PDF"),
        ("Esporta PDF", "Export PDF"),
        ("Nuova scheda", "New tab"),
        ("Chiudi scheda safe", "Safe close tab"),
        ("Salva bozza .md", "Save .md draft"),
        ("Undo ultima scrittura", "Undo last write"),
        ("Invia al telefono", "Send to phone"),
        ("Upgrade immediato per Claude Code · Cursor · Codex · OpenCode", "Instant Upgrade for Claude Code · Cursor · Codex · OpenCode"),
        ("Taglia il", "Cut"),
        ("dei token.", "of tokens."),
        ("più veloce.", "faster."),
        ("Invece di caricare 38 schemi ogni turno, invia solo la toolbox utile.", "Instead of 38 schemas every turn, send only the active toolbox."),
        ("Schema token per chiamata", "Schema tokens per call"),
        ("38 tool caricati", "38 tools loaded"),
        ("8 / 38 tool", "8 / 38 tools"),
        ("38 → 8 tool", "38 → 8 tools"),
        ("Ecosistema connesso · Privacy di serie", "Connected Triad · Privacy by Default"),
        ("e <span style=\"color:var(--cobalt2);\">Android</span> come un solo cervello.", "&amp; <span style=\"color:var(--cobalt2);\">Android</span> as one brain."),
        ("OCR offline Windows.Media.Ocr + indice FTS5 locale + Privacy Shield.", "Offline Windows.Media.Ocr + local FTS5 index + Privacy Shield."),
        ("+ lavagna.jpg → indicizzata!", "+ board.jpg → indexed!"),
        ("PRIVACY SHIELD ATTIVO", "PRIVACY SHIELD ACTIVE"),
        ("0 pixel inviati", "0 pixels leaked"),
        ("ATTENDE APPROVA", "AWAITS APPROVAL"),
        ("Sentinella PC · ricevute SHA-256 · memoria episodica 0 video", "PC Sentinel · SHA-256 receipts · zero-video episodic graph"),
        ("Continuità &amp; Spatial Drop", "Continuity &amp; Spatial Drop"),
        ("lavagna_calcolo.jpg", "whiteboard_calc.jpg"),
        ("Inviata via TLS → OCR offline sul PC", "Sent over TLS → offline OCR on PC"),
        ("✓ Owner Approva: POST /atomic/action", "✓ Owner Approves: POST /atomic/action"),
        ("Sicurezza Supply-Chain · Zero-Tolerance", "Supply-Chain Security · Zero-Tolerance"),
        ("6 attacchi reali.", "6 real attacks."),
        ("6 blocchi istantanei.", "6 instant blocks."),
        ("аtomic-core (cirillico)", "аtomic-core (cyrillic)"),
        ("10 REGOLE", "10 RULES"),
        ("Solo JSON Dichiarativo", "Declarative JSON Only"),
        ("verificato ✓", "verified ✓"),
        ("RAG PDF locale (80 doc)", "Local PDF RAG (80 docs)"),
        ("Worker MCP caldo persistente", "Warm persistent MCP worker"),
        ("Token schema MCP (8 / 38)", "MCP schema tokens (8 / 38)"),
        ("Tool MCP fail-closed", "Fail-closed MCP tools"),
        ("Codice eseguibile nell'Hub", "Executable code in Hub"),
        ("Replay skill &amp; RAG offline", "Skill replay &amp; offline RAG"),
        ("V2.4.0 · 33/33 + 73/73 TEST OK", "V2.4.0 · 33/33 + 73/73 TESTS PASS"),
        ("Lecture_Notes.pdf · pag. 14", "Lecture_Notes.pdf · p. 14"),
        ("Cloud AI: <b>631 MB RAM e zero privacy.</b> AtoMic: <i>300 KB, 4.2 ms, un comando.</i>",
         "Cloud AI: <b>631 MB RAM &amp; zero privacy.</b> AtoMic: <i>300 KB, 4.2 ms, one command.</i>"),
        ("<b>X-Ray UIA in 127 ms.</b> Registra una volta: se cambia un bottone, <i>si ripara da solo.</i>",
         "<b>UIA X-Ray in 127 ms.</b> Record once: if a button changes, <i>it heals itself.</i>"),
        ("Upgrade per <i>Claude Code, Cursor, Codex</i>: <b>-78.9% token</b> e <i>47.5× più veloce.</i>",
         "Upgrade <i>Claude Code, Cursor, Codex</i>: <b>-78.9% tokens</b> &amp; <i>47.5× faster.</i>"),
        ("<b>PC, VIVA e Android</b> uniti. Oscura banca in automatico. Foto → <i>OCR offline.</i>",
         "<b>PC, VIVA &amp; Android</b> unified. Auto-blanks banking. Photo → <i>offline OCR.</i>"),
        ("<b>6 attacchi reali bloccati.</b> Zero codice eseguibile. Solo <i>JSON verificato + kill switch.</i>",
         "<b>6 real attacks blocked.</b> Zero executable code. Only <i>verified JSON + kill switch.</i>"),
        ("<b>Provalo in 5 secondi:</b> <i>python atomic_mcp.py --connect claude-code</i> (MIT).",
         "<b>Try in 5 seconds:</b> <i>python atomic_mcp.py --connect claude-code</i> (MIT)."),
    ]
    for a, b in repls:
        src = src.replace(a, b)
    out = DIR / "scene_v2_en.html"
    out.write_text(src, encoding="utf-8")
    return out


async def make_tts(ffmpeg: str, texts: list[str], voice: str, out_dir: Path, rate: str = "+10%") -> tuple[list[tuple[float, Path]], list[list[float]], float]:
    import edge_tts
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = []
    for idx, text in enumerate(texts, start=1):
        mp3 = out_dir / f"vo_{idx}.mp3"
        await edge_tts.Communicate(text, voice=voice, rate=rate).save(str(mp3))
        dur = probe_duration(ffmpeg, mp3)
        raw.append((mp3, dur))
        print(f"  [{voice}] {idx}/6 dur={dur:.2f}s")
    t = 0.0
    timings, clips = [], []
    for idx, (mp3, dur) in enumerate(raw):
        pre = 0.22
        post = 0.38 if idx < len(raw) - 1 else 0.85
        start, end = round(t, 2), round(t + pre + dur + post, 2)
        timings.append([start, end])
        clips.append((round(t + pre, 2), mp3))
        t = end
    return clips, timings, round(t, 2)


def make_sfx_wav(timings: list[list[float]], total_dur: float, out_wav: Path) -> None:
    n = int(total_dur * SR)
    buf = np.zeros(n, dtype=np.float32)

    def add(sig, start_s, gain=1.0):
        i0 = int(start_s * SR)
        if i0 >= n:
            return
        L = min(len(sig), n - i0)
        buf[i0:i0 + L] += sig[:L] * gain

    def sub_hit(dur=0.48, f0=115.0, f1=38.0):
        t = np.linspace(0, dur, int(SR * dur), endpoint=False)
        freq = f0 * (f1 / f0) ** (t / dur)
        return np.sin(2 * np.pi * np.cumsum(freq) / SR) * np.exp(-t * 6.5) * np.minimum(1.0, t / 0.008)

    def tick(f=1480.0, dur=0.04):
        t = np.linspace(0, dur, int(SR * dur), endpoint=False)
        return np.sin(2 * np.pi * f * t) * np.exp(-t * 90)

    def chime():
        t = np.linspace(0, 0.55, int(SR * 0.55), endpoint=False)
        return (np.sin(2 * np.pi * 587.3 * t) + 0.5 * np.sin(2 * np.pi * 880.0 * t)) * np.exp(-t * 6.0) * np.minimum(1.0, t / 0.01)

    def whoosh(dur=0.45):
        rng = np.random.default_rng(7)
        t = np.linspace(0, dur, int(SR * dur), endpoint=False)
        sm = np.convolve(rng.normal(0, 1, len(t)).astype(np.float32), np.ones(28) / 28, mode="same")
        return sm * (np.sin(np.pi * t / dur) ** 2)

    tb = np.linspace(0, total_dur, n, endpoint=False)
    buf += (0.016 * np.sin(2 * np.pi * 55.0 * tb) * (0.65 + 0.35 * np.sin(2 * np.pi * 0.5 * tb))).astype(np.float32)
    for idx, (a, _) in enumerate(timings):
        add(sub_hit(), max(0.0, a), 0.32 if idx == 0 else 0.22)
    a1s, a1e = timings[0]
    add(chime(), a1s + (a1e - a1s) * 0.28, 0.13)
    a2s, a2e = timings[1]
    for k in range(6):
        add(tick(1100 + k * 90), a2s + (a2e - a2s) * (0.08 + k * 0.03), 0.07)
    add(chime(), a2s + (a2e - a2s) * 0.66, 0.16)
    a3s, a3e = timings[2]
    add(whoosh(0.5), a3s + (a3e - a3s) * 0.16, 0.25)
    a4s, a4e = timings[3]
    add(sub_hit(0.3, 180, 50), a4s + (a4e - a4s) * 0.15, 0.22)
    add(whoosh(0.55), a4s + (a4e - a4s) * 0.48, 0.28)
    add(chime(), a4s + (a4e - a4s) * 0.76, 0.14)
    a5s, a5e = timings[4]
    for i in range(6):
        add(tick(420 + i * 30, 0.06), a5s + (a5e - a5s) * (0.05 + i * 0.09), 0.14)
    add(chime(), a5s + (a5e - a5s) * 0.63, 0.16)
    add(chime(), timings[5][0] + 0.15, 0.15)
    pcm = (np.clip(buf, -0.92, 0.92) * 32767).astype(np.int16)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(SR); wf.writeframes(pcm.tobytes())


def render_frames(html_path: Path, frames_dir: Path, timings: list[list[float]], total_dur: float) -> None:
    from playwright.sync_api import sync_playwright
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    frames_dir.mkdir(parents=True)
    n_frames = int(round(total_dur * FPS))
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge", headless=True)
        page = b.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
        page.goto(html_path.resolve().as_uri(), wait_until="load")
        page.wait_for_timeout(250)
        page.evaluate(f"window.setTimings({json.dumps(timings)}, {total_dur})")
        for i in range(n_frames):
            page.evaluate(f"window.setTime({i/FPS:.4f})")
            page.screenshot(path=str(frames_dir / f"f_{i:04d}.jpg"), type="jpeg", quality=92)
            if (i + 1) % 300 == 0 or i == n_frames - 1:
                print(f"  [{html_path.stem}] {i+1}/{n_frames} frames")
        b.close()


def assemble(ffmpeg: str, frames_dir: Path, sfx_wav: Path, clips: list[tuple[float, Path]], total_dur: float,
             out_sfx: Path | None, out_master: Path, out_gif: Path | None) -> None:
    src_vid = out_sfx or (frames_dir / "_tmp_vid.mp4")
    subprocess.run([
        ffmpeg, "-y", "-framerate", str(FPS), "-i", str(frames_dir / "f_%04d.jpg"),
        "-i", str(sfx_wav), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "medium",
        "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(src_vid),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    cmd = [ffmpeg, "-y", "-i", str(src_vid), "-i", str(sfx_wav)]
    for _, mp3 in clips:
        cmd += ["-i", str(mp3)]
    filters = ["[1:a]volume=0.82[sfx]"]
    labels = ["[sfx]"]
    for idx, (start_s, _) in enumerate(clips, start=2):
        ms = int(start_s * 1000)
        filters.append(f"[{idx}:a]{VOCAL_CHAIN},adelay={ms}|{ms},volume=1.18[v{idx}]")
        labels.append(f"[v{idx}]")
    filters.append("".join(labels) + f"amix=inputs={len(labels)}:normalize=0,apad=whole_dur={total_dur}[aout]")
    cmd += [
        "-filter_complex", ";".join(filters),
        "-map", "0:v", "-map", "[aout]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart", str(out_master),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"MASTER OK: {out_master.name} ({out_master.stat().st_size/1024/1024:.2f} MB, {total_dur:.2f}s)")

    if out_gif:
        subprocess.run([
            ffmpeg, "-y", "-i", str(src_vid),
            "-vf", "fps=9,scale=900:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=112[p];[s1][p]paletteuse=dither=bayer",
            "-loop", "0", str(out_gif),
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"GIF OK: {out_gif.name} ({out_gif.stat().st_size/1024/1024:.2f} MB)")


def write_script(path: Path, title: str, timings, clips, texts, voice: str, total_dur: float) -> None:
    lines = [
        f"# {title} ({total_dur:.1f} s · `{voice}`)",
        "",
        "| Timecode | Audio | Script |",
        "| :--- | :---: | :--- |",
    ]
    for (a, b), (as_, _), txt in zip(timings, clips, texts):
        lines.append(f"| `{a:.2f} – {b:.2f} s` | `@{as_:.2f} s` | *\"{txt}\"* |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    ffmpeg = get_ffmpeg()
    print(f"VOICES: IT={IT_VOICE} | EN={EN_VOICE}")
    en_html = make_en_html()

    # 1. Italian Studio Master
    it_audio = DIR / "_audio_it_studio"
    it_frames = DIR / "_frames_it_studio"
    it_clips, it_timings, it_dur = asyncio.run(make_tts(ffmpeg, IT_TEXTS, IT_VOICE, it_audio, rate="+10%"))
    it_sfx = it_audio / "sfx.wav"
    make_sfx_wav(it_timings, it_dur, it_sfx)
    write_script(DIR / "voiceover_script_v2_it.md", "Voice-Over Script v2 (IT)", it_timings, it_clips, IT_TEXTS, IT_VOICE, it_dur)
    render_frames(DIR / "scene_v2.html", it_frames, it_timings, it_dur)
    assemble(ffmpeg, it_frames, it_sfx, it_clips, it_dur,
             DIR / "atomic_v2_sfx_only_1080p.mp4",
             DIR / "atomic_v2_master_it_studio_1080p.mp4",
             None)
    shutil.rmtree(it_frames, ignore_errors=True)

    # 2. English Launch Film Master
    en_audio = DIR / "_audio_en_studio"
    en_frames = DIR / "_frames_en_studio"
    en_clips, en_timings, en_dur = asyncio.run(make_tts(ffmpeg, EN_TEXTS, EN_VOICE, en_audio, rate="+6%"))
    en_sfx = en_audio / "sfx.wav"
    make_sfx_wav(en_timings, en_dur, en_sfx)
    write_script(DIR / "voiceover_script_v2_en.md", "Voice-Over Script v2 (EN)", en_timings, en_clips, EN_TEXTS, EN_VOICE, en_dur)
    render_frames(en_html, en_frames, en_timings, en_dur)
    assemble(ffmpeg, en_frames, en_sfx, en_clips, en_dur,
             DIR / "atomic_v2_sfx_only_en_1080p.mp4",
             DIR / "atomic_v2_master_en_1080p.mp4",
             DIR / "atomic_v2_preview_en.gif")
    shutil.rmtree(en_frames, ignore_errors=True)
    print("BILINGUAL STUDIO BUILD COMPLETE!")


if __name__ == "__main__":
    main()
