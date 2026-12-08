import urllib.request, re
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36', 'Accept-Language': 'tr-TR'}
t = urllib.request.urlopen(urllib.request.Request('https://www.isyatirim.com.tr/tr-tr/analiz/hisse/Sayfalar/Temel-Degerler-Ve-Oranlar.aspx', headers=UA), timeout=60).read().decode('utf-8', 'replace')
for k in ['Piyasa Değeri', 'BIMAS', 'MPARK']:
    for m in list(re.finditer(k, t))[:3]:
        print(k, m.start(), repr(t[max(0, m.start()-200):m.start()+700]).replace('\\r\\n', ' ')[:900]); print('---')
