# Release Checklist — AtoMic `v2.5.0`

## 1. Local Release Pack (already built & verified)
- `dist/AtoMic.exe` (`52.47 MB`, `SHA256: bbe7b14026abf564030cbe676a8594ac0ff31a9335fa026b73410f61fc92b37b`)
- `dist/atomic-mcp-2.5.0.zip` (`94.1 KB`, `27` files incl. `live_translator.py` + `skill_security.py` + `author_security.py`, `SHA256: ded3df6e34ec16f4e414fda48ea3e982e94e377d7920a487cf3fa537ae417286`)
- `dist/SHA256SUMS.txt` & `dist/SHA512SUMS.txt`
- `atomic-skills-hub/registry.json` (`9.3 KB`, `atomic.hub.registry.v2`, `12` declarative skills, `SHA256: 40db1cf8540cc44a122bdd4706f9f74ab9d9a746a84318a32940173c786f200a`)
- Tests: **`40/40 OK`** (`AtoMic`) · **`12/12`** Hub payload + author audit · **`73/73 OK`** (`VIVA Desktop/Bridge`) · **`SECRET_SCAN: CLEAN`** (0 hits)

## 2. Publish AtoMic to GitHub (triggers CI build + checksums)
```powershell
cd "C:\Users\tobia\Desktop\AI\AtoMic"
git add .
git status   # verify vault.dpapi, libs/, dist/, build/ are NOT staged
git commit -m "feat: AtoMic v2.5.0 (Carbon/Ember UI, Live Translator IT<>EN, Unified Adaptive Barge-In)"
git remote add origin https://github.com/mimmonicotin/AtoMic.git
git push -u origin main
git tag v2.5.0
git push origin v2.5.0
```

## 3. Publish `atomic-skills-hub` to GitHub (GitHub-as-a-Registry, \$0 server cost)
```powershell
cd "C:\Users\tobia\Desktop\AI\atomic-skills-hub"
git init -b main
python tools/build_registry.py --check
python tools/audit_author.py
git add .
git commit -m "feat: atomic-skills-hub v2 (12 declarative skills, authors.json, revoked.json, CI author audit)"
git remote add origin https://github.com/mimmonicotin/atomic-skills-hub.git
git push -u origin main
```

## 4. Publish `atomic-mcp` to PyPI (optional)
```powershell
python -m pip install build twine
python -m build
twine upload dist/atomic_mcp-2.4.0*
```

## 5. Submit to Free Distribution Directories
- `awesome-mcp-servers` (PR with 1 line)
- Glama / Smithery / `mcp.so`
- `Show HN` title: *"AtoMic: 300 KB Windows MCP copilot with 5 ms local PDF RAG, 0-token self-healing UI skills, and zero-code-execution community packages"*

## 6. 20-Second Viral Demo Video Storyboard (zero personal data!)
1. **0–4 s:** Click **`● Rec`** on AtoMic Island → click 2 buttons → **`■ Stop`** → *"Saved `.atomic-skill` — 0 tokens forever."*
2. **4–9 s:** Replay the skill (instant!) → rename the button slightly → watch it **auto-heal** (`heal_count: 1`).
3. **9–14 s:** On Android Compose UI (**`PC & PDF`**), tap **`Vedi PC`** → open Incognito/Bitwarden on Windows → screen automatically blanks with **`Privacy Shield attivo`**.
4. **14–20 s:** Send a whiteboard photo via **`Invia foto / PDF al PC`** (**Spatial Drop**) → Windows balloon toast pops up → click **`Drop`** to open it beside the PDF.
