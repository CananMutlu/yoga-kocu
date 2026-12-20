"""Dayaniklilik testi araci ve sunucunun esitleme olcumu (T19)."""
import unittest
from unittest import mock

import sunucu
from dayaniklilik import Izleyici, Sayac, ozet


def panel(gozluk=None, saglik=None, **esitleme):
    return {"gozluk": {"bagli": True, "oynuyor": True, "bitti": False, "karsilama": False, "kalan": None, **(gozluk or {})},
            "saglik": {"zaman": 0, "pil": 90, "isi": 30, "sarj": 0, "termal": 0, "kare": 100, "dusen": 0, "takilma": 0,
                       "takilma_sn": 0, "rtt_maks": 20, **(saglik or {})},
            "esitleme": {"n": 0, "toplam": 0, "maks": 0, "yakin_maks": 0, "asan": 0, "kopma": 0, "kopma_maks_sn": 0, **esitleme}, "fps": 30}


class EsitlemeTesti(unittest.TestCase):
    def setUp(self):
        sunucu.video_degistir(sunucu.VIDEO_YOLU, [])
        sunucu._esitleme.update(sunucu._BOS_ESITLEME)
        sunucu._saglik.clear()
        self.c, self.z = sunucu.app.test_client(), 100.0
        self.addCleanup(sunucu.video_degistir, sunucu.VIDEO_YOLU, [])

    def bildir(self, t, sonra=0.25, oynuyor=1, sarma=0, istemci="a"):
        self.z += sonra
        with mock.patch.object(sunucu.time, "monotonic", return_value=self.z):
            self.c.get(f"/durum?t={t}&oynuyor={oynuyor}&istemci={istemci}&sarma={sarma}")
        return sunucu._esitleme

    def test_duzgun_oynatma_farksiz(self):
        for i in range(5):
            e = self.bildir(10 + i * 0.25)
        self.assertEqual(e["n"], 4)
        self.assertAlmostEqual(e["maks"], 0)

    def test_takilma_fark_olur(self):
        self.bildir(10)
        self.assertAlmostEqual(self.bildir(10, sonra=0.8)["maks"], 0.8)

    def test_duraklama_ve_sarma_fark_degil(self):
        self.bildir(10, oynuyor=0)
        self.bildir(10, oynuyor=0, sonra=1)
        e = self.bildir(0, oynuyor=1, sarma=1)
        self.assertEqual((e["n"], e["maks"]), (1, 0))

    def test_kopma(self):
        self.bildir(10)
        e = self.bildir(12, sonra=6)
        self.assertEqual((e["kopma"], e["n"]), (1, 0))

    def test_saglik_yalniz_kontrol_edenden(self):
        self.bildir(1)
        self.assertFalse(self.c.post("/saglik", json={"istemci": "b", "pil": 5}).get_json()["tamam"])
        self.assertTrue(self.c.post("/saglik", json={"istemci": "a", "pil": 80, "isi": "x"}).get_json()["tamam"])
        s = self.c.get("/panel/durum").get_json()["saglik"]
        self.assertEqual((s["pil"], s["isi"]), (80, None))
        self.assertEqual(self.c.post("/saglik", json=[1]).status_code, 400)


class IzleyiciTesti(unittest.TestCase):
    def test_sayac_sifirlanmayi_asar(self):
        s = Sayac()
        for d in (100, 150, None, 20, 30):
            s.ekle(d)
        self.assertEqual(s.toplam, 80)

    def test_video_bitince_basa_sarar(self):
        z = Izleyici()
        d = panel({"oynuyor": False, "bitti": True})
        self.assertEqual(z.isle(d, 0, 0), [])
        self.assertEqual([k["komut"] for k in z.isle(d, 2, 0)], ["git", "oynat"])
        self.assertEqual((z.tur, z.mudahale), (1, 0))

    def test_poz_beklemesine_karisilmaz_kendiliginden_durana_mudahale(self):
        z = Izleyici()
        for sn in range(40):
            self.assertEqual(z.isle(panel({"oynuyor": False, "kalan": 5}), sn, 0), [])
        komutlar = [k for sn in range(40, 57) for k in z.isle(panel({"oynuyor": False}), sn, 0)]
        self.assertEqual((komutlar, z.mudahale), ([{"komut": "oynat"}], 1))

    def kos(self, *paneller, sn=2700):
        z = Izleyici()
        for i, p in enumerate(paneller):
            z.isle(p, i, 0)
            z.satir_ekle(i * 60)
        return ozet(z, sn, 45)

    def test_basarili_ozet(self):
        m = self.kos(panel(maks=3.0), panel(saglik={"pil": 80}, n=100, toplam=2, maks=3.0))
        self.assertEqual(m.count("**sağlandı**"), 2)      # testten onceki 3 sn'lik fark sayilmaz
        self.assertIn("%90 → %80", m)

    def test_kesinti_ve_buyuk_fark(self):
        m = self.kos(panel(), None, panel(n=5, toplam=2, yakin_maks=1.4, asan=1))
        self.assertEqual(m.count("**sağlanmadı**"), 2)

    def test_erken_biten_saglanmis_sayilmaz(self):
        self.assertIn("kesintisiz oturum | **sağlanmadı**", self.kos(panel(), panel(n=1), sn=600))

    def test_olculemeyen_saglandi_denmez(self):
        m = self.kos(panel(saglik={"pil": None}), panel(saglik={"pil": None}))
        self.assertIn("1 sn | ölçülemedi", m)
        self.assertIn("Pil okunamadı", m)

    def test_sarjda_uyari(self):
        self.assertIn("geçersiz", self.kos(panel(saglik={"sarj": 1}), panel(saglik={"sarj": 1})))


if __name__ == "__main__":
    unittest.main()
