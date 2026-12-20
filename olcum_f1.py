"""F1 olcumu ve model karsilastirmasi (T18 / SCRUM-28, rapor H1, PT-04, PT-06).

kayit_al.py ile cekilen etiketli kayitlari kocla ayni islem hattindan gecirir ve sistem kararini
onceden yazilmis etiketle karsilastirir.

  python olcum_f1.py                         # lite model
  python olcum_f1.py --model lite full heavy # PT-04: model karsilastirmasi

KARAR KURALI (kayitlara bakilmadan once sabitlendi; sonuca gore degistirilmemeli):
  - Kaydin ilk ISINMA_SN saniyesi sayilmaz (yumusatma penceresi dolsun).
  - Bir eklem, olculebilen karelerin en az yarisinda hatali bulunduysa "sistem bu eklemi bildirdi" sayilir.
  - "poz_yok" kareleri olculmustur ama hata bildirmez: etiketli hata orada kacirilmis olur.
  - Karelerin yarisindan cogu olculemediyse (kadraj) kayit F1'e girmez; sayisi ayrica yazilir.

Uc olcum verilir:
  eklem : dogru eklem bildirildi mi? (VG-05 etiketi "hangi eklem" oldugu icin ana olcum)
  kayit : hatali kayitta hata var dendi mi, dogru kayitta susuldu mu? (hangi eklem oldugu onemsiz)
  ilk mesaj : hatali kayitlarda en cok one cikan hata etiketli eklem mi? (kullanici once bunu duyar)

Cikti: cikti/f1/sonuc.md ve cikti/f1/kayitlar.csv
"""
import argparse
import csv
import os
import random
import sys
import time
from collections import Counter

import cv2
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions, vision

import referans_isleyici
from acilar import AciYumusatici, hesapla_acilar
from anahtar_poz import profil_olustur
from gecikme import istatistik
from hatalar import ReferansHatasi
from karsilastirma import anahtar_poz_bul, karsilastir, kameraya_donuk_mu, profil_oku

KAYIT_KLASORU = "kayitlar"
ETIKET_DOSYASI = "etiketler.csv"
ETIKET_SUTUNLARI = ["dosya", "kod", "video", "poz", "t", "hatali_eklemler", "ortam", "yonerge"]
CIKTI_KLASORU = os.path.join("cikti", "f1")
MODELLER = ("lite", "full", "heavy")
ISLEME_GENISLIGI = 960     # kocu.py ile ayni
ISINMA_SN = 1.0
KARAR_ORANI = 0.5
HEDEF_F1 = 0.80


def model_yolu(ad):
    return f"pose_landmarker_{ad}.task"


# ------------------------------------------------------------------ etiketler
def etiketleri_oku(yol):
    with open(yol, encoding="utf-8-sig", newline="") as f:
        satirlar = list(csv.DictReader(f))
    for s in satirlar:
        s["t"] = float(s["t"])
        s["hatali"] = {e for e in s["hatali_eklemler"].split(";") if e}
    return satirlar


def tarafsiz_turler(poz):
    """Profilde "yakin_diz" gibi tarafsiz hedefi olan eklem turleri: bunlarda sag/sol ayirt edilmez."""
    return {h["eklem"][len("yakin_"):] for h in poz["hedefler"] if h["eklem"].startswith("yakin_")}


def eklem_adi(ad, tarafsiz):
    """Etiketi ve sistem ciktisini ayni ada indirger: tarafsiz turde "sag_diz" / "yakin_diz" -> "diz"."""
    taraf, _, tur = ad.partition("_")
    return tur if taraf in ("sag", "sol", "yakin") and tur in tarafsiz else ad


# ------------------------------------------------------------------ islem hatti (kocu.py ile ayni sira)
def kayit_acilari(video_yolu, model_dosyasi, ayna=False):
    """(kareler, fps, sureler_ms). kareler: [{"t", "acilar", "ham"}]; kisi yoksa ikisi de None.
    ham: yumusatilmamis acilar. ayna: aynadaki yansima cekilmis, sag/sol duzelsin diye kare cevrilir (T17)."""
    video = cv2.VideoCapture(video_yolu)
    if not video.isOpened():
        raise ReferansHatasi(f"Kayit acilamadi: {video_yolu}")
    fps = video.get(cv2.CAP_PROP_FPS) or 30.0
    ayarlar = vision.PoseLandmarkerOptions(base_options=BaseOptions(model_asset_path=model_dosyasi),
                                           running_mode=vision.RunningMode.VIDEO)
    yumusatici, kareler, sureler = AciYumusatici(), [], []
    with vision.PoseLandmarker.create_from_options(ayarlar) as model:
        while True:
            okundu, kare = video.read()
            if not okundu:
                break
            basla = time.perf_counter()
            yuk, gen = kare.shape[:2]
            if gen > ISLEME_GENISLIGI:
                kare = cv2.resize(kare, (ISLEME_GENISLIGI, round(yuk * ISLEME_GENISLIGI / gen)))
                yuk, gen = kare.shape[:2]
            if ayna:
                kare = cv2.flip(kare, 1)
            t = len(kareler) / fps
            sonuc = model.detect_for_video(
                mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(kare, cv2.COLOR_BGR2RGB)), int(t * 1000))
            acilar = ham = None
            if sonuc.pose_landmarks:
                nokta = sonuc.pose_landmarks[0]
                xy = [(n.x * gen, n.y * yuk) for n in nokta]
                gorunurluk = [n.visibility for n in nokta]
                ham = hesapla_acilar(xy, gorunurluk)
                acilar = yumusatici.ekle(ham)
                acilar["kameraya_donuk"] = kameraya_donuk_mu(xy, gorunurluk)
            sureler.append((time.perf_counter() - basla) * 1000)
            kareler.append({"t": t, "acilar": acilar, "ham": ham})
    video.release()
    return kareler, fps, sureler


def karar_ver(kareler, profil, t):
    """Kaydin sistem karari. {"olculen_oran", "poz_yok_oran", "bildirilen": {eklem: oran}, "ilk": eklem|None}
    "ilk": en cok karede EN BUYUK hata olan eklem (kullaniciya once o soylenir)."""
    sira = anahtar_poz_bul(profil, t)
    if sira is None:
        raise ReferansHatasi(f"t={t:.1f} sn bu profilde bir anahtar poza denk gelmiyor")
    tarafsiz = tarafsiz_turler(profil["anahtar_pozlar"][sira])
    toplam = olculen = poz_yok = 0
    sayac, en_buyuk = Counter(), Counter()
    for k in kareler:
        if k["t"] < ISINMA_SN:
            continue
        toplam += 1
        if k["acilar"] is None:
            continue
        s = karsilastir(k["acilar"], profil, t)
        if s["durum"] == "kadraja_gir":
            continue
        olculen += 1
        poz_yok += s["durum"] == "poz_yok"
        adlar = [eklem_adi(h["eklem"], tarafsiz) for h in s["hatalar"]]
        sayac.update(set(adlar))
        en_buyuk.update(adlar[:1])
    oranlar = {ad: n / olculen for ad, n in sayac.items()}
    bildirilen = {ad: o for ad, o in oranlar.items() if o >= KARAR_ORANI}
    ilk = next((ad for ad, _ in en_buyuk.most_common() if ad in bildirilen), None)
    return {"olculen_oran": olculen / toplam if toplam else 0.0, "poz_yok_oran": poz_yok / olculen if olculen else 0.0,
            "bildirilen": bildirilen, "ilk": ilk, "tarafsiz": tarafsiz}


# ------------------------------------------------------------------ olcutler
def prf(dp, yp, yn):
    """(kesinlik, duyarlilik, F1); payda 0 ise None."""
    kesinlik = dp / (dp + yp) if dp + yp else None
    duyarlilik = dp / (dp + yn) if dp + yn else None
    f1 = 2 * dp / (2 * dp + yp + yn) if dp + yp + yn else None
    return kesinlik, duyarlilik, f1


def eklem_sayimi(satirlar):
    dp = sum(len(s["etiket"] & s["sistem"]) for s in satirlar)
    return dp, sum(len(s["sistem"] - s["etiket"]) for s in satirlar), sum(len(s["etiket"] - s["sistem"]) for s in satirlar)


def kayit_sayimi(satirlar):
    return (sum(bool(s["etiket"]) and bool(s["sistem"]) for s in satirlar),
            sum(not s["etiket"] and bool(s["sistem"]) for s in satirlar),
            sum(bool(s["etiket"]) and not s["sistem"] for s in satirlar))


def guven_araligi(satirlar, sayim, tekrar=1000):
    """F1 icin %95 aralik: kayitlar yeniden orneklenir. Az kayitla F1'in ne kadar oynak oldugunu gosterir."""
    if len(satirlar) < 2:
        return None
    r = random.Random(0)
    f1ler = sorted(f for f in (prf(*sayim(r.choices(satirlar, k=len(satirlar))))[2] for _ in range(tekrar)) if f is not None)
    return (f1ler[int(0.025 * len(f1ler))], f1ler[int(0.975 * (len(f1ler) - 1))]) if f1ler else None


def _yaz(x):
    return "–" if x is None else f"{x:.2f}".replace(".", ",")


def _tablo(basliklar, satirlar):
    return ["| " + " | ".join(basliklar) + " |", "|" + "---|" * len(basliklar)] + \
           ["| " + " | ".join(str(h) for h in s) + " |" for s in satirlar]


def _olcum_satiri(ad, satirlar, sayim):
    dp, yp, yn = sayim(satirlar)
    k, d, f = prf(dp, yp, yn)
    g = guven_araligi(satirlar, sayim)
    return [ad, len(satirlar), dp, yp, yn, _yaz(k), _yaz(d), f"**{_yaz(f)}**", f"{_yaz(g[0])}–{_yaz(g[1])}" if g else "–"]


def sonuc_metni(sonuclar):
    """sonuclar: {model: {"satirlar": [...], "sureler": [...]}} -> Markdown."""
    basliklar = ["", "Kayıt", "Doğru bulunan", "Fazladan", "Kaçırılan", "Kesinlik", "Duyarlılık", "F1", "%95 aralık"]
    m = ["# F1 ölçümü (T18 / SCRUM-28)", "",
         f"Karar kuralı: eklem, ölçülebilen karelerin en az %{round(100 * KARAR_ORANI)}'inde hatalıysa bildirilmiş sayılır; "
         f"ilk {ISINMA_SN:.0f} sn sayılmaz. Hedef: F1 ≥ {_yaz(HEDEF_F1)}.", ""]
    for model, s in sonuclar.items():
        gecerli = [x for x in s["satirlar"] if x["gecerli"]]
        m += [f"## Model: {model}", ""]
        if len(gecerli) < len(s["satirlar"]):
            m += [f"{len(s['satirlar']) - len(gecerli)} kayıt kadraj yüzünden ölçülemedi ve hesaba katılmadı.", ""]
        if not gecerli:
            m += ["Ölçülebilen kayıt yok.", ""]
            continue
        m += _tablo(basliklar, [_olcum_satiri("Eklem (ana ölçüm)", gecerli, eklem_sayimi),
                                _olcum_satiri("Kayıt (hata var/yok)", gecerli, kayit_sayimi)])
        f1 = prf(*eklem_sayimi(gecerli))[2]
        hatali = [x for x in gecerli if x["etiket"]]
        m += ["", "Hedef " + ("hesaplanamadı." if f1 is None else "**sağlandı**." if f1 >= HEDEF_F1 else "**sağlanmadı**.")]
        if hatali:
            m += [f"İlk söylenen hata, hatalı kayıtların {sum(x['ilk'] in x['etiket'] for x in hatali)}/{len(hatali)} tanesinde doğru eklemdi."]
        pozyok = sum(x["poz_yok_oran"] >= KARAR_ORANI for x in gecerli)
        if pozyok:
            m += [f"{pozyok} kayıtta sistem çoğunlukla \"poz yapılmıyor\" dedi ve hata bildirmedi."]
        for baslik, alan in (("Ortam etkisi (PT-06)", "ortam"), ("Pozlara göre", "poz_adi")):
            gruplar = {}
            for x in gecerli:
                gruplar.setdefault(x[alan], []).append(x)
            m += ["", f"### {baslik} (eklem)", ""]
            m += _tablo(basliklar, [_olcum_satiri(ad, g, eklem_sayimi) for ad, g in sorted(gruplar.items())])
        m += ["", "### Eklemlere göre", ""]
        adlar = sorted({e for x in gecerli for e in x["etiket"] | x["sistem"]})
        m += _tablo(["Eklem", "Doğru bulunan", "Fazladan", "Kaçırılan"],
                    [[a, sum(a in x["etiket"] & x["sistem"] for x in gecerli), sum(a in x["sistem"] - x["etiket"] for x in gecerli),
                      sum(a in x["etiket"] - x["sistem"] for x in gecerli)] for a in adlar])
        m += [""]
    m += ["## Model hızı (PT-04)", ""]
    satirlar = []
    for model, s in sonuclar.items():
        ist = istatistik(s["sureler"])
        f1 = prf(*eklem_sayimi([x for x in s["satirlar"] if x["gecerli"]]))[2]
        satirlar.append([model, round(ist["ort"]), round(ist["p95"]), round(1000 / ist["ort"]) if ist["ort"] else "–", _yaz(f1)])
    m += _tablo(["Model", "Kare başına ort. ms", "%95 ms", "En fazla kare/sn", "F1 (eklem)"], satirlar)
    m += ["", "Hız yalnız poz kestirimi ve açı hesabını içerir; canlı koçun hızı PT-01'de ayrıca ölçülür.", ""]
    return "\n".join(m)


# ------------------------------------------------------------------ ana akis
def profil_hazirla(video, model, klasor="videolar"):
    """Referans acilar da ayni modelle cikarilir (canli hatla ayni model olmali). lite: kocun kendi profili."""
    ad = os.path.splitext(video)[0]
    yol = os.path.join("cikti", f"{ad}_profil.json") if model == "lite" else os.path.join(CIKTI_KLASORU, f"{ad}_{model}_profil.json")
    if os.path.isfile(yol):
        return profil_oku(yol)
    print(f"{model} profili {video} videosundan cikariliyor; birkac dakika surebilir...", flush=True)
    onceki, referans_isleyici.MODEL = referans_isleyici.MODEL, model_yolu(model)
    try:
        kareler, fps = referans_isleyici.acilari_cikar(os.path.join(klasor, video))
    finally:
        referans_isleyici.MODEL = onceki
    profil = profil_olustur(kareler, fps, video)
    os.makedirs(os.path.dirname(yol), exist_ok=True)
    referans_isleyici.profil_yaz(profil, yol)
    return profil


def main():
    ayrac = argparse.ArgumentParser(description="F1 olcumu ve model karsilastirmasi")
    ayrac.add_argument("--kayitlar", default=KAYIT_KLASORU)
    ayrac.add_argument("--model", nargs="+", choices=MODELLER, default=["lite"])
    s = ayrac.parse_args()

    etiket_yolu = os.path.join(s.kayitlar, ETIKET_DOSYASI)
    if not os.path.isfile(etiket_yolu):
        sys.exit(f"Etiket dosyasi yok: {etiket_yolu}. Once kayit_al.py ile kayit cekin.")
    etiketler = etiketleri_oku(etiket_yolu)
    var = [e for e in etiketler if os.path.isfile(os.path.join(s.kayitlar, e["dosya"]))]
    print(f"{len(var)} kayit bulundu ({len(etiketler) - len(var)} planli kayit cekilmemis).", flush=True)
    if not var:
        sys.exit("Olculecek kayit yok.")
    for model in s.model:
        if not os.path.isfile(model_yolu(model)):
            sys.exit(f"Model dosyasi yok: {model_yolu(model)}")

    sonuclar = {}
    for model in s.model:
        satirlar, sureler = [], []
        for i, e in enumerate(var, 1):
            print(f"  {model} {i}/{len(var)} {e['dosya']}", flush=True)
            try:
                profil = profil_hazirla(e["video"], model)
                kareler, _, sure = kayit_acilari(os.path.join(s.kayitlar, e["dosya"]), model_yolu(model))
                karar = karar_ver(kareler, profil, e["t"])
            except ReferansHatasi as hata:
                print("    ATLANDI:", hata, flush=True)
                continue
            sureler += sure[1:]     # ilk kare model isinmasi
            satirlar.append({**e, "etiket": {eklem_adi(a, karar["tarafsiz"]) for a in e["hatali"]},
                             "sistem": set(karar["bildirilen"]), "ilk": karar["ilk"], "poz_yok_oran": karar["poz_yok_oran"],
                             "olculen_oran": karar["olculen_oran"], "gecerli": karar["olculen_oran"] > 1 - KARAR_ORANI,
                             "poz_adi": f"{e['video']} poz {e['poz']}"})
        sonuclar[model] = {"satirlar": satirlar, "sureler": sureler}

    os.makedirs(CIKTI_KLASORU, exist_ok=True)
    metin = sonuc_metni(sonuclar)
    with open(os.path.join(CIKTI_KLASORU, "sonuc.md"), "w", encoding="utf-8") as f:
        f.write(metin)
    with open(os.path.join(CIKTI_KLASORU, "kayitlar.csv"), "w", encoding="utf-8-sig", newline="") as f:
        y = csv.writer(f)
        y.writerow(["model", "dosya", "ortam", "etiket", "sistem", "ilk_mesaj", "olculen_oran", "poz_yok_oran", "hesaba_katildi"])
        for model, r in sonuclar.items():
            for x in r["satirlar"]:
                y.writerow([model, x["dosya"], x["ortam"], ";".join(sorted(x["etiket"])), ";".join(sorted(x["sistem"])), x["ilk"] or "",
                            round(x["olculen_oran"], 2), round(x["poz_yok_oran"], 2), int(x["gecerli"])])
    print("\n" + metin)
    print(f"Kaydedildi: {CIKTI_KLASORU}")


if __name__ == "__main__":
    main()
