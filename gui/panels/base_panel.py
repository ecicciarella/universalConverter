"""Base class for all operation panels."""
import functools
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from gui.theme import *


def _post(widget, fn, *args):
    """Schedule fn(*args) on the main thread, tolerating a torn-down UI.

    Tk raises TclError once the widget is destroyed and RuntimeError once the
    main loop has exited — both happen routinely when the user closes a panel
    or the app while a background operation is still running.
    """
    try:
        widget.after(0, fn, *args)
    except (tk.TclError, RuntimeError):
        pass


def _tk_safe(fn):
    """Swallow Tk errors from UI updates that land after the panel was destroyed."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except tk.TclError:
            return None
    return wrapper


class StatusBar(tk.Frame):
    """Bottom status area: '<Operazione> in corso (42%)  ›  <dettaglio>' + progress bar.

    The bar is only visible while an operation is running.
    """

    def __init__(self, parent):
        super().__init__(parent, bg=BG_DARK, padx=10, pady=6)
        self._op = "Operazione"
        self._bar_visible = False

        self._bar = ttk.Progressbar(self, style="Status.Horizontal.TProgressbar",
                                    orient=tk.HORIZONTAL, mode="determinate",
                                    maximum=1000)
        row = tk.Frame(self, bg=BG_DARK)
        row.pack(fill=tk.X, side=tk.BOTTOM)
        self._main_var = tk.StringVar(value="Pronto.")
        self._detail_var = tk.StringVar(value="")
        tk.Label(row, textvariable=self._main_var, font=FONT_SMALL,
                 bg=BG_DARK, fg=TEXT, anchor="w").pack(side=tk.LEFT)
        tk.Label(row, textvariable=self._detail_var, font=FONT_SMALL,
                 bg=BG_DARK, fg=TEXT_DIM, anchor="w").pack(side=tk.LEFT, padx=(12, 0))

    @_tk_safe
    def set(self, text):
        """Show a plain message and hide the progress bar."""
        self._hide_bar()
        self._main_var.set(text)
        self._detail_var.set("")

    @_tk_safe
    def start(self, op_label):
        """Begin a new operation: show the bar at 0%."""
        self._op = op_label
        if not self._bar_visible:
            self._bar.pack(fill=tk.X, side=tk.TOP, pady=(0, 5))
            self._bar_visible = True
        self.update_progress(0.0, "")

    @_tk_safe
    def update_progress(self, fraction, detail=""):
        fraction = min(1.0, max(0.0, fraction))
        self._bar["value"] = fraction * 1000
        self._main_var.set(f"{self._op} in corso ({int(fraction * 100)}%)")
        self._detail_var.set(f"›   {detail}" if detail else "")

    @_tk_safe
    def stop(self):
        """Hide the progress bar, leaving the current text in place."""
        self._hide_bar()

    def _hide_bar(self):
        if self._bar_visible:
            self._bar.pack_forget()
            self._bar_visible = False


class _ProgressReporter:
    """Thread-safe, throttled bridge from a worker thread to a StatusBar.

    Worker threads must not touch Tk widgets, so every update is marshalled onto
    the main thread. Updates that would not change the visible text are dropped,
    as are those arriving faster than the refresh interval — a 2000-page document
    would otherwise flood the event loop and freeze the very UI it is updating.
    """

    _MIN_INTERVAL = 0.05  # seconds

    def __init__(self, panel, status):
        self._panel = panel
        self._status = status
        self._last_pct = -1
        self._last_detail = None
        self._last_push = 0.0

    def __call__(self, fraction, detail=""):
        if self._status is None:
            return
        pct = int(min(1.0, max(0.0, fraction)) * 100)
        now = time.monotonic()
        if fraction < 1.0:
            if pct == self._last_pct and detail == self._last_detail:
                return
            if now - self._last_push < self._MIN_INTERVAL:
                return
        self._last_pct, self._last_detail, self._last_push = pct, detail, now
        _post(self._panel, self._status.update_progress, fraction, detail)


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
    op_label = "Operazione"  # verb shown in the status bar: "<op_label> in corso (42%)"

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
        bar = StatusBar(parent)
        bar.pack(fill=tk.X, side=tk.BOTTOM)
        return bar

    def _run_in_thread(self, fn, on_done=None, on_error=None, op_label=None):
        """Run fn(progress) in a background thread, driving the status bar.

        fn receives a progress callback it should call as progress(fraction, detail)
        with fraction in 0..1. on_done / on_error run on the main thread.
        """
        status = getattr(self, "status", None)
        if status is not None:
            status.start(op_label or self.op_label)
        report = _ProgressReporter(self, status)

        def _target():
            try:
                result = fn(report)
            except Exception as exc:
                _post(self, self._op_failed, exc, on_error)
            else:
                _post(self, self._op_finished, result, on_done)

        threading.Thread(target=_target, daemon=True).start()

    def _op_finished(self, result, on_done):
        status = getattr(self, "status", None)
        if status is None:
            if on_done:
                on_done(result)
            return
        status.update_progress(1.0, "Completato")
        if on_done:
            # Give Tk a frame to paint the full bar: on_done usually replaces the
            # status text and opens a modal dialog, hiding the 100% state instantly.
            try:
                self.after(60, on_done, result)
            except (tk.TclError, RuntimeError):
                pass

    def _op_failed(self, exc, on_error):
        status = getattr(self, "status", None)
        if status is not None:
            status.stop()
        if on_error:
            on_error(exc)
        else:
            messagebox.showerror("Errore", str(exc))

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
