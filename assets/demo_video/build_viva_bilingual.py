#!/usr/bin/env python3
"""
Builds the matching Carbon/Ember/Cobalt Launch Films for VIVA & VIVA Hub (IT + EN):
  - viva_hub_master_it_1080p.mp4     (it-IT-GiuseppeMultilingualNeural + SM7B vocal chain + SFX)
  - viva_hub_sfx_only_it_1080p.mp4   (SFX only, ready for your own voice-over)
  - viva_hub_master_en_1080p.mp4     (en-US-BrianMultilingualNeural + SM7B vocal chain + SFX)
  - viva_hub_sfx_only_en_1080p.mp4   (SFX only)
  - viva_hub_preview_en.gif
  - voiceover_script_viva_it.md / voiceover_script_viva_en.md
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

IT_VOICE = "it-IT-GiuseppeMultilingualNeural"
EN_VOICE = "en-US-BrianMultilingualNeural"

IT_TEXTS = [
    "AtoMic è la mano sul PC. VIVA è il sistema nervoso che unisce VIVA Desktop, Android e l'Hub delle skill.",
    "VIVA Desktop mette PDF, Sentinella, Privacy Shield e installazione skill in Dry Run dentro una sola console locale.",
    "VIVA Android porta il PC in tasca: pairing QR TLS senza USB, foto con Spatial Drop e approvazione umana obbligatoria.",
    "VIVA Hub usa GitHub come registry a costo zero: ogni pull request passa dieci regole, audit autore e kill switch.",
    "Ogni pacchetto ha un livello di fiducia da T zero a T tre, proprietà immutabile e diff semantico anti rug pull.",
    "AtoMic, VIVA e Hub. Open source, MIT, pronti oggi.",
]

EN_TEXTS = [
    "AtoMic is the hands on your PC. VIVA is the nervous system uniting Desktop, Android, and the Skills Hub.",
    "VIVA Desktop brings PDF search, PC Sentinel, Privacy Shield, and Dry Run skill installs into one local console.",
    "VIVA Android puts your PC in your pocket: TLS-pinned QR pairing without USB, Spatial Drop, and explicit owner approval.",
    "VIVA Hub runs on GitHub at zero server cost. Every pull request passes ten payload rules, author audit, and a kill switch.",
    "Every package carries a T0 to T3 trust tier, immutable owner binding, and semantic diffs against silent rug pulls.",
    "AtoMic, VIVA, and Hub. Open source, MIT, ready today.",
]


def get_ffmpeg() -> str:
    return subprocess.check_output(
        [str(SCRATCH_FFMPEG), "-c", "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"],
        text=True,
    ).strip()


def probe_duration(ffmpeg: str, path: Path) -> float:
    proc = subprocess.run([ffmpeg, "-i", str(path)], capture_output=True, text=True)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", proc.stderr)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 5.0


def make_en_html() -> Path:
    src = (DIR / "scene_viva_it.html").read_text(encoding="utf-8")
    repls = [
        ('lang="it"', 'lang="en"'),
        ("Oltre il singolo PC", "Beyond One Machine"),
        ("AtoMic è la mano.", "AtoMic is the hands."),
        ("è il sistema nervoso.", "is the nervous system."),
        ("Centro di controllo locale per PDF, agenti, Sentinella PC, continuità e installazione skill.",
         "Local control center for PDFs, agents, PC Sentinel, continuity, and skill installs."),
        ("IN TASCA", "IN YOUR POCKET"),
        ("Jetpack Compose UI, QR TLS pinnato, ricerca PDF, Spatial Drop e approvazione remota.",
         "Jetpack Compose UI, TLS-pinned QR, PDF search, Spatial Drop, and remote approval."),
        ("Registry GitHub a costo 0 € con skill 100% JSON dichiarativo, audit autori e kill switch.",
         "$0 GitHub registry with 100% declarative JSON skills, author audit, and kill switch."),
        ("73/73 TEST OK", "73/73 TESTS PASS"),
        ("01 · VIVA Desktop (Strumenti → AtoMic)", "01 · VIVA Desktop (Tools → AtoMic)"),
        ("Una sola console per", "One console for"),
        ("tutto</span> il tuo PC.", "your entire</span> PC."),
        ("Progetti", "Projects"),
        ("Agenti ROMA", "ROMA Agents"),
        ("Strumenti → AtoMic", "Tools → AtoMic"),
        ("Impostazioni (QR TLS)", "Settings (QR TLS)"),
        ("Sentinella: VERDE", "Sentinel: GREEN"),
        ("Worker MCP caldo", "Warm MCP worker"),
        ("Memoria episodica", "Episodic memory"),
        ("0 video", "0 video"),
        ("Abbinamento phone", "Phone pairing"),
        ("Vedi PC (Privacy Shield)", "View PC (Privacy Shield)"),
        ("Appunti", "Clipboard"),
        ("Apri ultimo Drop", "Open last Drop"),
        ("Abbina Android (QR TLS)", "Pair Android (QR TLS)"),
        ("COMMUNITY HUB · INSTALLA IN DRY RUN", "COMMUNITY HUB · INSTALL IN DRY RUN"),
        ("Il tuo PC in tasca.", "Your PC in your pocket."),
        ("Senza cloud.", "Zero cloud."),
        ("Memoria", "Memory"),
        ("RICERCA SUL PC · 4.2 MS", "PC SEARCH · 4.2 MS"),
        ("App bancaria aperta: screenshot bloccato", "Banking app open: capture blocked"),
        ("Invia foto / PDF al PC (Spatial Drop)", "Send photo / PDF to PC (Spatial Drop)"),
        ("Pairing QR con certificato fissato", "TLS-pinned QR pairing"),
        ("Invito monouso da 5 minuti. Nessun token mostrato.", "5-minute single-use invite. Token never shown."),
        ("Spatial Drop → OCR offline nel RAG", "Spatial Drop → offline OCR to RAG"),
        ("Foto lavagna dal telefono → cercabile sul PC in secondi.", "Snap a whiteboard → searchable on PC in seconds."),
        ("Approvazione umana esplicita", "Explicit owner approval"),
        ("Nessuna azione GUI remota parte senza il tuo OK.", "No remote GUI action runs without your OK."),
        ("GitHub come registry.", "GitHub as a registry."),
        ("Costo server: $0.", "Server cost: $0."),
        ("Solo file .atomic-skill in JSON", "Declarative .atomic-skill JSON only"),
        ("10 Regole", "10 Rules"),
        ("No exec, URL jail, anti-PII, anti-bidi", "No exec, URL jail, anti-PII, anti-bidi"),
        ("github_user_id, età, omoglifi", "github_user_id, age, homoglyphs"),
        ("revoked.json blocca SHA-256 live", "revoked.json blocks SHA-256 live"),
        ("Tier T0–T3 + capability pinning", "T0–T3 tiers + capability pinning"),
        ("4 SKILL", "4 SKILLS"),
        ("Fiducia verificabile · Anti-Rug-Pull", "Verifiable Trust · Anti-Rug-Pull"),
        ("Sai <span style=\"color:var(--cobalt2);\">chi</span> l'ha scritta. Sai <span style=\"color:var(--ember2);\">cosa</span> tocca.",
         "Know <span style=\"color:var(--cobalt2);\">who</span> wrote it. Know <span style=\"color:var(--ember2);\">what</span> it touches."),
        ("Account nuovo (&lt;30 gg) o import manuale → solo Dry Run", "New account (&lt;30d) or manual import → Dry Run only"),
        ("QUARANTENA", "QUARANTINE"),
        ("10 regole statiche + account maturo + review manuale", "10 static rules + mature account + manual review"),
        ("Storico pulito, 0 revoche, commit firmati", "Clean history, 0 revocations, signed commits"),
        ("Ownership legata a", "Ownership bound to immutable"),
        ("immutabile", ""),
        ("Nessun update silenzioso.", "No silent updates."),
        ("nuovo dominio:", "new domain:"),
        ("(riconferma richiesta)", "(re-approval required)"),
        ("Metadati passati agli LLM isolati in", "Metadata passed to LLMs isolated in"),
        ("Skill dichiarative verificate", "Verified declarative skills"),
        ("Livelli fiducia autore", "Author trust tiers"),
        ("Infrastruttura Hub (GitHub)", "Hub infrastructure (GitHub)"),
        ("Test VIVA Desktop &amp; Bridge", "VIVA Desktop &amp; Bridge tests"),
        ("Righe di codice eseguibile", "Lines of executable code"),
        ("Pairing Android senza USB", "USB-free Android pairing"),
        ("AtoMic è la mano sul PC. <b>VIVA</b> collega <i>Desktop, Android e Hub</i>.",
         "AtoMic is the hands on PC. <b>VIVA</b> unites <i>Desktop, Android &amp; Hub</i>."),
        ("<b>VIVA Desktop</b>: PDF, Sentinella, Privacy Shield e Hub in una sola console.",
         "<b>VIVA Desktop</b>: PDFs, Sentinel, Privacy Shield &amp; Hub in one console."),
        ("<b>VIVA Android</b>: QR TLS senza USB, <i>Spatial Drop</i> e approvazione umana.",
         "<b>VIVA Android</b>: USB-free QR TLS, <i>Spatial Drop</i> &amp; owner approval."),
        ("<b>VIVA Hub</b>: GitHub come registry a <i>costo 0 €</i>. Solo JSON dichiarativo.",
         "<b>VIVA Hub</b>: $0 GitHub registry. <i>Declarative JSON only.</i>"),
        ("Tier <b>T0–T3</b>, ownership <i>github_user_id</i>, diff semantico e kill switch.",
         "<b>T0–T3</b> tiers, <i>github_user_id</i> binding, semantic diffs &amp; kill switch."),
        ("<b>AtoMic × VIVA × Hub.</b> Open source, MIT, pronto oggi.",
         "<b>AtoMic × VIVA × Hub.</b> Open source, MIT, ready today."),
    ]
    for a, b in repls:
        src = src.replace(a, b)
    out = DIR / "scene_viva_en.html"
    out.write_text(src, encoding="utf-8")
    return out


async def make_tts(ffmpeg, texts, voice, out_dir, rate="+10%"):
    import edge_tts
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = []
    for i, txt in enumerate(texts, 1):
        mp3 = out_dir / f"vo_{i}.mp3"
        await edge_tts.Communicate(txt, voice=voice, rate=rate).save(str(mp3))
        d = probe_duration(ffmpeg, mp3)
        raw.append((mp3, d))
        print(f"  [{voice}] {i}/6 dur={d:.2f}s")
    t = 0.0
    timings, clips = [], []
    for i, (mp3, d) in enumerate(raw):
        pre, post = 0.22, (0.38 if i < len(raw) - 1 else 0.85)
        timings.append([round(t, 2), round(t + pre + d + post, 2)])
        clips.append((round(t + pre, 2), mp3))
        t += pre + d + post
    return clips, timings, round(t, 2)


def make_sfx(timings, total_dur, out_wav):
    n = int(total_dur * SR)
    buf = np.zeros(n, dtype=np.float32)

    def add(sig, s, g=1.0):
        i0 = int(s * SR)
        if i0 < n:
            L = min(len(sig), n - i0)
            buf[i0:i0 + L] += sig[:L] * g

    def sub(dur=0.46, f0=120.0, f1=40.0):
        t = np.linspace(0, dur, int(SR * dur), endpoint=False)
        freq = f0 * (f1 / f0) ** (t / dur)
        return np.sin(2 * np.pi * np.cumsum(freq) / SR) * np.exp(-t * 6.5) * np.minimum(1.0, t / 0.008)

    def chime():
        t = np.linspace(0, 0.55, int(SR * 0.55), endpoint=False)
        return (np.sin(2 * np.pi * 523.25 * t) + 0.5 * np.sin(2 * np.pi * 783.99 * t)) * np.exp(-t * 5.8)

    def tick(f=1260.0):
        t = np.linspace(0, 0.045, int(SR * 0.045), endpoint=False)
        return np.sin(2 * np.pi * f * t) * np.exp(-t * 85)

    tb = np.linspace(0, total_dur, n, endpoint=False)
    buf += (0.015 * np.sin(2 * np.pi * 65.4 * tb) * (0.65 + 0.35 * np.sin(2 * np.pi * 0.45 * tb))).astype(np.float32)
    for i, (a, b) in enumerate(timings):
        add(sub(), max(0.0, a), 0.30 if i == 0 else 0.22)
        if i in (0, 3, 4):
            for k in range(3):
                add(tick(950 + k * 140), a + (b - a) * (0.1 + k * 0.14), 0.09)
        if i in (2, 5):
            add(chime(), a + (b - a) * 0.6, 0.15)
    pcm = (np.clip(buf, -0.92, 0.92) * 32767).astype(np.int16)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(SR); wf.writeframes(pcm.tobytes())


def render(html_path, frames_dir, timings, total_dur):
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
                print(f"  [{html_path.stem}] {i+1}/{n_frames}")
        b.close()


def assemble(ffmpeg, frames_dir, sfx_wav, clips, total_dur, out_sfx, out_master, out_gif=None):
    subprocess.run([
        ffmpeg, "-y", "-framerate", str(FPS), "-i", str(frames_dir / "f_%04d.jpg"),
        "-i", str(sfx_wav), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "medium",
        "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out_sfx),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    cmd = [ffmpeg, "-y", "-i", str(out_sfx), "-i", str(sfx_wav)]
    for _, mp3 in clips:
        cmd += ["-i", str(mp3)]
    filters = ["[1:a]volume=0.82[sfx]"]
    labels = ["[sfx]"]
    for idx, (s, _) in enumerate(clips, start=2):
        ms = int(s * 1000)
        filters.append(f"[{idx}:a]{VOCAL_CHAIN},adelay={ms}|{ms},volume=1.18[v{idx}]")
        labels.append(f"[v{idx}]")
    filters.append("".join(labels) + f"amix=inputs={len(labels)}:normalize=0,apad=whole_dur={total_dur}[aout]")
    cmd += ["-filter_complex", ";".join(filters), "-map", "0:v", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out_master)]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"OK: {out_master.name} ({out_master.stat().st_size/1024/1024:.2f} MB, {total_dur:.2f}s)")
    if out_gif:
        subprocess.run([
            ffmpeg, "-y", "-i", str(out_sfx),
            "-vf", "fps=9,scale=900:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=112[p];[s1][p]paletteuse=dither=bayer",
            "-loop", "0", str(out_gif),
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"GIF: {out_gif.name} ({out_gif.stat().st_size/1024/1024:.2f} MB)")


def main():
    ffmpeg = get_ffmpeg()
    en_html = make_en_html()
    for tag, html, texts, voice, rate, make_gif in [
        ("it", DIR / "scene_viva_it.html", IT_TEXTS, IT_VOICE, "+10%", False),
        ("en", en_html, EN_TEXTS, EN_VOICE, "+6%", True),
    ]:
        adir, fdir = DIR / f"_audio_viva_{tag}", DIR / f"_frames_viva_{tag}"
        clips, timings, total = asyncio.run(make_tts(ffmpeg, texts, voice, adir, rate=rate))
        sfx = adir / "sfx.wav"
        make_sfx(timings, total, sfx)
        md = [f"# VIVA & VIVA Hub Script ({tag.upper()}, {total:.1f}s · `{voice}`)", "", "| Timecode | Audio | Script |", "| :--- | :---: | :--- |"]
        for (a, b), (s, _), txt in zip(timings, clips, texts):
            md.append(f"| `{a:.2f} – {b:.2f} s` | `@{s:.2f} s` | *\"{txt}\"* |")
        (DIR / f"voiceover_script_viva_{tag}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
        render(html, fdir, timings, total)
        assemble(ffmpeg, fdir, sfx, clips, total,
                 DIR / f"viva_hub_sfx_only_{tag}_1080p.mp4",
                 DIR / f"viva_hub_master_{tag}_1080p.mp4",
                 (DIR / "viva_hub_preview_en.gif") if make_gif else None)
        shutil.rmtree(fdir, ignore_errors=True)
    print("VIVA & HUB BILINGUAL COMPLETE!")


if __name__ == "__main__":
    main()
