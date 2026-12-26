package io.bostonai.appendix;

import android.app.Activity;
import android.os.*;
import android.webkit.*;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;
import org.json.*;

/** One ephemeral, headless WebView per computation. No app bridge, credentials, or remote pages. */
final class OfflineRunner {
    private static final String ROOT = "https://appassets.androidplatform.net/";
    private static final Set<String> FILES = new HashSet<>(Arrays.asList(
        "shell.html","shell.js","runner.js","pyodide.js","pyodide.asm.js",
        "pyodide.asm.wasm","python_stdlib.zip","pyodide-lock.json"));
    private final Activity owner;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final CountDownLatch done = new CountDownLatch(1);
    private WebView web;
    private String output = "{\"ok\":false,\"timed_out\":true,\"stderr\":\"Offline worker timed out\"}";

    OfflineRunner(Activity owner) { this.owner = owner; }

    String run(String source) throws InterruptedException {
        ui.post(() -> {
            try { start(source); }
            catch (Exception e) { fail("WebView is unavailable. Update Android System WebView."); }
        });
        try { done.await(22, TimeUnit.SECONDS); return output; }
        finally { ui.post(() -> { if (web != null) { web.destroy(); web = null; } }); }
    }
    private void fail(String reason) {
        output = "{\"ok\":false,\"stderr\":" + JSONObject.quote(reason) + "}";
        done.countDown();
    }
    private void start(String source) {
        web = new WebView(owner);
        WebSettings s = web.getSettings();
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setBlockNetworkLoads(true);
        s.setJavaScriptEnabled(true);
        s.setCacheMode(WebSettings.LOAD_NO_CACHE);
        web.setWebViewClient(new WebViewClient() {
            @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                String url = request.getUrl().toString();
                String file = url.startsWith(ROOT) ? url.substring(ROOT.length()) : "";
                if (FILES.contains(file)) {
                    String mime = file.endsWith(".js") ? "application/javascript" :
                                  file.endsWith(".wasm") ? "application/wasm" :
                                  file.endsWith(".html") ? "text/html" :
                                  file.endsWith(".json") ? "application/json" : "application/octet-stream";
                    try {
                        Map<String,String> headers = new HashMap<>();
                        headers.put("Content-Security-Policy", "default-src 'none'; connect-src 'self'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'");
                        return new WebResourceResponse(mime, null, 200, "OK", headers, owner.getAssets().open(file));
                    } catch (IOException ignored) {}
                }
                return new WebResourceResponse("text/plain", "UTF-8", 403, "Denied", null, new ByteArrayInputStream(new byte[0]));
            }
            @Override public void onPageFinished(WebView view, String url) {
                if (web != null && url.equals(ROOT+"shell.html")) {
                    web.evaluateJavascript("start("+JSONObject.quote(source)+")", ignored -> poll());
                }
            }
            @Override public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail detail) {
                fail("Offline worker stopped.");
                return true;
            }
        });
        web.loadUrl(ROOT + "shell.html");
    }
    private void poll() {
        if (web == null) return;
        web.evaluateJavascript("response", value -> {
            try {
                Object obj = new JSONTokener(value).nextValue();
                if (obj instanceof String && !obj.toString().isEmpty()) {
                    output = (String)obj;
                    done.countDown();
                } else ui.postDelayed(this::poll, 100);
            } catch (Exception e) { fail("Offline worker returned invalid output"); }
        });
    }
}
