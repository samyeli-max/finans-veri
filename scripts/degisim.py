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
# Telegram'a HTML biçiminde gider (kalın başlık, gizli bağlantı). Dış veriden gelen her metin esc() ile kaçırılır.
from html import escape as _esc

AYLAR = ['Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran', 'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık']
UYARI_NOTU = '<i>Bilgi amaçlıdır, yatırım tavsiyesi değildir.</i>'

def esc(x):
    return _esc(str(x if x is not None else ''), quote=True)

def fmt(x):
    if x is None: return '?'
    if abs(x - round(x)) < 0.005 and abs(x) >= 10:  # 530,00 -> 530
        return f'{round(x):,}'.replace(',', '.')
    return f'{x:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')

def yz(x):
    return ('+' if x > 0 else '-' if x < 0 else '') + '%' + f'{abs(x):.1f}'.replace('.', ',')

def pot(x):
    return ('+' if x > 0 else '-' if x < 0 else '') + '%' + f'{abs(x):.0f}'

def kurum_kisa(k):
    k = (k or '').strip()
    for ek in (' Yatırım Menkul Değerler', ' Menkul Değerler', ' Yatırım', ' Menkul'):
        if k.endswith(ek) and len(k) > len(ek): return k[:-len(ek)]
    return k

def tavsiye_kisa(t):
    p = (t or '').strip().lower()
    if 'üst' in p and 'end' in p: return 'Endeks üstü'
    if 'paralel' in p: return 'Endekse paralel'
    if 'alt' in p and 'end' in p: return 'Endeks altı'
    return (t or '').strip()

def zaman_metin(z=None):
    z = z or datetime.now(TR)
    return f'{z.day} {AYLAR[z.month - 1]}, {z:%H:%M}'

def satir_kurum(o):
    """Tacirler: 530 TL (önce 480 TL, ▲ %10,4) · Al · pot. +%48"""
    if o.get('oncekiHedef') is None:
        degisim = ' (ilk hedef)'
    elif o.get('hedefDegisim'):
        ok = '▲' if o['hedefDegisim'] > 0 else '▼'
        degisim = f" (önce {fmt(o['oncekiHedef'])} TL, {ok} %{abs(o['hedefDegisim']):.1f}".replace('.', ',') + ')'
    else:
        degisim = ' (hedef değişmedi)'
    s = f"• {esc(kurum_kisa(o['kurum']))}: <b>{fmt(o['hedef'])} TL</b>{degisim} · {esc(tavsiye_kisa(o['tavsiye']))}"
    if o.get('potansiyel') is not None:
        s += f" · pot. {pot(o['potansiyel'])}"
    return s

def blok_hisse(kod, olaylar):
    fiyat = next((o.get('fiyat') for o in olaylar if o.get('fiyat') is not None), None)
    bas = f'<b>{esc(kod)}</b>' + (f' · {fmt(fiyat)} TL' if fiyat is not None else '')
    return '\n'.join([bas] + [satir_kurum(o) for o in olaylar])

def satir_oneri(o):
    ok = '⬆️' if o['oneriDegisim'] == 'yukseltme' else '⬇️'
    return (f"{ok} <b>{esc(o['kod'])}</b>: {esc(tavsiye_kisa(o['oncekiTavsiye']))} → <b>{esc(tavsiye_kisa(o['tavsiye']))}</b>"
            f" · {esc(kurum_kisa(o['kurum']))}, {fmt(o['hedef'])} TL")

def satir_rapor(o):
    hs = ', '.join(o['hisseler'][:4]) + (' …' if len(o['hisseler']) > 4 else '')
    baslik = esc(o['baslik'])
    if o.get('link'): baslik = f'<a href="{esc(o["link"])}">{baslik}</a>'
    return f"📄 <b>{esc(hs)}</b> · {esc(kurum_kisa(o['kurum']))}\n{baslik}"

def grupla(olaylar):
    g = {}
    for o in olaylar: g.setdefault(o['kod'], []).append(o)
    return [blok_hisse(k, g[k]) for k in sorted(g)]

def ozet(hedefler):
    up = sum(1 for o in hedefler if (o.get('hedefDegisim') or 0) > 0)
    down = sum(1 for o in hedefler if (o.get('hedefDegisim') or 0) < 0)
    hisse = len({o['kod'] for o in hedefler})
    s = f'{hisse} hisse, {len(hedefler)} yeni hedef'
    parca = [f'{up} yükseltildi'] if up else []
    if down: parca.append(f'{down} düşürüldü')
    return s + (f' ({", ".join(parca)})' if parca else '')

def mesaj(olaylar, liste, diger, simdi=None):
    """Telegram için HTML mesaj. Bloklar boş satırla ayrılır; gonder() yalnız blok aralarından böler."""
    benim = [o for o in olaylar if o['tip'] == 'hedef' and o['kod'] in liste]
    benim_r = [o for o in olaylar if o['tip'] == 'rapor' and set(o['hisseler']) & liste]
    baskasi = [o for o in olaylar if o['tip'] == 'hedef' and o['kod'] not in liste and o.get('oneriDegisim')] if diger else []
    if not (benim or benim_r or baskasi): return None
    if benim:
        bas = '🎯 <b>Yeni hedef fiyatlar</b>' + (' ve <b>raporlar</b>' if benim_r else '')
    elif benim_r:
        bas = '📄 <b>Takip listende yeni rapor</b>'
    else:
        bas = '🔁 <b>Öneri değişimi</b>'
    alt = [zaman_metin(simdi)]
    if benim: alt.append(ozet(benim))
    p = [bas + '\n<i>' + esc(' · '.join(alt)) + '</i>']
    oneri = [o for o in benim if o.get('oneriDegisim')]
    if oneri:
        p.append('⭐ <b>Öneri değişenler</b>\n' + '\n'.join(satir_oneri(o) for o in oneri))
    p += grupla(benim)
    p += [satir_rapor(o) for o in benim_r]
    if baskasi:
        p.append('🔁 <b>Takip dışı öneri değişimleri</b>\n' + '\n'.join(satir_oneri(o) for o in baskasi[:12])
                 + (f'\n… ve {len(baskasi) - 12} tane daha' if len(baskasi) > 12 else ''))
    p.append(UYARI_NOTU)
    return '\n\n'.join(p)

def _bol(metin, sinir=3900):
    """Uzun mesajı boş satırlardan (blok sınırlarından) böler; HTML etiketi ortadan kesilmez."""
    parca, simdiki = [], ''
    for blok in metin.split('\n\n'):
        aday = blok if not simdiki else simdiki + '\n\n' + blok
        if len(aday) <= sinir or not simdiki:
            simdiki = aday
        else:
            parca.append(simdiki); simdiki = blok
    if simdiki: parca.append(simdiki)
    return parca

def _duz(metin):
    """HTML'i düz metne çevirir (Telegram biçimi reddederse yedek)."""
    from html import unescape
    metin = re.sub(r'<a href="([^"]*)">([^<]*)</a>', lambda m: f'{m.group(2)}\n{unescape(m.group(1))}', metin)
    return unescape(re.sub(r'<[^>]+>', '', metin))

def _yolla(tok, chat, metin, html):
    alan = {'chat_id': chat, 'text': metin, 'disable_web_page_preview': 'true'}
    if html: alan['parse_mode'] = 'HTML'
    if not 8 <= datetime.now(TR).hour < 23: alan['disable_notification'] = 'true'  # gece çalışan işin mesajı sessiz gelsin
    data = urllib.parse.urlencode(alan).encode()
    urllib.request.urlopen(f'https://api.telegram.org/bot{tok}/sendMessage', data=data, timeout=30).read()

def gonder(metin, html=True):
    """html=True: metin Telegram HTML'idir (esc() ile kaçırılmış olmalı). Biçim reddedilirse düz metin olarak yeniden dener."""
    tok, chat = os.environ.get('TELEGRAM_TOKEN'), os.environ.get('TELEGRAM_CHAT_ID')
    if not tok or not chat:
        print('Telegram ayarlı değil, mesaj gönderilmedi'); return False
    ok = True
    for m in _bol(metin):
        try:
            _yolla(tok, chat, m, html)
        except Exception as e:
            hata = type(e).__name__
            if html and getattr(e, 'code', None) == 400:
                try: _yolla(tok, chat, _duz(m)[:4000], False); continue
                except Exception as e2: hata = type(e2).__name__
            ok = False; print('Telegram hatası:', hata)  # ayrıntı (şifre içerebilir) yazılmaz
    print('Telegram gönderildi' if ok else 'Telegram gönderilemedi')
    return ok

def main():
    mod = sys.argv[1] if len(sys.argv) > 1 else ''
    if mod == 'test':
        n = len(takip())
        ok = gonder(f'✅ <b>Uyarı botu çalışıyor</b>\nTakip listende {n} hisse var.' + ('' if n else '\nTAKIP ayarı boş: GitHub Secrets\'a TAKIP ekle.'))
        sys.exit(0 if ok else 1)
    if mod == 'ornek':
        # Yeni mesaj düzenini görmek için: degisim/olaylar.json'daki en son hedef ve rapor uyarılarını örnek olarak yollar.
        liste, gruplar = takip(), {}
        for o in json.load(open(OLAY, encoding='utf8')).get('olaylar', []): gruplar.setdefault(o.get('zaman', ''), []).append(o)
        secilen = {}
        for z in sorted(gruplar, reverse=True):
            xs = gruplar[z]
            for tip in ('hedef', 'rapor'):
                if tip not in secilen and any(o['tip'] == tip and (o['kod'] in liste if tip == 'hedef' else set(o['hisseler']) & liste) for o in xs):
                    secilen[tip] = [o for o in xs if o['tip'] == tip]
            if len(secilen) == 2: break
        ok = gonder('🧪 <b>Örnek mesajlar</b>\nYeni düzen böyle görünecek. Aşağıdakiler son günlerin uyarılarından alındı.')
        for tip in ('hedef', 'rapor'):
            m = mesaj(secilen.get(tip, []), liste, False)
            if m: ok = gonder(m) and ok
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
