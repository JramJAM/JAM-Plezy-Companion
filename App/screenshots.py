"""Controls for the Plezy Taildrop watcher."""
import os
from pathlib import Path
import queue
import re
import subprocess
import threading
import tkinter as tk
from tkinter import filedialog, ttk


class Screenshots:
    def __init__(self, page, editor):
        self.page = page
        self.appearance = editor.appearance
        self.store = editor.store
        self.process = None
        self.job = None
        self.output = queue.Queue()
        saved = self.store.local.get("screenshots", {})
        self.host = tk.StringVar(page, value=saved.get("host", ""))
        self.folder = tk.StringVar(page, value=saved.get("folder", ""))
        self.dry = tk.BooleanVar(page)
        area = editor.appearance.make(tk.Frame, page, bg=editor.colors.bg)
        area.pack(fill="both", expand=True, padx=25, pady=19)
        editor.label(area, "TailShots", size=24, bold=True).pack(anchor="w")
        editor.label(area, "Tailscale device").pack(anchor="w", pady=(14, 3))
        self.host_entry = ttk.Entry(area, textvariable=self.host, width=35)
        self.host_entry.pack(anchor="w")
        editor.label(area, "Screenshot folder · leave blank to follow Plezy").pack(anchor="w", pady=(12, 3))
        row = editor.appearance.make(tk.Frame, area, bg=editor.colors.bg)
        row.pack(fill="x")
        self.folder_entry = ttk.Entry(row, textvariable=self.folder)
        self.folder_entry.pack(side="left", expand=True, fill="x")
        self.browse = ttk.Button(row, text="Browse…", command=self.choose_folder)
        self.browse.pack(side="left", padx=(8, 0))
        self.preview = ttk.Checkbutton(area, text="Dry run (list screenshots without sending)", variable=self.dry,
                                       style="App.TCheckbutton")
        self.preview.pack(anchor="w", pady=10)
        self.delete_after = tk.BooleanVar(page, value=saved.get("delete_after_sending", False))
        ttk.Checkbutton(area, text="Delete after sending", variable=self.delete_after,
                        style="App.TCheckbutton", command=self.save_deletion).pack(anchor="w")
        editor.label(area, "Delete the local screenshot 5 seconds after a successful transfer.").pack(anchor="w", pady=(0, 10))
        actions = editor.appearance.make(tk.Frame, area, bg=editor.colors.bg)
        actions.pack(fill="x")
        self.save = ttk.Button(actions, text="Save settings", command=self.save_settings)
        self.save.pack(side="left")
        self.start = ttk.Button(actions, text="Start watching", style="Accent.TButton", command=self.start_watching)
        self.start.pack(side="left", padx=8)
        self.stop = ttk.Button(actions, text="Stop watching", command=self.stop_watching, state="disabled")
        self.stop.pack(side="left")
        self.status = editor.label(area, "Stopped")
        self.status.pack(anchor="w", pady=10)
        self.log = editor.appearance.make(tk.Text, area, height=8, wrap="word", bg=editor.colors.bg, fg=editor.colors.text, state="disabled")
        self.log.pack(fill="both", expand=True)

    def choose_folder(self):
        folder = filedialog.askdirectory(parent=self.page, title="Folder to watch")
        if folder:
            self.folder.set(os.path.normpath(folder))

    def set_status(self, message, role="information"):
        self.appearance.configure(self.status, text=message, fg=getattr(self.appearance.colors, role))

    def save_settings(self):
        host = self.host.get().strip().lower().removesuffix(":")
        folder = self.folder.get().strip().strip('"')
        label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
        if len(host) > 253 or not re.fullmatch(rf"{label}(?:\.{label})*", host):
            self.set_status("Enter a valid Tailscale hostname.", "warn")
            return False
        if folder and (not Path(folder).is_absolute() or Path(folder).is_file()):
            self.set_status("Choose a folder with an absolute path.", "warn")
            return False
        try:
            self.store.configure_screenshots(host, folder)
        except OSError as error:
            self.set_status(str(error), "error")
            return False
        self.host.set(host)
        self.folder.set(folder)
        self.set_status("Settings saved.", "success")
        return True

    def save_deletion(self):
        try:
            self.store.configure_screenshot_deletion(self.delete_after.get())
        except OSError as error:
            self.delete_after.set(self.store.local.get("screenshots", {}).get("delete_after_sending", False))
            self.set_status(str(error), "error")

    def start_watching(self, automatic=False):
        if self.process or (not automatic and not self.save_settings()):
            return
        settings = self.store.local.get("screenshots", {})
        host = settings.get("host")
        if not host:
            self.set_status("Save a Tailscale hostname before starting the watcher.", "warn")
            return
        shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        args = [str(shell), "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                str(Path(__file__).with_name("Watch-PlezyScreenshots.ps1")), "-Device", host,
                "-SettingsFile", str(self.store.journal)]
        if settings.get("folder"):
            args.extend(["-ScreenshotFolder", settings["folder"]])
        if self.dry.get():
            args.append("-DryRun")
        try:
            self.process = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                            stderr=subprocess.STDOUT, encoding="utf-8", errors="replace",
                                            creationflags=subprocess.CREATE_NO_WINDOW)
        except OSError as error:
            self.set_status(str(error), "error")
            return
        self.set_running(True)
        self.set_status("Starting watcher…")
        threading.Thread(target=self.read_output, args=(self.process,), daemon=True).start()
        self.job = self.page.after(100, self.refresh)

    def set_running(self, running):
        for widget in (self.host_entry, self.folder_entry, self.browse, self.preview, self.save, self.start):
            widget.configure(state="disabled" if running else "normal")
        self.stop.configure(state="normal" if running else "disabled")

    def read_output(self, process):
        with process.stdout as stream:
            for line in stream:
                self.output.put(line)
        self.output.put(process.wait())

    def refresh(self):
        self.job = None
        while not self.output.empty():
            item = self.output.get_nowait()
            if isinstance(item, int):
                self.process.stdin.close()
                self.process = None
                self.set_running(False)
                if item == 0:
                    self.set_status("Stopped")
                else:
                    self.set_status("Watcher failed. See details below.", "error")
                return
            self.log.configure(state="normal")
            self.log.insert("end", item)
            if int(self.log.index("end-1c").split(".")[0]) > 201:
                self.log.delete("1.0", "2.0")
            self.log.see("end")
            self.log.configure(state="disabled")
            if item.startswith("Watching:"):
                self.set_status(item.strip(), "success")
        self.job = self.page.after(200, self.refresh)

    def stop_watching(self):
        if self.process:
            self.process.stdin.close()
            self.stop.configure(state="disabled")
            self.set_status("Stopping watcher…")

    def close(self):
        if self.job is not None:
            self.page.after_cancel(self.job)
        self.stop_watching()
