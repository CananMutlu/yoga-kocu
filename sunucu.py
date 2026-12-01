"""Koc sunucusu (SCRUM-17 / T7, rapor AG-03).

Sabit birim (bilgisayar) ile giyilebilir birim (Beam Pro) arasindaki tek
haberlesme noktasi:
  GET /               -> istemci sayfasi (istemci/index.html, SCRUM-18)
  GET /video         -> egitim videosu (ileri/geri sarma icin Range destekli)
  GET /durum?t=34.5   -> istemci oynatma anini bildirir, son kocluk durumu JSON

Canli kamera goruntusu bu sunucudan ASLA gonderilmez; agda yalnizca egitim
videosu ve sayisal veri dolasir.

Calistirma:
  python sunucu.py            # bos (hazirlik) durumla baslar
  python sunucu.py --ornek    # rapordaki ornek yanitla baslar (test icin)
"""

import argparse
import copy
import os
import socket
import threading
import time

from flask import Flask, abort, jsonify, request, send_file

PROJE_KLASORU = os.path.dirname(os.path.abspath(__file__))
VIDEO_YOLU = os.path.join(PROJE_KLASORU, "videolar", "egitim.mp4")
ISTEMCI_YOLU = os.path.join(PROJE_KLASORU, "istemci", "index.html")  # SCRUM-18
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
_oynatma = {"t": None, "alinma_zamani": None, "oynuyor": None}  # oynuyor: None = istemci bildirmedi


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


@app.get("/video")
def video():
    if not os.path.isfile(VIDEO_YOLU):
        abort(404, description=f"Egitim videosu bulunamadi: {VIDEO_YOLU}")
    # conditional=True: tarayicinin Range isteklerine (206 Partial Content) cevap verir,
    # boylece video ileri/geri sarilabilir ve tamami inmeden oynamaya baslar.
    return send_file(VIDEO_YOLU, mimetype="video/mp4", conditional=True)


@app.get("/durum")
def durum():
    t_metin = request.args.get("t")
    if t_metin is not None:
        try:
            t = float(t_metin)
        except ValueError:
            return jsonify(hata="t sayi olmali, ornek: /durum?t=34.5"), 400
        if t < 0:
            return jsonify(hata="t negatif olamaz"), 400
        oynuyor_metin = request.args.get("oynuyor")   # istege bagli: 1 = oynuyor, 0 = duraklatildi
        oynuyor = {"1": True, "0": False}.get(oynuyor_metin)
        with _kilit:
            _oynatma["t"] = t
            _oynatma["alinma_zamani"] = time.monotonic()
            _oynatma["oynuyor"] = oynuyor

    with _kilit:
        yanit = copy.deepcopy(_durum)
        olcum = dict(_olcum)
    if request.args.get("olc") == "1":   # gecikme olcumu (E1): yalniz istenince; rapor alanlari degismez
        yanit["olcum"] = {**olcum, "sunucu_zamani_ms": time.time() * 1000}
    return jsonify(yanit)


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
