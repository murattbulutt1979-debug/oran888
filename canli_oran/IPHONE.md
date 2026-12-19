# iPhone'da çalıştırma (a-Shell)

`canli_oran` yalnız standart kütüphaneyi kullanır. iPhone'da kurulum gerekmez.

## Adımlar

1. App Store'dan ücretsiz **a-Shell** uygulamasını kur.
2. `canli_oran` klasörünün tamamını iPhone'a kopyala. Örnek: Dosyalar > iCloud Drive içine `canli_oran` klasörünü koy (Zip ise önce aç).
3. a-Shell uygulamasını aç.
4. `pickFolder` yaz ve Enter'a bas. Açılan ekrandan `canli_oran` klasörünün bulunduğu klasörü seç.
5. Şu komutu yaz:

```bash
python3 canli_oran --mac-no 3030270
```

Çıktı JSON olarak ekranda görünür. Başka şirket için:

```bash
python3 canli_oran --mac-no 3030270 --sirket Crown
python3 canli_oran --mac-no 3030270 --tum-sirketler
```

## Kısayol

Bir sonraki açılışta tekrar `pickFolder` yapmamak için:

```bash
bookmark oran
```

Sonraki açılışta:

```bash
cd ~oran
python3 canli_oran --mac-no 3030270
```

## Notlar

- Telefonun interneti açık olmalı.
- Kurulum (`pip install`) gerekmez. `python3 -m pip install ./canli_oran` da çalışır ama a-Shell'de şart değil.
- Testler iPhone'da denenmedi. Bu adımlar a-Shell belgelerine göre yazıldı; uygulamanın sürümüne göre küçük farklar olabilir.
- Hata görürsen hatayı ve kullandığın komutu yaz.
