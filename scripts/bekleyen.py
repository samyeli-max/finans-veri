"""Haftalık görev için izleme/bekleyen.json'u kısa ve okunur yazdırır.
Her kaynağın yeni satırlarının altına o kurumun mevcut kampanya başlıklarını ekler (tekrar eklememek için)."""
import json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from birlestir import fold  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
b = json.loads((ROOT / "izleme/bekleyen.json").read_text(encoding="utf-8")) if (ROOT / "izleme/bekleyen.json").exists() else {"kaynaklar": {}}
k = json.loads((ROOT / "kampanyalar.json").read_text(encoding="utf-8"))["kampanyalar"]
# Kampanya taşımayan satırlar yazdırılmaz (veriden silinmez): yalnız fiyat, sayaç, "son güncelleme", IP adresi
GURULTU = re.compile(
    r"^[\W\d]*(tl|₺)?\W*$|^(toplam )?\d[\d.]* (program|kampanya)\b|\d+ (aktif )?kampanya$|^daha fazla göster|"
    r"^son güncelleme|^\W*15 dakika gecikmeli|^tüm sektörler|\bip( address)?: ?\d|^[\d.]+ [0-9a-f]{16}$|^\d[\d.]* kampanya izlendi",
    re.I,
)
gizli = 0
if not b["kaynaklar"]:
    print("Bekleyen yeni satır yok.")
for kid, v in sorted(b["kaynaklar"].items(), key=lambda x: (x[1]["alan"], x[1]["ad"])):
    satirlar = [s for s in v["satirlar"] if not GURULTU.search(s["t"].strip())]
    gizli += len(v["satirlar"]) - len(satirlar)
    if not satirlar:
        continue
    print(f"\n## [{v['alan']}] {v['ad']} — {v['url']}")
    for s in satirlar:
        print(f"- {s['t']}" + (f"  <{s['link']}>" if s.get("link") else ""))
        for t in s.get("detay", []):  # resmi sayfanın metni (kartlar.py ekler): bu satır için ayrıca sayfa açmak gerekmez
            print(f"    | {t}")
    f = fold(v["ad"])
    mev = [c["kampanya"][:70] for c in k if f and (f in fold(c["kurum"]) or f in c.get("ka", []))]
    if mev:
        print("  Mevcut: " + " | ".join(mev[:20]))
d = json.loads((ROOT / "izleme/durum.json").read_text(encoding="utf-8")) if (ROOT / "izleme/durum.json").exists() else {}
oku = sorted((v for v in d.values() if v["durum"] != "ok"), key=lambda v: v["url"])
print(f"\n(İzleme: {len(d)} sayfa, {len(oku)} tanesi otomatik okunamadı; kampanya taşımayan {gizli} satır gizlendi)")
# Otomatik okunamayanlar: her hafta sırayla en fazla 12 tanesi elle (WebFetch) açılır
from datetime import date
if oku:
    n = 12
    parca = len(oku) // n + (1 if len(oku) % n else 0)
    i = date.today().isocalendar()[1] % parca
    print("\n## Bu hafta elle açılacak sayfalar (en fazla 12):")
    for v in oku[i * n:(i + 1) * n]:
        print(f"- [{v['alan']}] {v['ad']} — {v['url']}")
