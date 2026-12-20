using UnityEngine;

/// <summary>Android'in Turkce sesli okumasi (IG-11).</summary>
public class Ses
{
#if UNITY_ANDROID && !UNITY_EDITOR
    readonly AndroidJavaObject motor;
    volatile int durum = -1;            // TextToSpeech.SUCCESS = 0
    bool dilSecildi, turkce;

    class Dinleyici : AndroidJavaProxy
    {
        readonly Ses ses;
        public Dinleyici(Ses s) : base("android.speech.tts.TextToSpeech$OnInitListener") { ses = s; }
        void onInit(int d) { ses.durum = d; }
    }

    public Ses()
    {
        using (var oyuncu = new AndroidJavaClass("com.unity3d.player.UnityPlayer"))
        using (var etkinlik = oyuncu.GetStatic<AndroidJavaObject>("currentActivity"))
        using (var uygulama = etkinlik.Call<AndroidJavaObject>("getApplicationContext"))
            motor = new AndroidJavaObject("android.speech.tts.TextToSpeech", uygulama, new Dinleyici(this));
    }

    public bool Hazir
    {
        get
        {
            if (durum != 0) return false;
            if (!dilSecildi)
            {
                dilSecildi = true;
                using (var dil = new AndroidJavaObject("java.util.Locale", "tr", "TR")) turkce = motor.Call<int>("setLanguage", dil) >= 0;
                Debug.Log("SES: Turkce " + (turkce ? "var" : "yok"));
            }
            return turkce;
        }
    }

    public void Konus(string metin) => motor.Call<int>("speak", metin, 0, null, "koc");   // 0: oncekini kes
    public void Kapat() => motor.Call("shutdown");
#else
    public bool Hazir => false;
    public void Konus(string metin) { }
    public void Kapat() { }
#endif
}
