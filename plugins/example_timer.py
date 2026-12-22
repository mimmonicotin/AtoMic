"""
example_timer.py — Plugin di esempio per AtoMic (cartella plugins/).
Aggiunge il comando vocale `imposta_timer` ("Mettimi un timer di 5 minuti per la pausa").
"""
import threading
import time
import win_tools


def _imposta_timer(args: dict) -> str:
    minuti = float(args.get("minuti", 1))
    secondi = max(3, int(round(minuti * 60)))
    etichetta = str(args.get("etichetta", "Timer")).strip() or "Timer"

    def _wait():
        time.sleep(secondi)
        win_tools.speak_windows(f"Attenzione! Il timer {etichetta} è scaduto.")

    threading.Thread(target=_wait, daemon=True).start()
    return f"Timer '{etichetta}' impostato per {minuti:g} minuti."


TOOLS = [
    {
        "name": "imposta_timer",
        "description": "Imposta un timer/promemoria vocale tra N minuti (es. pausa Pomodoro, cottura, call).",
        "parameters": {
            "minuti": {"type": "number", "description": "Durata in minuti (può essere decimale, es. 0.5 per 30 secondi)."},
            "etichetta": {"type": "string", "description": "Nome del timer (es. 'Pausa studio')."},
        },
        "required": ["minuti"],
        "handler": _imposta_timer,
    }
]
