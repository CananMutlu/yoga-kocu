"""Kadraj rehberi (E2 / SCRUM-33).

Gerekli eklemler gorunmediginde yalniz "Kadraja gir" demek yerine kullaniciya
ne yapmasi gerektigini soyler: "Bir adım geri çekil", "Biraz sola kay",
"Ayakların görünmüyor" gibi. Karar, karsilastirma'nin "eksik" listesindeki
hedeflerin kullandigi noktalarin goruntudeki yerine bakilarak verilir:

  - nokta sol ya da sag kenarda                             -> "Biraz sola/sağa kay"
    (iki yan kenar birden tasiyorsa kisi kameraya cok yakin -> "Bir adım geri çekil")
  - nokta goruntunun alt ya da ust kenarinin disinda/uzerinde -> "Bir adım geri çekil"
    (yan kenar once soylenir; yan duzelince ayaklar hala tasiyorsa geri cekil denir)
  - nokta kadrajin icinde ama gorunmuyor (ortulu)            -> "Ayakların görünmüyor" vb.
  - kamerada kisi yok                                        -> "Kadraja gir"

YON VARSAYIMI: kullanici kameraya yuzu donuk durur ve kamera goruntusu aynalanmaz
(kocu.py goruntuyu cevirmez). Boylece goruntunun SOLUNDA kesilen kisi, kendi
SOLUNA kayinca kadraja girer. Yandan durulan pozlarda sol/sag karisabilir; canli
testte bakilmali. Goruntu aynali verilirse GORUNTU_AYNALI = True yapin.

Mesajlar gozlukte tek satir ve sesli okunur: en fazla 5 kelime / 32 karakter.
"""
from acilar import ACI_TANIMLARI, GORUNURLUK_ESIGI

# Goruntu kenarina bu kadar yakin (normalize, 0-1) nokta "kenarda" sayilir.
# Tahmin; canli testte ayarlanmali (hocaya_sorulacaklar.md #16).
KENAR_PAYI = 0.03
# Mesaj ancak bu kadar surerse degisir (sol/sag arasinda yanip sonmesin).
KARARLILIK_SN = 0.5
GORUNTU_AYNALI = False

KADRAJA_GIR = "Kadraja gir"
GERI_CEKIL = "Bir adım geri çekil"
SOLA_KAY = "Biraz sola kay"
SAGA_KAY = "Biraz sağa kay"
KAMERAYA_DON = "Yüzünü kameraya dön"

# Ortulu (kadraj icinde ama gorunmeyen) noktalar icin, oncelik sirasiyla.
_PARCA_MESAJI = [
    ({27, 28}, "Ayakların görünmüyor"),
    ({25, 26}, "Dizlerin görünmüyor"),
    ({13, 14, 15, 16}, "Kolların görünmüyor"),
    ({23, 24}, "Kalçan görünmüyor"),
    ({11, 12}, "Omuzların görünmüyor"),
]

_GOVDE_NOKTALARI = (11, 12, 23, 24)


def hedef_noktalari(eksik):
    """Eksik hedef adlarinin ("sag_diz", "yakin_diz", "govde_dikligi") kullandigi nokta numaralari."""
    noktalar = set()
    for ad in eksik:
        if ad == "govde_dikligi":
            noktalar.update(_GOVDE_NOKTALARI)
            continue
        if ad.startswith("yakin_"):
            tur = ad[len("yakin_"):]
            adlar = [f"sag_{tur}", f"sol_{tur}"]
        else:
            adlar = [ad]
        for a in adlar:
            if a in ACI_TANIMLARI:
                noktalar.update(ACI_TANIMLARI[a])
    return noktalar


def _konum(x, y, pay):
    """Noktanin kadraja gore yeri: 'alt', 'ust', 'sol', 'sag' ya da 'ic'."""
    if y >= 1 - pay:
        return "alt"
    if y <= pay:
        return "ust"
    if x <= pay:
        return "sol"
    if x >= 1 - pay:
        return "sag"
    return "ic"


def sorunlu_noktalar(noktalar, gorunurluk, eksik, pay=KENAR_PAYI):
    """Eksik hedeflerin sorunlu noktalarini yerine gore gruplar: {"alt"|"ust"|"sol"|"sag"|"ic": {no}}.
    Yan kenar ust/alt kenardan once denetlenir: yana kayan kisinin ayaklari da alt kenara
    yakin olabilir; once yan duzeltilsin, ayaklar hala tasiyorsa sonra geri cekil denir."""
    yerler = {}
    for i in hedef_noktalari(eksik) if eksik else set():
        x, y = noktalar[i][0], noktalar[i][1]
        if x <= pay:
            yer = "sol"
        elif x >= 1 - pay:
            yer = "sag"
        else:
            yer = _konum(x, y, pay)
        gorunmuyor = gorunurluk is None or gorunurluk[i] < GORUNURLUK_ESIGI
        if yer == "ic" and not gorunmuyor:
            continue  # bu nokta sorunsuz
        yerler.setdefault(yer, set()).add(i)
    return yerler


def _boy_sigmiyor(noktalar, pay):
    """Omuzdan ayak bilegine vucut boyu kadraj yuksekligini asiyor mu? Asiyorsa kisi
    kameraya cok yakindir; yana kaymak ise yaramaz, once geri cekilmeli (canli testte
    yakin dururken kol yan kenara degdikce mesaj geri cekil/saga kay arasinda gidip geliyordu)."""
    if len(noktalar) < 29:
        return False
    ys = [noktalar[i][1] for i in (11, 12, 27, 28)]
    return max(ys) - min(ys) > 1 - 2 * pay


def _yan_donmus(ortulu, eksik):
    """Onden cekilmis pozda (hedefler sol_/sag_ diye ayri) kadraj icinde gorunmeyen noktalarin
    hepsi ayni taraftaysa kullanici buyuk ihtimalle yan donmustur: arka taraf one gizlenir.
    Yandan cekilmis pozlarda hedefler "yakin_" oldugundan bu mesaj cikmaz.
    MediaPipe'ta sol taraf noktalari tek (11, 13, ...), sag taraf cift numaralidir."""
    if not ortulu or not any(ad.startswith(("sol_", "sag_")) for ad in eksik):
        return False
    return len({i % 2 for i in ortulu}) == 1


def kadraj_mesaji_uret(noktalar, gorunurluk, eksik, pay=KENAR_PAYI, aynali=GORUNTU_AYNALI):
    """Yonlu kadraj mesaji.

    noktalar: 33 noktanin normalize (x, y) degerleri (0-1, goruntu disi <0 ya da >1 olabilir)
              ya da None (kamerada kisi yok).
    gorunurluk: 33 deger. eksik: karsilastirma sonucundaki "eksik" listesi.

    Oncelik: iki yan kenar birden ya da boy kadraja sigmiyor -> geri cekil; tek yan kenar -> sola/saga kay;
    alt/ust kenar -> geri cekil; onden pozda yalniz bir taraf ortulu -> "Yüzünü kameraya dön";
    kadraj icinde ortulu -> "... görünmüyor".
    """
    if not noktalar or not eksik:
        return KADRAJA_GIR

    yerler = sorunlu_noktalar(noktalar, gorunurluk, eksik, pay)
    if not yerler:
        return KADRAJA_GIR
    if ("sol" in yerler and "sag" in yerler) or _boy_sigmiyor(noktalar, pay):
        return GERI_CEKIL
    if "sol" in yerler or "sag" in yerler:
        goruntu_solu = "sol" in yerler
        if aynali:
            goruntu_solu = not goruntu_solu
        # Kameraya donuk kullanicinin solu aynalanmamis goruntunun SAGINDA gorunur; goruntunun
        # solundan tasan kisi goruntunun sagina, yani kendi soluna kaymali.
        return SOLA_KAY if goruntu_solu else SAGA_KAY
    if "alt" in yerler or "ust" in yerler:
        return GERI_CEKIL
    ortulu = yerler.get("ic", set())
    if _yan_donmus(ortulu, eksik):
        return KAMERAYA_DON
    for parca, mesaj in _PARCA_MESAJI:
        if ortulu & parca:
            return mesaj
    return KADRAJA_GIR


class KadrajRehberi:
    """Mesajin titremesini onler: yeni mesaj ancak KARARLILIK_SN boyunca surerse gosterilir."""

    def __init__(self, kararlilik_sn=KARARLILIK_SN):
        self.kararlilik_sn = kararlilik_sn
        self.sifirla()

    def sifirla(self):
        self._etkin = None
        self._bekleyen = None
        self._bekleyen_bas = 0.0

    def guncelle(self, zaman, mesaj):
        if self._etkin is None or self.kararlilik_sn <= 0:
            self._etkin, self._bekleyen = mesaj, None
        elif mesaj == self._etkin:
            self._bekleyen = None
        else:
            if mesaj != self._bekleyen:
                self._bekleyen, self._bekleyen_bas = mesaj, zaman
            if zaman - self._bekleyen_bas >= self.kararlilik_sn:
                self._etkin, self._bekleyen = mesaj, None
        return self._etkin
