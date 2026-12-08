#!/usr/bin/env python3
"""BIST Katılım endeksleri üyeleri (resmî kaynak: Borsa İstanbul hisse-endeks dağılımı dosyası).
Çıktılar:
  katilim/endeks.json     — güncel üyeler: tum (XKTUM), k100, k50, k30, adlar
  katilim/degisiklik.json — liste değiştikçe eklenen / çıkarılan hisseler (son 20 değişiklik)
Yalnız hisse kodları, şirket adları ve tarihler yazılır."""
import json, os, sys, urllib.request
from datetime import datetime, timedelta, timezone

URL = 'https://www.borsaistanbul.com/datum/hisse_endeks_ds.csv'
UA = {'User-Agent': 'Mozilla/5.0 (finans-veri egitim uygulamasi)', 'Accept-Language': 'tr-TR'}
TR = timezone(timedelta(hours=3))
OUT = 'katilim'
IDX = {'XKTUM': 'tum', 'XK100': 'k100', 'XK050': 'k50', 'XK030': 'k30'}

def main():
    raw = urllib.request.urlopen(urllib.request.Request(URL, headers=UA), timeout=60).read()
    text = raw.decode('utf-8-sig', 'replace') if raw[:3] == b'\xef\xbb\xbf' else raw.decode('utf-8', 'replace')
    if 'BILESEN' not in text[:200]:
        text = raw.decode('cp1254', 'replace')
    lists = {v: set() for v in IDX.values()}
    names, date = {}, None
    for line in text.splitlines()[2:]:
        p = line.split(';')
        if len(p) < 6: continue
        code = p[0].strip().split('.')[0]
        key = IDX.get(p[2].strip())
        if not key or not code: continue
        lists[key].add(code)
        names[code] = p[1].strip()
        date = date or p[5].strip()
    if len(lists['tum']) < 100:  # bozuk / eksik indirme: eski listeyi koru
        print('Katılım Tüm listesi beklenenden kısa:', len(lists['tum'])); sys.exit(1)
    os.makedirs(OUT, exist_ok=True)
    now = datetime.now(TR).strftime('%Y-%m-%dT%H:%M')
    path = f'{OUT}/endeks.json'
    old = json.load(open(path, encoding='utf-8')) if os.path.exists(path) else None
    doc = {'guncelleme': now, 'kaynak': 'Borsa İstanbul hisse-endeks dağılımı', 'veriTarihi': date,
           **{k: sorted(v) for k, v in lists.items()}, 'adlar': {c: names[c] for c in sorted(lists['tum'])}}
    # Değişiklik günlüğü
    ch_path = f'{OUT}/degisiklik.json'
    log = json.load(open(ch_path, encoding='utf-8')) if os.path.exists(ch_path) else {'degisiklikler': []}
    if old:
        prev = set(old.get('tum', []))
        added, removed = sorted(lists['tum'] - prev), sorted(prev - lists['tum'])
        if added or removed:
            log['degisiklikler'].insert(0, {'tarih': now[:10], 'veriTarihi': date, 'eklenen': added, 'cikan': removed,
                                            'cikanAdlar': {c: old.get('adlar', {}).get(c, c) for c in removed}})
            log['degisiklikler'] = log['degisiklikler'][:20]
            print('Değişiklik:', len(added), 'eklendi,', len(removed), 'çıktı')
    log['guncelleme'] = now
    json.dump(doc, open(path, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    json.dump(log, open(ch_path, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print({k: len(v) for k, v in lists.items()}, 'veri', date)

if __name__ == '__main__':
    main()
