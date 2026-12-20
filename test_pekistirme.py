"""Pekistirme ve motivasyon (E3 / SCRUM-34): geri sayim, ovgu, ilerleme, kapanis."""
import unittest

from mesaj_uret import OVGULER, ders_ozeti, ilerleme_mesaji_uret, kapanis_mesaji_uret
from poz_oturumu import BITIS, DUZELTME, POZ_BEKLENIYOR, TUTUS, PozOturumu

PROFIL = {"video": "v.mp4", "anahtar_pozlar": [{"baslangic_sn": 0, "bitis_sn": 10}, {"baslangic_sn": 10, "bitis_sn": 20},
                                              {"baslangic_sn": 20, "bitis_sn": 22}]}
HATA = [{"eklem": "sag_diz", "yon": "azalt", "fark": 40.0, "olculen": 130.0, "hedef": 90.0}]


class PekistirmeTesti(unittest.TestCase):
    def setUp(self):
        self.o = PozOturumu(PROFIL, isinma_sn=0, karar_bekleme_sn=0)
        self.z = 0.0

    def ilerle(self, sn, durum="dogru", poz=0):
        """Her karenin (durum, mesaj) ciktisi."""
        cikti = []
        for _ in range(round(sn * 10)):
            self.z += 0.1
            d = self.o.adim(self.z, {"anahtar_poz": poz, "durum": durum, "hatalar": HATA if durum == "hata" else []})
            cikti.append((d["durum"], d["mesaj"]))
        return cikti

    def test_tutusta_once_sessiz_sonra_3_2_1(self):
        mesajlar = [m for d, m in self.ilerle(6) if d == TUTUS]
        self.assertEqual(list(dict.fromkeys(mesajlar)), ["", "3", "2", "1"])

    def test_kisa_tutusta_geri_sayim_yok(self):
        self.o._isinma_sn = 0
        self.assertEqual({m for d, m in self.ilerle(1.5, poz=2) if d == TUTUS}, {""})

    def test_duzelince_ovgu(self):
        self.ilerle(2, "hata")
        c = self.ilerle(3)
        self.assertEqual(c[0], (TUTUS, OVGULER[0]))
        self.assertNotIn(c[-1][1], OVGULER)

    def test_ovgu_seyrek_ve_cesitli(self):
        self.ilerle(1, "hata"); self.ilerle(0.5)
        self.ilerle(1, "hata")
        self.assertNotIn(self.ilerle(0.2)[0][1], OVGULER)     # 10 sn dolmadi
        self.ilerle(11, "hata")
        self.assertEqual(self.ilerle(0.2)[0][1], OVGULER[1])

    def test_hata_geri_sayimin_onune_gecer(self):
        self.ilerle(4)
        self.assertEqual(self.ilerle(0.2, "hata")[0], (DUZELTME, "Sağ dizini daha fazla bük"))

    def test_onceki_pozdan_iyi(self):
        self.ilerle(10, "hata"); self.ilerle(6)               # ~33 puan
        self.ilerle(2, "hata", poz=1)
        self.assertIn("Öncekinden iyi!", self.ilerle(6, poz=1)[-1][1])

    def test_kapanis_yarim_pozu_kapatir_sonra_cumle(self):
        self.ilerle(2)
        d = self.o.kapanis(self.z)
        self.assertIn("Poz bitti", d["mesaj"])
        d = self.o.kapanis(self.z + 5)
        self.assertEqual((d["durum"], d["mesaj"]), (BITIS, "Tebrikler, bitti! Ortalama puan: 100"))
        self.assertEqual(self.o.kapanis(self.z + 60)["mesaj"], d["mesaj"])
        self.assertEqual(len(self.o.kayitlar), 1)
        self.z += 60
        self.assertEqual(self.ilerle(0.1, "gecis")[0], (POZ_BEKLENIYOR, ""))   # video yeniden oynatildi

    def test_mesaj_metinleri(self):
        self.assertIsNone(ilerleme_mesaji_uret(60, None))
        self.assertIsNone(ilerleme_mesaji_uret(60, 60))
        self.assertIsNone(ilerleme_mesaji_uret(95, 60))        # "Harika!" kalir
        self.assertEqual(kapanis_mesaji_uret([{"puan": 0, "sonuc": "atlandi"}]), "Bitti, teşekkürler!")
        self.assertEqual(kapanis_mesaji_uret([{"puan": 0, "sonuc": "atlandi"}, {"puan": 80, "sonuc": "tamamlandi"}]),
                         "Tebrikler, bitti! Ortalama puan: 80")
        tamam = [{"poz": "v#1", "puan": 70, "sonuc": "tamamlandi"}, {"poz": "v#1", "puan": 90, "sonuc": "tamamlandi"},
                 {"poz": "v#2", "puan": 0, "sonuc": "atlandi"}]
        self.assertEqual(kapanis_mesaji_uret(tamam, 5),
                         "Tebrikler, bitti! 5 pozdan 1 tanesini tamamladın. Ortalama puan: 80")
        self.assertEqual(ders_ozeti(tamam, 5), {"tamamlanan": 1, "tamamlama": 2, "toplam": 5, "ortalama": 80})
        self.assertEqual(ders_ozeti([], 3), {"tamamlanan": 0, "tamamlama": 0, "toplam": 3, "ortalama": None})
        for m in OVGULER:
            self.assertLessEqual(len(m.split()), 5)


if __name__ == "__main__":
    unittest.main()
