using UnityEngine;

/// <summary>Sahne koddan kurulur. Malzeme ve sekiller Kurulum.cs'nin Resources'a yazdiklaridir
/// (koddan istenen hazir sekillerin derlemede elenmemesi icin).</summary>
public static class Cizim
{
    public static TextMesh Yazi(string metin, Transform ust, Vector3 yer, float boy, Color renk)
    {
        var t = new GameObject("Yazi").AddComponent<TextMesh>();
        t.transform.SetParent(ust, false);
        t.transform.localPosition = yer;
        t.font = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
        t.GetComponent<MeshRenderer>().sharedMaterial = t.font.material;
        t.fontSize = 64;
        t.characterSize = boy * 10f / 64f;       // boy: satir yuksekligi (metre, yaklasik)
        t.anchor = TextAnchor.MiddleCenter;
        t.alignment = TextAlignment.Center;
        t.color = renk;
        t.text = metin;
        return t;
    }

    public static MeshRenderer Sekil(string sekil, string malzeme, Transform ust)
    {
        var g = new GameObject(sekil);
        g.transform.SetParent(ust, false);
        g.AddComponent<MeshFilter>().sharedMesh = Resources.Load<Mesh>(sekil);
        var r = g.AddComponent<MeshRenderer>();
        r.material = Resources.Load<Material>(malzeme);
        return r;
    }

    /// <summary>Uzun metni kelime sinirindan satirlara boler.</summary>
    public static string Sar(string metin, int enCok)
    {
        var satirlar = new System.Text.StringBuilder();
        int uzunluk = 0;
        foreach (var kelime in (metin ?? "").Split(' '))
        {
            if (uzunluk > 0 && uzunluk + 1 + kelime.Length > enCok) { satirlar.Append('\n'); uzunluk = 0; }
            else if (uzunluk > 0) { satirlar.Append(' '); uzunluk++; }
            satirlar.Append(kelime);
            uzunluk += kelime.Length;
        }
        return satirlar.ToString();
    }
}
