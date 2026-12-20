"""Beam Pro uygulamasini derler: python android/derle.py  ->  android/YogaKocu.apk

Yalniz Android Studio ile gelen araclar kullanilir (aapt2, javac, d8, apksigner); internetten bir sey
indirilmez, Gradle gerekmez. Imza bu bilgisayarin Android hata ayiklama anahtariyladir: baska bir
bilgisayarda derlenen surumu kurmadan once cihazdaki eski surum kaldirilmalidir.
"""
import glob
import os
import shutil
import subprocess
import sys

KLASOR = os.path.dirname(os.path.abspath(__file__))
SDK = os.environ.get("ANDROID_HOME") or os.path.join(os.environ["LOCALAPPDATA"], "Android", "Sdk")
JAVA = os.environ.get("JAVA_HOME") or r"C:\Program Files\Android\Android Studio\jbr"
ANAHTAR = os.path.join(os.path.expanduser("~"), ".android", "debug.keystore")
GECICI = os.path.join(KLASOR, "derleme")
APK = os.path.join(KLASOR, "YogaKocu.apk")


def son_surum(*desen):
    bulunan = glob.glob(os.path.join(SDK, *desen))
    if not bulunan:
        sys.exit(f"Android SDK parcasi yok: {os.path.join(SDK, *desen)} (Android Studio > SDK Manager)")
    return max(bulunan, key=lambda y: [int(s) for s in os.path.basename(y).split("-")[-1].split(".") if s.isdigit()])


def calistir(*komut):
    subprocess.run([str(k) for k in komut], check=True, env={**os.environ, "JAVA_HOME": JAVA})


def main():
    araclar = son_surum("build-tools", "*")
    android_jar = os.path.join(son_surum("platforms", "android-*"), "android.jar")
    java = os.path.join(JAVA, "bin", "java.exe")
    shutil.rmtree(GECICI, ignore_errors=True)
    os.makedirs(os.path.join(GECICI, "sinif"))
    kaynak, ham, hizali = (os.path.join(GECICI, ad) for ad in ("kaynak.zip", "ham.apk", "hizali.apk"))

    calistir(os.path.join(araclar, "aapt2.exe"), "compile", "--dir", os.path.join(KLASOR, "res"), "-o", kaynak)
    calistir(os.path.join(araclar, "aapt2.exe"), "link", "-o", ham, "-I", android_jar,
             "--manifest", os.path.join(KLASOR, "AndroidManifest.xml"), kaynak)
    calistir(os.path.join(JAVA, "bin", "javac.exe"), "-encoding", "UTF-8", "--release", "11", "-nowarn", "-Xlint:-options",
             "-cp", android_jar, "-d", os.path.join(GECICI, "sinif"),
             *glob.glob(os.path.join(KLASOR, "src", "**", "*.java"), recursive=True))
    calistir(java, "-cp", os.path.join(araclar, "lib", "d8.jar"), "com.android.tools.r8.D8", "--release", "--min-api", "30",
             "--lib", android_jar, "--output", GECICI,
             *glob.glob(os.path.join(GECICI, "sinif", "**", "*.class"), recursive=True))
    calistir(os.path.join(JAVA, "bin", "jar.exe"), "uf", ham, "-C", GECICI, "classes.dex")
    calistir(os.path.join(araclar, "zipalign.exe"), "-f", "4", ham, hizali)

    if not os.path.isfile(ANAHTAR):   # Android Studio'nun olusturdugu standart anahtarin aynisi
        calistir(os.path.join(JAVA, "bin", "keytool.exe"), "-genkeypair", "-keystore", ANAHTAR, "-storepass", "android",
                 "-keypass", "android", "-alias", "androiddebugkey", "-keyalg", "RSA", "-validity", "10000",
                 "-dname", "CN=Android Debug,O=Android,C=US")
    calistir(java, "-jar", os.path.join(araclar, "lib", "apksigner.jar"), "sign", "--ks", ANAHTAR,
             "--ks-pass", "pass:android", "--key-pass", "pass:android", "--ks-key-alias", "androiddebugkey",
             "--v4-signing-enabled", "false", "--out", APK, hizali)
    shutil.rmtree(GECICI)
    print(f"Hazir: {APK} ({os.path.getsize(APK) // 1024} KB)")


if __name__ == "__main__":
    main()
