using System.IO;
using UnityEditor.Android;

/// <summary>XREAL SDK 3.1.0'daki nr_loader ve nr_common ayni ad alanini (nrsdk.pack) kullanir; yeni Android derleme
/// araci (AGP 9) bunu varsayilan olarak reddeder. Denetim eski surumlerdeki haline alinir, SDK degistirilmez.</summary>
class GradleAyari : IPostGenerateGradleAndroidProject
{
    const string Satir = "android.uniquePackageNames=false";
    public int callbackOrder => 100;

    public void OnPostGenerateGradleAndroidProject(string yol)
    {
        // Android 11+: baska uygulamanin sesli okuma motorunu gorebilmek icin bildirmek gerekir (IG-11)
        string manifest = Path.Combine(yol, "src", "main", "AndroidManifest.xml");
        string m = File.ReadAllText(manifest);
        // VideoPlayer, insecureHttpOption ayarina ragmen koc adresindeki (yerel ag, http) videoyu bu izin olmadan acmiyor
        if (!m.Contains("usesCleartextTraffic")) m = m.Replace("<application", "<application android:usesCleartextTraffic=\"true\"");
        if (!m.Contains("TTS_SERVICE"))
            File.WriteAllText(manifest, m.Replace("</manifest>",
                "  <queries><intent><action android:name=\"android.intent.action.TTS_SERVICE\" /></intent></queries>\n</manifest>"));

        string dosya = Path.Combine(yol, "..", "gradle.properties");
        string icerik = File.ReadAllText(dosya);
        if (!icerik.Contains(Satir)) File.WriteAllText(dosya, icerik.TrimEnd() + "\n" + Satir + "\n");
    }
}
