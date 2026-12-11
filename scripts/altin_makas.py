#!/usr/bin/env python3
"""Kurumlara göre gram altın alış/satış fiyatı ve makas (alış-satış farkı).

Kaynak: altin.doviz.com/gram-altin sayfasındaki "Gram Altın Banka Kurları" tablosu (robots.txt: Allow /).
Çıktı: piyasa/altin_makas.json. Tablo okunamazsa eski dosya korunur (çıkış kodu 1).
Yerel deneme:  python3 scripts/altin_makas.py sayfa.html
"""
import json, os, re, sys, urllib.request
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser

URL = 'https://altin.doviz.com/gram-altin'
TR = timezone(timedelta(hours=3))
OUT = 'piyasa/altin_makas.json'
# Katılım bankaları (faizsiz). Bilinmeyen kurum katılım sayılmaz.
# Banka hesabındaki altın buralarda bozulamaz: fiziki altın piyasası / kuyumcu fiyatı
FIZIKI = ('kapalıçarşı', 'kapalicarsi', 'harem', 'altınkaynak', 'altinkaynak', 'serbest piyasa', 'kuyumcu')
KATILIM = ('katılım', 'katilim', 'kuveyt türk', 'kuveyt turk', 'albaraka', 'türkiye finans', 'turkiye finans', 'hayat finans')


class Tablolar(HTMLParser):
    """Sayfadaki tüm tabloları satır/hücre metni olarak toplar."""
    def __init__(self):
        super().__init__()
        self.tablolar, self.tablo, self.satir, self.hucre = [], None, None, None

    def handle_starttag(self, tag, attrs):
        if tag == 'table': self.tablo = []
        elif tag == 'tr' and self.tablo is not None: self.satir = []
        elif tag in ('td', 'th') and self.satir is not None: self.hucre = []

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self.hucre is not None and self.satir is not None:
            self.satir.append(' '.join(''.join(self.hucre).split())); self.hucre = None
        elif tag == 'tr' and self.satir is not None and self.tablo is not None:
            if self.satir: self.tablo.append(self.satir)
            self.satir = None
        elif tag == 'table' and self.tablo is not None:
            self.tablolar.append(self.tablo); self.tablo = None

    def handle_data(self, data):
        if self.hucre is not None: self.hucre.append(data)


def sayi(t):
    t = re.sub(r'[^0-9,.\-]', '', t or '')
    if not t: return None
    t = t.replace('.', '').replace(',', '.')
    try: return float(t)
    except ValueError: return None


def norm(t):
    return t.lower().replace('ı', 'i').replace('ş', 's').replace('ç', 'c').replace('ğ', 'g').replace('ü', 'u').replace('ö', 'o')


def ayikla(html):
    p = Tablolar(); p.feed(html)
    for tablo in p.tablolar:
        if not tablo: continue
        bas = [norm(h) for h in tablo[0]]
        try:
            ib = next(i for i, h in enumerate(bas) if 'banka' in h or 'kurum' in h)
            ia = next(i for i, h in enumerate(bas) if h.startswith('alis'))
            isat = next(i for i, h in enumerate(bas) if h.startswith('satis'))
        except StopIteration:
            continue
        out = []
        for r in tablo[1:]:
            if len(r) <= max(ib, ia, isat): continue
            ad, al, sa = r[ib].strip(), sayi(r[ia]), sayi(r[isat])
            if not ad or not al or not sa or sa < al or al < 100: continue  # gram fiyatı değil ya da bozuk satır
            m = round(sa - al, 2)
            out.append({'kurum': ad, 'alis': al, 'satis': sa, 'makas': m, 'makasYuzde': round(m / sa * 100, 2),
                        'katilim': any(k in ad.lower() for k in KATILIM),
                        'fiziki': any(k in ad.lower() for k in FIZIKI)})
        if len(out) >= 5:
            out.sort(key=lambda x: (x['makasYuzde'], -x['alis']))
            return out
    return []


def indir():
    req = urllib.request.Request(URL, headers={'User-Agent': 'Mozilla/5.0 (finans-veri egitim uygulamasi)', 'Accept-Language': 'tr-TR,tr'})
    return urllib.request.urlopen(req, timeout=40).read().decode('utf8', 'replace')


def main():
    html = open(sys.argv[1], encoding='utf8').read() if len(sys.argv) > 1 else indir()
    rows = ayikla(html)
    if not rows:
        print('altın makas tablosu okunamadı, eski dosya korunuyor', file=sys.stderr); sys.exit(1)
    os.makedirs('piyasa', exist_ok=True)
    doc = {'guncelleme': datetime.now(TR).strftime('%Y-%m-%dT%H:%M'), 'kaynak': 'doviz.com (kurumların gram altın kurları)', 'kurumlar': rows}
    json.dump(doc, open(OUT, 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))
    print('kurum', len(rows), 'en dar', rows[0]['kurum'], rows[0]['makasYuzde'])


if __name__ == '__main__':
    main()
