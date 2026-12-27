#!/usr/bin/env python3
"""Tüm TEFAS fonları (yatırım + emeklilik) getirileri ve döviz/altın/kripto/endeks özetleri.
Çıktılar: piyasa/fonlar.json, piyasa/araclar.enc.json (şifreli; bkz. hedef_sifre.py). Yalnız fiyat ve getiri sayıları yazılır."""
import json, os, re, sys, time, urllib.request
from datetime import datetime, timedelta, timezone

TEFAS = 'https://www.tefas.gov.tr/api/funds/fonGnlBlgSiraliGetir'
HDR = {'Accept': 'application/json, text/plain, */*', 'Content-Type': 'application/json', 'Origin': 'https://www.tefas.gov.tr',
       'Referer': 'https://www.tefas.gov.tr/tr/fon-verileri', 'User-Agent': 'Mozilla/5.0 (finans-veri egitim uygulamasi)'}
TR = timezone(timedelta(hours=3))

def tefas(kind, start, end):
    body = json.dumps({'fonTipi': kind, 'fonKodu': None, 'aramaMetni': None, 'fonTurKod': None, 'fonGrubu': None, 'sfonTurKod': None,
                       'fonTurAciklama': None, 'kurucuKod': None, 'basTarih': start.strftime('%Y%m%d'), 'bitTarih': end.strftime('%Y%m%d'),
                       'basSira': 1, 'bitSira': 100000, 'dil': 'TR', 'sFonTurKod': '', 'fonKod': '', 'fonGrup': '', 'fonUnvanTip': ''}).encode()
    for attempt in range(4):
        try:
            r = urllib.request.urlopen(urllib.request.Request(TEFAS, data=body, headers=HDR), timeout=90)
            d = json.loads(r.read().decode('utf-8'))
            return d.get('resultList') or []
        except urllib.error.HTTPError as e:
            if e.code == 429: time.sleep(30); continue
            raise
        except Exception:
            if attempt == 3: raise
            time.sleep(10)
    return []

def last_on_or_before(rows, target):
    """kod -> (tarih, fiyat, satır) hedef güne kadar olan son fiyat"""
    out = {}
    t = target.strftime('%Y-%m-%d')
    for r in rows:
        d = str(r.get('tarih', ''))[:10]
        if not d or d > t or not r.get('fiyat'): continue
        k = r['fonKodu']
        if k not in out or d > out[k][0]: out[k] = (d, float(r['fiyat']), r)
    return out

FOLD = str.maketrans('ÇĞİIÖŞÜçğıiöşü', 'CGIIOSUCGIIOSU')
def kategori(ad):
    a = ad.upper().translate(FOLD)
    for key, lab in [('PARA PIYASASI', 'Para piyasası'), ('ALTIN', 'Altın'), ('KIYMETLI MADEN', 'Kıymetli maden'), ('GUMUS', 'Kıymetli maden'),
                     ('HISSE SENEDI YOGUN', 'Hisse yoğun'), ('HISSE', 'Hisse'), ('SERBEST', 'Serbest'), ('FON SEPETI', 'Fon sepeti'), ('KATILIM', 'Katılım'),
                     ('EUROBOND', 'Eurobond'), ('DOVIZ', 'Döviz'), ('KISA VADELI', 'Kısa vadeli borçlanma'), ('BORCLANMA', 'Borçlanma araçları'), ('KIRA SERTIFIKA', 'Kira sertifikası'),
                     ('DEGISKEN', 'Değişken'), ('KARMA', 'Karma'), ('ENDEKS', 'Endeks'), ('GIRISIM', 'Girişim sermayesi'), ('GAYRIMENKUL', 'Gayrimenkul'),
                     ('BASLANGIC', 'Başlangıç (BES)'), ('KATKI', 'Emeklilik katkı'), ('STANDART', 'Emeklilik standart'), ('OKS', 'Otomatik katılım')]:
        if key in a: return lab
    return 'Diğer'

def funds(son_satirlar):
    """Fon listesi. Son 8 günün ham satırları son_satirlar'a da eklenir (fon_gecmis.py)"""
    now = datetime.now(TR).replace(hour=0, minute=0, second=0, microsecond=0)
    targets = {'son': now, '1a': now - timedelta(days=30), '3a': now - timedelta(days=91), '6a': now - timedelta(days=182), '1y': now - timedelta(days=365),
               'ybb': datetime(now.year - 1, 12, 31, tzinfo=TR)}
    out = {}
    for kind in ('YAT', 'EMK'):
        snaps = {}
        for name, t in targets.items():
            rows = tefas(kind, t - timedelta(days=8), t)
            snaps[name] = last_on_or_before(rows, t)
            print(kind, name, len(rows), len(snaps[name]), flush=True)
            if name == 'son':
                son_satirlar += rows
                # önceki iş günü (günlük değişim) aynı pencereden
                prev = {}
                for r in rows:
                    d = str(r.get('tarih', ''))[:10]
                    k = r['fonKodu']
                    if k in snaps['son'] and d < snaps['son'][k][0] and r.get('fiyat') and (k not in prev or d > prev[k][0]): prev[k] = (d, float(r['fiyat']))
                snaps['onceki'] = prev
            time.sleep(12)  # TEFAS: dakikada ~6 istek
        for code, (d, p, r) in snaps['son'].items():
            ret = lambda key: round((p / snaps[key][code][1] - 1) * 100, 2) if code in snaps.get(key, {}) and snaps[key][code][1] else None
            ad = str(r.get('fonUnvan', code)).strip()
            out[code] = {'ad': ad, 'tip': kind, 'kat': kategori(ad), 'fiyat': p, 'tarih': d,
                         'g1': ret('onceki'), 'a1': ret('1a'), 'a3': ret('3a'), 'a6': ret('6a'), 'y1': ret('1y'), 'ybb': ret('ybb'),
                         'buyukluk': round(float(r.get('portfoyBuyukluk') or 0)), 'yatirimci': int(r.get('kisiSayisi') or 0)}
    return out

def yahoo(sym, rng='2y'):
    for _ in range(3):
        try:
            r = urllib.request.urlopen(urllib.request.Request(f'https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range={rng}&interval=1d', headers={'User-Agent': 'Mozilla/5.0'}), timeout=40)
            res = json.loads(r.read())['chart']['result'][0]
            return [(datetime.fromtimestamp(t, TR).strftime('%Y-%m-%d'), c) for t, c in zip(res['timestamp'], res['indicators']['quote'][0]['close']) if c]
        except Exception:
            time.sleep(3)
    return []

def combine(a, b, f):
    m = dict(b); out = []; last = None
    for d, x in a:
        if d in m: last = m[d]
        if last: out.append((d, f(x, last)))
    return out

def returns(series):
    if len(series) < 2: return None
    d, p = series[-1]
    def at(days=None, date=None):
        t = date or (datetime.strptime(d, '%Y-%m-%d') - timedelta(days=days)).strftime('%Y-%m-%d')
        c = [x for x in series if x[0] <= t]
        return round((p / c[-1][1] - 1) * 100, 2) if c else None
    return {'fiyat': round(p, 4), 'tarih': d, 'g1': round((p / series[-2][1] - 1) * 100, 2), 'a1': at(30), 'a3': at(91), 'a6': at(182), 'y1': at(365), 'ybb': at(date=f'{int(d[:4]) - 1}-12-31')}

def instruments():
    usd = yahoo('TRY=X'); eur = yahoo('EURTRY=X'); gbp = yahoo('GBPTRY=X')
    gold = combine(yahoo('GC=F'), usd, lambda o, u: o * u / 31.1035)
    silver = combine(yahoo('SI=F'), usd, lambda o, u: o * u / 31.1035)
    items = [
        ('XU100', 'BIST 100 endeksi', 'endeks', yahoo('XU100.IS')), ('XU030', 'BIST 30 endeksi', 'endeks', yahoo('XU030.IS')),
        ('USD', 'Dolar / TL', 'doviz', usd), ('EUR', 'Euro / TL', 'doviz', eur), ('GBP', 'Sterlin / TL', 'doviz', gbp),
        ('GRAM', 'Gram altın (ons × dolar)', 'emtia', gold), ('GUMUS', 'Gram gümüş', 'emtia', silver), ('BRENT', 'Brent petrol ($)', 'emtia', yahoo('BZ=F')),
        ('BTC', 'Bitcoin (TL)', 'kripto', combine(yahoo('BTC-USD'), usd, lambda x, u: x * u)), ('ETH', 'Ethereum (TL)', 'kripto', combine(yahoo('ETH-USD'), usd, lambda x, u: x * u)),
        ('SOL', 'Solana (TL)', 'kripto', combine(yahoo('SOL-USD'), usd, lambda x, u: x * u)),
        ('SPX', 'S&P 500 ($)', 'yurtdisi', yahoo('^GSPC')), ('NDX', 'Nasdaq 100 ($)', 'yurtdisi', yahoo('^NDX')),
    ]
    return {code: {'ad': ad, 'tur': tur, **(returns(s) or {})} for code, ad, tur, s in items if s}

def main():
    os.makedirs('piyasa', exist_ok=True)
    stamp = datetime.now(TR).strftime('%Y-%m-%dT%H:%M')
    ins = instruments()
    if len(ins) >= 6:
        from hedef_sifre import veri_yaz  # depoda yalnız şifreli durur (kaynak yeniden yayına izin vermiyor)
        veri_yaz('piyasa/araclar', {'guncelleme': stamp, 'kaynak': 'Yahoo Finance (gecikmeli kapanış)', 'araclar': ins})
    print('araç', len(ins), flush=True)
    if '--fonsuz' in sys.argv: return
    satirlar = []
    f = funds(satirlar)
    if len(f) < 500: print('fon az', len(f), file=sys.stderr); sys.exit(1)
    json.dump({'guncelleme': stamp, 'kaynak': 'TEFAS', 'fonSayisi': len(f), 'fonlar': f}, open('piyasa/fonlar.json', 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))
    print('fon', len(f))
    try:
        import fon_gecmis
        fon_gecmis.guncelle(satirlar, stamp, tefas)
    except Exception as e:  # geçmiş güncellenemese de günün fiyatları yayınlanır; saglik.py eskiyen dosyayı haber verir
        print('fon geçmişi güncellenemedi:', e, file=sys.stderr)

if __name__ == '__main__':
    main()
