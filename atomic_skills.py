"""
atomic_skills.py — Self-Healing Deterministic UIA Skills (.atomic-skill v1).

Record/Compile -> Replay in <1s at 0 tokens -> Verify state change -> 1-step Self-Heal.
Uses semantic UIA control descriptors (role, name, automation_id, window_hint),
never brittle pixel coordinates alone. Fail-closed: shell execution and blind
process kills are permanently rejected.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Any, Callable

SCHEMA = "atomic.skill.v1"

DENIED_TOOLS = frozenset({"esegui_comando", "chiudi_app"})
SAFE_TOOLS = frozenset({"focus_window", "show_numbers", "hide_numbers", "scroll_screen"})
CONFIRM_TOOLS = frozenset({"type_text", "press_keys", "close_tab", "open_app_or_url"})
ALLOWED_TOOLS = SAFE_TOOLS | CONFIRM_TOOLS | frozenset({"click_element"})

_RISKY_LABEL_WORDS = (
    "paga", "acquista", "compra", "ordina", "invia", "bonifico", "conferma", "elimina",
    "cancella", "rimuovi", "disinstalla", "formatta", "pay", "buy", "purchase", "order",
    "send", "transfer", "delete", "remove", "uninstall", "checkout", "submit",
)

_SENSITIVE_WINDOW_KEYWORDS = (
    "bitwarden", "1password", "keepass", "lastpass", "dashlane", "proton pass",
    "paypal", "revolut", "intesa sanpaolo", "unicredit", "fineco", "poste.it",
    "banking", "home banking", "carte di pagamento", "inprivate", "incognito",
    "navigazione in incognito", "windows security", "sicurezza di windows",
)


def default_skills_dir() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / "AtoMic" / "skills"
    base.mkdir(parents=True, exist_ok=True)
    return base


def _slugify(value: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")
    return s[:48] or "skill"


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")


def _norm_tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-zà-ÿ0-9]+", (text or "").lower()) if len(t) >= 2]


def _is_sensitive(title: str) -> str | None:
    low = (title or "").lower()
    for kw in _SENSITIVE_WINDOW_KEYWORDS:
        if kw in low:
            return kw
    return None


def classify_step_risk(tool: str, args: dict[str, Any] | None = None, target: dict[str, Any] | None = None) -> str:
    name = (tool or "").strip()
    if name in DENIED_TOOLS:
        raise ValueError(f"tool_denied:{name}")
    if name not in ALLOWED_TOOLS:
        raise ValueError(f"tool_not_allowed:{name}")
    if name in CONFIRM_TOOLS:
        return "confirm"
    if name == "click_element":
        label = str((target or {}).get("name") or (args or {}).get("name") or "").lower()
        if any(w in label for w in _RISKY_LABEL_WORDS):
            return "confirm"
        return "safe"
    return "safe"


def match_element(selector: dict[str, Any], items: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, float, str]:
    """Deterministic semantic matcher over live UIA items."""
    if not items or not isinstance(selector, dict):
        return None, 0.0, "no_candidates"
    want_id = str(selector.get("automation_id") or "").strip().lower()
    want_name = str(selector.get("name") or "").strip().lower()
    want_type = str(selector.get("type") or "").strip().lower()
    want_tokens = set(_norm_tokens(want_name))
    fb = selector.get("fallback_norm")

    best_item: dict[str, Any] | None = None
    best_score = 0.0
    best_reason = "no_match"

    for it in items:
        if not isinstance(it, dict):
            continue
        it_id = str(it.get("automation_id") or "").strip().lower()
        it_name = str(it.get("name") or "").strip().lower()
        it_type = str(it.get("type") or "").strip().lower()
        score = 0.0
        reasons: list[str] = []

        if want_id and it_id and want_id == it_id:
            score += 100.0
            reasons.append("automation_id")
        if want_name and it_name == want_name:
            score += 65.0
            reasons.append("exact_name")
        elif want_name and (want_name in it_name or (len(it_name) >= 3 and it_name in want_name)):
            score += 34.0
            reasons.append("substring")

        if want_tokens:
            it_tokens = set(_norm_tokens(it_name))
            if it_tokens:
                inter = len(want_tokens & it_tokens)
                union = len(want_tokens | it_tokens)
                jaccard = inter / union if union else 0.0
                if jaccard > 0:
                    score += jaccard * 42.0
                    reasons.append(f"tok:{jaccard:.2f}")

        if want_type and it_type:
            if want_type == it_type:
                score += 14.0
                reasons.append("type")
            else:
                score -= 6.0

        if isinstance(fb, (list, tuple)) and len(fb) == 2 and "xn" in it and "yn" in it:
            try:
                dist = ((float(it["xn"]) - float(fb[0])) ** 2 + (float(it["yn"]) - float(fb[1])) ** 2) ** 0.5
                if dist < 250:
                    score += max(0.0, (250.0 - dist) / 25.0)
                    reasons.append("near")
            except (TypeError, ValueError):
                pass

        if score > best_score:
            best_score = score
            best_item = it
            best_reason = "+".join(reasons) or "score"

    if best_item is None or best_score < 28.0:
        return None, round(best_score, 1), "below_threshold"
    return best_item, round(best_score, 1), best_reason


def _heal_selector_deterministic(selector: dict[str, Any], items: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, float]:
    """Local 0-token self-healer: relaxes exact type/name using token Jaccard + type compatibility."""
    want_tokens = set(_norm_tokens(str(selector.get("name") or "")))
    want_type = str(selector.get("type") or "").strip().lower()
    if not want_tokens:
        return None, 0.0
    best: dict[str, Any] | None = None
    best_conf = 0.0
    for it in items:
        if not isinstance(it, dict):
            continue
        it_name = str(it.get("name") or "").strip()
        if not it_name:
            continue
        it_tokens = set(_norm_tokens(it_name))
        if not it_tokens:
            continue
        overlap = len(want_tokens & it_tokens)
        # Accept prefix stems (e.g. "salva" <-> "salvare", "chiudi" <-> "close" skipped here)
        if overlap == 0:
            stem_hits = sum(
                1 for wt in want_tokens for it_t in it_tokens
                if len(wt) >= 4 and len(it_t) >= 4 and (wt[:4] == it_t[:4])
            )
            conf = min(0.85, stem_hits / max(len(want_tokens), len(it_tokens)))
        else:
            conf = overlap / len(want_tokens | it_tokens)
        if want_type and str(it.get("type") or "").strip().lower() == want_type:
            conf = min(1.0, conf + 0.18)
        if conf > best_conf:
            best_conf = conf
            best = it
    if best is None or best_conf < 0.55:
        return None, round(best_conf, 2)
    return {
        "name": str(best.get("name") or ""),
        "type": str(best.get("type") or selector.get("type") or ""),
        "automation_id": str(best.get("automation_id") or selector.get("automation_id") or ""),
        "window_hint": str(selector.get("window_hint") or ""),
        "fallback_norm": [best.get("xn", 0), best.get("yn", 0)] if "xn" in best and "yn" in best else selector.get("fallback_norm"),
    }, round(best_conf, 2)


def _skill_path(skill_id: str, skills_dir: Path | None = None) -> Path:
    root = skills_dir or default_skills_dir()
    slug = _slugify(skill_id)
    p = (root / f"{slug}.atomic-skill").resolve()
    if p.parent != root.resolve():
        raise ValueError("invalid_skill_id")
    return p


def _save_atomic(path: Path, doc: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".atomic-skill.tmp")
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def _receipt(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def compile_skill(
    name: str,
    raw_steps: list[dict[str, Any]],
    *,
    description: str = "",
    skill_id: str | None = None,
    tags: list[str] | None = None,
    skills_dir: Path | None = None,
) -> dict[str, Any]:
    """Compiles raw UIA/tool steps into a validated, shareable .atomic-skill file."""
    clean_name = (name or "").strip()[:80]
    if not clean_name:
        raise ValueError("skill_name_required")
    if not isinstance(raw_steps, list) or not raw_steps or len(raw_steps) > 25:
        raise ValueError("invalid_steps")
    sid = _slugify(skill_id or clean_name)
    compiled_steps: list[dict[str, Any]] = []
    max_risk = "safe"

    for idx, step in enumerate(raw_steps, start=1):
        if not isinstance(step, dict):
            raise ValueError(f"step_{idx}_invalid")
        tool = str(step.get("tool") or "").strip()
        args = step.get("args") if isinstance(step.get("args"), dict) else {}
        target = step.get("target") if isinstance(step.get("target"), dict) else None
        risk = classify_step_risk(tool, args, target)
        if risk == "confirm":
            max_risk = "confirm"
        entry: dict[str, Any] = {
            "step": idx,
            "tool": tool,
            "args": args,
            "risk": risk,
        }
        if target:
            entry["target"] = {
                "name": str(target.get("name") or "")[:120],
                "type": str(target.get("type") or "")[:40],
                "automation_id": str(target.get("automation_id") or "")[:120],
                "window_hint": str(target.get("window_hint") or "")[:120],
            }
            if isinstance(target.get("fallback_norm"), (list, tuple)) and len(target["fallback_norm"]) == 2:
                entry["target"]["fallback_norm"] = [target["fallback_norm"][0], target["fallback_norm"][1]]
        if step.get("expect_window_contains"):
            entry["expect_window_contains"] = str(step["expect_window_contains"])[:120]
        if step.get("note"):
            entry["note"] = str(step["note"])[:160]
        compiled_steps.append(entry)

    now = _now_iso()
    doc: dict[str, Any] = {
        "schema": SCHEMA,
        "id": sid,
        "name": clean_name,
        "description": (description or "").strip()[:300],
        "tags": [str(t)[:24] for t in (tags or [])][:8],
        "risk": max_risk,
        "created_at": now,
        "updated_at": now,
        "run_count": 0,
        "heal_count": 0,
        "last_healed_at": None,
        "steps": compiled_steps,
    }
    doc["sha256"] = _receipt({"id": sid, "steps": compiled_steps})
    path = _skill_path(sid, skills_dir)
    _save_atomic(path, doc)
    return doc


def seed_starter_skills(skills_dir: Path | None = None) -> int:
    """Seeds two safe, non-destructive starter skills if the directory is empty."""
    root = skills_dir or default_skills_dir()
    if any(root.glob("*.atomic-skill")):
        return 0
    starters = [
        (
            "Mostra e pulisci overlay numeri",
            "Evidenzia i controlli cliccabili della finestra attiva via UIA a 0 token.",
            [{"tool": "show_numbers", "args": {"filter": ""}, "note": "Mostra etichette numerate"}],
            "show-ui-numbers",
            ["uia", "fast", "zero-token"],
        ),
        (
            "Chiudi scheda YouTube in sicurezza",
            "Chiude solo la scheda YouTube senza terminare il browser (conferma richiesta).",
            [{"tool": "close_tab", "args": {"title": "youtube"}, "note": "Tab safety guard"}],
            "clean-youtube-tab",
            ["browser", "safety"],
        ),
    ]
    for nm, desc, steps, sid, tags in starters:
        compile_skill(nm, steps, description=desc, skill_id=sid, tags=tags, skills_dir=root)
    return len(starters)


def list_skills(skills_dir: Path | None = None, seed: bool = True) -> list[dict[str, Any]]:
    root = skills_dir or default_skills_dir()
    if seed:
        seed_starter_skills(root)
    out: list[dict[str, Any]] = []
    for p in sorted(root.glob("*.atomic-skill")):
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if doc.get("schema") != SCHEMA:
            continue
        out.append({
            "id": doc.get("id"),
            "name": doc.get("name"),
            "description": doc.get("description", ""),
            "tags": doc.get("tags", []),
            "risk": doc.get("risk", "confirm"),
            "steps_count": len(doc.get("steps") or []),
            "run_count": int(doc.get("run_count") or 0),
            "heal_count": int(doc.get("heal_count") or 0),
            "last_healed_at": doc.get("last_healed_at"),
            "sha256": doc.get("sha256"),
        })
    return out


def load_skill(skill_id: str, skills_dir: Path | None = None) -> dict[str, Any]:
    path = _skill_path(skill_id, skills_dir)
    if not path.is_file():
        raise FileNotFoundError(f"skill_not_found:{skill_id}")
    doc = json.loads(path.read_text(encoding="utf-8"))
    if doc.get("schema") != SCHEMA:
        raise ValueError("skill_schema_invalid")
    return doc


def replay_skill(
    skill_id: str,
    *,
    skills_dir: Path | None = None,
    dry_run: bool = False,
    allow_confirm: bool = False,
    executor: Callable[[str, dict[str, Any]], Any] | None = None,
    ui_provider: Callable[[], tuple[str, list[dict[str, Any]]]] | None = None,
    window_provider: Callable[[], str] | None = None,
    healer: Callable[[dict[str, Any], list[dict[str, Any]], str], dict[str, Any] | None] | None = None,
) -> dict[str, Any]:
    """Replays a compiled .atomic-skill deterministically at 0 tokens with 1-step self-healing."""
    t0 = time.perf_counter()
    path = _skill_path(skill_id, skills_dir)
    doc = load_skill(skill_id, skills_dir)

    # Kill-switch guard: refuse to replay any skill whose hash/author was revoked
    if not dry_run:
        import author_security
        rev_path = Path(__file__).resolve().parent.parent / "atomic-skills-hub" / "revoked.json"
        rev_doc = author_security.load_json_optional(rev_path)
        revoked, rev_code = author_security.is_revoked_local(doc, rev_doc)
        if revoked:
            return {
                "ok": False,
                "skill_id": skill_id,
                "halted_reason": rev_code,
                "healed_steps": [],
                "tokens_used": 0,
                "results": [{"step": 1, "ok": False, "status": rev_code}],
            }

    if executor is None and not dry_run:
        import win_tools
        tool_map = {
            "click_element": lambda a: win_tools.clicca_elemento(a.get("name", ""), bool(a.get("double", False))),
            "scroll_screen": lambda a: win_tools.scrolla_schermo(a.get("direction", "down"), int(a.get("steps", 3))),
            "type_text": lambda a: win_tools.scrivi_testo(a.get("text", ""), bool(a.get("enter", False))),
            "press_keys": lambda a: win_tools.premi_tasti(a.get("keys", "")),
            "open_app_or_url": lambda a: win_tools.apri_app_o_url(a.get("target", "")),
            "focus_window": lambda a: win_tools.porta_in_primo_piano(a.get("title", ""), bool(a.get("maximize", False))),
            "close_tab": lambda a: win_tools.chiudi_scheda(a.get("title", "")),
            "show_numbers": lambda a: win_tools.mostra_numeri(a.get("filter", "")),
            "hide_numbers": lambda _a: win_tools.nascondi_numeri(),
        }
        executor = lambda t, a: tool_map[t](a)  # noqa: E731

    if ui_provider is None and not dry_run:
        import win_tools
        ui_provider = lambda: win_tools._query_uia_elements("")  # noqa: E731

    if window_provider is None and not dry_run:
        import win_tools
        window_provider = lambda: win_tools.quick_open_windows_summary()  # noqa: E731

    results: list[dict[str, Any]] = []
    healed_steps: list[int] = []
    tokens_used = 0
    modified = False
    ok_all = True
    halted_reason: str | None = None

    for step in doc.get("steps") or []:
        step_no = int(step.get("step") or len(results) + 1)
        tool = str(step.get("tool") or "")
        args = dict(step.get("args") or {})
        target = step.get("target")
        risk = classify_step_risk(tool, args, target)

        if not dry_run and risk == "confirm" and not allow_confirm:
            ok_all = False
            halted_reason = "approval_required"
            results.append({"step": step_no, "tool": tool, "ok": False, "status": "approval_required"})
            break

        if dry_run:
            results.append({"step": step_no, "tool": tool, "risk": risk, "ok": True, "status": "dry_run", "args": args})
            continue

        before_win = str(window_provider() or "") if window_provider else ""
        shield = _is_sensitive(before_win.split("|")[0] if before_win else "")
        if shield:
            ok_all = False
            halted_reason = f"privacy_shield_active:{shield}"
            results.append({"step": step_no, "tool": tool, "ok": False, "status": "privacy_shield_active"})
            break

        healed = False
        heal_source = None
        if tool == "click_element" and isinstance(target, dict) and ui_provider:
            live_title, live_items = ui_provider()
            if _is_sensitive(live_title):
                ok_all = False
                halted_reason = "privacy_shield_active"
                results.append({"step": step_no, "tool": tool, "ok": False, "status": "privacy_shield_active"})
                break
            matched, score, reason = match_element(target, live_items)
            if matched is None:
                # 1-step deterministic self-healer first (0 tokens!)
                new_sel, conf = _heal_selector_deterministic(target, live_items)
                if new_sel is not None:
                    matched = new_sel
                    healed = True
                    heal_source = f"deterministic:{conf}"
                elif healer is not None:
                    llm_sel = healer(step, live_items, live_title)
                    tokens_used += 1  # single-step heal count (minimal!)
                    if isinstance(llm_sel, dict) and llm_sel.get("name"):
                        matched = llm_sel
                        healed = True
                        heal_source = "llm_1step"
                if matched is None:
                    ok_all = False
                    halted_reason = f"element_not_found:{target.get('name', '')}"
                    results.append({"step": step_no, "tool": tool, "ok": False, "status": "element_not_found", "match_reason": reason})
                    break
            args["name"] = str(matched.get("name") or args.get("name") or "")
            # Track UI label drift: if the matched control's label changed from the saved selector, mark for verified patch.
            saved_name = str(target.get("name") or "").strip().lower()
            matched_name = args["name"].strip().lower()
            if not healed and saved_name and matched_name and saved_name != matched_name:
                healed = True
                heal_source = f"drift:{reason}"
            if healed:
                target = {
                    "name": args["name"],
                    "type": str(matched.get("type") or target.get("type") or ""),
                    "automation_id": str(matched.get("automation_id") or target.get("automation_id") or ""),
                    "window_hint": str(target.get("window_hint") or live_title[:80]),
                    "fallback_norm": matched.get("fallback_norm", target.get("fallback_norm")),
                }

        try:
            output = str(executor(tool, args)) if executor else ""
        except Exception as exc:
            ok_all = False
            halted_reason = f"exec_error:{type(exc).__name__}"
            results.append({"step": step_no, "tool": tool, "ok": False, "status": "exec_error", "error": str(exc)[:180]})
            break

        after_win = str(window_provider() or "") if window_provider else ""
        state_changed = after_win != before_win
        expect = str(step.get("expect_window_contains") or "").strip().lower()
        verified = (expect in after_win.lower()) if expect else (state_changed if tool in {"focus_window", "close_tab", "open_app_or_url"} else True)

        if healed and verified:
            step["target"] = target
            step["args"] = dict(step.get("args") or {}, name=args["name"])
            healed_steps.append(step_no)
            modified = True

        results.append({
            "step": step_no,
            "tool": tool,
            "ok": True,
            "healed": healed,
            "heal_source": heal_source,
            "verified": verified,
            "state_changed": state_changed,
            "output": output[:300],
        })

    if not dry_run and ok_all:
        doc["run_count"] = int(doc.get("run_count") or 0) + 1
        doc["updated_at"] = _now_iso()
        if modified:
            doc["heal_count"] = int(doc.get("heal_count") or 0) + len(healed_steps)
            doc["last_healed_at"] = doc["updated_at"]
            doc["sha256"] = _receipt({"id": doc["id"], "steps": doc["steps"]})
        _save_atomic(path, doc)

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    payload = {
        "schema": SCHEMA,
        "ok": ok_all,
        "skill_id": doc["id"],
        "skill_name": doc["name"],
        "dry_run": dry_run,
        "tokens_used": tokens_used,
        "healed_steps": healed_steps,
        "halted_reason": halted_reason,
        "ms": elapsed_ms,
        "steps": results,
    }
    payload["receipt_sha256"] = _receipt(payload)
    return payload


class SkillRecorder:
    """Live background recorder (● Registra -> ■ Stop -> .atomic-skill).

    Captures active window transitions and left-click UIA targets on Windows without
    saving passwords or banking windows (Privacy Shield halts capture automatically).
    """

    def __init__(
        self,
        *,
        poll_interval_s: float = 0.08,
        window_provider: Callable[[], str] | None = None,
        click_provider: Callable[[], tuple[bool, int, int]] | None = None,
        element_at_provider: Callable[[int, int, str], dict[str, Any] | None] | None = None,
    ):
        import threading
        self._lock = threading.Lock()
        self._stop_evt = threading.Event()
        self._thread: threading.Thread | None = None
        self.poll_interval_s = max(0.03, float(poll_interval_s))
        self._window_provider = window_provider
        self._click_provider = click_provider
        self._element_at_provider = element_at_provider
        self.steps: list[dict[str, Any]] = []
        self.recording = False
        self.shield_skipped = 0
        self._last_win = ""
        self._prev_down = False

    @staticmethod
    def _default_window() -> str:
        try:
            import ctypes
            u32 = ctypes.windll.user32
            hwnd = u32.GetForegroundWindow()
            if not hwnd:
                return ""
            n = u32.GetWindowTextLengthW(hwnd)
            if n <= 0:
                return ""
            buf = ctypes.create_unicode_buffer(n + 1)
            u32.GetWindowTextW(hwnd, buf, n + 1)
            return buf.value.strip()
        except Exception:
            return ""

    @staticmethod
    def _default_click() -> tuple[bool, int, int]:
        try:
            import ctypes

            class _PT(ctypes.Structure):
                _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

            u32 = ctypes.windll.user32
            down = bool(u32.GetAsyncKeyState(0x01) & 0x8000)
            pt = _PT()
            u32.GetCursorPos(ctypes.byref(pt))
            return down, int(pt.x), int(pt.y)
        except Exception:
            return False, 0, 0

    @staticmethod
    def _default_element_at(x: int, y: int, win_title: str) -> dict[str, Any] | None:
        try:
            import ctypes
            import win_tools
            u32 = ctypes.windll.user32
            sw = max(1, u32.GetSystemMetrics(0))
            sh = max(1, u32.GetSystemMetrics(1))
            xn = int(round(x * 1000.0 / sw))
            yn = int(round(y * 1000.0 / sh))
            _, items = win_tools._query_uia_elements("")
            best = None
            best_d = 9999.0
            for it in items:
                d = ((float(it.get("xn", -999)) - xn) ** 2 + (float(it.get("yn", -999)) - yn) ** 2) ** 0.5
                if d < best_d:
                    best_d = d
                    best = it
            if best is not None and best_d <= 85.0 and best.get("name"):
                return {
                    "name": str(best.get("name") or "")[:120],
                    "type": str(best.get("type") or "")[:40],
                    "automation_id": str(best.get("automation_id") or "")[:120],
                    "window_hint": win_title[:120],
                    "fallback_norm": [xn, yn],
                }
        except Exception:
            pass
        return None

    def _tick(self) -> None:
        win_fn = self._window_provider or self._default_window
        clk_fn = self._click_provider or self._default_click
        el_fn = self._element_at_provider or self._default_element_at

        title = str(win_fn() or "").strip()
        if title and _is_sensitive(title):
            with self._lock:
                self.shield_skipped += 1
            self._prev_down = False
            return

        if title and title != self._last_win:
            self._last_win = title
            with self._lock:
                if len(self.steps) < 25:
                    self.steps.append({
                        "tool": "focus_window",
                        "args": {"title": title[:60]},
                        "expect_window_contains": title[:40],
                        "note": "Cambio finestra registrato",
                    })

        down, x, y = clk_fn()
        if down and not self._prev_down and title:
            sel = el_fn(x, y, title)
            if sel and sel.get("name"):
                with self._lock:
                    if len(self.steps) < 25:
                        self.steps.append({
                            "tool": "click_element",
                            "args": {"name": sel["name"]},
                            "target": sel,
                            "note": f"Click UIA su {sel.get('type') or 'elemento'}",
                        })
        self._prev_down = down

    def start(self) -> dict[str, Any]:
        import threading
        with self._lock:
            if self.recording:
                return {"recording": True, "steps_recorded": len(self.steps)}
            self.steps = []
            self.shield_skipped = 0
            self._last_win = ""
            self._prev_down = False
            self._stop_evt.clear()
            self.recording = True

        def _loop():
            while not self._stop_evt.is_set():
                try:
                    self._tick()
                except Exception:
                    pass
                self._stop_evt.wait(self.poll_interval_s)

        self._thread = threading.Thread(target=_loop, name="atomic-skill-rec", daemon=True)
        self._thread.start()
        return {"recording": True, "steps_recorded": 0}

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "recording": self.recording,
                "steps_recorded": len(self.steps),
                "shield_skipped": self.shield_skipped,
                "steps": list(self.steps),
            }

    def stop(
        self,
        name: str = "",
        *,
        description: str = "Registrata live con AtoMic SkillRecorder",
        skills_dir: Path | None = None,
        save: bool = True,
    ) -> dict[str, Any]:
        self._stop_evt.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        with self._lock:
            self.recording = False
            captured = list(self.steps)
            skipped = self.shield_skipped
        if not captured:
            return {"ok": False, "reason": "no_steps_recorded", "shield_skipped": skipped}
        if not save:
            return {"ok": True, "saved": False, "steps": captured, "shield_skipped": skipped}
        skill_name = (name or "").strip() or f"Skill live {dt.datetime.now().strftime('%H:%M:%S')}"
        doc = compile_skill(skill_name, captured, description=description, tags=["recorded", "live"], skills_dir=skills_dir)
        return {"ok": True, "saved": True, "skill": doc, "shield_skipped": skipped}


_GLOBAL_RECORDER = SkillRecorder()


def start_recording() -> dict[str, Any]:
    return _GLOBAL_RECORDER.start()


def recording_status() -> dict[str, Any]:
    return _GLOBAL_RECORDER.status()


def stop_recording(name: str = "", skills_dir: Path | None = None) -> dict[str, Any]:
    return _GLOBAL_RECORDER.stop(name=name, skills_dir=skills_dir)


def export_community_skill(
    skill_id: str,
    *,
    author: str = "@community",
    category: str = "daily",
    skills_dir: Path | None = None,
) -> dict[str, Any]:
    """Exports a local .atomic-skill through the zero-tolerance sanitizer + canonical SHA-256 signer."""
    import skill_security
    doc = load_skill(skill_id, skills_dir=skills_dir)
    return skill_security.export_safe_skill(doc, author=author, category=category)


def import_community_skill(
    raw_doc: dict[str, Any],
    *,
    skills_dir: Path | None = None,
    revoked_doc: dict[str, Any] | None = None,
    authors_doc: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validates a community .atomic-skill with zero tolerance (payload + author + kill switch + diff)."""
    import author_security
    import skill_security

    hub_root = Path(__file__).resolve().parent.parent / "atomic-skills-hub"
    if revoked_doc is None:
        revoked_doc = author_security.load_json_optional(hub_root / "revoked.json")
    if authors_doc is None:
        authors_doc = author_security.load_json_optional(hub_root / "authors.json")

    safe_doc = skill_security.prepare_community_import(raw_doc)
    author_report = author_security.validate_author_binding(
        skill_id=safe_doc["id"],
        author_handle=str(safe_doc.get("author") or ""),
        authors_doc=authors_doc,
        revoked_doc=revoked_doc,
        doc=safe_doc,
    )
    path = _skill_path(safe_doc["id"], skills_dir)
    old_doc = None
    if path.is_file():
        try:
            old_doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            old_doc = None
    diff = author_security.diff_skill(old_doc, safe_doc)
    caps = author_security.extract_capabilities(safe_doc)

    # Always reset trust on any import or update (anti-rug-pull)
    safe_doc["trusted"] = False
    safe_doc["source"] = "hub"
    _save_atomic(path, safe_doc)
    return {
        **safe_doc,
        "author_tier": author_report["tier"],
        "author_tier_label": author_report["tier_label"],
        "capabilities": caps,
        "diff": diff,
    }
