"""YALNIZ DENEME DALI: kart ağlarının (World, Paraf, TROY, Sağlam Kart) kampanyalarından hangilerinin katılım bankası kartlarında da
geçtiğini bir kez okur (izleme/ornek.json). main'e birleştirilmez."""
import json, re, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from izle_asil import JS_OKU, Metin, UA  # noqa: E402

AG = {
    "Albaraka World": (["https://www.albarakaworldcard.com/kampanyalarimiz", "https://www.albaraka.com.tr/tr/world-dunyasi/kampanyalar",
                        "https://www.albaraka.com.tr/tr/kampanyalar?slug=world-kampanyalari", "https://www.albaraka.com.tr/tr/kampanyalar?slug=bireysel",
                        "https://www.albaraka.com.tr/tr/kampanyalar?slug=trend"], None),
    "Paraf": (["https://www.paraf.com.tr/kampanyalar", "https://www.paraf.com.tr/tr/kampanyalar.html", "https://www.halkbank.com.tr/tr/bireysel/kampanyalar"], r"D[üu]nya\s+Kat[ıi]l[ıi]m"),
    "World": (["https://www.worldcard.com.tr/kampanyalar"], r"Albaraka"),
    "TROY": (["https://www.troyodeme.com/tr/bireysel/kampanya-ve-firsatlar"], r"Albaraka|Kuveyt|D[üu]nya\s+Kat[ıi]l[ıi]m|t[üu]m\s+TROY|TROY\s+logolu"),
    "Sağlam Kart": (["https://www.saglamkart.com.tr/", "https://www.saglamkart.com.tr/kampanyalar", "https://www.kuveytturk.com.tr/kampanyalar/kendim-icin/kart-kampanyalari"], None),
}


def al(url):
    try:
        with urlopen(Request(url, headers={"User-Agent": UA, "Accept-Language": "tr-TR,tr;q=0.9"}), timeout=25) as r:
            html = r.read(3_000_000).decode(r.headers.get_content_charset() or "utf-8", "replace")
        p = Metin(url); p.feed(html); p._kes()
        return url, p.satirlar, None
    except Exception as e:  # noqa: BLE001
        return url, [], str(e)[:100]


def main():
    from playwright.sync_api import sync_playwright
    out = {}
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        ctx = b.new_context(user_agent=UA, locale="tr-TR", viewport={"width": 412, "height": 900})
        for ad, (listeler, suz) in AG.items():
            k = {"liste": {}, "ayrinti": {}, "okunan": 0, "hata": 0}
            baglar = {}
            for u in listeler:
                pg = ctx.new_page()
                try:
                    pg.goto(u, timeout=35000, wait_until="domcontentloaded")
                    pg.wait_for_timeout(3500)
                    for _ in range(12):
                        pg.mouse.wheel(0, 4000); pg.wait_for_timeout(350)
                    r = pg.evaluate("""() => { const a = []; for (const e of document.querySelectorAll('a[href]')) a.push([(e.innerText || e.title || (e.querySelector('img') || {}).alt || '').replace(/\\s+/g,' ').trim(), e.href]);
                      return { text: document.body ? document.body.innerText : '', a, u: location.href }; }""")
                    sat = [re.sub(r"\s+", " ", t).strip() for t in r["text"].split("\n")]
                    k["liste"][u] = {"son": r["u"], "satir": [t for t in sat if len(t) > 5][:260], "bag": len(r["a"])}
                    for t, h in r["a"]:
                        h = h.split("#")[0]
                        if re.search(r"kampanya|firsat", h, re.I) and not re.search(r"facebook|twitter|linkedin|whatsapp|gecmis|arsiv|\?slug=|x\.com|\.pdf", h, re.I) and h not in listeler:
                            baglar.setdefault(h, t)
                except Exception as e:  # noqa: BLE001
                    k["liste"][u] = {"hata": str(e)[:160]}
                finally:
                    pg.close()
            adr = list(baglar)[:150]
            with ThreadPoolExecutor(4) as ex:
                say = {}
                sonuc = list(ex.map(al, adr))
            for u, sat, h in sonuc:
                for t in {t for t, _ in sat}:
                    say[t] = say.get(t, 0) + 1
            for u, sat, h in sonuc:
                k["okunan"] += 1
                if h:
                    k["hata"] += 1; k["ayrinti"][u] = {"ad": baglar[u], "hata": h}; continue
                m = [t for t, _ in sat if len(t) > 5]
                tum = " ".join(m)
                esik = max(2, len(adr) * 0.25)
                oz = [t[:500] for t in m if say[t] <= esik]
                if suz and not re.search(suz, tum, re.I):
                    k["ayrinti"][u] = {"ad": baglar[u], "uygun": False}
                    continue
                k["ayrinti"][u] = {"ad": baglar[u], "uygun": True, "metin": oz[:45], "gecen": [t[:400] for t in m if suz and re.search(suz, t, re.I)][:6]}
            out[ad] = k
            print(ad, {u: v.get("hata") or len(v["satir"]) for u, v in k["liste"].items()}, "bağ", len(baglar), "uygun", sum(1 for v in k["ayrinti"].values() if v.get("uygun")), "hata", k["hata"])
        b.close()
    (ROOT / "izleme/ornek.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


main()
