"""Egitmenin her anahtar pozdaki 3B iskeleti ve bas egimi (T15 / SCRUM-25; rapor IG-14, IG-15).

Unity uygulamasi iskeleti gosterir; bas egimi gozlugun bas yonu verisiyle karsilastirilir. Videodan bir kez
cikarilir ve cikti/<video>_iskelet.json dosyasinda saklanir. Yalniz nokta ve aci icerir, goruntu icermez.

Bas egimi: goz-kulak dogrusunun yataya acisi (yandan goruntude) eksi duz bakista dogal olarak olan ~20 derece.
MediaPipe'in 3B noktalari bas icin guvenilir cikmadi: egitmen karsiya bakarken "32 derece asagi" buldu.
Goruntu uzerinden olcum yalniz egitmen YANDAN gorunurken, basi yukaridayken ve olcum oynamiyorken kullanilir;
digerlerinde bas hedefi None olur ve o pozda bas kontrolu yapilmaz.
"""
import json
import math
import os
import statistics
import threading

import cv2
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions, vision

from karsilastirma import kameraya_donuk_mu

MODEL = "pose_landmarker_lite.task"
ORNEK_SAYISI = 9
DUZ_BAKIS_ACISI = 20.0      # duz bakarken goz kulaktan bu kadar yukarida gorunur (egitim.mp4'te 23-25 olculdu)
BAS_YUKARIDA_ORAN = 0.35    # kulak, omuz-kulak uzakliginin en az bu kadari omuzdan yukarida olmali (bas asagi pozlar elenir)
EN_COK_OYNAMA = 5.0         # ornekler arasi ortanca sapma bundan buyukse hedef verilmez
BAS_TOLERANS = 20.0         # derece; hedef goruntuden kestirildigi icin eklemlerden (15) genis


def bas_egimi(noktalar, gorunurluk, z):
    """Yandan gorunen basin egimi: + yukari, - asagi. Guvenilir olculemiyorsa None. noktalar: piksel (x, y)."""
    if kameraya_donuk_mu(noktalar, gorunurluk) is not False:
        return None
    goz, kulak, omuz = (2, 7, 11) if z[7] < z[8] else (5, 8, 12)     # kameraya yakin taraf
    if min(gorunurluk[i] for i in (goz, kulak, omuz)) < 0.5:
        return None
    ox, oy = noktalar[omuz][0] - noktalar[kulak][0], noktalar[omuz][1] - noktalar[kulak][1]
    if oy <= BAS_YUKARIDA_ORAN * math.hypot(ox, oy):
        return None
    dx, dy = noktalar[goz][0] - noktalar[kulak][0], noktalar[goz][1] - noktalar[kulak][1]
    return math.degrees(math.atan2(-dy, abs(dx))) - DUZ_BAKIS_ACISI


def bas_hedefi(egimler):
    """Pozun orneklerinden tek hedef; cogu olculemediyse ya da oynuyorsa None."""
    olculen = [e for e in egimler if e is not None]
    if len(olculen) * 2 <= len(egimler):
        return None
    orta = statistics.median(olculen)
    if statistics.median(abs(e - orta) for e in olculen) > EN_COK_OYNAMA:
        return None
    return round(orta, 1)


def bas_kontrolu(karsilastirma, hedef, olculen):
    """Bas hatasini karsilastirma sonucuna EN SONA ekler: once govde duzeltilir, sonra bas (IG-15).
    hedef ya da olculen None ise (poz uygun degil / gozluk bas yonu gondermiyor) sonuc degismez."""
    if hedef is None or olculen is None or karsilastirma["durum"] not in ("dogru", "hata"):
        return karsilastirma
    fark = olculen - hedef
    if abs(fark) > BAS_TOLERANS:
        karsilastirma["hatalar"].append({"eklem": "bas", "hedef": round(hedef, 1), "olculen": round(olculen, 1),
                                         "fark": round(fark, 1), "yon": "azalt" if fark > 0 else "artir"})
        karsilastirma["durum"] = "hata"
    return karsilastirma


def cikar(video_yolu, profil):
    """[{"baslangic_sn", "bitis_sn", "noktalar": 99 sayi (33 x xyz, metre) | None, "bas": derece | None}]"""
    video = cv2.VideoCapture(video_yolu)
    if not video.isOpened():
        raise OSError(f"Video acilamadi: {video_yolu}")
    ayarlar = vision.PoseLandmarkerOptions(base_options=BaseOptions(model_asset_path=MODEL),
                                           running_mode=vision.RunningMode.IMAGE)
    pozlar = []
    with vision.PoseLandmarker.create_from_options(ayarlar) as model:
        for p in profil["anahtar_pozlar"]:
            bas, son = p["baslangic_sn"], p["bitis_sn"]
            dunya, egimler = [], []
            for i in range(ORNEK_SAYISI):
                video.set(cv2.CAP_PROP_POS_MSEC, 1000 * (bas + (son - bas) * (i + 1) / (ORNEK_SAYISI + 1)))
                okundu, kare = video.read()
                if not okundu:
                    continue
                yuk, gen = kare.shape[:2]
                s = model.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(kare, cv2.COLOR_BGR2RGB)))
                if not s.pose_landmarks:
                    continue
                n = s.pose_landmarks[0]
                dunya.append([k for w in s.pose_world_landmarks[0] for k in (w.x, w.y, w.z)])
                egimler.append(bas_egimi([(q.x * gen, q.y * yuk) for q in n], [q.visibility for q in n], [q.z for q in n]))
            pozlar.append({"baslangic_sn": bas, "bitis_sn": son,
                           "noktalar": [round(statistics.median(k), 3) for k in zip(*dunya)] or None,
                           "bas": bas_hedefi(egimler) if egimler else None})
    video.release()
    return pozlar


def hazirla(video_yolu, profil, klasor="cikti"):
    """Saklanan iskelet bu profille uyusuyorsa okur, yoksa videodan cikarip yazar."""
    yol = os.path.join(klasor, os.path.splitext(os.path.basename(video_yolu))[0] + "_iskelet.json")
    zamanlar = [(p["baslangic_sn"], p["bitis_sn"]) for p in profil["anahtar_pozlar"]]
    try:
        with open(yol, encoding="utf-8") as f:
            pozlar = json.load(f)
        if [(p["baslangic_sn"], p["bitis_sn"]) for p in pozlar] == zamanlar:
            return pozlar
    except (OSError, ValueError, KeyError, TypeError):
        pass
    pozlar = cikar(video_yolu, profil)
    os.makedirs(klasor, exist_ok=True)
    with open(yol, "w", encoding="utf-8") as f:
        json.dump(pozlar, f)
    return pozlar


class ReferansIskelet:
    """Iskeleti arka planda hazirlar; koc bu sirada beklemeden calisir."""

    def __init__(self, hazirla=hazirla):
        self._hazirla = hazirla
        self.pozlar = []
        self._istek = 0

    def baslat(self, video_yolu, profil, bitince):
        """bitince(pozlar): yalniz en son istenen video icin cagrilir."""
        self._istek += 1
        istek, self.pozlar = self._istek, []

        def calis():
            try:
                pozlar = self._hazirla(video_yolu, profil)
            except Exception as hata:       # iskelet yoksa koc yine calisir
                print(f"UYARI: 3B iskelet hazirlanamadi: {hata}", flush=True)
                return
            if istek == self._istek:
                self.pozlar = pozlar
                bitince(pozlar)
        iplik = threading.Thread(target=calis, daemon=True)
        iplik.start()
        return iplik

    def bas_hedefi(self, sira):
        return self.pozlar[sira]["bas"] if sira is not None and sira < len(self.pozlar) else None
