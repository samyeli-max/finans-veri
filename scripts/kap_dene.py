# Geçici: KAP katılım finansı uygunluk (kfif) formlarının yapısı ve şirket listesi
import urllib.request, re, json
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36', 'Accept-Language': 'tr-TR'}
def get(u):
    try:
        b = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30).read().decode('utf-8', 'replace'); return b
    except Exception as e:
        print('HATA', u, e); return ''
t = get('https://www.kap.org.tr/tr/kfif/4028e4a140f2ed7201412acbeb8b06f7')
i = t.find('Uygun Olmayan Gelirlerinin Oranı'); print('ORAN CONTEXT:', repr(t[max(0,i-300):i+700]))
for k in ['ISGYO', 'stockCode', 'kfif', 'memberOid', '"ticker"', 'Tarih', 'donem', '2026']:
    j = t.find(k); print(k, j, repr(t[max(0,j-150):j+200]) if j >= 0 else '')
print('kfif links', sorted(set(re.findall(r'/tr/kfif/[0-9a-zA-Z\-]+', t)))[:20])
lst = get('https://www.kap.org.tr/tr/bist-sirketler')
print('bist-sirketler', len(lst), sorted(set(re.findall(r'/tr/sirket-bilgileri/ozet/[0-9a-zA-Z\-]+', lst)))[:5], len(set(re.findall(r'/tr/sirket-bilgileri/ozet/[0-9a-zA-Z\-]+', lst))))
j = lst.find('ACSEL'); print(repr(lst[max(0,j-400):j+200]))
for u in ['https://www.kap.org.tr/tr/kfif-bildirimleri', 'https://www.kap.org.tr/tr/api/kfif', 'https://www.kap.org.tr/tr/katilim-finans-ilkelerine-uygunluk']:
    x = get(u); print(u, len(x), sorted(set(re.findall(r'/tr/kfif/[0-9a-zA-Z\-]+', x)))[:5])
