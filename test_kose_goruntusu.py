"""Sag alt kutunun kamera goruntulu halleri: hizalama, yon, secim ve erisim."""
import unittest

import cv2
import numpy as np

import kocu
import kose_goruntusu as K
import sunucu


def kisi(merkez, olcek=1.0, sag_kol_yukari=False):
    """Ayakta duran 33 nokta (piksel); omuz 0, kalca 100, diz 180, bilek 260 asagida."""
    n = np.zeros((33, 3), np.float32)
    n[:, 2] = 0.9
    for i, (x, y) in {0: (0, -40), 11: (30, 0), 12: (-30, 0), 13: (35, 50), 14: (-35, 50), 15: (35, 95), 16: (-35, 95),
                      23: (20, 100), 24: (-20, 100), 25: (20, 180), 26: (-20, 180), 27: (20, 260), 28: (-20, 260),
                      31: (22, 270), 32: (-22, 270)}.items():
        n[i, :2] = x, y - 100
    if sag_kol_yukari:
        n[14, :2], n[16, :2] = (-80, -100), (-130, -100)      # goruntunun solunda, yana acik
    n[:, :2] = n[:, :2] * olcek + merkez
    return n


def golge(noktalar):
    resim = np.full((300, 200, 3), 255, np.uint8)
    maske = np.full((300, 200), 255, np.uint8)
    return {"t": np.array([0.0, 1.0]), "noktalar": np.array([noktalar] * 2), "kutu": np.array([(100, 50)] * 2),
            "resim": [cv2.imencode(".png", resim)[1]] * 2, "maske": [cv2.imencode(".png", maske)[1]] * 2}


class KoseTesti(unittest.TestCase):
    def setUp(self):
        self.k = K.KoseGoruntusu(hazirla=lambda yol: golge(kisi((200, 200), 0.5, True)))
        self.k.video_ayarla("v.mp4").join()
        self.kare = np.zeros((540, 960, 3), np.uint8)

    def besle(self, n, t=0.0, taraf=None, simdi=0.0, **ek):
        self.k.besle(self.kare, [tuple(p[:2]) for p in n], [p[2] for p in n], t, taraf, simdi=simdi, **ek)

    def coz(self, tur):
        return cv2.imdecode(np.frombuffer(self.k.uret(tur), np.uint8), cv2.IMREAD_COLOR)

    def test_iskelet_kullanicinin_uzerine_oturur(self):
        n = kisi((600, 300))              # egitmenden 2 kat buyuk, baska yerde
        self.besle(n)
        g = self.coz(2)
        sol, ust, kenar = self.k._kirpma(960, 540)
        o = K.KUTU / kenar
        for i in (23, 24, 25, 26):        # simetrik bacaklar: egitmenin noktasi kullanicininkinde
            x, y = K.KUTU - o * (n[i][0] - sol), o * (n[i][1] - ust)
            self.assertGreater(g[int(y), int(x)].max(), 150)

    def test_yon(self):
        """Egitmen videodaki gibi durur; ayni sag/solla dogru taklitte 1 sn sonra cevrilir."""
        n = kisi((600, 300))
        def kol_solda():
            g = self.coz(2)
            return g[:, :110].max() > 150, g[:, -110:].max() > 150
        self.besle(n)
        self.assertEqual(kol_solda(), (True, False))
        self.besle(n, taraf="duz", simdi=0.1)
        self.assertEqual(kol_solda(), (True, False))
        self.besle(n, taraf="duz", simdi=1.2)
        self.assertEqual(kol_solda(), (False, True))
        self.besle(n, taraf=None, simdi=3)
        self.assertEqual(kol_solda(), (False, True))

    def test_silik_egitmen(self):
        self.kare[:] = 100
        self.besle(kisi((600, 300)))
        ort = self.coz(3)[200, 200].mean()
        self.assertTrue(110 < ort < 220, ort)      # ne yalniz kamera (100) ne yalniz egitmen (255)

    def test_egitmensiz_haller(self):
        self.assertIsNone(self.k.uret(2))
        n = kisi((600, 300))
        self.besle(n, t=None)                       # karsilama
        self.assertLess(self.coz(2).max(), 30)
        self.besle(n, t=5.0)                        # egitmenin bulunamadigi an
        self.assertLess(self.coz(3).max(), 30)
        self.k.besle(self.kare, None, None, 0.0, None, simdi=9)     # kisi yok
        self.assertLess(self.coz(2).max(), 30)
        self.assertIsNone(self.k.uret(1))
        self.k.bosalt()
        self.assertIsNone(self.k.uret(2))

    def test_kirpma_kareden_tasmaz(self):
        for x, y, o in ((5, 5, 1), (955, 535, 0.3), (480, 300, 4)):
            self.k._sifirla()
            self.besle(kisi((x, y), o))
            sol, ust, kenar = self.k._kirpma(960, 540)
            self.assertTrue(sol >= 0 and ust >= 0 and sol + kenar <= 960 and ust + kenar <= 540)

    def test_taklit_tarafi(self):
        self.assertEqual(kocu.taklit_tarafi({"durum": "hata", "ayna": True, "tarafli": True}), "ayna")
        self.assertEqual(kocu.taklit_tarafi({"durum": "dogru", "ayna": False, "tarafli": True}), "duz")
        self.assertIsNone(kocu.taklit_tarafi({"durum": "dogru", "ayna": False, "tarafli": False}))
        self.assertIsNone(kocu.taklit_tarafi({"durum": "hata", "ayna": False, "tarafli": True}))
        self.assertIsNone(kocu.taklit_tarafi(kocu.kisi_yok_sonucu({"anahtar_pozlar": []}, 1.0)))


class KoseUcuTesti(unittest.TestCase):
    def setUp(self):
        self.addCleanup(sunucu._ayar.update, dict(sunucu._ayar))
        self.addCleanup(sunucu.kose_uretici_ayarla, None)
        self.addCleanup(sunucu.video_degistir, sunucu.VIDEO_YOLU, [])
        sunucu.video_degistir(sunucu.VIDEO_YOLU, [])
        sunucu.kose_uretici_ayarla(lambda tur: b"jpeg%d" % tur)
        self.c = sunucu.app.test_client()

    def sec(self, deger):
        return self.c.post("/kumanda", json={"komut": "ayar", "ad": "kose", "deger": deger}).status_code

    def test_secim_gozluge_ulasir(self):
        self.assertEqual(self.c.get("/durum?t=1&istemci=A").get_json()["kose"], 1)
        self.assertEqual(self.sec(3), 200)
        self.assertEqual(self.c.get("/durum?t=1&istemci=A").get_json()["kose"], 3)
        self.assertNotIn("kose", self.c.get("/durum?t=1").get_json())
        for kotu in (0, 4, True, "2", None, 2.0):
            self.assertEqual(self.sec(kotu), 400)
        self.assertEqual(self.c.post("/kumanda", json={"komut": "ayar", "ad": "otomatik", "deger": 1}).status_code, 400)

    def test_goruntu_yalniz_secilince_ve_yalniz_bagli_gozluge(self):
        gozluk = {"REMOTE_ADDR": "192.168.1.50"}
        self.c.get("/durum?t=1&istemci=A", environ_base=gozluk)
        self.assertEqual(self.c.get("/kose?istemci=A", environ_base=gozluk).status_code, 204)
        self.sec(2)
        self.assertEqual(self.c.get("/kose?istemci=A", environ_base=gozluk).data, b"jpeg2")
        self.assertEqual(self.c.get("/kose?istemci=B", environ_base=gozluk).status_code, 403)
        self.assertEqual(self.c.get("/kose", environ_base=gozluk).status_code, 403)
        self.assertEqual(self.c.get("/kose").data, b"jpeg2")      # bu bilgisayar (panel)


if __name__ == "__main__":
    unittest.main()
