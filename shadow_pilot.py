"""shadow_pilot.py — Detects repeated manual workflows in AtoMic's Episodic Memory (0 video)
and proposes deterministic, zero-token `.atomic-skill` recipes for 1-click approval.

Privacy-by-design:
- Reads only the Privacy-Shielded SQLite `episodic.db` (zero screenshots, zero video).
- NEVER invents fake suggestions on an empty DB (honest cold-start state).
- Compiled skills pass through `skill_security.py` validation and always start in Dry Run.
"""
from __future__ import annotations

import hashlib
import re
import time
from collections import Counter
from pathlib import Path
from typing import Any

import atomic_skills
import episodic_memory

SCHEMA = "atomic.shadow_pilot.v1"


def _slug(text: str) -> str:
    clean = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return (clean or "workflow")[:32]


def _token_label(kind: str, app: str, summary: str) -> str:
    base_app = (app or "").strip() or kind
    short_sum = re.sub(r"\s+", " ", (summary or "").strip())[:48]
    return f"{kind}:{base_app}" + (f" · {short_sum}" if short_sum else "")


def _compile_steps(seq: list[tuple[str, str, str]]) -> list[dict[str, Any]]:
    """Maps a recurring sequence into safe declarative `.atomic-skill` steps
    using ONLY tools whitelisted by `atomic_skills.ALLOWED_TOOLS`."""
    steps: list[dict[str, Any]] = []
    for kind, app, summary in seq:
        low_app = (app or "").lower()
        low_sum = (summary or "").lower()
        if "scroll" in low_sum:
            steps.append({"tool": "scroll_screen", "args": {"direction": "down", "amount": 5}})
        elif "youtube" in low_app or "youtube" in low_sum:
            steps.append({"tool": "close_tab", "args": {"title": "youtube"}})
        elif kind == "spatial_drop" or "pdf" in low_sum or "rag" in kind:
            steps.append({"tool": "show_numbers", "args": {"filter": ""}})
        elif app and app.lower() not in {"continuity", "atomic", "rag"}:
            steps.append({"tool": "focus_window", "args": {"title": app[:40]}})
        else:
            steps.append({"tool": "show_numbers", "args": {"filter": ""}})
    # Deduplicate adjacent identical steps
    deduped: list[dict[str, Any]] = []
    for st in steps:
        if not deduped or deduped[-1] != st:
            deduped.append(st)
    return deduped[:6]


_INTERNAL_APPS = frozenset({"atomic_mcp", "viva_bridge"})


def detect_patterns(
    *,
    db_path: Path | None = None,
    since_hours: float = 168.0,
    min_occurrences: int = 2,
    max_suggestions: int = 5,
    include_internal: bool = False,
) -> dict[str, Any]:
    """Scans recent episodic events for repeated 2-step or 3-step workflows."""
    t0 = time.perf_counter()
    mem = episodic_memory.recall("", since_hours=since_hours, limit=50, db_path=db_path)
    raw_events = list(reversed(mem.get("events") or []))  # chronological order
    events = [
        e for e in raw_events
        if include_internal or str(e.get("app") or "").strip().lower() not in _INTERNAL_APPS
    ]

    if len(events) < 2:
        return {
            "schema": SCHEMA,
            "events_scanned": len(events),
            "ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "suggestions": [],
            "reason": "insufficient_events",
            "message": "Usa AtoMic/VIVA normalmente: appena ripeti una sequenza 2 volte te la propongo qui (0 video).",
        }

    # Build compact signatures preserving (kind, app, summary)
    sigs = [(str(e.get("kind") or ""), str(e.get("app") or ""), str(e.get("summary") or "")) for e in events]
    keys = [(k, a.lower()) for k, a, _ in sigs]

    ngram_counts: Counter[tuple[tuple[str, str], ...]] = Counter()
    sample_seq: dict[tuple[tuple[str, str], ...], list[tuple[str, str, str]]] = {}

    for n in (3, 2):
        for i in range(len(keys) - n + 1):
            window_k = tuple(keys[i : i + n])
            # Skip boring identical-state loops (e.g. same window repeated back-to-back)
            if len(set(window_k)) == 1:
                continue
            ngram_counts[window_k] += 1
            sample_seq.setdefault(window_k, sigs[i : i + n])

    suggestions: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for pat, count in ngram_counts.most_common(20):
        if count < max(2, int(min_occurrences)):
            continue
        seq = sample_seq[pat]
        labels = [_token_label(k, a, s) for k, a, s in seq]
        sid_raw = "shadow-" + _slug("-".join(a or k for k, a in pat))
        h = hashlib.sha256("|".join(labels).encode("utf-8")).hexdigest()[:6]
        sid = f"{sid_raw[:24]}-{h}"
        if sid in seen_ids:
            continue
        seen_ids.add(sid)
        steps = _compile_steps(seq)
        est_min = round(count * len(steps) * 0.35, 1)
        suggestions.append({
            "id": sid,
            "name": " → ".join((a or k) for k, a in pat)[:60],
            "description": f"Sequenza ripetuta {count} volte (0 video, solo eventi testuali locali).",
            "occurrences": count,
            "est_minutes_saved": est_min,
            "labels": labels,
            "steps": steps,
            "risk": "safe",
            "tokens_per_run": 0,
        })
        if len(suggestions) >= max(1, int(max_suggestions)):
            break

    return {
        "schema": SCHEMA,
        "events_scanned": len(events),
        "ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "suggestions": suggestions,
        "reason": "ok" if suggestions else "no_repeated_patterns",
        "message": (
            f"Trovate {len(suggestions)} sequenze ripetitive pronte da trasformare in bottoni 0-token."
            if suggestions
            else "Nessun pattern ripetuto ancora rilevato negli ultimi eventi."
        ),
    }


def compile_suggestion(
    suggestion: dict[str, Any],
    *,
    skills_dir: Path | None = None,
) -> dict[str, Any]:
    """Saves a detected Shadow Pilot pattern as a validated, declarative `.atomic-skill`."""
    sid = str(suggestion.get("id") or "shadow-workflow").strip()
    name = str(suggestion.get("name") or sid).strip()[:60]
    desc = str(suggestion.get("description") or "Skill compilata da Shadow Pilot (0 token).").strip()[:200]
    steps = suggestion.get("steps")
    if not isinstance(steps, list) or not steps:
        raise ValueError("empty_steps")
    saved = atomic_skills.compile_skill(
        name=name,
        raw_steps=steps,
        description=desc,
        skill_id=sid,
        tags=["shadow-pilot", "zero-token"],
        skills_dir=skills_dir,
    )
    return {"schema": SCHEMA, "ok": True, "dry_run_recommended": True, "skill": saved}
