using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using UnityEngine;
using UnityEngine.Networking;
using UnityEngine.Video;
using UnityEngine.XR;

/// <summary>
/// Gozluk uygulamasi (T14, T15): kocu agda bulur, egitim videosunu, mesaji ve 3B referans iskeleti gosterir,
/// bas egimini koca bildirir. Kurallar istemci/index.html ile aynidir: video her pozda durur, poz bitince ya da
/// sure dolunca surer. Hicbir yere dokunmak gerekmez.
/// </summary>
public class KocUygulamasi : MonoBehaviour
{
    const float Uzaklik = 3f, Genislik = 2.5f;         // gorunen alan: 3 m ileride 2,5 x 1,4 m
    const float SorguSn = 0.25f, BitisGosterSn = 2.5f, SesTekrarSn = 6f;
    const int KopmaEsigi = 5, YenidenAramaEsigi = 16;
    static readonly HashSet<string> SessizMesajlar = new HashSet<string> { "Poz atlandı", "Kameranın karşısına geç" };
    static readonly CultureInfo Nokta = CultureInfo.InvariantCulture;

    static readonly Color KoyuGri = new Color(0.16f, 0.16f, 0.18f), Turuncu = new Color(0.78f, 0.35f, 0f),
                          KoyuYesil = new Color(0.05f, 0.45f, 0.18f), KoyuKirmizi = new Color(0.62f, 0.1f, 0.1f);

    Camera kamera;
    BasOkuyucu basOkuyucu;
    Iskelet3B iskelet;
    VideoPlayer video;
    MeshRenderer videoYuzeyi, serit;
    TextMesh mesaj, altBilgi, pozEtiketi, orta, tani;
    Ses ses;

    string adres, kimlik;
    Durum durum = new Durum();
    PozZamani[] pozlar = Array.Empty<PozZamani>();
    PozIskeleti[] iskeletler = Array.Empty<PozIskeleti>();
    int videoSurum = -1, sonKumanda = -1, hata, sarma, gosterilenPoz = -1;
    bool karsilama = true, oynasin, bitti, koptu;
    double enIleri;                                   // bildirilen an geri gitmesin
    double oncekiAn;                                  // onceki karedeki an: sicrama denetimi
    double? sarilan;                                  // sarma surerken bildirilecek an
    readonly HashSet<int> durulanPozlar = new HashSet<int>();
    int bekleyen = -1;                                // videonun durdugu poz
    float beklemeSonu, devamAni = -1, sonDeneme, sonOkuma = -100, sonIskeletSorgusu = -100;
    string sonOkunan = "";

    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
    static void Baslat() => new GameObject("YogaKocu").AddComponent<KocUygulamasi>();

    void Start()
    {
        Screen.sleepTimeout = SleepTimeout.NeverSleep;
        kimlik = "unity" + Guid.NewGuid().ToString("N").Substring(0, 12);
        SahneyiKur();
        ses = new Ses();
        StartCoroutine(Dongu());
    }

    void OnDestroy() => ses?.Kapat();

    void SahneyiKur()
    {
        kamera = new GameObject("Kamera") { tag = "MainCamera" }.AddComponent<Camera>();
        kamera.gameObject.AddComponent<AudioListener>();
        kamera.clearFlags = CameraClearFlags.SolidColor;
        kamera.backgroundColor = Color.black;          // gozlukte siyah = saydam
        kamera.nearClipPlane = 0.1f;
        var isik = new GameObject("Isik").AddComponent<Light>();
        isik.type = LightType.Directional;
        isik.transform.SetParent(kamera.transform, false);
        isik.transform.localRotation = Quaternion.Euler(35, -25, 0);
        RenderSettings.ambientMode = UnityEngine.Rendering.AmbientMode.Flat;
        RenderSettings.ambientLight = new Color(0.45f, 0.45f, 0.45f);

        basOkuyucu = gameObject.AddComponent<BasOkuyucu>();
        basOkuyucu.Kamera = kamera.transform;

        // Her sey bakisla birlikte hareket eder: kisi yere egilirken de videoyu gorur.
        var ekran = new GameObject("Ekran").transform;
        ekran.SetParent(kamera.transform, false);
        ekran.localPosition = new Vector3(0, 0, Uzaklik);

        videoYuzeyi = Cizim.Sekil("Dortgen", "Video", ekran);
        videoYuzeyi.transform.localPosition = new Vector3(-0.41f, 0, 0);
        videoYuzeyi.transform.localScale = new Vector3(1.66f, 0.934f, 1);
        video = videoYuzeyi.gameObject.AddComponent<VideoPlayer>();
        video.playOnAwake = false;
        video.waitForFirstFrame = true;
        video.skipOnDrop = false;                      // takilinca ileri sicrayip poz atlamasin
        video.renderMode = VideoRenderMode.MaterialOverride;
        video.targetMaterialRenderer = videoYuzeyi;
        video.targetMaterialProperty = "_MainTex";
        video.loopPointReached += _ => { bitti = true; oynasin = false; };
        video.seekCompleted += _ => sarilan = null;
        video.errorReceived += (_, h) => { Debug.LogWarning("VIDEO HATASI: " + h); sonDeneme = Time.time; };

        iskelet = new GameObject("Iskelet").AddComponent<Iskelet3B>();
        iskelet.transform.SetParent(ekran, false);
        iskelet.transform.localPosition = new Vector3(0.85f, 0, 0);

        serit = Cizim.Sekil("Dortgen", "Duz", ekran);
        serit.transform.localPosition = new Vector3(0, 0.6f, 0.01f);
        serit.transform.localScale = new Vector3(Genislik, 0.17f, 1);
        mesaj = Cizim.Yazi("", ekran, new Vector3(0, 0.6f, 0), 0.1f, Color.white);
        altBilgi = Cizim.Yazi("", ekran, new Vector3(-0.41f, -0.55f, 0), 0.07f, Color.white);
        pozEtiketi = Cizim.Yazi("", ekran, new Vector3(0.85f, -0.55f, 0), 0.07f, Color.white);
        orta = Cizim.Yazi("", ekran, Vector3.zero, 0.11f, Color.white);
        tani = Cizim.Yazi("", ekran, new Vector3(0, -0.58f, 0), 0.06f, Color.gray);
    }

    // ------------------------------------------------------------------ koc baglantisi
    IEnumerator Dongu()
    {
        while (true)
        {
            if (adres == null) { yield return KocuBul(); continue; }
            float basla = Time.realtimeSinceStartup;
            string yanit = null;
            yield return Al(adres, Sorgu(), 2, y => yanit = y);
            if (yanit == null) Koptu();
            else
            {
                hata = 0;
                if (koptu) { koptu = false; Oku("Bağlantı yeniden kuruldu", true); }
                try { durum = JsonUtility.FromJson<Durum>(yanit); DurumuIsle(); }
                catch (ArgumentException e) { Debug.LogWarning("Bozuk yanit: " + e.Message); }
                if (pozlar.Length == 0)
                    yield return Al(adres, "/profil", 3, y => { if (y != null) pozlar = JsonUtility.FromJson<Profil>(y).pozlar; });
                if (iskeletler.Length == 0 && Time.time - sonIskeletSorgusu > 2)      // koc iskeleti arka planda hazirliyor olabilir
                {
                    sonIskeletSorgusu = Time.time;
                    yield return Al(adres, "/iskelet3b", 3, y => { if (y != null) iskeletler = JsonUtility.FromJson<Iskeletler>(y).pozlar; });
                }
            }
            yield return new WaitForSecondsRealtime(Mathf.Max(0.02f, SorguSn - (Time.realtimeSinceStartup - basla)));
        }
    }

    IEnumerator KocuBul()
    {
        var adaylar = new List<string>();
        string son = PlayerPrefs.GetString("koc", "");
        if (son != "") adaylar.Add(son);
        for (int tur = 0; tur < 2; tur++)
        {
            foreach (var a in adaylar)
            {
                string yanit = null;
                yield return Al(a, "/durum", 2, y => yanit = y);
                if (yanit == null || !yanit.Contains("\"hedef_sn\"")) continue;      // koca ozgu alan
                adres = a;
                PlayerPrefs.SetString("koc", a);
                PlayerPrefs.Save();
                Debug.Log("KOC BULUNDU: " + a);
                yield break;
            }
            if (tur == 1) break;
            var arama = KocBulucu.AcikAdresler();
            while (!arama.IsCompleted) yield return null;
            adaylar = arama.Status == System.Threading.Tasks.TaskStatus.RanToCompletion ? arama.Result : new List<string>();
        }
        yield return new WaitForSecondsRealtime(1);
    }

    static IEnumerator Al(string sunucu, string yol, int zamanAsimi, Action<string> bitince)
    {
        using (var i = UnityWebRequest.Get("http://" + sunucu + yol))
        {
            i.timeout = zamanAsimi;
            yield return i.SendWebRequest();
            bitince(i.result == UnityWebRequest.Result.Success ? i.downloadHandler.text : null);
        }
    }

    string Sorgu()
    {
        string s = "/durum?t=" + Simdi.ToString("0.00", Nokta) + "&oynuyor=" + (video.isPlaying ? 1 : 0) + "&istemci=" + kimlik +
                   "&karsilama=" + (karsilama ? 1 : 0) + "&bitti=" + (bitti ? 1 : 0) + "&sarma=" + sarma + "&ses=" + (ses.Hazir ? 1 : 0);
        if (videoSurum >= 0) s += "&video=" + videoSurum;
        if (sonKumanda >= 0) s += "&kumanda=" + sonKumanda;
        if (bekleyen >= 0) s += "&kalan=" + Mathf.Max(0, beklemeSonu - Time.time).ToString("0.0", Nokta);
        if (basOkuyucu.Acilar is Vector3 b) s += "&bas=" + b.x.ToString("0.0", Nokta);
        return s;
    }

    void Koptu()
    {
        hata++;
        if (hata >= KopmaEsigi && !koptu) { koptu = true; Oku("Bağlantı koptu", true); }
        if (hata >= YenidenAramaEsigi) { hata = 0; adres = null; }          // bilgisayarin adresi degismis olabilir
    }

    void DurumuIsle()
    {
        if (durum.video_surum >= 0 && durum.video_surum != videoSurum)
        {
            videoSurum = durum.video_surum;                                 // ilk baglanti ya da video degisti
            sonKumanda = durum.kumanda_no;
            VideoyuYukle();
            return;
        }
        foreach (var k in durum.kumandalar) KumandaUygula(k);
        sonKumanda = durum.kumanda_no;
        bool sessiz = SessizMesajlar.Contains(durum.mesaj);
        Oku(sessiz ? "" : durum.mesaj, durum.durum == "duzeltme" || durum.durum == "kadraj_kontrolu");
        if (bekleyen >= 0 && devamAni < 0 && durum.durum == "bitis" && durum.poz.EndsWith("#" + (pozlar[bekleyen].sira + 1)))
            devamAni = Time.time + BitisGosterSn;                           // puan mesaji gorunsun, sonra video surer
    }

    void KumandaUygula(Kumanda k)
    {
        bekleyen = -1;
        switch (k.komut)
        {
            case "karsila": Duraklat(); SarVideo(0); karsilama = true; return;
            case "duraklat": Duraklat(); return;
            case "git": SarVideo(k.t); return;
            case "poz": SarVideo(k.t + 0.05); Oynat(); return;
            case "oynat": Oynat(); return;
        }
    }

    // ------------------------------------------------------------------ video
    // Takilan videoda video.time geri oynayabiliyor; geri giden an biten pozu yeniden baslatirdi. Geri yalniz sararak gidilir.
    double Simdi => sarilan ?? (video.isPrepared ? enIleri = Math.Max(enIleri, video.time) : 0);

    void VideoyuYukle()
    {
        bekleyen = -1;
        durulanPozlar.Clear();
        pozlar = Array.Empty<PozZamani>();
        iskeletler = Array.Empty<PozIskeleti>();
        sonIskeletSorgusu = -100;
        oynasin = bitti = false;
        karsilama = true;
        sarilan = null;
        oncekiAn = enIleri = 0;
        video.Stop();
        video.url = "http://" + adres + "/video?s=" + videoSurum;
        video.Prepare();
    }

    void Oynat()
    {
        karsilama = false;
        oynasin = true;
        if (bitti) SarVideo(0);
        sonDeneme = Time.time;
        video.Play();
    }

    void Duraklat() { oynasin = false; video.Pause(); }

    void SarVideo(double t)
    {
        sarma++;
        bitti = false;
        foreach (var p in pozlar) if (p.bitis_sn > t) durulanPozlar.Remove(p.sira);
        if (!video.isPrepared) return;
        if (video.length > 0) t = Math.Min(t, video.length);
        sarilan = oncekiAn = enIleri = t;
        video.time = t;
    }

    /// <summary>Su an yapilan ya da siradaki poz; hepsi bittiyse -1.</summary>
    public static int PozSec(PozIskeleti[] pozlar, double t)
    {
        for (int i = 0; i < pozlar.Length; i++) if (t < pozlar[i].bitis_sn) return i;
        return -1;
    }

    void PozdaDur()
    {
        if (bekleyen >= 0)
        {
            if (Time.time >= beklemeSonu || devamAni >= 0 && Time.time >= devamAni) { bekleyen = -1; Oynat(); }
            return;
        }
        if (!video.isPlaying || !durum.kontrol) return;
        double t = Simdi;
        for (int i = 0; i < pozlar.Length; i++)
        {
            var p = pozlar[i];
            float orta = (p.baslangic_sn + p.bitis_sn) / 2;
            if (durulanPozlar.Contains(p.sira) || t < orta) continue;
            if (t >= p.bitis_sn)
            {
                if (oncekiAn >= orta) continue;
                Debug.Log("VIDEO SICRADI: poz " + p.sira);             // takilan video pozun ustunden atladi: geri don
                SarVideo(orta);
                return;
            }
            durulanPozlar.Add(p.sira);
            Duraklat();
            bekleyen = i;
            beklemeSonu = Time.time + p.taninan_sn;
            devamAni = -1;
            return;
        }
        oncekiAn = t;
    }

    // ------------------------------------------------------------------ ekran
    void Update()
    {
        if (!XRSettings.isDeviceActive)      // gozluk yokken (emulator) tum ekran gorunsun
            kamera.fieldOfView = 2 * Mathf.Rad2Deg * Mathf.Atan(Mathf.Max(0.72f, Genislik / 2 / kamera.aspect) / Uzaklik);
        if (oynasin && !video.isPlaying && !bitti && Time.time - sonDeneme > 2)   // beklenmedik durma
        {
            sonDeneme = Time.time;
            if (!video.isPrepared) video.Prepare();
            video.Play();
        }
        PozdaDur();

        bool ariyor = adres == null;
        bool ders = !ariyor && !karsilama;
        basOkuyucu.IsaretleriGoster(ariyor);
        videoYuzeyi.enabled = ders && video.isPrepared;
        bool dogru = durum.durum == "tutus";
        string ust = durum.mesaj;
        if (dogru) ust = ust == "" ? "Doğru" : ust.Length == 1 ? "Doğru  " + ust : ust;
        if (!durum.kontrol) ust = "Koç başka bir cihazı takip ediyor";
        if (koptu) ust = "Bağlantı koptu, yeniden bağlanılıyor…";
        mesaj.text = ders || koptu && !ariyor ? ust : "";
        serit.enabled = mesaj.text != "";
        serit.material.color = koptu ? Turuncu : dogru || durum.durum == "bitis" ? KoyuYesil : durum.durum == "duzeltme" ? KoyuKirmizi : KoyuGri;
        orta.text = ariyor ? "Koç aranıyor…\nBilgisayarda koç açık ve\naynı Wi-Fi'da olmalı"
                  : ders ? "" : "Hoş geldiniz\n\n" + Cizim.Sar("Eğitmenin yaptığı hareketleri siz de yapın. Hiçbir yere dokunmanız gerekmez.", 38)
                                + "\n\n" + Cizim.Sar(durum.mesaj, 38);
        tani.text = ders ? "" : basOkuyucu.Tani();
        altBilgi.text = ders && durum.poz != "" ? $"Tutuş {durum.tutus_sn.ToString("0.0", Nokta)}/{durum.hedef_sn.ToString("0.0", Nokta)} sn  ·  Puan {durum.puan}" +
            (bekleyen >= 0 ? $"  ·  Kalan {Mathf.Max(0, Mathf.CeilToInt(beklemeSonu - Time.time))} sn" : "") : "";

        int poz = ders ? PozSec(iskeletler, Simdi) : -1;
        if (poz != gosterilenPoz)
        {
            gosterilenPoz = poz;
            iskelet.PozGoster(poz < 0 ? null : iskeletler[poz].noktalar);
        }
        pozEtiketi.text = poz < 0 ? "" : (Simdi < iskeletler[poz].baslangic_sn ? "Sıradaki: Poz " : "Poz ") + (poz + 1);
        iskelet.Renklendir(durum.hatali_eklemler, durum.ayna, dogru);
    }

    void Oku(string metin, bool tekrarla)
    {
        if (string.IsNullOrEmpty(metin)) { sonOkunan = ""; return; }
        if (!ses.Hazir || !durum.kontrol || durum.ses_bilgisayar) return;
        if (metin == sonOkunan && (!tekrarla || Time.time - sonOkuma < SesTekrarSn)) return;
        sonOkunan = metin;
        sonOkuma = Time.time;
        ses.Konus(metin);
    }
}
