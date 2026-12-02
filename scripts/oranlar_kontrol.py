#!/usr/bin/env python3
"""oranlar.json biçim denetimi (haftalık görev güncelledikten sonra çalıştırır). Hata varsa 1 ile çıkar."""
import json, sys, pathlib
p = pathlib.Path(__file__).resolve().parent.parent / "oranlar.json"
d = json.loads(p.read_text(encoding="utf-8"))
err = []
num = lambda v: isinstance(v, (int, float)) and 0 <= v < 200
for k in ("guncellendi", "politika_faizi", "sektor_ort_tl"):
    if k not in d: err.append(f"{k} yok")
ids = {c["id"] for c in d["finansman"]["kolonlar"]}
for b in d["finansman"]["bankalar"]:
    for k, v in b.get("oranlar", {}).items():
        if k not in ids or not num(v): err.append(f"finansman {b['ad']} {k}={v}")
for b in d["katilma"]["bankalar"]:
    for k in ("tl", "usd", "eur", "altin"):
        v = b.get(k)
        if v and not (num(v.get("oran")) and num(v.get("pay"))): err.append(f"katilma {b['ad']} {k}={v}")
print("\n".join(err) or "oranlar.json tamam")
sys.exit(1 if err else 0)
