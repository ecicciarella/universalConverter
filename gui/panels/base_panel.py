"""Base class for all operation panels."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading
import os
from gui.theme import *


class FileListFrame(tk.Frame):
    """Reorderable file list: add/remove buttons, ↑/↓ and drag & drop to reorder."""

    def __init__(self, parent, filetypes, height=8):
        super().__init__(parent, bg=BG_MEDIUM)
        self.filetypes = filetypes
        self._drag_idx = None

        self.listbox = tk.Listbox(self, bg=BG_DARK, fg=TEXT, font=FONT_BODY,
                                  selectmode=tk.EXTENDED, height=height, relief=tk.FLAT,
                                  activestyle="none", selectbackground=ACCENT,
                                  selectforeground=WHITE)
        self.listbox.pack(fill=tk.X, pady=(4, 8))
        self.listbox.bind("<ButtonPress-1>", self._on_press)
        self.listbox.bind("<B1-Motion>", self._on_motion)
        self.listbox.bind("<ButtonRelease-1>", lambda e: setattr(self, "_drag_idx", None))
        self.listbox.bind("<Delete>", lambda e: self.remove_selected())

        btn_row = tk.Frame(self, bg=BG_MEDIUM)
        btn_row.pack(fill=tk.X)
        for text, cmd, color in (
            ("+ Aggiungi", self.add_files, BG_LIGHT),
            ("Rimuovi sel.", self.remove_selected, BG_DARK),
            ("↑ Su", lambda: self.move(-1), BG_DARK),
            ("↓ Giù", lambda: self.move(1), BG_DARK),
            ("Svuota", self.clear, BG_DARK),
        ):
            tk.Button(btn_row, text=text, command=cmd, bg=color, fg=WHITE,
                      activebackground=ACCENT2, activeforeground=WHITE,
                      font=FONT_BODY, relief=tk.FLAT, padx=12, pady=6,
                      cursor="hand2").pack(side=tk.LEFT, padx=(0, 6))

    # -- public API -----------------------------------------------------

    def paths(self):
        return list(self.listbox.get(0, tk.END))

    def add_files(self):
        for p in filedialog.askopenfilenames(filetypes=self.filetypes):
            self.listbox.insert(tk.END, p)

    def remove_selected(self):
        for i in reversed(self.listbox.curselection()):
            self.listbox.delete(i)

    def clear(self):
        self.listbox.delete(0, tk.END)

    def move(self, direction):
        sel = list(self.listbox.curselection())
        if not sel:
            return
        if direction == -1 and sel[0] == 0:
            return
        if direction == 1 and sel[-1] == self.listbox.size() - 1:
            return
        self.listbox.selection_clear(0, tk.END)
        for i in sel[::-direction]:
            j = i + direction
            item = self.listbox.get(i)
            self.listbox.delete(i)
            self.listbox.insert(j, item)
            self.listbox.selection_set(j)

    # -- drag & drop reorder ---------------------------------------------

    def _on_press(self, event):
        self._drag_idx = self.listbox.nearest(event.y)

    def _on_motion(self, event):
        if self._drag_idx is None or self.listbox.size() == 0:
            return "break"
        i = self.listbox.nearest(event.y)
        if i != self._drag_idx:
            item = self.listbox.get(self._drag_idx)
            self.listbox.delete(self._drag_idx)
            self.listbox.insert(i, item)
            self.listbox.selection_clear(0, tk.END)
            self.listbox.selection_set(i)
            self._drag_idx = i
        return "break"


class BasePanel(tk.Frame):
    title = "Operazione"
    description = ""

    def __init__(self, parent):
        super().__init__(parent, bg=BG_MEDIUM)
        self._build_header()
        self._build_body()

    # ------------------------------------------------------------------
    # Header
    # ------------------------------------------------------------------

    def _build_header(self):
        hdr = tk.Frame(self, bg=BG_LIGHT, padx=30, pady=20)
        hdr.pack(fill=tk.X)
        tk.Label(hdr, text=self.title, font=FONT_TITLE, bg=BG_LIGHT, fg=WHITE).pack(anchor="w")
        if self.description:
            tk.Label(hdr, text=self.description, font=FONT_BODY, bg=BG_LIGHT, fg=TEXT_DIM).pack(anchor="w", pady=(4, 0))

    # ------------------------------------------------------------------
    # Body  – subclasses call helpers below inside _build_body()
    # ------------------------------------------------------------------

    def _build_body(self):
        self.body = tk.Frame(self, bg=BG_MEDIUM, padx=30, pady=20)
        self.body.pack(fill=tk.BOTH, expand=True)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _label(self, parent, text, **kw):
        return tk.Label(parent, text=text, font=FONT_BODY, bg=BG_MEDIUM, fg=TEXT, **kw)

    def _entry(self, parent, textvariable, width=50):
        return tk.Entry(parent, textvariable=textvariable, width=width,
                        bg=BG_DARK, fg=TEXT, insertbackground=TEXT,
                        relief=tk.FLAT, font=FONT_BODY)

    def _button(self, parent, text, command, color=ACCENT, fg=WHITE):
        btn = tk.Button(parent, text=text, command=command,
                        bg=color, fg=fg, activebackground=ACCENT2,
                        activeforeground=WHITE, font=FONT_BODY,
                        relief=tk.FLAT, padx=12, pady=6, cursor="hand2")
        return btn

    def _file_row(self, parent, label_text, var, filetypes=None, save=False, row=0):
        """One row: label + entry + browse button."""
        filetypes = filetypes or [("Tutti i file", "*.*")]
        self._label(parent, label_text).grid(row=row, column=0, sticky="w", pady=4, padx=(0, 10))
        e = self._entry(parent, var, width=45)
        e.grid(row=row, column=1, sticky="ew", pady=4)

        def browse():
            if save:
                p = filedialog.asksaveasfilename(filetypes=filetypes, defaultextension=filetypes[0][1])
            else:
                p = filedialog.askopenfilename(filetypes=filetypes)
            if p:
                var.set(p)

        self._button(parent, "Sfoglia", browse, color=BG_LIGHT).grid(row=row, column=2, padx=(8, 0), pady=4)
        parent.columnconfigure(1, weight=1)

    def _status_bar(self, parent):
        frame = tk.Frame(parent, bg=BG_DARK, padx=10, pady=6)
        frame.pack(fill=tk.X, side=tk.BOTTOM)
        var = tk.StringVar(value="Pronto.")
        lbl = tk.Label(frame, textvariable=var, font=FONT_SMALL, bg=BG_DARK, fg=TEXT_DIM, anchor="w")
        lbl.pack(fill=tk.X)
        return var

    def _progress(self, parent):
        pb = ttk.Progressbar(parent, mode="indeterminate", length=400)
        return pb

    def _run_in_thread(self, fn, on_done=None, on_error=None):
        """Run fn() in background thread; call on_done/on_error on main thread."""
        def _target():
            try:
                result = fn()
                self.after(0, lambda: on_done(result) if on_done else None)
            except Exception as exc:
                self.after(0, lambda: on_error(exc) if on_error else messagebox.showerror("Errore", str(exc)))
        threading.Thread(target=_target, daemon=True).start()

    @staticmethod
    def _parse_pages(text):
        """Parse '1,3,5-7' into [1, 3, 5, 6, 7]."""
        pages = []
        for part in text.split(","):
            part = part.strip()
            if "-" in part:
                a, z = part.split("-", 1)
                pages.extend(range(int(a), int(z) + 1))
            elif part:
                pages.append(int(part))
        return pages

    @staticmethod
    def _pdf_types():
        return [("File PDF", "*.pdf"), ("Tutti i file", "*.*")]

    @staticmethod
    def _image_types():
        return [("Immagini", "*.jpg *.jpeg *.png *.bmp *.tiff *.webp"), ("Tutti i file", "*.*")]
