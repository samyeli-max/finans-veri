#!/usr/bin/env python3
"""Türkiye resmî tatilleri ve arife (yarım gün) günleri: bu yıl + 2 yıl.
Kaynak: 'holidays' kütüphanesi (dini bayramlar takvim hesabı). tatil/ek.json elle eklenen günler (idari izin, Diyanet düzeltmesi) için;
oradaki 'ekle' listesi eklenir, 'cikar' listesi çıkarılır. Çıktı: tatil/tatiller.json"""
import json, os
from datetime import date, timedelta, datetime, timezone
import holidays

y0 = date.today().year
tat, arife = {}, set()
for y in range(y0, y0 + 3):
    for d, n in sorted(holidays.Turkey(years=y).items()):
        tat[d.isoformat()] = n
        if ('Ramazan' in n or 'Kurban' in n) and (d - timedelta(days=1)).isoformat() not in tat:
            prev = d - timedelta(days=1)
            if prev not in holidays.Turkey(years=prev.year): arife.add(prev.isoformat())
    arife.add(f'{y}-10-28')
os.makedirs('tatil', exist_ok=True)
ek = json.load(open('tatil/ek.json', encoding='utf-8')) if os.path.exists('tatil/ek.json') else {'ekle': {}, 'cikar': [], 'not': 'Idari izin ya da Diyanet duzeltmesi icin elle ekle: {"ekle": {"2027-01-02": "idari izin"}, "cikar": []}'}
tat.update(ek.get('ekle', {}))
for d in ek.get('cikar', []): tat.pop(d, None); arife.discard(d)
arife -= set(tat)
doc = {'guncelleme': datetime.now(timezone(timedelta(hours=3))).strftime('%Y-%m-%dT%H:%M'), 'tatiller': dict(sorted(tat.items())), 'arife': sorted(arife)}
json.dump(doc, open('tatil/tatiller.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
if not os.path.exists('tatil/ek.json'): json.dump(ek, open('tatil/ek.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
print(len(tat), 'tatil,', len(arife), 'arife')
