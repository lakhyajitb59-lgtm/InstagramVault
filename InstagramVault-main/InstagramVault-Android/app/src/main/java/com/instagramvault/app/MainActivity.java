package com.instagramvault.app;
import android.app.*;
import android.os.*;
import android.graphics.Color;
import android.net.Uri;
import android.webkit.*;
import android.widget.*;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

public class MainActivity extends Activity {
    private WebView web;
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setStatusBarColor(Color.BLACK);
        getWindow().setNavigationBarColor(Color.BLACK);
        TextView loading = new TextView(this); loading.setText("Starting Instagram Vault…"); loading.setGravity(17); setContentView(loading);
        Gallery.init(this);
        new Thread(() -> {
            try {
                if (!Python.isStarted()) Python.start(new AndroidPlatform(getApplicationContext()));
                String url = Python.getInstance().getModule("app").callAttr("start_android",getFilesDir().getAbsolutePath()).toString();
                runOnUiThread(() -> showApp(url));
            } catch (Exception e) { runOnUiThread(() -> loading.setText("Startup failed: " + e.getMessage())); }
        }).start();
    }
    private void showApp(String url) {
        if (isFinishing() || isDestroyed()) return;
        web = new WebView(this); web.setBackgroundColor(Color.BLACK);
        WebSettings s = web.getSettings(); s.setJavaScriptEnabled(true); s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false); s.setAllowContentAccess(false); s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        CookieManager.getInstance().setAcceptCookie(true); CookieManager.getInstance().setAcceptThirdPartyCookies(web,false);
        Uri origin = Uri.parse(url);
        web.setWebViewClient(new WebViewClient() {
            private boolean allowed(Uri u) { return "http".equals(u.getScheme()) && "127.0.0.1".equals(u.getHost()) && u.getPort()==origin.getPort(); }
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) { return !allowed(r.getUrl()); }
            @Override public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) { return allowed(r.getUrl()) ? null : new WebResourceResponse("text/plain","UTF-8",new java.io.ByteArrayInputStream(new byte[0])); }
            @Override public void onPageFinished(WebView v,String u) { CookieManager.getInstance().flush(); }
        });
        setContentView(web); web.loadUrl(url);
        if (!getPreferences(0).getBoolean("gallery_intro",false)) {
            new AlertDialog.Builder(this).setTitle("Save to Gallery").setMessage("Instagram Vault saves your downloaded photos and videos in public Gallery albums. Android does not require access to your existing photos to add new media.").setPositiveButton("Continue",(d,w)->getPreferences(0).edit().putBoolean("gallery_intro",true).apply()).setCancelable(false).show();
        }
    }
    @Override protected void onPause() { super.onPause(); CookieManager.getInstance().flush(); }
    @Override protected void onDestroy() { if(web!=null) web.destroy(); super.onDestroy(); }
}
