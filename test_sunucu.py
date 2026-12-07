import unittest

import sunucu
from kocu import OynatmaTahmini


def sifirla():
    sunucu._oynatma.update({"t": None, "alinma_zamani": None, "oynuyor": None, "istemci": None})


class OynuyorBayragiTesti(unittest.TestCase):
    def setUp(self):
        sifirla()
        self.istemci = sunucu.app.test_client()

    def test_henuz_bildirilmedi(self):
        self.assertEqual(sunucu.oynatma_durumu(), (None, None, None))

    def test_oynuyor_1(self):
        self.istemci.get("/durum?t=12.5&oynuyor=1")
        t, yas, oynuyor = sunucu.oynatma_durumu()
        self.assertEqual((t, oynuyor), (12.5, True))
        self.assertLess(yas, 1.0)

    def test_oynuyor_0(self):
        self.istemci.get("/durum?t=12.5&oynuyor=0")
        self.assertIs(sunucu.oynatma_durumu()[2], False)

    def test_bayrak_yoksa_none_eski_istemci_uyumlu(self):
        self.istemci.get("/durum?t=3.0")
        t, _, oynuyor = sunucu.oynatma_durumu()
        self.assertEqual(t, 3.0)
        self.assertIsNone(oynuyor)

    def test_gecersiz_bayrak_yok_sayilir(self):
        self.istemci.get("/durum?t=3.0&oynuyor=belki")
        self.assertIsNone(sunucu.oynatma_durumu()[2])

    def test_eski_oynatma_ani_ayni_kalir(self):
        self.istemci.get("/durum?t=7.0&oynuyor=1")
        t, yas = sunucu.oynatma_ani()
        self.assertEqual(t, 7.0)
        self.assertLess(yas, 1.0)

    def test_gecersiz_t_reddedilir_ve_durum_degismez(self):
        self.istemci.get("/durum?t=5&oynuyor=1")
        self.assertEqual(self.istemci.get("/durum?t=abc&oynuyor=0").status_code, 400)
        self.assertEqual(sunucu.oynatma_durumu()[0], 5.0)
        self.assertIs(sunucu.oynatma_durumu()[2], True)

    def test_yanitta_oynuyor_alani_yok(self):
        # IG: yanit alanlari rapordaki gibi kalmali; bayrak yalniz istek parametresidir
        yanit = self.istemci.get("/durum?t=1&oynuyor=1").get_json()
        self.assertNotIn("oynuyor", yanit)


class BildirilenBayrakTahminiTesti(unittest.TestCase):
    def test_bildirilen_duraklatildi_t_aynen(self):
        o = OynatmaTahmini()
        t, bagli, oynuyor = o.guncelle(100.0, 10.0, 0.4, bildirilen=False)
        self.assertEqual((t, bagli, oynuyor), (10.0, True, False))   # gecen sure eklenmez

    def test_bildirilen_oynuyor_sure_eklenir(self):
        o = OynatmaTahmini()
        t, _, oynuyor = o.guncelle(100.0, 10.0, 0.4, bildirilen=True)
        self.assertTrue(oynuyor)
        self.assertAlmostEqual(t, 10.4)

    def test_bildirilen_tahminden_once_gelir(self):
        # t degismese bile istemci "oynuyor" diyorsa guvenilir (tahmin yanilirdi)
        o = OynatmaTahmini()
        o.guncelle(100.0, 10.0, 0.0)
        _, _, oynuyor = o.guncelle(105.0, 10.0, 0.4, bildirilen=True)
        self.assertTrue(oynuyor)

    def test_baglanti_kopunca_bildirilen_yok_sayilir(self):
        o = OynatmaTahmini()
        _, bagli, oynuyor = o.guncelle(100.0, 10.0, 10.0, bildirilen=True)
        self.assertFalse(bagli)
        self.assertFalse(oynuyor)


class TekKontrolEdenTesti(unittest.TestCase):
    """T12: birden cok sayfa acikken t'yi yalniz bir sayfa belirler (kayit sismesi hatasi)."""

    def setUp(self):
        sifirla()
        self.istemci = sunucu.app.test_client()

    def sor(self, t, oynuyor, kimlik):
        return self.istemci.get(f"/durum?t={t}&oynuyor={oynuyor}&istemci={kimlik}").get_json()

    def test_ilk_sayfa_kontrol_eder(self):
        self.assertTrue(self.sor(10, 1, "gozluk")["kontrol"])
        self.assertEqual(sunucu.oynatma_durumu()[0], 10.0)

    def test_iki_duraklatilmis_sayfa_t_titremez(self):
        # 7 Aralik canli testindeki durum: gozluk 72. sn'de duraklatildi, bilgisayar sekmesi video sonunda.
        self.sor(72, 0, "gozluk")
        for _ in range(10):
            self.assertFalse(self.sor(77.5, 0, "pc")["kontrol"])
            self.assertTrue(self.sor(72, 0, "gozluk")["kontrol"])
            self.assertEqual(sunucu.oynatma_durumu()[0], 72.0)

    def test_oynatan_sayfa_devralir(self):
        self.sor(77.5, 0, "pc")                       # duraklatilmis eski sekme
        self.assertTrue(self.sor(5, 1, "gozluk")["kontrol"])   # kullanici gozlukte Oynat'a basti
        self.assertFalse(self.sor(77.5, 0, "pc")["kontrol"])
        self.assertEqual(sunucu.oynatma_durumu()[0], 5.0)

    def test_oynayan_kontrol_eden_devredilmez(self):
        self.sor(5, 1, "gozluk")
        self.assertFalse(self.sor(30, 1, "pc")["kontrol"])
        self.assertEqual(sunucu.oynatma_durumu()[0], 5.0)

    def test_kontrol_eden_susarsa_devralinir(self):
        self.sor(5, 1, "gozluk")
        sunucu._oynatma["alinma_zamani"] -= sunucu.KONTROL_ZAMAN_ASIMI_SN + 1   # gozluk sayfasi kapandi
        self.assertTrue(self.sor(30, 0, "pc")["kontrol"])
        self.assertEqual(sunucu.oynatma_durumu()[0], 30.0)

    def test_kimliksiz_eski_istemci_eskisi_gibi(self):
        self.sor(5, 1, "gozluk")
        yanit = self.istemci.get("/durum?t=9&oynuyor=1").get_json()
        self.assertNotIn("kontrol", yanit)            # rapor alanlari degismez
        self.assertEqual(sunucu.oynatma_durumu()[0], 9.0)

    def test_yalniz_durum_sorgusunda_kontrol_alani_yok(self):
        self.assertNotIn("kontrol", self.istemci.get("/durum").get_json())

    def test_uzun_kimlik_kirpilir(self):
        self.sor(5, 1, "x" * 500)
        self.assertEqual(len(sunucu._oynatma["istemci"]), sunucu.ISTEMCI_KIMLIK_MAX)


if __name__ == "__main__":
    unittest.main()
