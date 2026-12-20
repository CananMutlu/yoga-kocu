"""F1 olcumu ve kayit plani testleri (T18). Kamera ve model gerekmez."""
import os
import tempfile
import unittest

import kayit_al
import olcum_f1 as o

HEDEFLER = [{"eklem": "sag_dirsek", "aci": 170, "tolerans": 15}, {"eklem": "sol_dirsek", "aci": 170, "tolerans": 15},
            {"eklem": "yakin_diz", "aci": 170, "tolerans": 15}, {"eklem": "govde_dikligi", "aci": 5, "tolerans": 15}]
PROFIL = {"anahtar_pozlar": [{"baslangic_sn": 0, "bitis_sn": 4, "hedefler": HEDEFLER},
                             {"baslangic_sn": 5, "bitis_sn": 5.6, "hedefler": HEDEFLER}]}
DOGRU = {"sag_dirsek": 170, "sol_dirsek": 170, "sag_diz": 170, "sol_diz": 170, "govde_dikligi": 5}


def kareler(*parcalar):
    """(kare sayisi, acilar) parcalari; 10 kare/sn, isinma sonrasindan baslar."""
    liste = [a for n, a in parcalar for _ in range(n)]
    return [{"t": 1 + i / 10, "acilar": a} for i, a in enumerate(liste)]


def satir(etiket, sistem):
    return {"etiket": set(etiket), "sistem": set(sistem)}


class KararTesti(unittest.TestCase):
    def test_dogru_kayitta_hata_bildirilmez(self):
        k = o.karar_ver(kareler((30, DOGRU)), PROFIL, 2)
        self.assertEqual((k["bildirilen"], k["ilk"], k["olculen_oran"]), ({}, None, 1.0))

    def test_yarisindan_cok_karede_hata_bildirilir(self):
        bozuk = {**DOGRU, "sag_dirsek": 135}
        self.assertEqual(o.karar_ver(kareler((20, bozuk), (10, DOGRU)), PROFIL, 2)["ilk"], "sag_dirsek")
        self.assertEqual(o.karar_ver(kareler((10, bozuk), (20, DOGRU)), PROFIL, 2)["bildirilen"], {})

    def test_tarafsiz_hedefte_taraf_sayilmaz(self):
        k = o.karar_ver(kareler((10, {**DOGRU, "sag_diz": 135, "sol_diz": None})), PROFIL, 2)
        self.assertEqual(set(k["bildirilen"]), {"diz"})
        self.assertEqual(o.eklem_adi("yakin_diz", k["tarafsiz"]), "diz")
        self.assertEqual(o.eklem_adi("sag_dirsek", k["tarafsiz"]), "sag_dirsek")

    def test_isinma_ve_olculemeyen_kareler(self):
        k = kareler((10, DOGRU), (30, None))
        k.insert(0, {"t": 0.2, "acilar": {**DOGRU, "sag_dirsek": 135}})
        s = o.karar_ver(k, PROFIL, 2)
        self.assertEqual(s["bildirilen"], {})
        self.assertAlmostEqual(s["olculen_oran"], 0.25)

    def test_poz_yok_kacirilmis_hata_olur(self):
        s = o.karar_ver(kareler((10, {**DOGRU, "sag_dirsek": 60})), PROFIL, 2)
        self.assertEqual((s["poz_yok_oran"], s["bildirilen"], s["olculen_oran"]), (1.0, {}, 1.0))


class OlcutTesti(unittest.TestCase):
    def test_prf(self):
        k, d, f = o.prf(8, 2, 2)
        self.assertAlmostEqual(k, 0.8)
        self.assertAlmostEqual(d, 0.8)
        self.assertAlmostEqual(f, 0.8)
        self.assertEqual(o.prf(0, 0, 0), (None, None, None))
        self.assertEqual(o.prf(0, 1, 1)[2], 0)

    def test_sayimlar(self):
        s = [satir(["diz"], ["diz", "kalca"]), satir(["omuz"], []), satir([], ["diz"]), satir([], []), satir(["diz"], ["kalca"])]
        self.assertEqual(o.eklem_sayimi(s), (1, 3, 2))
        self.assertEqual(o.kayit_sayimi(s), (2, 1, 1))   # yanlis eklem de "hata var" sayilir

    def test_guven_araligi(self):
        self.assertIsNone(o.guven_araligi([satir(["a"], ["a"])], o.eklem_sayimi))
        alt, ust = o.guven_araligi([satir(["a"], ["a"])] * 6 + [satir(["a"], ["b"])] * 4, o.eklem_sayimi)
        self.assertLess(alt, 0.6)
        self.assertGreater(ust, 0.6)

    def test_rapor(self):
        ortak = {"ortam": "normal", "poz_adi": "v poz 1", "poz_yok_oran": 0.0, "gecerli": True}
        s = [{**satir(["diz"], ["diz"]), "ilk": "diz", **ortak}, {**satir([], []), "ilk": None, **ortak},
             {**satir(["omuz"], []), "ilk": None, **ortak, "gecerli": False}]
        m = o.sonuc_metni({"lite": {"satirlar": s, "sureler": [20, 20]}})
        self.assertIn("**1,00**", m)
        self.assertIn("**sağlandı**", m)
        self.assertIn("1 kayıt kadraj yüzünden ölçülemedi", m)
        self.assertIn("| lite | 20 | 20 | 50 | 1,00 |", m)

    def test_rapor_kayitsiz(self):
        self.assertIn("Ölçülebilen kayıt yok", o.sonuc_metni({"lite": {"satirlar": [], "sureler": []}}))


class PlanTesti(unittest.TestCase):
    def test_plan(self):
        plan = kayit_al.plan_yap(PROFIL, "v.mp4", "K01", "normal")
        self.assertEqual(len(plan), 5)                         # kisa ikinci poz atlanir
        self.assertEqual([p["hatali_eklemler"] for p in plan[:2]], ["", ""])
        self.assertEqual(len({p["hatali_eklemler"] for p in plan[2:]}), 3)
        self.assertEqual(plan, kayit_al.plan_yap(PROFIL, "v.mp4", "K01", "normal"))
        self.assertEqual(len({p["dosya"] for p in plan}), 5)

    def test_yonerge_hedeften_uzaklastirir(self):
        self.assertEqual(kayit_al.hata_yonergesi(HEDEFLER[0]), "Sağ dirseğini daha fazla bük")
        self.assertEqual(kayit_al.hata_yonergesi(HEDEFLER[3]), "Gövdeni daha fazla eğ")

    def test_etiket_bir_kez_yazilir(self):
        with tempfile.TemporaryDirectory() as d:
            yol = os.path.join(d, "etiketler.csv")
            plan = kayit_al.plan_yap(PROFIL, "v.mp4", "K01", "normal")
            kayit_al.etiketleri_yaz(yol, plan)
            kayit_al.etiketleri_yaz(yol, plan + kayit_al.plan_yap(PROFIL, "v.mp4", "K02", "normal"))
            e = o.etiketleri_oku(yol)
            self.assertEqual(len(e), 10)
            self.assertEqual((e[0]["hatali"], e[2]["hatali"]), (set(), {plan[2]["hatali_eklemler"]}))


if __name__ == "__main__":
    unittest.main()
