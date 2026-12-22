"""
tool_router.py — Dynamic Tool Router (4 semantic toolboxes, <1 ms, 0 LLM).

Instead of stuffing 39+ tool schemas into every prompt (wasting tokens and lowering
accuracy on 30-35B models), routes each user turn to only the relevant 1-2 toolboxes
plus a tiny core safety set. Scales cleanly as community plugins grow.
"""
from __future__ import annotations

import re
from typing import Any

TOOLBOXES: dict[str, tuple[str, ...]] = {
    "ui_browser": (
        "lista_app_e_processi", "porta_in_primo_piano", "leggi_ui_app",
        "clicca_elemento", "clicca_schermo", "clicca_numero",
        "mostra_numeri", "nascondi_numeri", "scrolla_schermo",
        "trascina_schermo", "disponi_finestra", "premi_tasti",
        "chiudi_scheda", "chiudi_app", "scrivi_testo",
    ),
    "docs_rag": (
        "cerca_nei_documenti", "leggi_documento", "cerca_file",
        "cerca_web", "salva_nota", "apri_app_o_url",
    ),
    "system_focus": (
        "stato_pc", "controlla_volume", "esegui_comando",
        "cronologia_sessione", "osserva_schermo", "evidenzia_schermo",
        "annota_schermo", "pulisci_annotazioni",
    ),
    "continuity_viva": (
        "list_skills", "replay_skill", "recall_memory",
        "memory_stats", "get_handoff", "push_handoff",
        "read_clipboard", "save_draft_md", "undo_last_write",
    ),
}

_KEYWORDS: dict[str, tuple[str, ...]] = {
    "ui_browser": (
        "clicca", "click", "premi", "tasto", "scrolla", "scorri", "scendi", "sali",
        "finestra", "scheda", "tab", "browser", "chrome", "edge", "firefox", "numeri",
        "hint", "scrivi", "incolla", "trascina", "massimizza", "minimizza", "chiudi",
        "apri", "window", "button", "link", "menu", "youtube", "traduttore", "translate",
    ),
    "docs_rag": (
        "pdf", "docx", "xlsx", "csv", "slide", "appunti", "documento", "documenti",
        "file", "cartella", "cerca", "trova", "pagina", "formula", "esercizio", "problem",
        "tesi", "cournot", "bertrand", "elastic", "nota", "riassumi", "web", "google",
        "search", "read", "summarize", "find",
    ),
    "system_focus": (
        "cpu", "ram", "disco", "batteria", "stato pc", "volume", "muto", "audio",
        "comando", "powershell", "terminale", "osserva", "watch", "evidenzia", "cerchia",
        "annota", "pulisci", "cronologia", "processi", "status", "mute", "battery",
    ),
    "continuity_viva": (
        "skill", "registra", "replay", "ricorda", "memoria", "handoff", "telefono",
        "drop", "lavagna", "appunti", "clipboard", "bozza", "annulla", "undo", "viva",
        "sentinella", "approvazion", "phone", "memory", "recall", "draft",
    ),
}

# Always keep a tiny high-utility anchor so common actions never miss.
_ALWAYS_CORE = ("porta_in_primo_piano", "chiudi_scheda", "cerca_nei_documenti")


def pick_toolboxes(query: str) -> list[str]:
    low = (query or "").lower()
    words = set(re.findall(r"[a-zà-ÿ0-9]+", low))
    scores: dict[str, int] = {}
    for box, kws in _KEYWORDS.items():
        sc = 0
        for kw in kws:
            if " " in kw:
                if kw in low:
                    sc += 3
            elif kw in words:
                sc += 2
            elif len(kw) >= 5 and kw in low:
                sc += 1
        if sc > 0:
            scores[box] = sc
    if not scores:
        # Default lean combo for ambiguous turns
        return ["ui_browser", "docs_rag"]
    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    chosen = [ranked[0][0]]
    if len(ranked) > 1 and ranked[1][1] >= max(2, ranked[0][1] // 2):
        chosen.append(ranked[1][0])
    return chosen


def select_tool_names(query: str, *, max_tools: int = 16) -> dict[str, Any]:
    boxes = pick_toolboxes(query)
    selected: list[str] = []
    for name in _ALWAYS_CORE:
        if name not in selected:
            selected.append(name)
    for b in boxes:
        for name in TOOLBOXES[b]:
            if name not in selected:
                selected.append(name)
            if len(selected) >= max_tools:
                break
        if len(selected) >= max_tools:
            break
    total_all = len({n for names in TOOLBOXES.values() for n in names})
    saved_pct = round(max(0.0, (1.0 - len(selected) / max(1, total_all)) * 100.0), 1)
    return {
        "query": query,
        "toolboxes": boxes,
        "tools": selected,
        "count": len(selected),
        "total_catalog": total_all,
        "saved_schema_pct": saved_pct,
    }


def filter_openai_tools(query: str, openai_tools: list[dict[str, Any]], *, max_tools: int = 16) -> list[dict[str, Any]]:
    """Returns only the subset of OpenAI-format tool definitions relevant to `query`."""
    plan = select_tool_names(query, max_tools=max_tools)
    allowed = set(plan["tools"])
    subset = [t for t in openai_tools if (t.get("function") or {}).get("name") in allowed]
    return subset if subset else list(openai_tools[:max_tools])
