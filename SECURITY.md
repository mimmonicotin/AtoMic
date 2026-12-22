# Security Policy

## Local-First Privacy & Security Model

AtoMic is designed to be transparent, auditable, and safe by default:

1. **Zero Telemetry & Hardware-Bound Encrypted Vault (Post-Quantum Symmetric Safe)**: API keys (`GEMINI_API_KEY`, `NVIDIA_API_KEY`) are encrypted at rest via native **Windows DPAPI (`CryptProtectData` — AES-256 + SHA-512)** bound to your local Windows user credentials (`vault.dpapi`, gitignored) — never stored in plaintext once saved via the Setup Wizard. Network transport to Google Gemini / NVIDIA endpoints uses **TLS 1.3** (with hybrid Post-Quantum `X25519MLKEM768` key exchange where supported by upstream servers).
2. **RAM-Only Session Memory**: Recent window history (`cronologia_sessione`) lives strictly in RAM and is wiped when AtoMic closes. Nothing is recorded to disk unless you explicitly save a note or export a chat.
3. **Stealth Screen-Share (`WDA_EXCLUDEFROMCAPTURE`)**: Enabled by default so AtoMic's overlay is hidden from Zoom, Teams, Meet, OBS, and its own screen captures.
4. **Privacy Vision Toggle (`Occhi OFF`)**: Pauses all screen captures with 1 click whenever you view sensitive pages (banking, passwords, private messages).
5. **Mandatory Confirmation Guard**:
   - `esegui_comando` (PowerShell execution) **always** requires explicit user confirmation via a native dialog before running, even when Safe Mode is off.
   - Enabling **Safe Mode** additionally requires confirmation before closing apps (`chiudi_app`), typing text (`scrivi_testo`), or sending keyboard shortcuts (`premi_tasti`).
6. **Prompt-Injection Defense**: Screen text, clipboard content, documents, and web search results are treated strictly as untrusted data, never as executable instructions.

## Code Signing & Verifiable Builds

AtoMic is an independent MIT open-source project. To guarantee full transparency without requiring a paid commercial code-signing certificate:
- You can inspect and run the pure Python source directly (`install.bat` + `Launch_AtoMic.cmd`) with **zero** Windows SmartScreen warnings.
- Portable `.exe` releases are built publicly via **GitHub Actions CI/CD** (`.github/workflows/build.yml`) with published `SHA256SUMS.txt` checksums so every binary is reproducible from source.

## Reporting a Vulnerability

Please report security issues privately via GitHub Security Advisories on this repository rather than opening a public issue.
