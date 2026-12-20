using System.Collections.Generic;
using Unity.XR.XREAL;
using UnityEngine;
using UnityEngine.XR;

/// <summary>Gozlugun bas yonunu okur ve kamerayi dondurur (IG-15). Koc aranirken odadaki sabit yon
/// isaretlerini gosterir: bas donunce isaretler yerinde kaliyorsa bas takibi (3DoF) calisiyordur.</summary>
public class BasOkuyucu : MonoBehaviour
{
    public Transform Kamera;
    /// <summary>Derece: x yukari(+), y saga(+), z saga yatik(+). Veri yoksa null.</summary>
    public Vector3? Acilar { get; private set; }

    readonly List<InputDevice> cihazlar = new List<InputDevice>();
    readonly List<GameObject> isaretler = new List<GameObject>();
    Quaternion sifir;
    bool sifirAlindi;

    void Awake()
    {
        foreach (var (ad, aci) in new[] { ("ÖN", 0f), ("SAĞ", 90f), ("ARKA", 180f), ("SOL", -90f) })
        {
            var t = Cizim.Yazi(ad, null, Quaternion.Euler(0, aci, 0) * new Vector3(0, 0.75f, 4f), 0.2f, Color.green);
            t.transform.rotation = Quaternion.Euler(0, aci, 0);
            isaretler.Add(t.gameObject);
        }
    }

    public void IsaretleriGoster(bool goster)
    {
        foreach (var i in isaretler) if (i.activeSelf != goster) i.SetActive(goster);
    }

    void Update()
    {
        InputDevices.GetDevicesAtXRNode(XRNode.CenterEye, cihazlar);
        if (cihazlar.Count == 0) InputDevices.GetDevicesAtXRNode(XRNode.Head, cihazlar);
        Quaternion bas = Quaternion.identity;
        if (cihazlar.Count == 0 || !(cihazlar[0].TryGetFeatureValue(CommonUsages.centerEyeRotation, out bas)
                                     || cihazlar[0].TryGetFeatureValue(CommonUsages.deviceRotation, out bas)))
        {
            Acilar = null;
            return;
        }
        Kamera.localRotation = bas;
        bool dokunuldu = UnityEngine.InputSystem.Touchscreen.current?.primaryTouch.press.wasPressedThisFrame ?? false;
        if (!sifirAlindi || dokunuldu) { sifir = bas; sifirAlindi = true; }
        Acilar = BasYonu.Acilar(bas, sifir);
    }

    /// <summary>Kurulumu yapan kisi icin: bas yonu ve SDK'nin gordugu cihaz.</summary>
    public string Tani()
    {
        if (Acilar == null) return "Baş yönü verisi yok";
        var t = XREALPlugin.GetDeviceType();
        string cihaz = t == XREALDeviceType.XREAL_DEVICE_TYPE_XREAL_1S ? "XREAL 1S" : t.ToString();
        return BasYonu.Metin(Acilar.Value).Replace("\n", "  ·  ") + "\n" + cihaz + ", " + XREALPlugin.GetTrackingType();
    }
}
