# Contributing to AtoMic

Thanks for helping keep AtoMic fast, tiny, and safe!

## Priorities
1. **Small & zero-bloat:** prefer Python stdlib and native Win32 APIs over heavy frameworks.
2. **Fail-closed safety:** never expose unattended shell execution or blind process kills through `atomic_mcp.py`.
3. **Standalone first:** optional integrations (like `viva_client.py`) must gracefully degrade when absent.
4. **Measured claims:** include reproducible local timings (`python atomic_mcp.py --bench`) for performance changes.

## Writing a Plugin (25 lines)
Drop a Python file in `plugins/` (see `plugins/example_timer.py`). It is auto-discovered at startup without modifying core files.

## Running Checks
```bat
python -m py_compile atomic.py atomic_mcp.py doc_rag.py viva_client.py local_router.py
python -m unittest discover -s tests -v
```
