"""
win_ocr.py — Native Offline Windows OCR via Windows.Media.Ocr (0 GPU, 0 API, 0 pip deps).

Extracts text from whiteboard/note photos arriving via Spatial Drop so they become
instantly searchable inside AtoMic's SQLite FTS5 RAG. Gracefully returns unavailable
on non-Windows or if the OS OCR language pack is missing.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".bmp"})

_PS_OCR = r"""
$ErrorActionPreference = 'Stop'
$imgPath = $env:ATOMIC_OCR_FILE
if (-not (Test-Path -LiteralPath $imgPath)) { throw 'file_missing' }
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
  $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]
function Await($WinRtTask, $ResultType) {
  $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
  $netTask = $asTask.Invoke($null, @($WinRtTask))
  $netTask.Wait(-1) | Out-Null
  $netTask.Result
}
$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($imgPath)) ([Windows.Storage.StorageFile])
$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -eq $engine) { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new('en-US')) }
if ($null -eq $engine) { throw 'ocr_engine_unavailable' }
$result = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Write-Output $result.Text
"""


def extract_text(image_path: Path | str, timeout_s: float = 15.0) -> dict[str, Any]:
    """Runs offline Windows.Media.Ocr on an image path."""
    p = Path(image_path)
    if not p.is_file():
        return {"ok": False, "reason": "file_missing", "text": ""}
    if p.suffix.lower() not in IMAGE_EXTS:
        return {"ok": False, "reason": "not_an_image", "text": ""}
    if os.name != "nt":
        return {"ok": False, "reason": "windows_only", "text": ""}

    env = dict(os.environ)
    env["ATOMIC_OCR_FILE"] = str(p.resolve())
    try:
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", _PS_OCR],
            capture_output=True,
            timeout=max(3.0, min(30.0, float(timeout_s))),
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "reason": "ocr_timeout", "text": ""}
    except OSError:
        return {"ok": False, "reason": "ocr_spawn_failed", "text": ""}

    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()[-120:]
        return {"ok": False, "reason": "ocr_unavailable", "detail": err, "text": ""}
    text = proc.stdout.decode("utf-8", errors="replace").strip()
    return {"ok": True, "engine": "windows_media_ocr", "chars": len(text), "text": text}
