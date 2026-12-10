
from pathlib import Path
import tkinter as tk
from tkinter import filedialog

def select_project_folder():
    """Abre o seletor nativo de pastas do Windows."""
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)

    try:
        selected = filedialog.askdirectory(
            title="BLOOD CODE - Selecionar pasta do projeto",
            mustexist=True
        )

        if not selected:
            print("\n[BLOOD] Seleção cancelada.")
            return None

        folder = Path(selected).resolve()

        if not folder.is_dir():
            print("\n[ERRO] Pasta inválida.")
            return None

        print(f"\n[OK] Projeto selecionado: {folder}")
        return folder

    except Exception as error:
        print(f"\n[ERRO] Não foi possível abrir o seletor: {error}")
        return None

    finally:
        root.destroy()
