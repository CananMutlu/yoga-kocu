using System;

// Koc sunucusunun JSON yanitlari (rapor C.2-iii). Tanimlanmayan alanlar yok sayilir.

[Serializable] public class Durum
{
    public string poz = "", durum = "", mesaj = "";
    public int sira, toplam_hata, puan;
    public string[] hatali_eklemler = Array.Empty<string>();
    public float tutus_sn, hedef_sn;
    public bool kontrol = true, ses_bilgisayar, ayna;
    public int video_surum = -1, kumanda_no;
    public Kumanda[] kumandalar = Array.Empty<Kumanda>();
}

[Serializable] public class Kumanda { public int no; public string komut = ""; public float t; public int sira; }

[Serializable] public class PozZamani { public int sira; public float baslangic_sn, bitis_sn, taninan_sn; }
[Serializable] public class Profil { public PozZamani[] pozlar = Array.Empty<PozZamani>(); }

[Serializable] public class PozIskeleti { public float baslangic_sn, bitis_sn; public float[] noktalar; }
[Serializable] public class Iskeletler { public PozIskeleti[] pozlar = Array.Empty<PozIskeleti>(); }
