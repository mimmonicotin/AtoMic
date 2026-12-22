"""
save_freeinference_key.py — Finestra sicura per salvare la chiave API FreeInference
direttamente nella cassaforte cifrata Windows DPAPI (vault.dpapi, AES-256).
La chiave non viene mai scritta in chiaro su disco né stampata in console.
"""
import sys
import tkinter as tk
from tkinter import messagebox
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(APP_DIR))
import secure_vault

VAULT_PATH = APP_DIR / "vault.dpapi"


def main():
    root = tk.Tk()
    root.title("AtoMic · Salva Chiave FreeInference (Cifrata)")
    root.configure(bg="#0B0D12")
    root.attributes("-topmost", True)
    root.geometry("460x210")
    root.resizable(False, False)

    tk.Label(
        root,
        text="Cassaforte Sicura · FreeInference.org",
        fg="#22E5B8",
        bg="#0B0D12",
        font=("Segoe UI", 12, "bold"),
    ).pack(anchor="w", padx=18, pady=(16, 4))

    tk.Label(
        root,
        text="Incolla la tua nuova chiave FreeInference.\nVerrà cifrata con Windows DPAPI (AES-256) in vault.dpapi.",
        fg="#94A3B8",
        bg="#0B0D12",
        font=("Segoe UI", 9),
        justify="left",
    ).pack(anchor="w", padx=18, pady=(0, 12))

    entry = tk.Entry(
        root,
        bg="#1A1F2B",
        fg="#F4F7FB",
        insertbackground="#22E5B8",
        relief="flat",
        font=("Segoe UI", 11),
        show="*",
    )
    entry.pack(fill="x", padx=18, ipady=6)
    entry.focus_force()

    def _save(_e=None):
        key = entry.get().strip()
        if len(key) < 8:
            messagebox.showwarning("AtoMic", "Inserisci una chiave API valida.", parent=root)
            return
        data = secure_vault.load_vault(VAULT_PATH) or {}
        data["FREEINFERENCE_API_KEY"] = key
        secure_vault.save_vault(VAULT_PATH, data)
        messagebox.showinfo("AtoMic", "Chiave cifrata e salvata nel Vault DPAPI (AES-256)!", parent=root)
        root.destroy()

    entry.bind("<Return>", _save)

    bar = tk.Frame(root, bg="#0B0D12")
    bar.pack(fill="x", padx=18, pady=(16, 12))
    tk.Button(
        bar,
        text="Salva nel Vault Cifrato",
        command=_save,
        bg="#0D9488",
        fg="#FFFFFF",
        relief="flat",
        font=("Segoe UI", 10, "bold"),
        padx=14,
        pady=6,
        cursor="hand2",
    ).pack(side="right")
    tk.Button(
        bar,
        text="Annulla",
        command=root.destroy,
        bg="#1A1F2B",
        fg="#94A3B8",
        relief="flat",
        font=("Segoe UI", 10),
        padx=12,
        pady=6,
        cursor="hand2",
    ).pack(side="right", padx=8)

    root.mainloop()


if __name__ == "__main__":
    main()
