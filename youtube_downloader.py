# -*- coding: utf-8 -*-
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading
import os
import sys
from pathlib import Path
import json

try:
    import yt_dlp
except ImportError:
    print("Please install yt-dlp: pip install yt-dlp")
    sys.exit(1)

# ---------------------------------------------------------------------------
# Detect Node.js path for yt-dlp JS challenge solving
# ---------------------------------------------------------------------------
import shutil
import subprocess as _sp

def _find_node():
    """Return the node runtime string for yt-dlp extractor_args, or None."""
    # Try PATH first
    node = shutil.which("node") or shutil.which("node.exe")
    if node:
        return "node:" + node.replace("\\", "/")
    # Common Windows install locations
    for candidate in [
        r"C:/Program Files/nodejs/node.exe",
        r"C:/Program Files (x86)/nodejs/node.exe",
    ]:
        if os.path.exists(candidate):
            return "node:" + candidate
    return None

NODE_RUNTIME = _find_node()   # e.g. "node:C:/Program Files/nodejs/node.exe"

# ---------------------------------------------------------------------------
# Colour palette
# ---------------------------------------------------------------------------
BG       = "#0f0f13"
SURFACE  = "#1a1a24"
SURFACE2 = "#22222f"
BORDER   = "#2e2e3e"
ACCENT   = "#7c3aed"
ACCENT_H = "#9d5cf6"
ACCENT2  = "#06b6d4"
TEXT     = "#e2e2f0"
TEXT_DIM = "#8888aa"
SUCCESS  = "#22c55e"
ERROR    = "#ef4444"
WARNING  = "#f59e0b"

FONT_TITLE = ("Segoe UI", 20, "bold")
FONT_HEAD  = ("Segoe UI", 10, "bold")
FONT_BODY  = ("Segoe UI", 9)
FONT_MONO  = ("Consolas", 9)
FONT_BTN   = ("Segoe UI", 9, "bold")

# ---------------------------------------------------------------------------
# Theme
# ---------------------------------------------------------------------------
def apply_theme(root):
    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure(".",
        background=BG, foreground=TEXT,
        fieldbackground=SURFACE2, bordercolor=BORDER,
        troughcolor=SURFACE, selectbackground=ACCENT,
        selectforeground=TEXT, font=FONT_BODY)
    s.configure("TFrame",  background=BG)
    s.configure("TLabel",  background=BG, foreground=TEXT)
    s.configure("TEntry",
        fieldbackground=SURFACE2, foreground=TEXT,
        bordercolor=BORDER, insertcolor=TEXT, padding=(8, 6))
    s.map("TEntry", bordercolor=[("focus", ACCENT)])
    s.configure("TCombobox",
        fieldbackground=SURFACE2, foreground=TEXT,
        background=SURFACE2, arrowcolor=TEXT_DIM,
        bordercolor=BORDER, padding=(6, 5))
    s.map("TCombobox",
        fieldbackground=[("readonly", SURFACE2)],
        bordercolor=[("focus", ACCENT)])
    for w in ("TCheckbutton", "TRadiobutton"):
        s.configure(w, background=BG, foreground=TEXT, font=FONT_BODY)
        s.map(w, background=[("active", BG)], foreground=[("active", ACCENT_H)])
    s.configure("TProgressbar",
        troughcolor=SURFACE2, background=ACCENT,
        bordercolor=BORDER, thickness=6)
    s.configure("TScrollbar",
        background=SURFACE2, troughcolor=SURFACE,
        bordercolor=BORDER, arrowcolor=TEXT_DIM)


# ---------------------------------------------------------------------------
# Styled flat button (reliable tk.Button, no canvas tricks)
# ---------------------------------------------------------------------------
class FlatButton(tk.Button):
    def __init__(self, parent, text, command=None,
                 bg=SURFACE2, fg=TEXT, hover_bg=BORDER,
                 accent=False, width=None, height=None,
                 radius=8, font=FONT_BTN, **kw):
        self._bg    = ACCENT   if accent else bg
        self._hover = ACCENT_H if accent else hover_bg
        self._fg    = "#ffffff" if accent else fg
        # Convert pixel width/height to character/line units (approx)
        kw.pop("width", None)
        kw.pop("height", None)
        super().__init__(
            parent,
            text=text,
            command=command,
            bg=self._bg,
            fg=self._fg,
            activebackground=self._hover,
            activeforeground=self._fg,
            relief="flat",
            bd=0,
            font=font,
            cursor="hand2",
            padx=12,
            pady=5,
            **kw)
        self.bind("<Enter>", lambda e: self.configure(bg=self._hover))
        self.bind("<Leave>", lambda e: self.configure(bg=self._bg))

    def set_text(self, text):
        self.configure(text=text)

    def set_enabled(self, enabled):
        if enabled:
            self.configure(state="normal", bg=self._bg)
        else:
            self.configure(state="disabled", bg=BORDER)


# ---------------------------------------------------------------------------
# Main GUI
# ---------------------------------------------------------------------------
class YouTubeDownloaderGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("YT Downloader")
        self.root.geometry("880x700")
        self.root.minsize(760, 580)
        self.root.configure(bg=BG)
        apply_theme(root)

        self.url_var     = tk.StringVar()
        self.output_dir  = tk.StringVar(value=str(Path.home() / "Downloads"))
        self.quality_var = tk.StringVar(value="Best (Video + Audio)")
        self.is_playlist = tk.BooleanVar()
        self.audio_only  = tk.BooleanVar()
        self.status_var  = tk.StringVar(value="Paste a YouTube URL — info will load automatically")
        self._busy       = False
        self._fetch_after_id = None   # debounce timer

        self._build()
        self.load_settings()
        # Auto-fetch when URL changes (debounced 800 ms)
        self.url_var.trace_add("write", self._on_url_change)

    # -----------------------------------------------------------------------
    # Layout
    # -----------------------------------------------------------------------
    def _build(self):
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)

        wrap = tk.Frame(self.root, bg=BG)
        wrap.grid(row=0, column=0, sticky="nsew", padx=24, pady=20)
        wrap.columnconfigure(0, weight=1)
        wrap.rowconfigure(4, weight=1)   # info box row expands

        self._header(wrap)       # row 0
        self._url_card(wrap)     # row 1
        self._options_card(wrap) # row 2
        self._info_label(wrap)   # row 3
        self._info_card(wrap)    # row 4
        self._status_bar(wrap)   # row 5
        self._action_bar(wrap)   # row 6

    # -- header --------------------------------------------------------------
    def _header(self, p):
        f = tk.Frame(p, bg=BG)
        f.grid(row=0, column=0, sticky="ew", pady=(0, 16))
        f.columnconfigure(1, weight=1)

        tk.Frame(f, bg=ACCENT, width=4).grid(
            row=0, column=0, rowspan=2, sticky="ns", padx=(0, 14))

        tk.Label(f, text="YT Downloader",
                 font=FONT_TITLE, bg=BG, fg=TEXT).grid(row=0, column=1, sticky="w")
        tk.Label(f, text="Powered by yt-dlp  |  High-quality video & audio",
                 font=FONT_BODY, bg=BG, fg=TEXT_DIM).grid(row=1, column=1, sticky="w")

        btn_upd = FlatButton(f, "Update yt-dlp", command=self.update_ytdlp,
                             width=130, height=30)
        btn_upd.grid(row=0, column=2, rowspan=2, sticky="e")

    # -- URL card ------------------------------------------------------------
    def _url_card(self, p):
        card = tk.Frame(p, bg=SURFACE, padx=16, pady=14)
        card.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        card.columnconfigure(1, weight=1)

        tk.Label(card, text="URL", font=FONT_HEAD,
                 bg=SURFACE, fg=ACCENT2).grid(row=0, column=0, sticky="w", padx=(0, 12))

        self.url_entry = tk.Entry(
            card, textvariable=self.url_var,
            bg=SURFACE2, fg=TEXT, insertbackground=TEXT,
            relief="flat", font=FONT_BODY,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=ACCENT)
        self.url_entry.grid(row=0, column=1, sticky="ew", ipady=7)
        self.url_entry.bind("<Return>", lambda e: self.get_video_info())

        btn_info = FlatButton(card, "Get Info", command=self.get_video_info,
                              width=90, height=32)
        btn_info.grid(row=0, column=2, padx=(10, 0))

    # -- options card --------------------------------------------------------
    def _options_card(self, p):
        card = tk.Frame(p, bg=SURFACE, padx=16, pady=14)
        card.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        card.columnconfigure(1, weight=0)
        card.columnconfigure(3, weight=0)

        # Type
        tk.Label(card, text="TYPE", font=FONT_HEAD,
                 bg=SURFACE, fg=TEXT_DIM).grid(row=0, column=0, sticky="w", padx=(0, 8))
        tf = tk.Frame(card, bg=SURFACE)
        tf.grid(row=0, column=1, sticky="w")
        for i, (lbl, val) in enumerate([("Video", False), ("Audio only (MP3)", True)]):
            tk.Radiobutton(tf, text=lbl, variable=self.audio_only, value=val,
                           bg=SURFACE, fg=TEXT, selectcolor=SURFACE2,
                           activebackground=SURFACE, activeforeground=ACCENT_H,
                           font=FONT_BODY, cursor="hand2"
                           ).grid(row=0, column=i, padx=(0, 18))

        # Quality
        tk.Label(card, text="QUALITY", font=FONT_HEAD,
                 bg=SURFACE, fg=TEXT_DIM).grid(row=0, column=2, sticky="w", padx=(24, 8))
        self.quality_combo = ttk.Combobox(
            card, textvariable=self.quality_var,
            values=["Best (Video + Audio)", "Best 1080p", "Best 720p",
                    "Best 480p", "Best 360p", "Worst"],
            state="readonly", width=24, font=FONT_BODY)
        self.quality_combo.grid(row=0, column=3, sticky="w")

        # Playlist
        tk.Label(card, text="OPTIONS", font=FONT_HEAD,
                 bg=SURFACE, fg=TEXT_DIM).grid(row=0, column=4, sticky="w", padx=(24, 8))
        tk.Checkbutton(card, text="Entire playlist",
                       variable=self.is_playlist,
                       bg=SURFACE, fg=TEXT, selectcolor=SURFACE2,
                       activebackground=SURFACE, activeforeground=ACCENT_H,
                       font=FONT_BODY, cursor="hand2"
                       ).grid(row=0, column=5, sticky="w")

        # Save-to row
        df = tk.Frame(card, bg=SURFACE)
        df.grid(row=1, column=0, columnspan=6, sticky="ew", pady=(12, 0))
        df.columnconfigure(1, weight=1)

        tk.Label(df, text="SAVE TO", font=FONT_HEAD,
                 bg=SURFACE, fg=TEXT_DIM).grid(row=0, column=0, sticky="w", padx=(0, 8))
        tk.Entry(df, textvariable=self.output_dir,
                 bg=SURFACE2, fg=TEXT_DIM, relief="flat", font=FONT_BODY,
                 state="readonly", readonlybackground=SURFACE2,
                 highlightthickness=1, highlightbackground=BORDER,
                 highlightcolor=ACCENT
                 ).grid(row=0, column=1, sticky="ew", ipady=6)
        btn_browse = FlatButton(df, "Browse", command=self.browse_directory,
                                width=80, height=30)
        btn_browse.grid(row=0, column=2, padx=(10, 0))
        btn_open = FlatButton(df, "Open Folder", command=self.open_output_folder,
                              width=100, height=30)
        btn_open.grid(row=0, column=3, padx=(8, 0))

    # -- info label row ------------------------------------------------------
    def _info_label(self, p):
        f = tk.Frame(p, bg=BG)
        f.grid(row=3, column=0, sticky="ew", pady=(4, 2))
        f.columnconfigure(0, weight=1)
        tk.Label(f, text="VIDEO INFORMATION",
                 font=FONT_HEAD, bg=BG, fg=TEXT_DIM).grid(row=0, column=0, sticky="w")
        btn_clear = FlatButton(f, "Clear", command=self.clear_all,
                               width=70, height=24,
                               font=("Segoe UI", 8, "bold"))
        btn_clear.grid(row=0, column=1, sticky="e")

    # -- info text box -------------------------------------------------------
    def _info_card(self, p):
        box = tk.Frame(p, bg=SURFACE,
                       highlightthickness=1, highlightbackground=BORDER)
        box.grid(row=4, column=0, sticky="nsew", pady=(0, 10))
        box.columnconfigure(0, weight=1)
        box.rowconfigure(0, weight=1)

        self.info_text = tk.Text(
            box, bg=SURFACE, fg=TEXT, insertbackground=TEXT,
            relief="flat", font=FONT_MONO,
            padx=14, pady=10, wrap="word",
            state="disabled",
            selectbackground=ACCENT, selectforeground="#ffffff")
        self.info_text.grid(row=0, column=0, sticky="nsew")

        sb = ttk.Scrollbar(box, orient="vertical", command=self.info_text.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.info_text.configure(yscrollcommand=sb.set)

        self.info_text.tag_configure("title",   foreground=ACCENT2, font=("Consolas", 9, "bold"))
        self.info_text.tag_configure("section", foreground=ACCENT,  font=("Consolas", 9, "bold"))
        self.info_text.tag_configure("dim",     foreground=TEXT_DIM)
        self.info_text.tag_configure("ok",      foreground=SUCCESS)
        self.info_text.tag_configure("warn",    foreground=WARNING)
        self.info_text.tag_configure("err",     foreground=ERROR)

    # -- status bar ----------------------------------------------------------
    def _status_bar(self, p):
        f = tk.Frame(p, bg=BG)
        f.grid(row=5, column=0, sticky="ew", pady=(0, 8))
        f.columnconfigure(0, weight=1)

        self.status_lbl = tk.Label(
            f, textvariable=self.status_var,
            font=FONT_BODY, bg=BG, fg=TEXT_DIM, anchor="w")
        self.status_lbl.grid(row=0, column=0, sticky="ew")

        self.progress_bar = ttk.Progressbar(f, mode="indeterminate")
        self.progress_bar.grid(row=1, column=0, sticky="ew", pady=(4, 0))

    # -- action bar ----------------------------------------------------------
    def _action_bar(self, p):
        f = tk.Frame(p, bg=BG)
        f.grid(row=6, column=0, sticky="ew")

        self.dl_btn = FlatButton(
            f, "Download", command=self.start_download,
            accent=True, width=150, height=40,
            font=("Segoe UI", 10, "bold"))
        self.dl_btn.pack(side="left")

        tk.Label(f, text="Choose a resolution above, then click Download",
                 font=FONT_BODY, bg=BG, fg=TEXT_DIM).pack(side="left", padx=16)

    # -----------------------------------------------------------------------
    # Info text helpers
    # -----------------------------------------------------------------------
    def _iw(self, text, tag=None):
        self.info_text.configure(state="normal")
        if tag:
            self.info_text.insert("end", text, tag)
        else:
            self.info_text.insert("end", text)

    def _iclear(self):
        self.info_text.configure(state="normal")
        self.info_text.delete("1.0", "end")

    def _ilock(self):
        self.info_text.configure(state="disabled")

    def _status(self, msg, color=TEXT_DIM):
        self.status_var.set(msg)
        self.status_lbl.configure(fg=color)

    # -----------------------------------------------------------------------
    # Get Info
    # -----------------------------------------------------------------------
    def _on_url_change(self, *_):
        """Debounce: wait 800 ms after last keystroke, then auto-fetch."""
        if self._fetch_after_id:
            self.root.after_cancel(self._fetch_after_id)
        url = self.url_var.get().strip()
        if not url:
            return
        # Only trigger for URLs that look like YouTube links
        if "youtube.com" in url or "youtu.be" in url:
            self._fetch_after_id = self.root.after(800, self.get_video_info)

    def get_video_info(self):
        if self._fetch_after_id:
            self.root.after_cancel(self._fetch_after_id)
            self._fetch_after_id = None
        url = self.url_var.get().strip()
        if not url:
            messagebox.showwarning("No URL", "Please paste a YouTube URL first.")
            return
        threading.Thread(target=self._info_thread, args=(url,), daemon=True).start()

    def _info_thread(self, url):
        try:
            self.root.after(0, lambda: self._status("Fetching video info..."))
            self.root.after(0, self.progress_bar.start)
            ydl_opts = {
                "quiet": True,
                "no_warnings": True,
                "extractor_args": {
                    "youtube": {
                        "js_runtimes": [NODE_RUNTIME] if NODE_RUNTIME else [],
                    }
                },
            }
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=False)
            self.root.after(0, lambda: self._render_info(info))
        except Exception as exc:
            msg = str(exc)
            self.root.after(0, lambda: self._show_err(msg))
        finally:
            self.root.after(0, self.progress_bar.stop)

    def _render_info(self, info):
        self._iclear()

        if "entries" in info:
            # Playlist
            self._iw("PLAYLIST\n", "section")
            self._iw("  " + info.get("title", "Unknown") + "\n", "title")
            self._iw("  " + str(len(info["entries"])) + " videos", "dim")
            self._iw("  |  " + info.get("uploader", "") + "\n\n", "dim")
            for i, e in enumerate(info["entries"][:8]):
                self._iw("  {:>2}. ".format(i + 1), "dim")
                self._iw(e.get("title", "?"), "title")
                self._iw("  [" + self._dur(e.get("duration")) + "]\n", "dim")
            rem = len(info["entries"]) - 8
            if rem > 0:
                self._iw("\n  ... and {} more videos\n".format(rem), "dim")
        else:
            # Single video
            self._iw("VIDEO\n", "section")
            self._iw("  " + info.get("title", "Unknown") + "\n\n", "title")

            for k, v in [
                ("Uploader",  info.get("uploader", "?")),
                ("Duration",  self._dur(info.get("duration"))),
                ("Views",     "{:,}".format(info["view_count"]) if info.get("view_count") else "?"),
                ("Uploaded",  info.get("upload_date", "?")),
            ]:
                self._iw("  {:<12}".format(k), "dim")
                self._iw(v + "\n")

            # Formats table — collect ALL formats that have a height value
            all_fmts = info.get("formats", [])

            # Keep any format with a height (video-capable), skip audio-only
            vid_fmts = [
                f for f in all_fmts
                if f.get("height") and f.get("height") > 0
                and f.get("acodec") != "none" or (
                    f.get("height") and f.get("height") > 0
                    and f.get("vcodec", "none") != "none"
                )
            ]

            # Simpler fallback: just any format with height
            if not vid_fmts:
                vid_fmts = [f for f in all_fmts if f.get("height")]

            # Keep best quality per height (prefer higher tbr/vbr)
            best = {}
            for f in vid_fmts:
                h = f["height"]
                cur_tbr = (f.get("tbr") or 0) + (f.get("vbr") or 0)
                if h not in best:
                    best[h] = f
                else:
                    old_tbr = (best[h].get("tbr") or 0) + (best[h].get("vbr") or 0)
                    if cur_tbr > old_tbr:
                        best[h] = f

            if best:
                self._iw("\nAVAILABLE RESOLUTIONS\n", "section")
                self._iw("  {:<10}{:<6}{:<12}{}\n".format("Res", "FPS", "Codec", "Est. Size"), "dim")
                self._iw("  " + "-" * 42 + "\n", "dim")
                choices = []
                for h in sorted(best.keys(), reverse=True):
                    f     = best[h]
                    fps   = str(f.get("fps") or "?")
                    codec = (f.get("vcodec") or "?").split(".")[0]
                    sb    = f.get("filesize") or f.get("filesize_approx")
                    if not sb:
                        tbr = f.get("tbr")
                        dur = info.get("duration")
                        if tbr and dur:
                            sb = int(tbr * 1000 / 8 * dur)
                    sz  = self._size(sb) if sb else "?"
                    tag = "ok" if h >= 1080 else ("warn" if h >= 720 else None)
                    self._iw("  {:<10}{:<6}{:<12}~{}\n".format(
                        str(h) + "p", fps, codec, sz), tag)
                    choices.append("Custom {}p".format(h))

                std = ["Best (Video + Audio)", "Best 1080p", "Best 720p",
                       "Best 480p", "Best 360p", "Worst"]
                all_c = std + ["-" * 24] + choices
                self.root.after(0, lambda c=all_c: self._set_combo(c))
            else:
                self._iw("\n  No separate video streams found.\n", "warn")

            desc = (info.get("description") or "")[:300]
            if desc:
                self._iw("\nDESCRIPTION\n", "section")
                self._iw("  " + desc + "\n", "dim")

        self._ilock()
        self._status("Info loaded  --  choose a resolution and click Download", SUCCESS)

    def _show_err(self, msg):
        self._iclear()
        self._iw("Error: " + msg, "err")
        self._ilock()
        self._status("Failed to load info", ERROR)

    def _set_combo(self, choices):
        self.quality_combo["values"] = choices

    # -----------------------------------------------------------------------
    # Download
    # -----------------------------------------------------------------------
    def start_download(self):
        if self._busy:
            return
        url = self.url_var.get().strip()
        if not url:
            messagebox.showwarning("No URL", "Please paste a YouTube URL first.")
            return
        if not os.path.exists(self.output_dir.get()):
            messagebox.showerror("Bad path", "Output directory does not exist.")
            return
        self._busy = True
        self.dl_btn.set_text("Downloading...")
        threading.Thread(target=self._dl_thread, args=(url,), daemon=True).start()

    def _dl_thread(self, url):
        out = self.output_dir.get()
        try:
            base = {
                "outtmpl": os.path.join(out, "%(title)s.%(ext)s"),
                "progress_hooks": [self._hook],
                "http_headers": {
                    "User-Agent": (
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/124.0.0.0 Safari/537.36"),
                },
                "extractor_args": {
                    "youtube": {
                        "js_runtimes": [NODE_RUNTIME] if NODE_RUNTIME else [],
                    }
                },
            }

            if self.audio_only.get():
                opts = {**base,
                        "format": "bestaudio[ext=m4a]/bestaudio",
                        "postprocessors": [{"key": "FFmpegExtractAudio",
                                            "preferredcodec": "mp3",
                                            "preferredquality": "192"}]}
            else:
                sel = self.quality_var.get()
                if sel == "Best (Video + Audio)":
                    fmt = "bestvideo+bestaudio/best"
                elif sel == "Best 1080p":
                    fmt = "bestvideo[height<=1080]+bestaudio/best[height<=1080]"
                elif sel == "Best 720p":
                    fmt = "bestvideo[height<=720]+bestaudio/best[height<=720]"
                elif sel == "Best 480p":
                    fmt = "bestvideo[height<=480]+bestaudio/best[height<=480]"
                elif sel == "Best 360p":
                    fmt = "bestvideo[height<=360]+bestaudio/best[height<=360]"
                elif sel == "Worst":
                    fmt = "worst"
                elif sel.startswith("Custom ") and sel.endswith("p"):
                    h = sel.replace("Custom ", "").replace("p", "")
                    fmt = ("bestvideo[height={h}]+bestaudio"
                           "/bestvideo[height<={h}]+bestaudio"
                           "/best[height<={h}]").format(h=h)
                else:
                    fmt = "bestvideo+bestaudio/best"
                opts = {**base, "format": fmt, "merge_output_format": "mp4"}

            if not self.is_playlist.get():
                opts["noplaylist"] = True

            self.root.after(0, lambda: self._status("Starting download..."))
            self.root.after(0, self.progress_bar.start)

            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.download([url])

            self.root.after(0, lambda: self._status("Download complete!", SUCCESS))
            self.root.after(0, lambda: messagebox.showinfo("Done", "Download completed!"))

        except Exception as exc:
            err = str(exc)
            self.root.after(0, lambda: self._status("Download failed", ERROR))
            self.root.after(0, lambda: messagebox.showerror(
                "Download failed",
                err + "\n\nTip: pip install --upgrade yt-dlp"))
        finally:
            self.root.after(0, self.progress_bar.stop)
            self.root.after(0, lambda: self.dl_btn.set_text("Download"))
            self._busy = False

    def _hook(self, d):
        if d["status"] == "downloading":
            pct   = d.get("_percent_str", "").strip()
            speed = d.get("_speed_str", "").strip()
            eta   = d.get("_eta_str", "").strip()
            fname = os.path.basename(d.get("filename", ""))[:45]
            msg   = "{}   {}  at {}  ETA {}".format(fname, pct, speed, eta)
            self.root.after(0, lambda m=msg: self._status(m, ACCENT2))
        elif d["status"] == "finished":
            fname = os.path.basename(d.get("filename", ""))
            self.root.after(0, lambda f=fname: self._status("Saved: " + f, SUCCESS))

    # -----------------------------------------------------------------------
    # Helpers
    # -----------------------------------------------------------------------
    def _dur(self, secs):
        if not secs:
            return "?"
        h, r = divmod(int(secs), 3600)
        m, s = divmod(r, 60)
        return "{:02d}:{:02d}:{:02d}".format(h, m, s) if h else "{:02d}:{:02d}".format(m, s)

    def _size(self, b):
        for unit in ("B", "KB", "MB", "GB"):
            if b < 1024:
                return "{:.1f} {}".format(b, unit)
            b /= 1024
        return "{:.1f} TB".format(b)

    # -----------------------------------------------------------------------
    # Actions
    # -----------------------------------------------------------------------
    def browse_directory(self):
        d = filedialog.askdirectory(initialdir=self.output_dir.get())
        if d:
            self.output_dir.set(d)
            self.save_settings()

    def open_output_folder(self):
        p = self.output_dir.get()
        if os.path.exists(p):
            os.startfile(p)
        else:
            messagebox.showerror("Error", "Folder does not exist.")

    def clear_all(self):
        self.url_var.set("")
        self._iclear()
        self._ilock()
        self._status("Paste a YouTube URL and press Get Info")
        self.progress_bar.stop()

    def update_ytdlp(self):
        def _run():
            self.root.after(0, lambda: self._status("Updating yt-dlp..."))
            self.root.after(0, self.progress_bar.start)
            import subprocess
            r = subprocess.run(
                [sys.executable, "-m", "pip", "install", "--upgrade", "yt-dlp"],
                capture_output=True, text=True)
            self.root.after(0, self.progress_bar.stop)
            if r.returncode == 0:
                self.root.after(0, lambda: self._status("yt-dlp updated!", SUCCESS))
                self.root.after(0, lambda: messagebox.showinfo("Updated", "yt-dlp is up to date!"))
            else:
                self.root.after(0, lambda: messagebox.showerror("Error", r.stderr or "Update failed"))
        threading.Thread(target=_run, daemon=True).start()

    # -----------------------------------------------------------------------
    # Settings
    # -----------------------------------------------------------------------
    def save_settings(self):
        try:
            with open("yt_downloader_settings.json", "w") as f:
                json.dump({"output_dir": self.output_dir.get(),
                           "quality": self.quality_var.get()}, f)
        except Exception:
            pass

    def load_settings(self):
        valid_qualities = ["Best (Video + Audio)", "Best 1080p", "Best 720p",
                           "Best 480p", "Best 360p", "Worst"]
        try:
            if os.path.exists("yt_downloader_settings.json"):
                with open("yt_downloader_settings.json") as f:
                    s = json.load(f)
                self.output_dir.set(s.get("output_dir", self.output_dir.get()))
                saved_q = s.get("quality", "Best (Video + Audio)")
                # Ignore stale values from old versions
                if saved_q in valid_qualities or saved_q.startswith("Custom "):
                    self.quality_var.set(saved_q)
                else:
                    self.quality_var.set("Best (Video + Audio)")
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main():
    root = tk.Tk()
    YouTubeDownloaderGUI(root)
    root.update_idletasks()
    sw = root.winfo_screenwidth()
    sh = root.winfo_screenheight()
    w  = root.winfo_width()
    h  = root.winfo_height()
    root.geometry("+{}+{}".format((sw - w) // 2, (sh - h) // 2))
    root.mainloop()

if __name__ == "__main__":
    main()
