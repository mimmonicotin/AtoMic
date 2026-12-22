#!/usr/bin/env python3
"""
Builds AtoMic v2.4.0 Flagship Launch Film v2 (Carbon / Atomic Ember / Cobalt):
  - Procedural cinematic SFX track (sub-bass hits, UI ticks, laser sweep, lock chime)
  - Strictly non-overlapping Italian edge-tts narration (auto-measured durations)
  - Outputs:
      atomic_v2_sfx_only_1080p.mp4   (cinematic SFX, ready for your own voice-over!)
      atomic_v2_master_it_1080p.mp4  (SFX + synced Italian voice-over)
      atomic_v2_preview.gif          (README preview GIF)
"""
from __future__ import annotations

import asyncio
import json
import math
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
AUDIO_DIR = DIR / "_audio_v2"
FRAMES_DIR = DIR / "_frames_v2"
OUT_SFX = DIR / "atomic_v2_sfx_only_1080p.mp4"
OUT_MASTER = DIR / "atomic_v2_master_it_1080p.mp4"
OUT_GIF = DIR / "atomic_v2_preview.gif"

VO_TEXTS = [
    "Un'AI cloud ti fa aspettare e ti pesa seicento mega. AtoMic pesa trecento kilobyte: quattro millisecondi, zero euro.",
    "Vede ogni bottone su Windows in centoventisette millisecondi. Registra una volta: se cambia nome, si aggiusta da solo.",
    "Collegato a Claude Code o Cursor, taglia il settantanove percento dei token e risponde quarantasette volte più veloce.",
    "PC, VIVA Desktop e Android lavorano insieme. Apri la banca e si oscura. Foto dal telefono: già indicizzata nei PDF.",
    "Sei attacchi reali bloccati all'istante: zero codice eseguibile nella community, solo JSON verificato e kill switch.",
    "AtoMic, VIVA e atomic-skills-hub. Open source, pronto oggi.",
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


async def make_tts(ffmpeg: str) -> tuple[list[tuple[float, Path]], list[list[float]], float]:
    import edge_tts
    AUDIO_DIR.mkdir(exist_ok=True)
    raw = []
    for idx, text in enumerate(VO_TEXTS, start=1):
        out = AUDIO_DIR / f"vo_{idx}.mp3"
        try:
            await edge_tts.Communicate(text, voice="it-IT-DiegoNeural", rate="+20%").save(str(out))
        except Exception:
            await edge_tts.Communicate(text, voice="it-IT-ElsaNeural", rate="+20%").save(str(out))
        dur = probe_duration(ffmpeg, out)
        raw.append((out, dur))
        print(f"TTS [{idx}/6] dur={dur:.2f}s")

    t = 0.0
    timings, clips = [], []
    for idx, (path, dur) in enumerate(raw):
        pre = 0.22
        post = 0.40 if idx < len(raw) - 1 else 0.85
        start = round(t, 2)
        end = round(t + pre + dur + post, 2)
        timings.append([start, end])
        clips.append((round(t + pre, 2), path))
        t = end
    return clips, timings, round(t, 2)


def make_sfx_wav(timings: list[list[float]], total_dur: float, out_wav: Path) -> None:
    """Procedural subtle cinematic sound bed (sub-bass hits, ticks, whoosh, lock chime)."""
    n = int(total_dur * SR)
    buf = np.zeros(n, dtype=np.float32)

    def add(sig: np.ndarray, start_s: float, gain: float = 1.0):
        i0 = int(start_s * SR)
        if i0 >= n:
            return
        L = min(len(sig), n - i0)
        buf[i0:i0 + L] += sig[:L] * gain

    def sub_hit(dur=0.48, f0=115.0, f1=38.0):
        t = np.linspace(0, dur, int(SR * dur), endpoint=False)
        freq = f0 * (f1 / f0) ** (t / dur)
        phase = 2 * np.pi * np.cumsum(freq) / SR
        env = np.exp(-t * 6.5) * np.minimum(1.0, t / 0.008)
        return np.sin(phase) * env

    def tick(f=1480.0, dur=0.04):
        t = np.linspace(0, dur, int(SR * dur), endpoint=False)
        return np.sin(2 * np.pi * f * t) * np.exp(-t * 90)

    def chime():
        t = np.linspace(0, 0.55, int(SR * 0.55), endpoint=False)
        s = (np.sin(2 * np.pi * 587.3 * t) + 0.5 * np.sin(2 * np.pi * 880.0 * t)) * np.exp(-t * 6.0)
        return s * np.minimum(1.0, t / 0.01)

    def whoosh(dur=0.45):
        rng = np.random.default_rng(7)
        t = np.linspace(0, dur, int(SR * dur), endpoint=False)
        noise = rng.normal(0, 1, len(t)).astype(np.float32)
        env = np.sin(np.pi * t / dur) ** 2
        # simple moving-average smooth for airy swoosh
        k = 28
        sm = np.convolve(noise, np.ones(k) / k, mode="same")
        return sm * env

    # Very subtle dark pulse bed (quiet so VO dominates)
    tb = np.linspace(0, total_dur, n, endpoint=False)
    bed = 0.018 * np.sin(2 * np.pi * 55.0 * tb) * (0.65 + 0.35 * np.sin(2 * np.pi * 0.5 * tb))
    buf += bed.astype(np.float32)

    # Scene cut sub-bass impacts
    for idx, (a, _b) in enumerate(timings):
        add(sub_hit(), max(0.0, a), gain=0.34 if idx == 0 else 0.25)

    # Act 1 done stamp
    a1s, a1e = timings[0]
    add(chime(), a1s + (a1e - a1s) * 0.28, gain=0.14)

    # Act 2 X-Ray ticks + self-heal chime
    a2s, a2e = timings[1]
    for k in range(6):
        add(tick(1100 + k * 90), a2s + (a2e - a2s) * (0.08 + k * 0.03), gain=0.08)
    add(chime(), a2s + (a2e - a2s) * 0.66, gain=0.18)

    # Act 3 tool collapse swoosh
    a3s, a3e = timings[2]
    add(whoosh(0.5), a3s + (a3e - a3s) * 0.16, gain=0.28)

    # Act 4 shutter slam + drop swoosh
    a4s, a4e = timings[3]
    add(sub_hit(0.3, 180, 50), a4s + (a4e - a4s) * 0.15, gain=0.24)
    add(whoosh(0.55), a4s + (a4e - a4s) * 0.48, gain=0.32)
    add(chime(), a4s + (a4e - a4s) * 0.76, gain=0.16)

    # Act 5 rapid red-team deflection ticks + verified pass chime
    a5s, a5e = timings[4]
    for i in range(6):
        add(tick(420 + i * 30, 0.06), a5s + (a5e - a5s) * (0.05 + i * 0.09), gain=0.16)
    add(chime(), a5s + (a5e - a5s) * 0.63, gain=0.18)

    # Act 6 lockup hit
    add(chime(), timings[5][0] + 0.15, gain=0.16)

    buf = np.clip(buf, -0.92, 0.92)
    pcm = (buf * 32767).astype(np.int16)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())
    print(f"SFX WAV OK: {out_wav.name} ({total_dur:.2f}s)")


def render_frames(timings: list[list[float]], total_dur: float) -> None:
    from playwright.sync_api import sync_playwright
    if FRAMES_DIR.exists():
        shutil.rmtree(FRAMES_DIR)
    FRAMES_DIR.mkdir(parents=True)
    n_frames = int(round(total_dur * FPS))
    url = (DIR / "scene_v2.html").resolve().as_uri()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
        page.goto(url, wait_until="load")
        page.wait_for_timeout(250)
        page.evaluate(f"window.setTimings({json.dumps(timings)}, {total_dur})")
        for i in range(n_frames):
            t = i / FPS
            page.evaluate(f"window.setTime({t:.4f})")
            page.screenshot(path=str(FRAMES_DIR / f"f_{i:04d}.jpg"), type="jpeg", quality=92)
            if (i + 1) % 250 == 0 or i == n_frames - 1:
                print(f"RENDERED {i+1}/{n_frames} ({t:.1f}s/{total_dur:.1f}s)")
        browser.close()


def assemble(ffmpeg: str, sfx_wav: Path, clips: list[tuple[float, Path]], total_dur: float) -> None:
    # 1. SFX-only master (ready for user's own voice-over)
    subprocess.run([
        ffmpeg, "-y",
        "-framerate", str(FPS),
        "-i", str(FRAMES_DIR / "f_%04d.jpg"),
        "-i", str(sfx_wav),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "medium",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart",
        str(OUT_SFX),
    ], check=True)
    print(f"MP4 SFX-ONLY OK: {OUT_SFX.name} ({OUT_SFX.stat().st_size/1024/1024:.2f} MB)")

    # 2. SFX + Italian Voice-Over master
    cmd = [ffmpeg, "-y", "-i", str(OUT_SFX), "-i", str(sfx_wav)]
    for _, p in clips:
        cmd += ["-i", str(p)]
    filters = ["[1:a]volume=0.85[sfx]"]
    labels = ["[sfx]"]
    for idx, (start_s, _) in enumerate(clips, start=2):
        ms = int(start_s * 1000)
        filters.append(f"[{idx}:a]adelay={ms}|{ms},volume=1.15[v{idx}]")
        labels.append(f"[v{idx}]")
    filters.append("".join(labels) + f"amix=inputs={len(labels)}:normalize=0,apad=whole_dur={total_dur}[aout]")
    cmd += [
        "-filter_complex", ";".join(filters),
        "-map", "0:v", "-map", "[aout]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart",
        str(OUT_MASTER),
    ]
    subprocess.run(cmd, check=True)
    print(f"MP4 MASTER VO OK: {OUT_MASTER.name} ({OUT_MASTER.stat().st_size/1024/1024:.2f} MB)")

    # 3. Preview GIF
    subprocess.run([
        ffmpeg, "-y", "-i", str(OUT_SFX),
        "-vf", "fps=9,scale=900:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=112[p];[s1][p]paletteuse=dither=bayer",
        "-loop", "0",
        str(OUT_GIF),
    ], check=True)
    print(f"GIF OK: {OUT_GIF.name} ({OUT_GIF.stat().st_size/1024/1024:.2f} MB)")


def main() -> None:
    ffmpeg = get_ffmpeg()
    clips, timings, total_dur = asyncio.run(make_tts(ffmpeg))
    print("TIMINGS:", timings, "TOTAL:", total_dur)
    sfx_wav = AUDIO_DIR / "sfx.wav"
    make_sfx_wav(timings, total_dur, sfx_wav)

    md = [
        f"# Voice-Over Script v2 (Italiano) — AtoMic × VIVA Launch Film ({total_dur:.1f} s)",
        "",
        "- Usa **`atomic_v2_sfx_only_1080p.mp4`** (ha già gli effetti sonori cinematografici!) per registrare la **tua voce** sopra.",
        "- Oppure usa **`atomic_v2_master_it_1080p.mp4`** (SFX + voce AI italiana già sincronizzata).",
        "",
        "| Timecode | Voce | Testo |",
        "| :--- | :---: | :--- |",
    ]
    for (a, b), (as_, _), txt in zip(timings, clips, VO_TEXTS):
        md.append(f"| `{a:.2f} – {b:.2f} s` | `@{as_:.2f} s` | *\"{txt}\"* |")
    (DIR / "voiceover_script_v2_it.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    render_frames(timings, total_dur)
    assemble(ffmpeg, sfx_wav, clips, total_dur)
    shutil.rmtree(FRAMES_DIR, ignore_errors=True)
    print("V2 ALL DONE!")


if __name__ == "__main__":
    main()
