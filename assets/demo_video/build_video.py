#!/usr/bin/env python3
"""
Renders the auto-synced 1080p AtoMic v2.4.0 launch video (zero audio overlap):
  - atomic_demo_silent_1080p.mp4   (clean video, ready for custom voice-over)
  - atomic_demo_vo_it_1080p.mp4    (muxed with synced Italian edge-tts narration)
  - atomic_demo_preview.gif        (crisp README preview GIF)
"""
from __future__ import annotations

import asyncio
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

DIR = Path(__file__).resolve().parent
ATOMIC_LIBS = DIR.parents[1] / "libs"
if ATOMIC_LIBS.exists() and str(ATOMIC_LIBS) not in sys.path:
    sys.path.insert(0, str(ATOMIC_LIBS))

SCRATCH_FFMPEG = Path(
    r"C:\Users\tobia\.gemini\antigravity\brain\fd5b7da1-345a-497b-993f-6c16d06610eb\scratch\vidvenv\Scripts\python.exe"
)

FPS = 30
OUT_SILENT = DIR / "atomic_demo_silent_1080p.mp4"
OUT_VO = DIR / "atomic_demo_vo_it_1080p.mp4"
OUT_GIF = DIR / "atomic_demo_preview.gif"
AUDIO_DIR = DIR / "_audio"
FRAMES_DIR = DIR / "_frames"

VO_TEXTS = [
    "Paghi venti euro al mese per i PDF? Questo è AtoMic: trecento kilobyte, gratis, sul tuo PC.",
    "Ottanta PDF: trova la pagina esatta in quattro millisecondi, zero byte sul cloud.",
    "Premi Rec una volta e ripeti a zero token. Se un bottone cambia, si aggiusta da solo.",
    "Apri la banca e si oscura. Foto dal telefono: arriva già leggibile nei PDF.",
    "Zero codice nella community: solo JSON verificato e kill switch.",
    "AtoMic, VIVA e atomic-skills-hub. Open source, MIT, zero euro.",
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
    h, mn, s = int(m.group(1)), int(m.group(2)), float(m.group(3))
    return h * 3600 + mn * 60 + s


async def make_tts_clips(ffmpeg: str, voice: str = "it-IT-DiegoNeural") -> tuple[list[tuple[float, Path]], list[list[float]], float]:
    import edge_tts
    AUDIO_DIR.mkdir(exist_ok=True)
    raw_clips: list[tuple[Path, float]] = []
    for idx, text in enumerate(VO_TEXTS, start=1):
        out = AUDIO_DIR / f"vo_{idx}.mp3"
        try:
            comm = edge_tts.Communicate(text, voice=voice, rate="+18%")
            await comm.save(str(out))
        except Exception:
            comm = edge_tts.Communicate(text, voice="it-IT-ElsaNeural", rate="+18%")
            await comm.save(str(out))
        dur = probe_duration(ffmpeg, out)
        raw_clips.append((out, dur))
        print(f"TTS OK [{idx}/6] dur={dur:.2f}s -> {out.name}")

    # Compute strictly non-overlapping scene windows directly from real audio durations!
    t = 0.0
    clips: list[tuple[float, Path]] = []
    timings: list[list[float]] = []
    for idx, (path, dur) in enumerate(raw_clips):
        pad_pre = 0.20
        pad_post = 0.45 if idx < len(raw_clips) - 1 else 0.70
        start = round(t, 2)
        end = round(t + pad_pre + dur + pad_post, 2)
        timings.append([start, end])
        clips.append((round(t + pad_pre, 2), path))
        t = end
    return clips, timings, round(t, 2)


def render_frames(timings: list[list[float]], total_dur: float) -> None:
    from playwright.sync_api import sync_playwright
    if FRAMES_DIR.exists():
        shutil.rmtree(FRAMES_DIR)
    FRAMES_DIR.mkdir(parents=True)
    n_frames = int(round(total_dur * FPS))
    url = (DIR / "scene.html").resolve().as_uri()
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
            if (i + 1) % 200 == 0 or i == n_frames - 1:
                print(f"RENDERED {i+1}/{n_frames} frames ({t:.1f}s / {total_dur:.1f}s)")
        browser.close()


def assemble(ffmpeg: str, clips: list[tuple[float, Path]], total_dur: float) -> None:
    subprocess.run([
        ffmpeg, "-y",
        "-framerate", str(FPS),
        "-i", str(FRAMES_DIR / "f_%04d.jpg"),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "19", "-preset", "medium",
        "-movflags", "+faststart",
        str(OUT_SILENT),
    ], check=True)
    print(f"MP4 SILENT OK: {OUT_SILENT} ({OUT_SILENT.stat().st_size/1024/1024:.2f} MB)")

    cmd = [ffmpeg, "-y", "-i", str(OUT_SILENT)]
    for _, p in clips:
        cmd += ["-i", str(p)]
    filters = []
    labels = []
    for idx, (start_s, _) in enumerate(clips, start=1):
        ms = int(start_s * 1000)
        filters.append(f"[{idx}:a]adelay={ms}|{ms},volume=1.0[a{idx}]")
        labels.append(f"[a{idx}]")
    filters.append("".join(labels) + f"amix=inputs={len(clips)}:normalize=0,apad=whole_dur={total_dur}[aout]")
    cmd += [
        "-filter_complex", ";".join(filters),
        "-map", "0:v", "-map", "[aout]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart",
        str(OUT_VO),
    ]
    subprocess.run(cmd, check=True)
    print(f"MP4 VO OK: {OUT_VO} ({OUT_VO.stat().st_size/1024/1024:.2f} MB)")

    subprocess.run([
        ffmpeg, "-y", "-i", str(OUT_SILENT),
        "-vf", "fps=9,scale=900:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=96[p];[s1][p]paletteuse=dither=bayer",
        "-loop", "0",
        str(OUT_GIF),
    ], check=True)
    print(f"GIF OK: {OUT_GIF} ({OUT_GIF.stat().st_size/1024/1024:.2f} MB)")


def main() -> None:
    ffmpeg = get_ffmpeg()
    clips, timings, total_dur = asyncio.run(make_tts_clips(ffmpeg))
    print("SYNCED TIMINGS:", timings, "TOTAL:", total_dur)
    # Write synced script with exact measured timecodes
    md = [
        f"# Voice-Over Script (Italiano) — AtoMic `v2.4.0` Demo ({total_dur:.1f} s)",
        "",
        "Usa **`atomic_demo_silent_1080p.mp4`** se vuoi registrare la tua voce sopra, oppure **`atomic_demo_vo_it_1080p.mp4`** (già sincronizzato, zero sovrapposizioni).",
        "",
        "| Timecode scena | Audio | Testo |",
        "| :--- | :---: | :--- |",
    ]
    for i, ((a, b), (as_, _), txt) in enumerate(zip(timings, clips, VO_TEXTS), start=1):
        md.append(f"| `{a:.2f} – {b:.2f} s` | `@{as_:.2f} s` | *\"{txt}\"* |")
    (DIR / "voiceover_script_it.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    render_frames(timings, total_dur)
    assemble(ffmpeg, clips, total_dur)
    shutil.rmtree(FRAMES_DIR, ignore_errors=True)
    print("ALL DONE! DURATION:", total_dur)


if __name__ == "__main__":
    main()
