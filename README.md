<div align="center">

<img src="docs/banner.svg" alt="web2apk: turn your website into an Android app, on your phone" width="100%">

<br>

![Platform](https://img.shields.io/badge/platform-Termux-000000?style=for-the-badge&logo=gnubash&logoColor=white)
![Android](https://img.shields.io/badge/Android-7.0%2B-3DDC84?style=for-the-badge&logo=android&logoColor=white)
![Python](https://img.shields.io/badge/Python-3-3776AB?style=for-the-badge&logo=python&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-5B8CFF?style=for-the-badge)

**No PC. No Android Studio. Just your phone.**

[Quick start](#-quick-start) · [Features](#-features) · [JavaScript API](#-javascript-api) · [FAQ](#-faq) · [العربية](README.ar.md)

</div>

---

## 🚀 Quick start

Install [Termux](https://f-droid.org/packages/com.termux/), paste this one line, and allow storage access when asked:

```bash
pkg install -y git && git clone https://github.com/troma5551/web2apk && bash web2apk/install.sh
```

Then run:

```bash
web2apk
```

| 1️⃣ Pick | 2️⃣ Set | 3️⃣ Build |
|:---:|:---:|:---:|
| Try the `hello` example or upload your ZIP | Name, icon, permissions | Download the APK and install it |

## 📸 Screenshots

<div align="center">
<img src="docs/screenshot-en.png" alt="English interface" width="45%">
&nbsp;&nbsp;
<img src="docs/screenshot-ar.png" alt="Arabic interface" width="45%">
</div>

## ✨ Features

| | |
|---|---|
| 🖱️ **Web interface** | Build from your browser, in English or Arabic |
| 📱 **Feels like an app** | No address bar, splash screen, optional full screen |
| 🔒 **Code encryption** | HTML, CSS, JS and JSON encrypted with AES-256 |
| 📴 **Offline ready** | Can bundle online scripts and stylesheets into the APK |
| 🎛️ **Permissions** | Camera, microphone and location when you need them |
| 🏷️ **Versions** | Each version number gets its own APK file |
| 🔑 **Backup** | Save and restore your signing key in one tap |
| 🔗 **Website to app** | Paste an `https://` link to a site you own, with an offline page |
| 🐙 **GitHub import** | Paste a repository or folder link |
| 🧾 **Web manifest** | Name, color, orientation and icon are read automatically |
| ⚛️ **Frameworks** | Runs `npm run build` for React, Vue and similar |

## 📁 Your project

```
my-app/
├── index.html   ← required
├── style.css
├── script.js
└── icon.png     ← optional, becomes the app icon
```

Prefer the terminal? `web2apk path/to/my-app` builds it, and `-e` changes its settings.

## 🧩 JavaScript API

Your app gets a `window.App` object after the page loads:

```js
App.toast("Saved!");
App.vibrate(100);
App.share("Check this out");
App.copy("Copied text");
App.save("notes.txt", "Hello");
App.exit();
```

## ❓ FAQ

<details><summary><b>Can my code be stolen?</b></summary><br>

Encryption stops casual copying. The key is inside the APK, so a skilled person can still recover the code. Never ship passwords or secret keys.
</details>

<details><summary><b>Do PHP, Python or Node servers work?</b></summary><br>

No. The app runs HTML, CSS and JavaScript. Host server code online and call it from your app.
</details>

<details><summary><b>Can I publish on Google Play?</b></summary><br>

Not with this tool. It makes APK files for direct install, while Google Play requires AAB for new apps.
</details>

<details><summary><b>Why do I need a backup?</b></summary><br>

Android only updates an app signed with the same key. If you lose the key, users must uninstall the app first.
</details>

## 🔄 Update

```bash
web2apk update
```

## 🤝 Contributing

Found a bug or have an idea? [Open an issue](https://github.com/troma5551/web2apk/issues).

The installer downloads `android.jar` from [Sable/android-platforms](https://github.com/Sable/android-platforms).

<div align="center">

**If web2apk helped you, give it a ⭐**

Made by [troma5551](https://github.com/troma5551) · [MIT License](LICENSE)

</div>
