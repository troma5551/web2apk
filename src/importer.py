"""Read web manifests and create projects from website or GitHub links."""
import html, io, json, os, re, shutil, tempfile, zipfile
import urllib.request
from urllib.parse import urljoin, urlsplit

LIMIT = 200 * 1024 * 1024
MANIFESTS = ("manifest.json", "manifest.webmanifest", "site.webmanifest")
ROOTS = ("", "public", "www", "dist", "build")


def fetch(url, limit=LIMIT):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Android) web2apk"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read(limit + 1)
        if len(data) > limit:
            raise ValueError("big")
        return data, r.geturl()


def find_manifest(project):
    """Return (manifest dict, its folder), or ({}, None)."""
    for root in ROOTS:
        for name in MANIFESTS:
            path = os.path.join(project, root, name)
            try:
                with open(path, encoding="utf-8-sig") as f:
                    m = json.load(f)
            except (OSError, ValueError):
                continue
            # package manifests of browser extensions and tools are not web apps
            if isinstance(m, dict) and any(k in m for k in ("icons", "start_url", "display", "theme_color")):
                return m, os.path.dirname(path)
    return {}, None


def hints(project):
    """Default settings taken from the project's web manifest."""
    m, _ = find_manifest(project)
    out = {}
    name = m.get("short_name") or m.get("name")
    if isinstance(name, str) and name.strip():
        out["name"] = name.strip().lstrip("@?")[:50]
    color = str(m.get("theme_color", ""))
    if re.fullmatch(r"#[0-9a-fA-F]{3}", color):
        color = "#" + "".join(c * 2 for c in color[1:])
    if re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        out["color"] = color
    orient = str(m.get("orientation", ""))
    for kind in ("portrait", "landscape"):
        if orient.startswith(kind):
            out["orient"] = kind
    return out


def icon_size(icon):
    m = re.match(r"(\d+)", str(icon.get("sizes", "")))
    return int(m[1]) if m else 0


def png_icons(manifest):
    icons = [i for i in manifest.get("icons", []) if isinstance(i, dict) and isinstance(i.get("src"), str)]
    return [i["src"] for i in sorted(icons, key=icon_size, reverse=True) if i["src"].split("?")[0].lower().endswith(".png")]


def manifest_icon(project):
    """PNG bytes of the biggest manifest icon stored inside the project, or None."""
    m, folder = find_manifest(project)
    inside = os.path.realpath(project) + os.sep
    for src in png_icons(m):
        rel = src.split("?")[0]
        base = project if rel.startswith("/") else folder
        path = os.path.realpath(os.path.join(base, rel.lstrip("/")))
        if path.startswith(inside) and os.path.isfile(path):
            with open(path, "rb") as f:
                return f.read()
    return None


def website(url, projects):
    """A project that shows an online https site, with an offline page."""
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        raise ValueError("badlink")
    data, final = fetch(url, 5 * 1024 * 1024)
    if urlsplit(final).scheme != "https":
        raise ValueError("badlink")
    page = data.decode("utf-8", "replace")
    host = urlsplit(final).hostname
    folder = os.path.join(projects, re.sub(r"[^\w\-]", "_", host)[:40])
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "url.txt"), "w", encoding="utf-8") as f:
        f.write(final)

    # Name, color and icon from the site itself
    manifest, base = {}, final
    links = {}
    for tag in re.findall(r"<link\b[^>]*>", page, re.I):
        attrs = dict((k.lower(), v) for k, _, v in re.findall(r"""([\w-]+)\s*=\s*(["'])(.*?)\2""", tag))
        if "href" in attrs:
            links.setdefault(attrs.get("rel", "").lower(), html.unescape(attrs["href"]))
    if "manifest" in links:
        try:
            base = urljoin(final, links["manifest"])
            manifest = json.loads(fetch(base, 1024 * 1024)[0].decode("utf-8-sig"))
        except (OSError, ValueError):
            manifest = {}
    if not isinstance(manifest, dict):
        manifest = {}
    title = re.search(r"<title[^>]*>(.*?)</title>", page, re.I | re.S)
    saved = {"name": manifest.get("short_name") or manifest.get("name")
             or (html.unescape(title[1]).strip()[:30] if title else host),
             "theme_color": manifest.get("theme_color", "#000000"),
             "orientation": manifest.get("orientation", "any")}
    with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump({**saved, "display": "standalone"}, f)
    candidates = [urljoin(base, s) for s in png_icons(manifest)]
    candidates += [urljoin(final, links[r]) for r in ("apple-touch-icon", "icon") if r in links]
    for icon in candidates:
        if not icon.startswith("https://"):
            continue
        try:
            data = fetch(icon, 5 * 1024 * 1024)[0]
        except (OSError, ValueError):
            continue
        if data.startswith(b"\x89PNG"):
            with open(os.path.join(folder, "icon.png"), "wb") as f:
                f.write(data)
            break
    offline = os.path.join(folder, "index.html")
    if not os.path.exists(offline):
        with open(offline, "w", encoding="utf-8") as f:
            f.write('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                    '<body style="font-family:sans-serif;text-align:center;padding-top:35vh;background:#0f1117;color:#fff">'
                    '<h2>No connection</h2><p dir="rtl">لا يوجد اتصال بالإنترنت</p>'
                    '<button style="font-size:18px;padding:12px 28px" onclick="history.back()">Retry</button>')
    return folder


def github(url, projects):
    """Download github.com/owner/repo, optionally /tree/branch/sub/folder."""
    m = re.fullmatch(r"https://github\.com/([\w.\-]+)/([\w.\-]+?)(?:\.git)?(?:/tree/([\w.\-]+)((?:/[\w.\- ]+)*))?/?", url)
    if not m:
        raise ValueError("badlink")
    owner, repo, branch, sub = m.groups()
    parts = [p for p in (sub or "").split("/") if p]
    if ".." in parts or ".." in (owner, repo, branch):
        raise ValueError("badlink")
    ref = "refs/heads/" + branch if branch else "HEAD"
    data = fetch(f"https://codeload.github.com/{owner}/{repo}/zip/{ref}")[0]
    name = re.sub(r"[^\w\-]", "_", parts[-1] if parts else repo)[:40]
    folder = os.path.join(projects, name)
    os.makedirs(projects, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=projects, prefix=".import-") as tmp:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > LIMIT:
                raise ValueError("big")
            z.extractall(tmp)
        root = os.path.join(tmp, os.listdir(tmp)[0], *parts)
        if not os.path.isdir(root):
            raise ValueError("missing")
        if not any(os.path.isfile(os.path.join(root, r, "index.html")) for r in ROOTS) \
                and not os.path.isfile(os.path.join(root, "package.json")):
            raise ValueError("noindex")
        shutil.rmtree(folder, ignore_errors=True)
        shutil.move(root, folder)
    return folder


def from_link(url, projects):
    url = url.strip()
    if urlsplit(url).hostname == "github.com":
        return github(url, projects)
    return website(url, projects)
