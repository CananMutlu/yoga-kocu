package com.yogakocu.gozluk;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.IntentFilter;
import android.graphics.Color;
import android.os.BatteryManager;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.speech.tts.TextToSpeech;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.TextView;

import java.util.Locale;

/**
 * Beam Pro uygulamasi (E6 / SCRUM-37): kocu yerel agda bulur ve gozluk sayfasini tam ekran, sesli acar.
 * Arayuzun kendisi bilgisayardaki istemci/index.html'dir; burada yalniz tarayicinin izin vermedikleri var:
 * adres yazmadan baglanma, dokunmadan ses, tam ekran, ekranin kapanmamasi.
 */
public class AnaEkran extends Activity {
    private static final long YENIDEN_ARAMA_MS = 2000;
    private static final String KAYIT = "koc";

    private final Handler anaIplik = new Handler(Looper.getMainLooper());
    private FrameLayout kok;
    private WebView sayfa;
    private TextView bilgi;
    private TextToSpeech ses;
    private volatile boolean sesVar = false;
    private volatile boolean araniyor = false;
    private volatile boolean kapandi = false;
    private String sunucu = "";          // "192.168.1.103:5000"

    @Override
    protected void onCreate(Bundle durum) {
        super.onCreate(durum);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        kok = new FrameLayout(this);
        setContentView(kok);
        sayfayiKur();

        bilgi = new TextView(this);
        bilgi.setTextColor(Color.WHITE);
        bilgi.setBackgroundColor(Color.BLACK);
        bilgi.setTextSize(24);
        bilgi.setGravity(Gravity.CENTER);
        bilgi.setPadding(48, 48, 48, 48);
        bilgi.setOnClickListener(v -> adresSor());
        kok.addView(bilgi);

        ses = new TextToSpeech(this, sonuc -> {
            if (sonuc != TextToSpeech.SUCCESS) return;
            int dil = ses.setLanguage(new Locale("tr", "TR"));
            sesVar = dil != TextToSpeech.LANG_MISSING_DATA && dil != TextToSpeech.LANG_NOT_SUPPORTED;
        });
        kocuAra();
    }

    private void sayfayiKur() {
        sayfa = new WebView(this);
        sayfa.setBackgroundColor(Color.BLACK);
        sayfa.getSettings().setJavaScriptEnabled(true);
        sayfa.getSettings().setMediaPlaybackRequiresUserGesture(false);   // dokunmadan sesli video
        sayfa.addJavascriptInterface(new Kopru(), "YogaUygulama");
        sayfa.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest istek) {
                return !sunucu.equals(istek.getUrl().getAuthority());      // koc disinda sayfa acilmaz
            }

            @Override
            public void onReceivedError(WebView v, WebResourceRequest istek, WebResourceError hata) {
                if (istek.isForMainFrame()) kocuAra();
            }

            @Override
            public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail ayrinti) {
                kok.removeView(v);                                         // sayfa coktu: uygulama kapanmasin
                v.destroy();
                sayfayiKur();
                kocuAra();
                return true;
            }
        });
        kok.addView(sayfa, 0);
    }

    /** Koc bulunana kadar arar, bulununca sayfayi acar. */
    private void kocuAra() {
        bilgi.setText("Koç aranıyor…\n\nBilgisayarda koç çalışıyor olmalı.\nBilgisayar ve bu cihaz aynı Wi-Fi ağında olmalı.");
        bilgi.setVisibility(View.VISIBLE);
        if (araniyor) return;
        araniyor = true;
        String son = getSharedPreferences(KAYIT, MODE_PRIVATE).getString("adres", "");
        new Thread(() -> {
            String bulunan = null;
            while (bulunan == null && !kapandi) {
                bulunan = KocBulucu.bul(son);
                if (bulunan == null) {
                    try { Thread.sleep(YENIDEN_ARAMA_MS); } catch (InterruptedException e) { return; }
                }
            }
            String adres = bulunan;
            anaIplik.post(() -> {
                araniyor = false;
                if (!kapandi) ac(adres);
            });
        }).start();
    }

    private void ac(String adres) {
        sunucu = adres;
        getSharedPreferences(KAYIT, MODE_PRIVATE).edit().putString("adres", adres).apply();
        bilgi.setVisibility(View.GONE);
        sayfa.loadUrl("http://" + adres + "/");
    }

    /** Otomatik bulunamazsa (ag cihazlari birbirinden gizliyorsa ya da port farkliysa) elle yazmak icin. */
    private void adresSor() {
        EditText kutu = new EditText(this);
        kutu.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        kutu.setHint("192.168.1.103:" + KocBulucu.PORT);
        new AlertDialog.Builder(this)
                .setTitle("Paneldeki Beam Pro adresi")
                .setView(kutu)
                .setPositiveButton("Bağlan", (d, w) -> {
                    String adres = kutu.getText().toString().trim().replaceFirst("^https?://", "").replaceFirst("/.*$", "");
                    if (adres.isEmpty()) return;
                    if (!adres.contains(":")) adres += ":" + KocBulucu.PORT;
                    ac(adres);
                })
                .setNegativeButton("Vazgeç", null)
                .show();
    }

    @Override
    public void onWindowFocusChanged(boolean odakta) {
        super.onWindowFocusChanged(odakta);
        if (!odakta) return;
        WindowInsetsController c = getWindow().getInsetsController();
        getWindow().setDecorFitsSystemWindows(false);
        if (c != null) {
            c.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
            c.hide(WindowInsets.Type.systemBars());
        }
    }

    @Override
    public void onBackPressed() {
        // Demo sirasinda yanlislikla cikilmasin; cikmak icin ana ekran tusu
    }

    @Override
    protected void onPause() {
        super.onPause();
        sayfa.onPause();
        ses.stop();
    }

    @Override
    protected void onResume() {
        super.onResume();
        sayfa.onResume();
    }

    @Override
    protected void onDestroy() {
        kapandi = true;
        ses.shutdown();
        sayfa.destroy();
        super.onDestroy();
    }

    /** istemci/index.html icindeki window.YogaUygulama. Yalniz konusma, yeniden arama ve pil/isi bilgisi sunar. */
    private class Kopru {
        @JavascriptInterface
        public boolean sesVar() { return sesVar; }

        @JavascriptInterface
        public void konus(String metin) { ses.speak(metin, TextToSpeech.QUEUE_FLUSH, null, "koc"); }

        @JavascriptInterface
        public void sustur() { ses.stop(); }

        @JavascriptInterface
        public void yenidenAra() { anaIplik.post(AnaEkran.this::kocuAra); }

        /** Dayaniklilik testi (T19): pil %, pil sicakligi (C), sarjda mi, termal durum (0 = normal ... 6 = kapanma). */
        @JavascriptInterface
        public String cihaz() {
            Intent p = registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
            if (p == null) return "{}";
            int termal = getSystemService(PowerManager.class).getCurrentThermalStatus();
            return String.format(Locale.ROOT, "{\"pil\":%.1f,\"isi\":%.1f,\"sarj\":%d,\"termal\":%d}",
                    100.0 * p.getIntExtra(BatteryManager.EXTRA_LEVEL, 0) / Math.max(1, p.getIntExtra(BatteryManager.EXTRA_SCALE, 100)),
                    p.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, 0) / 10.0,
                    p.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) == 0 ? 0 : 1, termal);
        }
    }
}
