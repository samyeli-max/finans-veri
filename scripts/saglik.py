"""Veri tazeliği kontrolü (R1).

Uygulamanın okuduğu JSON dosyalarının `guncelleme` alanına bakar. Bir dosya
beklenenden uzun süre güncellenmemişse (iş akışı sessizce bozulmuşsa) Telegram'a
tek bir uyarı gönderir. Her şey yolundaysa mesaj atmaz.

Yerel deneme:  python3 scripts/saglik.py --kuru   (mesaj göndermeden yazdırır)
"""
import json, os, sys
from datetime import datetime, timedelta, timezone

TR = timezone(timedelta(hours=3))

# dosya -> (alan, en fazla kaç gün eski olabilir, açıklama)
# Hafta içi çalışan işler için sınır, hafta sonu + resmi tatili kaldıracak kadar geniş.
BEKLENEN = {
    'piyasa/araclar.enc.json': ('guncelleme', 1, 'döviz/altın/endeks (2 saatte bir)'),
    'piyasa/fonlar.json': ('guncelleme', 6, 'TEFAS fon fiyatları'),
    'piyasa/fon_gecmis.json': ('guncelleme', 12, 'katılım fonlarının fiyat geçmişi'),  # yalnız yeni fiyat gelince yazılır; uzun bayram
    'piyasa/altin_makas.json': ('guncelleme', 2, 'kurumlara göre altın'),
    'halkaarz/liste.json': ('guncelleme', 2, 'halka arz listesi'),
    'hedef/tum.enc.json': ('guncelleme', 6, 'hedef fiyatlar (şifreli)'),
    'rapor/liste.json': ('guncelleme', 2, 'aracı kurum raporları'),
    'degisim/olaylar.json': ('guncelleme', 6, 'hedef/rapor değişimleri'),
    'katilim/endeks.json': ('guncelleme', 6, 'katılım endeksi üyeleri'),
    'arindirma/endeks.enc.json': ('guncelleme', 6, 'arındırmasız endeks'),
    'arindirma/uyeler.json': ('guncelleme', 15, 'KAP uygunluk formları'),
    'bilanco/puanlar.enc.json': ('guncelleme', 10, 'bilanço puanları'),
    'tatil/tatiller.json': ('guncelleme', 15, 'resmi tatiller'),
    'kampanyalar.json': ('tarih', 3, 'kampanyalar (günlük izleme)'),
}


def zaman(deger):
    s = str(deger)[:16]
    for bicim in ('%Y-%m-%dT%H:%M', '%Y-%m-%d'):
        try:
            return datetime.strptime(s[:len(datetime.now().strftime(bicim))], bicim).replace(tzinfo=TR)
        except ValueError:
            pass
    return None


def kontrol(kok='.', simdi=None):
    simdi = simdi or datetime.now(TR)
    sorunlar = []
    for yol, (alan, gun, ad) in BEKLENEN.items():
        tam = os.path.join(kok, yol)
        if not os.path.exists(tam):
            continue  # henüz eklenmemiş veri (ör. yeni iş akışı) uyarı sebebi değil
        try:
            t = zaman(json.load(open(tam, encoding='utf8')).get(alan))
        except Exception:
            sorunlar.append(f'• {ad}: dosya okunamadı ({yol})'); continue
        if t is None:
            sorunlar.append(f'• {ad}: tarih alanı yok ({yol})'); continue
        yas = (simdi - t).total_seconds() / 86400
        if yas > gun:
            sorunlar.append(f'• {ad}: {int(yas)} gündür güncellenmedi (son {t:%d.%m %H:%M})')
    return sorunlar


def main():
    sorunlar = kontrol()
    if not sorunlar:
        print('Tüm veriler taze.'); return
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from degisim import gonder, esc
    metin = '⚠️ <b>Bazı veriler eskidi</b>\n\n' + '\n'.join(esc(x) for x in sorunlar) + \
        '\n\n<i>GitHub › finans-veri › Actions sekmesinden ilgili işin son çalışmasına bakılabilir.</i>'
    print(metin)
    if '--kuru' not in sys.argv:
        gonder(metin)


if __name__ == '__main__':
    main()
