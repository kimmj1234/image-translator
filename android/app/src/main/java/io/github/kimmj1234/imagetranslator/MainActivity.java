package io.github.kimmj1234.imagetranslator;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.ContentValues;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.provider.MediaStore;
import android.util.Base64;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;

public class MainActivity extends Activity {
    private static final String HOME = "http://127.0.0.1:8765/";
    private ValueCallback<Uri[]> chooser;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        if (!Python.isStarted()) Python.start(new AndroidPlatform(this));
        PyObject main = Python.getInstance().getModule("android_main");
        main.callAttr("start", getFilesDir().getAbsolutePath());

        WebView web = new WebView(this);
        setContentView(web);
        web.getSettings().setJavaScriptEnabled(true);
        if (BuildConfig.DEBUG) WebView.setWebContentsDebuggingEnabled(true);
        web.addJavascriptInterface(new Bridge(), "Android");
        web.setWebViewClient(new WebViewClient() {
            // 앱 화면 밖으로는 이동하지 않는다. Bridge 가 다른 페이지에 노출되지 않게
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                return !request.getUrl().toString().startsWith(HOME);
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
                if (chooser != null) chooser.onReceiveValue(null);
                chooser = callback;
                startActivityForResult(new Intent(Intent.ACTION_GET_CONTENT).setType("image/*"), 1);
                return true;
            }
        });
        web.loadUrl(HOME);

        // 새 버전이 있으면 받을지 묻는다. 안드로이드는 설치를 사용자가 눌러야 한다
        new Thread(() -> {
            String url = main.callAttr("update_url", BuildConfig.VERSION_NAME).toString();
            if (!url.isEmpty()) runOnUiThread(() -> {
                if (!isFinishing()) new AlertDialog.Builder(this)
                    .setMessage("새 버전이 있습니다. 내려받은 파일을 눌러 설치하세요.")
                    .setPositiveButton("내려받기", (d, w) -> startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url))))
                    .setNegativeButton("나중에", null)
                    .show();
            });
        }).start();
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        if (chooser == null) return;
        chooser.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(result, data));
        chooser = null;
    }

    private class Bridge {
        /** 결과 PNG 를 갤러리(Pictures/ImageTranslator)에 저장한다. */
        @JavascriptInterface
        public boolean save(String dataUrl, String name) {
            try {
                ContentValues values = new ContentValues();
                values.put(MediaStore.Images.Media.DISPLAY_NAME, name);
                values.put(MediaStore.Images.Media.MIME_TYPE, "image/png");
                values.put(MediaStore.Images.Media.RELATIVE_PATH, "Pictures/ImageTranslator");
                Uri uri = getContentResolver().insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values);
                try (OutputStream out = getContentResolver().openOutputStream(uri)) {
                    out.write(Base64.decode(dataUrl.substring(dataUrl.indexOf(',') + 1), Base64.DEFAULT));
                }
                return true;
            } catch (Exception e) {
                return false;
            }
        }

        /** 클립보드의 이미지를 data URL 로. 없으면 빈 문자열. */
        @JavascriptInterface
        public String clipboard() {
            try {
                ClipData clip = getSystemService(ClipboardManager.class).getPrimaryClip();
                Uri uri = clip.getItemAt(0).getUri();
                String type = getContentResolver().getType(uri);
                if (!type.startsWith("image/")) return "";
                ByteArrayOutputStream bytes = new ByteArrayOutputStream();
                try (InputStream in = getContentResolver().openInputStream(uri)) {
                    byte[] buffer = new byte[65536];
                    for (int n; (n = in.read(buffer)) > 0; ) bytes.write(buffer, 0, n);
                }
                return "data:" + type + ";base64," + Base64.encodeToString(bytes.toByteArray(), Base64.NO_WRAP);
            } catch (Exception e) {
                return "";
            }
        }
    }
}
