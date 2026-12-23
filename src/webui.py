"""Local web interface for web2apk."""
import io, json, os, re, secrets, shutil, subprocess, sys, threading, time, zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import urllib.error
from urllib.parse import parse_qs, urlsplit

import importer
import web2apk as w

PORT = int(os.environ.get("WEB2APK_PORT", "8766"))
TOKEN = secrets.token_urlsafe(16)
PROJECTS = os.path.join(w.HOME, "web2apk-projects")
LIMIT = 200 * 1024 * 1024
BACKUP = (w.KEY, w.PASS, w.DB)
job = {"status": "idle", "log": "", "apk": "", "src": ""}
lock = threading.Lock()


def db():
    try:
        with open(w.DB) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def projects():
    saved = db()
    paths = [k for k in saved if os.path.exists(k)] + w.find_projects()
    if os.path.isdir(PROJECTS):
        paths += [os.path.join(PROJECTS, n) for n in sorted(os.listdir(PROJECTS)) if not n.startswith(".")]
    return [{"path": p, "label": saved.get(p, {}).get("name") or os.path.basename(p),
             "conf": saved.get(p, {}), "hint": importer.hints(p) if os.path.isdir(p) else {}, "npm": os.path.isfile(os.path.join(p, "package.json"))}
            for p in dict.fromkeys(paths)]


def clean(name):
    return re.sub(r"[^\w\-]", "_", name).strip("_")[:40] or "MyApp"


def upload(q, data):
    """kind=zip|file creates or updates a project; kind=icon sets icon.png."""
    kind, name = q.get("kind"), q.get("name", "")
    if kind == "icon":
        folder = q.get("path", "")
        if folder not in [p["path"] for p in projects()] or not os.path.isdir(folder):
            raise ValueError("folder")
        if not data.startswith(b"\x89PNG"):
            raise ValueError("png")
        with open(os.path.join(folder, "icon.png"), "wb") as f:
            f.write(data)
        return folder
    folder = os.path.join(PROJECTS, clean(q.get("project", "")))
    os.makedirs(folder, exist_ok=True)
    if kind == "file":
        base = os.path.basename(name)
        if base in ("", ".", ".."):
            raise ValueError("file")
        with open(os.path.join(folder, base), "wb") as f:
            f.write(data)
        return folder
    tmp = folder + ".new"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    try:
        archive = os.path.join(tmp, ".upload.zip")
        with open(archive, "wb") as f:
            f.write(data)
        with zipfile.ZipFile(archive) as z:
            z.extractall(tmp)
        os.remove(archive)
        entries = [e for e in os.listdir(tmp) if e != "__MACOSX"]
        root = tmp
        if len(entries) == 1 and os.path.isdir(os.path.join(tmp, entries[0])):
            root = os.path.join(tmp, entries[0])
        icon = os.path.join(folder, "icon.png")
        if os.path.isfile(icon) and not os.path.exists(os.path.join(root, "icon.png")):
            shutil.copy(icon, root)
        shutil.rmtree(folder)
        os.rename(root, folder)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return folder


def delete(path):
    """Only projects uploaded through this page can be deleted."""
    if os.path.dirname(path) != PROJECTS or not os.path.isdir(path) or os.path.basename(path) in ("", ".", ".."):
        raise ValueError("nodelete")
    shutil.rmtree(path)
    saved = db()
    saved.pop(path, None)
    with open(w.DB, "w") as f:
        json.dump(saved, f)


def backup():
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for f in BACKUP:
            if os.path.isfile(f):
                z.write(f, os.path.basename(f))
    return out.getvalue()


def restore(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = z.namelist()
        if not {"key.p12", "key.pass"} <= set(names):
            raise ValueError("badbackup")
        os.makedirs(w.BASE, exist_ok=True)
        # Keep what is being replaced
        if os.path.isfile(w.KEY):
            with open(os.path.join(w.BASE, f"before-restore-{int(time.time())}.zip"), "wb") as f:
                f.write(backup())
        for target in BACKUP:
            if os.path.basename(target) in names:
                with open(target, "wb") as f:
                    f.write(z.read(os.path.basename(target)))
        os.chmod(w.PASS, 0o600)


def save_settings(d):
    src = d.get("path", "")
    if src not in [p["path"] for p in projects()]:
        src = w.fix_path(src)
    if not os.path.exists(src):
        raise ValueError("missing")
    saved = db()
    c = dict(saved.get(src, {}))
    c["name"] = str(d.get("name", "")).strip().lstrip("@?") or "App"
    c["id"] = c.get("id") or str(d.get("id", "")).strip() or "com.myapp.a" + secrets.token_hex(4)
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+", c["id"]):
        raise ValueError("badid")
    c["orient"] = d.get("orient") if d.get("orient") in ("portrait", "landscape") else "auto"
    color = str(d.get("color", ""))
    c["color"] = color if re.fullmatch(r"#[0-9a-fA-F]{6}", color) else "#000000"
    for k in ("protect", "offline", "fullscreen", "awake", *w.PERMS):
        c[k] = d.get(k) is True
    c["exitText"] = str(d.get("exitText", ""))
    c["version"] = re.sub(r"[^\w.\-]", "", str(d.get("version", "")))[:20]
    saved[src] = c
    os.makedirs(w.BASE, exist_ok=True)
    with open(w.DB, "w") as f:
        json.dump(saved, f)
    return src


def build(src):
    try:
        p = subprocess.Popen([sys.executable, "-u", w.__file__, src], stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                             errors="replace", env={**os.environ, "WEB2APK_NOOPEN": "1"})
        for line in p.stdout:
            job["log"] = (job["log"] + line)[-6000:]
            m = re.match(r"Done: (.+\.apk)", line)
            if m:
                job["apk"] = m[1]
        job["status"] = "done" if p.wait() == 0 and job["apk"] else "error"
    except OSError as e:
        job.update(status="error", log=str(e))


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, data, ctype="application/json", code=200, extra=()):
        if ctype == "application/json":
            data = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def parts(self):
        u = urlsplit(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        host_ok = self.headers.get("Host") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")
        return u.path, q, host_ok

    def do_GET(self):
        path, q, host_ok = self.parts()
        if not host_ok:
            return self.send({}, code=403)
        if path == "/":
            return self.send(PAGE.encode(), "text/html; charset=utf-8")
        # The download link cannot send headers, so it carries the token in the URL
        if path == "/apk" and q.get("t") == TOKEN and os.path.isfile(job["apk"]):
            with open(job["apk"], "rb") as f:
                return self.send(f.read(), "application/vnd.android.package-archive",
                                 extra=[("Content-Disposition", 'attachment; filename="app.apk"')])
        if path == "/backup" and q.get("t") == TOKEN and os.path.isfile(w.KEY):
            return self.send(backup(), "application/zip",
                             extra=[("Content-Disposition", 'attachment; filename="web2apk-backup.zip"')])
        if path == "/state" and self.headers.get("X-Token") == TOKEN:
            return self.send({"projects": [{**p, "mine": os.path.dirname(p["path"]) == PROJECTS} for p in projects()],
                              "job": job, "key": os.path.isfile(w.KEY)})
        self.send({}, code=403)

    def do_POST(self):
        path, q, host_ok = self.parts()
        if not host_ok or self.headers.get("X-Token") != TOKEN:
            return self.send({}, code=403)
        size = int(self.headers.get("Content-Length") or 0)
        if size > LIMIT:
            return self.send({"error": "big"}, code=413)
        data = self.rfile.read(size)
        try:
            with lock:
                if job["status"] == "running":
                    raise ValueError("busy")
                if path == "/upload":
                    return self.send({"path": upload(q, data)})
                if path == "/import":
                    link = str(json.loads(data).get("url", ""))
                    return self.send({"path": importer.from_link(link, PROJECTS)})
                elif path == "/delete":
                    delete(json.loads(data).get("path", ""))
                elif path == "/restore":
                    restore(data)
                elif path == "/build":
                    src = save_settings(json.loads(data))
                    job.update(status="running", log="", apk="", src=src)
                    threading.Thread(target=build, args=(src,), daemon=True).start()
                elif path == "/install" and os.path.isfile(job["apk"]):
                    subprocess.run(["termux-open", job["apk"]])
            self.send({"ok": True})
        except urllib.error.URLError:
            self.send({"error": "fetch"}, code=400)
        except (ValueError, OSError, zipfile.BadZipFile) as e:
            self.send({"error": str(e)}, code=400)


with open(os.path.join(w.HERE, "ui.html"), encoding="utf-8") as _f:
    PAGE = _f.read()


def main():
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    except OSError:
        sys.exit("web2apk is already running. Return to its browser tab, or stop it with Ctrl+C.")
    link = f"http://127.0.0.1:{PORT}/?t={TOKEN}"
    print("web2apk is running. Keep Termux open. Stop: Ctrl+C\n" + link)
    if shutil.which("termux-open-url"):
        subprocess.run(["termux-open-url", link])
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
