# finans-veri

Finans uygulamasının internetten okuduğu veri dosyaları. Kişisel veri içermez; yalnızca herkese açık kampanya bilgileri.

- `kampanyalar.json` — uygulamanın okuduğu birleşik liste (6 saatte bir çekilir). Elle düzenleme; `scripts/birlestir.py` üretir.
- `parcalar/<alan>.json` — alan taramalarının sonuçları (bankalar, fintech, yatirim, alisveris, ekgelir, sosyal).
- `kapsama/<alan>.json` — hangi kaynakların tarandığı / ulaşılamadığı.
- `kaynaklar.json` — taranacak kurumlar, resmi kampanya sayfaları, derleme siteleri, forumlar, sosyal medya aramaları.
- `docs/tarama-talimati.md` — zamanlanmış tarama görevlerinin ortak talimatı ve takvimi.

Birleştirme kuralları (scripts/birlestir.py): biten kampanyalar ve 21 günden eski belirsiz tarihliler çıkar, geleneksel bankaların faizli fırsatları süzülür, sigorta ve scooter kampanyaları ile tamamen masrafsız olmayan BES kampanyaları çıkar, aynı kampanya birleştirilir, ilk görülme günü (`eklenme`) korunur.

## Hedef fiyat ve rapor uyarıları
- `scripts/degisim.py` — hedef fiyat ve rapor iş akışlarında, yeni veri bir önceki commit'le karşılaştırılır: yeni hedef fiyat, hedef artırma/indirme, öneri yükseltme/düşürme, yeni rapor. Sonuç `degisim/olaylar.json`'a (son 14 gün) yazılır, Telegram'a uyarı gider.
- Ayarlar (Settings → Secrets and variables → Actions): Secret `TELEGRAM_TOKEN`, `TELEGRAM_CHAT_ID`, `TAKIP` (ör. `THYAO, PGSUS, ASELS` ya da `KATILIM`, `KATILIM30`, `ARINDIRMASIZ` gibi grup adları); isteğe bağlı Variable `DIGER=0` takip listesi dışındaki öneri değişimlerini kapatır.
- Takip listesi ve mesaj metni loglara ve depoya yazılmaz (depo herkese açık). Rapor özetleri depoya yazılmaz.
- Deneme: Actions → "Telegram deneme mesajı" → Run workflow.

## Halka arz takvimi
- `scripts/halkaarz.py` (her gün 07:05 TR, `halkaarz.yml`): infoyatirim.com halka arz tablosundan `halkaarz/liste.json` üretir (talep günleri, fiyat, dağıtım yöntemi, katılım endeksine uygunluk). Katılıma uygun yeni arz ya da yarın başlayan talep toplama varsa Telegram'a yazar. Tablo okunamazsa eski dosya korunur ve iş akışı hata verir.

## Altın makası
`piyasa/altin_makas.json`: kurumlara göre gram altın alış/satış fiyatı ve makas (satış − alış, satışa oranı %). `scripts/altin_makas.py` doviz.com'daki banka kurları tablosundan okur; piyasa işinde 2 saatte bir çalışır. Tablo okunamazsa eski dosya kalır. Liste en dar makastan geniş olana sıralıdır; `katilim` alanı katılım bankalarını işaretler.

## Fon fiyat geçmişi
`piyasa/fon_gecmis.json`: katılım fonlarının (yatırım + BES) son ~1 yıllık günlük fiyatları, TEFAS'tan. Fon listesi işi (`scripts/piyasa.py`, hafta içi 11:23 ve 20:13 TR) zaten indirdiği son 8 günün satırlarını ekler; TEFAS'a ek istek gitmez. Biçim: ilk satır başlık ve günler, sonra her fon ayrı satırda (`"KOD":[fiyat, …]`, günlerle aynı sırada, fiyatı olmayan gün `null`). İlk kurulum ya da uzun boşluk: `python3 scripts/fon_gecmis.py --doldur` (~5 dk).

## Zamanlama
GitHub zamanlanmış işleri dakikasında başlatmaz. 20 Aralık 2026'ya kadar 30-90 dakika, o günden beri 5-7 saat geç başlatıyor (nedeni açıklanmadı). Çalışma kayıtlarına göre bu durumda tek cron satırına yazılmış saatlerden (`23 5,9,13`), önceki gecikirken geçenler hiç çalışmıyor; ayrı satırlar birbirini beklemiyor. Bu yüzden sık gereken işlerde saatler ayrı satırdadır ve gece satırları vardır. Gerçek başlangıçlar: Actions sekmesi.

## Şifreli veri dosyaları
Kaynaklarının koşulları yeniden yayına izin vermeyen dosyalar depoda yalnız şifreli durur (AES-256-GCM, hedef listesiyle aynı `HEDEF_ANAHTAR`; ayrıntı `scripts/hedef_sifre.py`):
- `bilanco/temel.enc.json`, `bilanco/puanlar.enc.json` — İş Yatırım mali tablolarından bilanço serileri ve puanlar.
- `piyasa/araclar.enc.json` — Yahoo Finance'ten döviz/altın/endeks/kripto getirileri.
- `arindirma/endeks.enc.json` — Yahoo kapanışlarından arındırmasız katılım serisi.

Her dosya kendi etiketiyle şifrelenir; uygulama (`finans-app/src/invest/sifreliVeri.ts`) aynı etiketlerle açar. Betikler yazarken açık halini siler. Eski açık dosyalar git geçmişinde durur.

## Web sayfası
- `web-sayfa` dalı: derlenmiş web sayfası (kaynağı finans-app/web). Verileri bu depodan okur, şifreli dosyaları tarayıcıda açar.
- `web/anahtar.json`: veri anahtarının web parolasıyla kilitli hali; `scripts/web_anahtar.py` üretir. Secret `WEB_PAROLA` (en az 20 karakter, rastgele) eklenince ya da değişince Actions → "Web anahtari" → Run workflow. `HEDEF_ANAHTAR` değişmez.
