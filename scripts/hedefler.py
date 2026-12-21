#!/usr/bin/env python3
"""hedeffiyat.com.tr'deki TÜM hisselerin aracı kurum hedef fiyatları + Yahoo'dan gecikmeli kapanış.
Çıktı: hedef/tum.enc.json (şifreli; bkz. hedef_sifre.py). Yalnız sayılar, kurum adları, tarihler ve bağlantılar yazılır (rapor metni/PDF yok).
Siteye nazik: tek bağlantı, istekler arası bekleme, gzip."""
import gzip, json, os, re, sys, time, urllib.request, html as H
from datetime import datetime, timezone, timedelta

BASE = 'https://hedeffiyat.com.tr'
UA = {'User-Agent': 'Mozilla/5.0 (finans-veri egitim uygulamasi; gunde bir)', 'Accept-Encoding': 'gzip'}
MONTHS = {'ocak':'01','şubat':'02','subat':'02','mart':'03','nisan':'04','mayıs':'05','mayis':'05','haziran':'06','temmuz':'07','ağustos':'08','agustos':'08','eylül':'09','eylul':'09','ekim':'10','kasım':'11','kasim':'11','aralık':'12','aralik':'12'}

def get(url, tries=3, bekle=3):
    for i in range(tries):
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40)
            b = r.read()
            if r.headers.get('Content-Encoding') == 'gzip': b = gzip.decompress(b)
            return b.decode('utf-8', 'ignore')
        except Exception as e:
            if i == tries - 1: raise
            time.sleep(bekle * (i + 1))

def ana_sayfa(yol='/'):
    """Sitenin ilk sayfası. Site bir süre yanıt vermezse (7 ve 15 Aralık'taki gibi) çalışma hata vermeden atlanır:
    veri bir önceki haliyle kalır, sonraki zamanlanmış çalışma tamamlar. Uzun süren kesintiyi saglik.py yakalar."""
    try:
        return get(BASE + yol, tries=4, bekle=20)
    except Exception as e:
        print(f'kaynak site yanıt vermedi ({type(e).__name__}), bu çalışma atlandı; veri değişmedi', flush=True)
        cikti = os.environ.get('GITHUB_OUTPUT')
        if cikti:
            with open(cikti, 'a') as f: f.write('atla=true\n')
        sys.exit(0)

def trnum(s):
    t = re.sub(r'[^\d.,]', '', s or '')
    if not t: return None
    try: return float(t.replace('.', '').replace(',', '.') if ',' in t else t)
    except ValueError: return None

def trdate(s):
    m = re.search(r'(\d{1,2})\s+([a-zçğıöşü]+)\s+(\d{4})', (s or '').strip().replace('I', 'ı').replace('İ', 'i').lower())
    mo = MONTHS.get(m.group(2)) if m else None
    return f'{m.group(3)}-{mo}-{m.group(1).zfill(2)}' if mo else None

text = lambda s: re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', s)).strip()

def stock_list(home):
    out = {}
    for url, code, name in re.findall(r'value="(/senet/[^"]+)"[^>]*>\s*([A-Z0-9ÇĞİÖŞÜ]+)\s+-\s*([^<]*)<', home):
        out.setdefault(code, (url, H.unescape(name).strip()))
    return out

def parse_stock(html):
    def grab(label):
        m = re.search(label + r'</div>\s*<div[^>]*>([\s\S]*?)</div>', html)
        return trnum(text(m.group(1)).split('(')[0]) if m else None
    ks = re.search(r'Kurum Sayısı\s*<strong[^>]*>\s*(\d+)', html)
    dag = [{'etiket': a.strip(), 'adet': int(b)} for a, b in re.findall(r'<label[^>]*>\s*([^<]+?)\s*</label>\s*<span[^>]*>\s*(\d+)\s*</span>', html)]
    items = []
    for ch in html.split('Tahminlerlist-item')[1:]:
        i = re.search(r'id="Tahmin(\d+)"', ch); h = re.search(r'hedeffiyat badge[^>]*>\s*<span>\s*([\d.,]+)', ch)
        if not i or not h: continue
        g = lambda p: (re.search(p, ch) or [None, ''])[1]
        items.append({'id': i.group(1), 'kurum': H.unescape(g(r'title="([^"]+)"\s+class="kurumLogo"') or '?'),
                      'hedef': trnum(h.group(1)) or 0, 'tavsiye': g(r'class="btn btn-sm btn-[a-z]+ bg-gradient d-block"\s*>\s*([^<]+?)\s*</a>'),
                      'tarih': trdate(text(g(r'senettarih[^>]*>([\s\S]*?)</div>'))), 'href': g(r'data-href="([^"]+)"')})
    return {'avg': grab('Ortalama Fiyat Tahmini'), 'high': grab('En Yüksek Tahmin'), 'low': grab('En Düşük Tahmin'),
            'kurum': int(ks.group(1)) if ks else None, 'dagilim': dag, 'items': items}

def yahoo_close(code):
    try:
        j = json.loads(get(f'https://query1.finance.yahoo.com/v8/finance/chart/{code}.IS?range=5d&interval=1d', tries=2))
        r = j['chart']['result'][0]; cl = [c for c in r['indicators']['quote'][0]['close'] if c]
        return (round(cl[-1], 4), datetime.fromtimestamp(r['timestamp'][-1], timezone.utc).strftime('%Y-%m-%d')) if cl else (None, None)
    except Exception:
        return (None, None)

def main():
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    stocks = stock_list(ana_sayfa())
    codes = sorted(stocks)[:limit] if limit else sorted(stocks)
    print('hisse sayısı', len(stocks), 'işlenecek', len(codes), flush=True)
    out, fail, t0 = {}, 0, time.time()
    for n, code in enumerate(codes, 1):
        url, name = stocks[code]
        try:
            p = parse_stock(get(BASE + url))
        except Exception:
            fail += 1; continue
        if not p['items'] and not p['avg']:
            time.sleep(0.4); continue
        price, pday = yahoo_close(code)
        p['items'] = sorted(p['items'], key=lambda x: x['tarih'] or '', reverse=True)[:15]
        out[code] = {'ad': name, 'url': url, 'fiyat': price, 'fiyatTarih': pday, **p}
        if n % 50 == 0: print(n, len(out), f'{time.time()-t0:.0f}s', flush=True)
        time.sleep(0.6)
    if len(out) < (20 if not limit else 1):
        print('çok az sonuç, dosya yazılmadı', file=sys.stderr); sys.exit(1)
    tr = datetime.now(timezone(timedelta(hours=3)))
    doc = {'guncelleme': tr.strftime('%Y-%m-%dT%H:%M'), 'kaynak': 'hedeffiyat.com.tr (hedefler), Yahoo Finance (gecikmeli kapanış)', 'hisseSayisi': len(out), 'hata': fail, 'hisseler': out}
    from hedef_sifre import yaz
    if not limit:
        try:
            from kurum_karne import guncelle
            guncelle(doc)
        except Exception as e:   # karne bozulsa da hedef listesi yazılsın
            print(f"kurum karnesi güncellenemedi: {type(e).__name__}", file=sys.stderr)
    yaz(doc)
    print('yazıldı', len(out), 'hata', fail, f'{time.time()-t0:.0f}s')

if __name__ == '__main__':
    main()
