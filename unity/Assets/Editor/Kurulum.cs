using System;
using System.IO;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.PackageManager;
using UnityEditor.PackageManager.Requests;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;

/// <summary>Projeyi komut satirindan kurar ve derler; Unity arayuzunde elle ayar yapmak gerekmez.
/// Unity.exe -batchmode -projectPath unity -executeMethod Kurulum.Paketler | Kurulum.Derle</summary>
public static class Kurulum
{
    const string Sahne = "Assets/Ana.unity";
    static AddAndRemoveRequest istek;

    public static void Paketler()
    {
        istek = Client.AddAndRemove(new[] { "com.unity.inputsystem", "com.unity.xr.management", "com.unity.xr.interaction.toolkit" });
        EditorApplication.update += Bekle;
    }

    static void Bekle()
    {
        if (!istek.IsCompleted) return;
        EditorApplication.update -= Bekle;
        Debug.Log("PAKET SONUCU: " + istek.Status + " " + istek.Error?.message);
        EditorApplication.Exit(istek.Status == StatusCode.Success ? 0 : 1);
    }

    static void Ayarlar()
    {
        PlayerSettings.companyName = "Yoga Kocu";
        PlayerSettings.productName = "Yoga Koçu 3B";
        var a = NamedBuildTarget.Android;
        PlayerSettings.SetApplicationIdentifier(a, "com.yogakocu.unity");
        PlayerSettings.SetScriptingBackend(a, ScriptingImplementation.IL2CPP);
        PlayerSettings.Android.targetArchitectures = AndroidArchitecture.ARM64;
        PlayerSettings.Android.minSdkVersion = (AndroidSdkVersions)31;        // rapor B.2.5: API 31+
        PlayerSettings.Android.targetSdkVersion = (AndroidSdkVersions)34;     // Beam Pro: Android 14
        PlayerSettings.SetUseDefaultGraphicsAPIs(BuildTarget.Android, false);
        PlayerSettings.SetGraphicsAPIs(BuildTarget.Android, new[] { GraphicsDeviceType.OpenGLES3 });
        PlayerSettings.defaultInterfaceOrientation = UIOrientation.Portrait;  // XREAL belgesi
        PlayerSettings.insecureHttpOption = InsecureHttpOption.AlwaysAllowed; // koc sunucusu yerel agda http
        QualitySettings.vSyncCount = 0;
    }

    /// <summary>Koddan kurulan sahnenin kullandigi sekil ve malzemeler; Resources'ta olanlar derlemede elenmez.</summary>
    static void Kaynaklar()
    {
        const string k = "Assets/Resources/";
        Directory.CreateDirectory(k);
        AssetDatabase.Refresh();
        foreach (var (ad, tur) in new[] { ("Kure", PrimitiveType.Sphere), ("Silindir", PrimitiveType.Cylinder), ("Dortgen", PrimitiveType.Quad) })
        {
            if (File.Exists(k + ad + ".asset")) continue;
            var g = GameObject.CreatePrimitive(tur);
            AssetDatabase.CreateAsset(UnityEngine.Object.Instantiate(g.GetComponent<MeshFilter>().sharedMesh), k + ad + ".asset");
            UnityEngine.Object.DestroyImmediate(g);
        }
        foreach (var (ad, golge) in new[] { ("Govde", "Legacy Shaders/Diffuse"), ("Video", "Unlit/Texture"), ("Duz", "Unlit/Color") })
            if (!File.Exists(k + ad + ".mat")) AssetDatabase.CreateAsset(new Material(Shader.Find(golge)), k + ad + ".mat");
        AssetDatabase.SaveAssets();
    }

    public static void Derle()
    {
        Sina();
        Ayarlar();
        XrAyari.Uygula();
        Kaynaklar();
        EditorSceneManager.SaveScene(EditorSceneManager.NewScene(NewSceneSetup.EmptyScene), Sahne);
        Directory.CreateDirectory("Derleme");
        var r = BuildPipeline.BuildPlayer(new[] { Sahne }, "Derleme/YogaKocu3B.apk", BuildTarget.Android, BuildOptions.None);
        Debug.Log($"DERLEME SONUCU: {r.summary.result} {r.summary.totalSize / 1048576} MB, hata {r.summary.totalErrors}");
        EditorApplication.Exit(r.summary.result == UnityEditor.Build.Reporting.BuildResult.Succeeded ? 0 : 1);
    }

    /// <summary>Aci hesabinin sinamasi: hata varsa derleme durur.</summary>
    public static void Sina()
    {
        void Bekle(Quaternion bas, Quaternion sifir, Vector3 beklenen, string ad)
        {
            var a = BasYonu.Acilar(bas, sifir);
            if ((a - beklenen).magnitude > 0.1f) throw new Exception($"SINAMA HATASI {ad}: {a} beklenen {beklenen}");
        }
        var duz = Quaternion.identity;
        Bekle(duz, duz, Vector3.zero, "duz");
        Bekle(Quaternion.Euler(30, 0, 0), duz, new Vector3(-30, 0, 0), "asagi");     // Unity'de +x donusu asagi bakar
        Bekle(Quaternion.Euler(0, 40, 0), duz, new Vector3(0, 40, 0), "saga");
        Bekle(Quaternion.Euler(0, 0, -20), duz, new Vector3(0, 0, 20), "saga yatik");
        Bekle(Quaternion.Euler(0, -170, 0), Quaternion.Euler(0, 170, 0), new Vector3(0, 20, 0), "180 gecisi");
        Bekle(Quaternion.Euler(20, 90, 0), Quaternion.Euler(10, 90, 0), new Vector3(-20, 0, 0), "sifir yalniz yatay");
        void Esit(bool dogru, string ad) { if (!dogru) throw new Exception("SINAMA HATASI " + ad); }
        Esit(Iskelet3B.HataliNoktalar(new[] { "sag_diz", "yok" }, false).SetEquals(new[] { 26 }), "hatali nokta");
        Esit(Iskelet3B.HataliNoktalar(new[] { "sag_diz", "sol_omuz", "bas" }, true).SetEquals(new[] { 25, 12, 0 }), "ayna");
        var n = new float[99]; n[1] = -1; n[4] = 1;                 // nokta 0 yukarida (y asagi dogru artar)
        var y = Iskelet3B.Yerlestir(n, 0.8f);
        Esit(Mathf.Abs(y[0].y - 0.4f) < 1e-4f && Mathf.Abs(y[1].y + 0.4f) < 1e-4f, "yerlestirme");
        var g = new float[99]; g[0] = -1; g[2] = -1; g[3] = 1; g[5] = 1;   // capraz uzanan: donunce de kutuda kalmali
        Esit(Mathf.Abs(new Vector2(Iskelet3B.Yerlestir(g, 0.8f)[0].x, Iskelet3B.Yerlestir(g, 0.8f)[0].z).magnitude - 0.4f) < 1e-3f, "donus kutusu");
        var p = JsonUtility.FromJson<Iskeletler>("{\"pozlar\":[{\"bitis_sn\":2,\"noktalar\":[1,2.5],\"bas\":null},{\"bitis_sn\":5,\"noktalar\":null}]}").pozlar;
        Esit(p[0].noktalar[1] == 2.5f && KocUygulamasi.PozSec(p, 1) == 0 && KocUygulamasi.PozSec(p, 2) == 1 && KocUygulamasi.PozSec(p, 9) == -1, "poz secimi");
        var v = JsonUtility.FromJson<Durum>("{\"mesaj\":\"Başını kaldır\",\"noktalar\":[[0.1,0.2]],\"kumandalar\":[{\"no\":3,\"komut\":\"oynat\"}]}");
        Esit(v.mesaj == "Başını kaldır" && v.kontrol && v.video_surum == -1 && v.kumandalar[0].komut == "oynat", "durum okuma");
        Esit(Cizim.Sar("bir iki üç", 7) == "bir iki\nüç", "satir bolme");
        Debug.Log("SINAMA TAMAM: " + BasYonu.Metin(new Vector3(-12, 1, 5)).Replace("\n", " | "));
    }
}
