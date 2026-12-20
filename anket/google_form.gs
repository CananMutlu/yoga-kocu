/**
 * Yoga Koçu kullanıcı testi anketini Google Form olarak kurar (T20 / SCRUM-30).
 *
 * Kurulum: script.google.com > Yeni proje > bu dosyanın tamamını yapıştırın > "anketiKur" seçili > Çalıştır.
 * İzin verince formun bağlantıları alttaki yürütme günlüğünde çıkar. Her çalıştırma YENİ bir form açar; bir kez çalıştırın.
 * Onay formu burada yok: ad ve imza içerdiği için kâğıtta, anketten ayrı tutulur.
 */
function anketiKur() {
  const form = FormApp.create('Yoga Koçu kullanıcı testi anketi', true);   // true: yanıtlara açık
  form.setDescription('Bu anket sizi değil, sistemi değerlendirir. Doğru ya da yanlış cevap yoktur; yaklaşık 3 dakika sürer. Adınızı yazmayın.');
  form.setCollectEmail(false);
  form.setConfirmationMessage('Teşekkürler!');

  form.addTextItem().setTitle('Katılımcı kodu').setHelpText('Ekipten aldığınız kod, örneğin K05').setRequired(true);
  form.addMultipleChoiceItem().setTitle('Daha önce yoga yaptınız mı?').setChoiceValues(['Hiç', 'Birkaç kez', 'Düzenli']).setRequired(true);
  form.addMultipleChoiceItem().setTitle('Daha önce akıllı gözlük ya da VR gözlük kullandınız mı?').setChoiceValues(['Hayır', 'Evet']).setRequired(true);

  form.addSectionHeaderItem().setTitle('Puanlı sorular').setHelpText('Her cümleye ne kadar katıldığınızı işaretleyin.');
  [
    '1. Ne yapmam gerektiğini yardım almadan anladım.',
    '2. Eğitmeni gözlükte rahatça takip edebildim.',
    '3. Ekrandaki yazıları kolayca okudum.',
    '4. Sesli mesajlar anlaşılırdı.',
    '5. Uyarılar duruşumu düzeltmeme yardımcı oldu.',
    '6. Uyarıların sıklığı beni yordu.',
    '7. Gözlük hareket ederken beni rahatsız etti.',
    '8. Bu sistemi tekrar kullanmak isterim.',
  ].forEach((soru) => form.addScaleItem().setTitle(soru).setBounds(1, 5)
    .setLabels('Hiç katılmıyorum', 'Tamamen katılıyorum').setRequired(true));

  form.addParagraphTextItem().setTitle('9. En çok neyi beğendiniz?');
  form.addParagraphTextItem().setTitle('10. Sizi en çok ne zorladı ya da neyi değiştirirdiniz?');

  Logger.log('Gönüllülere gönderilecek: ' + form.getPublishedUrl());
  Logger.log('Düzenleme ve yanıtlar: ' + form.getEditUrl());
}
