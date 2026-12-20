"""Etiketli test kaydi cekme (T6 / T18, rapor VG-05). Olcum: olcum_f1.py

  python kayit_al.py --video videolar/egitim.mp4 --kod K01
  python kayit_al.py --video videolar/egitim.mp4 --kod K01 --ortam az_isik

Ekranda sirayla referans poz ve ne yapilacagi gorunur: "DOGRU YAP" ya da "BILEREK HATA: Sağ dizini daha
fazla bük". Etiketler cekimden ONCE kayitlar/etiketler.csv dosyasina yazilir; sonuca gore degistirilmez.
Yarida birakilirsa ayni komutla kaldigi yerden devam eder.

Tuslar: bosluk = geri sayimi baslat   g = bu kaydi gec   t = bir onceki kaydi yeniden cek   q = cik

GIZLILIK: kayitlarda yuz gorunur. Yalniz yazili onay verenler cekilir, ad yerine takma kod kullanilir;
kayitlar/ klasoru git'e girmez ve paylasilmamalidir.
"""
import argparse
import csv
import os
import random
import re
import sys
import time

import cv2
import numpy as np

import olcum_f1
from anahtar_poz import UYLUK, UYLUK_ESIGI
from canli_deneme import ascii_yap
from hatalar import ReferansHatasi
from karsilastirma import ZAMAN_PAYI_SN, karsilastir
from kocu import profili_hazirla
from mesaj_uret import BUYUK_FARK, hata_mesaji_uret

HAZIRLANMA_SN = 8      # kisi yerine gecip pozu alsin
KAYIT_SN = 5
DOGRU_TEKRAR = 2       # poz basina dogru kayit
HATA_SAYISI = 3        # poz basina hatali kayit
ORTAMLAR = ("normal", "az_isik", "uzak")
PANEL = (1280, 720)
PENCERE = "Etiketli kayit"


def hata_yonergesi(hedef):
    """Hedeften uzaklastiran hareket: acik eklem bukulur, bukulu eklem acilir,
    kaldirilan diz indirilir."""
    yon = "azalt" if hedef["aci"] >= 90 or hedef["eklem"] in UYLUK else "artir"
    return hata_mesaji_uret({"eklem": hedef["eklem"], "yon": yon, "fark": BUYUK_FARK})


def plan_yap(profil, video, kod, ortam, hata_sayisi=HATA_SAYISI):
    """Cekilecek kayitlar. Hangi eklemlerin bozulacagi takma koda gore secilir: kisiler farkli hatalar
    yapar, ayni kod icin plan hep aynidir."""
    plan = []
    for sira, poz in enumerate(profil["anahtar_pozlar"]):
        if poz["bitis_sn"] - poz["baslangic_sn"] < 2 * ZAMAN_PAYI_SN:
            continue     # koc bu kadar kisa pozu degerlendirmez
        t = round((poz["baslangic_sn"] + poz["bitis_sn"]) / 2, 2)
        hedefler = [h for h in poz["hedefler"]
                    if h["eklem"] not in UYLUK or h["aci"] >= UYLUK_ESIGI]    # basilan bacak indirilemez
        random.Random(f"{kod}/{video}/{sira}").shuffle(hedefler)
        isler = [("dogru", "", "Pozu doğru yap")] * DOGRU_TEKRAR
        isler += [(h["eklem"], h["eklem"], hata_yonergesi(h)) for h in hedefler[:hata_sayisi]]
        for no, (ad, eklem, yonerge) in enumerate(isler, 1):
            dosya = f"{os.path.splitext(video)[0]}_{kod}_{ortam}_p{sira + 1}_{no}_{ad}.mp4"
            plan.append({"dosya": dosya, "kod": kod, "video": video, "poz": sira + 1, "t": t,
                         "hatali_eklemler": eklem, "ortam": ortam, "yonerge": yonerge})
    return plan


def etiketleri_yaz(yol, plan):
    """Planin yeni satirlarini ekler; yazilmis bir etiketi degistirmez."""
    yeni_dosya = not os.path.isfile(yol)
    yazili = set() if yeni_dosya else {e["dosya"] for e in olcum_f1.etiketleri_oku(yol)}
    os.makedirs(os.path.dirname(yol) or ".", exist_ok=True)
    with open(yol, "a", encoding="utf-8-sig" if yeni_dosya else "utf-8", newline="") as f:
        y = csv.DictWriter(f, fieldnames=olcum_f1.ETIKET_SUTUNLARI)
        if yeni_dosya:
            y.writeheader()
        y.writerows(p for p in plan if p["dosya"] not in yazili)


def referans_kareleri(video_yolu, plan):
    """{poz: goruntu}: her pozun ortasindaki kare."""
    video, kareler = cv2.VideoCapture(video_yolu), {}
    for p in plan:
        if p["poz"] not in kareler:
            video.set(cv2.CAP_PROP_POS_MSEC, p["t"] * 1000)
            okundu, kare = video.read()
            # Ayna cevrilir: kisi gordugunu ayna gibi taklit edince egitmenle AYNI tarafi kullanir,
            # boylece yonergedeki "Sağ diz" profildeki sag dizdir.
            kareler[p["poz"]] = cv2.flip(kare, 1) if okundu else np.zeros((360, 640, 3), np.uint8)
    video.release()
    return kareler


def sigdir(kare, gen, yuk):
    """En-boy oranini bozmadan kutuya yerlestirir."""
    o = min(gen / kare.shape[1], yuk / kare.shape[0])
    k = cv2.resize(kare, (max(1, int(kare.shape[1] * o)), max(1, int(kare.shape[0] * o))))
    kutu = np.zeros((yuk, gen, 3), np.uint8)
    y, x = (yuk - k.shape[0]) // 2, (gen - k.shape[1]) // 2
    kutu[y:y + k.shape[0], x:x + k.shape[1]] = k
    return kutu


def ekran(kare, referans, p, sira, toplam, alt, renk):
    gen, yuk = PANEL
    e = np.zeros((yuk, gen, 3), np.uint8)
    e[110:610, :640] = sigdir(referans, 640, 500)
    e[110:610, 640:] = sigdir(cv2.flip(kare, 1), 640, 500)     # kisi kendini ayna gibi gorsun (kayit cevrilmez)
    hata = bool(p["hatali_eklemler"])
    baslik = ("BILEREK HATA: " if hata else "") + ascii_yap(p["yonerge"])
    cv2.putText(e, baslik, (20, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.25, (80, 80, 255) if hata else (80, 220, 80), 3, cv2.LINE_AA)
    cv2.putText(e, f"Kayit {sira + 1}/{toplam}   Poz {p['poz']}   Ortam: {p['ortam']}" + ("   (belirgin ama abartmadan; digerlerini bozma)" if hata else ""),
                (20, 92), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (220, 220, 220), 2, cv2.LINE_AA)
    cv2.putText(e, alt, (20, 675), cv2.FONT_HERSHEY_SIMPLEX, 1.1, renk, 3, cv2.LINE_AA)
    return e


def bip(frekans, ms=150):
    try:
        import winsound
        winsound.Beep(frekans, ms)
    except (ImportError, RuntimeError):
        pass


def olculebilir_oran(yol, profil, t):
    """Kayitta gerekli eklemler ne kadar gorunuyor? Yalniz kadraji denetler; sistemin hatayi bulup bulmadigi
    BILEREK gosterilmez, yoksa "bulana kadar yeniden cek" diye sonuc yanli olur."""
    kareler, _, _ = olcum_f1.kayit_acilari(yol, olcum_f1.model_yolu("lite"))
    kareler = [k for k in kareler if k["t"] >= olcum_f1.ISINMA_SN]
    gorunen = sum(k["acilar"] is not None and karsilastir(k["acilar"], profil, t)["durum"] != "kadraja_gir" for k in kareler)
    return gorunen / len(kareler) if kareler else 0.0


def kaydet(yol, kareler, sure):
    fps = max(1.0, round(len(kareler) / sure, 1))
    yuk, gen = kareler[0].shape[:2]
    gecici = yol + ".yarim.mp4"
    y = cv2.VideoWriter(gecici, cv2.VideoWriter_fourcc(*"mp4v"), fps, (gen, yuk))
    if not y.isOpened():
        raise ReferansHatasi(f"Kayit yazilamadi: {yol}")
    for k in kareler:
        y.write(k)
    y.release()
    os.replace(gecici, yol)


def main():
    ayrac = argparse.ArgumentParser(description="F1 olcumu icin etiketli kayit cek")
    ayrac.add_argument("--video", required=True, help="referans egitim videosu")
    ayrac.add_argument("--kod", required=True, help="kisinin takma kodu, orn. K01 (ad yazmayin)")
    ayrac.add_argument("--ortam", choices=ORTAMLAR, default="normal")
    ayrac.add_argument("--hata-sayisi", type=int, default=HATA_SAYISI, help="poz basina hatali kayit")
    ayrac.add_argument("--kamera", default="0", help="kamera numarasi ya da video dosyasi (test icin)")
    ayrac.add_argument("--klasor", default=olcum_f1.KAYIT_KLASORU)
    s = ayrac.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9-]{1,12}", s.kod):
        sys.exit("Kod 1-12 harf, rakam ya da - olmali (orn. K01).")
    if not os.path.isfile(s.video):
        sys.exit(f"Video yok: {s.video}")

    profil, _ = profili_hazirla(s.video, None)
    plan = plan_yap(profil, os.path.basename(s.video), s.kod, s.ortam, s.hata_sayisi)
    if not plan:
        sys.exit("Bu videoda yeterince uzun anahtar poz yok.")
    etiketleri_yaz(os.path.join(s.klasor, olcum_f1.ETIKET_DOSYASI), plan)
    referans = referans_kareleri(s.video, plan)
    kamera = cv2.VideoCapture(int(s.kamera) if s.kamera.isdigit() else s.kamera)
    if not kamera.isOpened():
        sys.exit(f"Kamera acilamadi: {s.kamera}")

    yol = lambda i: os.path.join(s.klasor, plan[i]["dosya"])
    sira = next((i for i in range(len(plan)) if not os.path.isfile(yol(i))), len(plan))
    print(f"{len(plan)} kayit planlandi, {sum(os.path.isfile(yol(i)) for i in range(len(plan)))} tanesi zaten var.")
    onceki, not_metni, son_sn = None, "", None
    geri_bas = None       # geri sayimin basladigi an
    kayit_bas, kareler = None, []
    while sira < len(plan):
        okundu, kare = kamera.read()
        if not okundu:
            print("Kameradan goruntu gelmiyor.")
            break
        simdi, p = time.perf_counter(), plan[sira]
        if kayit_bas is not None:
            kareler.append(kare)
            alt, renk = f"KAYIT  {max(0, KAYIT_SN - (simdi - kayit_bas)):.0f}   KIPIRDAMA", (60, 60, 255)
            if simdi - kayit_bas >= KAYIT_SN:
                bip(600, 400)
                kaydet(yol(sira), kareler, simdi - kayit_bas)
                oran = olculebilir_oran(yol(sira), profil, p["t"])
                not_metni = "" if oran > 0.8 else f"Onceki kayitta beden tam gorunmuyor (%{oran * 100:.0f}): t ile yeniden cek. "
                print(f"  {p['dosya']}  gorunurluk %{oran * 100:.0f}" + ("  YENIDEN CEKIN (t)" if not_metni else ""), flush=True)
                kayit_bas, kareler, onceki = None, [], sira
                sira = next((i for i in range(sira + 1, len(plan)) if not os.path.isfile(yol(i))), len(plan))
                if sira == len(plan) and not_metni:
                    sira = onceki      # son kayit kotuyse cikmadan yeniden cekilebilsin
                continue
        elif geri_bas is not None:
            kalan = int(np.ceil(HAZIRLANMA_SN - (simdi - geri_bas)))
            if kalan != son_sn and 0 < kalan <= 3:
                bip(900)
            son_sn = kalan
            alt, renk = f"Pozu al:  {kalan}", (0, 200, 255)
            if kalan <= 0:
                bip(1400, 300)
                geri_bas, kayit_bas = None, time.perf_counter()
                continue
        else:
            alt, renk = not_metni + "Bosluk: basla   g: gec   t: oncekini yeniden cek   q: cik", (255, 255, 255)
        cv2.imshow(PENCERE, ekran(kare, referans[p["poz"]], p, sira, len(plan), alt, renk))
        tus = cv2.waitKey(1) & 0xFF
        if tus == ord("q"):
            break
        if kayit_bas is not None:
            continue
        if tus == ord(" ") and geri_bas is None:
            geri_bas, not_metni = simdi, ""
        elif tus == ord("g"):
            geri_bas, sira, not_metni = None, sira + 1, ""
        elif tus == ord("t") and onceki is not None:
            geri_bas, sira, not_metni = None, onceki, ""

    kamera.release()
    cv2.destroyAllWindows()
    var = sum(os.path.isfile(yol(i)) for i in range(len(plan)))
    print(f"\n{var}/{len(plan)} kayit tamam. " + ("Olcum: python olcum_f1.py" if var == len(plan) else "Ayni komutla kaldigi yerden devam eder."))


if __name__ == "__main__":
    main()
