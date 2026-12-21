#!/usr/bin/env python3
"""hedeffiyat.com.tr/raporlar sayfasındaki yayımlanmış kurum raporlarının LİSTESİ (başlık, kurum, tür, tarih, bağlantı).
Rapor metni/PDF depoya yazılmaz; uygulama istenince kaynaktan açar. Son 90 gün birikerek tutulur: rapor/liste.json"""
import json, os, re, sys, html as H
from datetime import datetime, timezone, timedelta
sys.path.insert(0, os.path.dirname(__file__))
from hedefler import BASE, get, trdate, stock_list, ana_sayfa

KATEGORI = {'1': 'Günlük bülten', '2': 'Teknik', '3': 'Araştırma', '4': 'Strateji'}
OUT = 'rapor/liste.json'

def parse_list(page):
    out = []
    for ch in page.split('Raporlarlist-item')[1:]:
        href = re.search(r'data-href="(/rapor/[^"]+)"', ch)
        if not href: continue
        rid = re.search(r'-(\d+)$', href.group(1))
        title = re.search(r'class="raporbox-title[^"]*"\s*>([^<]+)<', ch) or re.search(r'title="([^"]+)"', ch)
        kurum = re.search(r'alt="([^"]+)"', ch)
        tarih = re.search(r'raporbox-tarih[^>]*>\s*([^<]+?)\s*<', ch)
        kat = re.search(r'data-kategori="(\d*)"', ch[:80])
        out.append({'id': rid.group(1) if rid else href.group(1), 'baslik': H.unescape(title.group(1)).strip() if title else '',
                    'kurum': H.unescape(kurum.group(1)).strip() if kurum else '', 'tur': KATEGORI.get(kat.group(1) if kat else '', 'Diğer'),
                    'tarih': trdate(tarih.group(1)) if tarih else None, 'href': href.group(1)})
    return out

def buyuk(s):
    """Türkçe uyumlu büyük harf: "Mavi Giyim" ile "MAVİ GİYİM" eşleşsin diye İ/ı → I."""
    return s.replace('İ', 'I').replace('ı', 'i').upper()

# Raporlarda kısa adıyla geçen, adın ilk kelimesinden güvenle çıkarılamayan şirketler
KISA_AD = {'THY': 'THYAO', 'Türk Hava Yolları': 'THYAO', 'TAV': 'TAVHL', 'Mavi': 'MAVI', 'ebebek': 'EBEBK', 'Ebebek': 'EBEBK', 'PC İletişim': 'PCILT', 'Şişecam': 'SISE',
           'Yapı Kredi': 'YKBNK', 'Garanti BBVA': 'GARAN', 'Koç Holding': 'KCHOL', 'Sabancı Holding': 'SAHOL', 'Doğan Holding': 'DOHOL', 'BİM': 'BIMAS'}
# Adın ilk kelimesi olsa da başlıkta sıradan kelime olan ya da kurumun/ülkenin kendi adı olanlar
SIRADAN = set('''türk türkiye turk anadolu global güneş ulusal yeni doğu batı kuzey güney orta ege marmara akdeniz karadeniz avrupa asya istanbul ankara izmir
destek direnç beyaz haftalık günlük aylık yıllık kasım ekim aralık pazar hisse rapor sektör bursa gedik osmanlı info iş ak vakıf halk ziraat deniz şeker oyak tera metro trend verusa birlik borsa sanayi enerji gayrimenkul yatırım sigorta banka bankası
çimento demir çelik gıda tekstil kimya cam kağıt turizm ulaştırma otomotiv teknoloji elektrik petrol doğal altın gümüş portföy finans model'''.split())

def ilk_kelimeler(stocks):
    """Yalnız TEK bir şirketin adının ilk kelimesi olan, en az 5 harfli, sıradan olmayan kelimeler → kod"""
    say = {}
    for code, (_, name) in stocks.items():
        w = (name.split() or [''])[0].strip('.,')
        if len(w) >= 5 and w.replace('I', 'ı').replace('İ', 'i').lower() not in SIRADAN: say.setdefault(buyuk(w), []).append(code)
    return {w: c[0] for w, c in say.items() if len(c) == 1}

def tickers_for(title, stocks, ilk=None):
    """Başlıkta BÜYÜK harfle geçen kod (ASELS, TAVHL) ya da şirket adının ilk iki kelimesi birlikte geçiyorsa eşleşir.
    "Beyaz Eşya", "Ekim 2026" gibi küçük harfli sıradan kelimeler kodla eşleşmez."""
    caps = set(re.findall(r'\b[A-ZÇĞİÖŞÜ0-9]{4,6}\b', title))
    up = buyuk(title)
    out = [c for ad, c in KISA_AD.items() if c in stocks and re.search(r'(?<!\w)' + re.escape(ad) + r"(?![\w-])", title)]
    # İlk kelime başlıkta özel ad gibi (büyük harfle) yazılmışsa: "Petkim Marjları", "Aksigorta'nın"
    out += [ilk[buyuk(w)] for w in re.findall(r"\b[A-ZÇĞİÖŞÜ][\wçğıöşü]{4,}", title) if ilk and buyuk(w) in ilk]
    for code, (_, name) in stocks.items():
        if code in caps: out.append(code); continue
        w = buyuk(name).split()
        if len(w) >= 2 and len(w[0]) >= 3 and re.search(r'\b' + re.escape(w[0] + ' ' + w[1]) + r'\b', up): out.append(code)
    return list(dict.fromkeys(out))[:4]

def main():
    stocks = stock_list(ana_sayfa())
    fresh = parse_list(ana_sayfa('/raporlar'))
    old = {}
    if os.path.exists(OUT):
        try: old = {r['id']: r for r in json.load(open(OUT, encoding='utf8'))['raporlar']}
        except Exception: old = {}
    for r in fresh:
        old[r['id']] = r
    ilk = ilk_kelimeler(stocks)
    for r in old.values():  # eşleştirme kuralı iyileşince eski kayıtlar da düzelsin
        r['hisseler'] = tickers_for(r['baslik'], stocks, ilk)
    cut = (datetime.now(timezone.utc) - timedelta(days=90)).strftime('%Y-%m-%d')
    rows = sorted([r for r in old.values() if (r.get('tarih') or '9999') >= cut], key=lambda r: (r.get('tarih') or '', r['id']), reverse=True)
    if len(fresh) < 10:
        print('rapor listesi alınamadı', file=sys.stderr); sys.exit(1)
    tr = datetime.now(timezone(timedelta(hours=3)))
    os.makedirs('rapor', exist_ok=True)
    json.dump({'guncelleme': tr.strftime('%Y-%m-%dT%H:%M'), 'kaynak': 'hedeffiyat.com.tr/raporlar', 'raporSayisi': len(rows),
               'kurumlar': sorted({r['kurum'] for r in rows if r['kurum']}), 'raporlar': rows},
              open(OUT, 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))
    print('yeni', len(fresh), 'toplam', len(rows))

if __name__ == '__main__':
    main()
