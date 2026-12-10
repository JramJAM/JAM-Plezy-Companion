"""Conf Edit, a live Plezy preset editor for Windows."""

from concurrent.futures import ThreadPoolExecutor
import copy
import os
from pathlib import Path
import re
import sys
import time
import tkinter as tk
from tkinter import messagebox, ttk

from appearance import Appearance, WindowsAppearanceNotifications
from theme_library import SYSTEM
from theme_picker import ThemePicker
import theme_dialogs as dialogs
from show_library import ShowLibrary, subtitle_description
from screenshots import Screenshots
from live import LivePlayer
from shows import ShowDetector
from presets import (
    FAVORITE_COUNT, MAX_SWITCHER_OPACITY, MIN_SWITCHER_OPACITY, Store,
    new_preset, option_lines, preset_reference, preset_row, text_key, update_options,
)
from windows import (
    MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MODIFIER_KEYS, RESERVED_HOTKEYS, VK_F1,
    KeyboardShortcut, PresetHotkeys, close_handle, get_key_state, launch, plezy_pids, request_close, single_instance,
)



DEBAND_FIELDS = {
    "deband-iterations": ("Iterations", 0, 16),
    "deband-threshold": ("Threshold", 0, 4096),
    "deband-range": ("Range", 1, 64),
    "deband-grain": ("Grain", 0, 4096),
}
DEBAND_HINT = "Blank fields use MPV defaults."
WHOLE_NUMBER = r"[+-]?[0-9]+"
DECIMAL_NUMBER = r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
COMPARISON_HOTKEY = FAVORITE_COUNT + 1
LAUNCH_OPTIONS = {
    "auto_launch": "Launch Plezy when JAM Plezy opens",
    "open_switcher": "Open floating switcher when Plezy opens",
    "minimize_editor": "Minimize JAM Plezy when Plezy opens",
    "start_tailshots": "Start TailShots watching when Plezy opens",
}


class ComparisonKeyRecorder:
    @property
    def colors(self):
        return self.switcher.colors

    def __init__(self, switcher, current):
        self.switcher = switcher
        self.appearance = switcher.appearance
        self.candidate = None
        self.modifier = None
        self.listening = True
        self.window = window = self.appearance.make(tk.Toplevel, switcher.window, bg=self.colors.bg)
        window.withdraw()
        window.title("A/B global key")
        window.transient(switcher.window)
        window.resizable(False, False)
        window.protocol("WM_DELETE_WINDOW", lambda: switcher.finish_key_recorder(False))
        area = self.appearance.make(tk.Frame, window, bg=self.colors.bg)
        area.pack(fill="both", padx=14, pady=12)
        label = switcher.editor.label
        label(area, "Press a key or shortcut", size=12, bold=True).pack(fill="x")
        self.field = self.appearance.make(tk.Label, area, text="Listening…", font=self.appearance.typeface(), bg=self.colors.input, fg=self.colors.accent, width=34,
                              padx=8, pady=8, takefocus=True, highlightbackground=self.colors.border, highlightthickness=1)
        self.field.pack(fill="x", pady=(7, 2))
        self.field.bind("<KeyPress>", self.press)
        self.field.bind("<KeyRelease>", self.release)
        self.field.bind("<Button-1>", self.restart)
        self.hint = label(area, "", color=self.colors.muted, size=9)
        self.hint.configure(wraplength=270, justify="left")
        self.hint.pack(fill="x", pady=(0, 10))
        self.hint.configure(text=f"Current key  ·  {current.label if current else 'Off'}")

        actions = self.appearance.make(tk.Frame, area, bg=self.colors.bg)
        actions.pack(fill="x")
        off = ttk.Button(actions, text="Turn off", command=lambda: switcher.finish_key_recorder(True))
        off.pack(side="left")
        if current is None:
            off.state(["disabled"])
        self.save = ttk.Button(actions, text="Save key", style="Accent.TButton", state="disabled",
                               command=lambda: switcher.finish_key_recorder(True, self.candidate))
        self.save.pack(side="right")
        ttk.Button(actions, text="Cancel", command=lambda: switcher.finish_key_recorder(False)).pack(
            side="right", padx=(0, 6))
        self.save.bind("<Return>", lambda _: self.save.invoke())

    def open(self):
        self.window.deiconify()
        self.window.wait_visibility()
        self.window.grab_set()
        self.field.focus_force()

    def restart(self, _event):
        self.candidate = self.modifier = None
        self.listening = True
        self.field.configure(text="Listening…")
        self.appearance.configure(self.hint, text="Press the key you want to use.", fg=self.colors.muted)
        self.save.state(["disabled"])
        self.field.focus_set()

    def press(self, event):
        if not self.listening:
            return None
        key = event.keycode
        if not 0 < key < 0xFF or key in (0xE5, 0xE7):  # IME processing and Unicode injection
            return "break"
        # Tk reports Shift, Ctrl and Alt as they were when the event was generated.
        modifiers = (MOD_SHIFT if event.state & 0x1 else 0) | (MOD_CONTROL if event.state & 0x4 else 0)
        if event.state & 0x20000:
            modifiers |= MOD_ALT
        if get_key_state(0x5B) < 0 or get_key_state(0x5C) < 0:
            modifiers |= MOD_WIN
        if modifier := MODIFIER_KEYS.get(key):
            self.modifier = KeyboardShortcut(key, modifier) if not modifiers & ~modifier else None
        else:
            self.modifier = None
            self.capture(KeyboardShortcut(key, modifiers))
        return "break"

    def release(self, event):
        if self.listening and self.modifier and self.modifier.key == event.keycode:
            self.capture(self.modifier)
            self.modifier = None
            return "break"
        return None

    def capture(self, key):
        if key.key in RESERVED_HOTKEYS:
            self.appearance.configure(self.hint, text=f"Windows reserves {key.label}. Press a different key.", fg=self.colors.warn)
            return
        self.candidate = key
        self.listening = False
        self.field.configure(text=key.label)
        self.appearance.configure(self.hint, text="Click the key to record again.", fg=self.colors.muted)
        self.save.state(["!disabled"])


class FloatingSwitcher:
    @property
    def colors(self):
        return self.editor.colors

    def __init__(self, editor):
        self.editor = editor
        self.appearance = editor.appearance
        self.key_recorder = None
        self.opacity_job = None
        self.window = window = self.appearance.make(tk.Toplevel, editor.root, bg=self.colors.bg)
        window.withdraw()
        window.title("Conf Edit Switcher")
        window.attributes("-topmost", True, "-toolwindow", True)
        window.resizable(False, False)
        window.protocol("WM_DELETE_WINDOW", self.hide)
        width = round(window.winfo_fpixels("3.3i"))
        inner_width = width - 24
        self.full = container = self.appearance.make(tk.Frame, window, bg=self.colors.bg)
        container.grid(row=0, column=0, padx=12, pady=10)
        container.columnconfigure(0, minsize=inner_width, weight=1)

        header = self.appearance.make(tk.Frame, container, bg=self.colors.bg)
        header.grid(sticky="ew")
        heading = self.appearance.make(tk.Frame, header, bg=self.colors.bg)
        heading.pack(side="left", anchor="n")
        editor.label(heading, "Preset switcher", size=12, bold=True).pack(anchor="w")
        ttk.Button(heading, text="Compact mode", command=lambda: self.set_compact(True)).pack(anchor="w", pady=(4, 0))
        actions = self.appearance.make(tk.Frame, header, bg=self.colors.bg)
        actions.pack(side="right")
        ttk.Button(actions, text="Open editor", command=editor.show_editor).pack(fill="x")
        self.launch_button = ttk.Button(actions, text="Launch Plezy", command=lambda: editor.open_plezy(window))
        self.launch_button.pack(fill="x", pady=(5, 0))
        self.selection = editor.label(container, "", color=self.colors.accent, size=11, bold=True)
        self.selection.configure(wraplength=inner_width, justify="left")
        self.selection.grid(sticky="ew", pady=(9, 0))
        self.subtitle_source = tk.StringVar(window)
        subtitle_label = editor.label(container, "", size=9)
        subtitle_label.configure(textvariable=self.subtitle_source, wraplength=inner_width, justify="left")
        subtitle_label.grid(sticky="ew")
        self.status = editor.label(container, "", color=self.colors.muted, size=9)
        self.status.configure(wraplength=inner_width, justify="left")
        self.status.grid(sticky="ew", pady=(1, 9))

        self.build_comparison(container, inner_width)

        self.favorites = self.appearance.make(tk.Frame, container, bg=self.colors.bg)
        self.favorites.grid(sticky="ew")
        self.favorites.columnconfigure(0, weight=1)
        self.empty = editor.label(self.favorites, "Select a preset in the editor and click Add favorite.",
                                  color=self.colors.muted, size=9)
        self.empty.configure(wraplength=inner_width, justify="left")
        self.buttons = {}
        self.visible_slots = None

        self.shortcut_note = editor.label(container, "", color=self.colors.warn, size=9)
        self.shortcut_note.configure(wraplength=inner_width, justify="left")
        self.shortcut_note.grid(sticky="ew", pady=(2, 0))

        editor.preset_override_checkbox(container, "Preset Global Override").grid(sticky="w", pady=(6, 0))
        editor.global_override_checkbox(container, "Subtitle Global Override").grid(sticky="w")
        footer = self.appearance.make(tk.Frame, container, bg=self.colors.bg)
        footer.grid(sticky="ew", pady=(9, 0))
        self.shortcut_var = tk.BooleanVar(window)
        ttk.Checkbutton(footer, text="Global shortcuts", variable=self.shortcut_var,
                        command=lambda: editor.set_shortcuts(self.shortcut_var.get()),
                        style="App.TCheckbutton").pack(side="left")
        editor.label(footer, "Opacity", color=self.colors.muted, size=9).pack(side="left", padx=(8, 3), anchor="e")
        self.opacity_percent = editor.label(footer, "", color=self.colors.muted, size=9)
        self.opacity_percent.configure(width=5, anchor="e")
        self.opacity_percent.pack(side="right")
        self.opacity = tk.IntVar(window, value=editor.store.switcher_opacity)
        self.opacity_slider = self.appearance.make(tk.Scale, footer, from_=MIN_SWITCHER_OPACITY, to=MAX_SWITCHER_OPACITY,
                                       orient="horizontal", variable=self.opacity, showvalue=False,
                                       length=80, width=7, sliderlength=12, borderwidth=0,
                                       bg=self.colors.accent, activebackground=self.colors.select, troughcolor=self.colors.border,
                                       highlightthickness=0, sliderrelief="flat")
        self.opacity_slider.pack(side="right", fill="x", expand=True)
        self.apply_opacity()
        self.opacity.trace_add("write", self.opacity_changed)
        self.shortcut_note.grid_remove()
        self.compact = self.appearance.make(tk.Frame, window, bg=self.colors.bg)
        self.compact.grid(row=0, column=0, padx=7, pady=5)
        self.compact.columnconfigure(0, weight=1)
        self.compact_name = editor.label(self.compact, "", color=self.colors.accent, bold=True)
        self.compact_name.configure(wraplength=round(inner_width * .62), justify="left")
        self.compact_name.grid(row=0, column=0, sticky="w")
        self.expand = ttk.Button(self.compact, text="Full switcher", command=lambda: self.set_compact(False))
        self.expand.grid(row=0, column=1, sticky="e", padx=(4, 0))
        subtitle_label = editor.label(self.compact, "", size=9)
        subtitle_label.configure(textvariable=self.subtitle_source, wraplength=inner_width, justify="left")
        subtitle_label.grid(row=1, columnspan=2, sticky="w")
        self.compact_status = editor.label(self.compact, "", color=self.colors.muted, size=9)
        self.compact_status.configure(wraplength=inner_width, justify="left")
        self.compact_status.grid(row=2, columnspan=2, sticky="w")
        self.compact_favorites = self.appearance.make(tk.Frame, self.compact, bg=self.colors.bg)
        self.compact_favorites.grid(row=3, columnspan=2, sticky="ew")
        for column in (0, 1):
            self.compact_favorites.columnconfigure(column, weight=1, uniform="favorite")
        self.compact_buttons = {}
        self.compact_compare = ttk.Button(self.compact, command=editor.toggle_comparison)
        self.compact_compare.grid(row=4, columnspan=2, sticky="ew", pady=(2, 0))
        editor.preset_override_checkbox(self.compact, "Preset Global Override").grid(row=5, columnspan=2, sticky="w", pady=(2, 0))
        editor.global_override_checkbox(self.compact, "Subtitle Global Override").grid(row=6, columnspan=2, sticky="w")
        self.show_layout(editor.store.compact_mode)

    def show_layout(self, compact):
        visible, hidden = (self.compact, self.full) if compact else (self.full, self.compact)
        hidden.grid_remove()
        visible.grid()

    def set_compact(self, compact):
        try:
            self.editor.store.configure_switcher(compact_mode=compact)
        except OSError as error:
            dialogs.showerror("Could not save switcher mode", str(error), parent=self.window)
            return
        self.show_layout(compact)

    def apply_opacity(self):
        opacity = self.opacity.get()
        res = self.appearance.resources
        available = res.transparent and not res.high_contrast
        self.opacity_slider.configure(state="normal" if available else "disabled")
        if not available:
            opacity = 100
        self.window.attributes("-alpha", opacity / 100)
        self.opacity_percent.configure(text=f"{opacity}%")

    def opacity_changed(self, *_):
        self.apply_opacity()
        if self.opacity_job is not None:
            self.window.after_cancel(self.opacity_job)
        self.opacity_job = self.window.after(250, self.save_opacity)

    def save_opacity(self):
        self.opacity_job = None
        opacity = self.opacity.get()
        if opacity != self.editor.store.switcher_opacity:
            try:
                self.editor.store.configure_switcher(opacity=opacity)
            except OSError as error:
                dialogs.showerror("Could not save switcher opacity", str(error), parent=self.window)

    def flush_opacity(self):
        if self.opacity_job is not None:
            self.window.after_cancel(self.opacity_job)
        self.save_opacity()

    def hide(self):
        self.flush_opacity()
        self.window.withdraw()

    def build_comparison(self, container, width):
        editor = self.editor
        panel = self.appearance.make(tk.Frame, container, bg=self.colors.panel, highlightbackground=self.colors.border, highlightthickness=1)
        panel.grid(sticky="ew", pady=(0, 8))
        body = self.appearance.make(tk.Frame, panel, bg=self.colors.panel)
        body.pack(fill="x", padx=9, pady=8)
        body.columnconfigure(1, weight=1)
        editor.label(body, "A/B Toggle", bg=self.colors.panel, bold=True).grid(row=0, columnspan=2, sticky="w", pady=(0, 5))

        self.preset_names = None
        self.comparison_inputs = {}
        for row, side in enumerate(("A", "B"), 1):
            editor.label(body, side, bg=self.colors.panel, color=self.colors.muted, bold=True).grid(row=row, column=0, padx=(0, 8))
            picker = ttk.Combobox(body, width=16, state="readonly", style="Switcher.TCombobox", font=self.appearance.typeface())
            picker.grid(row=row, column=1, sticky="ew", pady=2)
            picker.bind("<<ComboboxSelected>>",
                        lambda _, side=side, picker=picker: editor.set_comparison_preset(side, picker.current() - 1))
            self.comparison_inputs[side] = picker

        actions = self.appearance.make(tk.Frame, body, bg=self.colors.panel)
        actions.grid(row=3, columnspan=2, sticky="ew", pady=(6, 0))
        self.compare_button = ttk.Button(actions, style="Accent.TButton", command=editor.toggle_comparison, width=12)
        self.compare_button.pack(side="left")
        self.key_button = ttk.Button(actions, text="Global key…", command=self.open_key_recorder)
        self.key_button.pack(side="right")
        self.key_label = editor.label(body, "", bg=self.colors.panel, color=self.colors.muted, size=9)
        self.key_label.configure(wraplength=width - 20, justify="left")
        self.comparison_note = editor.label(body, "", bg=self.colors.panel, color=self.colors.muted, size=9)
        self.comparison_note.configure(wraplength=width - 20, justify="left")

    def update_comparison(self, names, choices, target, key, unavailable):
        if names != self.preset_names:
            self.preset_names = names
            values = ["Choose a preset"]
            used = set(values)
            for name in names:
                label, suffix = name, 2
                while label in used:
                    label = f"{name} ({suffix})"
                    suffix += 1
                values.append(label)
                used.add(label)
            for picker in self.comparison_inputs.values():
                picker.configure(values=values)
        for side, picker in self.comparison_inputs.items():
            index = choices.get(side, -1) + 1
            if picker.current() != index:
                picker.current(index)
        if key:
            self.key_label.configure(text="Global key  ·  " + key.label)
            self.key_label.grid(row=4, columnspan=2, sticky="ew", pady=(4, 0))
        else:
            self.key_label.grid_remove()
        self.compare_button.configure(text=f"Switch to {target}" if target else "Switch A/B",
                                      state="normal" if target else "disabled")
        self.compact_compare.configure(text=f"Switch to {target}" if target else "Switch A/B",
                                       state="normal" if target else "disabled")
        note = f"{key.label} is unavailable. Choose another key." if key and unavailable else ""
        if not target:
            note = "Choose two different presets."
        if note:
            self.appearance.configure(self.comparison_note, text=note, fg=self.colors.warn if unavailable else self.colors.muted)
            self.comparison_note.grid(row=5, columnspan=2, sticky="ew", pady=(4, 0))
        else:
            self.comparison_note.grid_remove()

    def open_key_recorder(self):
        self.key_recorder = ComparisonKeyRecorder(self, self.editor.comparison_shortcut)
        self.editor.sync_shortcuts()
        self.key_recorder.open()

    def finish_key_recorder(self, save, key=None):
        recorder, self.key_recorder = self.key_recorder, None
        recorder.window.destroy()
        if save:
            self.editor.set_comparison_key(key)
        else:
            self.editor.sync_shortcuts()
            self.editor.update_status()

    def update(self, slots, active, name, status, warning, shortcuts, unavailable):
        self.selection.configure(text=name)
        self.appearance.configure(self.status, text=status, fg=self.colors.warn if warning else self.colors.muted)
        self.compact_name.configure(text=name)
        self.appearance.configure(self.compact_status, text=status, fg=self.colors.warn if warning else self.colors.muted)
        self.shortcut_var.set(shortcuts)
        if unavailable:
            keys = ", ".join(f"F{slot}" for slot in sorted(unavailable))
            self.shortcut_note.configure(text="Ctrl+Shift unavailable for " + keys)
            self.shortcut_note.grid(sticky="ew", pady=(2, 0))
        else:
            self.shortcut_note.grid_remove()
        if slots != self.visible_slots:
            for button, hint in self.buttons.values():
                button.destroy()
                hint.destroy()
            self.buttons.clear()
            for button in self.compact_buttons.values():
                button.destroy()
            self.compact_buttons.clear()
            self.visible_slots = slots
            if slots:
                self.empty.grid_remove()
            else:
                self.empty.grid(sticky="ew")
            for index, (slot, label) in enumerate(slots.items()):
                compact_button = ttk.Button(self.compact_favorites, text=label, width=14,
                                            command=lambda slot=slot: self.editor.use_favorite(slot))
                compact_button.grid(row=index // 2, column=index % 2, sticky="ew", padx=1, pady=1)
                self.compact_buttons[slot] = compact_button
                button = ttk.Button(self.favorites, text=label, width=20,
                                    command=lambda slot=slot: self.editor.use_favorite(slot))
                button.grid(row=slot, column=0, sticky="ew", pady=2)
                hint = self.editor.label(self.favorites, "", color=self.colors.muted, size=9)
                self.buttons[slot] = button, hint
        for slot, (button, hint) in self.buttons.items():
            button.configure(style="Accent.TButton" if slot == active else "TButton")
            self.compact_buttons[slot].configure(style="Accent.TButton" if slot == active else "TButton")
            if shortcuts and slot not in unavailable:
                hint.configure(text=f"Ctrl+Shift+F{slot}")
                hint.grid(row=slot, column=1, padx=(7, 0))
            else:
                hint.grid_remove()


class Editor:
    def __init__(self, root, store, executable):
        self.root, self.store, self.executable = root, store, executable
        self.find_plezy = store.is_running
        self.player = LivePlayer(store.preferences)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.live_task = None
        self.live_status = ("off", ())
        self.live_query = None
        self.playing_locator = self.playing_show = self.pending_show_choice = None
        self.preset_context = None
        self.pids = self.find_plezy()
        self.shortcut_video_active = False
        self.observed_pids = set()
        self.restart_deadline = None
        self.error = ""
        self.document = store.current
        self.switcher = None
        self.hotkeys = None
        self.unavailable_shortcuts = set()
        self.tick_job = None
        self.shortcut_job = None
        self.row = None
        self.original_name = ""
        self.original_text = ""
        self.appearance = Appearance(root, store.local.get("appearance_theme", SYSTEM))
        root.appearance = self.appearance
        self.theme_picker = None
        self.appearance_job = None
        self.build()
        self.appearance_notifications = WindowsAppearanceNotifications(root, self.apply_appearance)
        self.show(self.active_index())
        self.tick_job = self.root.after_idle(self.startup)
        self.appearance_job = root.after(750, self.refresh_appearance)

    @property
    def colors(self):
        return self.appearance.colors

    def refresh_appearance(self):
        try:
            self.apply_appearance()
        finally:
            self.appearance_job = self.root.after(750, self.refresh_appearance)

    def apply_appearance(self):
        old_system = self.appearance.system
        if self.appearance.refresh():
            self.appearance.configure_styles()
            self.appearance.refresh_windows(self.root)
            self.update_mode_button()
            self.style_preset_rows(self.active_index())
            self.show_library.update_row_colors()
            if self.switcher:
                self.switcher.apply_opacity()
        elif self.appearance.system == old_system:
            return False
        if self.theme_picker and self.theme_picker.window.winfo_exists():
            self.theme_picker.refresh()
        return True

    def open_themes(self):
        if self.theme_picker and self.theme_picker.window.winfo_exists():
            self.theme_picker.window.lift()
        else:
            self.theme_picker = ThemePicker(self)

    def choose_theme(self, choice):
        app = self.appearance
        try:
            if choice != self.store.local.get("appearance_theme", SYSTEM):
                self.store.set_theme(choice)
        except OSError as error:
            dialogs.showerror("Could not save appearance", str(error), parent=self.root)
            return
        app.choice = choice
        app.dark_override = None
        changed = self.apply_appearance()
        if not changed and self.theme_picker and self.theme_picker.window.winfo_exists():
            self.theme_picker.refresh()

    def update_mode_button(self):
        resources = self.appearance.resources
        self.mode_button.configure(text="☾" if resources.dark else "☀")
        palette = self.appearance.palette
        fixed = palette and len(self.appearance.library.families[palette["familyId"]]) == 1
        self.mode_button.state(["disabled" if resources.high_contrast or fixed else "!disabled"])

    def toggle_mode(self):
        app = self.appearance
        if app.palette:
            other = "light" if app.resources.dark else "dark"
            variant = app.library.families[app.palette["familyId"]].get(other)
            if variant:
                self.choose_theme(variant)
            return
        self.appearance.dark_override = not self.appearance.resources.dark
        self.apply_appearance()

    def build(self):
        root = self.root
        root.title("JAM Plezy")
        root.geometry("1200x690")
        root.minsize(1020, 600)
        self.appearance.configure(root, bg=self.colors.bg)
        self.appearance.configure_styles()
        sidebar = self.appearance.make(tk.Frame, root, bg=self.colors.sidebar)
        sidebar.pack(side="left", fill="y")
        content = self.appearance.make(tk.Frame, root, bg=self.colors.bg)
        content.pack(side="left", fill="both", expand=True)
        menu = self.appearance.make(tk.Frame, content, bg=self.colors.bg)
        module = self.appearance.make(tk.Frame, content, bg=self.colors.bg)
        subtitle_page = self.appearance.make(tk.Frame, content, bg=self.colors.bg)
        screenshot_page = self.appearance.make(tk.Frame, content, bg=self.colors.bg)
        library_page = self.appearance.make(tk.Frame, content, bg=self.colors.bg)
        self.show_library = ShowLibrary(library_page, self)
        self.screenshots = Screenshots(screenshot_page, self)
        self.pages = {"Select Module": menu, "Conf Edit": module, "Subtitles": subtitle_page, "TailShots": screenshot_page,
                      "Per-Show Settings": library_page}
        self.build_subtitles(subtitle_page)
        self.navigation = {}
        for name in ("Select Module", "Conf Edit", "Subtitles", "TailShots"):
            button = ttk.Button(sidebar, text=name, command=lambda name=name: self.open_page(name))
            button.pack(fill="x", padx=10, pady=3)
            self.navigation[name] = button
        self.build_footer(content)
        self.mode_button = ttk.Button(content, style="Mode.TButton", width=2, command=self.toggle_mode)
        self.mode_button.place(relx=1, x=-12, y=12, anchor="ne")
        self.theme_button = ttk.Button(content, text="Themes", command=self.open_themes)
        self.theme_button.place(in_=self.mode_button, relx=0, rely=.5, x=-6, anchor="e")
        self.update_mode_button()
        launch_panel = self.appearance.make(tk.Frame, sidebar, bg=self.colors.sidebar)
        launch_panel.pack(side="bottom", fill="x", padx=10, pady=12)
        ttk.Button(launch_panel, text="Floating switcher", command=self.open_switcher).pack(fill="x", pady=(0, 4))
        self.launch_button = ttk.Button(launch_panel, text="Launch Plezy", command=self.open_plezy)
        self.launch_button.pack(fill="x", pady=(0, 6))
        self.launch_vars = {}
        for option, label in LAUNCH_OPTIONS.items():
            value = self.launch_vars[option] = tk.BooleanVar(root, value=self.store.launch_options.get(option, False))
            ttk.Checkbutton(launch_panel, text=label.replace(" when ", "\nwhen "), variable=value, style="Sidebar.TCheckbutton",
                            command=lambda option=option: self.save_launch_option(option)).pack(anchor="w", pady=1)

        self.label(menu, "Select Module", size=24, bold=True).pack(anchor="w", padx=25, pady=(19, 17))
        modules = (("Conf Edit", "Edit MPV presets and switch them during playback."),
                   ("Subtitles", "Set dialogue position and size for each show."),
                   ("TailShots", "Send new Plezy screenshots to a Tailscale device."))
        for index, (name, description) in enumerate(modules):
            background = self.colors.module_alternate if index % 2 else self.colors.module_row
            card = self.appearance.make(tk.Frame, menu, bg=background, highlightbackground=self.colors.border, highlightthickness=1)
            card.pack(fill="x", padx=25, pady=(0, 8))
            ttk.Button(card, text=f"Open {name}", command=lambda name=name: self.open_page(name)).pack(
                side="right", padx=16, pady=16)
            self.label(card, name, bg=background, size=14, bold=True).pack(anchor="w", padx=16, pady=(14, 2))
            self.label(card, description, bg=background, color=self.colors.muted).pack(anchor="w", padx=16, pady=(0, 14))
        self.open_page("Select Module")

        header = self.appearance.make(tk.Frame, module, bg=self.colors.bg)
        header.pack(fill="x", padx=25, pady=(19, 17))
        self.label(header, "Conf Edit", size=24, bold=True).pack(anchor="w")
        self.preset_override = tk.BooleanVar(root, value=self.store.preset_override)
        options = self.appearance.make(tk.Frame, header, bg=self.colors.bg)
        options.pack(fill="x")
        self.preset_override_checkbox(options).pack(side="left")
        self.label(options, "Default Preset", color=self.colors.muted).pack(side="left", padx=(18, 5))
        self.default_picker = ttk.Combobox(options, state="readonly", style="Switcher.TCombobox", width=25)
        self.default_picker.pack(side="left")
        self.default_picker.bind("<<ComboboxSelected>>", self.change_default_preset)
        self.active_label = self.label(header, "", color=self.colors.accent, size=11)
        self.active_label.pack(fill="x", pady=(3, 0))

        body = self.appearance.make(tk.Frame, module, bg=self.colors.bg)
        body.pack(fill="both", expand=True, padx=25)
        body.columnconfigure(0, minsize=254)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)
        library = self.appearance.make(tk.Frame, body, bg=self.colors.panel, highlightbackground=self.colors.border, highlightthickness=1)
        library.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        library.pack_propagate(False)
        self.label(library, "Presets", bg=self.colors.panel, size=12, bold=True).pack(anchor="w", padx=15, pady=(14, 9))
        list_frame = self.appearance.make(tk.Frame, library, bg=self.colors.panel)
        self.listbox = self.appearance.make(tk.Listbox, list_frame, bg=self.colors.panel, fg=self.colors.text, font=self.appearance.typeface(11), activestyle="none",
                                  selectbackground=self.colors.select, selectforeground=self.colors.selected, relief="flat",
                                  highlightthickness=0, exportselection=False)
        list_scroll = ttk.Scrollbar(list_frame, command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=list_scroll.set)
        list_scroll.pack(side="right", fill="y")
        self.listbox.pack(fill="both", expand=True)
        self.listbox.bind("<<ListboxSelect>>", self.on_select)
        self.listbox.bind("<Double-Button-1>", self.double_click)
        self.listbox.bind("<Return>", self.use_selected)
        list_actions = self.appearance.make(tk.Frame, library, bg=self.colors.panel)
        ttk.Button(list_actions, text="New preset", command=self.add).pack(side="left")
        ttk.Button(list_actions, text="Duplicate", command=self.duplicate).pack(side="left", padx=(6, 0))
        self.favorite_button = ttk.Button(library, text="Add favorite", command=self.toggle_favorite)
        self.favorite_button.pack(side="bottom", fill="x", padx=10, pady=(0, 12))
        list_actions.pack(side="bottom", fill="x", padx=10, pady=12)
        self.label(library, "Double-click a preset to switch", bg=self.colors.panel, color=self.colors.muted, size=9).pack(
            side="bottom", anchor="w", padx=15, pady=(7, 0))
        list_frame.pack(fill="both", expand=True, padx=10)

        right = self.appearance.make(tk.Frame, body, bg=self.colors.bg)
        right.grid(row=0, column=1, sticky="nsew")
        names = self.appearance.make(tk.Frame, right, bg=self.colors.bg)
        names.pack(fill="x", pady=(1, 12))
        self.label(names, "Preset name", color=self.colors.muted).pack(anchor="w", pady=(0, 5))
        self.name = tk.StringVar()
        self.name_entry = self.appearance.make(tk.Entry, names, textvariable=self.name, bg=self.colors.input, fg=self.colors.input_text, insertbackground=self.colors.input_text,
                                   disabledbackground=self.colors.panel, disabledforeground=self.colors.muted,
                                   font=self.appearance.typeface(13), relief="flat",
                                   highlightthickness=1, highlightbackground=self.colors.strong, highlightcolor=self.colors.focus)
        self.name_entry.pack(fill="x", ipady=7)

        self.build_deband(right)

        config_header = self.appearance.make(tk.Frame, right, bg=self.colors.bg)
        config_header.pack(fill="x", pady=(0, 5))
        self.label(config_header, "mpv.conf", color=self.colors.muted, bold=True).pack(side="left")
        self.label(config_header, "Use option=value and # for comments.", color=self.colors.muted).pack(side="left", padx=10)
        edit_frame = self.appearance.make(tk.Frame, right, bg=self.colors.input, highlightbackground=self.colors.border, highlightthickness=1)
        edit_frame.pack(fill="both", expand=True)
        self.config = self.appearance.make(tk.Text, edit_frame, bg=self.colors.input, fg=self.colors.input_text, font=self.appearance.typeface(12, fixed=True), selectbackground=self.colors.select,
                              selectforeground=self.colors.selected, insertbackground=self.colors.accent, relief="flat", highlightthickness=0, undo=True,
                              wrap="none", width=1, height=1, padx=12, pady=10)
        yscroll = ttk.Scrollbar(edit_frame, command=self.config.yview)
        xscroll = ttk.Scrollbar(edit_frame, orient="horizontal", command=self.config.xview)
        self.config.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        yscroll.pack(side="right", fill="y")
        xscroll.pack(side="bottom", fill="x")
        self.config.pack(side="left", fill="both", expand=True)
        self.config.bind("<<Modified>>", self.on_config_modified)
        edit_actions = self.appearance.make(tk.Frame, right, bg=self.colors.bg)
        edit_actions.pack(fill="x", pady=(9, 0))
        self.delete_button = ttk.Button(edit_actions, text="Delete", command=self.delete)
        self.delete_button.pack(side="left")
        self.apply_button = ttk.Button(edit_actions, text="Use preset", style="Accent.TButton",
                                       command=lambda: self.save(activate=True))
        self.apply_button.pack(side="right")
        self.save_button = ttk.Button(edit_actions, text="Save preset", command=self.save)
        self.save_button.pack(side="right", padx=(0, 8))

        root.bind("<Control-s>", lambda _: self.page == "Conf Edit" and self.save())
        root.bind("<Control-Return>", lambda _: self.page == "Conf Edit" and self.save(activate=True))
        root.protocol("WM_DELETE_WINDOW", self.close)

    def build_footer(self, content):
        footer = self.appearance.make(tk.Frame, content, bg=self.colors.bg)
        footer.pack(side="bottom", fill="x", padx=12, pady=6)
        settings_button = ttk.Button(footer, text="Per-Show Settings",
                                     command=lambda: self.open_page("Per-Show Settings"))
        settings_button.pack(side="right")
        self.navigation["Per-Show Settings"] = settings_button

        self.playback_bar = self.appearance.make(tk.Frame, footer, bg=self.colors.panel,
                                                 highlightbackground=self.colors.border, highlightthickness=1)
        controls = self.appearance.make(tk.Frame, self.playback_bar, bg=self.colors.panel)
        controls.pack(side="right", padx=10, pady=9)
        self.reload_button = ttk.Button(controls, text="Reload", command=self.reload)
        self.reload_button.pack(side="left")
        self.live_button = ttk.Button(controls, command=self.toggle_live)
        self.live_button.pack(side="left", padx=6)
        readout = self.appearance.make(tk.Frame, self.playback_bar, bg=self.colors.panel)
        readout.pack(side="left", fill="both", expand=True, padx=13, pady=7)
        self.connection = self.label(readout, "", bg=self.colors.panel, color=self.colors.accent, bold=True)
        self.connection.configure(justify="left")
        self.connection.pack(fill="x")
        self.status = self.label(readout, "", bg=self.colors.panel, color=self.colors.muted, size=9)
        self.status.configure(justify="left", wraplength=490)
        self.status.pack(fill="x", pady=(2, 0))

        def wrap_readout(event):
            self.connection.configure(wraplength=max(1, event.width))
            self.status.configure(wraplength=max(1, event.width))

        readout.bind("<Configure>", wrap_readout)

    def build_subtitles(self, page):
        area = self.appearance.make(tk.Frame, page, bg=self.colors.bg)
        area.pack(anchor="nw", padx=25, pady=19)
        self.label(area, "Subtitles", size=24, bold=True).pack(anchor="w")
        self.global_override = tk.BooleanVar(page, value=self.store.global_subtitles.get("enabled", False))
        self.global_override_checkbox(area).pack(anchor="w", pady=(8, 0))
        self.subtitle_status = self.label(area, "", color=self.colors.accent)
        self.subtitle_status.pack(anchor="w", pady=(4, 18))
        self.label(area, "Primary dialogue position", bold=True).pack(anchor="w")
        self.subtitle_position = ttk.Combobox(area, values=("Bottom", "Middle", "Top"), width=15,
                                              state="readonly", style="Switcher.TCombobox")
        self.subtitle_position.pack(anchor="w", pady=(4, 16))
        self.label(area, "Dialogue size (%)", bold=True).pack(anchor="w")
        self.subtitle_size = self.appearance.make(tk.Scale, area, from_=50, to=250, resolution=5, orient="horizontal",
                                      length=260, bg=self.colors.bg, fg=self.colors.text, troughcolor=self.colors.border, highlightthickness=0)
        self.subtitle_size.pack(anchor="w")
        actions = self.appearance.make(tk.Frame, area, bg=self.colors.bg)
        actions.pack(anchor="w", pady=16)
        self.subtitle_save = ttk.Button(actions, text="Apply to this show", style="Accent.TButton",
                                        command=self.save_subtitles)
        self.subtitle_save.pack(side="left")
        self.subtitle_reset = ttk.Button(actions, text="Use player settings", command=lambda: self.save_subtitles(True))
        self.subtitle_reset.pack(side="left", padx=8)
        self.subtitle_context = None

    def refresh_subtitles(self):
        show = self.playing_show if self.pids and self.player.enabled(self.document["active"]) else None
        saved = self.store.subtitles.get(show[0]) if show else None
        global_mode = self.store.global_subtitles.get("enabled", False)
        self.global_override.set(global_mode)
        if global_mode:
            saved = self.store.global_subtitles["settings"]
        editable = global_mode or show
        context = (global_mode, None if global_mode else show, saved)
        if self.subtitle_context != context:
            self.subtitle_context = context
            position = saved["position"] if saved else "bottom"
            self.subtitle_position.set({"center": "Middle", "top": "Top", "bottom": "Bottom"}[position])
            self.subtitle_size.configure(state="normal")
            self.subtitle_size.set(saved["size"] if saved else 100)
            self.subtitle_save.configure(text="Apply globally" if global_mode else "Apply to this show",
                                         state="normal" if editable else "disabled")
            self.subtitle_reset.configure(state="normal" if saved and not global_mode else "disabled")
            self.subtitle_position.configure(state="readonly" if editable else "disabled")
            self.subtitle_size.configure(state="normal" if editable else "disabled")
        if global_mode or show:
            message = ("Global settings for all videos" if global_mode else
                       show[1] + (" · Saved for this show" if saved else " · Using player settings"))
            failures = [key for key in self.live_status[1] if key.startswith("sub-")]
            if failures:
                message += " · Could not apply: " + ", ".join(failures)
        else:
            message = ("Play a recognized episode in Plezy." if self.player.enabled(self.store.disk["active"])
                       else "Enable live switching in Conf Edit to adjust subtitles during playback.")
        self.subtitle_status.configure(text=message)

    def subtitle_controls(self):
        positions = {"Middle": "center", "Bottom": "bottom", "Top": "top"}
        return {"position": positions[self.subtitle_position.get()], "size": int(self.subtitle_size.get())}

    def preset_override_checkbox(self, parent, label="Global Override"):
        return ttk.Checkbutton(parent, text=label, variable=self.preset_override,
                               style="App.TCheckbutton", command=self.toggle_preset_override)

    def toggle_preset_override(self):
        try:
            self.store.configure_switcher(preset_override=self.preset_override.get())
        except OSError as error:
            self.preset_override.set(self.store.preset_override)
            dialogs.showerror("Could not save preset override", str(error), parent=self.root)
            return
        self.pending_show_choice = None
        # Reevaluate the current show on the next fresh playback observation.
        self.preset_context = None
        self.live_query = None
        self.poll_live()

    def global_override_checkbox(self, parent, label="Global Override"):
        return ttk.Checkbutton(parent, text=label, variable=self.global_override,
                               style="App.TCheckbutton", command=self.toggle_global_subtitles)

    def toggle_global_subtitles(self):
        settings = self.store.global_subtitles.get("settings") or self.subtitle_controls()
        try:
            self.store.configure_global_subtitles(self.global_override.get(), settings)
        except OSError as error:
            dialogs.showerror("Could not save global override", str(error), parent=self.root)
        self.refresh_subtitles()
        self.poll_live()

    def save_subtitles(self, reset=False):
        global_mode = self.store.global_subtitles.get("enabled", False)
        if not global_mode and (not self.playing_show or self.player.current_locator(self.pids) != self.playing_locator):
            self.subtitle_status.configure(text="Playback changed. Wait for the current show to appear.")
            return
        try:
            if global_mode:
                self.store.configure_global_subtitles(True, self.subtitle_controls())
            else:
                self.store.save_subtitles(self.playing_show[0], None if reset else self.subtitle_controls())
        except OSError as error:
            dialogs.showerror("Could not save subtitles", str(error), parent=self.root)
            return
        self.poll_live()
        self.refresh_subtitles()

    def build_deband(self, parent):
        panel = self.appearance.make(tk.Frame, parent, bg=self.colors.panel, highlightbackground=self.colors.border, highlightthickness=1)
        panel.pack(fill="x", pady=(0, 12))
        head = self.appearance.make(tk.Frame, panel, bg=self.colors.panel)
        head.pack(fill="x", padx=9, pady=(5, 3))
        self.deband_enabled = tk.BooleanVar()
        ttk.Checkbutton(head, text="Deband", variable=self.deband_enabled,
                        style="Deband.TCheckbutton", command=self.toggle_deband).pack(side="left")
        self.deband_hint = self.label(head, DEBAND_HINT, bg=self.colors.panel, color=self.colors.muted, size=9)
        self.deband_hint.pack(side="left", padx=(12, 0))

        fields = self.appearance.make(tk.Frame, panel, bg=self.colors.panel)
        fields.pack(fill="x", padx=9, pady=(0, 9))
        self.deband_values = {}
        self.deband_options = {}
        for column, (key, (label, low, high)) in enumerate(DEBAND_FIELDS.items()):
            fields.columnconfigure(column, weight=1, uniform="deband")
            field = self.appearance.make(tk.Frame, fields, bg=self.colors.panel)
            field.grid(row=0, column=column, sticky="ew", padx=(0, 7))
            self.label(field, f"{label} ({low}–{high})", bg=self.colors.panel, color=self.colors.muted, size=9).pack(anchor="w")
            value = self.deband_values[key] = tk.StringVar()
            entry = self.appearance.make(tk.Entry, field, textvariable=value, width=8, bg=self.colors.input, fg=self.colors.input_text,
                             insertbackground=self.colors.input_text, font=self.appearance.typeface(), relief="flat", highlightthickness=1,
                             highlightbackground=self.colors.strong, highlightcolor=self.colors.focus)
            entry.pack(fill="x", ipady=3)
            entry.bind("<FocusOut>", self.commit_deband_fields)
            entry.bind("<Return>", self.commit_deband_fields)

    def label(self, parent, text, bg=None, color=None, size=10, bold=False):
        return self.appearance.make(tk.Label, parent, text=text, bg=bg or self.colors.bg, fg=color or (self.colors.caption if bg is self.colors.panel else self.colors.text),
                        font=self.appearance.typeface(size, bold), anchor="w")

    def active_index(self):
        name = self.store.selected_name
        if name == "":
            return "current"
        current = text_key(self.player.strip(self.document["active"]))
        matches = [index for index, preset in enumerate(self.document["presets"])
                   if text_key(preset["text"]) == current]
        for index in matches:
            if self.document["presets"][index]["name"] == name:
                return index
        return next(iter(matches), "current")

    def active_name(self, row):
        if isinstance(row, int):
            return self.document["presets"][row]["name"]
        return "Custom configuration" if self.player.strip(self.document["active"]).strip() else "Plezy defaults"

    def style_preset_rows(self, active):
        colors = self.colors
        for index, row in enumerate(self.rows):
            foreground = colors.panel_text if index % 2 else colors.text
            if row == active:
                foreground = colors.panel_accent if index % 2 else colors.accent
            self.listbox.itemconfigure(index, bg=colors.row_background(index), fg=foreground)

    def draw_list(self):
        self.listbox.delete(0, "end")
        active = self.active_index()
        presets = self.document["presets"]
        choices = ["No default", *(preset["name"] for preset in presets)]
        self.default_picker.configure(values=choices)
        default = self.store.default_row(presets)
        self.default_picker.current(0 if default is None else default + 1)
        self.favorite_rows = self.store.favorite_rows(presets)
        self.comparison_rows = self.store.comparison_rows(presets)
        favorites = set(self.favorite_rows.values())
        self.rows = ["current", *range(len(presets))]
        if self.row == "new":
            self.rows.append("new")
        for index, row in enumerate(self.rows):
            name = (presets[row]["name"] if isinstance(row, int)
                    else "Current configuration" if row == "current" else "New preset")
            if row in favorites:
                name = "★ " + name
            self.listbox.insert("end", ("  ●  " if row == active else "       ") + name)
            if row == self.row:
                self.listbox.selection_set(index)
                self.listbox.activate(index)
                self.listbox.see(index)
        self.style_preset_rows(active)
        self.active_label.configure(text="Selected for Plezy  ·  " + self.active_name(active))
        full = len(favorites) == FAVORITE_COUNT and self.row not in favorites
        favorite_text = "Remove favorite" if self.row in favorites else "Favorites full" if full else "Add favorite"
        self.favorite_button.configure(text=favorite_text,
                                       state="normal" if isinstance(self.row, int) and not full else "disabled")
        self.sync_shortcuts()

    def change_default_preset(self, _event):
        index = self.default_picker.current()
        try:
            self.store.set_default_preset(self.document["presets"][index - 1] if index > 0 else None)
            self.preset_context = None
            self.poll_live()
        except OSError as error:
            self.draw_list()
            dialogs.showerror("Could not save default preset", str(error), parent=self.root)

    def open_switcher(self):
        if self.switcher is None:
            self.switcher = FloatingSwitcher(self)
        self.update_status()
        self.switcher.window.deiconify()
        self.switcher.window.lift()

    def open_page(self, name):
        for key, frame in self.pages.items():
            if key == name:
                frame.pack(fill="both", expand=True)
            else:
                frame.pack_forget()
            self.navigation[key].configure(style="Accent.TButton" if key == name else "TButton")
        self.page = name
        if name == "Per-Show Settings":
            self.playback_bar.pack_forget()
            self.show_library.open()
        else:
            self.playback_bar.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.navigation[name].focus_set()

    def show_editor(self):
        self.open_page("Conf Edit")
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def toggle_favorite(self):
        if not isinstance(self.row, int):
            return
        existing = next((slot for slot, row in self.favorite_rows.items() if row == self.row), None)
        slot = existing or next((i for i in range(1, FAVORITE_COUNT + 1) if i not in self.favorite_rows), None)
        if slot is None:
            return
        try:
            preset = None if existing else self.document["presets"][self.row]
            self.store.set_favorite(slot, preset)
            self.draw_list()
            self.update_status()
        except OSError as error:
            dialogs.showerror("Could not save favorite", str(error), parent=self.root)

    def set_shortcuts(self, enabled):
        try:
            self.store.configure_switcher(shortcuts=enabled)
            self.sync_shortcuts()
        except OSError as error:
            dialogs.showerror("Could not save shortcut preference", str(error), parent=self.switcher.window)
        self.update_status()

    def set_comparison_preset(self, side, row):
        try:
            presets = self.document["presets"]
            self.store.set_comparison_preset(side, presets[row] if 0 <= row < len(presets) else None)
            self.comparison_rows = self.store.comparison_rows(presets)
            self.sync_shortcuts()
        except OSError as error:
            dialogs.showerror("Could not save comparison preset", str(error), parent=self.switcher.window)
        self.update_status()

    def set_comparison_key(self, key):
        try:
            self.store.configure_switcher(comparison_key=key.saved() if key else None)
        except OSError as error:
            dialogs.showerror("Could not save comparison key", str(error), parent=self.switcher.window)
        self.sync_shortcuts()
        self.update_status()

    @property
    def comparison_shortcut(self):
        return KeyboardShortcut.from_saved(self.store.comparison_key)

    def comparison_target(self, active):
        a, b = self.comparison_rows.get("A"), self.comparison_rows.get("B")
        if a is None or b is None or a == b:
            return None
        return "B" if active == a else "A"

    def toggle_comparison(self):
        target = self.comparison_target(self.active_index())
        if target:
            self.use_saved_preset(self.comparison_rows[target])

    def sync_shortcuts(self):
        requested = {}
        if self.shortcut_video_active and self.pids and (self.switcher is None or self.switcher.key_recorder is None):
            if self.store.shortcuts_enabled:
                requested.update({slot: (MOD_CONTROL | MOD_SHIFT, VK_F1 + slot - 1) for slot in self.favorite_rows})
            key = self.comparison_shortcut
            if key and self.comparison_target(None):
                requested[COMPARISON_HOTKEY] = (key.modifiers, key.key)
        try:
            if requested and self.hotkeys is None:
                self.hotkeys = PresetHotkeys(self.root.winfo_id())
            self.unavailable_shortcuts = self.hotkeys.update(requested) if self.hotkeys else set()
        except OSError:
            self.unavailable_shortcuts = set(requested)
        if self.hotkeys and self.hotkeys.registered:
            if self.shortcut_job is None:
                self.shortcut_job = self.root.after(50, self.poll_shortcuts)
        elif self.shortcut_job is not None:
            self.root.after_cancel(self.shortcut_job)
            self.shortcut_job = None

    def poll_shortcuts(self):
        self.shortcut_job = self.root.after(50, self.poll_shortcuts)
        events = self.hotkeys.take_events()
        if not events:
            return
        try:
            self.pids = self.find_plezy()
        except OSError:
            self.pids = set()
        if not self.pids or not self.player.confirm_video(self.pids):
            self.shortcut_video_active = False
            self.sync_shortcuts()
            return
        for slot in events:
            if slot == COMPARISON_HOTKEY:
                self.toggle_comparison()
            else:
                self.use_favorite(slot)

    def use_favorite(self, slot):
        row = self.favorite_rows.get(slot)
        if row is not None:
            self.use_saved_preset(row)

    def use_saved_preset(self, row, *, automatic=False):
        try:
            after = copy.deepcopy(self.document)
            name = self.select_preset(after, row)
            refresh_current = self.row == "current" and not self.dirty()
            self.commit(after, name, remember_row=None if automatic else row)
            if refresh_current:
                self.show("current")
            else:
                self.draw_list()
            if not automatic:
                self.poll_live()
        except (OSError, ValueError) as error:
            self.error = str(error)
        self.update_status()

    def show(self, row, name="", text=""):
        self.row = row
        if isinstance(row, int):
            preset = self.document["presets"][row]
            name, text = preset["name"], preset["text"]
        elif row == "current":
            name, text = "Current configuration", self.player.strip(self.document["active"])
        self.original_name, self.original_text = name, text
        self.name_entry.configure(state="disabled" if row == "current" else "normal")
        self.name.set(name)
        self.config.delete("1.0", "end")
        self.config.insert("1.0", text_key(text))
        self.config.edit_reset()
        self.config.edit_modified(False)
        self.config.mark_set("insert", "1.0")
        self.config.see("1.0")
        self.sync_deband(reset=True)
        self.delete_button.configure(state="normal" if isinstance(row, int) else "disabled")
        self.save_button.configure(text="Save changes" if row == "current" else "Save preset")
        self.apply_button.configure(text="Apply configuration" if row == "current" else "Use preset")
        self.draw_list()

    def text(self):
        text = self.config.get("1.0", "end-1c")
        return self.original_text if text == text_key(self.original_text) else text

    def on_config_modified(self, _event):
        if self.config.edit_modified():
            self.config.edit_modified(False)
            self.sync_deband()

    def sync_deband(self, reset=False):
        options = option_lines(self.config.get("1.0", "end-1c"))
        self.deband_enabled.set(options.get("deband") in ("yes", ""))
        for key, field in self.deband_values.items():
            if reset or self.deband_options.get(key) != options.get(key):
                field.set(options.get(key, ""))
        self.deband_options = options
        if not self.deband_edits():
            self.appearance.configure(self.deband_hint, text=DEBAND_HINT, fg=self.colors.muted)

    def deband_edits(self):
        return {key: value for key, field in self.deband_values.items()
                if (value := field.get()) != self.deband_options.get(key, "")}

    def toggle_deband(self):
        self.edit_config_options({"deband": "yes" if self.deband_enabled.get() else "no"})

    def commit_deband_fields(self, _event=None):
        self.sync_deband()
        updates = {}
        for key, draft in self.deband_edits().items():
            label, low, high = DEBAND_FIELDS[key]
            value = draft.strip()
            whole = key == "deband-iterations"
            pattern = WHOLE_NUMBER if whole else DECIMAL_NUMBER
            if value and (not re.fullmatch(pattern, value) or not low <= float(value) <= high):
                kind = "a whole number" if whole else "a number"
                self.appearance.configure(self.deband_hint, text=f"{label} needs {kind} from {low} to {high}.", fg=self.colors.warn)
                return False
            updates[key] = value or None
        if updates:
            for key, value in updates.items():
                self.deband_values[key].set(value or "")
            self.edit_config_options(updates)
        return True

    def edit_config_options(self, updates):
        text = self.config.get("1.0", "end-1c")
        edited = update_options(text, updates)
        if edited != text:
            cursor = self.config.index("insert")
            left, top = self.config.xview()[0], self.config.yview()[0]
            self.config.edit_separator()
            self.config.replace("1.0", "end-1c", edited)
            self.config.edit_separator()
            self.config.edit_modified(False)
            self.config.mark_set("insert", cursor)
            self.config.xview_moveto(left)
            self.config.yview_moveto(top)
        self.sync_deband()

    def dirty(self):
        return (self.name.get() != self.original_name or self.text() != self.original_text
                or bool(self.deband_edits())
                or (self.row == "new" and bool(self.original_name or self.original_text)))

    def leave_draft(self):
        if not self.dirty():
            return True
        answer = dialogs.askyesnocancel("Unsaved edits", "Save the edits to this configuration?", parent=self.root)
        if answer is True:
            return self.save() is True
        return answer is False

    def on_select(self, _):
        selected = self.listbox.curselection()
        if not selected:
            return
        row = self.rows[selected[0]]
        if row != self.row and self.leave_draft():
            self.show(row)
        elif row != self.row:
            self.draw_list()

    def double_click(self, event):
        index = self.listbox.nearest(event.y)
        bounds = self.listbox.bbox(index)
        if bounds and bounds[1] <= event.y < bounds[1] + bounds[3] and self.rows[index] == self.row:
            self.use_selected()
        return "break"

    def use_selected(self, _event=None):
        if isinstance(self.row, int):
            self.save(activate=True)
        return "break"

    def add(self):
        if self.leave_draft():
            self.show("new")
            self.name_entry.focus_set()

    def duplicate(self):
        if not self.commit_deband_fields():
            return
        name = self.name.get().strip() or "Preset"
        text = self.text()
        if self.leave_draft():
            names = {preset["name"] for preset in self.document["presets"]}
            candidate = name + " copy"
            number = 2
            while candidate in names:
                candidate = f"{name} copy {number}"
                number += 1
            self.show("new", candidate, text)
            self.name_entry.focus_set()
            self.name_entry.selection_range(0, "end")

    def commit(self, after, name, renamed_row=None, remember_row=None):
        choice = pending = None
        if remember_row is not None and not self.store.preset_override and self.pids and self.player.enabled(after["active"]):
            locator = self.player.current_locator(self.pids)
            if locator and locator == self.playing_locator and self.playing_show:
                choice = self.playing_show[0], remember_row
            elif locator:
                # A shortcut can arrive before the first playback observation.
                show = ShowDetector(self.store.preferences).detect(locator)
                if show:
                    choice = show[0], remember_row
                else:
                    pending = locator, preset_reference(after["presets"][remember_row])
        self.store.stage(self.document, after, name, renamed_row, show_choice=choice)
        if remember_row is not None:
            self.pending_show_choice = pending
            # Discard observations started before this manual selection.
            self.live_query = None
        self.document = self.store.current
        self.error = ""
        self.flush()

    def select_preset(self, document, row):
        preset = document["presets"][row]
        document["active"] = self.player.decorate(preset["text"], self.player.enabled(document["active"]))
        return preset["name"]

    def flush(self):
        if self.pids or not self.store.pending:
            return False
        try:
            if self.store.flush():
                self.error = ""
                return True
        except (OSError, ValueError) as error:
            self.error = str(error)
        return False

    def save(self, activate=False):
        if not self.commit_deband_fields():
            return False
        after = copy.deepcopy(self.document)
        name = self.store.selected_name
        row = self.row
        text = self.text()
        renamed_row = None
        try:
            if row != "current":
                label = self.name.get().strip()
                if not label:
                    raise ValueError("Enter a name for the preset.")
                if any(p["name"] == label for i, p in enumerate(after["presets"]) if i != row):
                    raise ValueError("A preset with that name already exists.")
                if row == "new":
                    row = len(after["presets"])
                    after["presets"].append(new_preset(label, text))
                else:
                    if after["presets"][row]["name"] != label:
                        renamed_row = row
                    after["presets"][row].update(name=label, text=text)
                if activate or self.row == self.active_index():
                    name = self.select_preset(after, row)
            else:
                if text_key(text) != text_key(self.player.strip(after["active"])):
                    name = ""
                after["active"] = self.player.decorate(text, self.player.enabled(after["active"]))
            self.commit(after, name, renamed_row, remember_row=row if activate and isinstance(row, int) else None)
            self.show(row)
            self.poll_live()
            self.update_status()
            return True
        except (OSError, ValueError) as error:
            dialogs.showerror("Could not save", str(error), parent=self.root)
            return False

    def delete(self):
        if not isinstance(self.row, int):
            return
        name = self.document["presets"][self.row]["name"]
        active = self.row == self.active_index()
        message = f"Delete “{name}”?"
        if active:
            message += "\n\nIts settings will stay selected as the current configuration."
        if not dialogs.askyesno("Delete preset", message, parent=self.root):
            return
        after = copy.deepcopy(self.document)
        del after["presets"][self.row]
        try:
            self.commit(after, "" if active else self.store.selected_name)
            self.show(self.active_index())
            self.update_status()
        except (OSError, ValueError) as error:
            dialogs.showerror("Could not delete", str(error), parent=self.root)

    def toggle_live(self):
        after = copy.deepcopy(self.document)
        enabled = self.player.enabled(after["active"])
        try:
            after["active"] = self.player.decorate(after["active"], not enabled)
            self.commit(after, self.store.selected_name)
            self.draw_list()
            self.poll_live()
            self.update_status()
        except (OSError, ValueError) as error:
            dialogs.showerror("Could not change Live playback", str(error), parent=self.root)

    def reload(self):
        if not self.leave_draft():
            return
        if self.store.pending and not dialogs.askyesno(
            "Discard queued changes", "Discard the changes queued by this editor and reload Plezy’s saved settings?",
            parent=self.root,
        ):
            return
        try:
            if self.store.pending:
                self.store.discard()
            else:
                self.store.reload()
            self.error = ""
            self.document = self.store.current
            self.show(self.active_index())
            self.poll_live()
            self.update_status()
        except (OSError, ValueError) as error:
            dialogs.showerror("Could not reload", str(error), parent=self.root)

    def save_launch_option(self, option):
        value = self.launch_vars[option]
        try:
            self.store.configure_launch(option, value.get())
        except OSError as error:
            value.set(self.store.launch_options.get(option, False))
            dialogs.showerror("Could not save launch option", str(error), parent=self.root)

    def startup(self):
        if self.store.launch_options.get("auto_launch"):
            self.open_plezy(automatic=True)
        self.tick()

    def apply_launch_options(self):
        options = self.store.launch_options
        if options.get("start_tailshots"):
            self.screenshots.start_watching(automatic=True)
        if options.get("open_switcher"):
            self.open_switcher()
        if options.get("minimize_editor") and self.root.state() != "iconic":
            self.root.iconify()

    def open_plezy(self, parent=None, *, automatic=False):
        parent = parent if parent is not None else self.root
        try:
            self.pids = self.find_plezy()
            if self.restart_deadline is not None or (automatic and self.pids):
                return
            if not self.executable.is_file():
                raise OSError("Plezy.exe could not be found in its default installation folder.")
            if self.pids:
                if dialogs.askyesno("Restart Plezy", "Restart Plezy now? Any current playback will close.",
                                       parent=parent):
                    request_close(self.pids)
                    self.restart_deadline = time.monotonic() + 12
                return
            self.flush()
            if self.store.pending:
                raise OSError(self.error or "Queued changes could not be saved.")
            self.pids = {launch(self.executable)}
        except OSError as error:
            action = "restart" if self.pids else "launch"
            dialogs.showerror(f"Could not {action} Plezy", str(error), parent=parent)
        finally:
            self.update_status()

    def poll_live(self):
        override = self.store.global_subtitles
        global_settings = override.get("settings") if override.get("enabled") else None
        query = (frozenset(self.pids), self.store.disk["active"], self.document["active"], self.store.subtitles, global_settings)
        if query != self.live_query:
            self.live_status = ("applying", ())
        if self.live_task is not None and self.live_task.done():
            if query == self.live_query:
                self.live_status, locator, show, active = self.live_task.result()
                if active != self.shortcut_video_active:
                    self.shortcut_video_active = active
                    self.sync_shortcuts()
                self.observe_show(locator if active else None, show if active else None)
            self.live_task = None
        if self.live_task is None:
            self.live_query = (query[0], query[1], self.document["active"], self.store.subtitles, global_settings)
            self.live_task = self.pool.submit(self.player.poll, *self.live_query)

    def observe_show(self, locator, show):
        self.playing_locator, self.playing_show = locator, show
        if show:
            self.store.remember_titles({show[0]: show[1]})
        if self.store.preset_override:
            return
        presets = self.document["presets"]
        if self.pending_show_choice:
            source, reference = self.pending_show_choice
            if source == locator and not show:
                return
            self.pending_show_choice = None
            if source == locator and show and (row := preset_row(presets, reference)) is not None:
                self.store.stage(self.document, self.document, self.store.selected_name,
                                 show_choice=(show[0], row))
                return
        # With live switching disabled the running player cannot report its show.
        if self.pids and self.live_status[0] == "off":
            return
        active = self.shortcut_video_active
        row = self.store.show_row(show[0], presets) if show else None
        if row is None:
            row = self.store.default_row(presets)
        context = (active, locator, show, row)
        changed = self.preset_context != context
        self.preset_context = context
        if row is not None and (changed or not active) and row != self.active_index():
            self.use_saved_preset(row, automatic=True)
            if active:
                self.live_status = ("applying", ())

    def update_status(self):
        if self.page == "Per-Show Settings":
            self.show_library.refresh()
        self.refresh_subtitles()
        pending = self.store.pending
        enabled = self.player.enabled(self.document["active"])
        configured = self.player.enabled(self.store.disk["active"])
        self.live_button.configure(text="Disable live switching" if enabled else "Enable live switching")
        restarting = self.restart_deadline is not None
        launch_buttons = (self.launch_button, self.switcher.launch_button) if self.switcher else (self.launch_button,)
        for button in launch_buttons:
            button.configure(text="Restarting…" if restarting else "Launch Plezy",
                             state="disabled" if restarting else "normal")
        state, failures = self.live_status
        detail = ""
        if self.error:
            status = self.error
        elif self.restart_deadline is not None:
            status = "Restarting Plezy"
        elif enabled != configured:
            status = "Live switching setup pending"
            detail = "Use Launch Plezy to restart once and apply this change."
        elif not self.pids:
            status = "Plezy is closed"
            detail = "Presets are saved to Plezy." if not pending else "Waiting to save presets to Plezy."
        elif not configured:
            status = "Live switching is off"
            detail = "Enable live switching to use presets during playback."
        elif state == "live":
            status = "Preset active in playback"
        elif state == "partial":
            status = "Preset partially applied"
            detail = "Could not apply live: " + ", ".join(failures)
        elif state == "applying":
            status = "Applying selected preset…"
        else:
            status = "Waiting for Plezy playback"
        if pending and not detail:
            detail = "Saved in Conf Edit. Syncs to Plezy when it closes."
        if self.playing_show and self.pids and enabled:
            status = f"{self.playing_show[1]}  ·  {status}"
        status_color = self.colors.information
        if self.error:
            status_color = self.colors.error
        elif state == "partial":
            status_color = self.colors.warn
        elif state == "live":
            status_color = self.colors.success
        self.appearance.configure(self.connection, text=status, fg=status_color)
        self.status.configure(text=detail)
        if self.switcher:
            active = self.active_index()
            target = self.comparison_target(active)
            side = next((side for side, row in self.comparison_rows.items() if row == active), None)
            name = self.active_name(active)
            if side and target:
                name = f"{side}  ·  {name}"
            active_slot = next((slot for slot, row in self.favorite_rows.items() if row == active), None)
            names = tuple(preset["name"] for preset in self.document["presets"])
            favorites = {slot: names[row] for slot, row in self.favorite_rows.items()}
            playback_status = detail if state == "partial" and detail else status
            key = self.playing_show[0] if self.playing_show and self.shortcut_video_active else None
            presets = self.document["presets"]
            if self.store.preset_override:
                source = "Global"
            elif key and active == self.store.show_row(key, presets):
                source = "This show"
            elif active == self.store.default_row(presets):
                source = "Default"
            else:
                source = "Current selection"
            override = self.store.global_subtitles
            subs = override.get("settings") if override.get("enabled") else self.store.subtitles.get(key)
            subtitle_line = "Subtitles · Player settings"
            if subs:
                origin = "Global" if override.get("enabled") else "This show"
                subtitle_line = f"Subtitles · {subtitle_description(subs)} ({origin})"
            elif any(k.startswith("sub-") for k in option_lines(self.document["active"])):
                subtitle_line = "Subtitles · Player settings + preset options"
            self.switcher.subtitle_source.set(subtitle_line)
            self.switcher.update(favorites, active_slot, f"Preset · {name} ({source})", playback_status,
                                 bool(self.error) or state == "partial", self.store.shortcuts_enabled,
                                 self.unavailable_shortcuts - {COMPARISON_HOTKEY})
            self.switcher.update_comparison(names, self.comparison_rows, target, self.comparison_shortcut,
                                            COMPARISON_HOTKEY in self.unavailable_shortcuts)

    def tick(self):
        try:
            previous_pids = self.observed_pids
            self.pids = self.find_plezy()
            if previous_pids != self.pids:
                self.shortcut_video_active = False
                self.sync_shortcuts()
            if not self.pids and previous_pids and not self.store.pending:
                self.store.reload()
            self.observed_pids = self.pids
            if self.pids and self.pids.isdisjoint(previous_pids):
                self.apply_launch_options()
            saved = self.flush()
            if self.document != self.store.current:
                if self.dirty():
                    self.error = "Plezy changed its MPV settings. Reload before saving."
                else:
                    self.document = self.store.current
                    self.show(self.active_index())
            elif saved:
                self.draw_list()
            if self.restart_deadline is not None:
                if not self.pids:
                    self.restart_deadline = None
                    if not self.store.pending:
                        self.pids = {launch(self.executable)}
                elif time.monotonic() >= self.restart_deadline:
                    self.restart_deadline = None
                    self.error = "Plezy stayed open. Exit it to save changes, then open it again."
            self.poll_live()
        except (OSError, ValueError) as error:
            self.error = str(error)
        self.update_status()
        self.tick_job = self.root.after(250, self.tick)

    def close(self):
        if self.leave_draft():
            self.screenshots.close()
            if self.switcher:
                self.switcher.flush_opacity()
            for job in (self.shortcut_job, self.tick_job, self.appearance_job):
                if job is not None:
                    self.root.after_cancel(job)
            if self.hotkeys:
                self.hotkeys.close()
            self.pool.submit(self.player.disconnect)
            self.pool.shutdown(wait=False)
            self.appearance_notifications.close()
            self.appearance.close()
            self.root.destroy()


def main():
    root = tk.Tk()
    root.withdraw()
    instance = single_instance()
    if not instance:
        messagebox.showinfo("JAM Plezy", "JAM Plezy is already open.", parent=root)
        root.destroy()
        return
    try:
        local = Path(os.environ["LOCALAPPDATA"])
        preferences = Path(os.environ["APPDATA"]) / "com.edde746" / "Plezy" / "shared_preferences.json"
        journal = local / "Plezy MPV Preset Editor" / "changes.json"
        exe = local / "Programs" / "Plezy" / "plezy.exe"
        find_plezy = plezy_pids
        if len(sys.argv) == 4 and sys.argv[1] == "--fixture":
            preferences, journal = (Path(arg).resolve() for arg in sys.argv[2:])
            exe = preferences.with_name("unused.exe")
            find_plezy = set
        store = Store(preferences, journal, find_plezy)
        Editor(root, store, exe)
        root.deiconify()
        root.mainloop()
    except (OSError, ValueError) as error:
        messagebox.showerror("JAM Plezy", str(error), parent=root)
        root.destroy()
    finally:
        close_handle(instance)


if __name__ == "__main__":
    main()
