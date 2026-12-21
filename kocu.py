"""Yoga Kocu ana uygulamasi: uctan uca tek komut (T12 cekirdegi).

Tek surecte uc sey calisir:
  1. Sunucu (sunucu.py): Beam Pro/gozluk tarayicisina egitim videosunu ve /durum'u verir
  2. Kamera dongusu: iskelet -> aci -> karsilastirma (T3) -> poz oturumu (T4)
  3. Bilgisayar izleme paneli: canli goruntu, iskelet, acilar, durum, baglanti

Akis: tarayici videonun oynatma animi (t) gonderir -> kocu t'ye denk gelen anahtar pozla
karsilastirir -> mesaj/puan/hatali eklemler/iskelet noktalari /durum'a yazilir ->
tarayici mesaji gozlukte gosterir ve sesli okur.
Canli kamera goruntusu varsayilan olarak AGA GITMEZ; yalniz sayisal veri ve mesaj gider. Tek istisna: panelden
sag alt kutu icin 2 ya da 3 secilirse goruntu yerel Wi-Fi'dan bagli gozluge gider (kose_goruntusu.py), saklanmaz.

Kullanim:
  python kocu.py --video videolar/egitim.mp4          # profil yoksa videodan uretilir
  python kocu.py cikti/egitim_profil.json             # hazir profille
  python kocu.py ... --kamera 1                       # baska kamera
  python kocu.py ... --kamera deneme.mp4              # kamera yerine video dosyasi (test)

Tuslar (bilgisayar paneli):  r = oturumu bastan baslat   o = ozeti yazdir   q = cikis
                             1 / 2 / 3 = gozlukte sag alttaki kutu (iskelet / egitmen iskeleti / egitmen)
"""
import argparse
import csv
from datetime import datetime
import glob
import logging
import os
import socket
import sys
import threading
import time

import cv2
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions, vision

import sunucu
from acilar import AciYumusatici, hesapla_acilar
from anahtar_poz import profil_olustur
from canli_deneme import EKLEM_NOKTASI, OTURUM_RENK, ascii_yap, satirlari_yaz
from gecikme import istatistik
from hatalar import ReferansHatasi
from karsilama import KarsilamaRehberi
from kadraj import KadrajRehberi, kadraj_mesaji_uret, sorunlu_noktalar
from karsilastirma import anahtar_poz_bul, kameraya_donuk_mu, karsilastir, profil_oku
from kose_goruntusu import KoseGoruntusu
from mesaj_uret import ders_ozeti
from poz_oturumu import PozOturumu, taninan_sure
from referans_iskelet import ReferansIskelet, bas_kontrolu
from referans_isleyici import acilari_cikar, profil_yaz

MODEL = "pose_landmarker_lite.task"
ISLEME_GENISLIGI = 960

BAGLANTI_ZAMAN_ASIMI_SN = 3.0   # tarayicidan bu kadar suredir t gelmediyse "bagli degil"
OYNUYOR_PENCERESI_SN = 1.5      # t bu surede degistiyse video oynuyor sayilir
MAX_TAHMIN_SN = 1.0             # t + gecen sure tahmininde en fazla bu kadar eklenir


class OynatmaTahmini:
    """Tarayicinin 0.5 sn'de bir bildirdigi t'den SIMDIKI oynatma animi tahmin eder.

    Sunucu videonun oynayip oynamadigini bilmez; t degisiyorsa oynuyor sayilir ve
    t'ye gecen sure eklenir, degismiyorsa (duraklatilmis) t oldugu gibi kullanilir.
    """

    def __init__(self):
        self._son_t = None
        self._degisim_zamani = None
        self._son_tahmin = None

    def guncelle(self, simdi, t, yas, bildirilen=None):
        """(simdiki_t, bagli, oynuyor) dondurur. t/yas: sunucu.oynatma_durumu() ciktisi.

        bildirilen: istemci videonun oynayip oynamadigini (True/False) bildirdiyse o kullanilir;
        None ise t'nin degisip degismedigine bakilarak tahmin edilir."""
        if t is None:
            self._son_tahmin = None
            return None, False, False
        if yas > BAGLANTI_ZAMAN_ASIMI_SN:
            self._son_tahmin = None
            return t, False, False
        if bildirilen is not None:
            oynuyor = bildirilen
        else:
            if t != self._son_t:
                self._son_t = t
                self._degisim_zamani = simdi - yas
            oynuyor = (simdi - self._degisim_zamani) < OYNUYOR_PENCERESI_SN
        if oynuyor:
            t += min(yas, MAX_TAHMIN_SN)
            # Video ya da ag takilinca tahmin ileri tasar; gercek t gelince geri dusmesin. Dusseydi poz
            # sinirinda yeni baslayan poz "atlandi" sayilirdi. Daha buyuk geri gidis gercek sarmadir.
            if self._son_tahmin is not None and 0 < self._son_tahmin - t <= MAX_TAHMIN_SN:
                t = self._son_tahmin
        self._son_tahmin = t
        return t, True, oynuyor


PT01_HEDEF_FPS = 15        # rapor PT-01: islem hizi >= 15 kare/sn
PT01_OLCUM_SN = 60         # rapor PT-01: 60 sn kayitta olculur
PERFORMANS_CSV = os.path.join("cikti", "performans_olcumleri.csv")
PERFORMANS_SUTUNLARI = ["tarih", "kod", "kaynak", "sure_sn", "fps_ort", "fps_min",
                        "isleme_ort_ms", "isleme_p95_ms"]


def ozet_satirlari(oturum):
    """Oturum ozeti (IG-13, FT-18/IG-21): poz kayitlari ve SOYLENMEDEN IPTAL EDILEN mesajlar."""
    o = oturum.ozet()
    satirlar = ["--- OTURUM OZETI ---"]
    for k in o["kayitlar"]:
        satir = f"  {k['poz']}  sure {k['sure_sn']} sn  puan {k['puan']}  {k['sonuc']}  hata {k['hata_sayisi']}"
        if k["iptal_edilen"]:
            satir += "  soylenmeden iptal: " + k["iptal_edilen"].replace(";", ", ")
        satirlar.append(satir)
    satirlar.append(f"  poz sayisi {o['poz_sayisi']}, ortalama puan {o['ortalama_puan']}")
    if o["iptal_edilen"]:
        adet = sum(len(eklemler) for _, eklemler in o["iptal_edilen"])
        satirlar.append(f"  soylenmeden iptal edilen mesaj: {adet} ({len(o['iptal_edilen'])} pozda)")
    return satirlar


def performans_ozeti(fps_degerleri, isleme_ms):
    """PT-01: saniyelik kare hizi olcumlerinden ortalama/en dusuk + kare basina isleme suresi."""
    fps = [float(f) for f in fps_degerleri]
    ist = istatistik(isleme_ms)
    return {
        "sure_sn": len(fps),   # her olcum 1 sn'lik pencere
        "fps_ort": round(sum(fps) / len(fps), 1) if fps else 0.0,
        "fps_min": round(min(fps), 1) if fps else 0.0,
        "isleme_ort_ms": round(ist["ort"]),
        "isleme_p95_ms": round(ist["p95"]),
    }


def performans_satirlari(oz):
    satirlar = [f"PT-01 kare hizi ({oz['sure_sn']} sn): ort {oz['fps_ort']} kare/sn, en dusuk {oz['fps_min']} kare/sn "
                f"(hedef >= {PT01_HEDEF_FPS}): ortalama " +
                ("SAGLANIYOR" if oz["fps_ort"] >= PT01_HEDEF_FPS else "ASILIYOR") +
                ", en dusuk " + ("SAGLANIYOR" if oz["fps_min"] >= PT01_HEDEF_FPS else "ASILIYOR"),
                f"Kare basina isleme suresi: ort {oz['isleme_ort_ms']} ms, %95 {oz['isleme_p95_ms']} ms"]
    if oz["sure_sn"] < PT01_OLCUM_SN:
        satirlar.append(f"  NOT: olcum {oz['sure_sn']} sn; PT-01 icin en az {PT01_OLCUM_SN} sn calistirin.")
    return satirlar


def performans_kaydet(yol, satir):
    """T13 sonuc tablosu icin her calistirmanin ozetini CSV'ye ekler."""
    yeni = not os.path.isfile(yol)
    os.makedirs(os.path.dirname(yol) or ".", exist_ok=True)
    with open(yol, "a", newline="", encoding="utf-8") as f:
        yazici = csv.DictWriter(f, fieldnames=PERFORMANS_SUTUNLARI)
        if yeni:
            yazici.writeheader()
        yazici.writerow({k: satir[k] for k in PERFORMANS_SUTUNLARI})


def taklit_tarafi(karsilastirma):
    """Kullanici egitmeni ayna gibi mi ("ayna") yoksa ayni sag/solla mi ("duz") taklit ediyor?
    "duz" yalniz poz dogru yapilirken anlasilir: poza girmemis kisi tesadufen o tarafa yakin olabilir."""
    if karsilastirma.get("ayna"):
        return "ayna"
    return "duz" if karsilastirma["durum"] == "dogru" and karsilastirma.get("tarafli") else None


def poz_zamanlari(profil):
    """/profil icin: her anahtar pozun zamani ve kullaniciya taninan sure (poz basina sure modu)."""
    return [{"sira": i, "baslangic_sn": p["baslangic_sn"], "bitis_sn": p["bitis_sn"],
             "taninan_sn": taninan_sure(p["bitis_sn"] - p["baslangic_sn"])}
            for i, p in enumerate(profil["anahtar_pozlar"])]


def kisi_yok_sonucu(profil, t):
    """Kamerada kisi yoksa karsilastir() yerine gecen sonuc: pozun icindeyse kadraja_gir."""
    if t is None:
        durum, sira = "oynatma_yok", None
    else:
        sira = anahtar_poz_bul(profil, t)
        durum = "gecis" if sira is None else "kadraja_gir"
    return {"durum": durum, "anahtar_poz": sira, "benzerlik": None, "hatalar": [], "eksik": []}


def kadraj_mesaji_ekle(karsilastirma, rehber, zaman, landmarklar):
    """E2: kadraja_gir durumunda sonuca yonlu mesaj ekler ("Bir adım geri çekil" vb.).
    landmarklar: MediaPipe noktalari ya da None (kamerada kisi yok)."""
    if karsilastirma["durum"] != "kadraja_gir":
        rehber.sifirla()
        return karsilastirma
    if landmarklar:
        norm = [(n.x, n.y) for n in landmarklar]
        gorunurluk = [n.visibility for n in landmarklar]
    else:
        norm = gorunurluk = None
    ham = kadraj_mesaji_uret(norm, gorunurluk, karsilastirma["eksik"])
    karsilastirma["kadraj_mesaji"] = rehber.guncelle(zaman, ham)
    return karsilastirma


def kadraj_tani_satiri(t, durum, karsilastirma, landmarklar):
    """--kadraj-tani: kisinin goruntudeki kutusu (govde+bacak noktalari, normalize) ve
    sorunlu noktalarin yeri. Goruntu kaydetmez; yalniz sayi yazar."""
    bas = f"TANI t={'-' if t is None else f'{t:.1f}'} {durum['durum']} mesaj={ascii_yap(durum['mesaj']) or '-'}"
    if not landmarklar:
        return bas + " | kisi yok"
    nok = [(n.x, n.y) for n in landmarklar]
    gor = [n.visibility for n in landmarklar]
    xs = [nok[i][0] for i in range(11, 29)]
    ys = [nok[i][1] for i in range(11, 29)]
    kutu = f"kutu x={min(xs):.2f}..{max(xs):.2f} y={min(ys):.2f}..{max(ys):.2f}"
    ayak = f"ayak y={nok[27][1]:.2f}/{nok[28][1]:.2f} g={gor[27]:.1f}/{gor[28]:.1f}"
    yerler = sorunlu_noktalar(nok, gor, karsilastirma.get("eksik", []))
    sorun = ",".join(f"{k}:{len(v)}" for k, v in sorted(yerler.items())) or "-"
    return f"{bas} | {kutu} {ayak} | eksik={','.join(karsilastirma.get('eksik', [])) or '-'} sorun={sorun}"


def noktalar_listesi(landmarklar):
    """/durum icin 33 noktanin [x, y, z, gorunurluk] listesi (normalize; goruntu degil, sayi)."""
    return [[round(n.x, 4), round(n.y, 4), round(n.z, 4), round(n.visibility, 3)] for n in landmarklar]


def profili_hazirla(video_yolu, profil_yolu):
    """Profil varsa okur; yoksa videodan uretip yazar (yeni poz icin kod degisikligi gerekmez)."""
    if profil_yolu and os.path.isfile(profil_yolu):
        return profil_oku(profil_yolu), profil_yolu
    if not video_yolu:
        raise ReferansHatasi("Profil de video da verilmedi. Ornek: python kocu.py --video videolar/egitim.mp4")
    ad = os.path.splitext(os.path.basename(video_yolu))[0]
    yol = profil_yolu or os.path.join("cikti", f"{ad}_profil.json")
    if os.path.isfile(yol):
        return profil_oku(yol), yol
    print(f"Profil yok, videodan uretiliyor ({video_yolu}); birkac dakika surebilir...", flush=True)
    kareler, fps = acilari_cikar(video_yolu, ilerleme=lambda n, t: print(f"  {n}/{t} kare", flush=True))
    profil = profil_olustur(kareler, fps, os.path.basename(video_yolu))
    profil_yaz(profil, yol)
    print(f"Profil yazildi: {yol} ({len(profil['anahtar_pozlar'])} anahtar poz)", flush=True)
    return profil, yol


VIDEO_KLASORU = os.path.join(sunucu.PROJE_KLASORU, "videolar")


def videolari_listele(oynatilan=None):
    """Panelde secilebilecek videolar: {dosya adi: yol}. Klasor disindan verilen video da eklenir."""
    adlar = sorted(os.listdir(VIDEO_KLASORU)) if os.path.isdir(VIDEO_KLASORU) else []
    videolar = {ad: os.path.join(VIDEO_KLASORU, ad) for ad in adlar if ad.lower().endswith(".mp4")}
    if oynatilan and os.path.isfile(oynatilan):
        videolar[os.path.basename(oynatilan)] = oynatilan
    return videolar


class VideoHazirlayici:
    """Panelden secilen videonun profilini arka planda hazirlar (profil yoksa dakikalar surer);
    bu sirada koc eski videoyla calismaya devam eder."""

    def __init__(self, hazirla=profili_hazirla):
        self._hazirla = hazirla
        self._iplik = None
        self._sonuc = None

    def baslat(self, yol):
        def calis():
            try:
                self._sonuc = (yol, self._hazirla(yol, None)[0], None)
            except Exception as hata:   # bozuk video kocu durdurmasin; panelde gosterilir
                self._sonuc = (yol, None, str(hata) or type(hata).__name__)
        self._iplik = threading.Thread(target=calis, daemon=True)
        self._iplik.start()

    def al(self):
        """Bittiyse (yol, profil, hata) dondurur (bir kez), bitmediyse None."""
        if self._iplik is None or self._iplik.is_alive():
            return None
        self._iplik = None
        return self._sonuc


def port_bos_mu(port):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("0.0.0.0", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def sunucuyu_baslat(port):
    logging.getLogger("werkzeug").setLevel(logging.WARNING)  # her istegi yazma
    iplik = threading.Thread(
        target=lambda: sunucu.app.run(host="0.0.0.0", port=port, threaded=True, use_reloader=False),
        daemon=True,
    )
    iplik.start()
    return iplik


def main():
    ayrac = argparse.ArgumentParser(description="Yoga Kocu ana uygulamasi")
    ayrac.add_argument("profil", nargs="?", help="profil JSON (yoksa --video'dan uretilir)")
    ayrac.add_argument("--video", help="egitim videosu (Beam Pro'ya bu oynatilir ve profil bundan uretilir)")
    ayrac.add_argument("--kamera", default="0", help="kamera numarasi ya da video dosyasi (test icin)")
    ayrac.add_argument("--port", type=int, default=sunucu.PORT)
    ayrac.add_argument("--kod", default="TEST", help="oturum kaydi icin takma kod (kisisel ad yazmayin)")
    ayrac.add_argument("--kayit", default=os.path.join("cikti", "oturum_kayitlari.csv"))
    ayrac.add_argument("--pencere-yok", action="store_true", help="paneli acmadan saniyede bir durum yaz (test)")
    ayrac.add_argument("--sabit-t", type=float, default=None,
                       help="test: Beam Pro'nun oynatma ani yerine hep bu ani (sn) kullan; koc tek pozda kalir")
    ayrac.add_argument("--kadraj-tani", action="store_true",
                       help="test (E2): saniyede bir kadraj durumunu ve vucudun goruntudeki yerini yaz")
    s = ayrac.parse_args()

    if not s.video and not s.profil and os.path.isfile(sunucu.VIDEO_YOLU):
        s.video = sunucu.VIDEO_YOLU    # yalniz "python kocu.py": varsayilan videoyla basla
    if s.video:
        if not os.path.isfile(s.video):
            print("Egitim videosu bulunamadi:", s.video)
            sys.exit(1)
        sunucu.VIDEO_YOLU = os.path.abspath(s.video)
    elif not os.path.isfile(sunucu.VIDEO_YOLU):
        print(f"UYARI: egitim videosu yok ({sunucu.VIDEO_YOLU}); Beam Pro'da video acilmaz. --video verin.")

    try:
        profil, profil_yolu = profili_hazirla(s.video, s.profil)
    except ReferansHatasi as hata:
        print("HATA:", hata)
        sys.exit(2)

    oynatilan = os.path.basename(sunucu.VIDEO_YOLU)
    if profil.get("video") and profil["video"] != oynatilan:
        print(f"UYARI: profil '{profil['video']}' videosundan uretilmis ama sunucu '{oynatilan}' oynatiyor. "
              "Zamanlar tutmayabilir; ayni dosyayi kullanin.")

    if not port_bos_mu(s.port):
        print(f"HATA: {s.port} portu dolu (baska bir sunucu acik mi?). --port ile baska port verin.")
        sys.exit(1)

    video_mu = not s.kamera.isdigit()
    kamera = cv2.VideoCapture(s.kamera if video_mu else int(s.kamera))
    if not kamera.isOpened():
        print("Kamera/kaynak acilamadi:", s.kamera)
        sys.exit(1)
    fps_kaynak = (kamera.get(cv2.CAP_PROP_FPS) or 24.0) if video_mu else 30.0

    sunucu.profil_ayarla(poz_zamanlari(profil))   # istemci videoyu her pozda durdurup sure tanir
    sunucuyu_baslat(s.port)
    ip = sunucu.yerel_ip()
    print("=" * 60)
    print(f"Beam Pro / gozluk tarayicisinda acin:  http://{ip}:{s.port}/")
    print(f"Bu bilgisayardan kumanda paneli:       http://localhost:{s.port}/panel")
    print(f"Demo videosu kaydi:                    http://localhost:{s.port}/demo")
    print(f"Profil: {profil_yolu}  ({len(profil['anahtar_pozlar'])} anahtar poz)")
    print("Bilgisayar paneli aciliyor. Cikmak icin q." if not s.pencere_yok else "Panelsiz mod.")
    print("=" * 60, flush=True)

    oturum = PozOturumu(profil, kayit_yolu=s.kayit, kod=s.kod)
    hazirlayici = VideoHazirlayici()
    iskelet = ReferansIskelet()
    if os.path.isfile(sunucu.VIDEO_YOLU):
        iskelet.baslat(sunucu.VIDEO_YOLU, profil, sunucu.iskelet_ayarla)
    kose = KoseGoruntusu()
    sunucu.kose_uretici_ayarla(kose.uret)
    if os.path.isfile(sunucu.VIDEO_YOLU):
        kose.video_ayarla(sunucu.VIDEO_YOLU)

    def paneli_guncelle():
        sunucu.panel_guncelle(adres=f"http://{ip}:{s.port}/", kod=s.kod, kayitlar=list(oturum.kayitlar),
                              video=os.path.basename(sunucu.VIDEO_YOLU), fps=round(fps, 1),
                              videolar=list(videolari_listele(sunucu.VIDEO_YOLU)))

    fps = 0.0
    paneli_guncelle()
    tahmin = OynatmaTahmini()
    yumusatici = AciYumusatici()
    kadraj_rehberi = KadrajRehberi()
    karsilama = KarsilamaRehberi()
    baglantilar = vision.PoseLandmarksConnections.POSE_LANDMARKS
    ayarlar = vision.PoseLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=MODEL),
        running_mode=vision.RunningMode.VIDEO,
    )

    baslangic = time.perf_counter()
    kocu_sureleri = []   # E1: kare basina isleme suresi (ms), cikista ozetlenir
    kare_no = 0
    son_fps_zamani = baslangic
    fps_sayac = 0
    fps_degerleri = []   # PT-01: her 1 sn'lik pencerenin kare hizi, cikista ozetlenir
    son_yazdirma = 0.0
    son_tani = 0.0

    with vision.PoseLandmarker.create_from_options(ayarlar) as model:
        print("Hazir: kamera dongusu basladi.", flush=True)
        baslangic = time.perf_counter()  # model yuklemesi suresi sayilmasin
        son_fps_zamani = baslangic
        kapat = False
        while not kapat:
            for komut in sunucu.koc_komutlarini_al():    # bilgisayardaki kumanda paneli (AG-01)
                if komut["komut"] == "kapat":
                    kapat = True
                elif komut["komut"] == "poz":
                    oturum.poz_tekrarla(komut["sira"], time.monotonic())
                elif komut["komut"] == "oturum":
                    print("\n" + "\n".join(ozet_satirlari(oturum)), flush=True)
                    s.kod = komut["kod"]
                    karsilama.sifirla(once_ayrilsin=True)
                    oturum = PozOturumu(profil, kayit_yolu=s.kayit, kod=s.kod)
                elif komut["komut"] == "video":
                    hazirlayici.baslat(videolari_listele(sunucu.VIDEO_YOLU).get(komut["ad"], komut["ad"]))
                paneli_guncelle()
            hazir = hazirlayici.al()
            if hazir:
                yol, yeni_profil, hata = hazir
                if hata:
                    print(f"HATA: {yol} hazirlanamadi: {hata}", flush=True)
                else:
                    print("\n" + "\n".join(ozet_satirlari(oturum)), flush=True)
                    profil = yeni_profil
                    sunucu.video_degistir(yol, poz_zamanlari(profil))
                    sunucu.iskelet_ayarla([])
                    iskelet.baslat(yol, profil, sunucu.iskelet_ayarla)
                    kose.video_ayarla(yol)
                    oturum = PozOturumu(profil, kayit_yolu=s.kayit, kod=s.kod)
                    tahmin = OynatmaTahmini()
                    karsilama.sifirla(once_ayrilsin=True)
                sunucu.panel_guncelle(hazirlik=None, hata=hata or "")
                paneli_guncelle()

            if video_mu:  # dosya kaynagi gercek kamera gibi davransin (test): gercek zamanli aksin
                gecen = time.perf_counter() - baslangic
                while kare_no < int(gecen * fps_kaynak) - 1:   # geride kalindiysa kare atla
                    if not kamera.grab():
                        break
                    kare_no += 1
                bekle = kare_no / fps_kaynak - gecen            # onde ise bekle
                if bekle > 0:
                    time.sleep(bekle)
            okundu, kare = kamera.read()
            if not okundu:
                break
            kare_zamani_ms = time.time() * 1000      # E1: bu karenin "kamera ani" (yaklasik)
            islem_basi = time.perf_counter()

            yuk, gen = kare.shape[:2]
            if gen > ISLEME_GENISLIGI:
                kare = cv2.resize(kare, (ISLEME_GENISLIGI, round(yuk * ISLEME_GENISLIGI / gen)))
                yuk, gen = kare.shape[:2]

            simdi = time.monotonic()
            model_zamani = kare_no / fps_kaynak if video_mu else time.perf_counter() - baslangic
            kare_no += 1
            fps_sayac += 1
            if time.perf_counter() - son_fps_zamani >= 1.0:
                fps = fps_sayac / (time.perf_counter() - son_fps_zamani)
                fps_degerleri.append(fps)
                fps_sayac, son_fps_zamani = 0, time.perf_counter()
                paneli_guncelle()

            sonuc = model.detect_for_video(
                mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(kare, cv2.COLOR_BGR2RGB)),
                int(model_zamani * 1000),
            )

            t_ham, yas, bildirilen = sunucu.oynatma_durumu()
            t, bagli, oynuyor = tahmin.guncelle(simdi, t_ham, yas, bildirilen)
            if s.sabit_t is not None:   # test: koc hep ayni pozda kalsin
                t = s.sabit_t
            gozluk = sunucu.istemci_bilgisi()
            karsilamada = gozluk["karsilama"] is True and s.sabit_t is None
            if karsilamada:             # gozlukte karsilama ekrani: poz degerlendirilmez
                t = None

            noktalar = []
            xy = gorunurluk = None
            if sonuc.pose_landmarks:
                nokta = sonuc.pose_landmarks[0]
                xy = [(n.x * gen, n.y * yuk) for n in nokta]
                gorunurluk = [n.visibility for n in nokta]
                canli = yumusatici.ekle(hesapla_acilar(xy, gorunurluk))
                canli["kameraya_donuk"] = kameraya_donuk_mu(xy, gorunurluk)   # iki kol/bacak birden denetlensin
                karsilastirma = karsilastir(canli, profil, t)
                bas_kontrolu(karsilastirma, iskelet.bas_hedefi(karsilastirma["anahtar_poz"]), sunucu.bas_egimi())
                sunucu.ayna_guncelle(karsilastirma.get("ayna"))
                noktalar = noktalar_listesi(nokta)
            else:
                karsilastirma = kisi_yok_sonucu(profil, t)
            kadraj_mesaji_ekle(karsilastirma, kadraj_rehberi, simdi,
                               sonuc.pose_landmarks[0] if sonuc.pose_landmarks else None)

            if gozluk["bitti"] and s.sabit_t is None:
                durum = oturum.kapanis(simdi)
            else:
                durum = oturum.adim(simdi, karsilastirma)
            if karsilamada:
                isaretler = sonuc.pose_landmarks[0] if sonuc.pose_landmarks else None
                durum["mesaj"], basla = karsilama.guncelle(
                    simdi, isaretler and [(n.x, n.y) for n in isaretler], gorunurluk, gozluk["otomatik"])
                if basla:
                    sunucu.videoyu_baslat()
            sunucu.durum_guncelle(**durum, noktalar=noktalar)
            if sunucu.kamera_isteniyor():   # demo kaydi sayfasi acik
                sunucu.kamera_guncelle(kare.copy())
            if sunucu.kose_turu() > 1:      # kareye yazi/iskelet cizilmeden once
                kose.besle(kare, xy, gorunurluk, t, taklit_tarafi(karsilastirma), durum["hatali_eklemler"],
                           durum["durum"] == "tutus")
            else:
                kose.bosalt()
            sunucu.ders_guncelle(bool(sonuc.pose_landmarks),
                                 ders_ozeti(oturum.kayitlar, len(profil["anahtar_pozlar"])))
            if s.kadraj_tani and simdi - son_tani >= 1.0:
                son_tani = simdi
                print(kadraj_tani_satiri(t, durum, karsilastirma,
                                         sonuc.pose_landmarks[0] if sonuc.pose_landmarks else None), flush=True)

            # E1: bu durumun hangi kare/anda uretildigini sunucuya bildir (/durum?olc=1 ile okunur)
            yazildi_ms = time.time() * 1000
            kocu_ms = (time.perf_counter() - islem_basi) * 1000
            sunucu.olcum_guncelle(kare_zamani_ms=kare_zamani_ms, yazildi_ms=yazildi_ms, kocu_ms=kocu_ms)
            kocu_sureleri.append(kocu_ms)

            if s.pencere_yok:
                if simdi - son_yazdirma >= 1.0:
                    son_yazdirma = simdi
                    print(f"  t={'-' if t is None else f'{t:6.1f}'} bagli={int(bagli)} {durum['durum']:15s} "
                          f"tutus {durum['tutus_sn']:.1f}/{durum['hedef_sn']:.1f} puan {durum['puan']:3d} "
                          f"mesaj: {ascii_yap(durum['mesaj'])}", flush=True)
                continue

            # --- Bilgisayar izleme paneli ---
            hatali = {h["eklem"] for h in karsilastirma["hatalar"]}
            if xy:
                for b in baglantilar:
                    if b.start < 11 or b.end < 11 or min(gorunurluk[b.start], gorunurluk[b.end]) < 0.5:
                        continue
                    cv2.line(kare, tuple(map(int, xy[b.start])), tuple(map(int, xy[b.end])), (0, 255, 0), 2)
                for ad in hatali:
                    if ad in EKLEM_NOKTASI:
                        cv2.circle(kare, tuple(map(int, xy[EKLEM_NOKTASI[ad]])), 16, (0, 0, 255), 3)

            if bagli:
                t_yazi = f"{t:.1f}" if t is not None else "-"
                satirlar = [f"BEAM PRO: bagli   t={t_yazi} sn ({'oynuyor' if oynuyor else 'duraklatildi'})"]
                renkler = [(0, 220, 0)]
            else:
                satirlar = [f"BEAM PRO: BAGLI DEGIL - acin: http://{ip}:{s.port}/"]
                renkler = [(0, 165, 255)]
            satirlar.append(f"Poz: {durum['poz'] or '-'}   OTURUM: {durum['durum']}")
            renkler.append(OTURUM_RENK.get(durum["durum"], (255, 255, 255)))
            satirlar.append(f"Tutus {durum['tutus_sn']:.1f}/{durum['hedef_sn']:.1f} sn   Puan {durum['puan']}   FPS {fps:.0f}")
            renkler.append((255, 255, 255))
            if durum["mesaj"]:
                sayac = f"  ({durum['sira']}/{durum['toplam_hata']})" if durum["toplam_hata"] else ""
                satirlar.append(f"MESAJ: {ascii_yap(durum['mesaj'])}{sayac}")
                renkler.append(OTURUM_RENK.get(durum["durum"], (255, 255, 255)))
            for h in karsilastirma["hatalar"]:  # acilar yalniz bilgisayar panelinde (rapor C.2)
                satirlar.append(f"  {h['eklem']}: {h['olculen']:.0f} (hedef {h['hedef']:.0f}, fark {h['fark']:+.0f})")
                renkler.append((80, 80, 255))
            satirlari_yaz(kare, satirlar, renkler)

            cv2.imshow("Yoga Kocu - izleme paneli", kare)
            tus = cv2.waitKey(1) & 0xFF
            if tus == ord("q"):
                break
            if tus == ord("r"):
                oturum = PozOturumu(profil, kayit_yolu=s.kayit, kod=s.kod)
            if tus in (ord("1"), ord("2"), ord("3")):
                sunucu.kose_turu(tus - ord("0"))
            if tus == ord("o"):
                print("\n" + "\n".join(ozet_satirlari(oturum)), flush=True)

    kamera.release()
    cv2.destroyAllWindows()
    print("\n" + "\n".join(ozet_satirlari(oturum)))   # FT-18: cikista ozet her zaman yazilir
    if fps_degerleri and kocu_sureleri:   # PT-01 + E1: islem hizi ve islemin kendi payi
        oz = performans_ozeti(fps_degerleri, kocu_sureleri)
        print("\n" + "\n".join(performans_satirlari(oz)))
        performans_kaydet(PERFORMANS_CSV, {**oz, "tarih": datetime.now().isoformat(timespec="seconds"),
                                           "kod": s.kod, "kaynak": s.kamera})
        print(f"(T13 tablosu icin eklendi: {PERFORMANS_CSV})", flush=True)


if __name__ == "__main__":
    main()
