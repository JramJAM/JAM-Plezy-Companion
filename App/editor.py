"""JAM Plezy Companion for Windows and Linux."""

from concurrent.futures import ThreadPoolExecutor
import copy
import os
from pathlib import Path
import re
import sys
import time
import tkinter as tk
from tkinter import ttk

from appearance import Appearance, AppearanceNotifications
import theme_dialogs as messagebox
from theme_library import SYSTEM
from theme_picker import ThemePicker
from show_library import ShowLibrary, subtitle_description
from screenshots import Screenshots
from live import LivePlayer
from switcher import FloatingSwitcher
from viewport import Viewport
from presets import (
    FAVORITE_COUNT, Store,
    new_preset, option_lines, preset_reference, preset_row, text_key, update_options,
)
from desktop import (
    MOD_CONTROL, MOD_SHIFT, WINDOWS, active_dialog, bind_close, favorite_key,
    KeyboardShortcut, PresetHotkeys, close_handle, launch, plezy_pids, request_close, restore_window, single_instance,
)

APP_NAME = "JAM Plezy Companion"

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
    "auto_launch": f"Launch Plezy when {APP_NAME} opens",
    "open_switcher": "Open floating switcher when Plezy opens",
    "minimize_editor": f"Minimize {APP_NAME} when Plezy opens",
    "start_tailshots": "Start TailShots watching when Plezy opens",
}


class Editor:
    def __init__(self, root, store, executable, *, fixture=False):
        self.fixture = fixture
        self.closing = False
        self.checks = {}
        self.close_job = None
        self.playback_checks = ThreadPoolExecutor(max_workers=1)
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
        self.launch_windows_pending = False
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
        self.appearance = root.appearance = Appearance(root, store.local.get("appearance_theme"))
        self.theme_picker = None
        self.appearance_job = None
        self.build()
        self.appearance_notifications = AppearanceNotifications(root, self.apply_appearance)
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

    def apply_appearance(self, *, selection_changed=False):
        changed = self.appearance.refresh()
        if changed:
            self.appearance.configure_styles()
            self.appearance.refresh_windows(self.root)
            self.update_mode_button()
            self.fit_controls()
            self.style_preset_rows(self.active_index())
            self.show_library.update_row_colors()
            if self.switcher:
                self.switcher.apply_opacity()
        if (changed or selection_changed) and self.theme_picker:
            self.theme_picker.refresh()

    def open_themes(self):
        if self.theme_picker:
            self.theme_picker.window.lift()
            self.theme_picker.cards[self.appearance.theme_id].focus_set()
        else:
            self.theme_picker = ThemePicker(self)

    def select_theme(self, theme_id):
        if not isinstance(theme_id, str) or theme_id not in self.appearance.themes:
            theme_id = None
        choice = theme_id or SYSTEM
        if choice != self.store.local.get("appearance_theme", SYSTEM):
            try:
                self.store.set_theme(choice)
            except OSError as error:
                owner = self.theme_picker.window if self.theme_picker else self.root
                messagebox.showerror("Could not save theme", str(error), parent=owner)
                return
        self.appearance.theme_id = theme_id
        self.appearance.dark_override = None
        self.apply_appearance(selection_changed=True)

    def update_mode_button(self):
        resources = self.appearance.resources
        self.mode_button.configure(text="☾" if resources.dark else "☀")
        locked = resources.high_contrast or self.appearance.theme_id is not None
        self.mode_button.state(["disabled" if locked else "!disabled"])
        self.mode_hint.configure(text="")

    def describe_mode(self, event):
        if event.type in (tk.EventType.Leave, tk.EventType.FocusOut):
            text = ""
        elif self.appearance.resources.high_contrast:
            text = "High contrast is active"
        elif self.appearance.theme_id:
            text = "Right-click to restore System Default"
        else:
            mode = "light" if self.appearance.resources.dark else "dark"
            text = f"Switch to {mode} mode for this session"
        self.mode_hint.configure(text=text)

    def toggle_mode(self):
        if self.appearance.theme_id or self.appearance.resources.high_contrast:
            return
        self.appearance.dark_override = not self.appearance.resources.dark
        self.apply_appearance()

    def build(self):
        root = self.root
        root.title(APP_NAME)
        restore_window(root, self.store.local.get("window"), self.appearance.resources.scale)
        self.appearance.configure(root, bg=self.colors.bg)
        self.appearance.configure_styles()
        self.viewport = Viewport(root, self.appearance)
        sidebar = self.appearance.make(tk.Frame, self.viewport.body, bg=self.colors.sidebar)
        sidebar.pack(side="left", fill="y")
        content = self.appearance.make(tk.Frame, self.viewport.body, bg=self.colors.bg)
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
        toolbar = self.appearance.make(tk.Frame, content, bg=self.colors.bg)
        toolbar.pack(side="top", fill="x", padx=12, pady=(9, 0))
        self.mode_button = ttk.Button(toolbar, name="switch_mode", style="Mode.TButton", width=2,
                                      command=self.toggle_mode)
        self.mode_button.bind("<Button-3>", lambda _: self.select_theme(None))
        self.mode_button.pack(side="right")
        self.theme_button = ttk.Button(toolbar, text="Themes", command=self.open_themes)
        self.theme_button.pack(side="right", padx=(0, 6))
        self.mode_hint = self.label(toolbar, "", color=self.colors.muted, size=9)
        self.mode_hint.pack(side="right", padx=8)
        for event in ("<Enter>", "<FocusIn>", "<Leave>", "<FocusOut>"):
            self.mode_button.bind(event, self.describe_mode)
        self.update_mode_button()
        launch_panel = self.appearance.make(tk.Frame, sidebar, bg=self.colors.sidebar)
        launch_panel.pack(side="bottom", fill="x", padx=10, pady=12)
        ttk.Button(launch_panel, text="Floating switcher", command=self.open_switcher).pack(fill="x", pady=(0, 4))
        self.launch_button = ttk.Button(launch_panel, text="Launch Plezy", command=self.open_plezy)
        self.launch_button.pack(fill="x", pady=(0, 6))
        self.launch_vars = {}
        for option, label in LAUNCH_OPTIONS.items():
            if not WINDOWS:
                label = label.replace(APP_NAME, "this app")
            value = self.launch_vars[option] = tk.BooleanVar(root, value=self.store.launch_options.get(option, False))
            ttk.Checkbutton(launch_panel, text=label.replace(" when ", "\nwhen "), variable=value, style="Sidebar.TCheckbutton",
                            command=lambda option=option: self.save_launch_option(option)).pack(anchor="w", pady=1)

        self.label(menu, "Select Module", size=24, bold=True).pack(anchor="w", padx=25, pady=(19, 17))
        modules = (("Conf Edit", "Edit MPV presets and switch them during playback."),
                   ("Subtitles", "Set dialogue position and size for each show."),
                   ("TailShots", "Send new Plezy screenshots to a Tailscale device."))
        for index, (name, description) in enumerate(modules):
            background = self.colors.row_background(index)
            border = self.colors.alternate_border if index % 2 else self.colors.border
            card = self.appearance.make(tk.Frame, menu, bg=background, highlightbackground=border, highlightthickness=1)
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
        self.active_label.configure(wraplength=690, justify="left")
        self.active_label.pack(fill="x", pady=(3, 0))

        body = self.appearance.make(tk.Frame, module, bg=self.colors.bg)
        body.pack(fill="both", expand=True, padx=25)
        self.conf_body = body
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
                                  exportselection=False)
        list_scroll = ttk.Scrollbar(list_frame, command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=list_scroll.set)
        list_scroll.pack(side="right", fill="y")
        self.listbox.pack(fill="both", expand=True)
        self.listbox.bind("<<ListboxSelect>>", self.on_select)
        list_xscroll = ttk.Scrollbar(list_frame, orient="horizontal", command=self.listbox.xview)
        self.listbox.configure(xscrollcommand=list_xscroll.set)
        list_xscroll.pack(side="bottom", fill="x", before=self.listbox)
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
                                   font=self.appearance.typeface(13), relief="flat",
                                   highlightthickness=1, highlightbackground=self.colors.input_border, highlightcolor=self.colors.focus)
        self.name_entry.pack(fill="x", ipady=7)

        self.build_deband(right)

        config_header = self.appearance.make(tk.Frame, right, bg=self.colors.bg)
        config_header.pack(fill="x", pady=(0, 5))
        self.label(config_header, "mpv.conf", color=self.colors.muted, bold=True).pack(side="left")
        self.label(config_header, "Use option=value and # for comments.", color=self.colors.muted).pack(side="left", padx=10)
        edit_frame = self.appearance.make(tk.Frame, right, bg=self.colors.input, highlightbackground=self.colors.input_border, highlightthickness=1)
        edit_frame.pack(fill="both", expand=True)
        self.config = self.appearance.make(tk.Text, edit_frame, bg=self.colors.input, fg=self.colors.input_text, font=self.appearance.typeface(12, fixed=True), selectbackground=self.colors.select,
                              selectforeground=self.colors.selected, insertbackground=self.colors.input_text, relief="flat", undo=True,
                              wrap="none", width=1, height=4, padx=12, pady=10)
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
        self.config.bind("<Control-Return>", self.apply_shortcut)
        self.fit_controls()
        bind_close(root, self.close)

    def apply_shortcut(self, _event):
        self.save(activate=True)
        return "break"

    def fit_controls(self):
        font = self.appearance.typeface(9)
        width = max(254, font.measure("Double-click a preset to switch") + 40,
                    self.appearance.typeface().measure("New presetDuplicate") + 108)
        self.conf_body.columnconfigure(0, minsize=width)
        self.conf_body.rowconfigure(0, minsize=font.metrics("linespace") * 8 + 166)
        self.update_icon()

    def update_icon(self):
        # A play symbol and two adjustment tracks using the current action colors.
        icon = tk.PhotoImage(master=self.root, width=32, height=32)
        icon.put(self.colors.button, to=(1, 1, 31, 31))
        for y in range(6, 25):
            icon.put(self.colors.button_text, to=(6, y, 17 - abs(y - 15), y + 1))
        for x, y in ((20, 11), (25, 20)):
            icon.put(self.colors.button_text, to=(x, 7, x + 1, 25))
            icon.put(self.colors.button_text, to=(x - 1, y, x + 2, y + 3))
        self.root.iconphoto(True, icon)
        self.icon = icon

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
            width = max(self.appearance.typeface().measure("0") * 25, min(490, event.width - 4))
            self.connection.configure(wraplength=width)
            self.status.configure(wraplength=width)

        readout.bind("<Configure>", wrap_readout)

    def build_subtitles(self, page):
        area = self.appearance.make(tk.Frame, page, bg=self.colors.bg)
        area.pack(anchor="nw", padx=25, pady=19)
        self.label(area, "Subtitles", size=24, bold=True).pack(anchor="w")
        self.global_override = tk.BooleanVar(page, value=self.store.global_subtitles.get("enabled", False))
        self.global_override_checkbox(area).pack(anchor="w", pady=(8, 0))
        self.subtitle_status = self.label(area, "", color=self.colors.accent)
        self.subtitle_status.configure(wraplength=680, justify="left")
        self.subtitle_status.pack(anchor="w", pady=(4, 18))
        self.label(area, "Primary dialogue position", bold=True).pack(anchor="w")
        self.subtitle_position = ttk.Combobox(area, values=("Bottom", "Middle", "Top"), width=15,
                                              state="readonly", style="Switcher.TCombobox")
        self.subtitle_position.pack(anchor="w", pady=(4, 16))
        self.label(area, "Dialogue size (%)", bold=True).pack(anchor="w")
        self.subtitle_size = self.appearance.make(tk.Scale, area, from_=50, to=250, resolution=5, orient="horizontal",
                                      length=260, bg=self.colors.bg, fg=self.colors.text)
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
                               style="App.TCheckbutton", command=lambda: self.toggle_preset_override(parent))

    def toggle_preset_override(self, parent=None):
        try:
            self.store.configure_switcher(preset_override=self.preset_override.get())
        except OSError as error:
            self.preset_override.set(self.store.preset_override)
            owner = self.root if WINDOWS or parent is None else parent.winfo_toplevel()
            messagebox.showerror("Could not save preset override", str(error), parent=owner)
            return
        self.cancel_choice()
        # Reevaluate the current show on the next fresh playback observation.
        self.preset_context = None
        self.live_query = None
        self.poll_live()

    def global_override_checkbox(self, parent, label="Global Override"):
        return ttk.Checkbutton(parent, text=label, variable=self.global_override,
                               style="App.TCheckbutton", command=lambda: self.toggle_global_subtitles(parent))

    def toggle_global_subtitles(self, parent=None):
        settings = self.store.global_subtitles.get("settings") or self.subtitle_controls()
        try:
            self.store.configure_global_subtitles(self.global_override.get(), settings)
        except OSError as error:
            owner = self.root if WINDOWS or parent is None else parent.winfo_toplevel()
            messagebox.showerror("Could not save global override", str(error), parent=owner)
        self.refresh_subtitles()
        self.poll_live()

    def check_playback(self, kind, check, complete):
        # A pipe read can stall for over a second. Deliver the result on Tk's thread.
        if kind in self.checks:
            return
        pids = frozenset(self.pids)
        task = self.playback_checks.submit(check, pids)

        def finish():
            if not task.done():
                self.checks[kind] = task, self.root.after(35, finish)
                return
            self.checks.pop(kind, None)
            try:
                complete(task.result() if pids == self.pids else None)
            except (OSError, ValueError) as error:
                self.error = str(error)
                self.update_status()

        self.checks[kind] = task, self.root.after(35, finish)

    def save_subtitles(self, reset=False):
        global_mode = self.store.global_subtitles.get("enabled", False)
        show, source = self.playing_show, self.playing_locator
        settings = self.subtitle_controls()
        previous = self.store.subtitles.get(show[0]) if show else None

        def save(locator):
            try:
                if global_mode:
                    self.store.configure_global_subtitles(True, settings)
                elif (show and show == self.playing_show and source and source == locator
                      and previous == self.store.subtitles.get(show[0])
                      and not self.store.global_subtitles.get("enabled")):
                    self.store.save_subtitles(show[0], None if reset else settings)
                else:
                    self.error = "Playback changed. Check the current show and apply subtitles again."
                    return
            except OSError as error:
                messagebox.showerror("Could not save subtitles", str(error), parent=self.root)
                return
            self.error = ""
            self.poll_live()
            self.refresh_subtitles()

        if global_mode:
            save(None)
        else:
            self.check_playback("subtitles", self.player.current_locator, save)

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
                             highlightbackground=self.colors.input_border, highlightcolor=self.colors.focus)
            entry.pack(fill="x", ipady=3)
            entry.bind("<FocusOut>", self.commit_deband_fields, add="+")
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
            foreground = colors.alternate_text if index % 2 else colors.text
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
            messagebox.showerror("Could not save default preset", str(error), parent=self.root)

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
            selected = "Accent.TButton" if key == "Per-Show Settings" else "Navigation.Accent.TButton"
            self.navigation[key].configure(style=selected if key == name else "TButton")
        self.page = name
        self.viewport.home()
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
            messagebox.showerror("Could not save favorite", str(error), parent=self.root)

    def set_shortcuts(self, enabled):
        try:
            self.store.configure_switcher(shortcuts=enabled)
            self.sync_shortcuts()
        except OSError as error:
            messagebox.showerror("Could not save shortcut preference", str(error), parent=self.switcher.window)
        self.update_status()

    def set_comparison_preset(self, side, row):
        try:
            presets = self.document["presets"]
            self.store.set_comparison_preset(side, presets[row] if 0 <= row < len(presets) else None)
            self.comparison_rows = self.store.comparison_rows(presets)
            self.sync_shortcuts()
        except OSError as error:
            messagebox.showerror("Could not save comparison preset", str(error), parent=self.switcher.window)
        self.update_status()

    def set_comparison_key(self, key):
        try:
            self.store.configure_switcher(comparison_key=key.saved() if key else None)
        except OSError as error:
            messagebox.showerror("Could not save comparison key", str(error), parent=self.switcher.window)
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
        if (not self.fixture and self.shortcut_video_active and self.pids
                and (self.switcher is None or self.switcher.key_recorder is None)):
            if self.store.shortcuts_enabled:
                requested.update({slot: (MOD_CONTROL | MOD_SHIFT, favorite_key(slot)) for slot in self.favorite_rows})
            key = self.comparison_shortcut
            if key and self.comparison_target(None):
                requested[COMPARISON_HOTKEY] = (key.modifiers, key.key)
        try:
            if requested and self.hotkeys is None:
                self.hotkeys = PresetHotkeys(self.root.winfo_id() if WINDOWS else self.root)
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
        if "shortcut" in self.checks:
            return
        events = self.hotkeys.take_events()
        if not events:
            return
        try:
            self.pids = self.find_plezy()
        except OSError:
            self.pids = set()
        registered = self.hotkeys.requested.copy()
        self.check_playback("shortcut", self.player.confirm_video,
                            lambda active: self.apply_shortcuts(active, events, registered))

    def apply_shortcuts(self, active, events, registered):
        if not active or not self.pids:
            self.shortcut_video_active = False
            self.sync_shortcuts()
            return
        for slot in events:
            if slot not in self.hotkeys.registered or registered.get(slot) != self.hotkeys.requested.get(slot):
                continue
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
        answer = messagebox.askyesnocancel("Unsaved edits", "Save the edits to this configuration?", parent=self.root)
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

    def cancel_choice(self):
        self.pending_show_choice = None
        if pending := self.checks.pop("preset", None):
            task, job = pending
            task.cancel()
            self.root.after_cancel(job)

    def commit(self, after, name, renamed_row=None, remember_row=None):
        self.store.stage(self.document, after, name, renamed_row)
        if remember_row is not None:
            self.cancel_choice()
            self.live_query = None
            if not self.store.preset_override and self.pids and self.player.enabled(after["active"]):
                reference = preset_reference(after["presets"][remember_row])
                observed, show = self.playing_locator, self.playing_show

                def remember(locator):
                    if not locator or self.store.preset_override:
                        return
                    if observed and observed != locator:
                        self.error = "Playback changed. Select the preset again to remember it for this show."
                        return
                    row = preset_row(self.document["presets"], reference)
                    if row is not None and show and locator == observed:
                        self.store.set_show_preset(show[0], self.document["presets"][row])
                    else:
                        # Let the background playback poll resolve the series from the cache.
                        self.pending_show_choice = locator, reference
                    self.live_query = None

                self.check_playback("preset", self.player.current_locator, remember)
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
            messagebox.showerror("Could not save", str(error), parent=self.root)
            return False

    def delete(self):
        if not isinstance(self.row, int):
            return
        row = self.row
        snapshot = copy.deepcopy(self.document)
        name = snapshot["presets"][row]["name"]
        active = row == self.active_index()
        message = f"Delete “{name}”?"
        if self.dirty():
            message += "\n\nThis will discard unsaved edits to the preset."
        if active:
            message += "\n\nIts settings will stay selected as the current configuration."
        if not messagebox.askyesno("Delete preset", message, parent=self.root):
            return
        if self.row != row or self.document != snapshot or (row == self.active_index()) != active:
            messagebox.showinfo("Preset changed", "Review the current selection and try again.", parent=self.root)
            return
        after = snapshot
        del after["presets"][row]
        try:
            self.commit(after, "" if active else self.store.selected_name)
            self.show(self.active_index())
            self.update_status()
        except (OSError, ValueError) as error:
            messagebox.showerror("Could not delete", str(error), parent=self.root)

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
            messagebox.showerror("Could not change Live playback", str(error), parent=self.root)

    def reload(self):
        if not self.leave_draft():
            return
        pending = self.store.pending
        if pending and not messagebox.askyesno(
            "Discard queued changes", "Discard the changes queued by this editor and reload Plezy’s saved settings?",
            parent=self.root,
        ):
            return
        try:
            if self.store.pending != pending:
                raise ValueError("The queued edits changed. Review them before reloading.")
            if self.store.pending:
                self.store.discard()
            else:
                self.store.reload()
            self.error = ""
            self.cancel_choice()
            self.document = self.store.current
            self.show(self.active_index())
            self.poll_live()
            self.update_status()
        except (OSError, ValueError) as error:
            messagebox.showerror("Could not reload", str(error), parent=self.root)

    def save_launch_option(self, option):
        value = self.launch_vars[option]
        try:
            self.store.configure_launch(option, value.get())
        except OSError as error:
            value.set(self.store.launch_options.get(option, False))
            messagebox.showerror("Could not save launch option", str(error), parent=self.root)

    def startup(self):
        if not self.fixture and self.store.launch_options.get("auto_launch"):
            self.open_plezy(automatic=True)
        self.tick()

    def apply_launch_options(self, new_player):
        options = self.store.launch_options
        if new_player and options.get("start_tailshots"):
            if WINDOWS or self.fixture or self.executable.matches_profile(self.pids):
                self.screenshots.start_watching(automatic=True)
            else:
                self.screenshots.set_status("Could not match the running player to this profile. "
                                            "Check the folder before starting manually.", "warn")
        # Playback polling continues inside Tk's modal event loop. Wait to
        # change windows until the user has answered the current dialog.
        self.launch_windows_pending = bool(active_dialog(self.root))
        if self.launch_windows_pending:
            return
        if options.get("open_switcher"):
            self.open_switcher()
        if options.get("minimize_editor") and self.root.state() != "iconic":
            self.root.iconify()

    def open_plezy(self, parent=None, *, automatic=False):
        if self.fixture:
            return
        parent = parent if parent is not None else self.root
        try:
            self.pids = self.find_plezy()
            if self.restart_deadline is not None or (automatic and self.pids):
                return
            if not self.executable.is_file():
                raise OSError("Plezy.exe could not be found in its default installation folder." if WINDOWS
                              else "Install Plezy or set JAM_PLEZY_EXECUTABLE to its launcher. See the manual.")
            if self.pids:
                targets = frozenset(self.pids)
                question = ("Restart Plezy now? Any current playback will close." if WINDOWS else
                            "Restart Plezy? After choosing Yes, close Plezy yourself within one minute. "
                            "Companion will save queued changes and reopen Plezy.")
                if messagebox.askyesno("Restart Plezy", question, parent=parent):
                    if targets != self.find_plezy() or self.restart_deadline is not None:
                        raise OSError("The player changed. Check playback and try again.")
                    request_close(targets)
                    self.restart_deadline = time.monotonic() + (12 if WINDOWS else 60)
                return
            self.flush()
            if self.store.pending:
                raise OSError(self.error or "Queued changes could not be saved.")
            self.pids = {launch(self.executable)}
        except OSError as error:
            action = "restart" if self.pids else "launch"
            messagebox.showerror(f"Could not {action} Plezy", str(error), parent=parent)
        finally:
            self.update_status()

    def poll_live(self):
        override = self.store.global_subtitles
        global_settings = override.get("settings") if override.get("enabled") else None
        query = (frozenset(self.pids), self.store.disk["active"], self.document["active"], self.store.subtitles, global_settings)
        if query != self.live_query:
            self.live_status = ("applying", ())
        if self.live_task is not None and self.live_task.done():
            task, self.live_task = self.live_task, None
            if query == self.live_query:
                try:
                    self.live_status, locator, show, active = task.result()
                except Exception:
                    self.live_status, locator, show, active = ("waiting", ()), None, None, False
                    self.error = "Playback could not be checked. Reload to retry."
                if active != self.shortcut_video_active:
                    self.shortcut_video_active = active
                    self.sync_shortcuts()
                self.observe_show(locator if active else None, show if active else None)
        if self.live_task is None:
            self.live_query = (query[0], query[1], self.document["active"], self.store.subtitles, global_settings)
            self.live_task = self.pool.submit(self.player.poll, *self.live_query)

    def observe_show(self, locator, show):
        self.playing_locator, self.playing_show = locator, show
        if show:
            self.store.remember_titles({show[0]: show[1]})
        if self.store.preset_override or "preset" in self.checks:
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
                             state="disabled" if restarting or self.fixture else "normal")
        state, failures = self.live_status
        detail = ""
        if self.error:
            status = self.error
        elif self.restart_deadline is not None:
            status = "Restarting Plezy" if WINDOWS else "Close Plezy now to complete the restart"
        elif enabled != configured:
            status = "Live switching setup pending"
            detail = "Use Launch Plezy to restart once and apply this change."
        elif not WINDOWS and os.environ.get("XDG_SESSION_TYPE") == "x11" and self.pids and state != "live":
            status = "Plezy is open"
            detail = "Plezy 2.26 needs Wayland for video. You can still edit and save presets here."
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
        role = "information"
        if self.error:
            role = "error"
        elif state == "partial":
            role = "warn"
        elif state == "live":
            role = "success"
        self.appearance.configure_status(self.connection, status, role, panel=True)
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
            if not self.pids:
                self.launch_windows_pending = False
            else:
                new_player = self.pids.isdisjoint(previous_pids)
                if new_player or self.launch_windows_pending:
                    self.apply_launch_options(new_player)
            saved = self.flush()
            if self.document != (self.store.pending["after"] if self.store.pending else self.store.disk):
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
        finally:
            if not self.closing:
                self.tick_job = self.root.after(250 if self.pids else 750, self.tick)
        self.update_status()

    def close(self):
        if self.closing:
            return
        if self.close_job is not None:
            self.root.after_cancel(self.close_job)
            self.close_job = None
        if "subtitles" in self.checks or "preset" in self.checks:
            self.close_job = self.root.after(75, self.close)
            return
        if self.leave_draft():
            self.closing = True
            if self.root.state() == "normal" and self.root.winfo_ismapped():
                root = self.root
                bounds = [root.winfo_x(), root.winfo_y(), root.winfo_width(), root.winfo_height()]
                if self.store.local.get("window") != bounds:
                    try:
                        self.store.save_window(bounds)
                    except OSError:
                        messagebox.showerror("Window position not saved",
                                             "Your previous window position was kept.", parent=root)
            self.show_library.close()
            self.screenshots.close()
            if self.switcher:
                self.switcher.flush_opacity()
            for task, job in self.checks.values():
                task.cancel()
                self.root.after_cancel(job)
            for job in (self.shortcut_job, self.tick_job, self.appearance_job):
                if job is not None:
                    self.root.after_cancel(job)
            if self.hotkeys:
                self.hotkeys.close()
            self.playback_checks.shutdown(wait=False, cancel_futures=True)
            self.player.cancelled = True
            self.pool.submit(self.player.disconnect)
            self.pool.shutdown(wait=False)
            self.appearance_notifications.close()
            self.appearance.close()
            self.root.destroy()


def main():
    root = tk.Tk() if WINDOWS else tk.Tk(className="JamPlezyCompanion")
    root.withdraw()
    instance = None
    try:
        fixture = sys.argv[1:2] == ["--fixture"]
        if len(sys.argv) > 1 and not fixture:
            raise ValueError("Unrecognized launch options. Open the JAM Plezy Companion launcher directly.")
        if fixture:
            if len(sys.argv) != 4:
                raise ValueError("Provide separate test preferences and journal paths.")
            preferences, journal = (Path(arg).resolve() for arg in sys.argv[2:])
            if journal == preferences:
                raise ValueError("Use different files for the test preferences and journal.")
            exe = None
            find_plezy = set
        elif not WINDOWS:
            from linux_player import discover
            profile = discover(root)
            if profile is None:
                root.destroy()
                return
            preferences, journal, exe = profile
            find_plezy = plezy_pids
        else:
            local = Path(os.environ["LOCALAPPDATA"])
            preferences = Path(os.environ["APPDATA"]) / "com.edde746" / "Plezy" / "shared_preferences.json"
            journal = local / "Plezy MPV Preset Editor" / "changes.json"
            exe = local / "Programs" / "Plezy" / "plezy.exe"
            if not exe.is_file() and os.environ.get("ProgramFiles"):
                exe = Path(os.environ["ProgramFiles"]) / "Plezy" / "plezy.exe"
            find_plezy = plezy_pids
        instance = single_instance(journal if fixture else None)
        if not instance:
            messagebox.showinfo(APP_NAME, f"{APP_NAME} is already open.", parent=root)
            root.destroy()
            return
        store = Store(preferences, journal, find_plezy)
        editor = Editor(root, store, exe, fixture=fixture)

        if not WINDOWS and not fixture:
            from linux_desktop import listen
            listen(instance, editor)

        def report_error(kind, _error, _traceback):
            editor.error = f"Unexpected {kind.__name__}. Check your changes before retrying."
            editor.appearance.configure_status(editor.connection, editor.error, "error", panel=True)

        root.report_callback_exception = report_error
        root.deiconify()
        root.mainloop()
    except (OSError, ValueError, KeyError, tk.TclError) as error:
        if isinstance(error, FileNotFoundError):
            detail = "Open Plezy once under this account, then close it and try again."
        elif isinstance(error, ValueError):
            detail = str(error)
        else:
            detail = "Check access to your profile, Python with Tk, and the extracted App folder."
        messagebox.showerror(APP_NAME, detail, parent=root)
        root.destroy()
    finally:
        if instance:
            close_handle(instance)


if __name__ == "__main__":
    main()
