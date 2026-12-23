package com.web2apk.shell;

import android.app.*;
import android.os.*;
import android.net.Uri;
import android.content.*;
import android.view.*;
import android.webkit.*;
import android.widget.EditText;
import java.io.*;
import org.json.*;

public class Main extends Activity {
    static final String HOST = "appassets.androidplatform.net";
    static final String K1 = "@K1@", K2 = "@K2@";
    WebView web;
    ValueCallback<Uri[]> files;
    JSONObject cfg = new JSONObject();
    final String token = java.util.UUID.randomUUID().toString();
    PermissionRequest webRequest;
    GeolocationPermissions.Callback geoCallback;
    String geoOrigin;
    long lastBack;
    String site = "";
    boolean offline;

    // The app's own files, or the website it was made for
    boolean own(String host) {
        if (HOST.equals(host)) return true;
        if (site.isEmpty() || host == null) return false;
        String s = Uri.parse(site).getHost().replaceFirst("^www\\.", "");
        return host.equals(s) || host.endsWith("." + s);
    }

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        try (InputStream in = getAssets().open("config.json")) {
            cfg = new JSONObject(new java.util.Scanner(in, "UTF-8").useDelimiter("\\A").next());
        } catch (Exception e) { }
        site = cfg.optString("url");
        final int color = android.graphics.Color.parseColor(cfg.optString("color", "#000000"));
        getWindow().setStatusBarColor(color);
        boolean light = android.graphics.Color.luminance(color) > 0.5;
        if (light) getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR);
        if (cfg.optBoolean("awake")) getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        web = new WebView(this);
        web.setBackgroundColor(color);
        web.addJavascriptInterface(new Bridge(), "_native");
        setContentView(web);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setGeolocationEnabled(true);
        s.setAllowFileAccess(false);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setSupportZoom(false);
        s.setTextZoom(100);
        web.setOverScrollMode(View.OVER_SCROLL_NEVER);
        web.setVerticalScrollBarEnabled(false);
        web.setHorizontalScrollBarEnabled(false);
        web.setHapticFeedbackEnabled(false);

        web.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                if (!HOST.equals(u.getHost())) return null;
                String p = u.getPath();
                if (p == null || p.equals("/")) p = "/index.html";
                if (p.endsWith("/")) p += "index.html";
                p = p.substring(1);
                InputStream in = open(p);
                if (in == null && p.substring(p.lastIndexOf('/') + 1).indexOf('.') < 0) {
                    p = "index.html";
                    in = open(p);
                }
                if (in == null)
                    return new WebResourceResponse("text/plain", "utf-8", 404, "Not Found",
                            null, new ByteArrayInputStream(new byte[0]));
                return new WebResourceResponse(mime(p), "utf-8", in);
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                if (own(r.getUrl().getHost())) return false;
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, r.getUrl()));
                } catch (Exception e) { }
                return true;
            }

            @Override
            public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
                if (!site.isEmpty() && r.isForMainFrame() && !HOST.equals(r.getUrl().getHost())) {
                    offline = true;
                    v.loadUrl("https://" + HOST + "/index.html");
                }
            }

            @Override
            public void onPageFinished(WebView v, String url) {
                getWindow().setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(color));
                v.evaluateJavascript("(function(){var s=document.createElement('style');"
                    + "s.textContent='*{-webkit-tap-highlight-color:transparent}"
                    + "body{-webkit-user-select:none;-webkit-touch-callout:none}"
                    + "input,textarea,[contenteditable]{-webkit-user-select:text}';"
                    + "document.head.appendChild(s)})()", null);
                if (url.startsWith("https://" + HOST + "/"))
                    v.evaluateJavascript(bridgeScript(), null);
            }
        });

        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams params) {
                if (files != null) files.onReceiveValue(null);
                files = cb;
                try {
                    startActivityForResult(params.createIntent(), 1);
                } catch (Exception e) {
                    files = null;
                    return false;
                }
                return true;
            }

            @Override
            public void onPermissionRequest(PermissionRequest r) {
                if (!own(r.getOrigin().getHost())) { r.deny(); return; }
                java.util.List<String> need = new java.util.ArrayList<>();
                for (String res : r.getResources()) {
                    if (res.equals(PermissionRequest.RESOURCE_VIDEO_CAPTURE)) need.add("android.permission.CAMERA");
                    if (res.equals(PermissionRequest.RESOURCE_AUDIO_CAPTURE)) need.add("android.permission.RECORD_AUDIO");
                }
                if (need.isEmpty()) { r.deny(); return; }
                webRequest = r;
                requestPermissions(need.toArray(new String[0]), 2);
            }

            @Override
            public void onGeolocationPermissionsShowPrompt(String origin, GeolocationPermissions.Callback cb) {
                if (!own(Uri.parse(origin).getHost())) { cb.invoke(origin, false, false); return; }
                geoOrigin = origin;
                geoCallback = cb;
                requestPermissions(new String[]{"android.permission.ACCESS_FINE_LOCATION",
                        "android.permission.ACCESS_COARSE_LOCATION"}, 3);
            }

            // Dialogs without the "page says" title
            @Override
            public boolean onJsAlert(WebView v, String url, String msg, final JsResult res) {
                new AlertDialog.Builder(Main.this).setMessage(msg)
                    .setPositiveButton(android.R.string.ok, (d, w) -> res.confirm())
                    .setOnCancelListener(d -> res.cancel()).show();
                return true;
            }

            @Override
            public boolean onJsConfirm(WebView v, String url, String msg, final JsResult res) {
                new AlertDialog.Builder(Main.this).setMessage(msg)
                    .setPositiveButton(android.R.string.ok, (d, w) -> res.confirm())
                    .setNegativeButton(android.R.string.cancel, (d, w) -> res.cancel())
                    .setOnCancelListener(d -> res.cancel()).show();
                return true;
            }

            @Override
            public boolean onJsPrompt(WebView v, String url, String msg, String def, final JsPromptResult res) {
                final EditText input = new EditText(Main.this);
                input.setText(def);
                new AlertDialog.Builder(Main.this).setMessage(msg).setView(input)
                    .setPositiveButton(android.R.string.ok, (d, w) -> res.confirm(input.getText().toString()))
                    .setNegativeButton(android.R.string.cancel, (d, w) -> res.cancel())
                    .setOnCancelListener(d -> res.cancel()).show();
                return true;
            }
        });
        web.loadUrl(site.isEmpty() ? "https://" + HOST + "/index.html" : site);
    }

    // window.App for the app's own pages; download links are saved natively
    String bridgeScript() {
        return "(function(){if(window.App)return;var n=window._native,t='" + token + "';"
            + "window.App={toast:function(m){n.toast(t,String(m))},vibrate:function(ms){n.vibrate(t,ms||50)},"
            + "share:function(x){n.share(t,String(x))},copy:function(x){n.copy(t,String(x))},"
            + "exit:function(){n.exit(t)},save:function(name,data,type){"
            + "var r=new FileReader();r.onload=function(){n.save(t,String(name),r.result.split(',')[1]||'')};"
            + "r.readAsDataURL(data instanceof Blob?data:new Blob([data],{type:type||'text/plain'}))}};"
            + "function dl(a){if(!a||!a.hasAttribute('download')||!/^(blob|data):/.test(a.href))return false;"
            + "fetch(a.href).then(function(r){return r.blob()}).then(function(b){App.save(a.download||'file',b)});return true}"
            + "document.addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('a');"
            + "if(dl(a))e.preventDefault()},true);"
            + "var c=HTMLAnchorElement.prototype.click;HTMLAnchorElement.prototype.click=function(){if(!dl(this))c.call(this)};"
            + "window.dispatchEvent(new Event('appready'))})()";
    }

    class Bridge {
        @JavascriptInterface
        public void toast(String t, final String m) {
            if (!token.equals(t)) return;
            runOnUiThread(() -> android.widget.Toast.makeText(Main.this, m, android.widget.Toast.LENGTH_SHORT).show());
        }

        @JavascriptInterface
        public void vibrate(String t, int ms) {
            if (!token.equals(t)) return;
            ((Vibrator) getSystemService(VIBRATOR_SERVICE)).vibrate(Math.max(1, Math.min(ms, 5000)));
        }

        @JavascriptInterface
        public void share(String t, String text) {
            if (!token.equals(t)) return;
            Intent i = new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text);
            startActivity(Intent.createChooser(i, null));
        }

        @JavascriptInterface
        public void copy(String t, String text) {
            if (!token.equals(t)) return;
            ((ClipboardManager) getSystemService(CLIPBOARD_SERVICE))
                .setPrimaryClip(ClipData.newPlainText("text", text));
        }

        @JavascriptInterface
        public void exit(String t) {
            if (token.equals(t)) finish();
        }

        @JavascriptInterface
        public void save(String t, String name, String base64) {
            if (!token.equals(t)) return;
            name = name.replaceAll("[\\\\/:*?\"<>|]", "_");
            try {
                byte[] data = android.util.Base64.decode(base64, android.util.Base64.DEFAULT);
                OutputStream out;
                if (Build.VERSION.SDK_INT >= 29) {
                    ContentValues v = new ContentValues();
                    v.put("_display_name", name);
                    String ext = name.substring(name.lastIndexOf('.') + 1);
                    v.put("mime_type", mime("x." + ext));
                    out = getContentResolver().openOutputStream(getContentResolver()
                        .insert(android.provider.MediaStore.Downloads.EXTERNAL_CONTENT_URI, v));
                } else {
                    out = new FileOutputStream(new File(getExternalFilesDir(null), name));
                }
                try (OutputStream o = out) { o.write(data); }
                toast(token, "\u2713 " + name);
            } catch (Exception e) {
                toast(token, "Save failed");
            }
        }
    }

    @Override
    public void onRequestPermissionsResult(int req, String[] names, int[] results) {
        boolean any = false;
        for (int r : results) any |= r == 0;
        if (req == 2 && webRequest != null) {
            java.util.List<String> ok = new java.util.ArrayList<>();
            for (String res : webRequest.getResources()) {
                String p = res.equals(PermissionRequest.RESOURCE_VIDEO_CAPTURE) ? "android.permission.CAMERA"
                    : res.equals(PermissionRequest.RESOURCE_AUDIO_CAPTURE) ? "android.permission.RECORD_AUDIO" : null;
                if (p != null && checkSelfPermission(p) == 0) ok.add(res);
            }
            if (ok.isEmpty()) webRequest.deny(); else webRequest.grant(ok.toArray(new String[0]));
            webRequest = null;
        }
        if (req == 3 && geoCallback != null) {
            geoCallback.invoke(geoOrigin, any, false);
            geoCallback = null;
        }
    }

    @Override
    public void onWindowFocusChanged(boolean focus) {
        super.onWindowFocusChanged(focus);
        if (focus && cfg.optBoolean("fullscreen"))
            getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                | View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_LAYOUT_STABLE);
    }

    InputStream open(String p) {
        if (!K1.isEmpty()) {
            try (InputStream in = getAssets().open("www/" + p + ".w2e")) {
                ByteArrayOutputStream all = new ByteArrayOutputStream();
                byte[] buf = new byte[16384];
                for (int n; (n = in.read(buf)) > 0; ) all.write(buf, 0, n);
                byte[] data = all.toByteArray(), key = new byte[32];
                for (int i = 0; i < 32; i++)
                    key[i] = (byte) (Integer.parseInt(K1.substring(i * 2, i * 2 + 2), 16)
                                   ^ Integer.parseInt(K2.substring(i * 2, i * 2 + 2), 16));
                javax.crypto.Cipher c = javax.crypto.Cipher.getInstance("AES/CBC/PKCS5Padding");
                c.init(javax.crypto.Cipher.DECRYPT_MODE, new javax.crypto.spec.SecretKeySpec(key, "AES"),
                        new javax.crypto.spec.IvParameterSpec(data, 0, 16));
                return new ByteArrayInputStream(c.doFinal(data, 16, data.length - 16));
            } catch (Exception e) { }
        }
        try {
            return getAssets().open("www/" + p);
        } catch (IOException e) {
            return null;
        }
    }

    static String mime(String p) {
        String e = p.substring(p.lastIndexOf('.') + 1).toLowerCase(java.util.Locale.ROOT);
        switch (e) {
            case "html": case "htm": return "text/html";
            case "js": case "mjs": return "text/javascript";
            case "css": return "text/css";
            case "json": return "application/json";
            case "svg": return "image/svg+xml";
            case "wasm": return "application/wasm";
        }
        String m = MimeTypeMap.getSingleton().getMimeTypeFromExtension(e);
        return m != null ? m : "application/octet-stream";
    }

    @Override
    protected void onActivityResult(int req, int result, Intent data) {
        if (req == 1 && files != null) {
            files.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(result, data));
            files = null;
        }
    }

    @Override
    public void onBackPressed() {
        if (web.canGoBack()) { web.goBack(); return; }
        if (System.currentTimeMillis() - lastBack < 2000) { super.onBackPressed(); return; }
        lastBack = System.currentTimeMillis();
        android.widget.Toast.makeText(this, cfg.optString("exitText"), android.widget.Toast.LENGTH_SHORT).show();
    }

    @Override
    protected void onPause() { super.onPause(); web.onPause(); }

    @Override
    protected void onResume() { super.onResume(); web.onResume(); }
}
