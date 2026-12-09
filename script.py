import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime
import json
from tkinter import filedialog
import sys
import os

# Asegurar que el directorio raíz esté en el path para importar app.core
if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.core import (
    DATASETS,
    DEFAULT_DATASET,
    fetch_from_open_data,
)

# La lógica de datasets, normalización y consulta vive en app/core.py
FIELDS_ORDER = DATASETS[DEFAULT_DATASET]["fields"]


class SecopApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Analizador SECOP II (Datos Abiertos)")
        self.geometry("900x700")
        self.url_var = tk.StringVar()
        self.last_record = None
        self._build_ui()

    def _build_ui(self):
        style = ttk.Style()
        style.configure("TLabel", font=("Segoe UI", 10))
        style.configure("Heading.TLabel", font=("Segoe UI", 12, "bold"))
        style.configure("Hint.TLabel", foreground="gray")

        container = ttk.Frame(self, padding=12)
        container.pack(fill="both", expand=True)
        container.columnconfigure(0, weight=1)
        container.rowconfigure(3, weight=1)

        ttk.Label(
            container,
            text="Analizador de procesos SECOP II (Datos Abiertos)",
            style="Heading.TLabel",
        ).grid(row=0, column=0, sticky="w")

        url_frame = ttk.LabelFrame(
            container, text="URL del detalle de proceso SECOP II", padding=10
        )
        url_frame.grid(row=1, column=0, sticky="ew", pady=(10, 6))
        url_frame.columnconfigure(0, weight=1)

        entry = ttk.Entry(url_frame, textvariable=self.url_var)
        entry.grid(row=0, column=0, sticky="ew")
        entry.focus_set()

        ttk.Button(url_frame, text="Analizar", command=self.on_analyze).grid(
            row=0, column=1, padx=(8, 0)
        )

        btn_frame = ttk.Frame(container)
        btn_frame.grid(row=2, column=0, sticky="w", pady=(4, 8))
        ttk.Button(btn_frame, text="Descargar", command=self.on_save).pack(
            side="left", padx=4
        )
        ttk.Button(btn_frame, text="Limpiar", command=self.on_clear).pack(
            side="left", padx=4
        )

        frame_bottom = ttk.Frame(container, padding=10, relief="groove")
        frame_bottom.grid(row=3, column=0, sticky="nsew")
        frame_bottom.columnconfigure(0, weight=1)
        frame_bottom.rowconfigure(0, weight=1)

        self.text = tk.Text(
            frame_bottom,
            wrap="word",
            font=("Consolas", 10),
            background="#f8f9fa",
            relief="flat",
        )
        self.text.grid(row=0, column=0, sticky="nsew")
        self.text.tag_configure("label", font=("Consolas", 10, "bold"))

        scroll = ttk.Scrollbar(frame_bottom, command=self.text.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.text.config(yscrollcommand=scroll.set)

        help_text = (
            "Esta herramienta usa Datos Abiertos (p6dx-8zbt) de SECOP II.\n"
            "No depende de Selenium/Chrome y evita CAPTCHAs."
        )
        ttk.Label(container, text=help_text, style="Hint.TLabel").grid(
            row=4, column=0, sticky="w", pady=(6, 0)
        )

    def on_analyze(self):
        url = self.url_var.get().strip()
        if not url:
            messagebox.showwarning(
                "Falta URL", "Por favor pega una URL de detalle de proceso del SECOP II."
            )
            return

        self.text.delete("1.0", tk.END)

        try:
            record = fetch_from_open_data(url, DEFAULT_DATASET)
        except Exception as e:
            messagebox.showerror("Error al analizar", str(e))
            return
        self.last_record = record

        lines = []
        for field in FIELDS_ORDER:
            value = record.get(field, "No disponible")
            if field in ("Valor del contrato", "Presupuesto base"):
                value = self._format_currency(value)
            lines.append((field, value))
        lines.append(("Consultado", record.get("Consultado")))

        self._render(lines)

    def _render(self, items):
        """Renderiza pares etiqueta-valor con etiquetas en negrita."""
        self.text.delete("1.0", tk.END)
        for label, value in items:
            self.text.insert(tk.END, f"{label}: ", ("label",))
            self.text.insert(tk.END, f"{value}\n\n")

    def _format_currency(self, value):
        """Formatea valores a pesos colombianos con separadores de miles."""
        if value in (None, "No disponible"):
            return "No disponible"
        try:
            num = float(str(value).replace(",", "").replace(" ", ""))
            return f"${num:,.0f} COP"
        except Exception:
            return str(value)

    def on_save(self):
        """Guarda la última consulta en JSON."""
        if not self.last_record:
            messagebox.showwarning("Sin datos", "No hay resultados para descargar.")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON", "*.json"), ("Todos", "*.*")],
            title="Guardar consulta"
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self.last_record, f, ensure_ascii=False, indent=2)
            messagebox.showinfo("Guardado", f"Consulta guardada en:\n{path}")
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo guardar: {e}")

    def on_clear(self):
        """Limpia la URL y el resultado mostrado."""
        self.url_var.set("")
        self.text.delete("1.0", tk.END)
        self.last_record = None


if __name__ == "__main__":
    app = SecopApp()
    app.mainloop()
