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
#   kalca     : govde ile uyluk arasindaki aci -> kucukse one egilmis, "kalçandan eğil" / "aç"
_EKLEM = {
    "diz":    {"azalt": ("dizini", "bük"),        "artir": ("dizini", "düzelt")},
    "dirsek": {"azalt": ("dirseğini", "bük"),     "artir": ("dirseğini", "düzelt")},
    "omuz":   {"azalt": ("kolunu", "indir"),      "artir": ("kolunu", "kaldır")},
    "kalca":  {"azalt": ("kalçandan", "eğil"),    "artir": ("kalçanı", "aç")},
}
_TARAF = {"sol": "Sol", "sag": "Sağ"}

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
