"""Gecikme olcumu (E1, rapor PT-02: toplam gecikme <= 1 sn).

Iki parca olculur:
  1. VERI YASI: kamera karesi -> gozlukte gorunme. Parcalari:
       kocu_ms     kare okunduktan durum yazilana kadar (iskelet + karsilastirma + oturum)
       bekleme_ms  yazilan durumun bir sonraki tarayici istegine kadar beklemesi (0.5 sn'de bir sorar)
       ag_ms       istek/yanit gidis-donus suresinin yarisi
       cizim_ms    yanit alindiktan ekrana cizilene kadar
     Her sure KENDI saatiyle olculur, sonra toplanir: cihaz saatlerinin senkron olmasi gerekmez.
  2. ALGORITMIK GECIKME: hata basladiktan sonra yumusatma (10 kare) ve titreme onleme
     yuzunden mesajin cikmasi. Gercek kod (AciYumusatici, karsilastir, PozOturumu) ile benzetilir.

Kullanim:
  python gecikme.py                       # algoritmik gecikme (15 ve 30 kare/sn)
  python gecikme.py --rapor [csv]         # tarayicinin yazdigi cikti/gecikme_istemci.csv ozeti
"""
import argparse
import csv
import os
import statistics
import sys

from acilar import AciYumusatici
from karsilastirma import karsilastir
from poz_oturumu import DUZELTME, PozOturumu

HEDEF_MS = 1000  # rapor PT-02
CSV_SUTUNLARI = ["zaman_ms", "toplam_ms", "kocu_ms", "bekleme_ms", "ag_ms", "cizim_ms", "rtt_ms"]
VARSAYILAN_CSV = os.path.join("cikti", "gecikme_istemci.csv")


def istatistik(degerler):
    """n, ortalama, medyan, %95 ve en buyuk (ms)."""
    d = sorted(float(x) for x in degerler)
    if not d:
        return {"n": 0, "ort": 0.0, "medyan": 0.0, "p95": 0.0, "maks": 0.0}
    p95 = d[min(len(d) - 1, int(0.95 * (len(d) - 1) + 0.5))]
    return {"n": len(d), "ort": statistics.fmean(d), "medyan": statistics.median(d), "p95": p95, "maks": d[-1]}


def algoritmik_gecikme(fps=30.0, adim_derece=40.0, karar_bekleme_sn=None):
    """Hata aninden mesajin cikmasina kadar gecen sure (ms), gercek bilesenlerle benzetilir.

    Dogru duruSta (hedef 100, tolerans 15) 4 sn tutulur, sonra aci bir anda adim_derece kayar.
    Doner: {"hata_algilama_ms": yumusatilmis aci toleransi astiginda,
            "mesaj_ms": PozOturumu duzeltme durumunda mesaj verdiginde}
    """
    profil = {"video": "bench.mp4", "anahtar_pozlar": [{
        "baslangic_sn": 0, "bitis_sn": 1000,
        "hedefler": [{"eklem": "sag_diz", "aci": 100, "tolerans": 15, "gorunurluk": 1.0}]}]}
    ayar = {} if karar_bekleme_sn is None else {"karar_bekleme_sn": karar_bekleme_sn}
    oturum = PozOturumu(profil, **ayar)
    yumusatici = AciYumusatici()
    dt = 1.0 / fps
    t, bozulma, hata_ani, mesaj_ani = 0.0, 4.0, None, None
    while t < 10.0:
        aci = 100.0 + (adim_derece if t >= bozulma else 0.0)
        canli = yumusatici.ekle({"sag_diz": aci})
        sonuc = karsilastir(canli, profil, 500.0, benzerlik_esigi=0)
        if hata_ani is None and sonuc["durum"] == "hata" and t >= bozulma:
            hata_ani = t
        durum = oturum.adim(t, sonuc)
        if mesaj_ani is None and t >= bozulma and durum["durum"] == DUZELTME and durum["mesaj"]:
            mesaj_ani = t
        t += dt
    return {
        "hata_algilama_ms": None if hata_ani is None else round((hata_ani - bozulma) * 1000),
        "mesaj_ms": None if mesaj_ani is None else round((mesaj_ani - bozulma) * 1000),
    }


def csv_oku(yol):
    with open(yol, newline="", encoding="utf-8") as f:
        return [{k: float(v) for k, v in satir.items()} for satir in csv.DictReader(f)]


CIZIM_SUPHELI_MS = 100   # cizim medyani bundan buyukse olcum guvenilmez sayilir (gizli sayfa)
YOKLAMA_ARALIGI_MS = 250  # istemci/index.html ARALIK_MS: tarayici durumu bu aralikla sorar


def toplam_tahmin(veri_yasi, algoritmik_ms, aralik_ms=YOKLAMA_ARALIGI_MS):
    """Bir olay (kullanici hatasi) -> mesajin gozlukte gorunmesi, ms.

    veri_yasi: istatistik() ciktisi. Tarayici durumu ancak bir sonraki sorguda gorur:
    olay anina gore 0..aralik_ms (ortalama aralik/2) ek bekleme olur. Olcum bunu icermez
    (durum her karede yenilendigi icin sorgulandiginda hep tazedir), bu yuzden eklenir.
      ortalama   = algoritmik + veri yasi ort + aralik/2
      kotu durum = algoritmik + veri yasi %95 + aralik
    """
    return {
        "ortalama": algoritmik_ms + veri_yasi["ort"] + aralik_ms / 2,
        "kotu": algoritmik_ms + veri_yasi["p95"] + aralik_ms,
    }


def rapor_yaz(satirlar, cikti=print, algoritmik_ms=None):
    """Tarayici olcumlerinin ozeti; PT-02 hedefiyle karsilastirir."""
    if not satirlar:
        cikti("Olcum yok.")
        return
    toplam = istatistik(s["toplam_ms"] for s in satirlar)
    cikti(f"VERI YASI (kamera karesi -> ekrana yansima), {toplam['n']} olcum:")
    cikti(f"  ortalama {toplam['ort']:.0f} ms | medyan {toplam['medyan']:.0f} | %95 {toplam['p95']:.0f} | en kotu {toplam['maks']:.0f}")
    for ad, anahtar in (("kocu (iskelet+karsilastirma)", "kocu_ms"), ("sunucuda bekleme", "bekleme_ms"),
                        ("ag (yaklasik tek yon)", "ag_ms"), ("ekrana cizim", "cizim_ms")):
        ist = istatistik(s[anahtar] for s in satirlar)
        cikti(f"    {ad:30s} ort {ist['ort']:6.0f} ms   %95 {ist['p95']:6.0f} ms")
    cizim = istatistik(s["cizim_ms"] for s in satirlar)
    if cizim["medyan"] > CIZIM_SUPHELI_MS:
        cikti(f"  UYARI: cizim suresi medyan {cizim['medyan']:.0f} ms (> {CIZIM_SUPHELI_MS}); sayfa arka planda/gizliyken "
              "tarayici kare cizimini yavaslatir. Bu olcum gecerli degil, sayfa gorunurken tekrarlayin.")
    if algoritmik_ms is None:
        algoritmik_ms = algoritmik_gecikme(30)["mesaj_ms"]
    t = toplam_tahmin(toplam, algoritmik_ms)
    cikti("")
    cikti(f"OLAY -> MESAJ (hata basladi -> gozlukte mesaj), PT-02 hedefi {HEDEF_MS} ms:")
    cikti(f"  = algoritmik {algoritmik_ms} ms (30 kare/sn) + veri yasi + sorgu payi (ort {YOKLAMA_ARALIGI_MS // 2}, kotu {YOKLAMA_ARALIGI_MS})")
    cikti(f"  ortalama ~{t['ortalama']:.0f} ms: " + ("SAGLANIYOR" if t["ortalama"] <= HEDEF_MS else "ASILIYOR"))
    cikti(f"  kotu durum ~{t['kotu']:.0f} ms: " + ("SAGLANIYOR" if t["kotu"] <= HEDEF_MS else "ASILIYOR"))
    cikti("  (ekran/gozluk goruntu gecikmesi yazilimla olculemez; bu degerler tarayicidaki DOM guncellemesine kadardir)")


def main():
    ayrac = argparse.ArgumentParser(description="Gecikme olcumu")
    ayrac.add_argument("--rapor", nargs="?", const=VARSAYILAN_CSV, help="istemci CSV'sinin ozetini yazdir")
    s = ayrac.parse_args()
    if s.rapor:
        if not os.path.isfile(s.rapor):
            print("CSV bulunamadi:", s.rapor, "(tarayicida ?olc=1 ile olcum alin)")
            sys.exit(1)
        rapor_yaz(csv_oku(s.rapor))
        return
    print("ALGORITMIK GECIKME (hata basladi -> mesaj cikti), gercek bilesenlerle benzetim:")
    for fps in (15, 30):
        g = algoritmik_gecikme(fps)
        print(f"  {fps} kare/sn: hata algilama {g['hata_algilama_ms']} ms, mesaj {g['mesaj_ms']} ms")
    print(f"  (PT-02 hedefi toplam {HEDEF_MS} ms; buna veri yasi da eklenir: python gecikme.py --rapor)")


if __name__ == "__main__":
    main()
