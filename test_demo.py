"""Demo kaydi uclari: gozlugun kopyasi, kamera karesi, videonun parca parca yazilmasi, erisim."""
import os
import tempfile
import unittest
from unittest import mock

import numpy as np

import sunucu

BASKA = {"REMOTE_ADDR": "192.168.1.50"}


class DemoTesti(unittest.TestCase):
    def setUp(self):
        sunucu.video_degistir(sunucu.VIDEO_YOLU, [])
        self.addCleanup(sunucu.video_degistir, sunucu.VIDEO_YOLU, [])
        self.addCleanup(sunucu._kamera.update, kare=None, istek=None)
        self.c = sunucu.app.test_client()

    def test_yalniz_bu_bilgisayar(self):
        for yol in ("/demo", "/izle", "/kamera", "/demo/ses?m=a"):
            self.assertEqual(self.c.get(yol, environ_base=BASKA).status_code, 403, yol)
        self.assertEqual(self.c.post("/demo/kayit?ad=demo_20261221_160000.mp4", environ_base=BASKA).status_code, 403)

    def test_kopya_gozluktekini_gosterir_kontrolu_almaz(self):
        self.c.get("/durum?t=12.5&oynuyor=0&istemci=A&karsilama=0&kalan=7&oto=1&bitti=0", environ_base=BASKA)
        d = self.c.get("/izle").get_json()
        self.assertEqual({k: d["gozluk"][k] for k in ("bagli", "t", "oynuyor", "karsilama", "kalan", "oto", "bitti")},
                         {"bagli": True, "t": 12.5, "oynuyor": False, "karsilama": False, "kalan": 7.0, "oto": True, "bitti": False})
        self.assertTrue(set(sunucu.BOS_DURUM) <= set(d))
        self.assertEqual(sunucu._oynatma["istemci"], "A")

    def test_kamera_yalniz_istenince(self):
        self.assertFalse(sunucu.kamera_isteniyor())
        self.assertEqual(self.c.get("/kamera").status_code, 204)
        self.assertTrue(sunucu.kamera_isteniyor())
        sunucu.kamera_guncelle(np.zeros((9, 16, 3), np.uint8))
        y = self.c.get("/kamera?son=0")
        self.assertEqual((y.status_code, y.data[:2]), (200, b"\xff\xd8"))
        self.assertEqual(self.c.get("/kamera?son=" + y.headers["X-No"]).status_code, 204)

    def test_kayit_parcalari_eklenir(self):
        with tempfile.TemporaryDirectory() as k, mock.patch.object(sunucu, "DEMO_KAYIT_KLASORU", k):
            def yolla(ad, veri=b"x", tur="application/octet-stream"):
                return self.c.post("/demo/kayit", query_string={"ad": ad}, data=veri, content_type=tur).status_code
            self.assertEqual([yolla("demo_20261221_160000.mp4", v) for v in (b"ab", b"cd")], [200, 200])
            with open(os.path.join(k, "demo_20261221_160000.mp4"), "rb") as f:
                self.assertEqual(f.read(), b"abcd")
            for kotu in ("../kocu.py", "demo_1.mp4", "", "demo_20261221_160000.exe"):
                self.assertEqual(yolla(kotu), 400)
            self.assertEqual(yolla("demo_20261221_160001.mp4", tur="text/plain"), 400)
            self.assertEqual(len(os.listdir(k)), 1)


if __name__ == "__main__":
    unittest.main()
