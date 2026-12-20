"""Bilgisayardan kumanda paneli (AG-01): sunucu uclari, poz tekrari, video hazirlama."""
import time
import unittest
from unittest import mock

import kocu
import sunucu
from poz_oturumu import BITIS, POZ_BEKLENIYOR, PozOturumu

POZLAR = [{"sira": 0, "baslangic_sn": 1.0, "bitis_sn": 4.0, "taninan_sn": 9.0},
          {"sira": 1, "baslangic_sn": 6.0, "bitis_sn": 9.0, "taninan_sn": 9.0}]


class KumandaTesti(unittest.TestCase):
    def setUp(self):
        yama = mock.patch.object(sunucu, "VIDEO_YOLU", sunucu.VIDEO_YOLU)
        yama.start()
        self.addCleanup(yama.stop)
        self.addCleanup(sunucu.profil_ayarla, [])
        sunucu.video_degistir(sunucu.VIDEO_YOLU, POZLAR)
        sunucu.koc_komutlarini_al()
        sunucu.panel_guncelle(videolar=["a.mp4"], hazirlik=None, hata="")
        self.c = sunucu.app.test_client()

    def gonder(self, **govde):
        return self.c.post("/kumanda", json=govde)

    def sor(self, kumanda=None, istemci="A", t=2.0, **ek):
        q = {"t": t, "oynuyor": 0, "istemci": istemci, **ek}
        if kumanda is not None:
            q["kumanda"] = kumanda
        return self.c.get("/durum", query_string=q).get_json()

    def test_komut_gozluge_bir_kez_ulasir(self):
        no = self.sor()["kumanda_no"]
        self.assertEqual(self.gonder(komut="oynat").status_code, 200)
        d = self.sor(no)
        self.assertEqual([k["komut"] for k in d["kumandalar"]], ["oynat"])
        self.assertEqual(self.sor(no)["kumandalar"], d["kumandalar"])     # yanit kaybolduysa yine verilir
        self.assertEqual(self.sor(d["kumanda_no"])["kumandalar"], [])

    def test_yeni_acilan_sayfa_eski_komutu_almaz(self):
        self.sor()
        self.gonder(komut="oynat")
        self.assertEqual(self.sor()["kumandalar"], [])

    def test_suresi_gecen_komut_dusurulur(self):
        no = self.sor()["kumanda_no"]
        self.gonder(komut="oynat")
        with mock.patch.object(sunucu.time, "monotonic", return_value=time.monotonic() + 3.5):
            self.assertEqual(self.sor(no)["kumandalar"], [])

    def test_izleyici_sayfa_komut_almaz(self):
        no = self.sor()["kumanda_no"]
        self.gonder(komut="oynat")
        self.assertEqual(self.sor(no, istemci="B")["kumandalar"], [])

    def test_gozluk_bagli_degilse_409(self):
        self.assertEqual(self.gonder(komut="oynat").status_code, 409)

    def test_poz_komutu_hem_gozluge_hem_koca(self):
        no = self.sor()["kumanda_no"]
        self.gonder(komut="poz", sira=1)
        k = self.sor(no)["kumandalar"][0]
        self.assertEqual((k["sira"], k["t"]), (1, 6.0))
        self.assertEqual(sunucu.koc_komutlarini_al(), [])      # gozluk henuz sarmadi
        self.sor(k["no"], t=6.05)
        self.sor(k["no"], t=6.3)
        self.assertEqual(sunucu.koc_komutlarini_al(), [{"komut": "poz", "sira": 1}])   # bir kez

    def test_gecersiz_komutlar(self):
        self.sor()
        for govde in ({"komut": "sil"}, {}, {"komut": ["oynat"]}, {"komut": "git"}, {"komut": "git", "t": -1},
                      {"komut": "git", "t": "nan"}, {"komut": "poz", "sira": 2}, {"komut": "poz", "sira": True},
                      {"komut": "video", "ad": "../kocu.py"}, {"komut": "video", "ad": ["a.mp4"]},
                      {"komut": "ayar", "ad": "otomatik", "deger": 1},
                      {"komut": "ayar", "ad": "x", "deger": True}, {"komut": "oturum", "kod": "Ad Soyad"}, {"komut": "oturum", "kod": ""}):
            with self.subTest(govde):
                self.assertEqual(self.c.post("/kumanda", json=govde).status_code, 400)
        self.assertEqual(self.c.post("/kumanda", data={"komut": "oynat"}).status_code, 400)   # form reddedilir
        self.assertEqual(sunucu.koc_komutlarini_al(), [])

    def test_panel_baska_cihaza_kapali(self):
        baska = {"REMOTE_ADDR": "192.168.1.50"}
        self.assertEqual(self.c.get("/panel", environ_base=baska).status_code, 403)
        self.assertEqual(self.c.get("/panel/durum", environ_base=baska).status_code, 403)
        self.assertEqual(self.c.post("/kumanda", json={"komut": "kapat"}, environ_base=baska).status_code, 403)
        self.assertEqual(self.c.get("/durum?t=1", environ_base=baska).status_code, 200)
        with self.c.get("/panel") as y:
            self.assertEqual(y.status_code, 200)

    def test_panel_durumu_gozlugu_gosterir(self):
        self.assertFalse(self.c.get("/panel/durum").get_json()["gozluk"]["bagli"])
        self.sor(karsilama=1, kalan=4.5)
        g = self.c.get("/panel/durum").get_json()["gozluk"]
        self.assertEqual((g["bagli"], g["t"], g["karsilama"], g["kalan"]), (True, 2.0, True, 4.5))

    def test_video_degisince_eski_videonun_ani_kabul_edilmez(self):
        eski = self.sor()["video_surum"]
        sunucu.video_degistir("yeni.mp4", POZLAR[:1])
        yeni = self.sor(video=eski, t=30.0)["video_surum"]
        self.assertNotEqual(yeni, eski)
        self.assertEqual(sunucu.oynatma_durumu(), (None, None, None))
        self.sor(video=yeni, t=0.0)
        self.assertEqual(sunucu.oynatma_durumu()[0], 0.0)

    def test_ayni_anda_tek_video_hazirlanir(self):
        self.assertEqual(self.gonder(komut="video", ad="a.mp4").status_code, 200)
        self.assertEqual(self.gonder(komut="video", ad="a.mp4").status_code, 409)

    def test_yeni_oturum_karsilama_ekranini_acar(self):
        no = self.sor()["kumanda_no"]
        self.gonder(komut="oturum", kod="K02")
        self.assertEqual([k["komut"] for k in self.sor(no)["kumandalar"]], ["karsila"])
        self.assertEqual(sunucu.koc_komutlarini_al(), [{"komut": "oturum", "kod": "K02"}])

    def test_koc_videoyu_baslatir(self):
        no = self.sor(karsilama=1)["kumanda_no"]
        self.assertIs(sunucu.istemci_bilgisi()["karsilama"], True)
        sunucu.videoyu_baslat()
        self.assertEqual([k["komut"] for k in self.sor(no)["kumandalar"]], ["oynat"])

    def test_ayar(self):
        self.addCleanup(sunucu._ayar.update, dict(sunucu._ayar))
        self.gonder(komut="ayar", ad="otomatik", deger=False)
        self.gonder(komut="ayar", ad="ses_bilgisayar", deger=True)
        self.assertIs(sunucu.istemci_bilgisi()["otomatik"], False)
        self.assertIs(self.sor()["ses_bilgisayar"], True)

    def test_rapor_yaniti_degismedi(self):
        self.assertEqual(set(self.c.get("/durum?t=1").get_json()), set(sunucu.BOS_DURUM))

    def test_kisi_ve_ozet_gozluge_gider(self):
        self.addCleanup(sunucu._ders.update, kisi=None, ozet=None)
        oz = {"tamamlanan": 1, "tamamlama": 1, "toplam": 5, "ortalama": 80}
        sunucu.ders_guncelle(False, oz)
        d = self.sor()
        self.assertIs(d["kisi"], False)
        self.assertEqual(d["ozet"], oz)
        sunucu.ders_guncelle(True, oz)
        self.assertIs(self.sor()["kisi"], True)
        self.assertNotIn("kisi", self.c.get("/durum?t=1").get_json())   # rapor yaniti degismez


class PozTekrarlaTesti(unittest.TestCase):
    def setUp(self):
        self.o = PozOturumu({"video": "v.mp4", "anahtar_pozlar": POZLAR}, isinma_sn=0, karar_bekleme_sn=0)
        self.z = 0.0

    def ilerle(self, sn):
        for _ in range(round(sn * 10)):
            self.z += 0.1
            d = self.o.adim(self.z, {"anahtar_poz": 0, "durum": "dogru", "hatalar": []})
        return d

    def test_tamamlanan_poz_yeniden_degerlendirilir(self):
        self.assertEqual(self.ilerle(4)["durum"], BITIS)
        self.ilerle(5)
        self.assertEqual(len(self.o.kayitlar), 1)      # kilitli: kendiliginden yeniden baslamaz
        self.o.poz_tekrarla(0, self.z)
        self.assertEqual(self.o.durum, POZ_BEKLENIYOR)
        self.ilerle(4)
        self.assertEqual([k["sonuc"] for k in self.o.kayitlar], ["tamamlandi", "tamamlandi"])

    def test_yarida_kalan_kaydedilip_bastan_baslar(self):
        self.ilerle(0.5)
        self.o.poz_tekrarla(0, self.z)
        self.assertEqual([k["sonuc"] for k in self.o.kayitlar], ["sure_doldu"])
        self.assertLess(self.ilerle(0.2)["tutus_sn"], 0.3)

    def test_baska_poz_etkilenmez(self):
        self.ilerle(0.5)
        self.o.poz_tekrarla(1, self.z)
        self.assertEqual(self.o.kayitlar, [])


class VideoHazirlayiciTesti(unittest.TestCase):
    def bekle(self, h):
        for _ in range(200):
            s = h.al()
            if s:
                return s
            time.sleep(0.01)
        self.fail("hazirlik bitmedi")

    def test_basarili(self):
        h = kocu.VideoHazirlayici(lambda yol, p: ({"video": yol}, "x"))
        self.assertIsNone(h.al())
        h.baslat("a.mp4")
        self.assertEqual(self.bekle(h), ("a.mp4", {"video": "a.mp4"}, None))
        self.assertIsNone(h.al())

    def test_bozuk_video_hata_dondurur(self):
        def bozuk(yol, p):
            raise kocu.ReferansHatasi("acilamadi")
        h = kocu.VideoHazirlayici(bozuk)
        h.baslat("a.mp4")
        self.assertEqual(self.bekle(h), ("a.mp4", None, "acilamadi"))


if __name__ == "__main__":
    unittest.main()
