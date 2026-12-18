"""Screenshot Organizer controls and worker lifetime."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk

from live import live_options
from organizer import DEFAULT_TEMPLATE, Watcher


def suggested_source(options):
    folder = options.get("screenshot-directory", "~/Pictures")
    if folder.startswith(("~/", "~\\")):
        return str(Path.home() / folder[2:])
    return folder if Path(folder).is_absolute() else ""


class OrganizerView:
    def __init__(self, editor, page):
        self.editor = editor
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.watch = self.job = None
        self.controls = []
        saved = editor.store.organizer
        initial = suggested_source(live_options(editor.document["active"]))
        self.source = tk.StringVar(page, saved.get("source", initial))
        self.destination = tk.StringVar(page, saved.get("destination", ""))
        self.nested = tk.BooleanVar(page, saved.get("nested", False))
        self.build(page)
        if saved.get("enabled"):
            self.start()
        else:
            self.show("Watching is off", "Start watching to save these settings and resume automatically next time.")

    def build(self, page):
        editor = self.editor
        body = editor.appearance.make(tk.Frame, page, bg=editor.colors.bg)
        body.pack(fill="both", expand=True, padx=36, pady=24)
        editor.label(body, "Screenshot Organizer", size=21, bold=True).pack(anchor="w")

        def note(text):
            label = editor.label(body, text, color=editor.colors.muted)
            label.configure(justify="left", width=1)
            label.pack(fill="x", pady=(4, 10))
            label.bind("<Configure>", lambda e: label.configure(wraplength=max(250, e.width - 6)))
            return label

        note("Copy new Plezy screenshots into show folders while Companion is open. "
             "Originals stay in place. Existing pictures and subfolders are skipped.")
        for title, variable in (("Plezy screenshot folder", self.source), ("Save copies in", self.destination)):
            editor.label(body, title, bold=True).pack(anchor="w", pady=(6, 3))
            row = editor.appearance.make(tk.Frame, body, bg=editor.colors.bg)
            row.pack(fill="x", pady=(0, 8))
            entry = ttk.Entry(row, textvariable=variable, width=30)
            entry.pack(side="left", expand=True, fill="x")
            button = ttk.Button(row, text="Browse…", command=lambda v=variable, t=title: self.browse(v, t))
            button.pack(side="right", padx=(10, 0))
            self.controls.extend((entry, button))
        nested = ttk.Checkbutton(body, text="Add season and episode folders when both are known",
                                 variable=self.nested, style="App.TCheckbutton")
        nested.pack(anchor="w", pady=(8, 2))
        self.controls.append(nested)
        note("Enable live switching for show detection. Uncertain matches go to Unsorted. "
             "Use a dedicated source folder so other MPV players don’t add pictures.")
        editor.appearance.make(tk.Frame, body, bg=editor.colors.detail, height=1).pack(fill="x", pady=10)
        row = editor.appearance.make(tk.Frame, body, bg=editor.colors.bg)
        row.pack(fill="x", pady=(6, 2))
        self.toggle = ttk.Button(row, style="Accent.TButton", command=self.toggle_watch)
        self.toggle.pack(side="left")
        self.status = editor.label(row, "", bold=True)
        self.status.pack(side="left", padx=14)
        self.detail = note("")

    def browse(self, variable, title):
        folder = filedialog.askdirectory(parent=self.editor.root, title=title, mustexist=True)
        if folder:
            variable.set(str(Path(folder)))

    def show(self, status, detail, role="information"):
        self.editor.appearance.configure_status(self.status, status, role)
        self.detail.configure(text=detail)
        enabled = self.watch or self.editor.store.organizer.get("enabled")
        self.toggle.configure(text="Stop watching" if enabled else "Start watching")
        for widget in self.controls:
            widget.state(["disabled" if enabled else "!disabled"])

    def toggle_watch(self):
        if not self.watch and not self.editor.store.organizer.get("enabled"):
            self.start()
            return
        try:
            if self.editor.store.organizer.get("enabled"):
                self.editor.store.save_organizer(enabled=False)
        except OSError:
            self.stop()
            self.show("Stopped for this session", "Could not save. Check settings access before reopening.", "error")
            return
        self.stop()
        self.show("Watching is off", "Your folders and layout are saved.")

    def start(self):
        self.watch = Watcher(self.source.get(), self.destination.get(), self.nested.get(),
                             self.editor.player.capture_context)
        self.show("Checking folders…", "")
        self.task = self.pool.submit(self.watch.start)
        self.wait(starting=True)

    def wait(self, starting=False):
        self.job = None
        if not self.task.done():
            self.job = self.editor.root.after(75, self.wait, starting)
            return
        try:
            detail = self.task.result()
            if starting:
                options = dict(enabled=True, nested=self.watch.nested, source=str(self.watch.source),
                               destination=str(self.watch.destination))
                if any(self.editor.store.organizer.get(k) != v for k, v in options.items()):
                    self.editor.store.save_organizer(**options)
                self.source.set(options["source"])
                self.destination.set(options["destination"])
                self.scan()
                return
        except Exception as error:
            self.stop()
            message = "Check both folders and settings access, then start watching again."
            if isinstance(error, ValueError) and starting:
                message = str(error)
            if self.editor.store.organizer.get("enabled"):
                message = "Stop watching to change folders, or reopen Companion to retry."
            self.show("Watching paused", message, "error")
            return
        warning = detail.startswith(("Unsupported", "Could not", "A file"))
        self.show(f"Watching  ·  {self.watch.count} copied", detail, "warn" if warning else "success")
        self.job = self.editor.root.after(750, self.scan)

    def scan(self):
        self.job = None
        editor = self.editor
        config = editor.document if editor.live_status[0] in ("live", "partial") else editor.store.disk
        template = live_options(config["active"]).get("screenshot-template", DEFAULT_TEMPLATE)
        self.task = self.pool.submit(self.watch.scan, frozenset(editor.pids), editor.playing_video,
                                     editor.video_sample, template)
        self.wait()

    def stop(self):
        if self.watch:
            self.watch.stopped.set()
            self.watch = None
        if self.job is not None:
            self.editor.root.after_cancel(self.job)
            self.job = None

    def close(self):
        self.stop()
        self.pool.shutdown(wait=False, cancel_futures=True)
