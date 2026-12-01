import csv
import os
import tempfile
import unittest

import sunucu
from gecikme import (
    CSV_SUTUNLARI,
    HEDEF_MS,
    algoritmik_gecikme,
    csv_oku,
    istatistik,
    rapor_yaz,
    toplam_tahmin,
)


class IstatistikTesti(unittest.TestCase):
    def test_bos(self):
        self.assertEqual(istatistik([])["n"], 0)

    def test_temel(self):
        i = istatistik([100, 200, 300, 400, 500])
        self.assertEqual((i["n"], i["ort"], i["medyan"], i["maks"]), (5, 300, 300, 500))

    def test_p95_kuyrugu_yakalar(self):
        degerler = [100] * 90 + [900] * 10            # %10 kotu
        self.assertEqual(istatistik(degerler)["p95"], 900)   # p95 kotu kuyrugu gosterir
        self.assertLess(istatistik(degerler)["ort"], 200)    # ortalama gizler

    def test_tek_deger(self):
        self.assertEqual(istatistik([42])["p95"], 42)


class AlgoritmikGecikmeTesti(unittest.TestCase):
    def test_yumusatma_gecikmesi_makul(self):
        g = algoritmik_gecikme(30)
        # 10 karelik ortalama: 40 derece adim ~4. karede 15 derece toleransi asar
        self.assertTrue(100 <= g["hata_algilama_ms"] <= 200, g)

    def test_mesaj_titreme_beklemesinden_sonra(self):
        g = algoritmik_gecikme(30)                   # varsayilan KARAR_BEKLEME_SN = 0.25
        self.assertGreater(g["mesaj_ms"], g["hata_algilama_ms"] + 200)
        self.assertLess(g["mesaj_ms"], 600)          # 0.5 sn beklemeyle ~667 idi

    def test_varsayilan_ayarlarla_pt02_tutuyor(self):
        # PT-02: toplam <= 1 sn. Olcumdeki veri yasi (~100 ms p95) + sorgu araligi + algoritmik
        g = algoritmik_gecikme(30)["mesaj_ms"]
        kotu = toplam_tahmin(istatistik([104] * 100), g)["kotu"]
        self.assertLessEqual(kotu, 1000, kotu)

    def test_bekleme_kisalinca_mesaj_erken_cikar(self):
        uzun = algoritmik_gecikme(30, karar_bekleme_sn=0.5)["mesaj_ms"]
        kisa = algoritmik_gecikme(30, karar_bekleme_sn=0.2)["mesaj_ms"]
        self.assertLess(kisa, uzun - 200)

    def test_bekleme_sifirsa_algilama_kadar(self):
        g = algoritmik_gecikme(30, karar_bekleme_sn=0)
        self.assertLessEqual(g["mesaj_ms"] - g["hata_algilama_ms"], 40)

    def test_kucuk_kayma_hata_vermez(self):
        g = algoritmik_gecikme(30, adim_derece=5)      # tolerans (15) icinde
        self.assertIsNone(g["hata_algilama_ms"])
        self.assertIsNone(g["mesaj_ms"])

    def test_dusuk_fps_daha_gec(self):
        self.assertGreater(algoritmik_gecikme(10)["mesaj_ms"], algoritmik_gecikme(30)["mesaj_ms"])


class SunucuOlcumTesti(unittest.TestCase):
    def setUp(self):
        self.istemci = sunucu.app.test_client()
        self.eski = sunucu.OLCUM_CSV_YOLU
        self.klasor = tempfile.mkdtemp()
        sunucu.OLCUM_CSV_YOLU = os.path.join(self.klasor, "g.csv")
        sunucu._olcum.clear()
        self.addCleanup(self._temizle)

    def _temizle(self):
        sunucu.OLCUM_CSV_YOLU = self.eski
        sunucu._olcum.clear()
        for f in os.listdir(self.klasor):
            os.unlink(os.path.join(self.klasor, f))
        os.rmdir(self.klasor)

    def test_olc_yoksa_yanitta_olcum_yok(self):
        sunucu.olcum_guncelle(kare_zamani_ms=1.0, yazildi_ms=2.0)
        self.assertNotIn("olcum", self.istemci.get("/durum").get_json())

    def test_olc_1_zaman_damgalarini_verir(self):
        sunucu.olcum_guncelle(kare_zamani_ms=1000.0, yazildi_ms=1040.0, kocu_ms=40.0)
        o = self.istemci.get("/durum?olc=1").get_json()["olcum"]
        self.assertEqual((o["kare_zamani_ms"], o["yazildi_ms"]), (1000.0, 1040.0))
        self.assertGreater(o["sunucu_zamani_ms"], 1_000_000_000_000)   # epoch ms

    def test_rapor_alanlari_olc_ile_de_ayni(self):
        yanit = self.istemci.get("/durum?olc=1").get_json()
        self.assertTrue(set(sunucu.BOS_DURUM) <= set(yanit))
        self.assertEqual(set(yanit) - set(sunucu.BOS_DURUM), {"olcum"})

    def _satir(self, **ek):
        s = {a: 1.0 for a in CSV_SUTUNLARI}
        s.update(ek)
        return s

    def test_olcum_post_csv_yazar_ve_ekler(self):
        self.assertEqual(self.istemci.post("/olcum", json=[self._satir(), self._satir(toplam_ms=500.0)]).get_json(), {"yazildi": 2})
        self.istemci.post("/olcum", json=[self._satir()])
        with open(sunucu.OLCUM_CSV_YOLU, encoding="utf-8") as f:
            satirlar = list(csv.DictReader(f))
        self.assertEqual(len(satirlar), 3)
        self.assertEqual(list(satirlar[0].keys()), CSV_SUTUNLARI)
        self.assertEqual(satirlar[1]["toplam_ms"], "500.0")
        self.assertEqual(csv_oku(sunucu.OLCUM_CSV_YOLU)[1]["toplam_ms"], 500.0)

    def test_gecersiz_olcum_reddedilir(self):
        for kotu in ({"a": 1}, [], "x", [{"toplam_ms": 1}], [self._satir(toplam_ms="abc")], [1, 2]):
            self.assertEqual(self.istemci.post("/olcum", json=kotu).status_code, 400, kotu)
        self.assertFalse(os.path.isfile(sunucu.OLCUM_CSV_YOLU))

    def test_cok_buyuk_paket_reddedilir(self):
        self.assertEqual(self.istemci.post("/olcum", json=[self._satir()] * 1001).status_code, 400)


class ToplamTahminTesti(unittest.TestCase):
    def test_sorgu_payi_eklenir(self):
        v = istatistik([100] * 100)
        t = toplam_tahmin(v, algoritmik_ms=600, aralik_ms=500)
        self.assertEqual(t["ortalama"], 600 + 100 + 250)     # ortalamada aralik/2
        self.assertEqual(t["kotu"], 600 + 100 + 500)         # kotu durumda tam aralik

    def test_aralik_kisalinca_toplam_duser(self):
        v = istatistik([100] * 100)
        self.assertLess(toplam_tahmin(v, 600, 250)["kotu"], toplam_tahmin(v, 600, 500)["kotu"])


class RaporTesti(unittest.TestCase):
    def _satirlar(self, toplam):
        return [{"zaman_ms": 0, "toplam_ms": t, "kocu_ms": 50, "bekleme_ms": t - 60, "ag_ms": 5, "cizim_ms": 5, "rtt_ms": 10}
                for t in toplam]

    def test_hedef_saglaniyor(self):
        cikti = []
        rapor_yaz(self._satirlar([100] * 100), cikti.append, algoritmik_ms=300)   # 300+100+250 ~650
        self.assertTrue(any("ortalama" in s and "SAGLANIYOR" in s for s in cikti))
        self.assertTrue(any("kotu durum" in s and "SAGLANIYOR" in s for s in cikti))   # 300+100+500=900

    def test_hedef_asiliyor(self):
        cikti = []
        rapor_yaz(self._satirlar([100] * 100), cikti.append, algoritmik_ms=667)   # 667+100+500=1267
        self.assertTrue(any("kotu durum" in s and "ASILIYOR" in s for s in cikti))
        self.assertTrue(any(str(HEDEF_MS) in s for s in cikti))

    def test_yavas_cizim_uyarisi(self):
        yavas = [{"zaman_ms": 0, "toplam_ms": 700, "kocu_ms": 50, "bekleme_ms": 30, "ag_ms": 5, "cizim_ms": 600, "rtt_ms": 10}] * 20
        cikti = []
        rapor_yaz(yavas, cikti.append, algoritmik_ms=300)
        self.assertTrue(any("UYARI" in s and "gecerli degil" in s for s in cikti))

    def test_normal_cizimde_uyari_yok(self):
        cikti = []
        rapor_yaz(self._satirlar([100] * 20), cikti.append, algoritmik_ms=300)
        self.assertFalse(any("UYARI" in s for s in cikti))

    def test_bos(self):
        cikti = []
        rapor_yaz([], cikti.append)
        self.assertEqual(cikti, ["Olcum yok."])


if __name__ == "__main__":
    unittest.main()
