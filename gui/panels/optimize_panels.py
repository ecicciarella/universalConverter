import os
import tkinter as tk
from tkinter import messagebox
from gui.panels.base_panel import BasePanel
from gui.theme import *
import ops.pdf_ops as pdf


class CompressPanel(BasePanel):
    title = "Compress PDF"
    description = ("Riduci le dimensioni del file PDF ricampionando le immagini incorporate,\n"
                   "che di norma occupano quasi tutto lo spazio del documento.")
    op_label = "Compressione"

    LEVELS = [
        ("leggera",     "Qualità alta",         "immagini fino a 200 DPI"),
        ("consigliata", "Consigliata",          "144 DPI, buon equilibrio"),
        ("massima",     "Massima compressione", "96 DPI, file più piccolo"),
    ]

    def _build_body(self):
        super()._build_body()
        b = self.body
        grid = tk.Frame(b, bg=BG_MEDIUM)
        grid.pack(fill=tk.X)
        self.in_var = tk.StringVar()
        self._file_row(grid, "File PDF:", self.in_var, self._pdf_types(), row=0)
        self.out_var = tk.StringVar()
        self._file_row(grid, "Output:", self.out_var, self._pdf_types(), save=True, row=1)

        self._label(grid, "Livello:").grid(row=2, column=0, sticky="nw", pady=(10, 4), padx=(0, 10))
        levels = tk.Frame(grid, bg=BG_MEDIUM)
        levels.grid(row=2, column=1, sticky="w", pady=(10, 4))
        self.level_var = tk.StringVar(value="consigliata")
        for value, label, hint in self.LEVELS:
            row = tk.Frame(levels, bg=BG_MEDIUM)
            row.pack(anchor="w")
            tk.Radiobutton(row, text=label, variable=self.level_var, value=value,
                           bg=BG_MEDIUM, fg=TEXT, selectcolor=BG_DARK,
                           activebackground=BG_MEDIUM, activeforeground=WHITE,
                           font=FONT_BODY).pack(side=tk.LEFT)
            tk.Label(row, text=f"— {hint}", font=FONT_SMALL,
                     bg=BG_MEDIUM, fg=TEXT_DIM).pack(side=tk.LEFT, padx=(4, 0))

        self._button(b, "Comprimi PDF", self._run, ACCENT).pack(pady=(16, 0), anchor="w")
        self.status = self._status_bar(self)

    def _run(self):
        inp, out = self.in_var.get(), self.out_var.get()
        if not inp or not out:
            messagebox.showwarning("Attenzione", "Compila tutti i campi.")
            return
        level = self.level_var.get()
        self._run_in_thread(
            lambda p: pdf.compress_pdf(inp, out, level, progress=p),
            on_done=lambda r: self._report(inp, r),
            on_error=lambda e: self.status.set(f"Errore: {e}")
        )

    def _report(self, src, out):
        before, after = os.path.getsize(src), os.path.getsize(out)
        pct = 100 - 100 * after / before if before else 0
        # MiB, to match the sizes Windows and macOS show in their file properties
        mb = 1 << 20
        summary = f"Da {before / mb:.1f} MB a {after / mb:.1f} MB ({pct:.0f}% in meno)"
        self.status.set(summary)
        messagebox.showinfo("Fatto", f"{summary}\n\n{out}")


class RepairPanel(BasePanel):
    title = "Repair PDF"
    description = "Tenta di riparare un PDF corrotto o mal formattato."
    op_label = "Riparazione"

    def _build_body(self):
        super()._build_body()
        b = self.body
        grid = tk.Frame(b, bg=BG_MEDIUM)
        grid.pack(fill=tk.X)
        self.in_var = tk.StringVar()
        self._file_row(grid, "File PDF:", self.in_var, self._pdf_types(), row=0)
        self.out_var = tk.StringVar()
        self._file_row(grid, "Output:", self.out_var, self._pdf_types(), save=True, row=1)
        self._button(b, "Ripara PDF", self._run, ACCENT).pack(pady=(16, 0), anchor="w")
        self.status = self._status_bar(self)

    def _run(self):
        inp, out = self.in_var.get(), self.out_var.get()
        if not inp or not out:
            messagebox.showwarning("Attenzione", "Compila tutti i campi.")
            return
        self._run_in_thread(
            lambda p: pdf.repair_pdf(inp, out, progress=p),
            on_done=lambda r: (self.status.set(f"Completato: {r}"),
                               messagebox.showinfo("Fatto", f"PDF riparato:\n{r}")),
            on_error=lambda e: self.status.set(f"Errore: {e}")
        )


class OCRPanel(BasePanel):
    title = "OCR PDF"
    description = "Applica il riconoscimento testo (OCR) a un PDF scansionato.\nRichiede: pytesseract, pdf2image, Poppler e Tesseract nel PATH."
    op_label = "OCR"

    def _build_body(self):
        super()._build_body()
        b = self.body
        grid = tk.Frame(b, bg=BG_MEDIUM)
        grid.pack(fill=tk.X)
        self.in_var = tk.StringVar()
        self._file_row(grid, "File PDF:", self.in_var, self._pdf_types(), row=0)
        self.out_var = tk.StringVar()
        self._file_row(grid, "Output:", self.out_var, self._pdf_types(), save=True, row=1)

        self._label(grid, "Lingue OCR (es. ita+eng):").grid(row=2, column=0, sticky="w", pady=4, padx=(0, 10))
        self.lang_var = tk.StringVar(value="ita+eng")
        self._entry(grid, self.lang_var, 20).grid(row=2, column=1, sticky="w", pady=4)

        self._button(b, "Esegui OCR", self._run, ACCENT).pack(pady=(16, 0), anchor="w")
        self.status = self._status_bar(self)

    def _run(self):
        inp, out = self.in_var.get(), self.out_var.get()
        if not inp or not out:
            messagebox.showwarning("Attenzione", "Compila tutti i campi.")
            return
        lang = self.lang_var.get() or "ita+eng"
        self._run_in_thread(
            lambda p: pdf.ocr_pdf(inp, out, lang, progress=p),
            on_done=lambda r: (self.status.set(f"Completato: {r}"),
                               messagebox.showinfo("Fatto", f"PDF OCR:\n{r}")),
            on_error=lambda e: self.status.set(f"Errore: {e}")
        )
