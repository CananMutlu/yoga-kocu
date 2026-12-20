# Hocaya sorulacaklar / emin olmadığımız noktalar

Raporda tanımlı olmayıp **varsayımla ilerlediğimiz** ya da doğrulayamadığımız şeyler.
Yeni belirsizlik çıktıkça buraya eklenir. Durum: `açık` / `soruldu` / `karar verildi`.

## Hocadan gelen kararlar

- **Yakın/uzak kol ve taraf tanımları onaylandı** (yandan çekimde tarafsız `yakin_*` hedefler).
- **Şu anki öncelik doğruluk değil, uçtan uca sistem:** sunucu → Beam Pro → gözlük ekranı, kendince doğru/yanlış geri bildirimin gözlükte görsel ve **sesli** verilmesi, ve durumun **bilgisayardan takip edilebilmesi**. Doğruluk ölçümü (tolerans, eşik, F1) sonraya.
  Bu karar nedeniyle aşağıdaki 3, 4, 13 numaralı maddeler ertelendi.

## Açık maddeler

| # | Konu | Şu anki varsayımımız | Kodda nerede | Durum |
|---|---|---|---|---|
| 1 | **Puan formülü** | doğru geçen süre ÷ değerlendirilen süre × 100 (rapor yalnız "puan verilmeli" diyor) | `poz_oturumu.puan_hesapla` | açık |
| 2 | Tutuş hedefi, mesaj süresi, ısınma, titreme bekleme | 5 sn, 3 sn, 2 sn, 0,5 sn | `poz_oturumu.py` başındaki sabitler | açık |
| 3 | **Tolerans** | 15° (rapor: "deneme ölçümleriyle belirlenecek") | `anahtar_poz.VARSAYILAN_TOLERANS` | açık, T6 ile ölçülecek |
| 4 | Poz yapılıyor mu eşiği (kosinüs benzerliği) | 0,983; simülasyonla seçildi, boşluk dar (±0,005) | `karsilastirma.BENZERLIK_ESIGI` | açık, gerçek kayıtla doğrulanmalı |
| 5 | Oynatma anı zaman payı | 0,5 sn (rapor değer vermiyor) | `karsilastirma.ZAMAN_PAYI_SN` | açık, PT-02 gecikme ölçümü sonrası |
| 6 | Yandan çekimde iki taraf da görünürse hangi taraf | kullanıcı kameraya **önden** bakıyorsa (omuz genişliği/gövde boyu ≥ 0,45) hedefe **uzak** olan, yani iki taraf da tutmalı (canlı testte tek kol kaldırarak "kollar yukarıda" pozu geçiliyordu); yandan bakıyorsa hedefe yakın olan | `karsilastirma.hedefleri_coz` | açık |
| 7 | Çok kısa pozlar (≈2 sn) tutuş hedefine ulaşamıyor | "süre doldu" olarak biter, puan yine hesaplanır | `poz_oturumu._basla` | açık |
| 8 | CSV sütunları | VG-04'ün üst kümesi: `kod, sonuc, iptal_edilen` ekli | `poz_oturumu.CSV_SUTUNLARI` | açık |
| 9 | Kalça ve omuz mesajlarının yön eşleşmesi ("kalçandan eğil", "kolunu indir") | bizim yorumumuz | `mesaj_uret.py` | açık, bir yoga eğitmeniyle doğrulanmalı |
| 10 | Beam Pro'da Türkçe ses ve okuma süreleri | tarayıcı konuşma sentezi; yedek: önceden seslendirme | `istemci/index.html` | açık, cihazda test bekliyor |
| 11 | Kamera mesafesi d | ölçülmedi (rapor: ölçülerek belirlenecek) | — | açık |
| 12 | Kullanıcı kaydı için etik izin/onay süreci | yazılı onay + yüz bulanıklaştırma + takma kod | — | açık |
| 13 | Başarı ölçütü ve kabul eşiği (precision/recall/F1) | belirlenmedi | — | açık |
| 14 | **Gecikme hedefi (PT-02 ≤ 1 sn)**: ölçüme göre bugünkü ayarlarla ortalama ≈ 0,99 sn, kötü durum ≈ 1,27 sn. Baskın pay işleme değil (≈ 70 ms), **titreme bekleme (0,5 sn)** ve **tarayıcı sorgu aralığı (0,5 sn)**. İkisi 0,25 sn olursa ortalama ≈ 0,6, kötü ≈ 0,75 sn | bekleme 0,5 sn, sorgu 0,5 sn (değiştirilmedi) | `poz_oturumu.KARAR_BEKLEME_SN`, `istemci/index.html ARALIK_MS` | açık, hocaya/ekibe sorulacak: hız mı kararlılık mı? |
| 15 | Hedef "toplam gecikme" nereden nereye? | kamera karesi → tarayıcıda DOM güncellemesi (gözlük ekranının kendi gecikmesi yazılımla ölçülemez) | `gecikme.py` | açık |
| 16 | **Kadraj rehberi (E2) ayarları ve kurulum alanı**: canlı testte kullanıcı dar odada (kapı/eşya) tam boy kadraja girmekte zorlandı; masa yüksekliğindeki kamera ayakları kesti | kenar payı %3, mesaj değişimi için 0,5 sn kararlılık; öncelik: iki yan / boy sığmıyor → geri çekil, tek yan → sola/sağa kay, alt/üst → geri çekil; bir eklemin yalnız bir tarafı gizliyse görünen taraf değerlendirilir (kullanıcı yan dururken arka taraf gizlenir) | `kadraj.py` başındaki sabitler | açık: kullanıcıya önerilecek en az alan ve kamera yüksekliği ne olsun? |
| 17 | **Doğru pozda sesli onay**: şu an tutuşta yalnız şerit yeşile döner ve sayaç ilerler; sesli olarak yalnız düzeltmeler ve sondaki puan söylenir. Kullanıcı testte "hep kadraj/hata uyarısı duyuyorum" dedi | E3 ile eklendi: düzeltmeden sonra kısa övgü (en az 10 sn arayla), 3 sn ve üstü tutuşta son "3, 2, 1" sesli sayılır; hatasız tutuşun başı sessizdir | `poz_oturumu.py` (TUTUS durumu), `mesaj_uret.py` | açık: övgü sıklığı ve geri sayım uygun mu? |
| 18 | **Ayna taklidi**: kullanıcı karşısındaki eğitmeni ayna gibi taklit eder (eğitmen sağ kolunu kaldırınca kullanıcı sol kolunu). Önceden bu durumda sistem her karede "poz yapılmıyor" diyordu (yan esneme videosuyla ölçüldü: %100). | poz hem olduğu gibi hem sağ/sol değiştirilmiş haliyle karşılaştırılır, kullanıcıya yakın olan seçilir; mesajlar kullanıcının kendi tarafını söyler | `karsilastirma.AYNA_KABUL` | açık: tarafın önemli olduğu pozlarda (ör. önce sağ sonra sol) zorunlu taraf istensin mi? |
| 19 | **Poz başına süre**: kısa pozlarda kullanıcı yetişemiyordu. Video her pozun ortasında durur; tanınan süre = ısınma 2 sn + hazırlanma 5 sn + 2 × tutuş hedefi (pozun uzunluğuna göre 9–17 sn). Poz tamamlanınca ya da süre dolunca devam eder | ?bekleme=0 ile kapatılabilir | `poz_oturumu.taninan_sure`, `istemci/index.html` | açık: süre ve tutuş hedefi (5 sn) uygun mu? |
