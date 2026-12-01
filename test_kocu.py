import types
import unittest

from kocu import (
    BAGLANTI_ZAMAN_ASIMI_SN,
    OynatmaTahmini,
    kisi_yok_sonucu,
    noktalar_listesi,
)

PROFIL = {"video": "v.mp4", "anahtar_pozlar": [
    {"baslangic_sn": 10, "bitis_sn": 40, "hedefler": []},
    {"baslangic_sn": 50, "bitis_sn": 80, "hedefler": []},
]}


class OynatmaTahminiTesti(unittest.TestCase):
    def test_henuz_t_yok(self):
        self.assertEqual(OynatmaTahmini().guncelle(100.0, None, None), (None, False, False))

    def test_oynuyorsa_gecen_sure_eklenir(self):
        o = OynatmaTahmini()
        o.guncelle(100.0, 10.0, 0.0)
        t, bagli, oynuyor = o.guncelle(100.4, 10.5, 0.1)   # t ilerledi
        self.assertTrue(bagli and oynuyor)
        self.assertAlmostEqual(t, 10.6)

    def test_duraklatilinca_t_aynen_kalir(self):
        o = OynatmaTahmini()
        o.guncelle(100.0, 10.0, 0.0)
        o.guncelle(100.5, 10.5, 0.0)                       # oynuyor
        # t degismiyor (duraklatildi); 2 sn sonra
        t, bagli, oynuyor = o.guncelle(103.0, 10.5, 2.5)
        self.assertTrue(bagli)
        self.assertFalse(oynuyor)
        self.assertEqual(t, 10.5)    # gecen sure EKLENMEZ (video ilerlemiyor)

    def test_eklenen_sure_siniri(self):
        o = OynatmaTahmini()
        o.guncelle(100.0, 10.0, 0.0)
        t, _, oynuyor = o.guncelle(100.2, 20.0, 1.4)       # t degisti, rapor 1.4 sn once alindi
        self.assertTrue(oynuyor)
        self.assertAlmostEqual(t, 21.0)                    # en fazla 1 sn eklenir (1.4 degil)

    def test_eski_raporda_degisim_oynuyor_kaniti_degil(self):
        o = OynatmaTahmini()
        o.guncelle(100.0, 10.0, 0.0)
        _, bagli, oynuyor = o.guncelle(100.2, 20.0, 2.0)   # degisim 2 sn once oldu
        self.assertTrue(bagli)
        self.assertFalse(oynuyor)

    def test_baglanti_kopunca(self):
        o = OynatmaTahmini()
        o.guncelle(100.0, 10.0, 0.0)
        t, bagli, oynuyor = o.guncelle(110.0, 10.0, BAGLANTI_ZAMAN_ASIMI_SN + 1)
        self.assertFalse(bagli)
        self.assertFalse(oynuyor)

    def test_sarma_oynuyor_sayilir(self):
        o = OynatmaTahmini()
        o.guncelle(100.0, 10.0, 0.0)
        o.guncelle(103.0, 10.0, 2.9)                       # duraklatilmisti
        _, _, oynuyor = o.guncelle(103.5, 55.0, 0.0)       # kullanici ileri sardi
        self.assertTrue(oynuyor)


class KisiYokTesti(unittest.TestCase):
    def test_pozun_icinde_kadraja_gir(self):
        s = kisi_yok_sonucu(PROFIL, 20.0)
        self.assertEqual((s["durum"], s["anahtar_poz"]), ("kadraja_gir", 0))

    def test_gecis(self):
        self.assertEqual(kisi_yok_sonucu(PROFIL, 45.0)["durum"], "gecis")

    def test_t_yok(self):
        self.assertEqual(kisi_yok_sonucu(PROFIL, None)["durum"], "oynatma_yok")

    def test_hatalar_bos(self):
        s = kisi_yok_sonucu(PROFIL, 20.0)
        self.assertEqual((s["hatalar"], s["eksik"]), ([], []))


class NoktalarTesti(unittest.TestCase):
    def test_bicim_rapordaki_gibi(self):
        n = types.SimpleNamespace(x=0.123456, y=0.5, z=-0.2, visibility=0.9876)
        liste = noktalar_listesi([n] * 33)
        self.assertEqual(len(liste), 33)
        self.assertEqual(liste[0], [0.1235, 0.5, -0.2, 0.988])   # [x, y, z, gorunurluk]


if __name__ == "__main__":
    unittest.main()
