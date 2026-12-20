"""Turkce geri bildirim mesajlari (T5).

T3'un hata kaydini ({"eklem", "yon", "fark", ...}) kisa bir Turkce cumleye cevirir
("Sağ dizini biraz daha bük"). Mesaj gozlukte tek kisa cumle olarak gorunur ve
tarayicida sesli okunur; bu yuzden kisa tutulur (AG-02: 2 sn'de okunabilmeli).

"yon" aci icin ne yapilmasi gerektigini soyler:
  "azalt" = aciyi kucult (eklemi daha cok buk / kapat)
  "artir" = aciyi buyut  (eklemi ac / duzelt)

PozOturumu'na su sekilde baglanir:
    PozOturumu(profil, hata_mesaji=hata_mesaji_uret, bitis_mesaji=bitis_mesaji_uret)
"""

# Fark bundan buyukse "biraz daha" yerine "daha fazla" denir (derece).
BUYUK_FARK = 30

# Eklem turu -> {yon: (nesne ya da cikma hali, fiil)}.
# Hareketin anlami eklemin acisina gore secildi:
#   diz/dirsek: aci kucukse eklem bukuk       -> "bük" / "düzelt"
#   omuz      : kol ile govde arasindaki aci   -> "indir" / "kaldır"
#   uyluk     : uylugun kalkisi (0 asagi, 90 yatay)   -> "dizini indir" / "dizini kaldır"
#   kalca     : govde ile uyluk arasindaki aci -> kucukse one egilmis, "kalçandan eğil" / "aç"
_EKLEM = {
    "diz":    {"azalt": ("dizini", "bük"),        "artir": ("dizini", "düzelt")},
    "dirsek": {"azalt": ("dirseğini", "bük"),     "artir": ("dirseğini", "düzelt")},
    "omuz":   {"azalt": ("kolunu", "indir"),      "artir": ("kolunu", "kaldır")},
    "uyluk":  {"azalt": ("dizini", "indir"),      "artir": ("dizini", "kaldır")},
    "kalca":  {"azalt": ("kalçandan", "eğil"),    "artir": ("kalçanı", "aç")},
}
_TARAF = {"sol": "Sol", "sag": "Sağ"}

# Bas egimi (IG-15, yalniz Unity uygulamasi bildirir): + yukari, - asagi.
_BAS = {"azalt": "indir", "artir": "kaldır"}

# Govde dikligi: dikeyden sapma acisi (0 = dik); taraf yok.
_GOVDE = {"azalt": ("Gövdeni", "dikleştir"), "artir": ("Gövdeni", "eğ")}


def _zarf(fark):
    return "daha fazla" if abs(fark) >= BUYUK_FARK else "biraz daha"


def hata_mesaji_uret(hata):
    """T3 hata kaydini ("eklem", "yon", "fark") kisa Turkce cumleye cevirir."""
    eklem, yon, fark = hata["eklem"], hata["yon"], hata.get("fark", 0)

    if eklem == "govde_dikligi":
        nesne, fiil = _GOVDE[yon]
        return f"{nesne} {_zarf(fark)} {fiil}"

    if eklem == "bas":
        return f"Başını {_zarf(fark)} {_BAS[yon]}"

    taraf_kodu, _, tur = eklem.partition("_")
    if taraf_kodu in _TARAF and tur in _EKLEM:
        nesne, fiil = _EKLEM[tur][yon]
        return f"{_TARAF[taraf_kodu]} {nesne} {_zarf(fark)} {fiil}"

    # Tarafsiz ("yakin_diz") eklem: taraf soylenmez
    tur = eklem.split("_", 1)[-1]
    if tur in _EKLEM:
        nesne, fiil = _EKLEM[tur][yon]
        return f"{nesne.capitalize()} {_zarf(fark)} {fiil}"

    # Bilinmeyen eklem: yine de anlasilir bir cumle
    return f"{eklem.replace('_', ' ').capitalize()} açısını " + ("küçült" if yon == "azalt" else "büyüt")


def bitis_mesaji_uret(kayit):
    """Poz bitince olumlu mesaj ve puan (IG-09). kayit: PozOturumu kaydi."""
    puan = kayit["puan"]
    if kayit["sonuc"] == "atlandi":
        return "Poz atlandı"
    if kayit["sonuc"] == "tamamlandi":
        if puan >= 90:
            return f"Harika! Puan: {puan}"
        if puan >= 70:
            return f"Güzel! Puan: {puan}"
        return f"İyi deneme! Puan: {puan}"
    return f"Poz bitti. Puan: {puan}"


# --- Pekistirme ve ilerleme (E3 / SCRUM-34) ---
OVGULER = ("Güzel, böyle kal", "Aynen böyle", "Çok iyi, devam et")   # duzeltmeden sonra sirayla


def ilerleme_mesaji_uret(puan, onceki_puan):
    """Puan bir onceki tamamlanan pozdan yuksekse kisa takdir; degilse None. 90 ve ustu zaten "Harika!"."""
    if onceki_puan is None or puan <= onceki_puan or puan >= 90:
        return None
    return f"Öncekinden iyi! Puan: {puan}"


def ders_ozeti(kayitlar, poz_sayisi=None):
    """Ders sonu ozeti (gozlukte gosterilir): {"tamamlanan", "toplam", "ortalama"}.
    Ayni poz birden cok kez tamamlandiysa bir sayilir. Atlanan pozlar ortalamaya girmez (yoksa None)."""
    puanlar = [k["puan"] for k in kayitlar if k["sonuc"] != "atlandi"]
    return {"tamamlanan": len({k.get("poz") for k in kayitlar if k["sonuc"] == "tamamlandi"}),
            "tamamlama": sum(k["sonuc"] == "tamamlandi" for k in kayitlar),   # her tamamlanista artar
            "toplam": poz_sayisi,
            "ortalama": round(sum(puanlar) / len(puanlar)) if puanlar else None}


def kapanis_mesaji_uret(kayitlar, poz_sayisi=None):
    """Video bitince oturumu kapatan tek cumle. Atlanan pozlar ortalamaya girmez."""
    oz = ders_ozeti(kayitlar, poz_sayisi)
    if oz["ortalama"] is None:
        return "Bitti, teşekkürler!"
    kac = (f" {poz_sayisi} pozdan {oz['tamamlanan']} tanesini tamamladın."
           if poz_sayisi and oz["tamamlanan"] else "")
    return f"Tebrikler, bitti!{kac} Ortalama puan: {oz['ortalama']}"
