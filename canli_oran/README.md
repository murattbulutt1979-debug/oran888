# canli_oran — 888scoreonline canlı oran okuyucu

Bağımsız araç. `uclu_sinyal` paketine bağlı değildir; yalnız standart kütüphaneyi kullanır.

## Ne yapar

- `http://fb.888scoreonline.net/oddscomp.aspx?id=<maç no>` sayfasını okur.
- Seçilen şirketin (varsayılan Bet365) 1X2 ve Alt/Üst 2.5 oranlarını verir: açılış ve güncel.
- 1X2 oranları ondalıktır. Alt/Üst oranları Hong Kong oranıdır; ondalığa çevrilir (+1).
- Maç durumu sayfada yoktur; NowGoal maç sayfasındaki `state` alanından okunur. `state == 0` ise maç henüz başlamamıştır. Durum okunamazsa oran "maç öncesi" sayılmaz (`prematch: false`).
- Sayfa saat dilimi bilinmediği için başlama zamanı yalnız metin (`baslama_metni`) olarak verilir.

## Kurulum

```bash
pip install ./canli_oran
```

Kurulumdan sonra `canli-oran` komutu her yerden çalışır. Kurmadan da `python3 -m canli_oran` ile çalıştırılabilir.

## Kullanım

```bash
canli-oran --mac-no 3030270
canli-oran --mac-no 3030270 --sirket Crown
canli-oran --mac-no 3030270 --tum-sirketler
```

Kurulum olmadan:

```bash
python3 -m canli_oran --mac-no 3030270
python3 -m canli_oran --mac-no 3030270 --sirket Crown
python3 -m canli_oran --mac-no 3030270 --tum-sirketler
```

Çıktı JSON'dur. Hata durumunda çıkış kodu 2 olur.

## Testler

```bash
python3 -m pytest -q canli_oran/tests
```

Testler ağ isteği yapmaz; sahte yanıt kullanır.

## Sınırlar

- Site yalnız HTTP çalışır (HTTPS yok).
- Yalnız `MS_1X2` ve çizgi tam 2.5 ise `AU_2_5` verilir. Handikap tablosu okunmaz; ilk yarı, karşılıklı gol ve çifte şans oranları bu sitede yoktur.
- Durum için ikinci bir sayfa (NowGoal) okunur. Bu sayfa açılmazsa araç oranı verir ama `prematch: false` yazar.
