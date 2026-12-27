"""Haftalık tarama için kısa sorgular (yalnız okur, hiçbir dosyayı değiştirmez).

  python3 scripts/mevcut.py "Yapı Kredi" "Garanti BBVA"   # bu kurumların listedeki kampanyaları (tekrar eklememek için)
  python3 scripts/mevcut.py --biten 10                    # son 10 günde biten uygun/yeni-müşteri kampanyaları, kurum kurum
"""
import json, sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from birlestir import banka_turleri, faizli, fold, istenmeyen  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def kurum(adlar):
    liste = json.loads((ROOT / "kampanyalar.json").read_text(encoding="utf-8"))["kampanyalar"]
    for ad in adlar:
        f = fold(ad)
        bulunan = [c for c in liste if f and (f in fold(c["kurum"]) or f in c.get("ka", []))]
        print(f"\n## {ad} ({len(bulunan)})")
        for c in bulunan:
            print(f"- {c['kampanya']} | bitiş {c['bitis'] or '?'} | {c['uygunluk']}")


def biten(gun):
    bugun = date.today()
    alt, ust = (bugun - timedelta(days=gun)).isoformat(), bugun.isoformat()
    tipler, grup, gor = banka_turleri(), defaultdict(list), set()
    for p in sorted((ROOT / "parcalar").glob("*.json")):
        for c in json.loads(p.read_text(encoding="utf-8")).get("kampanyalar", []):
            anahtar = (fold(c.get("kurum", "")), fold(c.get("kampanya", "")))
            if not c.get("bitis") or not (alt <= c["bitis"] < ust) or c.get("uygunluk") not in ("uygun", "yeni-musteri"):
                continue
            if anahtar in gor or istenmeyen(c) or faizli(c, tipler):
                continue
            gor.add(anahtar)
            grup[c["kurum"]].append(c)
    print(f"Son {gun} günde biten: {sum(map(len, grup.values()))} kampanya, {len(grup)} kurum")
    for ad, liste in sorted(grup.items(), key=lambda x: -len(x[1])):
        print(f"\n## {ad} ({len(liste)})")
        for c in liste:
            print(f"- {c['kampanya']} | {c['bitis']} | {c.get('link') or ''}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "--biten":
        biten(int(a[1]) if len(a) > 1 else 10)
    elif a:
        kurum(a)
    else:
        print(__doc__)
