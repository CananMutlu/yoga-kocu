using UnityEngine;

/// <summary>Gozlugun donusunu anlasilir aciya cevirir (IG-15). Hesap sahneden bagimsizdir, editorde sinanir.</summary>
public static class BasYonu
{
    /// <summary>x: yukari (+) / asagi (-), y: saga (+) / sola (-), z: saga yatik (+) / sola yatik (-). Derece.</summary>
    public static Vector3 Acilar(Quaternion bas, Quaternion sifir)
    {
        // "Sifir" yalniz yatay yonu duzeltir: duz ileri bakmak yercekimine gore bellidir, kisiye gore degismez.
        Vector3 on = bas * Vector3.forward, sifirOn = sifir * Vector3.forward;
        float yukari = Mathf.Asin(Mathf.Clamp(on.y, -1f, 1f)) * Mathf.Rad2Deg;
        float saga = Mathf.DeltaAngle(Yatay(sifirOn), Yatay(on));
        Vector3 sag = bas * Vector3.right;
        float yatik = -Mathf.Asin(Mathf.Clamp(sag.y, -1f, 1f)) * Mathf.Rad2Deg;
        return new Vector3(yukari, saga, yatik);
    }

    static float Yatay(Vector3 v) => Mathf.Atan2(v.x, v.z) * Mathf.Rad2Deg;

    public static string Metin(Vector3 a) =>
        $"{Yon(a.x, "yukarı", "aşağı")}\n{Yon(a.y, "sağa", "sola")}\n{Yon(a.z, "sağa yatık", "sola yatık")}";

    static string Yon(float derece, string arti, string eksi)
    {
        int d = Mathf.RoundToInt(Mathf.Abs(derece));
        return d < 3 ? $"{arti}/{eksi}: düz" : $"{(derece > 0 ? arti : eksi)} {d}°";
    }
}
