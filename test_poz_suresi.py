"""Poz basina sure modu: tutus hedefi, taninan sure ve /profil ucu."""
import unittest

import sunucu
from kocu import poz_zamanlari
from poz_oturumu import ISINMA_SN, HAZIRLANMA_SN, TUTUS_HEDEF_SN, taninan_sure, tutus_hedefi


class TutusHedefiTesti(unittest.TestCase):
    def test_kisa_pozda_en_az_bir_sn(self):
        self.assertEqual(tutus_hedefi(2.0), 1.0)

    def test_uzun_pozda_ust_sinir(self):
        self.assertEqual(tutus_hedefi(30.0), TUTUS_HEDEF_SN)

    def test_orta_pozda_isinma_dusulur(self):
        self.assertEqual(tutus_hedefi(4.6), round(4.6 - ISINMA_SN, 1))


class TaninanSureTesti(unittest.TestCase):
    def test_formul(self):
        self.assertEqual(taninan_sure(4.6), round(ISINMA_SN + HAZIRLANMA_SN + 2 * 2.6, 1))

    def test_hareket_suresine_ozel_uzun_poza_daha_cok_sure(self):
        self.assertLess(taninan_sure(2.5), taninan_sure(4.6))
        self.assertLess(taninan_sure(4.6), taninan_sure(8.9))

    def test_en_kisa_pozda_bile_isinma_ve_tutus_sigar(self):
        for uzunluk in (0.5, 2.0, 2.5):
            self.assertGreaterEqual(taninan_sure(uzunluk), ISINMA_SN + tutus_hedefi(uzunluk) + 1)


class ProfilUcuTesti(unittest.TestCase):
    PROFIL = {"video": "v.mp4", "anahtar_pozlar": [
        {"baslangic_sn": 2.0, "bitis_sn": 4.5, "hedefler": [{"eklem": "sag_diz", "aci": 170}]},
        {"baslangic_sn": 10.0, "bitis_sn": 18.9, "hedefler": []},
    ]}

    def setUp(self):
        sunucu.profil_ayarla([])
        self.istemci = sunucu.app.test_client()

    def test_poz_zamanlari(self):
        z = poz_zamanlari(self.PROFIL)
        self.assertEqual([p["sira"] for p in z], [0, 1])
        self.assertEqual(z[0]["taninan_sn"], taninan_sure(2.5))
        self.assertNotIn("hedefler", z[0])   # aci/hedef bilgisi gozluge gitmez

    def test_profil_ucu(self):
        self.assertEqual(self.istemci.get("/profil").get_json(), {"pozlar": []})
        sunucu.profil_ayarla(poz_zamanlari(self.PROFIL))
        pozlar = self.istemci.get("/profil").get_json()["pozlar"]
        self.assertEqual(len(pozlar), 2)
        self.assertEqual(pozlar[1]["bitis_sn"], 18.9)

    def test_durum_yaniti_degismedi(self):
        sunucu.profil_ayarla(poz_zamanlari(self.PROFIL))
        self.assertNotIn("pozlar", self.istemci.get("/durum").get_json())


if __name__ == "__main__":
    unittest.main()
