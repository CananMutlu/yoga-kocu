"""Karsilama: gozlugu takan kisi hicbir yere dokunmadan baslasin (E6 / SCRUM-37).

Gozlukte karsilama ekrani acikken koc poz degerlendirmez; kisiyi kadraja yerlestirir.
Tum beden HAZIR_SN boyunca gorunurse video kendiliginden baslatilir.
"""
from kadraj import KadrajRehberi, kadraj_mesaji_uret, sorunlu_noktalar

HAZIR_SN = 4.0         # beden bu kadar sure kadrajda kalirsa baslar (hazir cumlesi okunabilsin)
KOPMA_PAYI_SN = 0.5    # bu kadar kisa sureli kayip sureyi sifirlamaz (tespit titremesi)
AYRILMA_SN = 1.0       # yeni oturumda once kadrajin bosalmasi gereken sure

KISI_YOK = "Kameranın karşısına geç"
HAZIR = "Hazırsın! Eğitmeni taklit et"


def yerlesim_mesaji(noktalar, gorunurluk):
    """Beden kadraja tam oturduysa None, degilse ne yapilacagi. Yan duran kisinin tek tarafi yeter."""
    if not noktalar:
        return KISI_YOK
    mesajlar = []
    for taraf in ("sag", "sol"):
        hedefler = [f"{taraf}_diz", f"{taraf}_omuz"]     # dirsek, omuz, kalca, diz, ayak bilegi
        sorunlu = sorunlu_noktalar(noktalar, gorunurluk, hedefler)
        if not sorunlu:
            return None
        sayi = sum(len(s) for s in sorunlu.values())
        mesajlar.append((sayi, kadraj_mesaji_uret(noktalar, gorunurluk, hedefler)))
    return min(mesajlar)[1]


class KarsilamaRehberi:
    def __init__(self):
        self.sifirla()

    def sifirla(self, once_ayrilsin=False):
        """once_ayrilsin: yeni kisiye gecilirken onceki kisi hala kameradaysa video onunla baslamasin."""
        self._kadraj = KadrajRehberi()
        self._bekle = once_ayrilsin
        self._hazir_bas = None
        self._son_hazir = None
        self._eksik_bas = None

    def guncelle(self, zaman, noktalar, gorunurluk, otomatik=True):
        """(mesaj, basla) dondurur. basla: videoyu simdi baslat."""
        ham = yerlesim_mesaji(noktalar, gorunurluk)
        mesaj = self._kadraj.guncelle(zaman, ham or HAZIR)
        if ham is not None:
            if self._eksik_bas is None:
                self._eksik_bas = zaman
            if zaman - self._eksik_bas >= AYRILMA_SN:
                self._bekle = False
            if self._son_hazir is not None and zaman - self._son_hazir > KOPMA_PAYI_SN:
                self._hazir_bas = None
            return mesaj, False
        self._eksik_bas = None
        self._son_hazir = zaman
        if self._hazir_bas is None:
            self._hazir_bas = zaman
        if not otomatik or self._bekle or zaman - self._hazir_bas < HAZIR_SN:
            return mesaj, False
        self._hazir_bas = zaman      # komut gozluge ulasmazsa HAZIR_SN sonra yeniden denenir
        return mesaj, True
