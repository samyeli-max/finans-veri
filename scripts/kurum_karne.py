"""Aracı kurum hedeflerinin karnesi. Kaynak site her kurumun yalnız SON hedefini gösterdiği için geçmişe dönük ölçüm yanlı olur
(hedefini yenileyen kurumun eskisi görünmez). Bu yüzden hedefler yayımlandıkları günlerde arşive alınır ve 90 gün sonra ölçülür.
Arşiv hedef listesi gibi şifreli durur: hedef/arsiv.enc.json. Özet, uygulamanın okuduğu şifreli belgeye `karne` olarak eklenir."""
import json, os, time, urllib.request
from datetime import date, datetime, timedelta, timezone

ARSIV = 'hedef/arsiv.enc.json'
TAZE = 10      # yalnız bu kadar gün içinde yayımlanmış hedef arşive girer (eskiler yanlı örneklem olur)
OLCUM = 90     # kaç gün sonra ölçülür
SAKLA = 730
OLUMLU = ('al', 'güçlü al', 'endeks üstü', 'fazla getiri', 'ekle', 'outperform', 'overweight')

def olumlu(t):
    t = (t or '').replace('I', 'ı').replace('İ', 'i').lower().strip()
    return t == 'al' or any(t.startswith(x) for x in OLUMLU[1:])

def seri(sembol):
    """[(gün, kapanış, en yüksek)] eskiden yeniye; bölünmeye göre düzeltilmiş"""
    u = f'https://query1.finance.yahoo.com/v8/finance/chart/{sembol}.IS?range=1y&interval=1d'
    j = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30).read())
    r = j['chart']['result'][0]; q = r['indicators']['quote'][0]
    return [((datetime.fromtimestamp(t, timezone.utc) + timedelta(hours=3)).strftime('%Y-%m-%d'), c, h or c)
            for t, c, h in zip(r['timestamp'], q['close'], q['high']) if c]

def gunde(s, g):
    """g gününde ya da öncesindeki son kapanış; 10 günden eskiyse yok"""
    x = [c for d, c, _ in s if d <= g]
    son = [d for d, _, _ in s if d <= g][-1:]
    return x[-1] if x and (date.fromisoformat(g) - date.fromisoformat(son[0])).days <= 10 else None

def ekle(kayit, doc, bugun):
    """Yeni yayımlanan hedefleri arşive ekler; kaç tane eklendiğini döndürür"""
    n = 0
    for kod, h in doc['hisseler'].items():
        for i in h['items']:
            if i['id'] in kayit or not i['tarih'] or not i['hedef'] or not h.get('fiyat'): continue
            if not 0 <= (bugun - date.fromisoformat(i['tarih'])).days <= TAZE: continue
            kayit[i['id']] = {'k': kod, 'kr': i['kurum'], 'h': i['hedef'], 't': i['tarih'], 'o': olumlu(i['tavsiye']), 'f': h['fiyat'], 'fg': h.get('fiyatTarih') or bugun.isoformat()}
            n += 1
    return n

def olc(x, s, endeks):
    """Bir hedefin 90 günlük sonucu: endekse göre fark (yüzde puan) ve hedefe değip değmediği; ölçülemiyorsa None"""
    son = (date.fromisoformat(x['t']) + timedelta(days=OLCUM)).isoformat()
    a, b, ia, ib, f = gunde(s, x['t']), gunde(s, son), gunde(endeks, x['t']), gunde(endeks, son), gunde(s, x['fg'])
    if not all((a, b, ia, ib, f)): return None
    oran = f / x['f']  # sonradan bölünme/bedelsiz olduysa hedef de aynı oranda küçülür
    if abs(oran - 1) < 0.05: oran = 1
    hedef = x['h'] * oran
    if not a / 3 < hedef < a * 3: return None
    en = [h for d, _, h in s if x['t'] < d <= son]
    return {'e': round((b / a - ib / ia) * 100, 1), 'u': int(max(en) >= hedef) if hedef >= a else int(min(c for d, c, _ in s if x['t'] < d <= son) <= hedef)}

def ozet(kayit):
    g = {}
    for x in kayit.values():
        if 'e' not in x: continue
        for ad in (x['kr'], '*'):
            r = g.setdefault(ad, {'n': 0, 'ulasti': 0, 'al': 0, 'gecti': 0, 'fark': []})
            r['n'] += 1; r['ulasti'] += x['u']
            if x['o']: r['al'] += 1; r['gecti'] += x['e'] > 0; r['fark'].append(x['e'])
    for r in g.values():
        f = sorted(r.pop('fark')); r['ortanca'] = f[len(f) // 2] if f else None
    return g

def guncelle(doc, key=None, bugun=None, seri=seri, enCok=150):
    from hedef_sifre import coz, sifrele
    bugun = bugun or (datetime.now(timezone.utc) + timedelta(hours=3)).date()
    eski = coz(json.load(open(ARSIV, encoding='utf8')), key) if os.path.exists(ARSIV) else None
    a = eski or {'baslangic': bugun.isoformat(), 'kayit': {}}
    yeni = ekle(a['kayit'], doc, bugun)
    sinir = (bugun - timedelta(days=OLCUM + 1)).isoformat()
    bekleyen = {}
    for i, x in a['kayit'].items():
        if 'e' not in x and not x.get('x') and x['t'] <= sinir: bekleyen.setdefault(x['k'], []).append(x)
    if bekleyen:
        endeks = seri('XU100')
        for kod in list(bekleyen)[:enCok]:
            try: s = seri(kod)
            except Exception: continue   # sonraki çalışmada yeniden denenir
            for x in bekleyen[kod]: x.update(olc(x, s, endeks) or {'x': 1})
            time.sleep(0.3)
    eskime = (bugun - timedelta(days=SAKLA)).isoformat()
    a['kayit'] = {i: x for i, x in a['kayit'].items() if x['t'] >= eskime}
    a['guncelleme'] = doc['guncelleme']
    json.dump(sifrele(a, key), open(ARSIV, 'w', encoding='utf8'), separators=(',', ':'))
    doc['karne'] = {'baslangic': a['baslangic'], 'gun': OLCUM, 'izlenen': len(a['kayit']), 'kurumlar': ozet(a['kayit'])}
    print('kurum karnesi: yeni', yeni, 'izlenen', len(a['kayit']), 'ölçülen', sum('e' in x for x in a['kayit'].values()))
