# -*- coding: utf-8 -*-
"""
YT Downloader - Flask Web App
Identical functionality to the desktop app, served via browser.
"""
import os
import shutil
import tempfile
import threading
import uuid
from pathlib import Path

from flask import Flask, request, jsonify, send_file, render_template, Response
import yt_dlp

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024  # 16 MB max request

# ---------------------------------------------------------------------------
# Node.js runtime detection (same logic as desktop app)
# ---------------------------------------------------------------------------
def _find_node():
    node = shutil.which("node") or shutil.which("node.exe")
    if node:
        return "node:" + node.replace("\\", "/")
    for candidate in [
        "/usr/bin/node", "/usr/local/bin/node",
        "C:/Program Files/nodejs/node.exe",
        "C:/Program Files (x86)/nodejs/node.exe",
    ]:
        if os.path.exists(candidate):
            return "node:" + candidate
    return None

NODE_RUNTIME = _find_node()

def _base_ydl_opts():
    opts = {"quiet": True, "no_warnings": True}
    if NODE_RUNTIME:
        opts["extractor_args"] = {"youtube": {"js_runtimes": [NODE_RUNTIME]}}
    return opts

# ---------------------------------------------------------------------------
# In-memory progress store  {job_id: {"status": ..., "pct": ..., ...}}
# ---------------------------------------------------------------------------
_jobs = {}
_jobs_lock = threading.Lock()

def _set_job(job_id, data):
    with _jobs_lock:
        _jobs[job_id] = data

def _get_job(job_id):
    with _jobs_lock:
        return _jobs.get(job_id, {})

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _fmt_dur(secs):
    if not secs:
        return "?"
    h, r = divmod(int(secs), 3600)
    m, s = divmod(r, 60)
    return "{:02d}:{:02d}:{:02d}".format(h, m, s) if h else "{:02d}:{:02d}".format(m, s)

def _fmt_size(b):
    if not b:
        return "?"
    for unit in ("B", "KB", "MB", "GB"):
        if b < 1024:
            return "{:.1f} {}".format(b, unit)
        b /= 1024
    return "{:.1f} TB".format(b)

def _build_format_str(quality, audio_only):
    if audio_only:
        return "bestaudio[ext=m4a]/bestaudio"
    if quality == "Best (Video + Audio)":
        return "bestvideo+bestaudio/best"
    elif quality == "Best 1080p":
        return "bestvideo[height<=1080]+bestaudio/best[height<=1080]"
    elif quality == "Best 720p":
        return "bestvideo[height<=720]+bestaudio/best[height<=720]"
    elif quality == "Best 480p":
        return "bestvideo[height<=480]+bestaudio/best[height<=480]"
    elif quality == "Best 360p":
        return "bestvideo[height<=360]+bestaudio/best[height<=360]"
    elif quality == "Worst":
        return "worst"
    elif quality.startswith("Custom ") and quality.endswith("p"):
        h = quality.replace("Custom ", "").replace("p", "")
        return ("bestvideo[height={h}]+bestaudio"
                "/bestvideo[height<={h}]+bestaudio"
                "/best[height<={h}]").format(h=h)
    return "bestvideo+bestaudio/best"

# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/info", methods=["POST"])
def api_info():
    """Fetch video/playlist metadata and available formats."""
    data = request.get_json(force=True)
    url  = (data.get("url") or "").strip()
    if not url:
        return jsonify({"error": "No URL provided"}), 400

    try:
        opts = _base_ydl_opts()
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as e:
        return jsonify({"error": str(e)}), 400

    if "entries" in info:
        # Playlist
        entries = []
        for e in (info["entries"] or [])[:8]:
            if e:
                entries.append({
                    "title":    e.get("title", "?"),
                    "duration": _fmt_dur(e.get("duration")),
                })
        return jsonify({
            "type":     "playlist",
            "title":    info.get("title", "Unknown"),
            "uploader": info.get("uploader", "?"),
            "count":    len(info["entries"] or []),
            "entries":  entries,
        })

    # Single video — build formats table
    all_fmts = info.get("formats", [])
    vid_fmts = [f for f in all_fmts
                if f.get("height") and f.get("height") > 0
                and f.get("vcodec", "none") != "none"]
    if not vid_fmts:
        vid_fmts = [f for f in all_fmts if f.get("height")]

    best = {}
    for f in vid_fmts:
        h = f["height"]
        cur = (f.get("tbr") or 0) + (f.get("vbr") or 0)
        if h not in best or cur > (best[h].get("tbr") or 0) + (best[h].get("vbr") or 0):
            best[h] = f

    resolutions = []
    for h in sorted(best.keys(), reverse=True):
        f     = best[h]
        fps   = f.get("fps") or "?"
        codec = (f.get("vcodec") or "?").split(".")[0]
        sb    = f.get("filesize") or f.get("filesize_approx")
        if not sb:
            tbr = f.get("tbr"); dur = info.get("duration")
            if tbr and dur:
                sb = int(tbr * 1000 / 8 * dur)
        resolutions.append({
            "label":  "{}p".format(h),
            "value":  "Custom {}p".format(h),
            "fps":    str(fps),
            "codec":  codec,
            "size":   _fmt_size(sb),
            "hd":     h >= 1080,
            "medium": 720 <= h < 1080,
        })

    return jsonify({
        "type":        "video",
        "title":       info.get("title", "Unknown"),
        "uploader":    info.get("uploader", "?"),
        "duration":    _fmt_dur(info.get("duration")),
        "views":       "{:,}".format(info["view_count"]) if info.get("view_count") else "?",
        "upload_date": info.get("upload_date", "?"),
        "description": (info.get("description") or "")[:300],
        "thumbnail":   info.get("thumbnail", ""),
        "resolutions": resolutions,
    })


@app.route("/api/download", methods=["POST"])
def api_download():
    """Start a download job, return job_id for progress polling."""
    data       = request.get_json(force=True)
    url        = (data.get("url") or "").strip()
    quality    = data.get("quality", "Best (Video + Audio)")
    audio_only = bool(data.get("audio_only", False))
    playlist   = bool(data.get("playlist", False))

    if not url:
        return jsonify({"error": "No URL provided"}), 400

    job_id  = str(uuid.uuid4())
    tmp_dir = tempfile.mkdtemp(prefix="ytdl_")
    _set_job(job_id, {"status": "starting", "pct": 0, "speed": "", "eta": "",
                      "filename": "", "tmp_dir": tmp_dir, "filepath": None})

    def _run():
        def _hook(d):
            if d["status"] == "downloading":
                _set_job(job_id, {
                    **_get_job(job_id),
                    "status":   "downloading",
                    "pct":      d.get("_percent_str", "").strip(),
                    "speed":    d.get("_speed_str", "").strip(),
                    "eta":      d.get("_eta_str", "").strip(),
                    "filename": os.path.basename(d.get("filename", "")),
                })
            elif d["status"] == "finished":
                _set_job(job_id, {
                    **_get_job(job_id),
                    "status":   "merging",
                    "filename": os.path.basename(d.get("filename", "")),
                })

        fmt_str = _build_format_str(quality, audio_only)
        opts = {
            **_base_ydl_opts(),
            "outtmpl":          os.path.join(tmp_dir, "%(title)s.%(ext)s"),
            "progress_hooks":   [_hook],
            "http_headers": {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0.0.0 Safari/537.36"),
            },
        }
        if audio_only:
            opts["format"] = fmt_str
            opts["postprocessors"] = [{"key": "FFmpegExtractAudio",
                                       "preferredcodec": "mp3",
                                       "preferredquality": "192"}]
        else:
            opts["format"] = fmt_str
            opts["merge_output_format"] = "mp4"

        if not playlist:
            opts["noplaylist"] = True

        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.download([url])

            # Find the downloaded file
            files = list(Path(tmp_dir).iterdir())
            if files:
                filepath = str(files[0])
                _set_job(job_id, {**_get_job(job_id),
                                  "status": "done", "filepath": filepath,
                                  "filename": os.path.basename(filepath)})
            else:
                _set_job(job_id, {**_get_job(job_id), "status": "error",
                                  "error": "No file produced"})
        except Exception as exc:
            _set_job(job_id, {**_get_job(job_id),
                              "status": "error", "error": str(exc)})

    threading.Thread(target=_run, daemon=True).start()
    return jsonify({"job_id": job_id})


@app.route("/api/progress/<job_id>")
def api_progress(job_id):
    """Poll download progress."""
    job = _get_job(job_id)
    if not job:
        return jsonify({"error": "Unknown job"}), 404
    return jsonify(job)


@app.route("/api/file/<job_id>")
def api_file(job_id):
    """Serve the finished file for browser download, then clean up."""
    job = _get_job(job_id)
    if not job or job.get("status") != "done":
        return jsonify({"error": "File not ready"}), 404

    filepath = job.get("filepath")
    if not filepath or not os.path.exists(filepath):
        return jsonify({"error": "File missing"}), 404

    filename = os.path.basename(filepath)

    def _cleanup():
        try:
            tmp_dir = job.get("tmp_dir")
            if tmp_dir and os.path.exists(tmp_dir):
                shutil.rmtree(tmp_dir, ignore_errors=True)
            with _jobs_lock:
                _jobs.pop(job_id, None)
        except Exception:
            pass

    response = send_file(filepath, as_attachment=True,
                         download_name=filename)
    # Schedule cleanup after response is sent
    threading.Timer(30, _cleanup).start()
    return response


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
