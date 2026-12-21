"""Koc sunucusu (SCRUM-17 / T7, rapor AG-03).

Sabit birim (bilgisayar) ile giyilebilir birim (Beam Pro) arasindaki tek
haberlesme noktasi:
  GET /               -> istemci sayfasi (istemci/index.html, SCRUM-18)
  GET /video         -> egitim videosu (ileri/geri sarma icin Range destekli)
  GET /durum?t=34.5   -> istemci oynatma anini bildirir, son kocluk durumu JSON
  GET /uygulama       -> Beam Pro uygulamasinin kurulum dosyasi (android/YogaKocu.apk)
  GET /uygulama3b     -> Unity uygulamasinin kurulum dosyasi (unity/Derleme/YogaKocu3B.apk, T14)
  GET /iskelet3b      -> egitmenin 3B iskeleti (Unity uygulamasi, T15)
  GET /panel          -> bilgisayardan kumanda paneli (yalniz bu bilgisayardan acilir, AG-01)
  POST /kumanda       -> panelin komutlari (oynat, duraklat, poz sec, video sec...)

Canli kamera goruntusu bu sunucudan ASLA gonderilmez; agda yalnizca egitim
videosu ve sayisal veri dolasir.

Calistirma:
  python sunucu.py            # bos (hazirlik) durumla baslar
  python sunucu.py --ornek    # rapordaki ornek yanitla baslar (test icin)
"""

import argparse
import copy
import math
import os
import re
import socket
import threading
import time

from flask import Flask, abort, jsonify, request, send_file

from seslendir import seslendir

PROJE_KLASORU = os.path.dirname(os.path.abspath(__file__))
# Varsayilan ders videosu: onden cekilmis deneme videosu (repoda yok, yalniz Ceren'in bilgisayarinda);
# yoksa repodaki egitim.mp4.
VIDEO_YOLU = next((y for y in (os.path.join(PROJE_KLASORU, "videolar", ad)
                               for ad in ("onden_deneme.mp4", "egitim.mp4")) if os.path.isfile(y)),
                  os.path.join(PROJE_KLASORU, "videolar", "egitim.mp4"))
ISTEMCI_YOLU = os.path.join(PROJE_KLASORU, "istemci", "index.html")  # SCRUM-18
DEMO_YOLU = os.path.join(PROJE_KLASORU, "istemci", "demo.html")      # kamera + gozluk kopyasi, video kaydi
DEMO_KAYIT_KLASORU = os.path.join(PROJE_KLASORU, "kayitlar", "demo")  # git'e girmez
DEMO_ADI = re.compile(r"demo_\d{8}_\d{6}\.(mp4|webm)")
PANEL_YOLU = os.path.join(PROJE_KLASORU, "istemci", "panel.html")    # bilgisayardan kumanda (AG-01)
UYGULAMA_YOLU = os.path.join(PROJE_KLASORU, "android", "YogaKocu.apk")   # android/derle.py uretir
UYGULAMA_3B_YOLU = os.path.join(os.path.dirname(os.path.abspath(__file__)), "unity", "Derleme", "YogaKocu3B.apk")
PORT = 5000

# Rapordaki (C.2-iii) yanit bicimi. Alan adlari degismemeli; istemciler buna bagli.
BOS_DURUM = {
    "poz": "",
    "durum": "hazirlik",
    "mesaj": "",
    "sira": 0,
    "toplam_hata": 0,
    "hatali_eklemler": [],
    "tutus_sn": 0,
    "hedef_sn": 0,
    "puan": 0,
    "noktalar": [],  # [[x, y, z, gorunurluk], ...] 33 nokta
}

ORNEK_DURUM = {
    "poz": "savasci_2",
    "durum": "duzeltme",
    "mesaj": "Sağ dizini biraz daha bük",
    "sira": 1,
    "toplam_hata": 3,
    "hatali_eklemler": ["sag_diz", "kalca", "sag_omuz"],
    "tutus_sn": 3,
    "hedef_sn": 5,
    "puan": 72,
    "noktalar": [[0.5, 0.5, 0.0, 0.99]] * 33,
}

# Sunucu istekleri ayri thread'lerde karsilar; koc modulu de baska bir
# thread'den yazacak. Bu yuzden ortak veriye kilitle erisilir.
_kilit = threading.Lock()
_durum = copy.deepcopy(BOS_DURUM)
_oynatma = {"t": None, "alinma_zamani": None, "oynuyor": None,  # oynuyor: None = istemci bildirmedi
            "istemci": None}  # oynatma anini kontrol eden sayfanin kimligi (None = kimliksiz/eski istemci)

# T12: ayni anda birden cok sayfa acikken (or. bilgisayarda unutulan sekme + gozluk) her biri
# farkli t gonderir; hepsine inanilirsa koc pozlar arasinda gidip gelir ve saniyede birkac
# bos kayit yazar. Bu yuzden t'yi yalniz TEK sayfa (kontrol eden) belirler; digerleri izler.
KONTROL_ZAMAN_ASIMI_SN = 3.0   # kontrol eden bu kadar susarsa baska sayfa devralabilir
ISTEMCI_KIMLIK_MAX = 64


def _kontrol_edebilir_mi(istemci, oynuyor, simdi):
    """Bu istegin t'si kabul edilsin mi? Kilit icinde cagrilir.

    Kurallar: kimliksiz (eski) istemci eskisi gibi her zaman kabul edilir; kontrol eden yoksa,
    ayni sayfaysa ya da kontrol eden KONTROL_ZAMAN_ASIMI_SN'dir susuyorsa kabul edilir;
    kontrol eden duraklatilmisken videoyu OYNATAN sayfa kontrolu devralir (kullanici
    hangi cihazda oynat'a bastiysa o cihaz gecerlidir)."""
    sahip = _oynatma["istemci"]
    if istemci is None or sahip is None or istemci == sahip:
        return True
    alinma = _oynatma["alinma_zamani"]
    if alinma is None or simdi - alinma > KONTROL_ZAMAN_ASIMI_SN:
        return True
    return oynuyor is True and _oynatma["oynuyor"] is False


# --- Bilgisayardan kumanda (AG-01) ---
# Panel komutu POST /kumanda ile birakir. Videoyla ilgili komutlari gozluk sayfasi, zaten 250 ms'de
# bir sordugu /durum yanitinda alir; kocla ilgili olanlari (video degistir, yeni oturum, kapat) kocu.py
# kendi dongusunde koc_komutlarini_al() ile ceker.
KUMANDA_GECERLILIK_SN = 3.0    # gozluk bu surede almadiysa komut dusurulur (sonradan beklenmedik oynatma olmasin)
ISTEMCI_KOMUTLARI = {"oynat", "duraklat", "git", "poz"}
KOC_KOMUTLARI = {"video", "oturum", "kapat"}
AYARLAR = {"otomatik", "ses_bilgisayar"}
KOD_BICIMI = re.compile(r"[A-Za-z0-9_-]{1,20}")   # takma kod (VG-04): kisisel ad degil

_kumandalar = []               # [{"no", "zaman", "komut", ...}] gozluk sayfasina gidecekler
_kumanda_no = 0
_koc_komutlari = []            # kocu.py'nin isleyecekleri
# Video degisince artar; gozluk sayfasi farki gorunce videoyu yeniden yukler. Saatle baslar ki koc
# yeniden baslatildiginda acik kalmis sayfa da farki gorsun.
_video_surum = int(time.time())
# Gozluk sayfasinin bildirdikleri: karsilama ekrani acik mi, video bitti mi, sayfa sesli okuyabiliyor mu
# (tarayici ekrana hic dokunulmadan sese izin vermez), poz geri sayimi (sn).
# oto: kisi kameradan cikti, ders kendiliginden durdu.
_BOS_ISTEMCI_BILGI = {"karsilama": None, "bitti": None, "ses": None, "oto": None, "kalan": None}
_istemci_bilgi = dict(_BOS_ISTEMCI_BILGI)
_ayar = {"otomatik": True,          # kisi kadraja girince video kendiliginden baslasin
         "ses_bilgisayar": False,   # koc mesajlarini gozluk yerine bilgisayardaki panel okusun
         "kose": 1}                 # gozlukte sag alttaki kutu: 1 iskelet, 2 kamera + egitmen iskeleti, 3 kamera + egitmen
KOSE_TURLERI = (1, 2, 3)
_kose_uret = None                   # kocu verir: tur -> JPEG bayt ya da None (kose_goruntusu.KoseGoruntusu.uret)
_panel = {"adres": "", "kod": "", "video": "", "videolar": [], "hazirlik": None, "hata": "", "kayitlar": [],
          "fps": None}

# Dayaniklilik testi (T19): gozluk sayfasinin 5 sn'de bir bildirdigi cihaz/oynatma sagligi ve esitleme farki.
SAGLIK_ALANLARI = ("pil", "isi", "sarj", "termal", "kare", "dusen", "takilma", "takilma_sn", "rtt_ort", "rtt_maks",
                   "gen", "yuk", "dpr", "ekran_gen", "ekran_yuk", "olcek")   # sayfa olculeri (gozlukte kesilme tanisi)
KOC_TAHMIN_SN = 1.0     # kocu.MAX_TAHMIN_SN ile ayni: koc son t'ye en fazla bu kadar sure ekler
_BOS_ESITLEME = {"n": 0, "toplam": 0.0, "maks": 0.0, "asan": 0, "kopma": 0, "kopma_maks_sn": 0.0}
_esitleme = dict(_BOS_ESITLEME)
_son_farklar = []       # [(an, fark)]: son birkac saniye; test araci saniyede bir okur
YAKIN_SN = 2.5
_son_sarma = None
_saglik = {}

# Unity uygulamasi (T15): gozlukten gelen bas egimi ve gozluge giden 3B referans iskelet
BAS_GECERLILIK_SN = 1.0
_bas = {"egim": None, "zaman": None}
_iskelet = []           # referans_iskelet.hazirla ciktisi; hazir degilse bos
_ayna = False           # kullanici pozu ayna gibi (sag/sol ters) yapiyor: iskelet de ters gosterilir


_ders = {"kisi": None,     # kamerada kisi var mi (gozluk, kisi ayrilinca dersi duraklatir)
         "ozet": None}     # mesaj_uret.ders_ozeti: ders sonunda gozlukte gosterilir


def ders_guncelle(kisi, ozet):
    """kocu her karede: kamerada kisi var mi ve oturumun o anki ozeti."""
    with _kilit:
        _ders.update(kisi=bool(kisi), ozet=dict(ozet) if ozet else None)


def iskelet_ayarla(pozlar):
    """kocu: videonun 3B referans iskeletleri hazir (ya da video degisti: bos liste)."""
    with _kilit:
        _iskelet[:] = pozlar


def ayna_guncelle(ayna):
    global _ayna
    with _kilit:
        _ayna = bool(ayna)


def bas_egimi():
    """Gozlugun bildirdigi bas egimi (derece, + yukari); bildirmiyorsa ya da eskidiyse None."""
    with _kilit:
        if _bas["zaman"] is None or time.monotonic() - _bas["zaman"] > BAS_GECERLILIK_SN:
            return None
        return _bas["egim"]


def _esitleme_olc(t, sarma, istemci, simdi):
    """Esitleme farki: yeni bildirim gelmeden hemen once kocun sandigi an ile gozlugun bildirdigi an.
    Sarma, video degisimi ve sayfa yenilenmesi fark sayilmaz. Kilit icinde, _oynatma guncellenmeden cagrilir."""
    global _son_sarma
    onceki_t, alinma, onceki_sarma = _oynatma["t"], _oynatma["alinma_zamani"], _son_sarma
    ayni_sayfa = istemci == _oynatma["istemci"]
    _son_sarma = sarma
    if sarma is None or onceki_t is None or alinma is None:
        return
    gecen = simdi - alinma
    if gecen > KONTROL_ZAMAN_ASIMI_SN:
        _esitleme["kopma"] += 1
        _esitleme["kopma_maks_sn"] = max(_esitleme["kopma_maks_sn"], gecen)
        return
    if not ayni_sayfa or sarma != onceki_sarma:
        return
    fark = abs(t - (onceki_t + (min(gecen, KOC_TAHMIN_SN) if _oynatma["oynuyor"] else 0)))
    _son_farklar[:] = [x for x in _son_farklar if simdi - x[0] <= YAKIN_SN] + [(simdi, fark)]
    _esitleme["n"] += 1
    _esitleme["toplam"] += fark
    _esitleme["maks"] = max(_esitleme["maks"], fark)
    _esitleme["asan"] += fark > 1.0


def panel_guncelle(**alanlar):
    """kocu.py panelde gosterilecek bilgileri (videolar, oturum kayitlari...) buraya yazar."""
    bilinmeyen = set(alanlar) - set(_panel)
    if bilinmeyen:
        raise KeyError(f"Panelde olmayan alan(lar): {sorted(bilinmeyen)}")
    with _kilit:
        _panel.update(alanlar)


def istemci_bilgisi():
    """kocu.py icin: {"karsilama", "bitti", "ses", "kalan", "otomatik"}. Gozluk bagli degilse ilk dordu None."""
    with _kilit:
        bilgi = _istemci_bilgi if _bagli_mi(time.monotonic()) else _BOS_ISTEMCI_BILGI
        return {**bilgi, "otomatik": _ayar["otomatik"]}


def _istemciye_ekle(simdi, **komut):
    """Gozluk sayfasinin alacagi komutu kuyruga koyar. Kilit icinde cagrilir."""
    global _kumanda_no
    _kumanda_no += 1
    _kumandalar[:] = [c for c in _kumandalar if simdi - c["zaman"] <= KUMANDA_GECERLILIK_SN]
    _kumandalar.append({"no": _kumanda_no, "zaman": simdi, **komut})


def videoyu_baslat():
    """kocu: kisi kadraja yerlesti, karsilama ekrani kapansin ve video oynasin."""
    with _kilit:
        _istemciye_ekle(time.monotonic(), komut="oynat")


_kamera = {"no": 0, "kare": None, "istek": None}      # demo sayfasi acikken kocun son kamera karesi
_kamera_yeni = threading.Condition()


def kamera_isteniyor():
    """Demo sayfasi acik mi? Degilse kocu kareyi hic kopyalamaz."""
    with _kamera_yeni:
        acik = _kamera["istek"] is not None and time.monotonic() - _kamera["istek"] < 2.0
        if not acik:
            _kamera["kare"] = None
        return acik


def kamera_guncelle(kare):
    with _kamera_yeni:
        _kamera.update(no=_kamera["no"] + 1, kare=kare)
        _kamera_yeni.notify_all()


def kose_uretici_ayarla(uret):
    global _kose_uret
    _kose_uret = uret


def kose_turu(yeni=None):
    """Secili kutu turu; yeni verilirse once onu secer (kocunun penceresindeki 1/2/3 tuslari)."""
    with _kilit:
        if yeni in KOSE_TURLERI:
            _ayar["kose"] = yeni
        return _ayar["kose"]


def koc_komutlarini_al():
    """Bekleyen koc komutlarini dondurur ve kuyrugu bosaltir."""
    with _kilit:
        komutlar = list(_koc_komutlari)
        _koc_komutlari.clear()
    return komutlar


def video_degistir(yol, pozlar):
    """Oynatilan videoyu ve poz zamanlarini birlikte degistirir. Eski videonun oynatma ani silinir;
    gozluk sayfasi yeni surumu gorup videoyu yukleyene kadar gonderdigi t kabul edilmez."""
    global VIDEO_YOLU, _video_surum
    with _kilit:
        VIDEO_YOLU = yol
        _pozlar[:] = [dict(p) for p in pozlar]
        _video_surum += 1
        _kumandalar.clear()
        _oynatma.update(t=None, alinma_zamani=None, oynuyor=None, istemci=None)
        _istemci_bilgi.update(_BOS_ISTEMCI_BILGI)


def _sayi(metin):
    """Istek parametresini sonlu sayiya cevirir; olmuyorsa None."""
    try:
        deger = float(metin)
    except (TypeError, ValueError):
        return None
    return deger if math.isfinite(deger) else None


def _bagli_mi(simdi):
    """Gozluk sayfasi yakin zamanda haber verdi mi? Kilit icinde cagrilir."""
    alinma = _oynatma["alinma_zamani"]
    return alinma is not None and simdi - alinma <= KONTROL_ZAMAN_ASIMI_SN


def _istemci_icin_kumandalar(son_no, simdi):
    """Sayfanin henuz gormedigi, suresi gecmemis komutlar. Kilit icinde cagrilir."""
    return [{k: v for k, v in c.items() if k != "zaman"} for c in _kumandalar
            if c["no"] > son_no and simdi - c["zaman"] <= KUMANDA_GECERLILIK_SN]


def _onaylananlari_koca_ilet(son_no):
    """"poz" komutunu koca, gozluk videoyu o poza sardiktan SONRA iletir (kilit icinde cagrilir).
    Erken iletilirse koc pozu eski oynatma aniyla baslatip hemen kapatir, bos bir kayit yazar."""
    for c in _kumandalar:
        if c["no"] <= son_no and c["komut"] == "poz":
            _koc_komutlari.append({"komut": "poz", "sira": c["sira"]})
    _kumandalar[:] = [c for c in _kumandalar if c["no"] > son_no]


def durum_guncelle(**alanlar):
    """Koc modulu yeni sonucu buradan yazar. Ornek:
    durum_guncelle(durum="duzeltme", mesaj="Sağ dizini biraz daha bük", sira=1)
    Rapor biciminde olmayan alan reddedilir."""
    bilinmeyen = set(alanlar) - set(BOS_DURUM)
    if bilinmeyen:
        raise KeyError(f"Rapor biciminde olmayan alan(lar): {sorted(bilinmeyen)}")
    with _kilit:
        _durum.update(alanlar)


def oynatma_ani():
    """Istemcinin bildirdigi son oynatma ani (sn) ve kac saniye once alindigi.
    Henuz bildirilmediyse (None, None). Karsilastirma motoru bunu kullanacak (IG-19)."""
    with _kilit:
        t, alinma = _oynatma["t"], _oynatma["alinma_zamani"]
    if t is None:
        return None, None
    return t, time.monotonic() - alinma


_pozlar = []   # poz basina sure modu: [{"sira", "baslangic_sn", "bitis_sn", "taninan_sn"}], /profil ile verilir


def profil_ayarla(pozlar):
    """kocu, istemcinin videoyu her pozda durdurabilmesi icin anahtar poz zamanlarini buraya yazar."""
    with _kilit:
        _pozlar[:] = [dict(p) for p in pozlar]


OLCUM_CSV_YOLU = os.path.join(PROJE_KLASORU, "cikti", "gecikme_istemci.csv")  # E1
_olcum = {}   # kocu'nun son kare zamanlari (E1); yalniz /durum?olc=1 ile disari verilir


def olcum_guncelle(**alanlar):
    """kocu, son karenin zaman damgalarini (epoch ms) ve surelerini buraya yazar (E1)."""
    with _kilit:
        _olcum.update(alanlar)


def oynatma_durumu():
    """oynatma_ani() + videonun oynayip oynamadigi (T9). (t, yas, oynuyor) dondurur.

    oynuyor: True/False (istemci ?oynuyor=1/0 gonderdiyse), bildirmediyse None.
    Henuz t yoksa (None, None, None)."""
    with _kilit:
        t, alinma, oynuyor = _oynatma["t"], _oynatma["alinma_zamani"], _oynatma["oynuyor"]
    if t is None:
        return None, None, None
    return t, time.monotonic() - alinma, oynuyor


app = Flask(__name__)
app.json.ensure_ascii = False  # Turkce karakterler ş yerine oldugu gibi gitsin
app.json.sort_keys = False     # alanlar rapordaki sirayla gitsin


@app.get("/")
def istemci():
    """Beam Pro / telefon tarayicisinda acilan istemci sayfasi (SCRUM-18 / T8).
    Sayfa ayni sunucudan geldigi icin /video ve /durum isteklerinde CORS gerekmez."""
    if not os.path.isfile(ISTEMCI_YOLU):
        abort(404, description=f"Istemci sayfasi bulunamadi: {ISTEMCI_YOLU}")
    return send_file(ISTEMCI_YOLU, mimetype="text/html")


@app.get("/uygulama")
def uygulama():
    """Beam Pro'ya kablosuz kurulum: tarayicida bu adres acilir, inen dosya kurulur."""
    if not os.path.isfile(UYGULAMA_YOLU):
        abort(404, description="Uygulama derlenmemis: python android/derle.py")
    return send_file(UYGULAMA_YOLU, mimetype="application/vnd.android.package-archive",
                     as_attachment=True, download_name="YogaKocu.apk")


@app.get("/uygulama3b")
def uygulama_3b():
    if not os.path.isfile(UYGULAMA_3B_YOLU):
        abort(404, description="Unity uygulamasi derlenmemis (unity/Assets/Editor/Kurulum.cs)")
    return send_file(UYGULAMA_3B_YOLU, mimetype="application/vnd.android.package-archive",
                     as_attachment=True, download_name="YogaKocu3B.apk")


@app.get("/video")
def video():
    if not os.path.isfile(VIDEO_YOLU):
        abort(404, description=f"Egitim videosu bulunamadi: {VIDEO_YOLU}")
    # conditional=True: tarayicinin Range isteklerine (206 Partial Content) cevap verir,
    # boylece video ileri/geri sarilabilir ve tamami inmeden oynamaya baslar.
    return send_file(VIDEO_YOLU, mimetype="video/mp4", conditional=True)


@app.get("/profil")
def profil():
    """Anahtar pozlarin zamanlari ve taninan sure (poz basina sure modu). Goruntu/aci icermez."""
    with _kilit:
        return jsonify(pozlar=[dict(p) for p in _pozlar])


@app.get("/iskelet3b")
def iskelet_3b():
    """Unity uygulamasi icin egitmenin her pozdaki 3B noktalari (IG-14). Goruntu icermez; hazir degilse bos."""
    with _kilit:
        return jsonify(pozlar=[dict(p) for p in _iskelet])


@app.get("/durum")
def durum():
    t_metin = request.args.get("t")
    if t_metin is not None:
        try:
            t = float(t_metin)
        except ValueError:
            return jsonify(hata="t sayi olmali, ornek: /durum?t=34.5"), 400
        if not math.isfinite(t):
            return jsonify(hata="t sonlu bir sayi olmali"), 400
        if t < 0:
            return jsonify(hata="t negatif olamaz"), 400
        oynuyor_metin = request.args.get("oynuyor")   # istege bagli: 1 = oynuyor, 0 = duraklatildi
        oynuyor = {"1": True, "0": False}.get(oynuyor_metin)
        istemci = (request.args.get("istemci") or "")[:ISTEMCI_KIMLIK_MAX] or None   # T12: sayfa kimligi
        with _kilit:
            simdi = time.monotonic()
            kontrol = _kontrol_edebilir_mi(istemci, oynuyor, simdi)
            surum = _sayi(request.args.get("video"))      # sayfanin yukledigi videonun surumu
            eski_video = surum is not None and surum != _video_surum
            if kontrol and not eski_video:                # eski videonun t'si yeni profille karsilastirilmasin
                _esitleme_olc(t, _sayi(request.args.get("sarma")), istemci, simdi)
                _oynatma.update(t=t, alinma_zamani=simdi, oynuyor=oynuyor, istemci=istemci)
                _istemci_bilgi.update({ad: {"1": True, "0": False}.get(request.args.get(ad))
                                       for ad in ("karsilama", "bitti", "ses", "oto")},
                                      kalan=_sayi(request.args.get("kalan")))
                bas = _sayi(request.args.get("bas"))          # yalniz Unity uygulamasi gonderir (IG-15)
                _bas.update(egim=bas if bas is not None and abs(bas) <= 90 else None, zaman=simdi)
            son_no = _sayi(request.args.get("kumanda"))   # sayfanin gordugu son komut; yoksa eskiler verilmez
            kumandalar = (_istemci_icin_kumandalar(son_no, simdi)
                          if kontrol and not eski_video and son_no is not None else [])
            if kontrol and not eski_video and son_no is not None:
                _onaylananlari_koca_ilet(son_no)
            ek = {"video_surum": _video_surum, "kumanda_no": _kumanda_no, "kumandalar": kumandalar,
                  "ses_bilgisayar": _ayar["ses_bilgisayar"], "ayna": _ayna,
                  "kisi": _ders["kisi"], "ozet": _ders["ozet"], "kose": _ayar["kose"]}

    with _kilit:
        yanit = copy.deepcopy(_durum)
        olcum = dict(_olcum)
    if t_metin is not None and request.args.get("istemci"):
        yanit["kontrol"] = kontrol   # yalniz kimlik gonderen istemciye; rapor alanlari degismez
        yanit.update(ek)             # kumanda (AG-01): ayni kural
    if request.args.get("olc") == "1":   # gecikme olcumu (E1): yalniz istenince; rapor alanlari degismez
        yanit["olcum"] = {**olcum, "sunucu_zamani_ms": time.time() * 1000}
    return jsonify(yanit)


@app.get("/kose")
def kose():
    """Sag alttaki kutunun kamera goruntulu hali (tek JPEG). Kisisel goruntu: yalniz panelden 2 ya da 3 secilmisken,
    yalniz kocun takip ettigi gozluge ve bu bilgisayara verilir; saklanmaz."""
    with _kilit:
        tur = _ayar["kose"]
        izinli = (request.remote_addr in ("127.0.0.1", "::1") or
                  (_oynatma["istemci"] is not None and request.args.get("istemci") == _oynatma["istemci"]))
    if not izinli:
        abort(403, description="Goruntu yalniz bagli gozluge verilir")
    jpeg = _kose_uret(tur) if tur > 1 and _kose_uret else None
    if jpeg is None:
        return "", 204
    return app.response_class(jpeg, mimetype="image/jpeg", headers={"Cache-Control": "no-store"})


def _yalniz_bu_bilgisayar():
    """Panel ve komutlari ayni Wi-Fi'daki baska cihazlara kapali: videoyu yalniz bu bilgisayar yonetir."""
    if request.remote_addr not in ("127.0.0.1", "::1"):
        abort(403, description="Panel yalniz kocun calistigi bilgisayarda acilir: http://localhost:5000/panel")


@app.get("/panel")
def panel():
    _yalniz_bu_bilgisayar()
    return send_file(PANEL_YOLU, mimetype="text/html", max_age=0)


@app.get("/panel/durum")
def panel_durum():
    """Panelin gosterdigi her sey tek yanitta. t gondermedigi icin gozlugun kontrolunu etkilemez."""
    _yalniz_bu_bilgisayar()
    with _kilit:
        simdi = time.monotonic()
        yanit = {
            "koc": copy.deepcopy(_durum),
            "gozluk": {"bagli": _bagli_mi(simdi), "t": _oynatma["t"], "oynuyor": _oynatma["oynuyor"],
                       **_istemci_bilgi},
            "pozlar": [dict(p) for p in _pozlar],
            "video_surum": _video_surum,
            "ayar": dict(_ayar),
            "saglik": dict(_saglik),
            "esitleme": {**_esitleme, "yakin_maks": max((f for an, f in _son_farklar if simdi - an <= YAKIN_SN), default=0.0)},
            **copy.deepcopy(_panel),
        }
    return jsonify(yanit)


# --- Demo kaydi (yalniz bu bilgisayar) ---
@app.get("/demo")
def demo():
    _yalniz_bu_bilgisayar()
    return send_file(DEMO_YOLU, mimetype="text/html", max_age=0)


@app.get("/izle")
def izle():
    """Gozluk sayfasinin kopyasi (index.html?izle=1) icin: gozlukte o an ne varsa. Gozlugun kontrolunu etkilemez."""
    _yalniz_bu_bilgisayar()
    with _kilit:
        simdi = time.monotonic()
        t = _oynatma["t"]
        if t is not None and _oynatma["oynuyor"]:
            t += min(simdi - _oynatma["alinma_zamani"], KOC_TAHMIN_SN)
        return jsonify({**copy.deepcopy(_durum), "video_surum": _video_surum, "kose": _ayar["kose"], **_ders,
                        "pozlar": [dict(p) for p in _pozlar],
                        "gozluk": {"bagli": _bagli_mi(simdi), "t": t, "oynuyor": _oynatma["oynuyor"], **_istemci_bilgi}})


@app.get("/kamera")
def kamera():
    """Kocun son kamera karesi; sayfada olan (son) karedeyse yenisini kisa sure bekler."""
    _yalniz_bu_bilgisayar()
    import cv2
    son = request.args.get("son", type=int)
    with _kamera_yeni:
        _kamera["istek"] = time.monotonic()
        _kamera_yeni.wait_for(lambda: _kamera["kare"] is not None and _kamera["no"] != son, timeout=0.5)
        no, kare = _kamera["no"], _kamera["kare"]
    if kare is None or no == son:
        return "", 204
    jpeg = cv2.imencode(".jpg", kare, [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tobytes()
    return app.response_class(jpeg, mimetype="image/jpeg", headers={"Cache-Control": "no-store", "X-No": str(no)})


@app.get("/demo/ses")
def demo_ses():
    _yalniz_bu_bilgisayar()
    metin = request.args.get("m", "").strip()[:200]
    wav = seslendir(metin) if metin else None
    if wav is None:
        return "", 204
    return app.response_class(wav, mimetype="audio/wav", headers={"Cache-Control": "max-age=3600"})


@app.post("/demo/kayit")
def demo_kayit():
    """Videonun siradaki parcasi dosyanin sonuna eklenir: tarayici kapansa bile o ana kadarki kayit durur."""
    _yalniz_bu_bilgisayar()
    ad = request.args.get("ad", "")
    # octet-stream: baska bir site izinsiz (on sorgusuz) gonderemez
    if not DEMO_ADI.fullmatch(ad) or request.mimetype != "application/octet-stream":
        abort(400)
    os.makedirs(DEMO_KAYIT_KLASORU, exist_ok=True)
    with open(os.path.join(DEMO_KAYIT_KLASORU, ad), "ab") as f:
        f.write(request.get_data())
    return jsonify(tamam=True)


@app.post("/kumanda")
def kumanda():
    """Ornek govdeler: {"komut":"oynat"}  {"komut":"git","t":12.5}  {"komut":"poz","sira":0}
    {"komut":"video","ad":"egitim.mp4"}  {"komut":"oturum","kod":"K01"}  {"komut":"kapat"}
    {"komut":"ayar","ad":"otomatik","deger":false}  {"komut":"ayar","ad":"kose","deger":2}
    "oturum" yeni kisiye gecer: kayitlar sifirlanir, gozlukte karsilama ekrani acilir."""
    _yalniz_bu_bilgisayar()
    veri = request.get_json(silent=True)   # yalniz application/json: baska bir site form ile komut gonderemez
    if not isinstance(veri, dict):
        return jsonify(hata="JSON nesnesi bekleniyor"), 400
    komut = veri.get("komut")
    if not isinstance(komut, str) or komut not in ISTEMCI_KOMUTLARI | KOC_KOMUTLARI | {"ayar"}:
        return jsonify(hata="bilinmeyen komut"), 400

    temiz = {"komut": komut}
    with _kilit:
        simdi = time.monotonic()
        if komut == "git":
            t = _sayi(veri.get("t"))
            if t is None or t < 0:
                return jsonify(hata="t sifir ya da pozitif bir sayi olmali"), 400
            temiz["t"] = t
        elif komut == "poz":
            sira = veri.get("sira")
            if type(sira) is not int or not 0 <= sira < len(_pozlar):
                return jsonify(hata="boyle bir poz yok"), 400
            temiz.update(sira=sira, t=_pozlar[sira]["baslangic_sn"])
        elif komut == "video":
            if veri.get("ad") not in _panel["videolar"]:
                return jsonify(hata="boyle bir video yok"), 400
            if _panel["hazirlik"] is not None:
                return jsonify(hata="baska bir video hazirlaniyor"), 409
            temiz["ad"] = veri["ad"]
            _panel.update(hazirlik=veri["ad"], hata="")
        elif komut == "oturum":
            kod = veri.get("kod")
            if not isinstance(kod, str) or not KOD_BICIMI.fullmatch(kod):
                return jsonify(hata="kod 1-20 harf, rakam, - ya da _ olmali"), 400
            temiz["kod"] = kod
            if _bagli_mi(simdi):
                _istemciye_ekle(simdi, komut="karsila")
        elif komut == "ayar":
            ad, deger = veri.get("ad"), veri.get("deger")
            if not (ad == "kose" and type(deger) is int and deger in KOSE_TURLERI or
                    ad in tuple(AYARLAR) and isinstance(deger, bool)):
                return jsonify(hata="ayar gecersiz"), 400
            _ayar[veri["ad"]] = veri["deger"]
            return jsonify(tamam=True)

        if komut in KOC_KOMUTLARI:
            _koc_komutlari.append(temiz)
            return jsonify(tamam=True)
        if not _bagli_mi(simdi):
            return jsonify(hata="gozluk bagli degil"), 409
        _istemciye_ekle(simdi, **temiz)
    return jsonify(tamam=True)


@app.post("/saglik")
def saglik_kaydet():
    """Gozluk sayfasinin cihaz ve oynatma sagligi (T19). Yalniz kontrol eden sayfadan, yalniz sayilar."""
    veri = request.get_json(silent=True)
    if not isinstance(veri, dict):
        return jsonify(hata="JSON nesnesi bekleniyor"), 400
    with _kilit:
        if veri.get("istemci") is None or veri["istemci"] != _oynatma["istemci"]:
            return jsonify(tamam=False)
        _saglik.clear()
        _saglik.update({ad: _sayi(veri.get(ad)) for ad in SAGLIK_ALANLARI}, zaman=time.time())
    return jsonify(tamam=True)


_OLCUM_ALANLARI = ["zaman_ms", "toplam_ms", "kocu_ms", "bekleme_ms", "ag_ms", "cizim_ms", "rtt_ms"]


@app.post("/olcum")
def olcum_kaydet():
    """Tarayicinin gecikme olcumlerini CSV'ye ekler (E1). Yalniz sayilar kabul edilir."""
    veri = request.get_json(silent=True)
    if not isinstance(veri, list) or not 0 < len(veri) <= 1000:
        return jsonify(hata="1-1000 satirlik bir liste bekleniyor"), 400
    satirlar = []
    for s in veri:
        try:
            satirlar.append([float(s[a]) for a in _OLCUM_ALANLARI])
        except (KeyError, TypeError, ValueError):
            return jsonify(hata="her satir su sayisal alanlari icermeli: " + ", ".join(_OLCUM_ALANLARI)), 400
    os.makedirs(os.path.dirname(OLCUM_CSV_YOLU), exist_ok=True)
    yeni = not os.path.isfile(OLCUM_CSV_YOLU)
    with open(OLCUM_CSV_YOLU, "a", encoding="utf-8", newline="") as f:
        if yeni:
            f.write(",".join(_OLCUM_ALANLARI) + "\n")
        for s in satirlar:
            f.write(",".join(f"{v:.1f}" for v in s) + "\n")
    return jsonify(yazildi=len(satirlar))


def yerel_ip():
    """Telefonun baglanacagi yerel ag adresini bulur (internete paket gondermez)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


if __name__ == "__main__":
    ayrac = argparse.ArgumentParser(description="Yoga kocu sunucusu")
    ayrac.add_argument("--ornek", action="store_true", help="rapordaki ornek durumla basla")
    ayrac.add_argument("--port", type=int, default=PORT)
    secenek = ayrac.parse_args()

    if secenek.ornek:
        durum_guncelle(**ORNEK_DURUM)

    ip = yerel_ip()
    print(f"Istemci: http://{ip}:{secenek.port}/")
    print(f"Video : http://{ip}:{secenek.port}/video")
    print(f"Durum : http://{ip}:{secenek.port}/durum?t=34.5")
    # 0.0.0.0: ayni Wi-Fi'daki telefon / Beam Pro da baglanabilsin
    app.run(host="0.0.0.0", port=secenek.port, threaded=True)
