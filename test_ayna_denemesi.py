"""Ayna denemesi hesaplari (T17). Model ve video gerekmez."""
import unittest

from ayna_denemesi import ACILAR, farklar, metin, ozetle


def kayit(n=10, **degisen):
    return [{"ham": {**{ad: 100.0 for ad in ACILAR}, **degisen}} for _ in range(n)]


class AynaDenemesiTesti(unittest.TestCase):
    def test_bas_ve_son_atilir_kisi_orani(self):
        bos = [{"ham": None}]
        o = ozetle(bos * 2 + kayit(3) + bos * 3 + bos * 2)
        self.assertEqual((o["kare"], o["kisi"], o["tam"]), (6, 0.5, 0.5))

    def test_gorunmeyen_eklem_karsilastirilmaz(self):
        f = farklar(ozetle(kayit(sag_diz=None, sol_diz=110.0)), ozetle(kayit()))
        self.assertNotIn("sag_diz", f)
        self.assertEqual(f["sol_diz"], 10)

    def test_metin(self):
        s = {"dag": {"ayna": ozetle(kayit(sol_diz=130.0)), "dis": ozetle(kayit())}}
        m = metin(s)
        self.assertIn("9/9 açının 8 tanesi", m)
        self.assertIn("en büyük 30,0°", m)
        s["dag"]["dis"] = None
        self.assertIn("doğruluğu ölçülmedi", metin(s))

    def test_kisi_hic_yok(self):
        o = ozetle([{"ham": None}] * 10)
        self.assertEqual(o["kisi"], 0)
        self.assertIn("karşılaştırılamadı", metin({"dag": {"ayna": o, "dis": ozetle(kayit())}}))
        self.assertEqual(ozetle([])["kisi"], 0)


if __name__ == "__main__":
    unittest.main()
