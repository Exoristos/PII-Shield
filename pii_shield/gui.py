"""Tkinter + ttk desktop GUI for pii-shield (stdlib only).

A local, reversible PII anonymizer. The user pastes sensitive text,
anonymizes it, sends the anonymized text to an external AI outside the app,
pastes the AI reply back, and restores the original values via a shared
in-memory vault.

Run with:
    uv run python -m pii_shield.gui
"""

from __future__ import annotations

import threading
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import filedialog, ttk

from pii_shield import Anonymizer, Vault
from pii_shield.fileio import anonymize_file, deanonymize_file
from pii_shield.fileio._common import _read_text
from pii_shield.prompt import PROMPT_TEMPLATE, PROMPT_TEMPLATE_EN

# ---------------------------------------------------------------------------
# Visual theme — a calm, bank-appropriate palette on the "clam" theme so
# colors render predictably across platforms.
# ---------------------------------------------------------------------------

COLORS = {
    "bg":           "#eef1f5",   # page background
    "surface":      "#ffffff",   # cards
    "surface_alt":  "#f6f7f9",   # text-area inset
    "border":       "#d6dbe3",
    "border_focus": "#9aa3b2",
    "text":         "#1f2733",
    "muted":        "#6a7382",
    "accent":       "#1d4ed8",   # primary blue
    "accent_hover": "#1e40af",
    "accent_press": "#1736a0",
    "accent_soft":  "#e7ecfb",
    "success":      "#15803d",
    "warning":      "#b45309",
    "error":        "#b91c1c",
    "disabled":     "#aab2bf",
}

LANG_DISPLAY = {"tr": "Türkçe", "en": "English"}
DISPLAY_TO_LANG = {v: k for k, v in LANG_DISPLAY.items()}

# Below this window width the two panes stack vertically instead of side by side.
STACK_THRESHOLD = 760


class PiiShieldApp:
    """Controller for the pii-shield Tkinter UI."""

    # -- construction --------------------------------------------------------
    def __init__(self, root: tk.Tk) -> None:
        self.root = root

        # session state
        self.vault = Vault()
        self.anonymizer: Anonymizer | None = None
        self.language = "tr"                       # "tr" | "en"
        self.vault_count = tk.StringVar(value="Kasa: 0 öğe")
        self._load_state: dict = {"done": False}
        self._orientation: str | None = None
        # file-operation session state (mirrors the _load_state polling pattern)
        self.file_status = tk.StringVar(value="")
        self._file_op_state: dict | None = None

        self._init_fonts()
        self._apply_theme()
        self._build_ui()
        self._start_loading()

    # -- fonts ---------------------------------------------------------------
    def _init_fonts(self) -> None:
        base = tkfont.nametofont("TkDefaultFont").actual()["family"]
        self.f_title  = tkfont.Font(family=base, size=15, weight="bold")
        self.f_pane   = tkfont.Font(family=base, size=11, weight="bold")
        self.f_body   = tkfont.Font(family=base, size=10)
        self.f_small  = tkfont.Font(family=base, size=9)
        self.f_bold9  = tkfont.Font(family=base, size=9, weight="bold")
        self.f_mono   = tkfont.Font(family="Consolas", size=10)

    # -- theme ---------------------------------------------------------------
    def _apply_theme(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        c = COLORS
        style.configure(".", background=c["bg"], foreground=c["text"], font=self.f_body)

        # frames
        style.configure("TFrame", background=c["bg"])
        style.configure("Card.TFrame", background=c["surface"])
        style.configure("CardBorder.TFrame", background=c["border"])

        # labels
        style.configure("TLabel", background=c["bg"], foreground=c["text"], font=self.f_body)
        style.configure("Card.TLabel", background=c["surface"], foreground=c["text"])
        style.configure("Muted.TLabel", background=c["bg"], foreground=c["muted"], font=self.f_small)
        style.configure("MutedCard.TLabel", background=c["surface"], foreground=c["muted"], font=self.f_small)
        style.configure("Title.TLabel", background=c["bg"], foreground=c["text"], font=self.f_title)
        style.configure("Pane.TLabel", background=c["surface"], foreground=c["text"], font=self.f_pane)
        style.configure("PaneNum.TLabel", background=c["surface"], foreground=c["accent"], font=self.f_pane)
        style.configure("ReviewOk.TLabel", background=c["surface"], foreground=c["success"], font=self.f_bold9)
        style.configure("ReviewWarn.TLabel", background=c["surface"], foreground=c["warning"], font=self.f_small)

        # buttons — primary (accent) and secondary
        style.configure("TButton", font=self.f_body, padding=(12, 6))
        style.configure("Accent.TButton",
                        background=c["accent"], foreground="#ffffff",
                        bordercolor=c["accent"], focuscolor=c["accent_soft"],
                        font=self.f_body, padding=(14, 7))
        style.map("Accent.TButton",
                  background=[("pressed", c["accent_press"]),
                              ("active", c["accent_hover"]),
                              ("disabled", c["surface_alt"])],
                  foreground=[("disabled", c["disabled"])],
                  bordercolor=[("disabled", c["border"])])
        style.configure("Secondary.TButton",
                        background=c["surface"], foreground=c["text"],
                        bordercolor=c["border"], focuscolor=c["accent_soft"],
                        font=self.f_body, padding=(12, 6))
        style.map("Secondary.TButton",
                  background=[("active", c["surface_alt"]),
                              ("disabled", c["surface_alt"])],
                  foreground=[("disabled", c["disabled"])],
                  bordercolor=[("disabled", c["border"])])

        # combobox
        style.configure("TCombobox", fieldbackground=c["surface"], background=c["surface"],
                        foreground=c["text"], bordercolor=c["border"],
                        arrowcolor=c["muted"], padding=(8, 5))
        style.map("TCombobox",
                  fieldbackground=[("readonly", c["surface"])],
                  bordercolor=[("focus", c["border_focus"])])
        self.root.option_add("*TCombobox*Listbox.background", c["surface"])
        self.root.option_add("*TCombobox*Listbox.foreground", c["text"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", c["accent_soft"])
        self.root.option_add("*TCombobox*Listbox.selectForeground", c["text"])

        # progressbar / scrollbar / separator
        style.configure("TProgressbar", background=c["accent"],
                        troughcolor=c["surface_alt"], bordercolor=c["border"])
        style.configure("TScrollbar", background=c["surface_alt"],
                        troughcolor=c["surface"], bordercolor=c["surface"],
                        arrowcolor=c["muted"])
        style.configure("TSeparator", background=c["border"])

        # loading overlay
        style.configure("Overlay.TFrame", background=c["surface"])
        style.configure("OverlayTitle.TLabel", background=c["surface"], foreground=c["text"], font=self.f_title)
        style.configure("Overlay.TLabel", background=c["surface"], foreground=c["text"], font=self.f_body)
        style.configure("OverlayMuted.TLabel", background=c["surface"], foreground=c["muted"], font=self.f_small)

    # -- UI skeleton ---------------------------------------------------------
    def _build_ui(self) -> None:
        self.root.title("PII Shield — Yerel Anonimleştirici")
        self.root.geometry("1040x700")
        self.root.minsize(680, 560)
        self.root.configure(background=COLORS["bg"])
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self._build_menubar()

        # center on screen
        self.root.update_idletasks()
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        x = max(0, (sw - 1040) // 2)
        y = max(0, (sh - 700) // 3)
        self.root.geometry(f"+{x}+{y}")

        self._build_header()
        ttk.Separator(self.root).pack(fill="x", padx=16)

        # two-pane container
        self.container = ttk.Frame(self.root)
        self.container.pack(fill="both", expand=True, padx=16, pady=12)
        self.container.bind("<Configure>", self._on_container_configure)

        self.pane1_border, _ = self._build_pane1(self.container)
        self.pane2_border, _ = self._build_pane2(self.container)
        self._apply_layout(self.container.winfo_width() or 1040)

        # footer hint
        footer = ttk.Frame(self.root)
        footer.pack(fill="x", padx=16, pady=(0, 10))
        ttk.Label(
            footer,
            text="Akış: 1) hassas metni yapıştırıp anonimleştir  →  2) anonim metni dış yapay zekâya gönder  →  3) yanıtı geri yapıştırıp geri al.",
            style="Muted.TLabel",
        ).pack(side="left")

        # file-operation status bar (small, unobtrusive — reuses Muted.TLabel)
        file_bar = ttk.Frame(self.root)
        file_bar.pack(fill="x", padx=16, pady=(0, 8))
        self.file_status_label = ttk.Label(
            file_bar, textvariable=self.file_status, style="Muted.TLabel",
        )
        self.file_status_label.pack(side="left")

        self._build_loading_overlay()
        self.root.bind_all("<Control-Return>", self._on_ctrl_enter)

    def _build_header(self) -> None:
        header = ttk.Frame(self.root)
        header.pack(fill="x", padx=16, pady=(14, 10))

        ttk.Label(header, text="PII Shield", style="Title.TLabel").pack(side="left")
        ttk.Label(header, text="Yerel anonimleştirici", style="Muted.TLabel"
                  ).pack(side="left", padx=(10, 0), pady=(4, 0))

        right = ttk.Frame(header)
        right.pack(side="right")

        ttk.Label(right, text="Dil", style="Muted.TLabel").pack(side="left", padx=(0, 6), pady=(4, 0))
        self.lang_combo = ttk.Combobox(right, width=8, state="readonly",
                                       values=list(LANG_DISPLAY.values()))
        self.lang_combo.set(LANG_DISPLAY["tr"])
        self.lang_combo.pack(side="left")
        self.lang_combo.bind("<<ComboboxSelected>>", self._on_language_change)

        self.prompt_btn = ttk.Button(right, text="Prompt şablonunu kopyala",
                                     style="Secondary.TButton", command=self._on_copy_prompt)
        self.prompt_btn.pack(side="left", padx=(10, 0))

        ttk.Label(right, textvariable=self.vault_count, style="Muted.TLabel"
                  ).pack(side="left", padx=(12, 0), pady=(4, 0))

    # -- menubar (Dosya) -----------------------------------------------------
    def _build_menubar(self) -> None:
        self.menubar = tk.Menu(self.root, tearoff=0)
        self.file_menu = tk.Menu(self.menubar, tearoff=0)
        self.file_menu.add_command(
            label="Dosya Aç (Anonimleştir)…",
            command=self._on_file_anonymize,
            accelerator="Ctrl+O",
        )
        self.file_menu.add_command(
            label="Anonim Dosya Aç (Geri Al)…",
            command=self._on_file_deanonymize,
            accelerator="Ctrl+Shift+O",
        )
        self.file_menu.add_separator()
        self.file_menu.add_command(
            label="Kapat",
            command=self._on_close,
            accelerator="Ctrl+Q",
        )
        self.menubar.add_cascade(label="Dosya", menu=self.file_menu)
        self.root.config(menu=self.menubar)

        # keyboard shortcuts (lowercase keysym = no shift; capital = with shift)
        self.root.bind_all("<Control-o>", lambda _e: self._on_file_anonymize())
        self.root.bind_all("<Control-Shift-O>", lambda _e: self._on_file_deanonymize())
        self.root.bind_all("<Control-q>", lambda _e: self._on_close())

    # -- file operations (background thread, mirrors _load_state) -------------
    def _set_file_menu_enabled(self, enabled: bool) -> None:
        state = "normal" if enabled else "disabled"
        for i in range(2):  # the two file-op entries (before the separator)
            self.file_menu.entryconfig(i, state=state)

    def _set_file_status(self, text: str, kind: str = "info") -> None:
        color = {
            "info": COLORS["muted"],
            "success": COLORS["success"],
            "warning": COLORS["warning"],
            "error": COLORS["error"],
        }.get(kind, COLORS["muted"])
        self.file_status.set(text)
        self.file_status_label.configure(foreground=color)

    def _on_file_anonymize(self) -> None:
        if self._file_op_state is not None:
            return  # operation already running
        if self.anonymizer is None:
            self._set_file_status("Anonimleştirici henüz yüklenmedi, lütfen bekleyin.", "warning")
            return
        path_in = filedialog.askopenfilename(
            parent=self.root,
            title="Anonimleştirilecek dosyayı seç",
            filetypes=[("CSV / JSON / Excel", "*.csv *.json *.xlsx"), ("Tüm dosyalar", "*.*")],
        )
        if not path_in:
            return
        p = Path(path_in)
        path_out = filedialog.asksaveasfilename(
            parent=self.root,
            title="Anonimleştirilmiş dosyayı kaydet",
            initialfile=f"{p.stem}_anonim{p.suffix}",
            defaultextension=p.suffix,
            filetypes=[("CSV / JSON / Excel", "*.csv *.json *.xlsx"), ("Tüm dosyalar", "*.*")],
        )
        if not path_out:
            return
        self._start_file_op("anon", path_in, path_out)

    def _on_file_deanonymize(self) -> None:
        if self._file_op_state is not None:
            return  # operation already running
        if self.anonymizer is None:
            self._set_file_status("Anonimleştirici henüz yüklenmedi, lütfen bekleyin.", "warning")
            return
        path_in = filedialog.askopenfilename(
            parent=self.root,
            title="Geri yüklenecek anonim dosyayı seç",
            filetypes=[("Metin / CSV / JSON / Excel", "*.csv *.json *.txt *.xlsx"), ("Tüm dosyalar", "*.*")],
        )
        if not path_in:
            return
        p = Path(path_in)
        path_out = filedialog.asksaveasfilename(
            parent=self.root,
            title="Geri yüklenmiş dosyayı kaydet",
            initialfile=f"{p.stem}_geri{p.suffix}",
            defaultextension=p.suffix,
            filetypes=[("Metin / CSV / JSON / Excel", "*.csv *.json *.txt *.xlsx"), ("Tüm dosyalar", "*.*")],
        )
        if not path_out:
            return
        self._start_file_op("deanon", path_in, path_out)

    def _start_file_op(self, kind: str, path_in: str, path_out: str) -> None:
        self._file_op_state = {
            "done": False,
            "kind": kind,
            "path_in": path_in,
            "path_out": path_out,
            "anonymizer": self.anonymizer,
            "vault": self.vault,
        }
        self._set_file_status("İşleniyor…", "info")
        self._set_file_menu_enabled(False)
        t = threading.Thread(target=self._file_worker, args=(self._file_op_state,), daemon=True)
        t.start()
        self.root.after(150, self._poll_file_op)

    @staticmethod
    def _file_worker(state: dict) -> None:
        try:
            if state["kind"] == "anon":
                state["result"] = anonymize_file(
                    state["path_in"], state["path_out"],
                    state["anonymizer"], state["vault"],
                )
            else:
                state["result"] = deanonymize_file(
                    state["path_in"], state["path_out"],
                    state["anonymizer"], state["vault"],
                )
        except Exception as e:  # noqa: BLE001 — surface ValueError + others in status bar
            state["error"] = e
        finally:
            state["done"] = True

    def _poll_file_op(self) -> None:
        state = self._file_op_state
        if state is None or not state.get("done"):
            self.root.after(150, self._poll_file_op)
            return
        self._finish_file_op(state)

    def _finish_file_op(self, state: dict) -> None:
        self._set_file_menu_enabled(True)
        err = state.get("error")
        if err is not None:
            self._set_file_status(f"Hata: {err}", "error")
            self._file_op_state = None
            return

        res = state["result"]
        out_name = Path(state["path_out"]).name
        if state["kind"] == "anon":
            if res.entities:
                breakdown = ", ".join(f"{k}: {v}" for k, v in res.entities.items())
                self._set_file_status(
                    f"✓ {res.replaced} PII değiştirildi → {out_name} · {breakdown}",
                    "success",
                )
            else:
                self._set_file_status(
                    f"✓ {res.replaced} PII değiştirildi → {out_name}", "success",
                )
            self._update_vault_count()
        else:
            msg = f"✓ {res.replaced} geri yüklendi → {out_name}"
            if res.unmatched:
                self._render_unmatched(res.unmatched, res.replaced)
                self._set_file_status(f"{msg} · {len(res.unmatched)} eşleşmedi", "warning")
            else:
                self._set_file_status(msg, "success")
        self._file_op_state = None

    # -- import into text panes (text-file read + paste) ---------------------
    def _import_text_file(self, target: tk.Text, title: str) -> None:
        """Open a text file and paste its content into the `target` Text widget."""
        if self.anonymizer is None:
            self._set_file_status("Anonimleştirici henüz yüklenmedi, lütfen bekleyin.", "warning")
            return
        path = filedialog.askopenfilename(
            parent=self.root,
            title=title,
            filetypes=[("Metin / CSV / JSON", "*.csv *.json *.txt *.log"),
                       ("Tüm dosyalar", "*.*")],
        )
        if not path:
            return
        try:
            content = _read_text(Path(path))
        except Exception as e:  # noqa: BLE001 — surface ValueError + decode errors
            self._set_file_status(f"Dosya okunamadı: {e}", "error")
            return
        target.delete("1.0", "end")
        target.insert("1.0", content)
        name = Path(path).name
        self._set_file_status(f"{name} içe aktarıldı ({len(content)} karakter)", "info")

    def _on_import_to_pane1(self) -> None:
        self._import_text_file(self.anon_in, "Anonimleştirilecek metni içe aktar")

    def _on_import_to_pane2(self) -> None:
        self._import_text_file(self.deanon_in, "Geri yüklenecek metni içe aktar")

    # -- pane 1: anonymize ---------------------------------------------------
    def _build_pane1(self, parent) -> tuple[ttk.Frame, ttk.Frame]:
        border, inner = self._make_card(parent)

        head = ttk.Frame(inner, style="Card.TFrame")
        head.pack(fill="x")
        ttk.Label(head, text="1", style="PaneNum.TLabel").pack(side="left")
        ttk.Label(head, text="Anonimleştir", style="Pane.TLabel").pack(side="left", padx=(8, 0))
        ttk.Label(head, text="— hassas metni yapıştır", style="MutedCard.TLabel"
                  ).pack(side="left", padx=(8, 0), pady=(2, 0))

        ttk.Label(inner, text="Girdi (hassas metin)", style="Card.TLabel"
                  ).pack(anchor="w", pady=(12, 4))
        self.anon_in, w_in = self._make_text(inner, height=6)
        w_in.pack(fill="both", expand=True)

        btnrow = ttk.Frame(inner, style="Card.TFrame")
        btnrow.pack(fill="x", pady=(10, 0))
        self.anon_btn = ttk.Button(btnrow, text="Anonimleştir", style="Accent.TButton",
                                  command=self._on_anonymize)
        self.anon_btn.pack(side="left")
        ttk.Button(btnrow, text="Temizle", style="Secondary.TButton",
                   command=self._clear_pane1).pack(side="left", padx=(8, 0))
        ttk.Button(btnrow, text="Dosyadan yükle", style="Secondary.TButton",
                   command=self._on_import_to_pane1).pack(side="left", padx=(8, 0))

        ttk.Label(inner, text="Çıktı (anonim)", style="Card.TLabel"
                  ).pack(anchor="w", pady=(12, 4))
        self.anon_out, w_out = self._make_text(inner, height=6, readonly=True)
        w_out.pack(fill="both", expand=True)

        outrow = ttk.Frame(inner, style="Card.TFrame")
        outrow.pack(fill="x", pady=(10, 0))
        self.anon_copy_btn = ttk.Button(outrow, text="Kopyala", style="Secondary.TButton",
                                        command=lambda: self._copy_text(self.anon_out, self.anon_copy_btn))
        self.anon_copy_btn.pack(side="left")
        self.anon_status = ttk.Label(outrow, text="", style="MutedCard.TLabel")
        self.anon_status.pack(side="left", padx=(12, 0))

        return border, inner

    # -- pane 2: deanonymize -------------------------------------------------
    def _build_pane2(self, parent) -> tuple[ttk.Frame, ttk.Frame]:
        border, inner = self._make_card(parent)

        head = ttk.Frame(inner, style="Card.TFrame")
        head.pack(fill="x")
        ttk.Label(head, text="2", style="PaneNum.TLabel").pack(side="left")
        ttk.Label(head, text="Geri al (De-anonimleştir)", style="Pane.TLabel").pack(side="left", padx=(8, 0))
        ttk.Label(head, text="— yapay zekâ yanıtını yapıştır", style="MutedCard.TLabel"
                  ).pack(side="left", padx=(8, 0), pady=(2, 0))

        ttk.Label(inner, text="Girdi (yapay zekâ yanıtı)", style="Card.TLabel"
                  ).pack(anchor="w", pady=(12, 4))
        self.deanon_in, w_in = self._make_text(inner, height=5)
        w_in.pack(fill="both", expand=True)

        btnrow = ttk.Frame(inner, style="Card.TFrame")
        btnrow.pack(fill="x", pady=(10, 0))
        self.deanon_btn = ttk.Button(btnrow, text="Geri al", style="Accent.TButton",
                                     command=self._on_deanonymize)
        self.deanon_btn.pack(side="left")
        ttk.Button(btnrow, text="Temizle", style="Secondary.TButton",
                   command=self._clear_pane2).pack(side="left", padx=(8, 0))
        ttk.Button(btnrow, text="Dosyadan yükle", style="Secondary.TButton",
                   command=self._on_import_to_pane2).pack(side="left", padx=(8, 0))

        ttk.Label(inner, text="Çıktı (geri yüklenen metin)", style="Card.TLabel"
                  ).pack(anchor="w", pady=(12, 4))
        self.deanon_out, w_out = self._make_text(inner, height=4, readonly=True)
        w_out.pack(fill="both", expand=True)

        outrow = ttk.Frame(inner, style="Card.TFrame")
        outrow.pack(fill="x", pady=(10, 0))
        self.deanon_copy_btn = ttk.Button(outrow, text="Kopyala", style="Secondary.TButton",
                                          command=lambda: self._copy_text(self.deanon_out, self.deanon_copy_btn))
        self.deanon_copy_btn.pack(side="left")
        self.deanon_status = ttk.Label(outrow, text="", style="MutedCard.TLabel")
        self.deanon_status.pack(side="left", padx=(12, 0))

        # unmatched-token review panel
        ttk.Separator(inner).pack(fill="x", pady=(12, 8))
        ttk.Label(inner, text="Eşleşme kontrolü", style="Card.TLabel").pack(anchor="w")
        self.review_inner = ttk.Frame(inner, style="Card.TFrame")
        self.review_inner.pack(fill="x", pady=(6, 0))
        self._render_unmatched(None)

        return border, inner

    # -- factories -----------------------------------------------------------
    def _make_card(self, parent) -> tuple[ttk.Frame, ttk.Frame]:
        border = ttk.Frame(parent, style="CardBorder.TFrame")
        inner = ttk.Frame(border, style="Card.TFrame")
        inner.pack(fill="both", expand=True, padx=1, pady=1)  # 1px border ring
        return border, inner

    def _make_text(self, parent, height: int = 6, readonly: bool = False) -> tuple[tk.Text, ttk.Frame]:
        c = COLORS
        wrap = ttk.Frame(parent)
        txt = tk.Text(
            wrap, height=height, wrap="word", borderwidth=0, relief="flat",
            highlightthickness=1, highlightbackground=c["border"],
            highlightcolor=c["border_focus"],
            background=c["surface_alt"], foreground=c["text"],
            insertbackground=c["text"], font=self.f_body,
            padx=10, pady=8, spacing1=2, spacing3=2,
            selectbackground=c["accent_soft"], selectforeground=c["text"],
        )
        sb = ttk.Scrollbar(wrap, orient="vertical", command=txt.yview)
        txt.configure(yscrollcommand=sb.set)
        txt.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        if readonly:
            txt.configure(state="disabled", cursor="arrow")
        return txt, wrap

    # -- loading overlay (background model load) -----------------------------
    def _build_loading_overlay(self) -> None:
        self.overlay = ttk.Frame(self.root, style="Overlay.TFrame")
        self.overlay.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.overlay.lift()

        box = ttk.Frame(self.overlay, style="Overlay.TFrame")
        box.place(relx=0.5, rely=0.5, anchor="center")
        ttk.Label(box, text="PII Shield", style="OverlayTitle.TLabel").pack()
        ttk.Label(box, text="Modeller yükleniyor, lütfen bekleyin…",
                  style="Overlay.TLabel").pack(pady=(6, 0))
        self.load_bar = ttk.Progressbar(box, mode="indeterminate", length=240)
        self.load_bar.pack(pady=(14, 0))
        self.load_bar.start(14)
        ttk.Label(box, text="Bu birkaç saniye sürebilir.",
                  style="OverlayMuted.TLabel").pack(pady=(6, 0))

    def _start_loading(self) -> None:
        self._set_actions_enabled(False)
        t = threading.Thread(target=self._load_worker, args=(self._load_state,), daemon=True)
        t.start()
        self.root.after(120, self._poll_loading)

    @staticmethod
    def _load_worker(state: dict) -> None:
        try:
            state["anonymizer"] = Anonymizer(default_language="tr")
        except Exception as e:  # noqa: BLE001 — surface any failure to the UI
            state["error"] = e
        finally:
            state["done"] = True

    def _poll_loading(self) -> None:
        if self._load_state.get("done"):
            self._finish_loading()
        else:
            self.root.after(120, self._poll_loading)

    def _finish_loading(self) -> None:
        self.load_bar.stop()
        self.overlay.place_forget()
        err = self._load_state.get("error")
        if err is not None:
            self._set_status(self.anon_status, "Modeller yüklenemedi.", "error")
            self._set_status(self.deanon_status, f"Hata: {err}", "error")
            return  # keep action buttons disabled
        self.anonymizer = self._load_state.get("anonymizer")
        self._set_actions_enabled(True)
        self._set_status(self.anon_status, "Hazır.", "info")
        self._set_status(self.deanon_status, "Hazır.", "info")
        if self.anon_in.winfo_exists():
            self.anon_in.focus_set()

    # -- actions -------------------------------------------------------------
    def _on_anonymize(self) -> None:
        if self.anonymizer is None:
            return
        text = self.anon_in.get("1.0", "end-1c")
        if not text.strip():
            self._set_status(self.anon_status, "Önce hassas metni yapıştır.", "warning")
            return
        self.anon_btn.configure(state="disabled")
        try:
            try:
                result = self.anonymizer.anonymize(text, self.vault, language=self.language)
            except Exception as e:  # noqa: BLE001
                self._set_status(self.anon_status, f"Hata: {e}", "error")
                return
            self._set_text(self.anon_out, result.text)
            self._update_vault_count()
            if result.replaced == 0:
                self._set_status(self.anon_status, "PII bulunamadı.", "info")
            else:
                breakdown = ", ".join(f"{k}: {v}" for k, v in result.entities.items())
                self._set_status(
                    self.anon_status,
                    f"{result.replaced} PII öğesi değiştirildi · {breakdown}",
                    "success",
                )
        finally:
            self.anon_btn.configure(state="normal")

    def _on_deanonymize(self) -> None:
        if self.anonymizer is None:
            return
        text = self.deanon_in.get("1.0", "end-1c")
        if not text.strip():
            self._set_status(self.deanon_status, "Önce yapay zekâ yanıtını yapıştır.", "warning")
            return
        self.deanon_btn.configure(state="disabled")
        try:
            try:
                result = self.anonymizer.deanonymize(text, self.vault)
            except Exception as e:  # noqa: BLE001
                self._set_status(self.deanon_status, f"Hata: {e}", "error")
                self._render_unmatched(None)
                return
            self._set_text(self.deanon_out, result.text)
            if result.unmatched:
                self._render_unmatched(result.unmatched, result.replaced)
                self._set_status(
                    self.deanon_status,
                    f"{result.replaced} geri yüklendi · {len(result.unmatched)} eşleşmedi (aşağıya bak).",
                    "warning",
                )
            else:
                self._render_unmatched([], result.replaced)
                if result.replaced > 0:
                    self._set_status(self.deanon_status,
                                     f"{result.replaced} yer tutucu geri yüklendi.", "success")
                else:
                    self._set_status(self.deanon_status,
                                     "Geri yüklenecek yer tutucu yok.", "info")
        finally:
            self.deanon_btn.configure(state="normal")

    def _on_copy_prompt(self) -> None:
        template = PROMPT_TEMPLATE if self.language == "tr" else PROMPT_TEMPLATE_EN
        self._copy_to_clipboard(template)
        self._show_prompt_dialog(template)

    def _on_language_change(self, _event=None) -> None:
        self.language = DISPLAY_TO_LANG.get(self.lang_combo.get(), "tr")

    def _on_ctrl_enter(self, _event=None):
        focus = self.root.focus_get()
        if focus is self.anon_in:
            self._on_anonymize()
            return "break"
        if focus is self.deanon_in:
            self._on_deanonymize()
            return "break"
        return None

    def _on_close(self) -> None:
        try:
            self.vault.clear()
        except Exception:
            pass
        self.root.destroy()

    # -- helpers -------------------------------------------------------------
    def _set_actions_enabled(self, enabled: bool) -> None:
        state = "normal" if enabled else "disabled"
        self.anon_btn.configure(state=state)
        self.deanon_btn.configure(state=state)

    def _set_text(self, widget: tk.Text, content: str) -> None:
        prev = widget.cget("state")
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", content)
        widget.configure(state=prev)

    def _clear_text(self, widget: tk.Text) -> None:
        prev = widget.cget("state")
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.configure(state=prev)

    def _clear_pane1(self) -> None:
        self._clear_text(self.anon_in)
        self._clear_text(self.anon_out)
        self._set_status(self.anon_status, "", "info")

    def _clear_pane2(self) -> None:
        self._clear_text(self.deanon_in)
        self._clear_text(self.deanon_out)
        self._render_unmatched(None)
        self._set_status(self.deanon_status, "", "info")

    def _copy_text(self, widget: tk.Text, button: ttk.Button) -> None:
        content = widget.get("1.0", "end-1c")
        if not content.strip():
            self._flash_button(button, "Boş")
            return
        self._copy_to_clipboard(content)
        self._flash_button(button, "Kopyalandı")

    def _copy_to_clipboard(self, text: str) -> None:
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.root.update_idletasks()  # ensure the clipboard is flushed

    def _flash_button(self, button: ttk.Button, text: str) -> None:
        original = button.cget("text")
        button.configure(text=text)
        self.root.after(1200, lambda: button.configure(text=original))

    def _set_status(self, label: ttk.Label, text: str, kind: str) -> None:
        color = {
            "info": COLORS["muted"],
            "success": COLORS["success"],
            "warning": COLORS["warning"],
            "error": COLORS["error"],
        }.get(kind, COLORS["muted"])
        label.configure(text=text, foreground=color)

    def _update_vault_count(self) -> None:
        self.vault_count.set(f"Kasa: {len(self.vault)} öğe")

    def _render_unmatched(self, tokens: list[str] | None, restored_count: int = 0) -> None:
        """Render the pane-2 review panel.

        tokens=None  -> initial hint
        tokens=[]     -> nothing unmatched (success or muted depending on restored_count)
        tokens=[...]  -> warning + scrollable list
        """
        for w in self.review_inner.winfo_children():
            w.destroy()

        if tokens is None:
            ttk.Label(self.review_inner,
                      text="Yer tutucu eşleşmeleri burada görünecek.",
                      style="MutedCard.TLabel").pack(anchor="w")
            return

        if tokens:
            ttk.Label(
                self.review_inner,
                text="Bazı yer tutucular eşleşmedi (yapay zekâ değiştirmiş olabilir). El ile kontrol et:",
                style="ReviewWarn.TLabel", wraplength=520, justify="left",
            ).pack(anchor="w")
            list_wrap = ttk.Frame(self.review_inner, style="CardBorder.TFrame")
            list_wrap.pack(fill="x", pady=(6, 0))
            inner = ttk.Frame(list_wrap, style="Card.TFrame")
            inner.pack(fill="both", expand=True, padx=1, pady=1)
            txt = tk.Text(inner, height=4, wrap="word", borderwidth=0, relief="flat",
                          background=COLORS["surface_alt"], foreground=COLORS["text"],
                          font=self.f_mono, padx=10, pady=8, spacing1=2, spacing3=2,
                          highlightthickness=0, cursor="arrow")
            sb = ttk.Scrollbar(inner, orient="vertical", command=txt.yview)
            txt.configure(yscrollcommand=sb.set)
            txt.pack(side="left", fill="both", expand=True)
            sb.pack(side="right", fill="y")
            txt.insert("1.0", "\n".join(tokens))
            txt.configure(state="disabled")
            return

        # no unmatched tokens
        if restored_count > 0:
            ttk.Label(self.review_inner, text="✓ Tüm yer tutucular eşleşti.",
                      style="ReviewOk.TLabel").pack(anchor="w")
        else:
            ttk.Label(
                self.review_inner,
                text="Eşleşme bulunamadı. Önce 1. adımda anonimleştir, sonra yanıtı buraya yapıştır.",
                style="MutedCard.TLabel", wraplength=520, justify="left",
            ).pack(anchor="w")

    def _show_prompt_dialog(self, template: str) -> None:
        c = COLORS
        dlg = tk.Toplevel(self.root)
        dlg.title("Prompt şablonu")
        dlg.transient(self.root)
        dlg.resizable(False, False)
        dlg.configure(background=c["bg"])
        dlg.grab_set()

        ttk.Label(dlg, text="Yapay zekâya göndermeden önce bu yönergeyi metne ekle.",
                  style="Muted.TLabel").pack(anchor="w", padx=16, pady=(14, 6))

        border = ttk.Frame(dlg, style="CardBorder.TFrame")
        border.pack(fill="both", expand=True, padx=16)
        inner = ttk.Frame(border, style="Card.TFrame")
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        txt = tk.Text(inner, width=64, height=8, wrap="word", borderwidth=0, relief="flat",
                      background=c["surface_alt"], foreground=c["text"], font=self.f_body,
                      padx=10, pady=8, highlightthickness=0)
        sb = ttk.Scrollbar(inner, orient="vertical", command=txt.yview)
        txt.configure(yscrollcommand=sb.set)
        txt.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        txt.insert("1.0", template)
        txt.configure(state="disabled", cursor="arrow")

        note = tk.StringVar(value="✓ Panoya kopyalandı.")
        ttk.Label(dlg, textvariable=note, style="Muted.TLabel").pack(anchor="w", padx=16, pady=(8, 4))

        btns = ttk.Frame(dlg)
        btns.pack(fill="x", padx=16, pady=(0, 14))
        ttk.Button(btns, text="Tekrar kopyala", style="Accent.TButton",
                   command=lambda: (self._copy_to_clipboard(template),
                                    note.set("✓ Panoya kopyalandı."))).pack(side="left")
        ttk.Button(btns, text="Kapat", style="Secondary.TButton",
                   command=dlg.destroy).pack(side="left", padx=(8, 0))
        dlg.bind("<Escape>", lambda e: dlg.destroy())

        # center over parent
        self.root.update_idletasks()
        dlg.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - dlg.winfo_width()) // 2
        y = self.root.winfo_rooty() + 80
        dlg.geometry(f"+{max(0, x)}+{max(0, y)}")

    # -- responsive layout ---------------------------------------------------
    def _on_container_configure(self, event) -> None:
        self._apply_layout(event.width)

    def _apply_layout(self, width: int) -> None:
        orient = "h" if width >= STACK_THRESHOLD else "v"
        if orient == self._orientation:
            return
        self._orientation = orient

        self.pane1_border.grid_forget()
        self.pane2_border.grid_forget()
        for i in range(3):
            self.container.columnconfigure(i, weight=0)
            self.container.rowconfigure(i, weight=0)

        if orient == "h":
            self.container.columnconfigure(0, weight=1, uniform="panes")
            self.container.columnconfigure(1, weight=1, uniform="panes")
            self.container.rowconfigure(0, weight=1)
            self.pane1_border.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
            self.pane2_border.grid(row=0, column=1, sticky="nsew", padx=(7, 0))
        else:
            self.container.columnconfigure(0, weight=1)
            self.container.rowconfigure(0, weight=1, uniform="panes")
            self.container.rowconfigure(1, weight=1, uniform="panes")
            self.pane1_border.grid(row=0, column=0, sticky="nsew", pady=(0, 7))
            self.pane2_border.grid(row=1, column=0, sticky="nsew", pady=(7, 0))


def main() -> None:
    root = tk.Tk()
    PiiShieldApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
