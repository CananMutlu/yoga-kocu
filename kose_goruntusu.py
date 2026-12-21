"""Gozlukte sag alttaki kutunun kamera goruntulu halleri (panelden secilir).

  1  yalniz kullanicinin iskeleti (index.html cizer, buradan goruntu cikmaz)
  2  kullanicinin kamera goruntusu + ustunde egitmenin iskeleti
  3  kullanicinin kamera goruntusu + ustunde egitmenin kendisi (silik)

Egitmenin iskeleti ve silueti videodan bir kez cikarilir (cikti/<video>_golge.npz). Bindirirken egitmen
kullanicinin boyuna olceklenir ve kalcasi kullanicinin kalcasina oturtulur; boylece mesafe ve boy farki
hata gibi gorunmez, yalniz durus farki gorunur. Goruntu ayna gibidir: egitmen videoda hangi yana bakiyorsa
kutuda da o yana bakar.

GIZLILIK: 2 ve 3 secilince kamera goruntusu yerel Wi-Fi'dan yalniz bagli gozluge gider, kaydedilmez.
"""
import bisect
from collections import deque
import math
import os
import threading
import time

import cv2
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions, vision
import numpy as np

from canli_deneme import EKLEM_NOKTASI

TURLER = (1, 2, 3)
MODEL = "pose_landmarker_lite.task"
SURUM = 1                # cikarma yontemi degisirse artar: eski saklananlar yeniden uretilir
ORNEK_FPS = 10
GOLGE_YUKSEKLIK = 480    # egitmen goruntusu bu yukseklige kucultulur
KUTU = 400               # gozluge giden kare goruntu (piksel)
JPEG_KALITE = 75
SILIKLIK = 0.45          # 3. turde egitmenin gorunurlugu
KUTU_ORANI = 1.9         # kutu kenari / (govde + uyluk + baldir): kollar yukaridayken de sigar
BOY_PENCERESI_SN = 4.0   # kullanicinin boyu son bu kadar surenin en uzunlarindan kestirilir
YUMUSATMA_SN = 0.25      # yer ve olcek titremesin
EN_UZAK_ORNEK_SN = 0.5   # egitmen bu kadar yakinda bulunamadiysa bindirilmez

KEMIKLER = [(11, 12), (11, 23), (12, 24), (23, 24), (11, 13), (13, 15), (12, 14), (14, 16),
            (23, 25), (25, 27), (27, 31), (24, 26), (26, 28), (28, 32)]
CAMGOBEGI, YESIL, KIRMIZI = (255, 220, 60), (106, 220, 61), (59, 59, 255)   # BGR


def kalca(n):
    return (n[23][:2] + n[24][:2]) / 2


def boy(n):
    """Govde + uyluk + baldir (piksel). Bukulu eklem ya da egik govde kisaltmaz; kameraya dogru uzanan kisaltir."""
    def uz(a, b):
        return math.dist(a, b)
    govde = uz((n[11][:2] + n[12][:2]) / 2, kalca(n))
    bacak = max(uz(n[k][:2], n[d][:2]) + uz(n[d][:2], n[a][:2]) for k, d, a in ((23, 25, 27), (24, 26, 28)))
    return govde + bacak


def cikar(video_yolu):
    """{"t": [N], "noktalar": [N, 33, 3] (piksel x, y, gorunurluk), "kutu": [N, 2], "resim", "maske": kodlanmis}"""
    video = cv2.VideoCapture(video_yolu)
    if not video.isOpened():
        raise OSError(f"Video acilamadi: {video_yolu}")
    fps = video.get(cv2.CAP_PROP_FPS) or 24.0
    adim = max(1, round(fps / ORNEK_FPS))
    ayarlar = vision.PoseLandmarkerOptions(base_options=BaseOptions(model_asset_path=MODEL),
                                           running_mode=vision.RunningMode.VIDEO, output_segmentation_masks=True)
    t, noktalar, kutular, resimler, maskeler = [], [], [], [], []
    with vision.PoseLandmarker.create_from_options(ayarlar) as model:
        no = -1
        while video.grab():
            no += 1
            if no % adim:
                continue
            okundu, kare = video.retrieve()
            if not okundu:
                break
            oran = GOLGE_YUKSEKLIK / kare.shape[0]
            kare = cv2.resize(kare, None, fx=oran, fy=oran, interpolation=cv2.INTER_AREA)
            yuk, gen = kare.shape[:2]
            s = model.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB,
                                                data=cv2.cvtColor(kare, cv2.COLOR_BGR2RGB)), int(no * 1000 / fps))
            if not s.pose_landmarks or not s.segmentation_masks:
                continue
            maske = (np.squeeze(s.segmentation_masks[0].numpy_view()) * 255).astype(np.uint8)
            ys, xs = np.where(maske > 100)
            if not len(xs):
                continue
            x0, x1, y0, y1 = max(0, xs.min() - 4), min(gen, xs.max() + 5), max(0, ys.min() - 4), min(yuk, ys.max() + 5)
            t.append(no / fps)
            noktalar.append([(q.x * gen, q.y * yuk, q.visibility) for q in s.pose_landmarks[0]])
            kutular.append((x0, y0))
            resimler.append(cv2.imencode(".jpg", kare[y0:y1, x0:x1], [cv2.IMWRITE_JPEG_QUALITY, 85])[1])
            maskeler.append(cv2.imencode(".png", maske[y0:y1, x0:x1])[1])
    video.release()
    return {"t": np.array(t), "noktalar": np.array(noktalar, np.float32).reshape(-1, 33, 3),
            "kutu": np.array(kutular, np.float32).reshape(-1, 2), "resim": resimler, "maske": maskeler}


def hazirla(video_yolu, klasor="cikti"):
    """Saklanan golge bu videodansa okur, yoksa cikarip saklar."""
    yol = os.path.join(klasor, os.path.splitext(os.path.basename(video_yolu))[0] + "_golge.npz")
    bilgi = os.stat(video_yolu)
    kimlik = f"{SURUM}:{bilgi.st_size}:{int(bilgi.st_mtime)}"
    try:
        with np.load(yol) as d:
            if str(d["kimlik"]) == kimlik:
                def parcala(ad):
                    return np.split(d[ad], np.cumsum(d[ad + "_boy"])[:-1])
                return {"t": d["t"], "noktalar": d["noktalar"], "kutu": d["kutu"],
                        "resim": parcala("resim"), "maske": parcala("maske")}
    except (OSError, ValueError, KeyError, EOFError):
        pass
    g = cikar(video_yolu)
    if len(g["t"]):
        os.makedirs(klasor, exist_ok=True)
        paket = {ad: g[ad] for ad in ("t", "noktalar", "kutu")}
        for ad in ("resim", "maske"):
            paket[ad] = np.concatenate([b.ravel() for b in g[ad]])
            paket[ad + "_boy"] = np.array([b.size for b in g[ad]])
        gecici = yol + ".yeni.npz"      # yarida kesilirse bozuk dosya kalmasin
        np.savez(gecici, kimlik=kimlik, **paket)
        os.replace(gecici, yol)
    return g


class KoseGoruntusu:
    """kocu her karede besle(), sunucu gozluk istedikce uret() cagirir (ayri iplikler)."""

    def __init__(self, hazirla=hazirla):
        self._hazirla = hazirla
        self._kilit = threading.Lock()
        self._istek = 0
        self._golge = None
        self._golge_boylari = None
        self._sifirla()

    def _sifirla(self):
        self._kare = None              # (sira, goruntu, noktalar, t, duz_taraf, hatali, dogru)
        self._sira = 0
        self._boylar = deque()
        self._merkez = self._boy = self._son_an = None
        self._duz_taraf = False
        self._duz_adayi_bas = None
        self._onbellek = (None, None)

    def video_ayarla(self, video_yolu):
        """Egitmenin goruntusunu arka planda hazirlar; hazir olana kadar kutuda yalniz kamera gorunur."""
        with self._kilit:
            self._istek += 1
            istek = self._istek
            self._golge = None
            self._onbellek = (None, None)

        def calis():
            try:
                g = self._hazirla(video_yolu)
                boylar = np.array([boy(n) for n in g["noktalar"]])
                # Egik/kisa gorunen kareler olcegi bozmasin: cevredeki +-3 sn'nin uzunlarindan
                pencere = [np.percentile(boylar[np.abs(g["t"] - t) <= 3.0], 80) for t in g["t"]]
            except Exception as hata:      # egitmen bindirilemese de koc calisir
                print(f"UYARI: egitmen goruntusu hazirlanamadi: {hata}", flush=True)
                return
            with self._kilit:
                if istek == self._istek:
                    self._golge, self._golge_boylari = g, pencere
                    self._onbellek = (None, None)
        iplik = threading.Thread(target=calis, daemon=True)
        iplik.start()
        return iplik

    def besle(self, kare, xy, gorunurluk, t, taraf, hatali=(), dogru=False, simdi=None):
        """kare: temiz kamera goruntusu (kopyalanir). t: videonun ani ya da None.
        taraf: "ayna" / "duz" (kullanici egitmenle ayni sag/solu kullaniyor) / None (ayirt edilemiyor)."""
        simdi = time.monotonic() if simdi is None else simdi
        noktalar = None
        if xy:
            noktalar = np.array([(x, y, g) for (x, y), g in zip(xy, gorunurluk)], np.float32)
        kopya = kare.copy()
        with self._kilit:
            self._sira += 1
            self._taraf_sec(taraf, simdi)
            if noktalar is not None:
                self._izle(noktalar, simdi)
            self._kare = (self._sira, kopya, noktalar, t, self._duz_taraf, tuple(hatali), dogru)

    def bosalt(self):
        """Goruntulu tur kapali: son kamera karesi bellekte tutulmaz."""
        with self._kilit:
            if self._kare is not None:
                self._sifirla()

    def _taraf_sec(self, taraf, simdi):
        """Egitmen, kullanici acikca ayni tarafla (ayna degil) yapiyorsa cevrilir; 1 sn surmeyen degisim sayilmaz."""
        istenen = self._duz_taraf if taraf is None else taraf == "duz"
        if istenen == self._duz_taraf:
            self._duz_adayi_bas = None
        elif self._duz_adayi_bas is None:
            self._duz_adayi_bas = simdi
        elif simdi - self._duz_adayi_bas >= 1.0:
            self._duz_taraf, self._duz_adayi_bas = istenen, None

    def _izle(self, n, simdi):
        self._boylar.append((simdi, boy(n)))
        while simdi - self._boylar[0][0] > BOY_PENCERESI_SN:
            self._boylar.popleft()
        hedef_boy = float(np.percentile([b for _, b in self._boylar], 80))
        hedef = kalca(n)
        gecen = None if self._son_an is None else simdi - self._son_an
        if gecen is None or gecen > 1.0:        # yeni kisi ya da uzun kopma: dogrudan otur
            self._merkez, self._boy = hedef, hedef_boy
        else:
            k = 1 - math.exp(-gecen / YUMUSATMA_SN)
            self._merkez = self._merkez + k * (hedef - self._merkez)
            self._boy += k * (hedef_boy - self._boy)
        self._son_an = simdi

    def _kirpma(self, gen, yuk):
        """(sol, ust, kenar): kullaniciyi ortalayan, kareden tasmayan kare alan."""
        en_buyuk = min(gen, yuk)
        if self._merkez is None:
            return (gen - en_buyuk) / 2, (yuk - en_buyuk) / 2, en_buyuk
        kenar = min(en_buyuk, max(80.0, KUTU_ORANI * self._boy))
        sol = min(max(self._merkez[0] - kenar / 2, 0), gen - kenar)
        ust = min(max(self._merkez[1] - 0.14 * self._boy - kenar / 2, 0), yuk - kenar)
        return sol, ust, kenar

    def uret(self, tur):
        """Son kameranin karesi + egitmen, JPEG bayt. Goruntu yoksa None."""
        with self._kilit:
            if tur not in (2, 3) or self._kare is None:
                return None
            anahtar = (self._kare[0], tur)
            if self._onbellek[0] == anahtar:
                return self._onbellek[1]
            _, kare, n, t, duz_taraf, hatali, dogru = self._kare
            sol, ust, kenar = self._kirpma(kare.shape[1], kare.shape[0])
            merkez, boyu = self._merkez, self._boy
            golge, golge_boylari = self._golge, self._golge_boylari

        o = KUTU / kenar
        # Ayna: x' = KUTU - o * (x - sol)
        M = np.float32([[-o, 0, KUTU + o * sol], [0, o, -o * ust]])
        cikti = cv2.warpAffine(kare, M, (KUTU, KUTU), flags=cv2.INTER_LINEAR)
        if n is not None and t is not None and golge is not None and len(golge["t"]):
            i = self._ornek(golge["t"], t)
            if i is not None and golge_boylari[i] > 1:
                g = golge["noktalar"][i]
                olcek = o * boyu / golge_boylari[i]
                yon = -1 if duz_taraf else 1       # egitmen videodaki gibi durur; "duz" taklitte cevrilir
                mx, my = M @ np.array([merkez[0], merkez[1], 1.0])
                gx, gy = kalca(g)
                A = np.float32([[yon * olcek, 0, mx - yon * olcek * gx], [0, olcek, my - olcek * gy]])
                if tur == 2:
                    self._iskelet_ciz(cikti, g, A, YESIL if dogru else CAMGOBEGI)
                else:
                    cikti = self._silueti_bindir(cikti, golge, i, A)
        if n is not None:
            for ad in hatali:                       # duzeltilecek eklem, kullanicinin kendi uzerinde
                k = EKLEM_NOKTASI.get(ad)
                if k is not None and n[k][2] >= 0.5:
                    x, y = M @ np.array([n[k][0], n[k][1], 1.0])
                    cv2.circle(cikti, (int(x), int(y)), 13, KIRMIZI, 4, cv2.LINE_AA)
        jpeg = cv2.imencode(".jpg", cikti, [cv2.IMWRITE_JPEG_QUALITY, JPEG_KALITE])[1].tobytes()
        with self._kilit:
            self._onbellek = (anahtar, jpeg)
        return jpeg

    @staticmethod
    def _ornek(zamanlar, t):
        k = bisect.bisect_left(zamanlar, t)
        adaylar = [i for i in (k - 1, k) if 0 <= i < len(zamanlar)]
        i = min(adaylar, key=lambda i: abs(zamanlar[i] - t))
        return i if abs(zamanlar[i] - t) <= EN_UZAK_ORNEK_SN else None

    @staticmethod
    def _iskelet_ciz(cikti, g, A, renk):
        p = (A @ np.column_stack([g[:, :2], np.ones(33)]).T).T.astype(int)
        for kalinlik, r in ((9, (20, 20, 20)), (5, renk)):     # koyu kenar: acik renk giysi ustunde de secilsin
            for a, b in KEMIKLER:
                if min(g[a][2], g[b][2]) >= 0.5:
                    cv2.line(cikti, tuple(map(int, p[a])), tuple(map(int, p[b])), r, kalinlik, cv2.LINE_AA)
            if g[0][2] >= 0.5:
                cv2.circle(cikti, tuple(map(int, p[0])), 13, r, kalinlik - 2, cv2.LINE_AA)

    @staticmethod
    def _silueti_bindir(cikti, golge, i, A):
        resim = cv2.imdecode(golge["resim"][i], cv2.IMREAD_COLOR)
        maske = cv2.imdecode(golge["maske"][i], cv2.IMREAD_GRAYSCALE)
        x0, y0 = golge["kutu"][i]
        A = A.copy()
        A[:, 2] += A[:, :2] @ np.array([x0, y0], np.float32)
        resim = cv2.warpAffine(resim, A, (KUTU, KUTU), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        maske = cv2.warpAffine(maske, A, (KUTU, KUTU), flags=cv2.INTER_LINEAR)
        k = (maske.astype(np.float32) / 255 * SILIKLIK)[..., None]
        sonuc = (cikti * (1 - k) + resim * k).astype(np.uint8)
        kenarlar, _ = cv2.findContours((maske > 127).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(sonuc, kenarlar, -1, CAMGOBEGI, 2, cv2.LINE_AA)   # ince cizgi: silik olsa da siniri belli
        return sonuc
