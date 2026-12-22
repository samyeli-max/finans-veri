#!/usr/bin/env python3
"""Arındırma gerektirmeyen katılım hisseleri ve onlardan eşit ağırlıklı bir endeks.
Kaynak: KAP "Katılım Finansı İlkelerine Uygunluk" formları (her şirketin kendi bildirimi) + katilim/endeks.json (BIST Katılım Tüm).
  --uyeler : KAP formlarını yeniden tara (haftalık). Yoksa sadece fiyat serisini günceller (günlük).
Çıktılar: arindirma/uyeler.json (şirket başına oranlar), arindirma/endeks.enc.json (eşit ağırlıklı seri, başlangıç 100; şifreli, bkz. hedef_sifre.py).
Endeks bu uygulamanın kendi hesabıdır; resmî bir endeks değildir."""
import json, os, re, sys, time, urllib.request
from datetime import datetime, timedelta, timezone

UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36', 'Accept-Language': 'tr-TR'}
TR = timezone(timedelta(hours=3))
OUT = 'arindirma'

def get(u, timeout=40):
    for a in range(4):
        try:
            return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=timeout).read().decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            if a == 3: raise
            time.sleep(75 if e.code == 429 else 5)  # KAP istek sınırı: bekle, tekrar dene
        except Exception:
            if a == 3: raise
            time.sleep(5)

def num(s):
    s = (s or '').strip().replace('%', '').replace(' ', '')
    if not s: return None
    s = s.replace('.', '').replace(',', '.') if ',' in s else s
    try: return float(s)
    except ValueError: return None

def kap_oids():
    """hisse kodu -> KAP (MKK) üye kimliği"""
    t = get('https://www.kap.org.tr/tr/bist-sirketler', 60).replace('\\"', '"')
    out = {}
    for m in re.finditer(r'"mkkMemberOid":"([0-9a-fA-F]+)".{0,600}?"stockCode":"([A-Z0-9, ]+)"', t):
        for code in m.group(2).split(','):
            code = code.strip()
            if code and code not in out: out[code] = m.group(1)
    return out

ROWS = {'gelir': 'Uygun Olmayan Gelirlerinin Oranı', 'varlik': 'Uygun Olmayan Varlıklarının Oranı', 'borc': 'Uygun Olmayan Borçlarının Oranı'}

def kfif(oid):
    t = get(f'https://www.kap.org.tr/tr/kfif/{oid}').replace('\\"', '"')
    r = {}
    for k, label in ROWS.items():
        i = t.find(label)
        if i < 0: continue
        m = re.search(r'"children":"([^"]*)"\}\]\]\}', t[i:i + 900])
        r[k] = num(m.group(1)) if m else None
    d = re.search(r'"infoDate":"(\d{2})/(\d{2})/(\d{4})', t)
    r['tarih'] = f'{d.group(3)}-{d.group(2)}-{d.group(1)}' if d else None
    return r

def refresh_members():
    kt = json.load(open('katilim/endeks.json', encoding='utf-8'))
    oids = kap_oids()
    print('KAP şirket sayısı', len(oids))
    old = json.load(open(f'{OUT}/uyeler.json', encoding='utf-8')).get('sirketler', {}) if os.path.exists(f'{OUT}/uyeler.json') else {}
    rows, miss = {}, []
    for code in kt['tum']:
        oid = oids.get(code)
        if not oid: miss.append(code); continue
        try:
            rows[code] = {'ad': kt['adlar'].get(code, code), **kfif(oid)}
        except Exception as e:
            print('HATA', code, e)
            if code not in old: miss.append(code)
            if code in old: rows[code] = {**old[code], 'eski': True}  # okunamadıysa geçen haftanın bilgisi
        time.sleep(2.0)
    clean = sorted(c for c, r in rows.items() if r.get('gelir') == 0)
    if len(rows) < len(kt['tum']) * 0.6:
        print('Çok az form okunabildi:', len(rows)); sys.exit(1)
    doc = {'guncelleme': datetime.now(TR).strftime('%Y-%m-%dT%H:%M'), 'kaynak': 'KAP Katılım Finansı İlkelerine Uygunluk formları',
           'kural': 'Uygun olmayan gelir oranı %0 olan BIST Katılım Tüm şirketleri', 'arindirmasiz': clean,
           'sirketler': rows, 'okunamayan': miss}
    os.makedirs(OUT, exist_ok=True)
    json.dump(doc, open(f'{OUT}/uyeler.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    g = [r.get('gelir') for r in rows.values() if r.get('gelir') is not None]
    print('okunan', len(rows), 'arındırmasız', len(clean), 'okunamayan', len(miss), '| gelir oranı <1%:', sum(1 for x in g if x < 1), '<5%:', sum(1 for x in g if x < 5), 'boş:', len(rows) - len(g))

def closes(code):
    t = json.loads(get(f'https://query1.finance.yahoo.com/v8/finance/chart/{code}.IS?range=2y&interval=1d'))
    r = t['chart']['result'][0]
    ts = r.get('timestamp') or []
    adj = (r['indicators'].get('adjclose') or [{}])[0].get('adjclose')
    cl = adj or r['indicators']['quote'][0].get('close') or []  # bölünme/bedelsiz düzeltilmiş fiyat varsa onu kullan
    out = {}
    for a, c in zip(ts, cl):
        if c: out[datetime.fromtimestamp(a, TR).strftime('%Y-%m-%d')] = c
    return out

def build_index():
    m = json.load(open(f'{OUT}/uyeler.json', encoding='utf-8'))
    series = {}
    for code in m['arindirmasiz']:
        try: series[code] = closes(code)
        except Exception as e: print('fiyat yok', code, e)
        time.sleep(0.3)
    days = sorted({d for s in series.values() for d in s})
    # Eşit ağırlık: her gün, iki gün de fiyatı olan hisselerin günlük getirilerinin ortalaması
    val, out, prev = 100.0, [], None
    for d in days:
        if prev:
            rets = [s[d] / s[prev] - 1 for s in series.values() if d in s and prev in s and s[prev] > 0]
            rets = [x for x in rets if abs(x) <= 0.205]  # BIST günlük fiyat limiti ~%10 (bazı paylarda %20): üstü şirket işlemi (bedelsiz/bölünme), at
            if rets: val *= 1 + sum(rets) / len(rets)
        out.append([d, round(val, 4)]); prev = d
    doc = {'guncelleme': datetime.now(TR).strftime('%Y-%m-%dT%H:%M'), 'ad': 'Arındırmasız katılım (eşit ağırlıklı, FİSG hesabı)',
           'uyeSayisi': len(series), 'uyeGuncelleme': m['guncelleme'], 'seri': out}
    from hedef_sifre import veri_yaz  # fiyat serisi depoda yalnız şifreli durur (kaynak yeniden yayına izin vermiyor)
    veri_yaz(f'{OUT}/endeks', doc)
    print('seri', len(out), 'gün,', len(series), 'hisse, son', out[-1] if out else None)

if __name__ == '__main__':
    if '--uyeler' in sys.argv or not os.path.exists(f'{OUT}/uyeler.json'):
        refresh_members()
    build_index()
