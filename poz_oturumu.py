"""Poz oturumu (T4): durum makinesi, tutus suresi, puan, mesaj sirasi ve kayit.

Her kare icin karsilastirma.karsilastir() sonucunu alir, rapordaki Sekil 10'a gore
durum degistirir ve sunucuya yazilacak durumu uretir.

Durumlar (rapor Sekil 10):
  hazirlik         oynatma ani henuz yok
  kadraj_kontrolu  gerekli eklemler gorunmuyor ("kadraja gir", hata mesaji yok, IG-08)
  poz_bekleniyor   kisi kadrajda ama anahtar pozda degil / pozu almak icin sure taniniyor
  duzeltme         hata var; mesajlar en buyuk farktan baslayarak sirayla verilir (IG-07)
  tutus            dogru durus; dogru gecen sure sayilir (IG-09)
  bitis            poz bitti (tamamlandi / sure doldu / atlandi), puan verildi

Kullanim:
    oturum = PozOturumu(profil, kayit_yolu="cikti/oturum.csv", kod="T01")
    durum = oturum.adim(time.monotonic(), karsilastir(canli, profil, t))
    sunucu.durum_guncelle(**durum)   # noktalar alani cagirana aittir

Mesaj metinleri mesaj_uret.py'den gelir (T5); hata_mesaji / bitis_mesaji ile
degistirilebilir.
"""
import csv
import math
import os
from datetime import datetime

from mesaj_uret import (OVGULER, bitis_mesaji_uret, hata_mesaji_uret, ilerleme_mesaji_uret,
                        kapanis_mesaji_uret)

HAZIRLIK = "hazirlik"
KADRAJ = "kadraj_kontrolu"
POZ_BEKLENIYOR = "poz_bekleniyor"
DUZELTME = "duzeltme"
TUTUS = "tutus"
BITIS = "bitis"

# --- Ayarlanabilir parametreler (rapor degerleri belirtmiyor; deneme ile ayarlanmali) ---
TUTUS_HEDEF_SN = 5.0       # FT-06: "dogru durus 5 sn korunur"
MESAJ_SURESI_SN = 3.0      # bir hata mesajinin ekranda kalma suresi (AG-02: 2 sn'de okunabilir)
ISINMA_SN = 2.0            # yeni pozun ilk saniyeleri: hata verilmez (FT-14: 2 sn geriden izleme)
KARAR_BEKLEME_SN = 0.25    # durum degisimi bu kadar surmeden uygulanmaz (titremeyi onler).
#                            0.5 idi; gecikme olcumu (E1) PT-02'yi (<=1 sn) tutturmak icin dusurulmesini onerdi.
#                            Gercek kamerada cok yanip sonerse yukselt.
BITIS_GOSTERIM_SN = 4.0    # bitis mesaji ekranda bu kadar kalir
GERI_SAYIM_SN = 3          # E3: tutusun son saniyeleri "3, 2, 1" diye sayilir; daha kisa tutusta sayilmaz
OVGU_SURESI_SN = 1.5       # E3: duzeltmeden sonraki ovgu ekranda bu kadar kalir
OVGU_ARALIK_SN = 10.0      # E3: iki ovgu arasinda en az bu kadar sure (surekli konusmasin)
MAX_ADIM_SN = 1.0          # iki kare arasi bundan uzunsa (takilma) fazlasi sayilmaz

KADRAJ_MESAJI = "Kadraja gir"
CSV_SUTUNLARI = ["tarih", "kod", "poz", "sure_sn", "puan", "hata_sayisi", "sonuc", "iptal_edilen"]


HAZIRLANMA_SN = 5.0        # poz basina sure modunda pozu almak icin taninan ek sure (eğitmeni izle, yerles)


def tutus_hedefi(uzunluk, tutus_hedef_sn=TUTUS_HEDEF_SN, isinma_sn=ISINMA_SN):
    """Pozun videodaki uzunluguna gore dogru durusta kalinacak sure (sn).
    Isinma suresi dusulur ki kisa pozlarda da hedefe ulasilabilsin; en az 1 sn."""
    return round(min(tutus_hedef_sn, max(1.0, uzunluk - isinma_sn)), 1)


def taninan_sure(uzunluk):
    """Poz basina sure modu (istemci videoyu pozda durdurur): kullaniciya taninan toplam sure (sn).

    Hareket suresine ozel: isinma + pozu alma payi + tutus hedefinin iki kati. Uzun pozda tutus
    hedefi de uzun oldugundan daha cok sure taninir. Ornek (bugunku ayarlar): 2,5 sn'lik poz -> 9 sn,
    4,6 sn'lik -> 12,2 sn, 8,9 sn'lik -> 17 sn."""
    return round(ISINMA_SN + HAZIRLANMA_SN + 2 * tutus_hedefi(uzunluk), 1)


def puan_hesapla(dogru_sn, aktif_sn):
    """0-100. DOGRU DURUSTA gecen sure / degerlendirilen sure.

    Raporda formul tanimli degil (yalniz "puan verilmeli"); bu yuzden tek bir yerde
    durur, degistirmek kolay olsun. Degerlendirilen sure = duzeltme + tutus suresi;
    kadraja girme, isinma ve poz disi sure sayilmaz.
    """
    if aktif_sn <= 0:
        return 0
    return round(100 * min(1.0, dogru_sn / aktif_sn))


class PozOturumu:
    def __init__(self, profil, kayit_yolu=None, kod="", hata_mesaji=hata_mesaji_uret,
                 kadraj_mesaji=KADRAJ_MESAJI, bitis_mesaji=bitis_mesaji_uret,
                 tutus_hedef_sn=TUTUS_HEDEF_SN, mesaj_suresi_sn=MESAJ_SURESI_SN,
                 isinma_sn=ISINMA_SN, karar_bekleme_sn=KARAR_BEKLEME_SN, tarih_fn=None):
        self.profil = profil
        self.kayit_yolu = kayit_yolu
        self.kod = kod  # takma kod; kisisel ad tutulmaz (VG-04)
        self._hata_mesaji = hata_mesaji
        self._kadraj_mesaji = kadraj_mesaji
        self._bitis_mesaji = bitis_mesaji
        self._tutus_hedef_sn = tutus_hedef_sn
        self._mesaj_suresi_sn = mesaj_suresi_sn
        self._isinma_sn = isinma_sn
        self._karar_bekleme_sn = karar_bekleme_sn
        self._tarih_fn = tarih_fn or (lambda: datetime.now().isoformat(timespec="seconds"))

        self.durum = HAZIRLIK
        self.kayitlar = []

        self._ovgu = ""
        self._ovgu_bas = None         # son ovgunun zamani
        self._ovgu_no = 0
        self._kapandi = False         # video bitti, kapanis cumlesi gosteriliyor
        self._son_zaman = None
        self._poz = None              # etkin anahtar poz sirasi (None = yok)
        self._bitirilen_poz = None    # tamamlanip kilitlenen poz (ayni pozda yeniden baslamasin)
        self._etkin = None            # titremesiz (kararli) kosul
        self._bekleyen = None
        self._bekleyen_bas = 0.0
        self._bitis_zamani = None
        self._poz_sifirla()
        self._puan = 0
        self._poz_adi = ""
        self._hedef_sn = 0.0
        self._mesaj_metni = ""

    # ------------------------------------------------------------------ yardimcilar
    def _poz_sifirla(self):
        self._giris = 0.0
        self._dogru_sn = 0.0
        self._aktif_sn = 0.0
        self._gorulen = set()         # pozda hatali bulunan tum eklemler
        self._soylenen = set()        # pozda mesaji verilen eklemler
        self._tur_soylenen = set()    # mevcut turda mesaji verilenler
        self._mesaj = None            # {"eklem", "baslangic"} o an gosterilen hata mesaji
        self._sira = 0
        self._toplam = 0
        self._hatali = []
        self._son_hata_adlari = set()

    def _poz_adi_yap(self, sira):
        video = os.path.basename(self.profil.get("video", "video"))
        return f"{video}#{sira + 1}"

    def _kararli(self, ham, zaman):
        """Kosul ancak karar_bekleme_sn boyunca surerse etkin olur (ilk kosul hemen)."""
        if self._etkin is None or self._karar_bekleme_sn <= 0:
            self._etkin, self._bekleyen = ham, None
        elif ham == self._etkin:
            self._bekleyen = None
        else:
            if ham != self._bekleyen:
                self._bekleyen, self._bekleyen_bas = ham, zaman
            if zaman - self._bekleyen_bas >= self._karar_bekleme_sn:
                self._etkin, self._bekleyen = ham, None
        return self._etkin

    def _basla(self, sira, zaman):
        self._poz_sifirla()
        self._poz = sira
        self._giris = zaman
        poz = self.profil["anahtar_pozlar"][sira]
        uzunluk = poz["bitis_sn"] - poz["baslangic_sn"]
        self._hedef_sn = tutus_hedefi(uzunluk, self._tutus_hedef_sn, self._isinma_sn)
        self._poz_adi = self._poz_adi_yap(sira)
        self._puan = 0
        self._mesaj_metni = ""
        self._bitis_zamani = None

    def _bitir(self, sonuc, zaman, kilitle=False):
        """Pozu kapatir, puani hesaplar, kaydi yazar."""
        if self._poz is None:
            return
        if sonuc == "sure_doldu" and self._aktif_sn <= 0:
            sonuc = "atlandi"
        puan = puan_hesapla(self._dogru_sn, self._aktif_sn)
        # IG-21: poz bitince soylenmemis hatalar iptal edilir, ozette gosterilir
        iptal = sorted(self._son_hata_adlari - self._soylenen) if sonuc != "tamamlandi" else []
        kayit = {
            "tarih": self._tarih_fn(),
            "kod": self.kod,
            "poz": self._poz_adi,
            "sure_sn": round(zaman - self._giris, 1),
            "puan": puan,
            "hata_sayisi": len(self._gorulen),
            "sonuc": sonuc,
            "iptal_edilen": ";".join(iptal),
        }
        onceki = next((k["puan"] for k in reversed(self.kayitlar) if k["sonuc"] == "tamamlandi"), None)
        self.kayitlar.append(kayit)
        self._kaydet(kayit)

        self._puan = puan
        self.durum = BITIS
        self._mesaj_metni = (sonuc == "tamamlandi" and ilerleme_mesaji_uret(puan, onceki)) \
            or self._bitis_mesaji(kayit)
        self._mesaj = None
        self._hatali = []
        self._sira = self._toplam = 0
        self._bitis_zamani = zaman
        if kilitle:
            self._bitirilen_poz = self._poz
        self._poz = None

    def poz_tekrarla(self, sira, zaman):
        """Panelden ayni poz yeniden istendi: tamamlanan pozun kilidi acilir, yarida kalan kapatilir.
        Baska bir poz istendiyse bir sey yapmaz; video oraya gidince gecis kendiliginden olur."""
        if self._poz == sira:
            if self._aktif_sn > 0:
                self._bitir("sure_doldu", zaman)
            self._poz = None               # hic degerlendirilmediyse "atlandi" kaydi yazilmaz
        elif self._bitirilen_poz != sira:
            return
        self._bitirilen_poz = None
        self._etkin = self._bekleyen = None
        self._bitis_zamani = None
        self._mesaji_birak()
        self._mesaj_metni = ""
        self.durum = POZ_BEKLENIYOR

    def _kaydet(self, kayit):
        if not self.kayit_yolu:
            return
        yeni = not os.path.isfile(self.kayit_yolu)
        os.makedirs(os.path.dirname(self.kayit_yolu) or ".", exist_ok=True)
        with open(self.kayit_yolu, "a", newline="", encoding="utf-8") as f:
            yazici = csv.DictWriter(f, fieldnames=CSV_SUTUNLARI)
            if yeni:
                yazici.writeheader()
            yazici.writerow(kayit)

    def _bitis_suresi_doldu_mu(self, zaman):
        if self.durum == BITIS and self._bitis_zamani is not None \
                and zaman - self._bitis_zamani >= BITIS_GOSTERIM_SN:
            self.durum = POZ_BEKLENIYOR
            self._mesaj_metni = ""

    def _hata_mesaj_adimi(self, zaman, hatalar):
        """IG-07: en buyuk farktan sirayla, ust uste binmeden; her mesajdan sonra
        siralama yenilenir, duzelen hata soylenmez."""
        if not hatalar:
            return  # titreme bekleme suresinde bu karede hata yok: mevcut mesaj korunur
        adlar = {h["eklem"] for h in hatalar}
        self._gorulen |= adlar

        m = self._mesaj
        if m and (m["eklem"] not in adlar or zaman - m["baslangic"] >= self._mesaj_suresi_sn):
            m = None  # sure doldu ya da o hata duzeldi

        if m is None:
            kalan = [h for h in hatalar if h["eklem"] not in self._tur_soylenen]
            if not kalan:             # tur bitti: duzelmeyenler en bastan tekrar
                self._tur_soylenen = set()
                kalan = hatalar
            sonraki = kalan[0]
            self._tur_soylenen.add(sonraki["eklem"])
            self._soylenen.add(sonraki["eklem"])
            m = {"eklem": sonraki["eklem"], "baslangic": zaman}
            self._mesaj_metni = self._hata_mesaji(sonraki)
        self._mesaj = m
        self._sira = len(adlar & self._tur_soylenen)
        self._toplam = len(hatalar)
        self._hatali = sorted(adlar)

    def _tutus_mesaji(self, zaman, duzeldi):
        """E3: duzeltmeden sonra kisa ovgu, tutusun son saniyelerinde geri sayim, yoksa sessiz."""
        if duzeldi and (self._ovgu_bas is None or zaman - self._ovgu_bas >= OVGU_ARALIK_SN):
            self._ovgu = OVGULER[self._ovgu_no % len(OVGULER)]
            self._ovgu_no += 1
            self._ovgu_bas = zaman
        if self._ovgu and zaman - self._ovgu_bas < OVGU_SURESI_SN:
            return self._ovgu
        self._ovgu = ""
        kalan = math.ceil(round(self._hedef_sn - self._dogru_sn, 3))
        if self._hedef_sn >= GERI_SAYIM_SN and 1 <= kalan <= GERI_SAYIM_SN:
            return str(kalan)
        return ""

    def kapanis(self, zaman):
        """Video bitti: yarim kalan poz kapatilir, onun puani gosterildikten sonra kapanis cumlesi gelir."""
        self._son_zaman = zaman
        if not self._kapandi:
            self._bitir("sure_doldu", zaman)
            self._bitirilen_poz = self._etkin = self._bekleyen = None
            self._bitis_suresi_doldu_mu(zaman)
            if self.durum != BITIS:
                self._kapandi = True
                self.durum = BITIS
                self._mesaj_metni = kapanis_mesaji_uret(self.kayitlar, len(self.profil["anahtar_pozlar"]))
        return self._cikti()

    def _mesaji_birak(self):
        self._mesaj = None
        self._tur_soylenen = set()
        self._sira = self._toplam = 0
        self._hatali = []

    # ------------------------------------------------------------------ ana akis
    def adim(self, zaman, sonuc):
        """Bir karelik karsilastirma sonucunu isler; sunucuya yazilacak durumu dondurur.

        zaman: monoton saat (sn). sonuc: karsilastirma.karsilastir() ciktisi.
        """
        dt = 0.0 if self._son_zaman is None else min(max(zaman - self._son_zaman, 0.0), MAX_ADIM_SN)
        self._son_zaman = zaman
        ham = sonuc["durum"]
        if self._kapandi:                       # video yeniden oynatildi / sarildi
            self._kapandi = False
            self.durum = POZ_BEKLENIYOR
            self._mesaj_metni = ""

        if ham == "oynatma_yok":
            if self._poz is None and self.durum != BITIS:
                self.durum = HAZIRLIK
            self._bitis_suresi_doldu_mu(zaman)
            return self._cikti()

        if ham == "gecis":                      # hicbir anahtar pozun icinde degil (IG-20)
            self._bitir("sure_doldu", zaman)
            self._bitirilen_poz = None
            self._etkin = self._bekleyen = None
            if self.durum != BITIS:             # bitis mesaji suresi dolana kadar ekranda kalir
                self.durum = POZ_BEKLENIYOR
            self._bitis_suresi_doldu_mu(zaman)
            return self._cikti()

        sira = sonuc["anahtar_poz"]
        if sira == self._bitirilen_poz:         # tamamlanan poz: video ayni pozdayken yeniden baslama
            self._bitis_suresi_doldu_mu(zaman)
            return self._cikti()
        if self._poz is not None and sira != self._poz:   # video baska pozlara gecti / sarildi
            self._bitir("sure_doldu", zaman)
            self._etkin = self._bekleyen = None
            dt = 0.0
        self._bitirilen_poz = None
        if self._poz is None:
            self._basla(sira, zaman)
            dt = 0.0

        self._son_hata_adlari = {h["eklem"] for h in sonuc.get("hatalar", [])}
        kosul = self._kararli(ham, zaman)
        isinmada = (zaman - self._giris) < self._isinma_sn

        if kosul == "kadraja_gir":              # IG-08: hata yerine uyari, sure sayilmaz
            # E2: kocu.py yonlu mesaj ("Bir adım geri çekil") verdiyse o; titreme bekleme
            # suresindeki karelerde onceki kadraj mesaji korunur; yoksa genel "Kadraja gir".
            yonlu = sonuc.get("kadraj_mesaji")
            if yonlu:
                self._mesaj_metni = yonlu
            elif not (self.durum == KADRAJ and self._mesaj_metni):
                self._mesaj_metni = self._kadraj_mesaji
            self.durum = KADRAJ
            self._mesaji_birak()
        elif kosul == "poz_yok":
            self.durum = POZ_BEKLENIYOR
            self._mesaj_metni = ""
            self._mesaji_birak()
        elif kosul == "dogru":
            duzeldi = self.durum == DUZELTME    # mesaji verilen hata duzeldi
            self.durum = TUTUS
            self._mesaji_birak()
            self._dogru_sn += dt
            self._aktif_sn += dt
            self._mesaj_metni = self._tutus_mesaji(zaman, duzeldi)
        else:                                   # "hata"
            if isinmada:                        # FT-14: kullanici geriden izliyor olabilir
                self.durum = POZ_BEKLENIYOR
                self._mesaj_metni = ""
                self._mesaji_birak()
            else:
                self.durum = DUZELTME
                self._aktif_sn += dt
                self._hata_mesaj_adimi(zaman, sonuc["hatalar"])

        if self._dogru_sn >= self._hedef_sn:    # sure doldu: puan hesaplanir, kayit yapilir
            self._bitir("tamamlandi", zaman, kilitle=True)
            return self._cikti()

        if self.durum in (TUTUS, DUZELTME, KADRAJ, POZ_BEKLENIYOR):
            self._puan = puan_hesapla(self._dogru_sn, self._aktif_sn)
        return self._cikti()

    def _cikti(self):
        """Sunucudaki BOS_DURUM alanlari (noktalar haric; onu cagiran ekler)."""
        return {
            "poz": self._poz_adi,
            "durum": self.durum,
            "mesaj": self._mesaj_metni,
            "sira": self._sira,
            "toplam_hata": self._toplam,
            "hatali_eklemler": list(self._hatali),
            "tutus_sn": round(self._dogru_sn, 1),
            "hedef_sn": self._hedef_sn,
            "puan": self._puan,
        }

    def ozet(self):
        """Oturum sonu ozeti: poz kayitlari ve iptal edilen mesajlar (IG-21)."""
        puanlar = [k["puan"] for k in self.kayitlar]
        return {
            "kayitlar": list(self.kayitlar),
            "poz_sayisi": len(self.kayitlar),
            "ortalama_puan": round(sum(puanlar) / len(puanlar)) if puanlar else 0,
            "iptal_edilen": [(k["poz"], k["iptal_edilen"].split(";")) for k in self.kayitlar
                             if k["iptal_edilen"]],
        }
