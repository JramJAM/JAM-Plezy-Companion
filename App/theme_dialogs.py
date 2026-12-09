"""Use Windows prompts in System Default and palette-aware prompts for named themes."""
import tkinter as tk
from tkinter import messagebox, ttk


def prompt(kind, title, message, parent):
    app = getattr(parent._root(), "appearance", None)
    if not app or not app.palette:
        return getattr(messagebox, kind)(title, message, parent=parent)
    colors = app.colors
    owner = parent.winfo_toplevel()
    veil = app.make(tk.Toplevel, owner, bg=colors.overlay, takefocus=False)
    veil.withdraw()
    veil.overrideredirect(True)
    veil.transient(owner)
    window = app.make(tk.Toplevel, owner, bg=colors.elevated)
    window.withdraw()
    window.title(title)
    window.transient(owner)
    window.resizable(False, False)
    body = app.make(tk.Label, window, text=message, wraplength=440, justify="left",
                    font=app.typeface(), bg=colors.elevated, fg=colors.text)
    body.pack(fill="x", padx=20, pady=(18, 12))
    actions = app.make(tk.Frame, window, bg=colors.elevated)
    actions.pack(anchor="e", padx=16, pady=(0, 14))
    options = [("OK", "ok")] if kind == "showerror" else [("Yes", True), ("No", False)]
    if kind == "askyesnocancel":
        options.append(("Cancel", None))
    result = options[-1][1]

    def finish(value):
        nonlocal result
        result = value
        window.destroy()

    for label, value in options:
        button = ttk.Button(actions, text=label, command=lambda v=value: finish(v))
        button.pack(side="left", padx=3)
        button.bind("<Return>", lambda _, b=button: b.invoke())
    window.bind("<Escape>", lambda _: finish(options[-1][1]))

    def update_backdrop(_=None):
        opacity = app.colors.overlay_opacity
        if opacity and owner.winfo_viewable():
            veil.geometry(f"{owner.winfo_width()}x{owner.winfo_height()}+{owner.winfo_rootx()}+{owner.winfo_rooty()}")
            veil.attributes("-alpha", opacity)
            veil.deiconify()
            window.lift(veil)
        else:
            veil.withdraw()

    window.bind("<<AppearanceChanged>>", update_backdrop)
    # Owner bindings also receive changes from descendants. Move only for the owner.
    def owner_moved(event):
        if event.widget is owner:
            update_backdrop()

    owner_binding = owner.bind("<Configure>", owner_moved, add="+")
    window.update_idletasks()
    x = owner.winfo_rootx() + (owner.winfo_width() - window.winfo_reqwidth()) // 2
    y = owner.winfo_rooty() + (owner.winfo_height() - window.winfo_reqheight()) // 2
    window.geometry(f"+{max(0, x)}+{max(0, y)}")
    previous = owner.grab_current()
    focus = owner.focus_get()
    update_backdrop()
    window.deiconify()
    window.wait_visibility()
    window.grab_set()
    actions.winfo_children()[0].focus_set()
    owner.wait_window(window)
    owner.unbind("<Configure>", owner_binding)
    veil.destroy()
    if previous and previous.winfo_exists():
        previous.grab_set()
    if focus and focus.winfo_exists():
        focus.focus_set()
    return result


def showerror(title, message, *, parent):
    return prompt("showerror", title, message, parent)


def askyesno(title, message, *, parent):
    return prompt("askyesno", title, message, parent)


def askyesnocancel(title, message, *, parent):
    return prompt("askyesnocancel", title, message, parent)
