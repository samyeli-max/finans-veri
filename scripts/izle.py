"""YALNIZ DENEME DALI: tek tük ayrıntı sayfası okur (izleme/ornek.json). main'e birleştirilmez."""
import json, sys, time
from pathlib import Path
from urllib.request import Request, urlopen
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from izle_asil import Metin, UA  # noqa: E402
L = ["https://www.kuveytturk.com.tr/kampanyalar/kendim-icin/kart-kampanyalari/vatanda-10000-tlye-varan-indirim-firsati",
     "https://www.albaraka.com.tr/tr/kampanyalar/detay/vade-farksiz-kampanyasi",
     "https://www.albaraka.com.tr/tr/kampanyalar/detay/albarakalilara-ozel-ucretsiz-ispark-kampanyasi-1",
     "https://dunyakatilim.com.tr/kampanyalar/altina-altin", "https://dunyakatilim.com.tr/kampanyalar/davetetkazan"]
out = {}
for u in L:
    try:
        with urlopen(Request(u, headers={"User-Agent": UA, "Accept-Language": "tr-TR,tr;q=0.9"}), timeout=30) as r:
            h = r.read(3_000_000).decode(r.headers.get_content_charset() or "utf-8", "replace")
        p = Metin(u); p.feed(h); p._kes(); out[u] = [t[:700] for t, _ in p.satirlar if len(t) > 12]
    except Exception as e:  # noqa: BLE001
        out[u] = [str(e)[:100]]
    time.sleep(1)
(ROOT / "izleme/ornek.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
