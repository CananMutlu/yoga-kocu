import unittest
from types import SimpleNamespace

from kadraj import (
    GERI_CEKIL,
    KADRAJA_GIR,
    KAMERAYA_DON,
    SAGA_KAY,
    SOLA_KAY,
    KadrajRehberi,
    hedef_noktalari,
    kadraj_mesaji_uret,
)
from kocu import kadraj_mesaji_ekle
from poz_oturumu import KADRAJ, PozOturumu


def ayakta_kisi():
    """Kadrajin ortasinda, tamamen gorunen kisi (normalize x, y) ve gorunurluk."""
    n = [(0.5, 0.1)] * 11 + [
        (0.45, 0.25), (0.55, 0.25),   # 11-12 omuzlar
        (0.42, 0.38), (0.58, 0.38),   # 13-14 dirsekler
        (0.40, 0.50), (0.60, 0.50),   # 15-16 bilekler
    ] + [(0.5, 0.5)] * 6 + [          # 17-22 eller
        (0.47, 0.55), (0.53, 0.55),   # 23-24 kalca
        (0.47, 0.72), (0.53, 0.72),   # 25-26 dizler
        (0.47, 0.90), (0.53, 0.90),   # 27-28 ayak bilekleri
    ] + [(0.5, 0.92)] * 4
    return [list(p) for p in n], [0.99] * 33


def degistir(noktalar, gorunurluk, indeksler, x=None, y=None, g=None):
    for i in indeksler:
        if x is not None:
            noktalar[i][0] = x
        if y is not None:
            noktalar[i][1] = y
        if g is not None:
            gorunurluk[i] = g


BACAKLAR = ["sag_diz", "sol_diz"]


class HedefNoktalariTesti(unittest.TestCase):
    def test_diz_kalca_diz_bilek(self):
        self.assertEqual(hedef_noktalari(["sag_diz"]), {24, 26, 28})

    def test_yakin_iki_taraf(self):
        self.assertEqual(hedef_noktalari(["yakin_diz"]), {23, 25, 27, 24, 26, 28})

    def test_govde(self):
        self.assertEqual(hedef_noktalari(["govde_dikligi"]), {11, 12, 23, 24})

    def test_bilinmeyen_ad_bos(self):
        self.assertEqual(hedef_noktalari(["kuyruk"]), set())


class MesajTesti(unittest.TestCase):
    def test_kisi_yok(self):
        self.assertEqual(kadraj_mesaji_uret(None, None, BACAKLAR), KADRAJA_GIR)

    def test_eksik_yoksa_genel_mesaj(self):
        n, g = ayakta_kisi()
        self.assertEqual(kadraj_mesaji_uret(n, g, []), KADRAJA_GIR)

    def test_ayaklar_alttan_tasiyor_geri_cekil(self):  # kameraya cok yakin
        n, g = ayakta_kisi()
        degistir(n, g, [27, 28], y=1.08, g=0.1)
        self.assertEqual(kadraj_mesaji_uret(n, g, BACAKLAR), GERI_CEKIL)

    def test_bas_omuz_usten_tasiyor_geri_cekil(self):
        n, g = ayakta_kisi()
        degistir(n, g, [11, 12], y=-0.02, g=0.2)
        self.assertEqual(kadraj_mesaji_uret(n, g, ["govde_dikligi"]), GERI_CEKIL)

    def test_iki_yandan_tasiyor_geri_cekil(self):
        n, g = ayakta_kisi()
        degistir(n, g, [15], x=-0.05, g=0.1)
        degistir(n, g, [16], x=1.05, g=0.1)
        self.assertEqual(kadraj_mesaji_uret(n, g, ["sol_dirsek", "sag_dirsek"]), GERI_CEKIL)

    def test_goruntunun_solundan_tasiyor_sola_kay(self):
        n, g = ayakta_kisi()
        degistir(n, g, [11, 13, 15, 23], x=0.01, g=0.3)
        self.assertEqual(kadraj_mesaji_uret(n, g, ["sol_dirsek"]), SOLA_KAY)

    def test_goruntunun_sagindan_tasiyor_saga_kay(self):
        n, g = ayakta_kisi()
        degistir(n, g, [12, 14, 16, 24], x=0.99, g=0.3)
        self.assertEqual(kadraj_mesaji_uret(n, g, ["sag_dirsek"]), SAGA_KAY)

    def test_aynali_goruntude_yon_ters(self):
        n, g = ayakta_kisi()
        degistir(n, g, [11, 13, 15, 23], x=0.01, g=0.3)
        self.assertEqual(kadraj_mesaji_uret(n, g, ["sol_dirsek"], aynali=True), SAGA_KAY)

    def test_yana_kayarken_ayaklar_da_altta_once_yan_soylenir(self):  # canli testte gorulen durum
        n, g = ayakta_kisi()
        degistir(n, g, [11, 13, 15, 23, 25, 27], x=0.0, g=0.2)
        degistir(n, g, [27, 28], y=1.02, g=0.1)
        self.assertEqual(kadraj_mesaji_uret(n, g, ["sol_dirsek"] + BACAKLAR), SOLA_KAY)

    def test_cok_yakinken_kol_kenara_degse_de_geri_cekil(self):  # canli testte gorulen durum
        n, g = ayakta_kisi()
        for i in range(11, 33):
            n[i][1] = 0.6 + n[i][1] * 2.6     # boy kadrajin ~2 kati: ayaklar y~3
        degistir(n, g, [25, 26, 27, 28], g=0.0)
        degistir(n, g, [16], x=1.02, g=0.3)   # sag bilek kenarda
        self.assertEqual(kadraj_mesaji_uret(n, g, ["sag_dirsek"] + BACAKLAR), GERI_CEKIL)

    def test_yan_duzelince_alt_icin_geri_cekil(self):
        n, g = ayakta_kisi()
        degistir(n, g, [27, 28], y=1.02, g=0.1)
        self.assertEqual(kadraj_mesaji_uret(n, g, ["sol_dirsek"] + BACAKLAR), GERI_CEKIL)

    def test_kadraj_icinde_ortulu_ayak(self):
        n, g = ayakta_kisi()
        degistir(n, g, [27, 28], g=0.1)   # yerinde ama gorunmuyor (ornegin bir esya arkasinda)
        self.assertEqual(kadraj_mesaji_uret(n, g, BACAKLAR), "Ayakların görünmüyor")

    def test_kadraj_icinde_ortulu_kol(self):
        n, g = ayakta_kisi()
        degistir(n, g, [13, 14, 15, 16], g=0.2)   # iki kol da gorunmuyor
        self.assertEqual(kadraj_mesaji_uret(n, g, ["sol_dirsek", "sag_dirsek"]), "Kolların görünmüyor")

    def test_onden_pozda_tek_taraf_ortuluyse_kameraya_don(self):  # canli testte gorulen durum
        n, g = ayakta_kisi()
        degistir(n, g, [25, 27], g=0.1)   # yan donunce arkadaki (sol) diz ve ayak gizlenir
        self.assertEqual(kadraj_mesaji_uret(n, g, BACAKLAR), KAMERAYA_DON)

    def test_yandan_pozda_kameraya_don_denmez(self):
        n, g = ayakta_kisi()
        degistir(n, g, [25, 26], g=0.1)
        self.assertEqual(kadraj_mesaji_uret(n, g, ["yakin_diz"]), "Dizlerin görünmüyor")
        n, g = ayakta_kisi()
        degistir(n, g, [25], g=0.1)       # yakin_ hedefte tek taraf ortulu: yine parca mesaji
        self.assertEqual(kadraj_mesaji_uret(n, g, ["yakin_diz"]), "Dizlerin görünmüyor")

    def test_iki_taraf_ortuluyse_parca_mesaji(self):
        n, g = ayakta_kisi()
        degistir(n, g, [25, 26], g=0.1)
        self.assertEqual(kadraj_mesaji_uret(n, g, BACAKLAR), "Dizlerin görünmüyor")

    def test_mesajlar_kisa(self):  # AG-02: tek satir, hizli okunur
        for m in (KADRAJA_GIR, GERI_CEKIL, SOLA_KAY, SAGA_KAY, KAMERAYA_DON, "Ayakların görünmüyor",
                  "Dizlerin görünmüyor", "Kolların görünmüyor", "Kalçan görünmüyor",
                  "Omuzların görünmüyor"):
            self.assertLessEqual(len(m), 32, m)
            self.assertLessEqual(len(m.split()), 5, m)


class RehberTesti(unittest.TestCase):
    def test_ilk_mesaj_hemen(self):
        r = KadrajRehberi(kararlilik_sn=0.5)
        self.assertEqual(r.guncelle(0.0, SOLA_KAY), SOLA_KAY)

    def test_kisa_titreme_yok_sayilir(self):
        r = KadrajRehberi(kararlilik_sn=0.5)
        r.guncelle(0.0, SOLA_KAY)
        self.assertEqual(r.guncelle(0.1, SAGA_KAY), SOLA_KAY)
        self.assertEqual(r.guncelle(0.2, SOLA_KAY), SOLA_KAY)
        self.assertEqual(r.guncelle(0.3, SAGA_KAY), SOLA_KAY)  # yeni bekleme 0.3'ten baslar

    def test_suren_degisiklik_uygulanir(self):
        r = KadrajRehberi(kararlilik_sn=0.5)
        r.guncelle(0.0, SOLA_KAY)
        r.guncelle(0.1, GERI_CEKIL)
        self.assertEqual(r.guncelle(0.6, GERI_CEKIL), GERI_CEKIL)

    def test_sifirla(self):
        r = KadrajRehberi(kararlilik_sn=0.5)
        r.guncelle(0.0, SOLA_KAY)
        r.sifirla()
        self.assertEqual(r.guncelle(0.1, SAGA_KAY), SAGA_KAY)


def landmark(noktalar, gorunurluk):
    return [SimpleNamespace(x=p[0], y=p[1], visibility=v) for p, v in zip(noktalar, gorunurluk)]


class KocuBaglantiTesti(unittest.TestCase):
    def test_kadraja_girde_yonlu_mesaj_eklenir(self):
        n, g = ayakta_kisi()
        degistir(n, g, [27, 28], y=1.1, g=0.1)
        s = {"durum": "kadraja_gir", "anahtar_poz": 0, "hatalar": [], "eksik": BACAKLAR}
        kadraj_mesaji_ekle(s, KadrajRehberi(), 0.0, landmark(n, g))
        self.assertEqual(s["kadraj_mesaji"], GERI_CEKIL)

    def test_kisi_yoksa_kadraja_gir(self):
        s = {"durum": "kadraja_gir", "anahtar_poz": 0, "hatalar": [], "eksik": []}
        kadraj_mesaji_ekle(s, KadrajRehberi(), 0.0, None)
        self.assertEqual(s["kadraj_mesaji"], KADRAJA_GIR)

    def test_tani_satiri(self):
        from kocu import kadraj_tani_satiri
        n, g = ayakta_kisi()
        degistir(n, g, [27, 28], y=1.1, g=0.1)
        durum = {"durum": "kadraj_kontrolu", "mesaj": GERI_CEKIL}
        s = kadraj_tani_satiri(3.5, durum, {"eksik": BACAKLAR}, landmark(n, g))
        self.assertIn("t=3.5", s)
        self.assertIn("sorun=alt:2", s)
        self.assertIn("kisi yok", kadraj_tani_satiri(None, durum, {"eksik": []}, None))

    def test_baska_durumda_mesaj_eklenmez(self):
        s = {"durum": "dogru", "anahtar_poz": 0, "hatalar": [], "eksik": []}
        kadraj_mesaji_ekle(s, KadrajRehberi(), 0.0, None)
        self.assertNotIn("kadraj_mesaji", s)


PROFIL = {"video": "egitim.mp4", "anahtar_pozlar": [
    {"baslangic_sn": 10, "bitis_sn": 40,
     "hedefler": [{"eklem": "sag_diz", "aci": 100, "tolerans": 15, "gorunurluk": 1.0}]}]}


def kadraj_sonucu(mesaj=None):
    s = {"durum": "kadraja_gir", "anahtar_poz": 0, "benzerlik": None, "hatalar": [], "eksik": ["sag_diz"]}
    if mesaj:
        s["kadraj_mesaji"] = mesaj
    return s


class PozOturumuBaglantiTesti(unittest.TestCase):
    def test_yonlu_mesaj_gosterilir(self):
        o = PozOturumu(PROFIL, isinma_sn=0, karar_bekleme_sn=0)
        c = o.adim(0.0, kadraj_sonucu(SOLA_KAY))
        self.assertEqual((c["durum"], c["mesaj"]), (KADRAJ, SOLA_KAY))

    def test_mesaj_yoksa_genel_mesaj(self):  # eski davranis korunur (FT-07)
        o = PozOturumu(PROFIL, isinma_sn=0, karar_bekleme_sn=0)
        c = o.adim(0.0, kadraj_sonucu())
        self.assertEqual(c["mesaj"], "Kadraja gir")

    def test_titreme_beklemesinde_onceki_kadraj_mesaji_kalir(self):
        o = PozOturumu(PROFIL, isinma_sn=0, karar_bekleme_sn=0.25)
        o.adim(0.0, kadraj_sonucu(GERI_CEKIL))
        # tek karelik "dogru" titremesi: kosul hala kadraja_gir, mesaj degismemeli
        c = o.adim(0.1, {"durum": "dogru", "anahtar_poz": 0, "benzerlik": 0.99, "hatalar": [], "eksik": []})
        self.assertEqual((c["durum"], c["mesaj"]), (KADRAJ, GERI_CEKIL))


if __name__ == "__main__":
    unittest.main()
