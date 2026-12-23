#!/usr/bin/env python3
"""web2apk: turn a folder of HTML/CSS/JS into a signed Android APK."""
import hashlib, json, os, re, secrets, shutil, struct, subprocess, sys, tempfile, zipfile, zlib
import urllib.request
from urllib.parse import urljoin
from xml.sax.saxutils import quoteattr

import importer

HOME = os.path.expanduser("~")
BASE = os.path.join(HOME, ".web2apk")
JAR = os.environ.get("ANDROID_JAR", os.path.join(BASE, "android.jar"))
KEY, PASS, DB = (os.path.join(BASE, n) for n in ("key.p12", "key.pass", "projects.json"))
SKIP = {"node_modules", ".git", ".env", ".gradle", "__pycache__"}

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "Main.java"), encoding="utf-8") as _f:
    JAVA = _f.read()


def run(*cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"\nFailed: {os.path.basename(cmd[0])}\n{(r.stdout + r.stderr)[-3000:]}")


def ask(text, default):
    try:
        return input(f"{text} [{default}]: ").strip() or default
    except EOFError:
        return default


def icon_png(seed):
    """A simple default icon: white circle on a colored square."""
    n, color = 192, bytes(40 + b % 160 for b in hashlib.sha1(seed.encode()).digest()[:3])
    rows = b"".join(
        b"\0" + b"".join(b"\xff\xff\xff" if (x - 96) ** 2 + (y - 96) ** 2 < 52 ** 2 else color
                         for x in range(n)) for y in range(n))
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def web_root(src, tmp):
    """Copy the project; run its npm build if it has one; return the folder with index.html."""
    work = os.path.join(tmp, "project")
    if os.path.isfile(src):
        if not zipfile.is_zipfile(src):
            sys.exit("Give a project folder or a .zip file.")
        unzipped = os.path.join(tmp, "unzipped")
        with zipfile.ZipFile(src) as z:
            z.extractall(unzipped)
        entries = [e for e in os.listdir(unzipped) if e != "__MACOSX"]
        if len(entries) == 1 and os.path.isdir(os.path.join(unzipped, entries[0])):
            unzipped = os.path.join(unzipped, entries[0])
        src = unzipped
    shutil.copytree(src, work, ignore=lambda d, names: [n for n in names if n in SKIP or n.endswith(".apk")])
    pkg = os.path.join(work, "package.json")
    if os.path.isfile(pkg):
        with open(pkg, encoding="utf-8") as f:
            has_build = "build" in json.load(f).get("scripts", {})
        if has_build:
            if not shutil.which("npm"):
                sys.exit("This project needs Node: pkg install nodejs")
            if ask("Run 'npm install' and 'npm run build' (runs the project's code)? y/n", "y") != "y":
                sys.exit("Build cancelled.")
            subprocess.run(["npm", "install"], cwd=work, check=True)
            subprocess.run(["npm", "run", "build"], cwd=work, check=True)
            for d in ("dist", "build", "out"):
                if os.path.isfile(os.path.join(work, d, "index.html")):
                    return os.path.join(work, d)
            sys.exit("Build finished but no dist/build/out folder with index.html was found.")
    for d in ("", "www", "public", "dist", "build"):
        if os.path.isfile(os.path.join(work, d, "index.html")):
            return os.path.join(work, d)
    sys.exit("No index.html found in the project.")


PERMS = {"camera": ["CAMERA"], "mic": ["RECORD_AUDIO", "MODIFY_AUDIO_SETTINGS"],
         "location": ["ACCESS_FINE_LOCATION", "ACCESS_COARSE_LOCATION"]}


CODE = (".js", ".mjs", ".html", ".htm", ".css", ".json")


def bundle_libs(root):
    """Download the online scripts and stylesheets used by HTML pages into the app."""
    pattern = re.compile(r"""(<(?:script\b[^>]*?\bsrc|link\b[^>]*?\bhref)\s*=\s*["'])((?:https:)?//[^"']+)(["'][^>]*>)""", re.I)
    for folder, _, names in os.walk(root):
        for n in names:
            if not n.lower().endswith((".html", ".htm")):
                continue
            page = os.path.join(folder, n)
            with open(page, encoding="utf-8", errors="surrogateescape") as f:
                html = f.read()

            def fetch(m):
                tag, url = m[0], m[2] if m[2].startswith("https:") else "https:" + m[2]
                is_css = tag.lower().startswith("<link")
                if is_css and "stylesheet" not in tag.lower():
                    return tag
                local = "_vendor/" + hashlib.sha1(url.encode()).hexdigest()[:12] + (".css" if is_css else ".js")
                try:
                    with urllib.request.urlopen(url, timeout=30) as r:
                        data = r.read(20 * 1024 * 1024)
                except (OSError, ValueError):
                    print("  Could not download, left online:", url)
                    return tag
                # Files referenced by the CSS (fonts, images) stay online
                if is_css:
                    text = data.decode("utf-8", "replace")
                    text = re.sub(r"""url\(\s*(["']?)(?!data:|https?:|//|#)([^"')]+)\1\s*\)""",
                                  lambda u: 'url("' + urljoin(url, u[2]) + '")', text)
                    data = text.encode()
                os.makedirs(os.path.join(root, "_vendor"), exist_ok=True)
                with open(os.path.join(root, local), "wb") as f:
                    f.write(data)
                print("  Bundled:", url)
                rel = os.path.relpath(os.path.join(root, local), folder)
                return re.sub(r"""\s(?:integrity|crossorigin)(?:\s*=\s*(["'])[^"']*\1)?""", "", m[1] + rel + m[3])

            html = pattern.sub(fetch, html)
            with open(page, "w", encoding="utf-8", errors="surrogateescape") as f:
                f.write(html)


def protect_file(path, key, tmp):
    """Minify JavaScript when terser is available, then AES-256 encrypt. Returns iv + data."""
    if path.endswith((".js", ".mjs")) and not path.endswith(".min.js") and shutil.which("terser"):
        small = os.path.join(tmp, "min.js")
        extra = ["--module"] if path.endswith(".mjs") else []
        if subprocess.run(["terser", path, "-c", "-m", *extra, "-o", small], capture_output=True).returncode == 0:
            path = small
    iv, out = secrets.token_bytes(16), os.path.join(tmp, "enc.bin")
    run("openssl", "enc", "-aes-256-cbc", "-K", key.hex(), "-iv", iv.hex(), "-in", path, "-out", out)
    with open(out, "rb") as f:
        return iv + f.read()


def find_projects():
    found = []
    for top in (HOME, os.path.join(HOME, "storage", "downloads")):
        if not os.path.isdir(top):
            continue
        for n in sorted(os.listdir(top)):
            d = os.path.join(top, n)
            if n.startswith(".") or n in ("storage", "APK"):
                continue
            if n.lower().endswith(".zip") or (os.path.isdir(d) and any(
                    os.path.isfile(os.path.join(d, x)) for x in ("index.html", "package.json", "www/index.html"))):
                found.append(d)
    return found


def fix_path(text):
    text = text.strip().strip("'\"")
    if text.startswith("~/data/data/"):
        text = text[1:]
    return os.path.abspath(os.path.expanduser(text))


def menu(db):
    items = list(dict.fromkeys([k for k in db if os.path.exists(k)] + find_projects()))
    print("\n=== web2apk ===")
    for i, d in enumerate(items, 1):
        print(f"  {i}) {db.get(d, {}).get('name', os.path.basename(d))}   {d.replace(HOME, '~')}")
    print("  n) New project    b) Backup signing key    q) Quit")
    c = input("Choose a number, or paste a path: ").strip()
    if c == "q":
        sys.exit()
    if c == "b":
        dest = os.path.join(HOME, "storage", "downloads", "web2apk-backup")
        os.makedirs(dest, exist_ok=True)
        for f in (KEY, PASS, DB):
            if os.path.isfile(f):
                shutil.copy(f, dest)
        sys.exit("Saved to Download/web2apk-backup. Move it somewhere private: it holds your signing key.")
    if c == "n":
        d = os.path.join(HOME, re.sub(r"[^\w\-]", "", input("Folder name: ")) or "MyApp")
        os.makedirs(d, exist_ok=True)
        index = os.path.join(d, "index.html")
        if not os.path.exists(index):
            with open(index, "w", encoding="utf-8") as f:
                f.write('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                        '<h1>My App</h1><button onclick="App.toast(\'Hello\')">Test</button>')
        return d, False
    edit = False
    if c.isdigit() and 0 < int(c) <= len(items):
        c = items[int(c) - 1]
        if c in db:
            edit = ask("Change settings? y/n", "n") == "y"
    return fix_path(c), edit


def yes(text, old):
    return ask(text + " y/n", "y" if old else "n").lower() == "y"


def settings(src, old):
    default = os.path.splitext(os.path.basename(src))[0]
    hint = importer.hints(src) if os.path.isdir(src) else {}
    default = hint.get("name", default)
    old = {**hint, **old}
    c = dict(old)
    c["name"] = ask("App name", old.get("name", default)).lstrip("@?") or "App"
    if not old.get("id"):
        slug = re.sub(r"[^a-z0-9]", "", c["name"].lower()) or hashlib.sha1(c["name"].encode()).hexdigest()[:8]
        c["id"] = ask("Package ID", "com.myapp.a" + slug)
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+", c["id"]):
        sys.exit("Bad package ID. Example: com.myname.game")
    c["orient"] = ask("Orientation: auto / portrait / landscape", old.get("orient", "auto"))
    if c["orient"] not in ("portrait", "landscape"):
        c["orient"] = "auto"
    c["color"] = ask("Top bar color (#RRGGBB)", old.get("color", "#000000"))
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", c["color"]):
        c["color"] = "#000000"
    c["fullscreen"] = yes("Full screen (hide the bars)?", old.get("fullscreen"))
    c["awake"] = yes("Keep the screen on?", old.get("awake"))
    for k in PERMS:
        c[k] = yes(f"Allow {k}?", old.get(k))
    c["protect"] = yes("Encrypt the code?", old.get("protect", True))
    c["offline"] = yes("Bundle online libraries into the app?", old.get("offline"))
    c["exitText"] = ask("Exit message", old.get("exitText", "Press back again to exit"))
    return c


def main():
    if not os.path.isfile(JAR):
        sys.exit("android.jar is missing. Run the installer again.")
    os.makedirs(BASE, exist_ok=True)
    db = {}
    if os.path.isfile(DB):
        with open(DB) as f:
            db = json.load(f)
    args = sys.argv[1:]
    edit = "-e" in args
    args = [a for a in args if a != "-e"]
    if args:
        src = fix_path(args[0])
    else:
        src, edit = menu(db)
    if not os.path.exists(src):
        sys.exit("Not found: " + src)
    old = db.get(src, {})
    # A saved project is rebuilt without questions; -e changes its settings
    conf = old if old.get("color") and not edit else settings(src, old)
    name, appid, orient = conf["name"], conf["id"], conf["orient"]
    code = old.get("code", 0) + 1
    version = re.sub(r"[^\w.\-]", "", conf.get("version", "")) or f"1.{code}"
    print(f"\nBuilding {name} (version {version})")

    with tempfile.TemporaryDirectory(dir=BASE) as tmp:
        root = web_root(src, tmp)
        p = lambda *a: os.path.join(tmp, *a)
        for d in ("res/mipmap-xxxhdpi", "java", "classes", "dex"):
            os.makedirs(p(d), exist_ok=True)

        icon = os.path.join(tmp, "project", "icon.png")
        data = None
        if os.path.isfile(icon):
            with open(icon, "rb") as f:
                data = f.read()
        if not data:
            data = importer.manifest_icon(os.path.join(tmp, "project"))
        if not data or not data.startswith(b"\x89PNG"):
            data = icon_png(appid)
        with open(p("res/mipmap-xxxhdpi/icon.png"), "wb") as f:
            f.write(data)

        orientation = "" if orient == "auto" else f'android:screenOrientation="{orient}"'
        os.makedirs(p("res/values"), exist_ok=True)
        with open(p("res/values/styles.xml"), "w") as f:
            f.write(f'''<resources><style name="App" parent="@android:style/Theme.DeviceDefault.NoActionBar">
<item name="android:windowBackground">@drawable/splash</item></style>
<color name="bg">{conf["color"]}</color></resources>''')
        os.makedirs(p("res/drawable"), exist_ok=True)
        with open(p("res/drawable/splash.xml"), "w") as f:
            f.write('''<layer-list xmlns:android="http://schemas.android.com/apk/res/android">
<item android:drawable="@color/bg"/>
<item><bitmap android:gravity="center" android:src="@mipmap/icon"/></item></layer-list>''')
        perms = "".join(f'<uses-permission android:name="android.permission.{x}"/>'
                        for k, v in PERMS.items() if conf.get(k) for x in v)
        if perms:
            perms += '<uses-feature android:name="android.hardware.camera" android:required="false"/>'
        with open(p("AndroidManifest.xml"), "w", encoding="utf-8") as f:
            f.write(f'''<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="{appid}" android:versionCode="{code}" android:versionName="{version}">
  <uses-sdk android:minSdkVersion="24" android:targetSdkVersion="34"/>
  <uses-permission android:name="android.permission.INTERNET"/>
  <uses-permission android:name="android.permission.VIBRATE"/>
  {perms}
  <application android:label={quoteattr(name)} android:icon="@mipmap/icon"
      android:theme="@style/App">
    <activity android:name="com.web2apk.shell.Main" android:exported="true" {orientation}
        android:windowSoftInputMode="adjustResize"
        android:configChanges="orientation|screenSize|screenLayout|smallestScreenSize|keyboard|keyboardHidden|uiMode">
      <intent-filter>
        <action android:name="android.intent.action.MAIN"/>
        <category android:name="android.intent.category.LAUNCHER"/>
      </intent-filter>
    </activity>
  </application>
</manifest>
''')
        protect = conf.get("protect", True)
        key, mask = secrets.token_bytes(32), secrets.token_bytes(32)
        k1 = bytes(a ^ b for a, b in zip(key, mask)).hex() if protect else ""
        with open(p("java/Main.java"), "w") as f:
            f.write(JAVA.replace("@K1@", k1).replace("@K2@", mask.hex() if protect else ""))
        if conf.get("offline"):
            print("Bundling online libraries...")
            bundle_libs(root)

        link = os.path.join(tmp, "project", "url.txt")
        site = ""
        if os.path.isfile(link):
            with open(link, encoding="utf-8") as f:
                site = f.read().strip()
            if not site.startswith("https://"):
                sys.exit("url.txt must contain an https:// address.")
        print("[1/4] Resources...")
        run("aapt2", "compile", "--dir", p("res"), "-o", p("res.zip"))
        run("aapt2", "link", "-I", JAR, "--manifest", p("AndroidManifest.xml"),
            "-o", p("base.apk"), p("res.zip"))
        print("[2/4] Code...")
        run("javac", "-nowarn", "-encoding", "utf-8", "-source", "8", "-target", "8",
            "-classpath", JAR, "-d", p("classes"), p("java/Main.java"))
        classes = [os.path.join(d, n) for d, _, ns in os.walk(p("classes")) for n in ns]
        run("d8", "--release", "--min-api", "24", "--lib", JAR, "--output", p("dex"), *classes)

        print("[3/4] Adding your files...")
        with zipfile.ZipFile(p("base.apk"), "a", zipfile.ZIP_DEFLATED) as z:
            z.write(p("dex/classes.dex"), "classes.dex")
            z.writestr("assets/config.json", json.dumps({**conf, "url": site}))
            for d, _, ns in os.walk(root):
                for n in ns:
                    full = os.path.join(d, n)
                    if n == "url.txt":
                        continue
                    entry = "assets/www/" + os.path.relpath(full, root)
                    if protect and n.lower().endswith(CODE):
                        z.writestr(entry + ".w2e", protect_file(full, key, tmp))
                    else:
                        z.write(full, entry)

        print("[4/4] Signing...")
        if not os.path.isfile(KEY):
            password = secrets.token_hex(16)
            with open(PASS, "w") as f:
                f.write(password)
            os.chmod(PASS, 0o600)
            run("keytool", "-genkeypair", "-keystore", KEY, "-storetype", "PKCS12",
                "-storepass:file", PASS, "-alias", "app", "-keyalg", "RSA", "-keysize", "2048",
                "-validity", "10000", "-dname", "CN=web2apk")
        run("zipalign", "-f", "4", p("base.apk"), p("aligned.apk"))
        dl = os.path.join(HOME, "storage", "downloads")
        out_dir = os.path.join(dl if os.path.isdir(dl) else HOME, "APK")
        os.makedirs(out_dir, exist_ok=True)
        out = os.path.join(out_dir, (re.sub(r"[^\w\- ]", "", name).strip() or "app") + f"-{version}.apk")
        run("apksigner", "sign", "--ks", KEY, "--ks-pass", "file:" + PASS,
            "--out", p("signed.apk"), p("aligned.apk"))
        run("apksigner", "verify", p("signed.apk"))
        shutil.copyfile(p("signed.apk"), out)

    db[src] = {**conf, "code": code}
    with open(DB, "w") as f:
        json.dump(db, f)
    print(f"\nDone: {out}  ({os.path.getsize(out) / 1048576:.1f} MB)")
    if shutil.which("termux-open") and not os.environ.get("WEB2APK_NOOPEN") and ask("Open it to install now? y/n", "y") == "y":
        subprocess.run(["termux-open", out])


if __name__ == "__main__":
    try:
        if len(sys.argv) == 1:
            import webui
            webui.main()
        else:
            if sys.argv[1:] == ["cli"]:
                del sys.argv[1:]
            main()
    except KeyboardInterrupt:
        sys.exit("\nCancelled.")
    except subprocess.CalledProcessError:
        sys.exit("The project's npm build failed (see the messages above).")
