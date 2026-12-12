#!/usr/bin/env python3
"""Hedef fiyat ve rapor listesindeki DEĞİŞİMLERİ bulur, degisim/olaylar.json'a yazar, Telegram'a uyarı yollar.

Kullanım (iş akışında, veri betiğinden sonra, commit'ten önce):
  python3 scripts/degisim.py hedef   -> hedef listesini (şifreli hedef/tum.enc.json) bir önceki commit'teki haliyle karşılaştırır
  python3 scripts/degisim.py rapor   -> rapor/liste.json'u bir önceki commit'teki haliyle karşılaştırır
  python3 scripts/degisim.py test    -> Telegram'a deneme mesajı yollar

Ortam değişkenleri (GitHub → Settings → Secrets and variables → Actions):
  TELEGRAM_TOKEN   (Secret)   BotFather'ın verdiği bot şifresi
  TELEGRAM_CHAT_ID (Secret)   mesajın gideceği sohbet numarası
  HEDEF_ANAHTAR    (Secret)   hedef listesini şifreleyen anahtar (bkz. hedef_sifre.py)
  TAKIP            (Secret)   takip ettiğin hisse kodları, virgül ya da boşlukla: "THYAO, PGSUS, ASELS"
                              ya da grup: KATILIM (Katılım Tüm), KATILIM100, KATILIM50, KATILIM30, ARINDIRMASIZ; karışık da olur
  DIGER            (Variable, isteğe bağlı) "0" yazarsan takip listesi dışındaki öneri değişimleri gelmez

Depo herkese açık olduğu için: takip listesi ve mesaj metni loglara YAZILMAZ, dosyaya YAZILMAZ.
degisim/olaylar.json yalnız zaten herkese açık verilerden türetilen sayıları/başlıkları içerir (rapor özeti yok)."""
import json, os, re, subprocess, sys, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

TR = timezone(timedelta(hours=3))
SITE = 'https://hedeffiyat.com.tr'
OLAY = 'degisim/olaylar.json'
GUN_SAKLA = 14

PUAN = {'al': 2, 'güçlü al': 2, 'endeks üstü get.': 2, 'endeksin üzerinde getiri': 2, 'ekle': 2, 'endeks üstü getiri': 2,
        'tut': 1, 'nötr': 1, 'end. paralel get.': 1, 'endekse paralel getiri': 1,
        'sat': 0, 'azalt': 0, 'endeks altı get.': 0, 'endeksin altında getiri': 0, 'endeks altı getiri': 0}

def puan(t):
    return PUAN.get((t or '').strip().lower())

GRUP = {'KATILIM': ('katilim/endeks.json', 'tum'), 'KATILIM100': ('katilim/endeks.json', 'k100'),
        'KATILIM50': ('katilim/endeks.json', 'k50'), 'KATILIM30': ('katilim/endeks.json', 'k30'),
        'ARINDIRMASIZ': ('arindirma/uyeler.json', 'arindirmasiz')}

def takip():
    """Hisse kodları ve grup adları: KATILIM (BIST Katılım Tüm), KATILIM100/50/30, ARINDIRMASIZ.
    Gruplar her çalışmada depodaki güncel üye listesinden açılır; endeks değişince liste kendiliğinden güncellenir."""
    out = set()
    for k in re.split(r'[\s,;]+', os.environ.get('TAKIP', '').upper().replace('İ', 'I')):
        if not k: continue
        if k in GRUP:
            f, alan = GRUP[k]
            try: out |= set(json.load(open(f, encoding='utf8')).get(alan) or [])
            except Exception: pass
        else:
            out.add(k)
    return out

def eski(path):
    try:
        return json.loads(subprocess.run(['git', 'show', 'HEAD:' + path], capture_output=True, check=True).stdout)
    except Exception:
        return None

def yuzde(a, b):
    return None if not a or not b else round((b / a - 1) * 100, 1)

# ---------- hedef fiyatlar ----------
def hedef_olaylari(old, new):
    out = []
    if not old: return out
    sinir = (datetime.now(TR) - timedelta(days=5)).strftime('%Y-%m-%d')
    oh, nh = old.get('hisseler', {}), new.get('hisseler', {})
    for kod, n in nh.items():
        o = oh.get(kod)
        if not o: continue  # ilk kez görülen hisse: geçmişi bilinmiyor, uyarma
        eski_id = {i['id'] for i in o.get('items', [])}
        hepsi = {i['id']: i for i in o.get('items', []) + n.get('items', [])}
        for it in n.get('items', []):
            if it['id'] in eski_id or (it.get('tarih') or '') < sinir: continue
            onceki = sorted([x for x in hepsi.values() if x['kurum'] == it['kurum'] and x['id'] != it['id']
                             and (x.get('tarih') or '') <= (it.get('tarih') or '')], key=lambda x: (x.get('tarih') or '', x['id']))
            p = onceki[-1] if onceki else None
            ps, ys = (puan(p['tavsiye']) if p else None), puan(it['tavsiye'])
            yon = None
            if ps is not None and ys is not None and ps != ys: yon = 'yukseltme' if ys > ps else 'dusurme'
            out.append({'tip': 'hedef', 'kod': kod, 'kurum': it['kurum'], 'hedef': it['hedef'], 'tavsiye': it['tavsiye'],
                        'tarih': it.get('tarih'), 'oncekiHedef': p['hedef'] if p else None, 'oncekiTavsiye': p['tavsiye'] if p else None,
                        'hedefDegisim': yuzde(p['hedef'], it['hedef']) if p else None, 'oneriDegisim': yon,
                        'fiyat': n.get('fiyat'), 'potansiyel': yuzde(n.get('fiyat'), it['hedef']),
                        'ortalama': n.get('avg'), 'link': SITE + it['href'] if it.get('href') else None})
    return out

# ---------- rapor listesi ----------
def rapor_olaylari(old, new):
    out = []
    if not old: return out
    eski_id = {r['id'] for r in old.get('raporlar', [])}
    for r in new.get('raporlar', []):
        if r['id'] in eski_id: continue
        out.append({'tip': 'rapor', 'kod': ','.join(r.get('hisseler') or []), 'hisseler': r.get('hisseler') or [],
                    'kurum': r.get('kurum'), 'baslik': r.get('baslik'), 'tur': r.get('tur'), 'tarih': r.get('tarih'),
                    'link': SITE + r['href'] if r.get('href') else None})
    return out

# ---------- kayıt ----------
def kaydet(olaylar):
    simdi = datetime.now(TR)
    try: doc = json.load(open(OLAY, encoding='utf8'))
    except Exception: doc = {'olaylar': []}
    for o in olaylar: o['zaman'] = simdi.strftime('%Y-%m-%dT%H:%M')
    kes = (simdi - timedelta(days=GUN_SAKLA)).strftime('%Y-%m-%d')
    rows = [o for o in doc.get('olaylar', []) if o.get('zaman', '') >= kes] + olaylar
    os.makedirs('degisim', exist_ok=True)
    json.dump({'guncelleme': simdi.strftime('%Y-%m-%dT%H:%M'), 'aciklama': 'Son 14 günün yeni hedef fiyatları, öneri değişimleri ve yeni raporları (hedeffiyat.com.tr verisinden).',
               'olaylar': rows}, open(OLAY, 'w', encoding='utf8'), ensure_ascii=False, indent=0)

# ---------- mesaj ----------
def fmt(x):
    if x is None: return '?'
    return f'{x:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')

def yz(x):
    return ('+' if x > 0 else '-' if x < 0 else '') + '%' + f'{abs(x):.1f}'.replace('.', ',')

def satir_hedef(o):
    s = f"{o['kod']} · {o['kurum']}: hedef {fmt(o['hedef'])} TL"
    if o.get('oncekiHedef') is None:
        s += ' (ilk hedef)'
    elif o.get('hedefDegisim'):
        s += f" ({fmt(o['oncekiHedef'])} TL'den {yz(o['hedefDegisim'])})"
    else:
        s += ' (aynı hedef, yeniden teyit)'
    s += f", {o['tavsiye']}"
    if o.get('oneriDegisim'):
        s += f" ({'⬆️ yükseltti' if o['oneriDegisim'] == 'yukseltme' else '⬇️ düşürdü'}, önce: {o['oncekiTavsiye']})"
    if o.get('potansiyel') is not None:
        s += f" | son fiyat {fmt(o['fiyat'])}, potansiyel {yz(o['potansiyel'])}"
    return s

def mesaj(olaylar, liste, diger):
    benim = [o for o in olaylar if o['tip'] == 'hedef' and o['kod'] in liste]
    benim_r = [o for o in olaylar if o['tip'] == 'rapor' and set(o['hisseler']) & liste]
    baskasi = [o for o in olaylar if o['tip'] == 'hedef' and o['kod'] not in liste and o.get('oneriDegisim')] if diger else []
    if not (benim or benim_r or baskasi): return None
    p = ['📊 Hedef fiyat / rapor uyarısı']
    if benim or benim_r:
        p.append('\n⭐ Takip listen')
        p += ['• ' + satir_hedef(o) for o in benim]
        p += [f"• 📄 {o['kod']} · {o['kurum']}: {o['baslik']}\n  {o['link']}" for o in benim_r]
    if baskasi:
        p.append('\n🔁 Diğer öneri değişimleri')
        p += ['• ' + satir_hedef(o) for o in baskasi[:12]]
        if len(baskasi) > 12: p.append(f'… ve {len(baskasi) - 12} tane daha')
    p.append('\nBilgi amaçlıdır, yatırım tavsiyesi değildir.')
    return '\n'.join(p)

def gonder(metin):
    tok, chat = os.environ.get('TELEGRAM_TOKEN'), os.environ.get('TELEGRAM_CHAT_ID')
    if not tok or not chat:
        print('Telegram ayarlı değil, mesaj gönderilmedi'); return False
    parca, kalan = [], metin
    while kalan:
        if len(kalan) <= 3900: parca.append(kalan); break
        k = kalan.rfind('\n', 0, 3900); k = k if k > 0 else 3900
        parca.append(kalan[:k]); kalan = kalan[k:].lstrip('\n')
    ok = True
    for m in parca:
        data = urllib.parse.urlencode({'chat_id': chat, 'text': m, 'disable_web_page_preview': 'true'}).encode()
        try:
            urllib.request.urlopen(f'https://api.telegram.org/bot{tok}/sendMessage', data=data, timeout=30).read()
        except Exception as e:
            ok = False; print('Telegram hatası:', type(e).__name__)  # ayrıntı (şifre içerebilir) yazılmaz
    print('Telegram gönderildi' if ok else 'Telegram gönderilemedi')
    return ok

def main():
    mod = sys.argv[1] if len(sys.argv) > 1 else ''
    if mod == 'test':
        n = len(takip())
        ok = gonder(f'✅ finans-veri uyarı botu çalışıyor.\nTakip listende {n} hisse var.' + ('' if n else '\nTAKIP ayarı boş: GitHub Secrets\'a TAKIP ekle.'))
        sys.exit(0 if ok else 1)
    if mod == 'hedef':
        from hedef_sifre import DOSYA, YEREL, coz
        onceki = coz(eski(DOSYA)) or eski('hedef/tum.json')  # şifreye geçişteki ilk çalışmada eski açık dosya
        olaylar = hedef_olaylari(onceki, json.load(open(YEREL, encoding='utf8')))
    elif mod == 'rapor':
        olaylar = rapor_olaylari(eski('rapor/liste.json'), json.load(open('rapor/liste.json', encoding='utf8')))
    else:
        print(__doc__); sys.exit(2)
    print('yeni olay', len(olaylar))
    if not olaylar: return
    kaydet(olaylar)
    m = mesaj(olaylar, takip(), os.environ.get('DIGER', '1') != '0')
    if m: gonder(m)
    else: print('uyarılacak olay yok')

if __name__ == '__main__':
    main()
