"""YALNIZ DENEME DALI: üç bankanın kampanya listesini ve ayrıntı sayfalarını bir kez okur (izleme/ornek.json). main'e birleştirilmez."""
import collections, json, re, sys, time
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from izle_asil import Metin, UA  # noqa: E402

LISTE = {
    "Kuveyt Türk": ["https://www.kuveytturk.com.tr/kampanyalar"],
    "Albaraka": ["https://www.albaraka.com.tr/tr/kampanyalar"],
    "Dünya Katılım": ["https://dunyakatilim.com.tr/kampanyalar"],
}


def al(url):
    with urlopen(Request(url, headers={"User-Agent": UA, "Accept-Language": "tr-TR,tr;q=0.9"}), timeout=25) as r:
        html = r.read(3_000_000).decode(r.headers.get_content_charset() or "utf-8", "replace")
    p = Metin(url); p.feed(html); p._kes()
    return p.satirlar


out = {}
for ad, adresler in LISTE.items():
    kayit = {"liste": [], "ayrinti": {}}
    ziyaret, sira = set(), list(adresler)
    while sira and len(ziyaret) < 70:
        u = sira.pop(0)
        if u in ziyaret:
            continue
        ziyaret.add(u)
        try:
            sat = al(u)
        except Exception as e:  # noqa: BLE001
            kayit["ayrinti"][u] = [f"HATA {str(e)[:80]}"]
            continue
        if u in adresler:
            kayit["liste"] = [[t, h] for t, h in sat][:500]
        else:
            kayit["ayrinti"][u] = [t for t, _ in sat if len(t) > 5]
        kok = urlparse(adresler[0])
        for t, h in sat:
            if not h:
                continue
            x = urlparse(h)
            if x.netloc == kok.netloc and x.path.startswith(kok.path.rstrip("/") + "/") and h.split("#")[0] not in ziyaret:
                sira.append(h.split("#")[0].split("?")[0])
        time.sleep(0.6)
    say = collections.Counter(t for v in kayit["ayrinti"].values() for t in set(v))
    esik = max(2, len(kayit["ayrinti"]) * 0.2)
    kayit["ayrinti"] = {u: [t[:600] for t in v if say[t] <= esik][:70] for u, v in kayit["ayrinti"].items()}  # menü/altbilgi çıkar
    out[ad] = kayit
    print(ad, len(kayit["liste"]), "satır,", len(kayit["ayrinti"]), "ayrıntı")
(ROOT / "izleme/ornek.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
