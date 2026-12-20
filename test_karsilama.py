"""Karsilama ve kendiliginden baslatma (E6)."""
import unittest

from kadraj import GERI_CEKIL
from karsilama import HAZIR, HAZIR_SN, KISI_YOK, KarsilamaRehberi, yerlesim_mesaji


def beden(dy=0.0, gizli=()):
    """Kadrajin ortasinda ayakta duran kisi (33 nokta, normalize) ve gorunurlukler."""
    yer = {11: (.56, .25), 12: (.44, .25), 13: (.60, .40), 14: (.40, .40), 15: (.60, .52), 16: (.40, .52),
           23: (.54, .52), 24: (.46, .52), 25: (.54, .70), 26: (.46, .70), 27: (.54, .88), 28: (.46, .88)}
    noktalar = [yer.get(i, (.5, .15)) for i in range(33)]
    return [(x, y + dy) for x, y in noktalar], [0.1 if i in gizli else 0.99 for i in range(33)]


SOL_TARAF = (11, 13, 15, 23, 25, 27)


class YerlesimTesti(unittest.TestCase):
    def test_kisi_yok(self):
        self.assertEqual(yerlesim_mesaji(None, None), KISI_YOK)

    def test_tam_beden_hazir(self):
        self.assertIsNone(yerlesim_mesaji(*beden()))

    def test_yan_durus_tek_tarafla_hazir(self):
        self.assertIsNone(yerlesim_mesaji(*beden(gizli=SOL_TARAF)))

    def test_ayaklar_kadraj_disinda(self):
        self.assertEqual(yerlesim_mesaji(*beden(dy=0.15)), GERI_CEKIL)


class KarsilamaRehberiTesti(unittest.TestCase):
    def setUp(self):
        self.r = KarsilamaRehberi()
        self.z = 0.0

    def ilerle(self, sn, kisi=True, otomatik=True):
        """sn boyunca 10 Hz; (son mesaj, kac kez baslatildi)."""
        sayi = 0
        for _ in range(round(sn * 10)):
            self.z += 0.1
            mesaj, basla = self.r.guncelle(self.z, *(beden() if kisi else (None, None)), otomatik)
            sayi += basla
        return mesaj, sayi

    def test_beden_yeterince_kalinca_baslar(self):
        self.ilerle(2, kisi=False)
        self.assertEqual(self.ilerle(HAZIR_SN - 0.5), (HAZIR, 0))
        self.assertEqual(self.ilerle(1)[1], 1)

    def test_onunden_gecen_kisi_baslatmaz(self):
        for _ in range(4):
            self.assertEqual(self.ilerle(2)[1], 0)
            self.assertEqual(self.ilerle(1, kisi=False), (KISI_YOK, 0))

    def test_kisa_titreme_sureyi_sifirlamaz(self):
        self.ilerle(HAZIR_SN - 1)
        self.ilerle(0.3, kisi=False)
        self.assertEqual(self.ilerle(1)[1], 1)

    def test_otomatik_kapaliyken_baslamaz(self):
        self.assertEqual(self.ilerle(10, otomatik=False), (HAZIR, 0))

    def test_yeni_kisi_icin_once_kadraj_bosalmali(self):
        self.r.sifirla(once_ayrilsin=True)
        self.assertEqual(self.ilerle(10)[1], 0)
        self.ilerle(1.5, kisi=False)
        self.assertEqual(self.ilerle(HAZIR_SN + 0.5)[1], 1)


if __name__ == "__main__":
    unittest.main()
