#!/usr/bin/env python3
"""Katılım Tüm şirketlerinin son bilançosundan 10 üzerinden kurallı puan.
Kaynak: İş Yatırım mali tablolar (KAP'a bildirilen finansal tablolar, XI_29 formatı).
Puan (her biri 0–2):
  1. Kârlılık     : özkaynak kârlılığı (son 12 ay net kâr / özkaynak)            ≥%25 → 2, ≥%10 → 1
  2. Kâr marjı    : son 12 ay net kâr / son 12 ay satış                         ≥%10 → 2, ≥%3 → 1
  3. Borçluluk    : net borç / FAVÖK (son 12 ay)                                 net nakit ya da ≤1 → 2, ≤3 → 1
  4. Likidite     : cari oran (dönen varlık / kısa vadeli borç)                  ≥1,5 → 2, ≥1 → 1
  5. Büyüme       : satışların geçen yılın aynı dönemine göre enflasyondan arındırılmış değişimi  ≥%5 → 2, ≥−%5 → 1
Çıktı: bilanco/puanlar.json. Eğitim amaçlıdır; yatırım tavsiyesi değildir."""
import json, os, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36', 'Accept-Language': 'tr-TR'}
TR = timezone(timedelta(hours=3))
OUT = 'bilanco'
URL = 'https://www.isyatirim.com.tr/_layouts/15/IsYatirim.Website/Common/Data.aspx/MaliTablo'

def get_json(u, timeout=40):
    for a in range(4):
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

def ttm(cur, fy, same, k, p):
    """Son 12 ay: yıl içi birikimli + geçen yıl tamamı − geçen yılın aynı dönemi"""
    if p == 12: return g(cur, k)
    return g(cur, k) + g(fy, k) - g(same, k)

def tufe_yoy(tufe, y, p):
    """(yıl, ay) itibarıyla yıllık TÜFE (%), yoksa en yakın önceki"""
    yil = tufe.get('yillik') or {}
    ym = f'{y}-{p:02d}'
    keys = sorted(k for k in yil if k <= ym)
    return yil[keys[-1]] if keys else None

def score(v, two, one, higher=True):
    if v is None: return 0
    return (2 if v >= two else 1 if v >= one else 0) if higher else (2 if v <= two else 1 if v <= one else 0)

def analyse(code, now, tufe):
    lt = latest_table(code, now)
    if not lt: return None
    (y, p), t1 = lt
    cur, fy, same = col(t1, 0), col(t1, 1), col(t1, 2)
    # Tanımlar uygulamadaki bilanço sekmesiyle aynı (src/invest/fin.ts computeFin + scoreFin)
    sales = g(cur, '3C')
    sales_ly = g(same, '3C')
    net = ttm(cur, fy, same, '3Z', p) or ttm(cur, fy, same, '3L', p)
    ltm_sales = ttm(cur, fy, same, '3C', p)
    favok = ttm(cur, fy, same, '3DF', p) + ttm(cur, fy, same, '4B', p)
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
        inf = tufe_yoy(tufe, y, p)
        growth = ((sales / sales_ly) / (1 + inf / 100) - 1) * 100 if inf is not None else None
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
    tufe = json.load(open('tufe.json'))
    only = [a for a in sys.argv[1:] if not a.startswith('-')]
    if only: codes = only
    old = {}
    try: old = json.load(open(f'{OUT}/puanlar.json'))['sirketler']
    except Exception: pass
    res, fail = {}, []
    def one(c):
        try:
            return c, analyse(c, now, tufe), None
        except Exception as e:
            return c, None, e
    with ThreadPoolExecutor(max_workers=4) as ex:  # 4 paralel istek; kaynak yavaş yanıt veriyor
        for i, (c, r, err) in enumerate(ex.map(one, codes)):
            if r: res[c] = r
            else:
                fail.append(c)
                if err is not None:
                    if c in old: res[c] = old[c]  # okunamazsa geçen haftanın verisi kalsın
                    print('hata', c, err, file=sys.stderr)
            if i % 25 == 0: print(i, c, res.get(c, {}).get('puan'), flush=True)
    if only:
        print(json.dumps({c: res.get(c) for c in codes}, ensure_ascii=False, indent=1)); return
    os.makedirs(OUT, exist_ok=True)
    doc = {
        'guncelleme': now.strftime('%Y-%m-%dT%H:%M'),
        'kaynak': 'İş Yatırım mali tablolar (KAP bildirimleri)',
        'kural': 'Kârlılık, kâr marjı, borçluluk, likidite, reel büyüme; her biri 0-2 puan',
        'okunamayan': sorted(set(fail) - set(res)),
        'sirketler': res,
    }
    json.dump(doc, open(f'{OUT}/puanlar.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    print('tamam', len(res), 'okunamayan', len(doc['okunamayan']))

if __name__ == '__main__':
    main()
