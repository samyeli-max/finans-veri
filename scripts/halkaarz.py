#!/usr/bin/env python3
"""Halka arz takvimi: infoyatirim.com/halka-arz-takvimi tablosunu okur, halkaarz/liste.json'a yazar.
İkinci kaynak halkarz.com ana sayfası: birinci kaynakta olmayan arzlar oradan eklenir (yeni/yaklaşan
olanların ayrıntı sayfası da okunur: fiyat, lot, dağıtım, katılım endeksine uygunluk). robots.txt izin veriyor.

Her arz için: şirket, kod, durum, talep toplama günleri, fiyat, lot, işleme başlama günü,
katılım endeksine uygunluk, dağıtım yöntemi, katılım yöntemi.
Kaynağın robots.txt'i her şeye izin veriyor (Allow: /). Günde bir kez, en fazla 2 sayfa okunur.

Telegram (TELEGRAM_TOKEN / TELEGRAM_CHAT_ID varsa): yalnız katılım endeksine UYGUN arzlar için
  - listeye yeni giren arz
  - talep toplaması YARIN başlayan arz
Kullanım: python3 scripts/halkaarz.py          (indir + yaz + uyar)
          python3 scripts/halkaarz.py dosya.html  (yerel dosyadan dene, yazmaz, uyarmaz)
"""
import json, os, re, subprocess, sys, urllib.request
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser

TR = timezone(timedelta(hours=3))
SITE = 'https://infoyatirim.com'
URL = SITE + '/halka-arz-takvimi'
CIKTI = 'halkaarz/liste.json'
AY = {'ocak': 1, 'şubat': 2, 'subat': 2, 'mart': 3, 'nisan': 4, 'mayıs': 5, 'mayis': 5, 'haziran': 6, 'temmuz': 7,
      'ağustos': 8, 'agustos': 8, 'eylül': 9, 'eylul': 9, 'ekim': 10, 'kasım': 11, 'kasim': 11, 'aralık': 12, 'aralik': 12}

class Tablolar(HTMLParser):
    """Sayfadaki tüm tabloları satır/hücre (metin + ilk link) olarak toplar."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tablolar, self.derinlik = [], 0
        self.satir = self.hucre = None
    def handle_starttag(self, tag, attrs):
        if tag == 'table':
            self.derinlik += 1; self.tablolar.append([])
        elif tag == 'tr' and self.derinlik:
            self.satir = []
        elif tag in ('td', 'th') and self.satir is not None:
            self.hucre = {'metin': '', 'href': None}
        elif tag == 'a' and self.hucre is not None and not self.hucre['href']:
            self.hucre['href'] = dict(attrs).get('href')
        elif tag == 'br' and self.hucre is not None:
            self.hucre['metin'] += ' '
    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self.hucre is not None and self.satir is not None:
            self.hucre['metin'] = re.sub(r'\s+', ' ', self.hucre['metin']).strip()
            self.satir.append(self.hucre); self.hucre = None
        elif tag == 'tr' and self.satir is not None:
            if self.satir and self.tablolar: self.tablolar[-1].append(self.satir)
            self.satir = None
        elif tag == 'table' and self.derinlik:
            self.derinlik -= 1
    def handle_data(self, d):
        if self.hucre is not None: self.hucre['metin'] += d

def kucuk(s):
    return (s or '').replace('I', 'ı').replace('İ', 'i').lower().strip()

SUTUN = {'şirket': 'ad', 'hisse kodu': 'kod', 'durum': 'durum', 'katılım tarihi': 'talep', 'fiyat': 'fiyat',
         'katılan kişi': 'katilimci', 'lot': 'lot', 'işleme': 'islem', 'katılım endeksi': 'endeks',
         'dağıtım': 'dagitim', 'katılım yöntemi': 'yontem'}

def sutunlar(baslik):
    m = {}
    for i, h in enumerate(baslik):
        t = kucuk(h['metin'])
        for k, v in SUTUN.items():
            if k in t and v not in m:
                m[v] = i; break
    return m

def tarih_tek(gun, ay, yil):
    try: return date(int(yil), ay, int(gun)).isoformat()
    except Exception: return None

def talep_gunleri(metin):
    """'12-13-14 Ağustos 2026', '30 Haziran - 1 Temmuz 2026', '29-30 Haziran - 1 Temmuz 2026' -> [ISO günler]"""
    t = kucuk(metin)
    yil = re.search(r'(20\d\d)', t)
    if not yil: return []
    yil = yil.group(1)
    gunler, bekleyen = [], []
    for sayi, ay in re.findall(r'(\d{1,2})|([a-zçğıöşü]+)', t):
        if sayi and len(sayi) <= 2: bekleyen.append(sayi)
        elif ay in AY:
            gunler += [d for d in (tarih_tek(g, AY[ay], yil) for g in bekleyen) if d]; bekleyen = []
    if gunler and gunler[0] > gunler[-1]:  # Aralık - Ocak: ilk kısım bir önceki yıl
        gunler = [(d if d <= gunler[-1] else d.replace(yil, str(int(yil) - 1), 1)) for d in gunler]
    return sorted(set(gunler))

def tek_tarih(metin):
    g = talep_gunleri(metin)
    return g[0] if g else None

def sayi(metin):
    s = re.sub(r'[^\d,.]', '', metin or '')
    if not s: return None
    if ',' in s: s = s.replace('.', '').replace(',', '.')
    elif s.count('.') > 1 or re.search(r'\.\d{3}$', s): s = s.replace('.', '')
    try: return float(s)
    except ValueError: return None

def tamsayi(metin):
    s = re.sub(r'\D', '', metin or '')
    return int(s) if s else None

def uygunluk(metin):
    t = kucuk(metin)
    if 'değil' in t or 'degil' in t or '❌' in metin: return False
    if 'uygun' in t or '✅' in metin: return True
    return None

def ayikla(html):
    p = Tablolar(); p.feed(html)
    for tablo in p.tablolar:
        for i, satir in enumerate(tablo[:3]):
            m = sutunlar(satir)
            if 'kod' in m and 'talep' in m: break
        else:
            continue
        out = []
        for s in tablo[i + 1:]:
            al = lambda k: s[m[k]] if k in m and m[k] < len(s) else {'metin': '', 'href': None}
            kod = re.sub(r'[^A-Z0-9]', '', al('kod')['metin'].upper())
            if not kod: continue
            href = al('ad')['href'] or al('kod')['href']
            gunler = talep_gunleri(al('talep')['metin'])
            out.append({'kod': kod, 'ad': al('ad')['metin'], 'durum': al('durum')['metin'],
                        'talepMetin': al('talep')['metin'], 'talepGunleri': gunler,
                        'talepBas': gunler[0] if gunler else None, 'talepBit': gunler[-1] if gunler else None,
                        'fiyat': sayi(al('fiyat')['metin']), 'lot': tamsayi(al('lot')['metin']),
                        'katilimci': tamsayi(al('katilimci')['metin']),
                        'islemBas': tek_tarih(al('islem')['metin']), 'katilimUygun': uygunluk(al('endeks')['metin']),
                        'dagitim': al('dagitim')['metin'], 'yontem': al('yontem')['metin'],
                        'link': (href if href and href.startswith('http') else SITE + href) if href else None})
        return out
    return []

SITE2 = 'https://halkarz.com'


class Metin(HTMLParser):
    """Sayfayı metin parçalarına böler; <h3> içindeki linkleri (arz başlığı) işaretler."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parca, self.h3, self.href = [], 0, None
    def handle_starttag(self, tag, attrs):
        if tag in ('h2', 'h3'): self.h3 += 1
        elif tag == 'a' and self.h3: self.href = dict(attrs).get('href')
    def handle_endtag(self, tag):
        if tag in ('h2', 'h3') and self.h3: self.h3 -= 1
        elif tag == 'a': self.href = None
    def handle_data(self, d):
        d = re.sub(r'\s+', ' ', d).strip()
        if d: self.parca.append((d, self.href if self.h3 else None))


KOD = re.compile(r'^[A-ZÇĞİÖŞÜ]{3,6}$')
TARIH = re.compile(r'\b20\d\d\b')


def ayikla2(html):
    """halkarz.com ana sayfa listesi -> [{kod, ad, talepMetin, link}] (sırayla, en yeni önce)."""
    p = Metin(); p.feed(html)
    out, gorulen = [], set()
    t = p.parca
    for i, (metin, href) in enumerate(t):
        if not href or not href.startswith(SITE2 + '/') or href in gorulen: continue
        if href.rstrip('/').count('/') != 3: continue  # yalnız tek düzey sayfa: /sirket-adi/
        kod = next((x for x, _ in reversed(t[max(0, i - 4):i]) if KOD.match(x)), None)
        if not kod: continue
        talep = ''
        for x, h in t[i + 1:i + 6]:
            if h: break
            if TARIH.search(x) and talep_gunleri(x): talep = x; break
        gorulen.add(href)
        out.append({'kod': kod, 'ad': metin, 'talepMetin': talep, 'link': href})
    return out


def ayrinti2(html):
    """Ayrıntı sayfasından fiyat, lot, dağıtım ve katılım endeksi uygunluğu."""
    p = Metin(); p.feed(html)
    yazi = ' | '.join(x for x, _ in p.parca)
    def alan(ad):
        m = re.search(ad + r'\s*:?\s*\|?\s*:?\s*([^|]{1,60})', yazi, re.I)
        return m.group(1).strip(' :*') if m else ''
    k = re.search(r'katılım endeksine (uygun değil|uygun)', kucuk(yazi))
    return {'fiyat': sayi(alan('Halka Arz Fiyatı(?:/Aralığı)?')), 'lot': tamsayi(alan(r'Pay')),
            'dagitim': alan('Dağıtım Yöntemi'), 'katilimUygun': (k.group(1) == 'uygun') if k else None}


def durum_tahmin(gunler, bugun):
    if not gunler: return 'Taslak'
    if gunler[-1] < bugun: return 'Tamamlandı'
    if gunler[0] <= bugun: return 'Talep topluyor'
    return 'Talep toplanacak'


def ikinci_kaynak(arzlar, bugun, indir_f=None):
    """Birinci kaynakta olmayan arzları halkarz.com'dan ekler. Hata olursa sessizce geçer."""
    indir_f = indir_f or indir
    try: liste = ayikla2(indir_f(SITE2 + '/'))
    except Exception as e:
        print('ikinci kaynak okunamadı:', type(e).__name__); return arzlar
    var = {a['kod'] for a in arzlar}
    sinir = (date.fromisoformat(bugun) - timedelta(days=7)).isoformat()
    eklenen, okunan = [], 0
    for b in liste:
        if b['kod'] in var: continue
        gunler = talep_gunleri(b['talepMetin'])
        a = {'kod': b['kod'], 'ad': b['ad'], 'durum': durum_tahmin(gunler, bugun), 'talepMetin': b['talepMetin'],
             'talepGunleri': gunler, 'talepBas': gunler[0] if gunler else None, 'talepBit': gunler[-1] if gunler else None,
             'fiyat': None, 'lot': None, 'katilimci': None, 'islemBas': None, 'katilimUygun': None,
             'dagitim': '', 'yontem': '', 'link': b['link'], 'kaynak': 'halkarz.com'}
        if (not gunler or gunler[-1] >= sinir) and okunan < 6:  # yeni/yaklaşan arz: ayrıntıyı oku
            okunan += 1
            try: a.update({k: v for k, v in ayrinti2(indir_f(b['link'])).items() if v not in (None, '')})
            except Exception as e: print('ayrıntı okunamadı:', b['kod'], type(e).__name__)
        eklenen.append(a); var.add(b['kod'])
    print('ikinci kaynaktan eklenen', len(eklenen), [a['kod'] for a in eklenen][:10])
    return arzlar + eklenen


def indir(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (finans-veri halka arz takvimi; gunde bir)'})
    return urllib.request.urlopen(req, timeout=40).read().decode('utf8', 'replace')

def eski():
    try: return json.loads(subprocess.run(['git', 'show', 'HEAD:' + CIKTI], capture_output=True, check=True).stdout)
    except Exception: return None

def fmt(x):
    return '?' if x is None else f'{x:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')

def gun_metin(iso):
    d = date.fromisoformat(iso)
    ay = ['Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran', 'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık'][d.month - 1]
    return f'{d.day} {ay}'

def satir(a):
    from degisim import esc
    ad = esc(a['ad'])
    if (a.get('link') or '').startswith('https://'): ad = f'<a href="{esc(a["link"])}">{ad}</a>'
    fiyat = f"<b>{fmt(a['fiyat'])} TL</b>" if a.get('fiyat') is not None else 'fiyat henüz yok'
    s = f"<b>{esc(a['kod'])}</b> · {ad}\n{esc(a['talepMetin'])} · {fiyat}"
    ek = ', '.join(x for x in (a.get('dagitim'), a.get('yontem')) if x)
    return s + (f'\n<i>{esc(ek)}</i>' if ek else '')

def mesaj(onceki, arzlar, bugun):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from degisim import UYARI_NOTU
    yarin = (bugun + timedelta(days=1)).isoformat()
    uygun = [a for a in arzlar if a.get('katilimUygun')]
    eski_kod = {a['kod'] for a in (onceki or {}).get('arzlar', [])}
    yeni = [a for a in uygun if onceki and a['kod'] not in eski_kod and (a.get('talepBit') or '9') >= bugun.isoformat()]
    yarin_bas = [a for a in uygun if a.get('talepBas') == yarin]
    if not (yeni or yarin_bas): return None
    p = ['🆕 <b>Halka arz</b>\n<i>Katılım endeksine uygun</i>']
    if yarin_bas:
        p.append(f'⏰ <b>Talep toplama yarın başlıyor</b> ({gun_metin(yarin)})')
        p += [satir(a) for a in yarin_bas]
    yeni = [a for a in yeni if a not in yarin_bas]
    if yeni:
        p.append('📋 <b>Takvime yeni eklenen</b>')
        p += [satir(a) for a in yeni]
    p.append(UYARI_NOTU)
    return '\n\n'.join(p)

def main():
    if len(sys.argv) > 1:
        arzlar = ayikla(open(sys.argv[1], encoding='utf8').read())
        print(json.dumps(arzlar[:3], ensure_ascii=False, indent=1)); print('toplam', len(arzlar)); return
    arzlar, gorulen = [], set()
    for url in (URL, URL + '?page=2'):
        try: rows = ayikla(indir(url))
        except Exception as e:
            print('indirilemedi:', url, type(e).__name__); rows = []
        for a in rows:
            if a['kod'] not in gorulen: gorulen.add(a['kod']); arzlar.append(a)
        if url == URL and not rows: break
    arzlar = ikinci_kaynak(arzlar, datetime.now(TR).date().isoformat())
    if not arzlar:
        print('tablo okunamadı; eski dosya korunuyor'); sys.exit(1)
    arzlar.sort(key=lambda a: a.get('talepBas') or '', reverse=True)
    simdi = datetime.now(TR)
    onceki = eski()
    os.makedirs('halkaarz', exist_ok=True)
    json.dump({'guncelleme': simdi.strftime('%Y-%m-%dT%H:%M'), 'kaynak': 'infoyatirim.com/halka-arz-takvimi, halkarz.com',
               'aciklama': 'Halka arz takvimi: talep günleri, fiyat, dağıtım yöntemi, katılım endeksine uygunluk. Bilgi amaçlıdır.',
               'arzlar': arzlar}, open(CIKTI, 'w', encoding='utf8'), ensure_ascii=False, indent=0)
    print('arz sayısı', len(arzlar))
    m = mesaj(onceki, arzlar, simdi.date())
    if m:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from degisim import gonder
        gonder(m)
    else:
        print('uyarılacak arz yok')

if __name__ == '__main__':
    main()
