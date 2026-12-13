"""Apply Windows resources or a bundled theme to Tk widgets and DWM frames."""
import ctypes as c
from ctypes import wintypes as w
from dataclasses import dataclass, replace
import uuid
import weakref
import winreg
import tkinter as tk
from tkinter import font, ttk

from theme_library import TOKENS, load_themes


def setting(path, name, default):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Software\\Microsoft\\" + path) as key:
            return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return default


def rgb(value):
    return "#%02x%02x%02x" % tuple(value)


def channels(color):
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def blend(a, b, amount):
    return rgb(round(x + (y - x) * amount) for x, y in zip(channels(a), channels(b)))


def luminance(color):
    def linear(v):
        n = v / 255
        return n / 12.92 if n <= .04045 else ((n + .055) / 1.055) ** 2.4
    return sum(weight * linear(v) for v, weight in zip(channels(color), (.2126, .7152, .0722)))


def contrast(a, b):
    lo, hi = sorted((luminance(a), luminance(b)))
    return (hi + .05) / (lo + .05)


class WinRTColors:
    """Windows.UI.ViewManagement.UISettings.GetColorValue via its public COM ABI."""
    def __init__(self):
        self.api = c.windll.combase
        self.instance = c.c_void_p()
        self.initialized = self.api.RoInitialize(0) >= 0
        name = "Windows.UI.ViewManagement.UISettings"
        string, obj = c.c_void_p(), c.c_void_p()
        try:
            if self.api.WindowsCreateString(name, len(name), c.byref(string)) < 0:
                return
            if self.api.RoActivateInstance(string, c.byref(obj)) < 0:
                return
            iid = c.create_string_buffer(uuid.UUID("03021be4-5254-4781-8194-5168f7d06d7b").bytes_le)
            self.call(obj, 0, (c.c_void_p, c.POINTER(c.c_void_p)), iid, c.byref(self.instance))
        finally:
            if obj: self.call(obj, 2, ())
            if string: self.api.WindowsDeleteString(string)

    @staticmethod
    def call(obj, index, types, *args):
        table = c.cast(obj, c.POINTER(c.POINTER(c.c_void_p))).contents
        return c.WINFUNCTYPE(c.c_long, c.c_void_p, *types)(table[index])(obj, *args)

    def get(self, role, fallback):
        rgba = (c.c_ubyte * 4)()
        if self.instance and self.call(self.instance, 6, (c.c_int, c.c_void_p), role, rgba) >= 0:
            return rgb(rgba[1:])  # Windows.UI.Color is A,R,G,B.
        return fallback

    def close(self):
        if self.instance:
            self.call(self.instance, 2, ())
            self.instance = None
        if self.initialized:
            self.api.RoUninitialize()
            self.initialized = False


class HighContrast(c.Structure):
    _fields_ = [("size", w.UINT), ("flags", w.DWORD), ("scheme", w.LPWSTR)]


class WindowsAppearanceNotifications:
    """Coalesce Windows personalization broadcasts on Tk's own UI thread."""
    callback_type = c.WINFUNCTYPE(c.c_ssize_t, w.HWND, w.UINT, c.c_size_t, c.c_ssize_t,
                                  c.c_size_t, c.c_size_t)

    def __init__(self, root, refresh):
        self.root = root
        self.refresh = refresh
        self.hwnd = None
        self.pending = None
        self.proc = self.callback_type(self.dispatch)
        self.controls = c.windll.comctl32
        self.controls.DefSubclassProc.restype = c.c_ssize_t
        self.controls.DefSubclassProc.argtypes = (w.HWND, w.UINT, c.c_size_t, c.c_ssize_t)
        root.bind("<Map>", self.attach, add="+")

    def attach(self, event):
        if event.widget is self.root and not self.hwnd:
            c.windll.user32.GetAncestor.restype = w.HWND
            hwnd = w.HWND(c.windll.user32.GetAncestor(w.HWND(self.root.winfo_id()), 2))
            if hwnd and self.controls.SetWindowSubclass(hwnd, self.proc, 1, 0):
                self.hwnd = hwnd

    def dispatch(self, hwnd, message, wp, lp, subclass, data):
        # WM_SYSCOLORCHANGE, WM_SETTINGCHANGE, WM_THEMECHANGED, WM_DWMCOLORIZATIONCOLORCHANGED.
        if message in (0x15, 0x1a, 0x031a, 0x0320) and self.pending is None:
            self.pending = self.root.after_idle(self.deliver)
        if message == 0x82:  # WM_NCDESTROY
            self.controls.RemoveWindowSubclass(w.HWND(hwnd), self.proc, 1)
            self.hwnd = None
        return self.controls.DefSubclassProc(hwnd, message, wp, lp)

    def deliver(self):
        self.pending = None
        self.refresh()

    def close(self):
        if self.hwnd:
            self.controls.RemoveWindowSubclass(self.hwnd, self.proc, 1)
            self.hwnd = None
        if self.pending is not None:
            self.root.after_cancel(self.pending)
            self.pending = None


@dataclass(frozen=True)
class Resources:
    dark: bool
    high_contrast: bool
    transparent: bool
    scale: int
    background: str
    foreground: str
    accents: tuple
    system: tuple


def read_resources(winrt):
    indices = (5, 8, 15, 18, 13, 14, 17, 16)  # window, text, face, button text, selection, selected text, gray, shadow
    def system_color(index):
        value = c.windll.user32.GetSysColor(index)
        return rgb((value & 255, (value >> 8) & 255, (value >> 16) & 255))
    system = tuple(map(system_color, indices))
    hc = HighContrast()
    hc.size = c.sizeof(hc)
    c.windll.user32.SystemParametersInfoW(0x42, hc.size, c.byref(hc), 0)
    personalize = r"Windows\CurrentVersion\Themes\Personalize"
    bg, fg = winrt.get(0, None), winrt.get(1, None)
    if bg and fg:
        dark = luminance(bg) < luminance(fg)
    else:
        dark = not setting(personalize, "AppsUseLightTheme", 1)
        bg, fg = (system[1], system[0]) if dark else system[:2]
    scale = setting("Accessibility", "TextScaleFactor", 100)
    if type(scale) is not int or not 100 <= scale <= 400:
        scale = 100  # Ignore malformed registry values without changing Windows settings.
    return Resources(dark, bool(hc.flags & 1), bool(setting(personalize, "EnableTransparency", 1)),
                     scale, bg, fg,
                     tuple(winrt.get(i, system[4]) for i in (5, 6, 7, 8, 4, 3, 2)), system)


class Color(str):
    """Keep the resource role even when contrast themes assign identical RGB values."""
    def __new__(cls, role, value):
        obj = super().__new__(cls, value)
        obj.role = role
        return obj


class Colors:
    def __init__(self, resources, theme=None):
        custom = theme is not None and not resources.high_contrast
        if custom:
            values = {role: theme.roles[token] for role, token in TOKENS.items()}
            values.update(caption=values["text"], row=values["panel"])
        else:
            values = self.windows_values(resources)
        self.overlay_opacity = theme.scrim_opacity if custom and resources.transparent else 0
        for role in ("text", "muted", "accent", "warn", "error", "success", "information"):
            values["panel_" + role] = values["caption"] if resources.high_contrast else values[role]
        for role in ("warn", "error", "success", "information"):
            if not custom:
                values[role + "_bg"] = values["bg"]
            values["panel_" + role + "_bg"] = values[role + "_bg"] if custom else values["panel"]
        values["alternate_text"] = values["panel_text"]

        def readable(foreground, surface, fallback, minimum=4.5):
            if contrast(values[foreground], values[surface]) >= minimum:
                return values[foreground]
            return values[fallback]

        # Controls must stay distinguishable even when Windows supplies a very
        # light accent or a contrast theme gives borders and backgrounds the same color.
        values["slider_hover"] = readable("alternate_row" if custom else "accent", "strong", "bg", 3)
        values["opacity_hover"] = readable("select", "bg", "text", 3)
        values["scroll_hover"] = readable("select", "input", "input_text", 3)
        values["scroll_pressed"] = readable("pressed", "input", "input_text", 3)
        values["sidebar_disabled"] = readable("disabled", "sidebar", "sidebar_text")
        values["input_disabled"] = readable("disabled", "input", "input_text")
        values["panel_disabled"] = readable("disabled", "panel", "caption")
        # Some schemes deliberately give adjacent surfaces the same swatch.
        values["alternate_border"] = (values["strong"] if values["alternate_row"] == values["row"]
                                      else values["border"])
        for role, value in values.items():
            setattr(self, role, Color(role, value))

    @staticmethod
    def windows_values(resources):
        bg, text = resources.background, resources.foreground
        window, ink, face, caption, highlight, selected, gray, border = resources.system
        if resources.high_contrast:
            values = dict(bg=window, sidebar=face, panel=face, alternate_row=face, input=window, text=ink, muted=ink, accent=ink,
                          button=highlight, button_text=selected, select=highlight, selected=selected,
                          border=border, warn=ink, disabled=gray, hover=highlight, caption=caption)
        else:
            panel = blend(bg, text, .075)
            alternate_row = blend(bg, text, .20)
            accents = resources.accents
            accent = next((a for a in accents if all(contrast(a, surface) >= 4.5
                                                     for surface in (bg, panel, alternate_row))), text)
            button = accents[0]
            button_text = max((bg, text), key=lambda x: contrast(x, button))
            values = dict(bg=panel if resources.dark else bg, sidebar=bg if resources.dark else panel,
                          panel=panel, alternate_row=alternate_row, input=blend(bg, text, .035), text=text,
                          muted=blend(bg, text, .76), accent=accent, select=button, selected=button_text,
                          button=button, button_text=button_text, border=blend(bg, text, .45),
                          warn=text, disabled=blend(bg, text, .58), hover=button, caption=text)
        strong = values["border"] if contrast(values["border"], values["input"]) >= 3 else values["text"]
        values.update(focus=values["accent"], strong=strong, pressed=values["button"],
                      success=values["accent"], error=values["warn"], information=values["accent"])
        values.update(sidebar_text=values["caption"], sidebar_focus=values["focus"],
                      input_text=values["text"], input_border=values["strong"],
                      hover_text=values["button_text"], pressed_text=values["button_text"],
                      secondary_button=values["panel"], secondary_button_text=values["caption"])
        values.update(row=values["bg"], elevated=values["panel"], selected_border=values["focus"],
                      overlay=values["bg"], detail=values["accent"], placeholder=values["muted"],
                      link_hover=values["accent"])
        return values

    def row_background(self, index):
        return self.alternate_row if index % 2 else self.row


class Appearance:
    def __init__(self, root, choice=None):
        self.root = root
        self.winrt = WinRTColors()
        self.themes = load_themes()
        self.theme_id = choice if isinstance(choice, str) and choice in self.themes else None
        self.dark_override = None
        self.resources, self.theme = self.resolve()
        self.colors = Colors(self.resources, self.theme)
        self.bindings = weakref.WeakKeyDictionary()
        self.fonts = {}
        root.bind_all("<Map>", self.on_map, add="+")
        self.scale_focus = root.register(self.scale_takes_focus)
        for control in ("TButton", "TCheckbutton"):
            if not root.bind_class(control, "<Return>"):
                root.bind_class(control, "<Return>", self.activate_button)

    @staticmethod
    def activate_button(event):
        # Keep existing widget shortcuts and modified key combinations intact.
        if (isinstance(event.widget, (ttk.Button, ttk.Checkbutton))
                and not event.state & (0x1 | 0x4 | 0x20000) and not event.widget.bind("<Return>")):
            event.widget.invoke()
            return "break"

    def scale_takes_focus(self, name):
        # Classic Tk scales use virtual arrow events that Tab traversal misses.
        widget = self.root.nametowidget(name)
        return widget.winfo_viewable() and widget["state"] != "disabled"

    def configure_styles(self):
        root = self.root
        style = ttk.Style(root)
        res = self.resources
        # Clam lets Tk recolor every control without changing its metrics.
        if style.theme_use() != "clam":
            style.theme_use("clam")
        colors = self.colors
        style.configure(".", font=self.typeface(), background=colors.panel,
                        foreground=colors.caption, fieldbackground=colors.input, troughcolor=colors.bg,
                        bordercolor=colors.border, lightcolor=colors.panel, darkcolor=colors.border,
                        selectbackground=colors.select, selectforeground=colors.selected,
                        focuscolor=colors.focus, arrowcolor=colors.text)
        style.map(".", foreground=[("disabled", colors.panel_disabled)],
                  background=[("disabled", colors.panel), ("active", colors.panel)],
                  selectbackground=[("!focus", colors.select)], selectforeground=[("!focus", colors.selected)])
        style.configure("TEntry", bordercolor=colors.input_border, foreground=colors.input_text,
                        fieldbackground=colors.input, insertcolor=colors.input_text)
        style.map("TEntry", lightcolor=[("focus", colors.focus)], bordercolor=[("focus", colors.focus)],
                  foreground=[("disabled", colors.input_disabled)], fieldbackground=[("disabled", colors.input)],
                  background=[("readonly", colors.input)])
        style.map("TCombobox", bordercolor=[("focus", colors.focus)], background=[("active", colors.panel)],
                  arrowcolor=[("disabled", colors.panel_disabled)])
        style.configure("TButton", background=colors.secondary_button, foreground=colors.secondary_button_text, bordercolor=colors.strong,
                        lightcolor=colors.panel, darkcolor=colors.panel, padding=(12, 7), font=self.typeface())
        style.map("TButton", background=[("disabled", colors.panel), ("pressed", colors.pressed), ("active", colors.select)],
                  foreground=[("disabled", colors.panel_disabled), ("pressed", colors.pressed_text), ("active", colors.selected)],
                  lightcolor=[("pressed", colors.pressed_text)], darkcolor=[("pressed", colors.pressed_text)],
                  bordercolor=[("disabled", colors.border), ("focus", colors.focus)],
                  focuscolor=[("pressed", colors.pressed_text), ("active", colors.selected)])
        style.configure("Mode.TButton", font=("Segoe UI Symbol", round(16 * res.scale / 100)),
                        padding=(6, 2), anchor="center")
        style.configure("Accent.TButton", background=colors.button, foreground=colors.button_text,
                        focuscolor=colors.button_text, lightcolor=colors.button, darkcolor=colors.button,
                        bordercolor=colors.strong)
        style.map("Accent.TButton", background=[("disabled", colors.panel), ("pressed", colors.pressed), ("active", colors.hover)],
                  foreground=[("disabled", colors.panel_disabled), ("pressed", colors.pressed_text),
                              ("active", colors.hover_text), ("!disabled", colors.button_text)],
                  focuscolor=[("pressed", colors.pressed_text), ("active", colors.hover_text)],
                  lightcolor=[("disabled", colors.panel), ("pressed", colors.pressed_text)],
                  darkcolor=[("disabled", colors.panel), ("pressed", colors.pressed_text)],
                  font=[("!disabled", "active", self.typeface(underline=True))] if self.theme else [])
        # The navigation surface can match the primary action exactly.
        style.map("Navigation.Accent.TButton",
                  bordercolor=[("!disabled", colors.sidebar_focus)] if self.theme else [])
        style.configure("Selected.Accent.TButton", bordercolor=colors.selected_border)
        style.configure("App.TCheckbutton", background=colors.bg, foreground=colors.text, font=self.typeface())
        style.map("App.TCheckbutton", background=[("active", colors.bg)])
        line = self.typeface().metrics("linespace")
        style.configure("TCombobox", foreground=colors.input_text, fieldbackground=colors.input, background=colors.panel,
                        bordercolor=colors.input_border, arrowcolor=colors.panel_muted, lightcolor=colors.border,
                        darkcolor=colors.border, padding=3, arrowsize=max(14, round(line * .75)))
        style.map("TCombobox", foreground=[("disabled", colors.input_disabled), ("readonly", colors.input_text)],
                  fieldbackground=[("disabled", colors.input), ("readonly", colors.input)],
                  lightcolor=[("focus", colors.focus)],
                  selectbackground=[("readonly", colors.input)], selectforeground=[("readonly", colors.input_text)])
        style.configure("ComboboxPopdownFrame", background=colors.input, bordercolor=colors.input_border,
                        lightcolor=colors.input, darkcolor=colors.input)
        style.configure("Treeview", rowheight=line + 6)
        style.configure("TCheckbutton", indicatorbackground=colors.input, indicatorforeground=colors.input_text,
                        indicatorsize=max(14, round(line * .75)),
                        upperbordercolor=colors.input_border, lowerbordercolor=colors.input_border)
        style.map("TCheckbutton", indicatorbackground=[("selected", colors.select)],
                  indicatorforeground=[("selected", colors.selected)])
        for pattern in ("*TEntry.font", "*TCombobox.font", "*TCombobox*Listbox.font"):
            root.option_add(pattern, self.typeface())
        root.option_add("*TCombobox*Listbox.background", colors.input)
        root.option_add("*TCombobox*Listbox.foreground", colors.input_text)
        root.option_add("*TCombobox*Listbox.selectBackground", colors.select)
        root.option_add("*TCombobox*Listbox.selectForeground", colors.selected)
        for orientation in ("Vertical", "Horizontal"):
            scrollbar = orientation + ".TScrollbar"
            style.configure(scrollbar, background=colors.strong, troughcolor=colors.input, bordercolor=colors.input,
                            lightcolor=colors.strong, darkcolor=colors.strong, arrowcolor=colors.input,
                            arrowsize=max(14, round(line * .7)))
            style.map(scrollbar, background=[("pressed", colors.scroll_pressed), ("active", colors.scroll_hover)],
                      arrowcolor=[("pressed", colors.input), ("active", colors.input)])

        style.configure("Sidebar.TCheckbutton", background=colors.sidebar, foreground=colors.sidebar_text,
                        focuscolor=colors.sidebar_focus, font=self.typeface(),
                        upperbordercolor=colors.sidebar_focus, lowerbordercolor=colors.sidebar_focus)
        style.map("Sidebar.TCheckbutton", background=[("active", colors.sidebar)],
                  foreground=[("disabled", colors.sidebar_disabled)])
        style.configure("Deband.TCheckbutton", background=colors.panel, foreground=colors.caption, font=self.typeface())
        style.map("Deband.TCheckbutton", background=[("active", colors.panel)])
        style.configure("Treeview", background=colors.row, fieldbackground=colors.row, foreground=colors.text,
                        bordercolor=colors.input_border)
        style.map("Treeview", background=[("selected", colors.select)], foreground=[("selected", colors.selected)],
                  bordercolor=[("focus", colors.focus)], lightcolor=[("focus", colors.focus)])
        style.configure("Treeview.Heading", foreground=colors.caption, background=colors.panel, font=self.typeface(bold=True))
        style.map("Treeview.Heading", background=[("active", colors.select)], foreground=[("active", colors.selected)])

    def make(self, factory, parent, **options):
        colors = self.colors
        if factory in (tk.Scale, tk.Text, tk.Entry, tk.Listbox):
            options.setdefault("font", self.typeface())
            options.setdefault("highlightcolor", colors.focus)
            options["highlightthickness"] = max(2, options.get("highlightthickness", 0))
            options.setdefault("highlightbackground", colors.bg)
        if factory in (tk.Text, tk.Entry, tk.Listbox):
            options.setdefault("selectbackground", colors.select)
            options.setdefault("selectforeground", colors.selected)
        if factory is tk.Scale:
            options.setdefault("takefocus", self.scale_focus)
            if options.get("bg") is colors.accent:  # Opacity uses an accent thumb.
                options.update(troughcolor=colors.bg, activebackground=colors.opacity_hover)
            else:
                options.setdefault("troughcolor", colors.strong)
                options.setdefault("activebackground", colors.slider_hover)
        if factory is tk.Text:
            options.setdefault("inactiveselectbackground", colors.select)
        if factory is tk.Entry:
            options["disabledforeground"] = colors.panel_disabled
            options.setdefault("disabledbackground", colors.panel)
        # Many themes assign the same swatch to both input borders and focus.
        # Trade flat padding for a thicker outline to keep geometry unchanged.
        outline = factory is tk.Entry or (factory is tk.Label and options.get("takefocus"))
        if outline:
            options.update(highlightthickness=1, borderwidth=2)
        widget = factory(parent, **options)
        if outline:
            widget.bind("<FocusIn>", lambda e: e.widget.configure(highlightthickness=3, borderwidth=0), add="+")
            widget.bind("<FocusOut>", lambda e: e.widget.configure(highlightthickness=1, borderwidth=2), add="+")
        self.track(widget, options)
        return widget

    def track(self, widget, options):
        roles = {key: value.role for key, value in options.items() if isinstance(value, Color)}
        surface = roles.get("bg") or self.bindings.get(widget, {}).get("bg")
        if surface in ("panel", "alternate_row") and roles.get("fg") in ("text", "muted", "accent", "warn", "error", "success", "information"):
            roles["fg"] = "panel_" + roles["fg"]
            widget.configure(fg=getattr(self.colors, roles["fg"]))
        if roles:
            self.bindings.setdefault(widget, {}).update(roles)

    def configure(self, widget, **options):
        widget.configure(**options)
        self.track(widget, options)

    def configure_status(self, widget, message, role, *, panel=False):
        token = "panel_" + role if panel else role
        background = self.colors.panel if panel else self.colors.bg
        self.configure(widget, text=message, fg=getattr(self.colors, token),
                       bg=getattr(self.colors, token + "_bg") if message else background)

    def close(self):
        self.winrt.close()

    def typeface(self, size=10, bold=False, fixed=False, underline=False):
        key = size, bold, fixed, underline
        if key not in self.fonts:
            self.fonts[key] = font.Font(root=self.root)
            self.update_font(key, self.fonts[key])
        return self.fonts[key]

    def update_font(self, key, target):
        size, bold, fixed, underline = key
        native = font.nametofont("TkFixedFont" if fixed else "TkMenuFont", root=self.root)
        target.configure(family=native.actual("family"), size=max(1, round(size * self.resources.scale / 100)),
                         weight="bold" if bold else "normal", underline=underline)

    def resolve(self):
        resources = self.system_resources = read_resources(self.winrt)
        theme = self.themes.get(self.theme_id)
        if theme and not resources.high_contrast:
            return replace(resources, dark=theme.dark), theme
        if resources.dark == self.dark_override:
            self.dark_override = None
        elif self.dark_override is not None and not resources.high_contrast:
            resources = replace(resources, dark=self.dark_override, background=resources.foreground,
                                foreground=resources.background)
        return resources, None

    def refresh(self):
        resources, theme = self.resolve()
        previous = self.resources
        if resources == previous and theme is self.theme:
            return False
        self.resources, self.theme = resources, theme
        self.colors = Colors(resources, theme)
        for widget, roles in list(self.bindings.items()):
            if widget.winfo_exists():
                widget.configure(**{key: getattr(self.colors, role) for key, role in roles.items()})
        if resources.scale != previous.scale:
            for key, target in self.fonts.items():
                self.update_font(key, target)
        return True

    def on_map(self, event):
        if isinstance(event.widget, (tk.Tk, tk.Toplevel)):
            self.frame(event.widget)

    def frame(self, window):
        # Tk places a native wrapper HWND around the client HWND.
        get_ancestor = c.windll.user32.GetAncestor
        get_ancestor.restype = w.HWND
        hwnd = get_ancestor(w.HWND(window.winfo_id()), 2)
        if hwnd:
            dark = w.BOOL(self.resources.dark and not self.resources.high_contrast)
            c.windll.dwmapi.DwmSetWindowAttribute(w.HWND(hwnd), 20, c.byref(dark), c.sizeof(dark))
            # Windows 11 caption and text colors. Release overrides in Windows modes.
            for attribute, color in ((35, self.colors.sidebar), (36, self.colors.sidebar_text)):
                value = w.DWORD(int.from_bytes(bytes(channels(color)), "little") if self.theme else 0xffffffff)
                c.windll.dwmapi.DwmSetWindowAttribute(w.HWND(hwnd), attribute, c.byref(value), c.sizeof(value))

    def refresh_windows(self, node):
        if isinstance(node, (tk.Tk, tk.Toplevel)):
            self.frame(node)
            node.event_generate("<<AppearanceChanged>>")
        if isinstance(node, ttk.Combobox):
            popup = str(node) + ".popdown.f.l"
            if node.tk.call("winfo", "exists", popup):
                colors = self.colors
                node.tk.call(popup, "configure", "-background", colors.input, "-foreground", colors.input_text,
                             "-selectbackground", colors.select, "-selectforeground", colors.selected)
        for child in node.winfo_children():
            self.refresh_windows(child)
