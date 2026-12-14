"""Subtitle placement and sizing controls for the editor and series inspector."""
import tkinter as tk
from tkinter import ttk

from workbench import split_page


class PositionSelector:
    """A single radio group with a miniature screen above each position label."""

    def __init__(self, editor, parent):
        self.editor = editor
        self.value = tk.StringVar(parent, "Bottom")
        self.frame = editor.appearance.make(tk.Frame, parent, bg=editor.colors.panel)
        self.frame.pack(fill="x", pady=(16, 22))
        self.buttons = []
        self.preview_key = None
        for index, name in enumerate(("Bottom", "Middle", "Top")):
            self.frame.columnconfigure(index, weight=1, uniform="position")
            button = ttk.Radiobutton(self.frame, text=name, compound="top", value=name, variable=self.value,
                                     command=self.refresh_selection)
            button.grid(row=0, column=index, sticky="ew", padx=(10 if index else 0, 0))
            button.bind("<Return>", lambda event: event.widget.invoke())
            for key, step in (("Left", -1), ("Right", 1), ("Up", -1), ("Down", 1)):
                button.bind(f"<{key}>", lambda _, i=index + step: self.move(i))
            self.buttons.append(button)
        self.frame.bind("<Configure>", self.redraw)
        editor.root.bind("<<AppearanceChanged>>", self.redraw, add="+")
        self.refresh_selection()

    def move(self, index):
        button = self.buttons[index % len(self.buttons)]
        if not button.instate(["disabled"]):
            button.focus_set()
            button.invoke()
        return "break"

    def get(self):
        return self.value.get()

    def set(self, position):
        self.value.set(position)
        self.refresh_selection()

    def configure(self, *, state):
        for button in self.buttons:
            button.state(["disabled" if state == "disabled" else "!disabled"])

    def refresh_selection(self):
        for button in self.buttons:
            name = str(button["value"])
            selected = self.get() == name
            button.configure(text=("✓  " if selected else "") + name,
                             style="Selected.Accent.TButton" if selected else "TButton")

    def redraw(self, event):
        colors = self.editor.colors
        width = min(240, max(100, self.frame.winfo_width() // 3 - 56))
        if self.preview_key == (colors, width):
            return
        self.preview_key = colors, width
        height = round(width * 9 / 16)
        for button, y in zip(self.buttons, (height * 4 // 5, height // 2, height // 5)):
            image = tk.PhotoImage(master=button, width=width, height=height)
            image.put(colors.sidebar, to=(0, 0, width, height))
            size = max(2, height // 32)
            for offset, inset in ((-2 * size, width // 4), (size, width // 5)):
                image.put(colors.sidebar_text, to=(inset, y + offset, width - inset, y + offset + size))
            button.configure(image=image)
            button.preview = image


def dialogue_scale(editor, parent, *, limits=False):
    app, colors = editor.appearance, editor.colors
    heading = app.make(tk.Frame, parent, bg=colors.panel)
    heading.pack(fill="x", pady=(16, 8))
    editor.label(heading, "Dialogue size", bg=colors.panel, size=11, bold=True).pack(side="left")
    readout = editor.label(heading, "100%", bg=colors.panel, size=12, bold=True)
    readout.pack(side="right")
    value = tk.IntVar(parent, 100)
    value.trace_add("write", lambda *_: readout.configure(text=f"{value.get()}%"))
    scale = app.make(tk.Scale, parent, variable=value, from_=50, to=250, resolution=5, orient="horizontal",
                     showvalue=False, bg=colors.panel, fg=colors.caption, highlightbackground=colors.panel,
                     length=260, width=12, sliderlength=26, relief="flat")
    scale.value = value
    scale.pack(fill="x")
    if limits:
        ends = app.make(tk.Frame, parent, bg=colors.panel)
        ends.pack(fill="x")
        for side, text in (("left", "50%"), ("right", "250%")):
            editor.label(ends, text, bg=colors.panel, color=colors.muted).pack(side=side)
    return scale


def build_subtitles(editor, page):
    left, right = split_page(page, editor, 2, 1)
    app, colors = editor.appearance, editor.colors
    editor.label(left, "Subtitles", size=15, bold=True, bg=colors.panel).pack(anchor="w")
    app.make(tk.Frame, left, bg=colors.detail, height=1).pack(fill="x", pady=16)
    editor.label(left, "Primary dialogue position", size=12, bold=True, bg=colors.panel).pack(anchor="w")
    editor.subtitle_position = PositionSelector(editor, left)
    app.make(tk.Frame, left, bg=colors.detail, height=1).pack(fill="x")
    editor.subtitle_size = dialogue_scale(editor, left, limits=True)
    actions = app.make(tk.Frame, left, bg=colors.panel)
    actions.pack(side="bottom", anchor="e", pady=(20, 0))
    editor.subtitle_reset = ttk.Button(actions, text="Use player settings", command=lambda: editor.save_subtitles(True))
    editor.subtitle_reset.pack(side="left", padx=(0, 10))
    editor.subtitle_save = ttk.Button(actions, text="Apply to this show", style="Accent.TButton",
                                      command=editor.save_subtitles)
    editor.subtitle_save.pack(side="left")

    editor.label(right, "Scope", size=15, bold=True, bg=colors.panel).pack(anchor="w")
    editor.global_override = tk.BooleanVar(page, value=editor.store.global_subtitles.get("enabled", False))
    override = editor.global_override_checkbox(right)
    override.configure(style="Panel.TCheckbutton")
    override.pack(anchor="w", pady=(16, 4))
    editor.subtitle_status = editor.label(right, "", color=colors.muted, bg=colors.panel)
    editor.subtitle_status.pack(fill="x")
    app.make(tk.Frame, right, bg=colors.detail, height=1).pack(fill="x", pady=16)
    editor.subtitle_hint = editor.label(right, "", bg=colors.panel)
    editor.subtitle_hint.pack(fill="x")
    for label in (editor.subtitle_status, editor.subtitle_hint):
        label.configure(width=1, justify="left", wraplength=220)
        label.bind("<Configure>", lambda e: e.widget.configure(wraplength=max(100, e.width - 6)))
    editor.subtitle_context = None
