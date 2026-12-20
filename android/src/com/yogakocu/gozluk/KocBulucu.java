package com.yogakocu.gozluk;

import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.NetworkInterface;
import java.net.URL;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.Callable;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Kocu yerel agda arar: cihazin bulundugu agdaki (x.y.z.1-254) adreslerde /durum ucuna bakar. */
final class KocBulucu {
    static final int PORT = 5000;
    private static final int BAGLANTI_MS = 800;
    private static final int OKUMA_MS = 1500;
    private static final int AYNI_ANDA = 64;

    private KocBulucu() { }

    /** "adres:port" ya da null. Once son calisan adres denenir. Ana iplikte cagrilmaz. */
    static String bul(String son) {
        if (!son.isEmpty() && kocMu(son)) return son;
        ExecutorService havuz = Executors.newFixedThreadPool(AYNI_ANDA);
        try {
            List<Callable<String>> isler = new ArrayList<>();
            for (String onek : agOnekleri())
                for (int i = 1; i < 255; i++) {
                    String adres = onek + i + ":" + PORT;
                    isler.add(() -> {
                        if (kocMu(adres)) return adres;
                        throw new Exception("koc degil");     // invokeAny ilk basariliyi dondurur
                    });
                }
            return isler.isEmpty() ? null : havuz.invokeAny(isler);
        } catch (ExecutionException e) {
            return null;
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            return null;
        } finally {
            havuz.shutdownNow();
        }
    }

    private static Set<String> agOnekleri() {
        Set<String> onekler = new LinkedHashSet<>();
        try {
            for (NetworkInterface ag : Collections.list(NetworkInterface.getNetworkInterfaces()))
                for (InetAddress a : Collections.list(ag.getInetAddresses()))
                    if (a instanceof Inet4Address && a.isSiteLocalAddress()) {
                        String ip = a.getHostAddress();
                        onekler.add(ip.substring(0, ip.lastIndexOf('.') + 1));
                    }
        } catch (Exception e) {
            // ag yok: bos liste, cagiran yeniden dener
        }
        return onekler;
    }

    private static boolean kocMu(String adres) {
        HttpURLConnection b = null;
        try {
            b = (HttpURLConnection) new URL("http://" + adres + "/durum").openConnection();
            b.setConnectTimeout(BAGLANTI_MS);
            b.setReadTimeout(OKUMA_MS);
            b.setInstanceFollowRedirects(false);
            if (b.getResponseCode() != 200) return false;
            byte[] bas = new byte[4096];
            int n = 0, k;
            try (InputStream g = b.getInputStream()) {
                while (n < bas.length && (k = g.read(bas, n, bas.length - n)) > 0) n += k;
            }
            return new String(bas, 0, n, "UTF-8").contains("\"hedef_sn\"");   // koca ozgu alan
        } catch (Exception e) {
            return false;
        } finally {
            if (b != null) b.disconnect();
        }
    }
}
