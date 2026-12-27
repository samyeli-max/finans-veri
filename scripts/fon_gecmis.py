#!/usr/bin/env python3
"""Katılım fonlarının (yatırım + BES) günlük fiyat geçmişi: piyasa/fon_gecmis.json, son ~1 yıl.

Telefon her fon için TEFAS'a ayrı ayrı sormasın diye tutulur (TEFAS dakikada ~6 isteğe izin veriyor).
Her gün piyasa.py'nin zaten indirdiği son 8 günlük satırlar eklenir; TEFAS'a ek istek gitmez.
İlk kurulum ya da uzun boşluk:  python3 scripts/fon_gecmis.py --doldur   (~5 dk, bir yıl)
"""
import json, os, re, sys, time
from datetime import datetime, timedelta, timezone

YOL = 'piyasa/fon_gecmis.json'
GUN = 260          # en çok bu kadar işlem günü tutulur (~1 yıl)
TR = timezone(timedelta(hours=3))
FOLD = str.maketrans('ÇĞİIÖŞÜçğıiöşü', 'CGIIOSUCGIIOSU')
KATILIM = re.compile(r'KATILIM|FAIZSIZ|ISLAMI|SUKUK|ICARE|KIRA SERTIFIKA')  # uygulamadaki isKatilimFund ile aynı


def oku(yol=YOL):
    """kod -> {tarih: fiyat}"""
    if not os.path.exists(yol): return {}
    d = json.load(open(yol, encoding='utf8'))
    return {k: {g: p for g, p in zip(d['gunler'], v) if p is not None} for k, v in d['fonlar'].items()}


def ekle(m, rows):
    """TEFAS satırlarını geçmişe ekler; katılım fonu olmayanlar alınmaz. Eklenen/değişen fiyat sayısını döndürür"""
    n = 0
    for r in rows:
        gun, kod = str(r.get('tarih', ''))[:10], str(r.get('fonKodu', '')).strip().upper()
        try: p = float(r.get('fiyat') or 0)
        except (TypeError, ValueError): continue
        if not kod or p <= 0 or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', gun): continue
        if kod not in m and not KATILIM.search(str(r.get('fonUnvan', '')).upper().translate(FOLD)): continue
        p = float(f'{p:.6g}')
        if m.setdefault(kod, {}).get(gun) != p: m[kod][gun] = p; n += 1
    return n


def yaz(m, stamp, yol=YOL):
    gunler = sorted({g for v in m.values() for g in v})[-GUN:]
    if not gunler: return 0
    # 45 gündür fiyatı gelmeyen (kapanmış) fon düşer
    sinir = (datetime.strptime(gunler[-1], '%Y-%m-%d') - timedelta(days=45)).strftime('%Y-%m-%d')
    fonlar = {k: v for k, v in sorted(m.items()) if max(v) >= sinir}
    bas = json.dumps({'guncelleme': stamp, 'kaynak': 'TEFAS', 'gunler': gunler}, ensure_ascii=False, separators=(',', ':'))
    # Her fon ayrı satırda: günlük değişiklik depoda küçük kalsın
    govde = ',\n'.join(f'{json.dumps(k)}:' + json.dumps([v.get(g) for g in gunler], separators=(',', ':')) for k, v in fonlar.items())
    with open(yol, 'w', encoding='utf8', newline='\n') as f: f.write(f'{bas[:-1]},"fonlar":{{\n{govde}\n}}}}\n')
    return len(fonlar)


def guncelle(rows, stamp, tefas=None, yol=YOL):
    """Günlük iş: son günlerin satırlarını ekler. Dosya yoksa kurmaz (önce --doldur).
    Son kayıt 7 günden eskiyse arayı tek istekle (tür başına) kapatır."""
    m = oku(yol)
    if not m: print('fon geçmişi yok; önce --doldur'); return
    son, simdi = max(max(v) for v in m.values()), datetime.now(TR)
    eksik = datetime.strptime(son, '%Y-%m-%d').replace(tzinfo=TR)
    if tefas and simdi - eksik > timedelta(days=7):
        for tip in ('YAT', 'EMK'): rows = rows + tefas(tip, max(eksik, simdi - timedelta(days=29)), simdi); time.sleep(12)
    n = ekle(m, rows)
    if not n: print('fon geçmişi: yeni fiyat yok'); return  # dosya değişmesin, telefonlar boşuna indirmesin
    print('fon geçmişi:', n, 'yeni fiyat,', yaz(m, stamp, yol), 'fon')


def doldur():
    from piyasa import tefas
    m, simdi = oku(), datetime.now(TR).replace(hour=0, minute=0, second=0, microsecond=0)
    for k in range(13):
        bit = simdi - timedelta(days=29 * k)
        for tip in ('YAT', 'EMK'):
            rows = tefas(tip, bit - timedelta(days=28), bit)
            print(tip, bit.strftime('%Y-%m-%d'), len(rows), 'satır', ekle(m, rows), 'fiyat', flush=True)
            time.sleep(11)  # TEFAS: dakikada ~6 istek
        yaz(m, datetime.now(TR).strftime('%Y-%m-%dT%H:%M'))


if __name__ == '__main__':
    if '--doldur' in sys.argv: doldur()
    else: print(__doc__)
