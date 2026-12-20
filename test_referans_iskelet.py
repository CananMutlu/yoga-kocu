"""3B referans iskelet ve bas kontrolu (T15). Model ve video gerekmez."""
import tempfile
import unittest
from unittest import mock

import referans_iskelet as r
import sunucu
from mesaj_uret import hata_mesaji_uret
from poz_oturumu import PozOturumu


def yandan(goz_dy, kulak=(100, 100), omuz=(90, 160)):
    """Saga bakan kisi; goz kulagin 40 px onunde, goz_dy px asagisinda."""
    n = [(0, 0)] * 33
    n[2] = (kulak[0] + 40, kulak[1] + goz_dy)
    n[7] = kulak
    n[11], n[12], n[23], n[24] = omuz, (omuz[0] + 5, omuz[1]), (90, 300), (95, 300)
    z = [0.0] * 33
    z[7], z[8] = -0.1, 0.1
    return n, [1.0] * 33, z


def sonuc(durum="dogru", hatalar=()):
    return {"durum": durum, "anahtar_poz": 0, "benzerlik": 1.0, "hatalar": list(hatalar), "eksik": []}


class BasHedefiTesti(unittest.TestCase):
    def test_egim_yonu(self):
        self.assertAlmostEqual(r.bas_egimi(*yandan(0)), -20, places=3)
        self.assertGreater(r.bas_egimi(*yandan(-40)), 20)      # goz kulaktan yukarida: yukari bakiyor
        self.assertLess(r.bas_egimi(*yandan(40)), -60)

    def test_bas_asagidaysa_olculmez(self):
        self.assertIsNone(r.bas_egimi(*yandan(0, omuz=(90, 60))))

    def test_onden_ya_da_gizliyken_olculmez(self):
        n, g, z = yandan(0)
        n[12] = (n[11][0] + 100, 160)
        self.assertIsNone(r.bas_egimi(n, g, z))
        n, g, z = yandan(0)
        g[7] = 0.2
        self.assertIsNone(r.bas_egimi(n, g, z))

    def test_hedef_oynaksa_ya_da_az_ornekse_yok(self):
        self.assertEqual(r.bas_hedefi([1, 2, 3, None]), 2)
        self.assertIsNone(r.bas_hedefi([-30, 0, 30]))
        self.assertIsNone(r.bas_hedefi([1, 1, None, None]))


class BasKontroluTesti(unittest.TestCase):
    def test_tolerans_icinde_degismez(self):
        self.assertEqual(r.bas_kontrolu(sonuc(), 0, 19)["durum"], "dogru")

    def test_hata_sona_eklenir_ve_mesaji_var(self):
        s = r.bas_kontrolu(sonuc("hata", [{"eklem": "sag_diz", "fark": 16, "yon": "azalt"}]), 0, -45)
        self.assertEqual([h["eklem"] for h in s["hatalar"]], ["sag_diz", "bas"])
        self.assertEqual(hata_mesaji_uret(s["hatalar"][1]), "Başını daha fazla kaldır")
        self.assertEqual(hata_mesaji_uret(r.bas_kontrolu(sonuc(), -10, 15)["hatalar"][0]), "Başını biraz daha indir")

    def test_veri_yoksa_ya_da_poz_yapilmiyorsa_karismaz(self):
        self.assertEqual(r.bas_kontrolu(sonuc(), None, 60)["hatalar"], [])
        self.assertEqual(r.bas_kontrolu(sonuc(), 0, None)["hatalar"], [])
        self.assertEqual(r.bas_kontrolu(sonuc("kadraja_gir"), 0, 60)["durum"], "kadraja_gir")

    def test_oturum_bas_hatasini_soyler_ve_sureyi_saymaz(self):
        oturum = PozOturumu({"video": "v.mp4", "anahtar_pozlar": [{"baslangic_sn": 0, "bitis_sn": 60, "hedefler": []}]})
        for i in range(100):
            d = oturum.adim(i * 0.1, r.bas_kontrolu(sonuc(), 0, -45))
        self.assertEqual((d["durum"], d["tutus_sn"]), ("duzeltme", 0))
        self.assertEqual(d["hatali_eklemler"], ["bas"])
        self.assertIn("Başını", d["mesaj"])


class HazirlaTesti(unittest.TestCase):
    PROFIL = {"anahtar_pozlar": [{"baslangic_sn": 1.0, "bitis_sn": 3.0}]}

    def test_saklanir_ve_profil_degisince_yenilenir(self):
        with tempfile.TemporaryDirectory() as k, mock.patch.object(r, "cikar") as cikar:
            cikar.side_effect = lambda v, p: [{**q, "noktalar": None, "bas": 5} for q in p["anahtar_pozlar"]]
            r.hazirla("a.mp4", self.PROFIL, k)
            r.hazirla("a.mp4", self.PROFIL, k)
            self.assertEqual(cikar.call_count, 1)
            r.hazirla("a.mp4", {"anahtar_pozlar": [{"baslangic_sn": 2.0, "bitis_sn": 3.0}]}, k)
            self.assertEqual(cikar.call_count, 2)

    def test_eski_videonun_sonucu_yok_sayilir(self):
        import threading
        bekle = threading.Event()
        gelen = []

        def hazirla(video, profil):
            if video == "eski":
                bekle.wait(5)
            return [{"bas": video}]
        i = r.ReferansIskelet(hazirla)
        self.assertIsNone(i.bas_hedefi(0))
        eski = i.baslat("eski", None, gelen.append)
        i.baslat("yeni", None, gelen.append).join()
        bekle.set()
        eski.join()
        self.assertEqual((gelen, i.bas_hedefi(0), i.bas_hedefi(5), i.bas_hedefi(None)), ([[{"bas": "yeni"}]], "yeni", None, None))


class SunucuTesti(unittest.TestCase):
    def setUp(self):
        self.c = sunucu.app.test_client()
        sunucu._oynatma.update(t=None, alinma_zamani=None, oynuyor=None, istemci=None)

    def tearDown(self):
        sunucu._oynatma.update(t=None, alinma_zamani=None, oynuyor=None, istemci=None)
        sunucu._bas.update(egim=None, zaman=None)
        sunucu.iskelet_ayarla([])
        sunucu.ayna_guncelle(False)

    def test_bas_okunur_bozuk_deger_yok_sayilir(self):
        self.c.get("/durum?t=1&istemci=a&bas=-12.5")
        self.assertEqual(sunucu.bas_egimi(), -12.5)
        self.c.get("/durum?t=1&istemci=baska&bas=40")          # kontrol etmeyen sayfa
        self.assertEqual(sunucu.bas_egimi(), -12.5)
        for bozuk in ("200", "abc", "nan"):
            self.c.get("/durum?t=1&istemci=a&bas=" + bozuk)
            self.assertIsNone(sunucu.bas_egimi())

    def test_eskiyen_bas_verisi_kullanilmaz(self):
        self.c.get("/durum?t=1&istemci=a&bas=10")
        sunucu._bas["zaman"] -= 2
        self.assertIsNone(sunucu.bas_egimi())

    def test_iskelet_ve_ayna(self):
        self.assertEqual(self.c.get("/iskelet3b").json, {"pozlar": []})
        sunucu.iskelet_ayarla([{"baslangic_sn": 1, "bitis_sn": 2, "noktalar": [0.0] * 99, "bas": None}])
        sunucu.ayna_guncelle(True)
        self.assertEqual(len(self.c.get("/iskelet3b").json["pozlar"][0]["noktalar"]), 99)
        self.assertTrue(self.c.get("/durum?t=1&istemci=a").json["ayna"])
        self.assertEqual(set(self.c.get("/durum").json), set(sunucu.BOS_DURUM))   # rapor bicimi degismedi


if __name__ == "__main__":
    unittest.main()
