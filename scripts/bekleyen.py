"""Haftalık görev için izleme/bekleyen.json'u kısa ve okunur yazdırır.
Her kaynağın yeni satırlarının altına o kurumun mevcut kampanya başlıklarını ekler (tekrar eklememek için)."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from birlestir import fold  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
b = json.loads((ROOT / "izleme/bekleyen.json").read_text(encoding="utf-8")) if (ROOT / "izleme/bekleyen.json").exists() else {"kaynaklar": {}}
k = json.loads((ROOT / "kampanyalar.json").read_text(encoding="utf-8"))["kampanyalar"]
if not b["kaynaklar"]:
    print("Bekleyen yeni satır yok.")
for kid, v in sorted(b["kaynaklar"].items(), key=lambda x: (x[1]["alan"], x[1]["ad"])):
    print(f"\n## [{v['alan']}] {v['ad']} — {v['url']}")
    for s in v["satirlar"]:
        print(f"- {s['t']}" + (f"  <{s['link']}>" if s.get("link") else ""))
    f = fold(v["ad"])
    mev = [c["kampanya"][:70] for c in k if f and (f in fold(c["kurum"]) or f in c.get("ka", []))]
    if mev:
        print("  Mevcut: " + " | ".join(mev[:20]))
d = json.loads((ROOT / "izleme/durum.json").read_text(encoding="utf-8")) if (ROOT / "izleme/durum.json").exists() else {}
oku = [v for v in d.values() if v["durum"] != "ok"]
print(f"\n(İzleme: {len(d)} sayfa, {len(oku)} tanesi okunamadı/boş)")
