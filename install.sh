#!/usr/bin/env bash
# web2apk installer for Termux. Safe to run again (that is how you update).
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
APP="$HOME/.web2apk"
JAR_SHA=6cea1df3efb77103ac3e2beb9bf4718964b0e0869ab16d39d29d5cbae1c147ad
[ -n "$PREFIX" ] && command -v pkg >/dev/null || { echo "Run this inside Termux."; exit 1; }

[ -d "$HOME/storage" ] || { echo "Allow storage access when asked."; termux-setup-storage; sleep 5; }

echo "[1/3] Installing tools..."
pkg update -y
pkg install -y python openjdk-21 aapt aapt2 d8 apksigner curl git openssl-tool nodejs
npm install -g terser || echo "terser not installed: JavaScript will not be minified"

echo "[2/3] Android library..."
mkdir -p "$APP" "$HOME/web2apk-projects"
if ! echo "$JAR_SHA  $APP/android.jar" | sha256sum -c --status 2>/dev/null; then
  curl -fL -o "$APP/android.jar.part" https://raw.githubusercontent.com/Sable/android-platforms/master/android-34/android.jar
  echo "$JAR_SHA  $APP/android.jar.part" | sha256sum -c --status || { echo "Download is damaged, run again."; exit 1; }
  mv "$APP/android.jar.part" "$APP/android.jar"
fi

echo "[3/3] Installing web2apk..."
cp "$HERE"/src/* "$APP"/
[ -e "$HOME/web2apk-projects/hello" ] || cp -r "$HERE/examples/hello" "$HOME/web2apk-projects/hello"
cat > "$PREFIX/bin/web2apk" <<CMD
#!$PREFIX/bin/bash
if [ "\$1" = update ]; then
  git -C "$HERE" pull && exec bash "$HERE/install.sh"
  exit 1
fi
exec python "$APP/web2apk.py" "\$@"
CMD
chmod +x "$PREFIX/bin/web2apk"
echo
echo "Done! Type: web2apk"
