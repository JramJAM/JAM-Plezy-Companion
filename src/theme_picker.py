"""Scrollable theme choices shared by the Windows and Linux desktop editors."""
import tkinter as tk
from tkinter import ttk

from appearance import desktop_style
from viewport import wheel_steps
from desktop import WINDOWS, bind_close, work_area


def rounded(canvas, x, y, right, bottom, radius, **options):
    return canvas.create_polygon(x + radius, y, right - radius, y, right, y,
                                 right, y + radius, right, bottom - radius, right, bottom,
                                 right - radius, bottom, x + radius, bottom, x, bottom,
                                 x, bottom - radius, x, y + radius, x, y, smooth=True, **options)


class ThemePicker:
    def __init__(self, editor):
        self.editor = editor
        self.app = app = editor.appearance
        self.window = window = app.make(tk.Toplevel, editor.root, bg=editor.colors.bg)
        window.withdraw()
        window.title(f"Color themes · {editor.root.title()}")
        window.transient(editor.root)
        bind_close(window, self.close)
        window.bind("<Escape>", lambda _: self.close())
        left, top, right, bottom = work_area(editor.root)
        scale = max(1, app.typeface().metrics("linespace") / 17)
        width = min(round(680 * scale), right - left - 32)
        height = min(round(620 * scale), bottom - top - 72)
        x = max(left, min(right - width, editor.root.winfo_rootx() + (editor.root.winfo_width() - width) // 2))
        y = max(top + 32, min(bottom - height, editor.root.winfo_rooty() + (editor.root.winfo_height() - height) // 2))
        window.geometry(f"{width}x{height}+{x}+{y}")
        editor.label(window, "Color themes", size=17, bold=True).pack(anchor="w", padx=22, pady=(16, 0))
        self.note = editor.label(window, "Choose a theme to apply it immediately.", color=editor.colors.muted)
        self.note.configure(justify="left")
        self.note.pack(anchor="w", padx=22, pady=(2, 10))
        footer = app.make(tk.Frame, window, bg=editor.colors.bg)
        footer.pack(side="bottom", fill="x", padx=22, pady=(10, 16))
        self.done = ttk.Button(footer, text="Done", command=self.close, style="Accent.TButton")
        self.done.pack(side="right")
        self.status = editor.label(footer, "", color=editor.colors.muted)
        self.status.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.status.bind("<Configure>", lambda e: self.status.configure(wraplength=max(100, e.width - 8)))

        self.canvas = canvas = app.make(tk.Canvas, window, bg=editor.colors.bg, highlightthickness=0)
        bar = ttk.Scrollbar(window, command=canvas.yview)
        canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y", padx=(0, 10))
        canvas.pack(fill="both", expand=True, padx=(18, 4))
        self.grid = app.make(tk.Frame, canvas, bg=editor.colors.bg)
        self.content = canvas.create_window(0, 0, anchor="nw", window=self.grid)
        self.grid.bind("<Configure>", self.update_view)
        canvas.bind("<Configure>", self.resize)

        def scroll(event):
            canvas.yview_scroll(wheel_steps(event), "units")

        window.bind("<MouseWheel>", scroll)
        if window.tk.call("tk", "windowingsystem") == "x11":
            window.bind("<Button-4>", scroll)
            window.bind("<Button-5>", scroll)

        self.cards = {}
        for key, theme in [(None, None), *app.themes.items()]:
            row = app.make(tk.Canvas, self.grid, height=1, width=1, bg=editor.colors.bg,
                           highlightthickness=0, cursor="hand2")
            row.pack(fill="x", pady=3, padx=3)
            # Use a real button as the focus and keyboard target for each row.
            card = tk.Button(row, text=theme.name if theme else "System Default", relief="flat", bd=0,
                             highlightthickness=0, padx=0, pady=0, takefocus=True, cursor="hand2",
                             font=app.typeface(11, bold=True), anchor="w",
                             command=lambda k=key: editor.select_theme(k))
            card.bind("<FocusIn>", lambda e: self.focus(e.widget))
            card.bind("<FocusOut>", lambda e: self.outline(e.widget))
            card.bind("<Return>", self.activate)
            row.bind("<ButtonRelease-1>", lambda e, b=card: self.choose(b))
            row.bind("<Enter>", lambda e, b=card: self.outline(b, True))
            row.bind("<Leave>", lambda e, b=card: self.outline(b))
            for direction in ("Left", "Right", "Up", "Down", "Home", "End"):
                card.bind("<" + direction + ">", self.navigate)
            self.cards[key] = card
        self.refresh()
        if not WINDOWS and editor.hotkeys:
            editor.hotkeys.attach(window)
        window.deiconify()
        window.update_idletasks()
        window.grab_set()
        self.cards[app.theme_id].focus_set()

    def close(self):
        if self.editor.theme_picker is self:
            self.editor.theme_picker = None
        self.window.destroy()
        self.editor.theme_button.focus_set()

    def activate(self, event):
        self.choose(event.widget)
        return "break"

    def choose(self, card):
        card.focus_set()
        card.invoke()
        self.reveal(card)

    def navigate(self, event):
        cards = list(self.cards.values())
        index = cards.index(event.widget)
        target = {"Left": index - 1, "Right": index + 1, "Up": index - 1,
                  "Down": index + 1, "Home": 0, "End": len(cards) - 1}[event.keysym]
        self.choose(cards[max(0, min(target, len(cards) - 1))])
        return "break"

    def focus(self, card):
        self.outline(card, True)
        self.reveal(card)

    def outline(self, card, highlight=False):
        colors = self.app.colors
        row = card.master
        selected = bool(row.find_withtag("selected"))
        focus = highlight or self.window.focus_get() == card
        ink = colors.focus if focus else colors.selected_border if selected else colors.detail
        row.itemconfigure("border", outline=ink, width=2 if focus or selected else 1)

    def update_view(self, event):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        current = self.window.focus_get()
        if current in self.cards.values():
            self.reveal(current)

    def reveal(self, card):
        top = self.canvas.canvasy(0)
        height = self.canvas.winfo_height()
        row = card.master
        y = row.winfo_y() - 3
        end = row.winfo_y() + row.winfo_height() + 3
        if y < top or end > top + height:
            self.canvas.yview_moveto((y if y < top else end - height) / max(1, self.canvas.bbox("all")[3]))

    def resize(self, event):
        self.canvas.itemconfigure(self.content, width=event.width)
        self.note.configure(wraplength=max(100, event.width - 8))
        self.layout(event.width)

    def layout(self, width):
        if width < 60:
            return
        app, colors = self.app, self.app.colors
        font, small = app.typeface(10), app.typeface(9)
        unit = font.metrics("linespace")
        chip = round(unit * 1.15)
        check = round(unit * 1.35)
        for key, card in self.cards.items():
            theme = app.themes.get(key)
            row = card.master
            row.delete("all")
            right = width - 10
            edge = right - check - 25
            compact = edge < 28 * unit
            swatches = theme.swatches if theme and not app.resources.high_contrast else ()
            strip = (chip + 3) * len(swatches)
            space = edge - 16 - (strip + 12 if not compact and swatches else 0)
            card.configure(bg=colors.panel, fg=colors.panel_text, activebackground=colors.select,
                           activeforeground=colors.selected, wraplength=space)
            card.place(x=14, y=9)
            mode = ("Dark" if theme.dark else "Light") if theme else "Automatic"
            x = card.winfo_reqwidth() + 25
            y = 10 + card.winfo_reqheight()
            if x + small.measure(mode) > space + 12:
                x = 14
                y += small.metrics("linespace")
            row.create_text(x, y - 2, text=mode, fill=colors.panel_muted, font=small, anchor="sw")
            description = theme.description if theme else f"Follow {desktop_style.SYSTEM_NAME} colors and appearance."
            item = row.create_text(14, y + 2, text=description, fill=colors.panel_muted,
                                   font=small, width=space, anchor="nw")
            height = row.bbox(item)[3] + 12
            if compact and swatches:
                height += 2 * unit + 5
            row.configure(height=height)
            border = rounded(row, 2, 2, right, height - 2, 10, fill=colors.panel, tags="border")
            row.tag_lower(border)
            left = 14 if compact else edge - strip
            top = height - 2 * unit - 9 if compact else height // 2 - unit
            for color in swatches:
                rounded(row, left, top, left + chip, top + 2 * unit, 5,
                        fill=color, outline=colors.strong, tags="swatch")
                left += chip + 3
            if key == app.theme_id and app.dark_override is None:
                cx, cy = right - check // 2 - 12, height // 2
                r = check / 2
                row.create_oval(cx - r, cy - r, cx + r, cy + r, fill=colors.select, outline="", tags="selected")
                row.create_line(cx-r*.5, cy, cx-r*.16, cy+r*.34, cx+r*.52, cy-r*.36,
                                fill=colors.selected, width=max(2, unit // 8))
            self.outline(card)

    def refresh(self):
        if self.app.system_resources.high_contrast:
            note = "Your choice takes effect when you turn off high contrast."
        elif self.app.dark_override is not None:
            note = "A manual light or dark mode is active."
        elif not self.app.themes:
            note = f"Custom themes are unavailable. System Default follows {desktop_style.SYSTEM_NAME}."
        else:
            note = ""
        self.status.configure(text=note)
        left, top, right, bottom = work_area(self.window if self.window.winfo_viewable() else self.editor.root)
        line = self.app.typeface().metrics("linespace")
        self.window.minsize(min(right - left - 32, max(320, line * 16)), min(bottom - top - 72, 200 + line * 8))
        self.layout(self.canvas.winfo_width())
