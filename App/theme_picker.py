"""Appearance settings for the main window."""
import tkinter as tk
from tkinter import ttk

from appearance import Colors
from theme_library import SYSTEM


class ThemePicker:
    def __init__(self, editor):
        self.editor = editor
        app = self.app = editor.appearance
        colors = editor.colors
        self.window = window = app.make(tk.Toplevel, editor.root, bg=colors.bg)
        window.withdraw()
        window.title("Appearance · JAM Plezy")
        window.transient(editor.root)
        window.geometry(f"{min(780, window.winfo_screenwidth() - 80)}x{min(690, window.winfo_screenheight() - 100)}")
        window.bind("<Escape>", lambda _: window.destroy())
        heading = app.make(tk.Frame, window, bg=colors.bg)
        heading.pack(fill="x", padx=18, pady=(12, 6))
        editor.label(heading, "Appearance", size=20, bold=True).pack(anchor="w")
        self.contrast_note = editor.label(heading, "Windows high contrast is active. Your chosen theme returns when it’s off.",
                                          color=colors.muted)
        self.canvas = canvas = app.make(tk.Canvas, window, bg=colors.bg, highlightthickness=0)
        bar = ttk.Scrollbar(window, command=canvas.yview)
        canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        canvas.pack(fill="both", expand=True)
        grid = app.make(tk.Frame, canvas, bg=colors.bg)
        content = canvas.create_window(0, 0, anchor="nw", window=grid)
        grid.columnconfigure((0, 1), weight=1, uniform="cards")
        grid.bind("<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(content, width=e.width))
        window.bind("<MouseWheel>", lambda e: canvas.yview_scroll(-int(e.delta / 120), "units"))
        self.cards = {}
        options = [(SYSTEM, "System Default", "Follow the Windows app mode and accent color.")]
        for key, palette in app.library.palettes.items():
            options.append((key, palette["name"], palette["description"]))
        for family, variants in app.library.families.items():
            if len(variants) == 2:
                name = app.library.palettes[variants["light"]]["name"]
                options.append(("family:" + family, name + " · Automatic", "Use this family’s matching Windows light or dark variant."))
        for index, (key, name, description) in enumerate(options):
            card = app.make(tk.Frame, grid, bg=colors.panel, highlightthickness=2)
            card.grid(row=index // 2, column=index % 2, sticky="nsew", padx=8, pady=6)
            preview = tk.Canvas(card, height=58, highlightthickness=0)
            preview.pack(fill="x", padx=10, pady=(10, 4))
            title = editor.label(card, name, bg=colors.panel, size=12, bold=True)
            title.pack(anchor="w", padx=10)
            desc = editor.label(card, description, bg=colors.panel, color=colors.muted)
            desc.configure(justify="left")
            desc.pack(fill="x", padx=10)
            card.bind("<Configure>", lambda e, d=desc: d.configure(wraplength=max(70, e.width - 26)))
            action = ttk.Button(card, command=lambda k=key: editor.choose_theme(k))
            action.pack(anchor="e", side="bottom", padx=10, pady=6)
            action.bind("<FocusIn>", lambda _, c=card: self.reveal(c))
            for widget in (card, title, desc, preview):
                widget.bind("<Button-1>", lambda _, b=action: b.invoke())
            self.cards[key] = card, preview, action
            preview.bind("<Configure>", lambda _, k=key: self.draw_preview(k))
        self.refresh()
        window.deiconify()
        self.cards[app.choice][2].focus_set()

    def reveal(self, card):
        top = self.canvas.canvasy(0)
        height = self.canvas.winfo_height()
        y = card.winfo_y()
        end = y + card.winfo_height()
        if y < top or end > top + height:
            self.canvas.yview_moveto((y if y < top else end - height) / max(1, card.master.winfo_height()))

    def draw_preview(self, key):
        _, canvas, _ = self.cards[key]
        palette = self.app.library.resolve(key, self.app.system.dark)
        colors = Colors(self.app.system, palette)
        canvas.configure(bg=colors.bg)
        canvas.delete("all")
        width = canvas.winfo_width()
        def block(x, y, right, bottom, color):
            canvas.create_rectangle(x, y, right, bottom, outline="", fill=color)
        # Miniature navigation, content panel, action and palette swatches.
        block(0, 0, width * .18, 58, colors.sidebar)
        for y in (10, 21, 32):
            block(6, y, width * .15, y + 3, colors.sidebar_focus if y == 10 else colors.sidebar_text)
        block(width * .22, 6, width * .66, 51, colors.panel)
        block(width * .25, 13, width * .52, 17, colors.text)
        block(width * .25, 22, width * .60, 25, colors.muted)
        block(width * .25, 32, width * .42, 44, colors.button)
        swatches = (palette["swatches"].values() if palette and not self.app.system.high_contrast
                    else (colors.button, colors.detail, colors.elevated, colors.text))
        for i, swatch in enumerate(swatches):
            x = width * .70 + (i % 3) * 20
            y = 9 + (i // 3) * 20
            canvas.create_oval(x, y, x + 15, y + 15, fill=swatch, outline=colors.strong)

    def refresh(self):
        if self.app.system.high_contrast:
            self.contrast_note.pack(anchor="w")
        else:
            self.contrast_note.pack_forget()
        for key, (card, _, button) in self.cards.items():
            selected = key == self.app.choice
            card.configure(highlightbackground=self.editor.colors.selected_border if selected else self.editor.colors.border)
            button.configure(text="✓ Selected" if selected else "Select",
                             style="Accent.TButton" if selected else "TButton")
            self.draw_preview(key)
