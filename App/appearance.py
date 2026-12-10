"""Adapt Tk's client area and DWM frames to the current Windows user session."""
import ctypes as c
from ctypes import wintypes as w
from dataclasses import dataclass, replace
import uuid
import weakref
import winreg
import tkinter as tk
from tkinter import font, ttk
from theme_library import SYSTEM, ThemeLibrary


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


def module_alternate_surface(surface, alternate, text):
    # Keep the supplied swatch when it already distinguishes adjacent cards.
    candidate = alternate
    for percent in range(1, 101):
        if contrast(surface, candidate) >= 1.25:
            break
        candidate = blend(alternate, text, percent / 100)
    return candidate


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
    return Resources(dark, bool(hc.flags & 1), bool(setting(personalize, "EnableTransparency", 1)),
                     setting("Accessibility", "TextScaleFactor", 100), bg, fg,
                     tuple(winrt.get(i, system[4]) for i in (5, 6, 7, 8, 4, 3, 2)), system)


class Color(str):
    """Keep the resource role even when contrast themes assign identical RGB values."""
    def __new__(cls, role, value):
        obj = super().__new__(cls, value)
        obj.role = role
        return obj


class Colors:
    def __init__(self, resources, palette=None):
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
        values.update(focus=values["accent"], strong=values["border"], elevated=values["panel"],
                      pressed=values["button"], success=values["accent"], error=values["warn"],
                      information=values["accent"], secondary=values["muted"], detail=values["accent"])
        values.update(sidebar_text=values["caption"], sidebar_focus=values["focus"],
                      selected_border=values["focus"], input_text=values["text"], input_border=values["strong"],
                      hover_text=values["button_text"], pressed_text=values["button_text"],
                      secondary_button=values["panel"], secondary_button_text=values["caption"], overlay=values["bg"])
        self.overlay_opacity = 0
        values.update(module_row=values["bg"], module_alternate=values["alternate_row"])
        if palette and not resources.high_contrast:
            values.update(palette["colors"])
            values["module_row"] = values["panel"]
            values["module_alternate"] = module_alternate_surface(values["panel"], values["alternate_row"], values["text"])
            if resources.transparent:
                self.overlay_opacity = palette["treatments"]["scrimOpacity"]
        for role in ("text", "muted", "accent", "warn", "error", "success", "information"):
            values["panel_" + role] = caption if resources.high_contrast else values[role]
        for role, value in values.items():
            setattr(self, role, Color(role, value))

    def row_background(self, index):
        return self.alternate_row if index % 2 else self.bg


class Appearance:
    def __init__(self, root, choice=SYSTEM):
        self.root = root
        self.winrt = WinRTColors()
        self.library = ThemeLibrary()
        self.system = read_resources(self.winrt)
        self.choice = choice if self.library.resolve(choice, self.system.dark) else SYSTEM
        self.dark_override = None
        self.resources, self.palette = self.resolve(self.system)
        self.colors = Colors(self.resources, self.palette)
        self.bindings = weakref.WeakKeyDictionary()
        self.fonts = {}
        root.bind_all("<Map>", self.on_map, add="+")

    def configure_styles(self):
        root = self.root
        style = ttk.Style(root)
        res = self.resources
        # Keep control metrics identical while applying the Windows palette in either mode.
        if style.theme_use() != "clam":
            style.theme_use("clam")
        colors = self.colors
        style.configure(".", font=self.typeface(), background=colors.panel,
                        foreground=colors.caption, fieldbackground=colors.input, troughcolor=colors.bg,
                        bordercolor=colors.border, lightcolor=colors.panel, darkcolor=colors.border,
                        selectbackground=colors.select, selectforeground=colors.selected,
                        focuscolor=colors.focus, arrowcolor=colors.text)
        style.map(".", foreground=[("disabled", colors.disabled)],
                  background=[("disabled", colors.panel), ("active", colors.panel)],
                  selectbackground=[("!focus", colors.select)], selectforeground=[("!focus", colors.selected)])
        style.configure("TEntry", bordercolor=colors.input_border)
        style.map("TEntry", lightcolor=[("focus", colors.focus)], bordercolor=[("focus", colors.focus)])
        style.map("TCombobox", bordercolor=[("focus", colors.focus)], background=[("active", colors.panel)],
                  arrowcolor=[("disabled", colors.disabled)])
        style.configure("TButton", background=colors.secondary_button, foreground=colors.secondary_button_text, bordercolor=colors.strong,
                        lightcolor=colors.panel, darkcolor=colors.panel, padding=(12, 7), font=self.typeface())
        style.map("TButton", background=[("active", colors.select)], foreground=[("disabled", colors.disabled), ("active", colors.selected)])
        style.map("TButton", lightcolor=[("pressed", colors.panel)], darkcolor=[("pressed", colors.border)],
                  bordercolor=[("focus", colors.focus)])
        style.configure("Mode.TButton", font=("Segoe UI Symbol", round(16 * res.scale / 100)),
                        padding=(6, 2), anchor="center")
        style.configure("Accent.TButton", background=colors.button, foreground=colors.button_text,
                        lightcolor=colors.button, darkcolor=colors.button, bordercolor=colors.strong)
        style.map("Accent.TButton", background=[("disabled", colors.panel), ("pressed", colors.pressed), ("active", colors.hover)],
                  foreground=[("disabled", colors.disabled), ("pressed", colors.pressed_text),
                              ("active", colors.hover_text), ("!disabled", colors.button_text)])
        style.configure("App.TCheckbutton", background=colors.bg, foreground=colors.text, font=self.typeface())
        style.map("App.TCheckbutton", background=[("active", colors.bg)])
        style.configure("TCombobox", foreground=colors.input_text, fieldbackground=colors.input, background=colors.panel,
                        bordercolor=colors.input_border, arrowcolor=colors.muted, lightcolor=colors.border, darkcolor=colors.border, padding=3)
        style.map("TCombobox", foreground=[("disabled", colors.disabled), ("readonly", colors.input_text)], fieldbackground=[("readonly", colors.input)],
                  selectbackground=[("readonly", colors.input)], selectforeground=[("readonly", colors.input_text)])
        style.configure("Treeview", rowheight=self.typeface().metrics("linespace") + 6)
        style.configure("TCheckbutton", indicatorbackground=colors.input, indicatorforeground=colors.text)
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
            style.configure(scrollbar, background=colors.border, troughcolor=colors.input, bordercolor=colors.input,
                            lightcolor=colors.border, darkcolor=colors.border, arrowcolor=colors.muted, arrowsize=10)
            style.map(scrollbar, background=[("pressed", colors.select), ("active", colors.muted)])

        style.configure("Sidebar.TCheckbutton", background=colors.sidebar, foreground=colors.sidebar_text,
                        focuscolor=colors.sidebar_focus, font=self.typeface())
        style.map("Sidebar.TCheckbutton", background=[("active", colors.sidebar)])
        style.configure("Deband.TCheckbutton", background=colors.panel, foreground=colors.caption, font=self.typeface())
        style.map("Deband.TCheckbutton", background=[("active", colors.panel)])
        style.configure("TEntry", foreground=colors.input_text, fieldbackground=colors.input, insertcolor=colors.input_text)
        style.configure("Treeview", background=colors.input, fieldbackground=colors.input, foreground=colors.text)
        style.map("Treeview", background=[("selected", colors.select)], foreground=[("selected", colors.selected)])
        style.configure("Treeview.Heading", foreground=colors.caption, background=colors.panel, font=self.typeface(bold=True))
        style.map("Treeview.Heading", background=[("active", colors.select)], foreground=[("active", colors.selected)])

    def make(self, factory, parent, **options):
        colors = self.colors
        if factory in (tk.Scale, tk.Text, tk.Entry, tk.Listbox):
            options.setdefault("font", self.typeface())
            options.setdefault("highlightcolor", colors.focus)
            options.setdefault("highlightbackground", colors.strong)
        if factory in (tk.Text, tk.Entry, tk.Listbox):
            options.setdefault("selectbackground", colors.select)
            options.setdefault("selectforeground", colors.selected)
        if factory is tk.Scale:
            options.setdefault("troughcolor", colors.border)
            options.setdefault("activebackground", colors.accent)
        if factory is tk.Entry:
            options.setdefault("disabledforeground", colors.disabled)
            options.setdefault("disabledbackground", colors.panel)
        widget = factory(parent, **options)
        self.track(widget, options)
        return widget

    def track(self, widget, options):
        roles = {key: value.role for key, value in options.items() if isinstance(value, Color)}
        surface = roles.get("bg") or self.bindings.get(widget, {}).get("bg")
        if surface in ("panel", "alternate_row", "module_alternate") and roles.get("fg") in ("text", "muted", "accent", "warn", "error", "success", "information"):
            roles["fg"] = "panel_" + roles["fg"]
            widget.configure(fg=getattr(self.colors, roles["fg"]))
        if roles:
            self.bindings.setdefault(widget, {}).update(roles)

    def configure(self, widget, **options):
        widget.configure(**options)
        self.track(widget, options)

    def close(self):
        self.winrt.close()

    def typeface(self, size=10, bold=False, fixed=False):
        key = size, bold, fixed
        if key not in self.fonts:
            self.fonts[key] = font.Font(root=self.root)
            self.update_font(key, self.fonts[key])
        return self.fonts[key]

    def update_font(self, key, target):
        size, bold, fixed = key
        native = font.nametofont("TkFixedFont" if fixed else "TkMenuFont", root=self.root)
        target.configure(family=native.actual("family"), size=max(1, round(size * self.resources.scale / 100)),
                         weight="bold" if bold else "normal")

    def resolve(self, resources):
        palette = self.library.resolve(self.choice, resources.dark)
        if palette and not resources.high_contrast:
            return replace(resources, dark=palette["appearance"] == "dark"), palette
        if resources.dark == self.dark_override:
            self.dark_override = None
        elif self.dark_override is not None and not resources.high_contrast:
            resources = replace(resources, dark=self.dark_override, background=resources.foreground,
                                foreground=resources.background)
        return resources, None

    def refresh(self):
        self.system = read_resources(self.winrt)
        resources, palette = self.resolve(self.system)
        previous = self.resources
        self.resources = resources
        if palette is self.palette and (resources == previous or
                (palette and (resources.scale, resources.transparent) == (previous.scale, previous.transparent))):
            return False
        self.palette = palette
        self.colors = Colors(resources, palette)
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
            # Windows 11 caption and caption text. DEFAULT releases an earlier override.
            for attribute, color in ((35, self.colors.sidebar), (36, self.colors.sidebar_text)):
                value = w.DWORD(int.from_bytes(bytes(channels(color)), "little") if self.palette else 0xffffffff)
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
