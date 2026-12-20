using System;
using System.Collections.Generic;
using UnityEngine;

/// <summary>Egitmenin 3B referans iskeleti; duzeltilecek eklem kirmizi (IG-14).</summary>
public class Iskelet3B : MonoBehaviour
{
    static readonly int[,] Kemikler = { {11,12},{11,13},{13,15},{12,14},{14,16},{11,23},{12,24},{23,24},
                                        {23,25},{25,27},{27,31},{24,26},{26,28},{28,32} };
    static readonly int[] Eklemler = { 11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28 };
    static readonly Dictionary<string, int> EklemNoktasi = new Dictionary<string, int> {
        {"sol_omuz",11},{"sag_omuz",12},{"sol_dirsek",13},{"sag_dirsek",14},{"sol_kalca",23},{"sag_kalca",24},{"sol_diz",25},{"sag_diz",26},
        {"sol_uyluk",25},{"sag_uyluk",26} };
    static readonly Color Duz = new Color(0.82f, 0.88f, 0.95f), Yesil = new Color(0.24f, 0.86f, 0.42f), Kirmizi = new Color(1f, 0.2f, 0.2f);

    const float Boy = 0.72f;            // iskeletin sigacagi kutu (metre)
    const float DonusAcisi = 35f;       // derinlik gorulsun diye iskelet yavasca saga sola doner
    readonly Vector3[] simdi = new Vector3[33], hedef = new Vector3[33];
    MeshRenderer[] kemik, eklem;
    MeshRenderer bas, burun, boyun;
    Transform govde;
    bool dolu;

    void Awake()
    {
        govde = new GameObject("Govde").transform;
        govde.SetParent(transform, false);
        kemik = new MeshRenderer[Kemikler.GetLength(0)];
        for (int i = 0; i < kemik.Length; i++) kemik[i] = Cizim.Sekil("Silindir", "Govde", govde);
        eklem = new MeshRenderer[Eklemler.Length];
        for (int i = 0; i < eklem.Length; i++) eklem[i] = Cizim.Sekil("Kure", "Govde", govde);
        bas = Cizim.Sekil("Kure", "Govde", govde);
        burun = Cizim.Sekil("Kure", "Govde", govde);
        boyun = Cizim.Sekil("Silindir", "Govde", govde);
        govde.gameObject.SetActive(false);
    }

    /// <summary>MediaPipe noktalarini (x saga, y asagi, z uzaga) Unity eksenine cevirir, ortalar ve kutuya sigdirir.</summary>
    public static Vector3[] Yerlestir(float[] n, float boy)
    {
        var p = new Vector3[33];
        for (int i = 0; i < 33; i++) p[i] = new Vector3(n[3 * i], -n[3 * i + 1], n[3 * i + 2]);
        var kutu = new Bounds(p[0], Vector3.zero);
        foreach (var q in p) kutu.Encapsulate(q);
        float yaricap = 0.005f;                 // kendi ekseninde donerken de kutudan tasmasin
        foreach (var q in p) yaricap = Mathf.Max(yaricap, new Vector2(q.x - kutu.center.x, q.z - kutu.center.z).magnitude);
        float olcek = boy / Mathf.Max(kutu.size.y, 2 * yaricap);
        for (int i = 0; i < 33; i++) p[i] = (p[i] - kutu.center) * olcek;
        return p;
    }

    /// <summary>Kirmizi gosterilecek noktalar. ayna: kullanici egitmeni ayna gibi taklit ediyor; onun sag kolu
    /// egitmenin sol kolunun karsiligidir, iskelet ise videodaki gibi durur.</summary>
    public static HashSet<int> HataliNoktalar(IEnumerable<string> hatalilar, bool ayna)
    {
        var s = new HashSet<int>();
        foreach (var ad in hatalilar ?? Array.Empty<string>())
        {
            if (ad == "govde_dikligi") s.UnionWith(new[] { 11, 12, 23, 24 });
            else if (ad == "bas") s.Add(0);
            else if (EklemNoktasi.TryGetValue(ad, out int no)) s.Add(ayna ? (no % 2 == 1 ? no + 1 : no - 1) : no);
        }
        return s;
    }

    public void PozGoster(float[] noktalar)
    {
        dolu = noktalar != null && noktalar.Length == 99;
        bool yeni = dolu && !govde.gameObject.activeSelf;
        govde.gameObject.SetActive(dolu);
        if (!dolu) return;
        Yerlestir(noktalar, Boy).CopyTo(hedef, 0);
        if (yeni) hedef.CopyTo(simdi, 0);
    }

    public void Renklendir(string[] hatalilar, bool ayna, bool dogru)
    {
        var h = HataliNoktalar(hatalilar, ayna);
        bool govdeHatali = Array.IndexOf(hatalilar ?? Array.Empty<string>(), "govde_dikligi") >= 0;
        Color normal = dogru ? Yesil : Duz;
        for (int i = 0; i < kemik.Length; i++)
        {
            int a = Kemikler[i, 0], b = Kemikler[i, 1];
            bool govdeKemigi = (a == 11 || a == 12 || a == 23) && (b == 12 || b == 23 || b == 24);
            bool kirmizi = govdeHatali ? govdeKemigi : h.Contains(a) || h.Contains(b);
            kemik[i].material.color = kirmizi ? Kirmizi : normal;
        }
        for (int i = 0; i < eklem.Length; i++)
        {
            bool kirmizi = h.Contains(Eklemler[i]);
            eklem[i].material.color = kirmizi ? Kirmizi : normal;
            eklem[i].transform.localScale = Vector3.one * (kirmizi ? 0.075f : 0.035f);
        }
        bas.material.color = burun.material.color = h.Contains(0) ? Kirmizi : normal;
        boyun.material.color = normal;
    }

    void Update()
    {
        if (!dolu) return;
        float k = 1 - Mathf.Exp(-6 * Time.deltaTime);
        for (int i = 0; i < 33; i++) simdi[i] = Vector3.Lerp(simdi[i], hedef[i], k);
        for (int i = 0; i < kemik.Length; i++) Bagla(kemik[i].transform, simdi[Kemikler[i, 0]], simdi[Kemikler[i, 1]], 0.022f);
        for (int i = 0; i < eklem.Length; i++) eklem[i].transform.localPosition = simdi[Eklemler[i]];
        Vector3 kafa = (simdi[7] + simdi[8]) / 2;
        bas.transform.localPosition = kafa;
        bas.transform.localScale = Vector3.one * 0.1f;
        burun.transform.localPosition = kafa + (simdi[0] - kafa).normalized * 0.055f;   // yuzun baktigi yon
        burun.transform.localScale = Vector3.one * 0.03f;
        Bagla(boyun.transform, (simdi[11] + simdi[12]) / 2, kafa, 0.022f);
        govde.localRotation = Quaternion.Euler(0, DonusAcisi * Mathf.Sin(Time.time * 0.8f), 0);
    }

    static void Bagla(Transform t, Vector3 a, Vector3 b, float kalinlik)
    {
        t.localPosition = (a + b) / 2;
        t.localRotation = Quaternion.FromToRotation(Vector3.up, b - a);
        t.localScale = new Vector3(kalinlik, (b - a).magnitude / 2, kalinlik);    // silindirin boyu 2 birimdir
    }
}
