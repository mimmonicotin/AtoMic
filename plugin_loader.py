"""
plugin_loader.py — Caricatore automatico di plugin community da ./plugins/*.py.

Ogni file .py in plugins/ può esportare una lista TOOLS:
    TOOLS = [
        {
            "name": "mio_tool",
            "description": "Cosa fa il tool",
            "parameters": {"param1": {"type": "string", "description": "..."}},
            "required": ["param1"],
            "handler": lambda args: "...",
        }
    ]
AtoMic li registra automaticamente su Gemini Live, NVIDIA NIM e win_tools.TOOL_MAP!
"""
import importlib.util
from pathlib import Path

PLUGINS_DIR = Path(__file__).resolve().parent / "plugins"


def load_plugins() -> tuple[list[dict], dict]:
    """Carica tutti i plugin validi da plugins/*.py.
    Restituisce (specs_list, handlers_dict).
    """
    specs = []
    handlers = {}
    if not PLUGINS_DIR.exists():
        return specs, handlers

    for py_file in sorted(PLUGINS_DIR.glob("*.py")):
        if py_file.name.startswith("_"):
            continue
        try:
            spec = importlib.util.spec_from_file_location(f"atomic_plugin_{py_file.stem}", py_file)
            if not spec or not spec.loader:
                continue
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            for t in getattr(mod, "TOOLS", []):
                name = str(t.get("name", "")).strip()
                handler = t.get("handler")
                if not name or not callable(handler):
                    continue
                specs.append({
                    "name": name,
                    "description": str(t.get("description", name)),
                    "parameters": dict(t.get("parameters") or {}),
                    "required": list(t.get("required") or []),
                })
                handlers[name] = handler
        except Exception:
            continue

    return specs, handlers


def to_openai_tools(specs: list[dict]) -> list[dict]:
    out = []
    for s in specs:
        out.append({
            "type": "function",
            "function": {
                "name": s["name"],
                "description": s["description"],
                "parameters": {
                    "type": "object",
                    "properties": s["parameters"],
                    **({"required": s["required"]} if s["required"] else {}),
                },
            },
        })
    return out


def to_gemini_declarations(specs: list[dict], types_mod) -> list:
    type_map = {
        "string": types_mod.Type.STRING,
        "integer": types_mod.Type.INTEGER,
        "number": types_mod.Type.NUMBER,
        "boolean": types_mod.Type.BOOLEAN,
    }
    decls = []
    for s in specs:
        props = {}
        for k, v in s["parameters"].items():
            t = type_map.get(str(v.get("type", "string")).lower(), types_mod.Type.STRING)
            props[k] = types_mod.Schema(type=t, description=str(v.get("description", "")))
        decls.append(
            types_mod.FunctionDeclaration(
                name=s["name"],
                description=s["description"],
                parameters=types_mod.Schema(
                    type=types_mod.Type.OBJECT,
                    properties=props,
                    required=s["required"] or None,
                ),
            )
        )
    return decls
