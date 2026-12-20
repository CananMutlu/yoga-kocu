import types
import unittest

import csv
import os
import tempfile

from kocu import (
    BAGLANTI_ZAMAN_ASIMI_SN,
    PERFORMANS_SUTUNLARI,
    OynatmaTahmini,
    kisi_yok_sonucu,
    noktalar_listesi,
    ozet_satirlari,
    performans_kaydet,
    performans_ozeti,
    performans_satirlari,
)
from poz_oturumu import PozOturumu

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

    def test_takilan_video_tahmini_geri_dusurmez(self):
        o = OynatmaTahmini()
        self.assertAlmostEqual(o.guncelle(100.0, 2.1, 0.5, True)[0], 2.6)    # video takildi, tahmin ileri tasti
        self.assertAlmostEqual(o.guncelle(100.1, 2.2, 0.0, True)[0], 2.6)    # poz siniri 2.25'in altina dusmez
        self.assertAlmostEqual(o.guncelle(100.7, 2.7, 0.1, True)[0], 2.8)    # gercek t yetisince surer
        self.assertAlmostEqual(o.guncelle(101.0, 2.5, 0.0, False)[0], 2.5)   # durunca bildirilen an gecerlidir

    def test_gercek_geri_sarma_gorulur(self):
        o = OynatmaTahmini()
        o.guncelle(100.0, 30.0, 0.2, True)
        self.assertAlmostEqual(o.guncelle(100.2, 5.0, 0.0, True)[0], 5.0)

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


class OturumOzetiTesti(unittest.TestCase):
    """FT-18 / IG-21: soylenmemis mesajlar oturum ozetinde gorunur."""

    def oturum(self, kayitlar):
        o = PozOturumu(PROFIL)
        o.kayitlar = kayitlar
        return o

    def kayit(self, poz, puan, iptal=""):
        return {"poz": poz, "sure_sn": 3.0, "puan": puan, "hata_sayisi": 2, "sonuc": "sure_doldu",
                "iptal_edilen": iptal}

    def test_iptal_edilenler_ozette(self):
        metin = "\n".join(ozet_satirlari(self.oturum([self.kayit("v.mp4#1", 60, "sol_diz;sag_omuz")])))
        self.assertIn("soylenmeden iptal: sol_diz, sag_omuz", metin)
        self.assertIn("soylenmeden iptal edilen mesaj: 2 (1 pozda)", metin)

    def test_iptal_yoksa_satir_yok(self):
        metin = "\n".join(ozet_satirlari(self.oturum([self.kayit("v.mp4#1", 90)])))
        self.assertNotIn("iptal", metin)
        self.assertIn("ortalama puan 90", metin)

    def test_bos_oturum(self):
        self.assertIn("poz sayisi 0", "\n".join(ozet_satirlari(self.oturum([]))))


class PerformansOzetiTesti(unittest.TestCase):
    """PT-01: ortalama ve en dusuk kare/sn."""

    def test_ortalama_ve_en_dusuk(self):
        oz = performans_ozeti([30, 28, 14, 30], [30, 40, 50])
        self.assertEqual((oz["sure_sn"], oz["fps_ort"], oz["fps_min"]), (4, 25.5, 14.0))
        self.assertEqual(oz["isleme_ort_ms"], 40)

    def test_hedef_karsilastirmasi(self):
        metin = "\n".join(performans_satirlari(performans_ozeti([30] * 60 + [14], [30])))
        self.assertIn("ortalama SAGLANIYOR, en dusuk ASILIYOR", metin)
        self.assertNotIn("NOT:", metin)

    def test_kisa_olcum_uyarisi(self):
        self.assertIn("en az 60 sn", "\n".join(performans_satirlari(performans_ozeti([30] * 10, [30]))))

    def test_bos_olcum_cokmez(self):
        self.assertEqual(performans_ozeti([], [])["fps_ort"], 0.0)

    def test_csv_ekler(self):
        with tempfile.TemporaryDirectory() as d:
            yol = os.path.join(d, "alt", "p.csv")
            satir = {**performans_ozeti([30, 29], [33]), "tarih": "2026-12-07T18:00:00", "kod": "K01", "kaynak": "0"}
            performans_kaydet(yol, satir)
            performans_kaydet(yol, satir)
            with open(yol, encoding="utf-8") as f:
                okunan = list(csv.DictReader(f))
            self.assertEqual(len(okunan), 2)
            self.assertEqual(list(okunan[0]), PERFORMANS_SUTUNLARI)
            self.assertEqual(okunan[0]["fps_min"], "29.0")


if __name__ == "__main__":
    unittest.main()
