"""Theme choices for the editor, rendered from the active appearance resources."""
import tkinter as tk
from tkinter import ttk

from appearance import Colors, desktop_style
from viewport import wheel_steps
from desktop import WINDOWS, bind_close, work_area


def preview(parent, width, colors, swatches):
    """Preview the navigation, preset library, editor, inspector and palette."""
    height = min(126, max(82, width // 2))
    image = tk.PhotoImage(master=parent, width=width, height=height)

    def block(left, top, right, bottom, color):
        image.put(color, to=(round(width * left), round(height * top),
                             round(width * right), round(height * bottom)))

    block(0, 0, 1, .80, colors.strong)
    block(.008, .015, .992, .125, colors.sidebar)
    for x in (.035, .17, .305, .44, .575):
        block(x, .055, x + .095, .08, colors.sidebar_text)
    block(.155, .095, .28, .125, colors.sidebar_focus)
    block(.008, .14, .992, .785, colors.panel)
    for x in (.235, .745):
        block(x, .14, x + .008, .785, colors.detail)
    for y in (.22, .33, .55):
        block(.05, y, .18, y + .025, colors.caption)
    block(.02, .395, .22, .5, colors.select)
    block(.05, .435, .18, .46, colors.selected)
    block(.26, .18, .73, .64, colors.input)
    for y, length in ((.23, .22), (.31, .33), (.39, .28), (.47, .18)):
        block(.29, y, .29 + length, y + .025, colors.input_text)
    block(.49, .675, .59, .76, colors.secondary_button)
    block(.61, .675, .73, .76, colors.button)
    for y in (.19, .34, .64):
        block(.78, y, .965, y + .10, colors.input_border)
        block(.79, y + .02, .955, y + .08, colors.input)
    block(.78, .50, .82, .58, colors.button)
    block(.845, .53, .955, .55, colors.caption)
    # Outline the strip so a swatch matching the selected button stays visible.
    top = round(height * .84)
    image.put(colors.text, to=(0, top, width, height))
    for index, color in enumerate(swatches):
        left = 1 + round(index * (width - 2) / len(swatches))
        right = 1 + round((index + 1) * (width - 2) / len(swatches))
        image.put(color, to=(left, top + 1, right, height - 1))
    return image


class ThemePicker:
    def __init__(self, editor):
        self.editor = editor
        self.app = app = editor.appearance
        self.window = window = app.make(tk.Toplevel, editor.root, bg=editor.colors.bg)
        window.withdraw()
        window.title(f"Themes · {editor.root.title()}")
        window.transient(editor.root)
        bind_close(window, self.close)
        window.bind("<Escape>", lambda _: self.close())
        left, top, right, bottom = work_area(editor.root)
        width, height = min(870, right - left - 32), min(700, bottom - top - 72)
        x, y = left + (right - left - width) // 2, top + (bottom - top - height - 32) // 2
        window.geometry(f"{width}x{height}+{x}+{y}")

        heading = app.make(tk.Frame, window, bg=editor.colors.bg)
        heading.pack(fill="x", padx=18, pady=(12, 0))
        ttk.Button(heading, text="Done", command=self.close, style="Accent.TButton").pack(side="right")
        editor.label(heading, "Themes", size=20, bold=True).pack(anchor="w")
        self.note = editor.label(window, "", color=editor.colors.muted)
        self.note.configure(justify="left", wraplength=460)
        self.note.pack(anchor="w", padx=18, pady=(0, 6))
        heading.bind("<Configure>", lambda e: self.note.configure(wraplength=max(100, e.width - 6)))
        app.make(tk.Frame, window, height=1, bg=editor.colors.detail).pack(fill="x", pady=(0, 5))

        self.canvas = canvas = app.make(tk.Canvas, window, bg=editor.colors.bg, highlightthickness=0)
        bar = ttk.Scrollbar(window, command=canvas.yview)
        canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        canvas.pack(fill="both", expand=True, padx=(10, 0), pady=(0, 8))
        self.grid = app.make(tk.Frame, canvas, bg=editor.colors.bg)
        self.content = canvas.create_window(0, 0, anchor="nw", window=self.grid)
        canvas.bind("<Configure>", self.resize)
        def scroll(event):
            canvas.yview_scroll(wheel_steps(event), "units")

        window.bind("<MouseWheel>", scroll)
        if window.tk.call("tk", "windowingsystem") == "x11":
            window.bind("<Button-4>", scroll)
            window.bind("<Button-5>", scroll)

        self.names = {None: "System Default"}
        self.names.update((key, theme.name) for key, theme in app.themes.items())
        self.cards = {}
        self.previews = {}
        self.preview_key = None
        self.columns = 0
        for key, name in self.names.items():
            card = ttk.Button(self.grid, text=name, compound="top", takefocus=True,
                              command=lambda k=key: editor.select_theme(k))
            card.bind("<FocusIn>", lambda e: self.reveal(e.widget))
            card.bind("<Return>", self.activate)
            for direction in ("Left", "Right", "Up", "Down", "Home", "End"):
                card.bind("<" + direction + ">", self.navigate)
            self.cards[key] = card
        # The last card moves on reflow even if the old scroll offset hides the whole grid.
        next(reversed(self.cards.values())).bind("<Configure>", self.update_view)
        self.refresh()
        if not WINDOWS and editor.hotkeys:
            editor.hotkeys.attach(window)
        window.deiconify()
        self.cards[app.theme_id].focus_set()

    def close(self):
        if self.editor.theme_picker is self:
            self.editor.theme_picker = None
        self.window.destroy()

    def activate(self, event):
        event.widget.invoke()
        return "break"

    def navigate(self, event):
        cards = list(self.cards.values())
        index = cards.index(event.widget)
        target = {"Left": index - 1, "Right": index + 1, "Up": index - self.columns,
                  "Down": index + self.columns, "Home": 0, "End": len(cards) - 1}[event.keysym]
        cards[max(0, min(target, len(cards) - 1))].focus_set()
        return "break"

    def update_view(self, event):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        current = self.window.focus_get()
        if current in self.cards.values():
            self.reveal(current)

    def reveal(self, card):
        top = self.canvas.canvasy(0)
        height = self.canvas.winfo_height()
        y = card.winfo_y() - 5
        end = card.winfo_y() + card.winfo_height() + 5
        if y < top or end > top + height:
            self.canvas.yview_moveto((y if y < top else end - height) / max(1, self.canvas.bbox("all")[3]))

    def resize(self, event):
        self.canvas.itemconfigure(self.content, width=event.width)
        self.layout(event.width)

    def layout(self, width):
        if width < 2:
            return
        columns = min(len(self.cards), max(1, width // self.card_width))
        if columns != self.columns:
            for column in range(self.columns):
                self.grid.columnconfigure(column, weight=0, uniform="")
            self.columns = columns
            for column in range(columns):
                self.grid.columnconfigure(column, weight=1, uniform="cards")
            for index, card in enumerate(self.cards.values()):
                card.grid(row=index // columns, column=index % columns, sticky="nsew", padx=7, pady=6)

        image_width = min(360, max(120, width // columns - 50))
        system = self.app.system_resources
        if self.preview_key == (image_width, system):
            return
        self.preview_key = image_width, system
        for key, card in self.cards.items():
            theme = self.app.themes.get(key)
            colors = Colors(system, theme)
            swatches = (theme.swatches if theme and not system.high_contrast else
                        (colors.sidebar, colors.alternate_row, colors.input, colors.text, colors.button))
            self.previews[key] = preview(card, image_width, colors, swatches)
            card.configure(image=self.previews[key])

    def refresh(self):
        if self.app.system_resources.high_contrast:
            note = "Your choice takes effect when you turn off high contrast."
        elif not self.app.themes:
            note = f"Custom themes are unavailable. System Default follows {desktop_style.SYSTEM_NAME}."
        else:
            note = f"Choose a theme to apply it now. System Default follows {desktop_style.SYSTEM_NAME}."
        self.note.configure(text=note)
        colors = self.app.colors
        ttk.Style(self.window).configure("Current.Theme.TButton", foreground=colors.panel_accent,
                                         background=colors.panel, bordercolor=colors.selected_border,
                                         lightcolor=colors.selected_border, darkcolor=colors.selected_border)
        font = self.app.typeface()
        self.card_width = max(232, max(font.measure("✓  " + name) for name in self.names.values()) + 54)
        line = font.metrics("linespace")
        left, top, right, bottom = work_area(self.window if self.window.winfo_viewable() else self.editor.root)
        self.window.minsize(min(right - left - 32, max(320, line * 15, self.card_width + 24)),
                            min(bottom - top - 72, 200 + line * 8))
        for key, card in self.cards.items():
            selected = key == self.app.theme_id
            card.configure(text=("✓  " if selected else "") + self.names[key],
                           style="Current.Theme.TButton" if selected else "TButton")
        self.layout(self.canvas.winfo_width())
