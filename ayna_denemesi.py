"""XREAL Eye ile ayna uzerinden iskelet denemesi (T17 / SCRUM-27, rapor IP7; istege bagli).

Kisi boy aynasinin karsisinda gozlukle pozu tutar, XREAL Eye aynadaki yansimayi kaydeder. Istenirse dis
kamera (dizustu, telefon) ayni anda ayni tutusu ceker. Dosyalar ayna_kayitlari/ klasorune su adlarla konur:
    dag_ayna.mp4   dag_dis.mp4      (dis kamera kaydi istege bagli)

  python ayna_denemesi.py

Her kayitta kisi pozu SABIT tutmali (5-10 sn): iki kamera ayni anda baslamadigi icin kareler degil, tutusun
ortanca acilari karsilastirilir. Cikti: cikti/ayna_denemesi.md

GIZLILIK: kayitlarda yuz gorunur; ayna_kayitlari/ git'e girmez.
"""
import argparse
import glob
import os
import statistics
import sys

from acilar import ACI_TANIMLARI
from anahtar_poz import VARSAYILAN_TOLERANS
from hatalar import ReferansHatasi
from olcum_f1 import kayit_acilari, model_yolu

KLASOR = "ayna_kayitlari"
CIKTI = os.path.join("cikti", "ayna_denemesi.md")
ACILAR = list(ACI_TANIMLARI) + ["govde_dikligi"]
KIRPMA = 0.2            # bastan ve sondan atilan pay: kaydi baslatma/bitirme hareketi
YETERLI_ORAN = 0.5      # eklem bu orandan az karede gorunuyorsa acisi karsilastirilmaz


def ozetle(kareler):
    """Bir kaydin ozeti: kisi bulunan kare orani, her acinin gorunme orani, ortancasi ve oynakligi."""
    n = len(kareler)
    orta = kareler[int(n * KIRPMA): n - int(n * KIRPMA)]
    ham = [k["ham"] for k in orta if k["ham"] is not None]
    sonuc = {"kare": len(orta), "kisi": len(ham) / len(orta) if orta else 0.0, "acilar": {}}
    for ad in ACILAR:
        d = [h[ad] for h in ham if h[ad] is not None]
        ortanca = statistics.median(d) if d else None
        sonuc["acilar"][ad] = {"gorunme": len(d) / len(orta) if orta else 0.0, "ortanca": ortanca,
                               "oynaklik": statistics.median(abs(x - ortanca) for x in d) if d else None}
    sonuc["tam"] = (sum(all(h[ad] is not None for ad in ACILAR) for h in ham) / len(orta)) if orta else 0.0
    return sonuc


def farklar(ayna, dis):
    """{aci: |ayna - dis|}: yalniz iki kayitta da yeterince gorunen acilar."""
    return {ad: abs(a["ortanca"] - dis["acilar"][ad]["ortanca"]) for ad, a in ayna["acilar"].items()
            if min(a["gorunme"], dis["acilar"][ad]["gorunme"]) >= YETERLI_ORAN}


def _y(x, b=0):
    return "–" if x is None else f"{x:.{b}f}".replace(".", ",")


def _oynaklik(o):
    d = [a["oynaklik"] for a in o["acilar"].values() if a["oynaklik"] is not None]
    return statistics.mean(d) if d else None


def metin(sonuclar):
    """sonuclar: {poz: {"ayna": ozet, "dis": ozet | None}} -> Markdown"""
    m = ["# Ayna denemesi (T17 / SCRUM-27)", "",
         "XREAL Eye'ın aynadan çektiği görüntüde iskelet bulunabiliyor mu? İsteğe bağlı deneydir, başarı ölçütü değildir.", "",
         "| Poz | Kamera | Kişi bulunan kare | Tüm eklemler görünen kare | Açı oynaklığı |", "|---|---|---|---|---|"]
    for poz, s in sonuclar.items():
        for ad, o in (("XREAL Eye (ayna)", s["ayna"]), ("Dış kamera", s["dis"])):
            if o:
                m += [f"| {poz} | {ad} | %{100 * o['kisi']:.0f} | %{100 * o['tam']:.0f} | {_y(_oynaklik(o), 1)}° |"]
    karsilastirilan = {p: farklar(s["ayna"], s["dis"]) for p, s in sonuclar.items() if s["dis"]}
    if karsilastirilan:
        m += ["", "## Dış kamerayla açı farkı", "", "| Poz | " + " | ".join(a.replace("_", " ") for a in ACILAR) + " |",
              "|" + "---|" * (len(ACILAR) + 1)]
        for poz, f in karsilastirilan.items():
            m += [f"| {poz} | " + " | ".join(_y(f.get(a)) + ("°" if a in f else "") for a in ACILAR) + " |"]
        hepsi = [x for f in karsilastirilan.values() for x in f.values()]
        mumkun = len(ACILAR) * len(karsilastirilan)
        m += [""]
        if hepsi:
            icinde = sum(x <= VARSAYILAN_TOLERANS for x in hepsi)
            m += [f"Karşılaştırılabilen {len(hepsi)}/{mumkun} açının {icinde} tanesi koçun ±{VARSAYILAN_TOLERANS}° toleransı içinde; "
                  f"ortalama fark {_y(statistics.mean(hepsi), 1)}°, en büyük {_y(max(hepsi), 1)}°."]
        else:
            m += ["İki kayıtta birden görünen eklem yok; açı karşılaştırılamadı."]
        m += ["", "– : eklem kayıtların birinde karelerin yarısından azında göründü. Dış kamera da kesin doğru değildir; "
              "iki kameranın bakış açısı farklıysa farkın bir kısmı bundan gelir."]
    else:
        m += ["", "Dış kamera kaydı yok: açıların doğruluğu ölçülmedi, yalnız iskeletin bulunup bulunmadığı görüldü."]
    m += ["", "Açı oynaklığı: sabit duruşta açının kendi ortancasından tipik sapması; küçük olması ölçümün kararlı olduğunu gösterir. "
          "Ayna kaydında baş hareketi de oynaklığı artırır.", ""]
    return "\n".join(m)


def main():
    ayrac = argparse.ArgumentParser(description="XREAL Eye ayna denemesi")
    ayrac.add_argument("--klasor", default=KLASOR)
    s = ayrac.parse_args()
    aynalar = sorted(glob.glob(os.path.join(s.klasor, "*_ayna.mp4")))
    if not aynalar:
        sys.exit(f"{s.klasor}/ icinde <poz>_ayna.mp4 yok (orn. dag_ayna.mp4).")
    sonuclar = {}
    try:
        for yol in aynalar:
            poz = os.path.basename(yol)[:-len("_ayna.mp4")]
            print("  isleniyor:", poz, flush=True)
            dis = os.path.join(s.klasor, f"{poz}_dis.mp4")
            sonuclar[poz] = {"ayna": ozetle(kayit_acilari(yol, model_yolu("lite"), ayna=True)[0]),
                             "dis": ozetle(kayit_acilari(dis, model_yolu("lite"))[0]) if os.path.isfile(dis) else None}
    except ReferansHatasi as hata:
        sys.exit(f"HATA: {hata}")
    cikti = metin(sonuclar)
    os.makedirs(os.path.dirname(CIKTI), exist_ok=True)
    with open(CIKTI, "w", encoding="utf-8") as f:
        f.write(cikti)
    print("\n" + cikti + f"\nKaydedildi: {CIKTI}")


if __name__ == "__main__":
    main()
