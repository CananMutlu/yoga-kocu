import unittest

from mesaj_uret import BUYUK_FARK, bitis_mesaji_uret, hata_mesaji_uret
from poz_oturumu import PozOturumu


def hata(eklem, yon, fark):
    return {"eklem": eklem, "hedef": 100, "olculen": 100 + fark, "fark": fark, "yon": yon}


class HataMesajiTesti(unittest.TestCase):
    def test_rapordaki_ornek(self):
        # Rapor C.2: "Sağ dizini biraz daha bük"
        self.assertEqual(hata_mesaji_uret(hata("sag_diz", "azalt", 20)), "Sağ dizini biraz daha bük")

    def test_ft01_on_diz_acik(self):  # FT-01
        self.assertEqual(hata_mesaji_uret(hata("sag_diz", "azalt", 22)), "Sağ dizini biraz daha bük")

    def test_ft02_on_diz_kapali_ters_yonlu(self):  # FT-02
        self.assertEqual(hata_mesaji_uret(hata("sag_diz", "artir", -22)), "Sağ dizini biraz daha düzelt")

    def test_ft03_kalca(self):  # FT-03
        self.assertEqual(hata_mesaji_uret(hata("sol_kalca", "azalt", 20)), "Sol kalçandan biraz daha eğil")
        self.assertEqual(hata_mesaji_uret(hata("sol_kalca", "artir", -20)), "Sol kalçanı biraz daha aç")

    def test_ft04_govde_egimi(self):  # FT-04
        self.assertEqual(hata_mesaji_uret(hata("govde_dikligi", "azalt", 25)), "Gövdeni biraz daha dikleştir")
        self.assertEqual(hata_mesaji_uret(hata("govde_dikligi", "artir", -25)), "Gövdeni biraz daha eğ")

    def test_dirsek_ve_omuz(self):
        self.assertEqual(hata_mesaji_uret(hata("sol_dirsek", "azalt", 20)), "Sol dirseğini biraz daha bük")
        self.assertEqual(hata_mesaji_uret(hata("sol_dirsek", "artir", -20)), "Sol dirseğini biraz daha düzelt")
        self.assertEqual(hata_mesaji_uret(hata("sag_omuz", "azalt", 20)), "Sağ kolunu biraz daha indir")
        self.assertEqual(hata_mesaji_uret(hata("sag_omuz", "artir", -20)), "Sağ kolunu biraz daha kaldır")

    def test_buyuk_fark_daha_fazla(self):
        self.assertIn("biraz daha", hata_mesaji_uret(hata("sag_diz", "azalt", BUYUK_FARK - 1)))
        self.assertIn("daha fazla", hata_mesaji_uret(hata("sag_diz", "azalt", BUYUK_FARK)))
        self.assertIn("daha fazla", hata_mesaji_uret(hata("sag_diz", "artir", -BUYUK_FARK - 5)))

    def test_sag_ve_sol_ayri(self):
        self.assertTrue(hata_mesaji_uret(hata("sag_diz", "azalt", 20)).startswith("Sağ "))
        self.assertTrue(hata_mesaji_uret(hata("sol_diz", "azalt", 20)).startswith("Sol "))

    def test_tarafsiz_hedef_taraf_soylemez(self):
        self.assertEqual(hata_mesaji_uret(hata("yakin_diz", "azalt", 20)), "Dizini biraz daha bük")

    def test_bilinmeyen_eklem_cokmez(self):
        self.assertIn("açısını", hata_mesaji_uret(hata("bilinmeyen_x", "azalt", 20)))

    def test_tum_mesajlar_kisa_tek_cumle(self):  # AG-02: 2 sn'de okunabilir
        eklemler = [f"{y}_{t}" for y in ("sol", "sag") for t in ("diz", "dirsek", "omuz", "kalca")]
        eklemler += ["govde_dikligi", "yakin_diz", "yakin_kalca"]
        for e in eklemler:
            for yon, fark in (("azalt", 20), ("azalt", 60), ("artir", -20), ("artir", -60)):
                m = hata_mesaji_uret(hata(e, yon, fark))
                self.assertLessEqual(len(m), 32, m)
                self.assertLessEqual(len(m.split()), 5, m)
                self.assertNotIn("\n", m)
                self.assertTrue(m[0].isupper(), m)
                self.assertNotIn("_", m)


class BitisMesajiTesti(unittest.TestCase):
    def test_puana_gore_olumlu_mesaj(self):
        k = lambda p: {"sonuc": "tamamlandi", "puan": p}
        self.assertEqual(bitis_mesaji_uret(k(95)), "Harika! Puan: 95")
        self.assertEqual(bitis_mesaji_uret(k(75)), "Güzel! Puan: 75")
        self.assertEqual(bitis_mesaji_uret(k(40)), "İyi deneme! Puan: 40")

    def test_sinirlar(self):
        k = lambda p: {"sonuc": "tamamlandi", "puan": p}
        self.assertTrue(bitis_mesaji_uret(k(90)).startswith("Harika"))
        self.assertTrue(bitis_mesaji_uret(k(89)).startswith("Güzel"))
        self.assertTrue(bitis_mesaji_uret(k(70)).startswith("Güzel"))
        self.assertTrue(bitis_mesaji_uret(k(69)).startswith("İyi deneme"))

    def test_sure_doldu_ve_atlandi(self):
        self.assertEqual(bitis_mesaji_uret({"sonuc": "sure_doldu", "puan": 60}), "Poz bitti. Puan: 60")
        self.assertEqual(bitis_mesaji_uret({"sonuc": "atlandi", "puan": 0}), "Poz atlandı")


class OturumaBaglantiTesti(unittest.TestCase):
    PROFIL = {"video": "v.mp4", "anahtar_pozlar": [
        {"baslangic_sn": 0, "bitis_sn": 30, "hedefler": [
            {"eklem": "sag_diz", "aci": 100, "tolerans": 15, "gorunurluk": 1.0}]}]}

    def test_oturum_varsayilan_olarak_turkce_mesaj_uretir(self):
        o = PozOturumu(self.PROFIL, isinma_sn=0, karar_bekleme_sn=0)
        s = {"durum": "hata", "anahtar_poz": 0, "benzerlik": 0.99, "eksik": [],
             "hatalar": [hata("sag_diz", "azalt", 20)]}
        self.assertEqual(o.adim(0.0, s)["mesaj"], "Sağ dizini biraz daha bük")

    def test_oturum_bitis_mesaji_turkce(self):
        o = PozOturumu(self.PROFIL, isinma_sn=0, karar_bekleme_sn=0)
        dogru = {"durum": "dogru", "anahtar_poz": 0, "benzerlik": 1.0, "eksik": [], "hatalar": []}
        o.adim(0.0, dogru)
        c = None
        for k in range(1, 56):
            c = o.adim(k * 0.1, dogru)
        self.assertEqual(c["mesaj"], "Harika! Puan: 100")


if __name__ == "__main__":
    unittest.main()
