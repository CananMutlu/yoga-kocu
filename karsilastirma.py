"""Karsilastirma motoru (T3).

Canli aci degerlerini, videonun o anina denk gelen anahtar pozla eklem eklem
karsilastirir. Turkce mesaj uretmez (T5) ve puan/tutus saymaz (T4); yalnizca
yapilandirilmis sonuc dondurur.

Kullanim:
    profil = profil_oku("cikti/video_profil.json")
    sonuc = karsilastir(canli_acilar, profil, t)
    # canli_acilar: acilar.hesapla_acilar / AciYumusatici ciktisi (gorunmeyen = None)
    # t: videonun oynatma ani, saniye (sunucu.oynatma_ani()'nin ilk degeri)

Sonuc ("durum" alani):
    "oynatma_yok" : t henuz bilinmiyor
    "gecis"       : t hicbir anahtar pozun guvenli icinde degil (hata bildirilmez, IG-20)
    "kadraja_gir" : gerekli eklem(ler) gorunmuyor (hata yerine uyari, IG-08)
    "poz_yok"     : kullanici bu pozu yapmiyor gibi (benzerlik dusuk)
    "dogru"       : tum hedefler tolerans icinde
    "hata"        : en az bir hedef tolerans disinda; "hatalar" buyukten kucuge sirali
"""
import json
import math

from anahtar_poz import profil_dogrula
from hatalar import ReferansHatasi

# Oynatma ani Wi-Fi uzerinden gelir ve kullanici videoyu biraz gecikmeyle izler.
# Anahtar poz ancak [t - pay, t + pay] tamamen pozun icindeyse "guvenli" sayilir.
# Deneme olcumleriyle ayarlanacak (rapor: PT-02 gecikme olcumu).
ZAMAN_PAYI_SN = 0.5

# Canli aci vektoru ile hedef vektoru bundan az benziyorsa kullanici pozu yapmiyordur.
# Ornek videodaki 11 pozla simule edilerek secildi: +-20 derece hatali kullanici en az
# 0.989, gercekten farkli poz (ortalama fark > 25 derece) en cok 0.978 cikti; esik ortada.
# UYARI: hata benzetimi rastgeledir ve boslik dardir (+-0.005). Profil degisince
# (model/ayar) bu sayilar kayiyor. Gercek hatali kullanici kayitlariyla (T6/T18)
# yeniden dogrulanmali. 0 verilirse kontrol kapanir.
BENZERLIK_ESIGI = 0.983


def profil_oku(yol):
    """JSON profili okur ve rapor C.5.3 kisitlariyla dogrular."""
    try:
        with open(yol, encoding="utf-8") as f:
            profil = json.load(f)
    except (OSError, json.JSONDecodeError) as hata:
        raise ReferansHatasi(f"Profil okunamadi: {yol} ({hata})")
    profil_dogrula(profil)
    return profil


def anahtar_poz_bul(profil, t, pay_sn=ZAMAN_PAYI_SN):
    """t anina denk gelen anahtar pozun sirasini dondurur, yoksa None (gecis)."""
    if t is None:
        return None
    for sira, poz in enumerate(profil["anahtar_pozlar"]):
        if poz["baslangic_sn"] <= t - pay_sn and t + pay_sn <= poz["bitis_sn"]:
            return sira
    return None


KAMERAYA_DONUK_ORAN = 0.45   # omuz genisligi / govde boyu; onden ~0.6-0.8, yandan ~0.1-0.3


def kameraya_donuk_mu(noktalar, gorunurluk=None, oran=KAMERAYA_DONUK_ORAN):
    """Kullanici kameraya onden mi bakiyor? noktalar piksel (x, y) olmali (en-boy orani dogru).
    Omuzlar arasi yatay uzaklik, omuz ortasi-kalca ortasi uzakligina oranlanir. Govde noktalari
    gorunmuyorsa None (bilinmiyor)."""
    if gorunurluk is not None and min(gorunurluk[i] for i in (11, 12, 23, 24)) < 0.5:
        return None
    omuz_x = abs(noktalar[11][0] - noktalar[12][0])
    omx, omy = (noktalar[11][0] + noktalar[12][0]) / 2, (noktalar[11][1] + noktalar[12][1]) / 2
    kax, kay = (noktalar[23][0] + noktalar[24][0]) / 2, (noktalar[23][1] + noktalar[24][1]) / 2
    govde = math.hypot(omx - kax, omy - kay)
    if govde == 0:
        return None
    return omuz_x / govde >= oran


def _karsi_taraf_olculuyor(ad, poz, canli):
    """"sag_diz" gibi tarafli hedefin karsi tarafi ("sol_diz") da bu pozun hedefiyse ve canlida
    olculebiliyorsa True. Kullanici yan dururken arka taraf one gizlenir; egitmen de yan dursa
    profil iki tarafi birden isteyebilir (orn. bacaklar acikken iki diz de gorunur). Bu durumda
    gorunen taraf yeterli sayilir; iki taraf da gizliyse yine kadraj uyarisi verilir."""
    if not ad.startswith(("sag_", "sol_")):
        return False
    karsi = ("sol_" if ad.startswith("sag_") else "sag_") + ad[4:]
    return canli.get(karsi) is not None and any(h["eklem"] == karsi for h in poz["hedefler"])


def hedefleri_coz(poz, canli):
    """Profil hedeflerini canli olcumlerle eslestirir.

    "yakin_diz" gibi tarafsiz hedefler icin kullanicinin gorunen tarafi secilir:
    yalniz bir taraf gorunuyorsa o. Ikisi de gorunuyorsa:
      - kullanici kameraya ONDEN bakiyorsa (canli["kameraya_donuk"] True) hedefe UZAK olan:
        iki taraf da hedefi tutmali; yoksa tek kol kaldirarak "kollar yukarida" pozu gecilirdi
        (canli test, 12. hafta);
      - yandan bakiyorsa ya da bilinmiyorsa hedefe yakin olan (arka taraf guvenilmez,
        kullaniciyi haksiz yere uyarmamak adina).

    Donus: (cozulen, eksik)
      cozulen: [{"eklem": gercek_ad, "hedef", "tolerans", "olculen"}]
      eksik: olculemeyen (gorunmeyen) hedef adlari. Tarafli hedefin yalniz bir tarafi
             gizliyse (karsi tarafi olculuyorsa) o hedef eksik sayilmaz, atlanir.
    """
    cozulen, eksik = [], []
    for h in poz["hedefler"]:
        ad = h["eklem"]
        if ad.startswith("yakin_"):
            tur = ad[len("yakin_"):]
            adaylar = [
                (f"{yan}_{tur}", canli[f"{yan}_{tur}"])
                for yan in ("sag", "sol")
                if canli.get(f"{yan}_{tur}") is not None
            ]
            if not adaylar:
                eksik.append(ad)
                continue
            sec = max if canli.get("kameraya_donuk") else min
            gercek_ad, olculen = sec(adaylar, key=lambda a: abs(a[1] - h["aci"]))
        else:
            gercek_ad, olculen = ad, canli.get(ad)
            if olculen is None:
                # Yalniz bu taraf gizli: YAN durusta arka taraf dogal olarak gizlenir, gorunen taraf
                # degerlendirilir. Kullanici kameraya ONDEN bakiyorsa gizli eklem kadraj disidir:
                # atlanirsa ne hata ne uyari verilir (canli test, ayakta esneme videosu); kadraj uyarisi verilir.
                if canli.get("kameraya_donuk") is not True and _karsi_taraf_olculuyor(ad, poz, canli):
                    continue
                eksik.append(ad)
                continue
        cozulen.append({
            "eklem": gercek_ad,
            "hedef": h["aci"],
            "tolerans": h["tolerans"],
            "olculen": olculen,
        })
    return cozulen, eksik


def benzerlik(cozulen):
    """Canli ve hedef aci vektorlerinin kosinus benzerligi (0-1 arasi)."""
    if not cozulen:
        return None
    a = [c["olculen"] for c in cozulen]
    b = [c["hedef"] for c in cozulen]
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
    if na == 0 or nb == 0:
        return None
    return sum(x * y for x, y in zip(a, b)) / (na * nb)


def hatalari_bul(cozulen):
    """Tolerans disindaki farklari buyukten kucuge siralar.

    fark = olculen - hedef. "yon": hedefe ulasmak icin acinin ne yapmasi gerektigi
    ("azalt" = daha fazla bukulmeli/kapanmali, "artir" = daha fazla acilmali).
    """
    hatalar = []
    for c in cozulen:
        fark = c["olculen"] - c["hedef"]
        if abs(fark) > c["tolerans"]:
            hatalar.append({
                "eklem": c["eklem"],
                "hedef": round(c["hedef"], 1),
                "olculen": round(c["olculen"], 1),
                "fark": round(fark, 1),
                "yon": "azalt" if fark > 0 else "artir",
            })
    hatalar.sort(key=lambda h: (-abs(h["fark"]), h["eklem"]))
    return hatalar


# Kullanici egitmene bakarak onu AYNA gibi taklit eder: egitmen sag kolunu kaldirinca kullanici
# cogunlukla sol kolunu kaldirir. Bu yuzden poz hem oldugu gibi hem sag/sol degistirilmis haliyle
# karsilastirilir, kullaniciya yakin olan secilir; mesajlar kullanicinin kendi tarafini soyler.
# Tarafin onemli oldugu bir derste False yapilabilir (hocaya soru #18).
AYNA_KABUL = True


def _taraf_cevir(ad):
    if ad.startswith("sag_"):
        return "sol_" + ad[4:]
    if ad.startswith("sol_"):
        return "sag_" + ad[4:]
    return ad


def ayna_poz(poz):
    """Pozun sag/sol degistirilmis hali (ayna taklidi)."""
    return {**poz, "hedefler": [{**h, "eklem": _taraf_cevir(h["eklem"])} for h in poz["hedefler"]]}


def _ortalama_fark(cozulen):
    return sum(abs(c["olculen"] - c["hedef"]) for c in cozulen) / len(cozulen) if cozulen else float("inf")


def _poz_coz(poz, canli, ayna):
    """(cozulen, eksik, aynali_mi): ayna kabul ediliyorsa kullaniciya daha yakin olan taraf secilir.
    Olculemeyen hedefi olmayan secenek once gelir; esitlikte (simetrik poz) oldugu gibi kalir."""
    cozulen, eksik = hedefleri_coz(poz, canli)
    if not ayna:
        return cozulen, eksik, False
    ayna_hali = ayna_poz(poz)
    if ayna_hali["hedefler"] == poz["hedefler"]:
        return cozulen, eksik, False
    a_cozulen, a_eksik = hedefleri_coz(ayna_hali, canli)
    duz = (bool(eksik), _ortalama_fark(cozulen))
    ters = (bool(a_eksik), _ortalama_fark(a_cozulen))
    if ters < duz:
        return a_cozulen, a_eksik, True
    return cozulen, eksik, False


def karsilastir(canli, profil, t, pay_sn=ZAMAN_PAYI_SN, benzerlik_esigi=None, ayna=None):
    """Canli acilari t anina denk gelen anahtar pozla karsilastirir (bkz. modul aciklamasi).
    ayna: None = AYNA_KABUL ayari; sonuc["ayna"] kullanicinin pozu ayna taklidiyle yapip yapmadigi."""
    esik = BENZERLIK_ESIGI if benzerlik_esigi is None else benzerlik_esigi
    ayna = AYNA_KABUL if ayna is None else ayna

    sonuc = {"durum": None, "anahtar_poz": None, "benzerlik": None, "hatalar": [], "eksik": []}
    if t is None:
        sonuc["durum"] = "oynatma_yok"
        return sonuc

    sira = anahtar_poz_bul(profil, t, pay_sn)
    if sira is None:
        sonuc["durum"] = "gecis"
        return sonuc
    sonuc["anahtar_poz"] = sira

    poz = profil["anahtar_pozlar"][sira]
    cozulen, eksik, sonuc["ayna"] = _poz_coz(poz, canli, ayna)
    sonuc["tarafli"] = ayna_poz(poz)["hedefler"] != poz["hedefler"]    # sagi solu farkli poz
    if eksik:
        sonuc["durum"] = "kadraja_gir"
        sonuc["eksik"] = eksik
        return sonuc

    sonuc["benzerlik"] = benzerlik(cozulen)
    if esik is not None and sonuc["benzerlik"] is not None and sonuc["benzerlik"] < esik:
        sonuc["durum"] = "poz_yok"
        return sonuc

    sonuc["hatalar"] = hatalari_bul(cozulen)
    sonuc["durum"] = "hata" if sonuc["hatalar"] else "dogru"
    return sonuc
