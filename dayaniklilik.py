"""45 dakikalik dayaniklilik testi (T19 / SCRUM-29, rapor PT-05 ve PT-08).

Koc calisirken AYNI bilgisayarda ikinci bir pencerede:
  python dayaniklilik.py                # 45 dakika
  python dayaniklilik.py --dakika 3     # kisa deneme

Video bitince yeniden baslatir; pil, isi, dusen kare, takilma, esitleme farki, baglanti ve koc hizini
kendisi kaydeder. Kisinin kamera karsisinda olmasi gerekmez. Ctrl+C: erken bitir, o ana kadarki sonuc yazilir.
Pil ve isi yalniz Beam Pro UYGULAMASIYLA okunur (tarayici vermez). Test boyunca Beam Pro sarja TAKILI OLMASIN.

Cikti: cikti/dayaniklilik_<tarih>.csv (30 sn'de bir satir) ve ayni adla .md sonuc ozeti
"""
import argparse
import csv
import ctypes
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime

HEDEF_DK = 45
HEDEF_ESITLEME_SN = 1.0
ORNEK_SN = 1.0
SATIR_SN = 30
DURMA_SN = 15          # video bu kadar sure bekleme disinda durursa yeniden oynatilir
SAGLIK_ESKI_SN = 20    # bundan eski cihaz bilgisi kullanilmaz
SUTUNLAR = ["dakika", "pil", "isi", "termal", "sarj", "oynuyor", "fps", "kare", "dusen", "takilma", "takilma_sn",
            "esitleme_ort", "esitleme_maks", "rtt_maks", "kopma", "erisilemedi", "mudahale"]


class Sayac:
    """Gozluk sayfasindaki artan sayaclar sayfa/video yenilenince sifirlanir; artislari toplar."""

    def __init__(self):
        self.toplam, self._son = 0, None

    def ekle(self, deger):
        if deger is None:
            return
        if self._son is not None:
            self.toplam += deger - self._son if deger >= self._son else deger
        self._son = deger


class Izleyici:
    """Panel yanitlarini biriktirir. Ag ve saat disaridan verilir, boylece testte gercek sure beklenmez."""

    def __init__(self):
        self.sayaclar = {ad: Sayac() for ad in ("kare", "dusen", "takilma", "takilma_sn", "n", "toplam", "asan", "kopma")}
        self.satirlar, self.fpsler, self.rttler = [], [], []
        self.esitleme_maks = 0.0
        self.kopma_maks_sn = 0.0
        self._ilk_kopma = None
        self.erisilemedi = self.mudahale = self.baglisiz = self.ornek = self.oynayan = self.tur = 0
        self.saglik, self.son = {}, None
        self._durma = None

    def isle(self, d, sn, duvar_saati):
        """d: /panel/durum yaniti ya da None. Gonderilecek kumandalari dondurur."""
        self.ornek += 1
        self.son = d
        if d is None:
            self.erisilemedi += 1
            return []
        g, e, s = d["gozluk"], d["esitleme"], d["saglik"]
        taze = s and duvar_saati - s["zaman"] <= SAGLIK_ESKI_SN
        self.saglik = s if taze else {}
        if taze:
            for ad in ("kare", "dusen", "takilma", "takilma_sn"):
                self.sayaclar[ad].ekle(s.get(ad))
            if s.get("rtt_maks") is not None:
                self.rttler.append(s["rtt_maks"])
        for ad in ("n", "toplam", "asan", "kopma"):
            self.sayaclar[ad].ekle(e[ad])
        self.esitleme_maks = max(self.esitleme_maks, e["yakin_maks"])
        if self._ilk_kopma is None:                # koc acildigindan beri en uzunu: testten oncekini sayma
            self._ilk_kopma = e["kopma_maks_sn"]
        if e["kopma_maks_sn"] != self._ilk_kopma:
            self.kopma_maks_sn = max(self.kopma_maks_sn, e["kopma_maks_sn"])
        if d.get("fps"):
            self.fpsler.append(d["fps"])
        if not g["bagli"]:
            self.baglisiz += 1
            self._durma = None
            return []
        self.oynayan += bool(g["oynuyor"])
        return self._video_dondur(g, sn)

    def _video_dondur(self, g, sn):
        if g["oynuyor"] or g["kalan"] is not None:     # kalan: poz basina sure sayiliyor, durma beklenen
            self._durma = None
            return []
        if self._durma is None:
            self._durma = sn
        bekleme = sn - self._durma
        if g["bitti"] and bekleme >= 2:
            self.tur += 1
        elif g["karsilama"] and bekleme >= 2:
            pass
        elif bekleme >= DURMA_SN:
            self.mudahale += 1                          # video kendiliginden durmus
            self._durma = None
            return [{"komut": "oynat"}]
        else:
            return []
        self._durma = None
        return [{"komut": "git", "t": 0}, {"komut": "oynat"}]

    def esitleme_ort(self):
        n = self.sayaclar["n"].toplam
        return self.sayaclar["toplam"].toplam / n if n else None

    def satir_ekle(self, sn):
        s = self.saglik
        ort = self.esitleme_ort()
        g = self.son["gozluk"] if self.son else {}
        self.satirlar.append({
            "dakika": round(sn / 60, 1), **{ad: s.get(ad) for ad in ("pil", "isi", "termal", "sarj", "rtt_maks")},
            "oynuyor": int(bool(g.get("oynuyor"))), "fps": self.son["fps"] if self.son else None,
            **{ad: round(self.sayaclar[ad].toplam, 1) for ad in ("kare", "dusen", "takilma", "takilma_sn", "kopma")},
            "esitleme_ort": None if ort is None else round(ort, 3), "esitleme_maks": round(self.esitleme_maks, 3),
            "erisilemedi": self.erisilemedi, "mudahale": self.mudahale})
        return self.satirlar[-1]


def _v(x, basamak=1):
    return "ölçülemedi" if x is None else f"{x:.{basamak}f}".replace(".", ",")


def ozet(z, sn, hedef_dk):
    """Sonuc ozeti (Markdown). Olculemeyen sey "saglandi" sayilmaz."""
    c = {ad: s.toplam for ad, s in z.sayaclar.items()}
    tamam = sn >= hedef_dk * 60 - 1
    kesinti = z.erisilemedi + z.baglisiz + c["kopma"]
    kesintisiz = tamam and not kesinti and not z.mudahale and z.ornek > 0
    esit = None if not c["n"] else z.esitleme_maks <= HEDEF_ESITLEME_SN
    pil = [(s["dakika"], s["pil"]) for s in z.satirlar if s["pil"] is not None]
    isi = [s["isi"] for s in z.satirlar if s["isi"] is not None]
    termal = [s["termal"] for s in z.satirlar if s["termal"] is not None]
    sarjda = any(s["sarj"] for s in z.satirlar)
    evet = lambda b: "ölçülemedi" if b is None else "**sağlandı**" if b else "**sağlanmadı**"
    m = ["# Dayanıklılık testi (T19 / SCRUM-29)", "", "| Kabul ölçütü | Sonuç | Ölçülen |", "|---|---|---|",
         f"| {hedef_dk:g} dk kesintisiz oturum | {evet(kesintisiz)} | {_v(sn / 60)} dk, {z.tur} kez başa sarıldı |",
         f"| Eşitleme farkı ≤ {HEDEF_ESITLEME_SN:.0f} sn | {evet(esit)} | en büyük {_v(z.esitleme_maks if c['n'] else None, 2)} sn, "
         f"ortalama {_v(z.esitleme_ort(), 3)} sn ({c['n']:.0f} ölçüm, {c['asan']:.0f} tanesi 1 sn üstü) |", "", "## Pil ve ısınma (PT-05)", ""]
    if len(pil) < 2:
        m += ["Pil okunamadı (sayfa uygulamada değil tarayıcıda açılmış olabilir). Baştaki ve sondaki pil düzeyini elle yazın."]
    else:
        gecen, dusus = pil[-1][0] - pil[0][0], pil[0][1] - pil[-1][1]
        m += [f"- Pil: %{pil[0][1]:.0f} → %{pil[-1][1]:.0f} ({_v(gecen)} dakikada {dusus:.0f} puan)"]
        if sarjda:
            m += ["- **UYARI: cihaz test sırasında şarja takılıydı; pil sonucu geçersiz.**"]
        elif dusus > 0 and gecen:
            m += [f"- Bu hızla %100 pil yaklaşık {100 / dusus * gecen / 60:.1f} saat yeter (kaba tahmin)".replace(".", ",")]
        if isi:
            m += [f"- Pil sıcaklığı: başta {_v(isi[0])} °C, en yüksek {_v(max(isi))} °C"]
        if termal:
            m += [f"- Android ısınma durumu en yüksek: {max(termal):.0f} (0 = normal, 3 ve üstü = cihaz yavaşlar)"]
    kare = c["kare"]
    m += ["", "## Video ve bağlantı (PT-08)", "",
          f"- Takılma: {c['takilma']:.0f} kez, toplam {_v(c['takilma_sn'])} sn",
          f"- Düşen kare: {c['dusen']:.0f} / {kare:.0f}" + (f" (%{_v(100 * c['dusen'] / kare, 2)})" if kare else ""),
          f"- Video zamanın %{100 * z.oynayan / max(1, z.ornek):.0f}'inde oynadı; kalanı çoğunlukla pozlarda tanınan bekleme süresi",
          f"- Bağlantı kopması: {c['kopma']:.0f} kez" + (f", en uzunu {_v(z.kopma_maks_sn)} sn" if c["kopma"] else ""),
          f"- Koça ulaşılamayan an: {z.erisilemedi}, gözlüğün bağlı olmadığı an: {z.baglisiz} (her biri ~1 sn)",
          f"- Kendiliğinden duran videoyu yeniden oynatma: {z.mudahale} kez",
          f"- En uzun ağ gidiş-dönüşü: {_v(max(z.rttler) if z.rttler else None, 0)} ms",
          f"- Koçun hızı: ortalama {_v(sum(z.fpsler) / len(z.fpsler) if z.fpsler else None)}, en düşük {_v(min(z.fpsler) if z.fpsler else None)} kare/sn", "",
          "Eşitleme farkı: koçun sandığı video anı ile gözlüğün bildirdiği an arasındaki fark. Tek yön ağ gecikmesi "
          "(gidiş-dönüşün yarısı) buna dahil değildir.", ""]
    return "\n".join(m)


def panel_al(adres):
    try:
        with urllib.request.urlopen(adres + "/panel/durum", timeout=3) as y:
            return json.load(y)
    except (OSError, ValueError):
        return None


def kumanda(adres, govde):
    istek = urllib.request.Request(adres + "/kumanda", json.dumps(govde).encode(), {"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(istek, timeout=3).close()
    except OSError as hata:
        print("  kumanda gitmedi:", hata, flush=True)


def uyanik_tut(acik):
    """Windows test sirasinda uykuya gecmesin (program kapaninca kendiliginden eski haline doner)."""
    if os.name == "nt":
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x00000003 if acik else 0))


def main():
    ayrac = argparse.ArgumentParser(description="Dayaniklilik testi")
    ayrac.add_argument("--dakika", type=float, default=HEDEF_DK)
    ayrac.add_argument("--port", type=int, default=5000)
    s = ayrac.parse_args()
    adres = f"http://127.0.0.1:{s.port}"

    ilk = panel_al(adres)
    if ilk is None:
        sys.exit("Koc calismiyor. Once baska bir pencerede: python kocu.py")
    if "esitleme" not in ilk:
        sys.exit("Calisan koc eski surum; kapatip yeniden baslatin.")
    if not ilk["gozluk"]["bagli"]:
        sys.exit("Gozluk bagli degil. Beam Pro'da Yoga Kocu uygulamasini acin.")
    if ilk["saglik"].get("pil") is None:
        print("UYARI: pil okunamiyor; pil duzeyini simdi ve sonda elle not edin.")
    elif ilk["saglik"].get("sarj"):
        print("UYARI: Beam Pro sarjda; pil sonucu gecersiz olur. Kablosunu cikarin.")

    ad = os.path.join("cikti", f"dayaniklilik_{datetime.now():%Y%m%d_%H%M%S}")
    os.makedirs("cikti", exist_ok=True)
    z, bas, sonraki_satir, sn = Izleyici(), time.monotonic(), 0.0, 0.0
    uyanik_tut(True)
    print(f"Basladi: {s.dakika:g} dakika. Bu pencereyi ve kocu kapatmayin.", flush=True)
    try:
        with open(ad + ".csv", "w", encoding="utf-8-sig", newline="") as f:
            y = csv.DictWriter(f, fieldnames=SUTUNLAR)
            y.writeheader()
            while True:
                sn = time.monotonic() - bas
                for k in z.isle(panel_al(adres), sn, time.time()):
                    kumanda(adres, k)
                if sn >= sonraki_satir or sn >= s.dakika * 60:
                    sonraki_satir += SATIR_SN
                    r = z.satir_ekle(sn)
                    y.writerow(r)
                    f.flush()           # program kapansa da o ana kadarki olcum kalsin
                    print(f"  {r['dakika']:5.1f} dk  pil {r['pil']}  isi {r['isi']}  takilma {r['takilma']}  "
                          f"esitleme en buyuk {r['esitleme_maks']} sn  kopma {r['kopma']}  koc {r['fps']} kare/sn", flush=True)
                if sn >= s.dakika * 60:
                    break
                time.sleep(ORNEK_SN)
    except KeyboardInterrupt:
        print("Erken bitirildi.")
        z.satir_ekle(sn)
    finally:
        uyanik_tut(False)
    metin = ozet(z, sn, s.dakika)
    with open(ad + ".md", "w", encoding="utf-8") as f:
        f.write(metin)
    print("\n" + metin + f"\nKaydedildi: {ad}.csv ve .md")


if __name__ == "__main__":
    main()
