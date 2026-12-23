# 📦 web2apk

Turn a HTML / CSS / JavaScript project into an Android APK, on your phone, inside Termux.

[العربية](README.ar.md)

## Install

Get Termux from F-Droid or GitHub, then paste:

```bash
pkg install -y git && git clone https://github.com/troma5551/web2apk && bash web2apk/install.sh
```

## Use

1. Type `web2apk`. A page opens in your browser.
2. Choose the `hello` example, or upload your project (ZIP).
3. Tap **Build APK**, then **Download APK** and open it.

Your project needs an `index.html`. An `icon.png` next to it becomes the app icon.

## Features

- English and Arabic interface
- Code encryption, offline bundling of online libraries
- Splash screen, full screen, versions, camera / microphone / location
- One-tap backup and restore of your signing key

Inside your app: `App.toast(text)`, `App.vibrate(ms)`, `App.share(text)`, `App.copy(text)`, `App.save(name, data)`, `App.exit()`.

## Update

```bash
web2apk update
```

## Good to know

- Save a **backup** (in the web page). Without your key you cannot update installed apps.
- Encryption stops casual copying only. Never put passwords or secret keys in your code.
- Server code (PHP, Python, Node) does not run inside the app.
- APK files are for direct install. Google Play needs AAB, which this tool does not make.
- The installer downloads `android.jar` from [Sable/android-platforms](https://github.com/Sable/android-platforms).
