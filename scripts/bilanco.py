#!/usr/bin/env python3
"""Katılım Tüm şirketlerinin son bilançosundan 10 üzerinden kurallı puan.
Kaynak: İş Yatırım mali tablolar (KAP'a bildirilen finansal tablolar, XI_29 formatı).
Puan (her biri 0–2):
  1. Kârlılık     : özkaynak kârlılığı (son 12 ay net kâr / özkaynak)            ≥%25 → 2, ≥%10 → 1
  2. Kâr marjı    : son 12 ay net kâr / son 12 ay satış                         ≥%10 → 2, ≥%3 → 1
  3. Borçluluk    : net borç / FAVÖK (son 12 ay)                                 net nakit ya da ≤1 → 2, ≤3 → 1
  4. Likidite     : cari oran (dönen varlık / kısa vadeli borç)                  ≥1,5 → 2, ≥1 → 1
  5. Büyüme       : satışların geçen yılın aynı dönemine göre enflasyondan arındırılmış değişimi  ≥%5 → 2, ≥−%5 → 1
Enflasyon muhasebesi: kaynak, geçen yılın ara dönem gelir ve nakit akışı sütunlarını bir yıl sonrasının parasıyla (düzeltilmiş)
verir; yani geçen yılla kıyas zaten reeldir. Son yıl sonu sütunu (gelir ve bilanço) son dönemin, önceki yıl sonu bir sonraki
yıl sonunun parasıyladır. Düzeltme yapmayan (geçerli para birimi döviz olan) şirketlerde ara dönemler nominaldir ama yıl sonu
sütunu yine taşınmış gelir. Bu kurallar kaynağın belgesinden değil, 2026-12'de sayılardan çıkarıldı:
gelir/bilanço kârı oranının TÜFE'ye eşitliği ve yıl sonu çeyreğinin komşu çeyreklerle tutarlılığı (234 şirketin ortancası).
Çıktı: bilanco/puanlar.enc.json ve bilanco/temel.enc.json (şifreli; bkz. hedef_sifre.py) (15 çeyreğe kadar, son dönemin parasıyla, milyon ₺). Eğitim amaçlıdır; yatırım tavsiyesi değildir."""
import json, os, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36', 'Accept-Language': 'tr-TR'}
TR = timezone(timedelta(hours=3))
OUT = 'bilanco'
URL = 'https://www.isyatirim.com.tr/_layouts/15/IsYatirim.Website/Common/Data.aspx/MaliTablo'

SURE_SN = 25 * 60      # toplam süre; normalde 4-10 dakika sürer
UST_USTE_HATA = 12     # kaynak bu kadar istekte üst üste yanıt vermezse bırakılır
HATA_ORANI = 0.2       # bundan fazla şirket okunamazsa dosyalar yazılmaz, iş hata verir
_bitis = [float('inf')]
_ust_uste = [0]

class Birakildi(Exception): pass

def get_json(u, timeout=40):
    try: d = _get_json(u, timeout)
    except Birakildi: raise
    except Exception: _ust_uste[0] += 1; raise
    _ust_uste[0] = 0
    return d

def _get_json(u, timeout):
    for a in range(4):
        if time.monotonic() > _bitis[0]: raise Birakildi('süre doldu')
        if _ust_uste[0] >= UST_USTE_HATA: raise Birakildi('kaynak yanıt vermiyor')
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=timeout).read().decode('utf-8', 'replace'))
        except Exception:
            if a == 3: raise
            time.sleep(5 * (a + 1))

def table(code, periods, group='XI_29'):
    """periods: [(yıl, ay)] en fazla 4 → {kalem: [değer|None, ...]}"""
    q = {'companyCode': code, 'exchange': 'TRY', 'financialGroup': group}
    for i, (y, p) in enumerate(periods[:4], 1): q[f'year{i}'] = y; q[f'period{i}'] = p
    d = get_json(URL + '?' + urllib.parse.urlencode(q))
    out = {}
    for r in d.get('value') or []:
        vals = []
        for i in range(1, len(periods[:4]) + 1):
            v = r.get(f'value{i}')
            try: vals.append(float(v) if v not in (None, '') else None)
            except ValueError: vals.append(None)
        out[r['itemCode']] = vals
    return out

def col(t, i):
    return {k: v[i] for k, v in t.items()}

def has(c):
    return c.get('1BL') not in (None, 0) or c.get('3C') not in (None, 0)

def prev_q(y, p):
    return (y, p - 3) if p > 3 else (y - 1, 12)

def latest_table(code, now):
    """Son açıklanan dönemi bul; aynı istekte geçen yıl sonu ve geçen yılın aynı dönemi de gelir (çoğu şirkette tek istek)"""
    y, p = now.year, (now.month - 1) // 3 * 3 or 12
    if p == 12 and now.month <= 3: y -= 1
    for _ in range(6):
        t = table(code, [(y, p), (y - 1, 12), (y - 1, p), prev_q(y, p)])
        if has(col(t, 0)): return (y, p), t
        if not t: return None  # şirket bu tabloda yok
        y, p = prev_q(y, p)
        time.sleep(0.3)
    return None

def g(c, k):
    v = c.get(k)
    return v if v is not None else 0.0

def ttm(cur, fy, same, k, p, f=1.0):
    """Son 12 ay: yıl içi birikimli + geçen yıl tamamı × f − geçen yılın aynı dönemi. f: yıl sonu sütununu diğerlerinin parasına getirir"""
    if p == 12: return g(cur, k)
    return g(cur, k) + g(fy, k) * f - g(same, k)

def endeks(tufe):
    """Aylık değişimlerden fiyat endeksi: {'2026-09': 5.4, …}"""
    x, out = 1.0, {}
    for k in sorted(tufe['aylik']):
        x *= 1 + tufe['aylik'][k] / 100
        out[k] = x
    return out

def tasi(idx, a, b):
    """(yıl, ay) a parasını b parasına çeviren çarpan; açıklanmamış ay için son açıklanan kullanılır"""
    son = max(idx)
    f = lambda d: idx.get(min(f'{d[0]}-{d[1]:02d}', son))
    return f(b) / f(a) if f(a) and f(b) else 1.0

ILK = (2023, 12)  # enflasyon muhasebesinin ilk raporu

def duzeltmeli(kolon, son, idx):
    """Şirket enflasyon düzeltmesi yapıyor mu? Ara dönemde bilanço kârı (2OCF) kendi parasıyla, gelir tablosu kârı (3Z) bir yıl
    sonrasının parasıyla gelir: oran TÜFE'ye eşitse yapıyor, 1 ise yapmıyor. Belirsizse yapıyor sayılır (zorunlu uygulama)."""
    evet = hayir = 0
    for (y, p), c in kolon.items():
        if p == 12 or (y + 1, p) > son or (y, p) < ILK: continue
        a, b = c.get('3Z'), c.get('2OCF')
        if not a or not b: continue
        o = a / b
        if abs(o / tasi(idx, (y, p), (y + 1, p)) - 1) < 0.015: evet += 1
        elif abs(o - 1) < 0.005: hayir += 1
    return not (hayir > evet)

AKIS = {'satis': '3C', 'brut': '3D', 'faal': '3DF', 'amort': '4B', 'net': '3Z', 'nakit': '4C', 'yatirim': '4CAI', 'finGider': '4BB'}
STOK = {'ozk': '2N', 'varlik': '1BL', 'donen': '1A', 'kvb': '2A', 'alacak': '1AC', 'stok': '1AF'}

def seri(kolon, son, duz, idx):
    """Çeyreklik akışlar ve dönem sonu bakiyeleri, hepsi son dönemin parasıyla (milyon ₺), eskiden yeniye"""
    def yil_sonu(y):  # yıl sonu sütununun parası
        if (y, 12) == son or (not duz and y < 2024): return (y, 12)
        return min((y + 1, 12), son)
    def akis_para(y, p):
        if p == 12: return yil_sonu(y)
        return (y + 1, p) if duz and ILK <= (y + 1, p) <= son else (y, p)
    def stok_para(y, p): return yil_sonu(y) if p == 12 else (y, p)
    donem = sorted(d for d in kolon if has(kolon[d]) and d >= (2023, 3))
    out = {'q': []}
    for k in list(AKIS) + list(STOK) + ['borc', 'nakitVar']: out[k] = []
    mn = lambda v: None if v is None else round(v / 1e6, 1 if abs(v) < 1e8 else 0)
    for (y, p) in donem:
        c, once = kolon[(y, p)], kolon.get((y, p - 3)) if p > 3 else None
        if p > 3 and not (once and has(once)): continue  # tek çeyrek ayrılamaz
        out['q'].append(f'{y}/{p}')
        for ad, k in AKIS.items():
            if duz:
                v = g(c, k) * tasi(idx, akis_para(y, p), son) - (g(once, k) * tasi(idx, akis_para(y, p - 3), son) if once else 0)
            else:
                v = (g(c, k) * tasi(idx, akis_para(y, p), (y, p)) - (g(once, k) if once else 0)) * tasi(idx, (y, p), son)
            out[ad].append(mn(v))
        f = tasi(idx, stok_para(y, p), son) if (y, p) >= ILK or not duz else None  # düzeltmesiz eski bilanço kıyaslanmaz
        for ad, k in STOK.items(): out[ad].append(mn(g(c, k) * f) if f else None)
        out['borc'].append(mn((g(c, '2AA') + g(c, '2BA')) * f) if f else None)
        out['nakitVar'].append(mn((g(c, '1AA') + g(c, '1AB')) * f) if f else None)
    return out

def temel(code, son, t1, idx):
    """Son dönemden geriye 16 dönem (4 istek) → çeyreklik seri"""
    donemler, d = [], son
    for _ in range(16): donemler.append(d); d = prev_q(*d)
    kolon = {}
    for i in range(0, 16, 4):
        t = table(code, donemler[i:i + 4])
        for j, dd in enumerate(donemler[i:i + 4]):
            c = col(t, j)
            if has(c): kolon[dd] = c
    duz = duzeltmeli(kolon, son, idx)
    s = seri(kolon, son, duz, idx)
    if len(s['q']) < 1: return None
    return {'donem': f'{son[0]}/{son[1]}', 'duz': duz, 'pay': round(g(col(t1, 0), '2OA')), **s}

def score(v, two, one, higher=True):
    if v is None: return 0
    return (2 if v >= two else 1 if v >= one else 0) if higher else (2 if v <= two else 1 if v <= one else 0)

def analyse(code, lt, idx, duz):
    (y, p), t1 = lt
    cur, fy, same = col(t1, 0), col(t1, 1), col(t1, 2)
    # Tanımlar uygulamadaki bilanço sekmesiyle aynı (src/invest/fin.ts computeFin + scoreFin)
    f = 1.0 if duz else tasi(idx, (y, p), (y - 1, 12))  # düzeltmesizde ara dönemler nominal, yıl sonu taşınmış: geri al
    if p == 12 and not duz: same = {k: v and v * tasi(idx, (y, 12), (y - 1, 12)) for k, v in same.items()}
    sales = g(cur, '3C')
    sales_ly = g(same, '3C')
    net = ttm(cur, fy, same, '3Z', p, f) or ttm(cur, fy, same, '3L', p, f)
    ltm_sales = ttm(cur, fy, same, '3C', p, f)
    favok = ttm(cur, fy, same, '3DF', p, f) + ttm(cur, fy, same, '4B', p, f)
    eq = g(cur, '2N')
    debt = g(cur, '2AA') + g(cur, '2BA')
    cash = g(cur, '1AA') + g(cur, '1AB')
    net_debt = debt - cash
    cl = g(cur, '2A')

    roe = net / eq * 100 if eq > 0 else None
    margin = net / ltm_sales * 100 if ltm_sales > 0 else None
    if net_debt <= 0: nd_e = 0.0
    elif favok > 0: nd_e = net_debt / favok
    else: nd_e = None  # borçlu ve FAVÖK negatif
    current = g(cur, '1A') / cl if cl > 0 else None
    growth = None
    if sales_ly > 0 and sales > 0:
        growth = (sales / sales_ly / (1.0 if duz else tasi(idx, (y - 1, p), (y, p))) - 1) * 100
    if eq <= 0 and sales <= 0: return None
    pts = {
        'karlilik': score(roe, 25, 10),
        'marj': score(margin, 10, 3),
        'borc': 2 if nd_e is not None and nd_e <= 1 else 1 if nd_e is not None and nd_e <= 3 else 0,
        'likidite': score(current, 1.5, 1.0),
        'buyume': score(growth, 5, -5),
    }
    if eq <= 0: pts['karlilik'] = 0  # özkaynak eksi: kârlılık anlamsız
    r1 = lambda v, d=1: None if v is None else round(v, d)
    return {
        'donem': f'{y}/{p}',
        'puan': sum(pts.values()),
        'puanlar': pts,
        'metrik': {'roe': r1(roe), 'marj': r1(margin), 'netBorcFavok': r1(nd_e, 2), 'cari': r1(current, 2), 'reelBuyume': r1(growth)},
        'tutar': {'satis': round(ltm_sales), 'netKar': round(net), 'ozkaynak': round(eq), 'netBorc': round(net_debt), 'favok': round(favok), 'varlik': round(g(cur, '1BL'))},
    }

def main():
    now = datetime.now(TR)
    codes = json.load(open('katilim/endeks.json'))['tum']
    idx = endeks(json.load(open('tufe.json')))
    only = [a for a in sys.argv[1:] if not a.startswith('-')]
    if only: codes = only
    from hedef_sifre import veri_oku, veri_yaz  # depoda yalnız şifreli durur (kaynak yeniden yayına izin vermiyor)
    old = {}
    try: old = veri_oku(f'{OUT}/puanlar')['sirketler']
    except Exception: pass
    eski = {}
    try: eski = veri_oku(f'{OUT}/temel')['sirketler']
    except Exception: pass
    res, fail, seriler, hatali = {}, [], {}, []
    _bitis[0] = time.monotonic() + SURE_SN
    def one(c):
        try:
            lt = latest_table(c, now)
            if not lt: return c, None, None
            s = eski.get(c)
            if not s or s['donem'] != f'{lt[0][0]}/{lt[0][1]}': s = temel(c, lt[0], lt[1], idx)  # yeni bilanço gelince yeniden
            if s: seriler[c] = s
            return c, analyse(c, lt, idx, s['duz'] if s else True), None
        except Exception as e:
            return c, None, e
    with ThreadPoolExecutor(max_workers=4) as ex:  # 4 paralel istek; kaynak yavaş yanıt veriyor
        for i, (c, r, err) in enumerate(ex.map(one, codes)):
            if r: res[c] = r
            else:
                fail.append(c)
                if err is not None:
                    hatali.append(c)
                    if c in old: res[c] = old[c]  # okunamazsa geçen haftanın verisi kalsın
                    if c in eski: seriler.setdefault(c, eski[c])
                    print('hata', c, err, file=sys.stderr)
            if i % 25 == 0: print(i, c, res.get(c, {}).get('puan'), flush=True)
    if only:
        print(json.dumps({c: [res.get(c), seriler.get(c)] for c in codes}, ensure_ascii=False)); return
    if len(hatali) > len(codes) * HATA_ORANI:  # eski veri kalsın, tarihi de yeni görünmesin
        sys.exit(f'{len(hatali)}/{len(codes)} şirket okunamadı; dosyalar değiştirilmedi')
    if len(res) < len(old) * (1 - HATA_ORANI):  # kaynak hata yerine boş tablo döndürürse
        sys.exit(f'yalnız {len(res)} şirket okundu (öncekinde {len(old)}); dosyalar değiştirilmedi')
    os.makedirs(OUT, exist_ok=True)
    doc = {
        'guncelleme': now.strftime('%Y-%m-%dT%H:%M'),
        'kaynak': 'İş Yatırım mali tablolar (KAP bildirimleri)',
        'kural': 'Kârlılık, kâr marjı, borçluluk, likidite, reel büyüme; her biri 0-2 puan',
        'okunamayan': sorted(set(fail) - set(res)),
        'sirketler': res,
    }
    veri_yaz(f'{OUT}/puanlar', doc)
    tdoc = {'guncelleme': doc['guncelleme'], 'kaynak': doc['kaynak'], 'birim': 'milyon ₺, her şirketin son döneminin parasıyla', 'sirketler': {c: seriler[c] for c in sorted(seriler)}}
    veri_yaz(f'{OUT}/temel', tdoc)
    print('tamam', len(res), 'okunamayan', len(doc['okunamayan']))

if __name__ == '__main__':
    main()
