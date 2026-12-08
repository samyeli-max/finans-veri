# Geçici: katılım endeksi bileşenleri için hangi kaynak CI'dan erişilebilir? (sadece rapor eder, dosya yazmaz)
import urllib.request, ssl, re, json
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36', 'Accept-Language': 'tr-TR,tr;q=0.9'}
URLS = [
  'https://www.borsaistanbul.com/datum/hisse_endeks_ds.csv',
  'https://borsaistanbul.com/datum/hisse_endeks_ds.csv',
  'https://www.borsaistanbul.com/endeks/xktum',
  'https://borsaistanbul.com/katilim-esasli-paylar-ve-pay-endeksleri',
  'https://query1.finance.yahoo.com/v8/finance/chart/XKTUM.IS?range=1y&interval=1d',
  'https://query1.finance.yahoo.com/v8/finance/chart/XK100.IS?range=1y&interval=1d',
  'https://query1.finance.yahoo.com/v8/finance/chart/XK030.IS?range=1y&interval=1d',
  'https://www.isyatirim.com.tr/tr-tr/analiz/hisse/Sayfalar/Temel-Degerler-Ve-Oranlar.aspx?endeks=XKTUM',
  'https://www.isyatirim.com.tr/_layouts/15/IsYatirim.Website/Common/Data.aspx/HisseSektorEndeks?endeks=XKTUM',
  'https://finans.mynet.com/borsa/endeks/xktum-bist-katilim-tum/endekshisseleri/',
  'https://fvt.com.tr/hisseler/yerli/sektor/katilim',
  'https://www.kap.org.tr/tr/kfif/4028e4a140f2ed7201412acbeb8b06f7',
  'https://www.kap.org.tr/tr/api/kfif/4028e4a140f2ed7201412acbeb8b06f7',
]
for u in URLS:
    try:
        req = urllib.request.Request(u, headers=UA)
        with urllib.request.urlopen(req, timeout=25) as r:
            b = r.read()
        t = b.decode('utf-8', 'replace')
        tick = sorted(set(re.findall(r'\b[A-Z]{4,5}\b', t)))
        print(f'OK {r.status} {len(b)}B {u}\n   ilk: {t[:300]!r}\n   kod benzeri {len(tick)}: {tick[:40]}')
    except Exception as e:
        print(f'HATA {u}: {e}')
