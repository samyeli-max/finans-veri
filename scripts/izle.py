"""YALNIZ DENEME DALI: aday kampanya sayfalarını bir kez açar, okunabiliyor mu diye izleme/ornek.json'a yazar.
main dalına birleştirilmez."""
import json, re, sys
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
UA = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36"
sys.path.insert(0, str(ROOT / "scripts"))
from izle_asil import Metin, ANAHTAR, JS_OKU  # asıl betiğin kopyası

ADAY = json.loads((ROOT / "aday.json").read_text(encoding="utf-8"))


def suz(sat):
    return [(t, h) for t, h in sat if 12 <= len(t) <= 400 and ANAHTAR.search(t)]


def duz(a):
    try:
        with urlopen(Request(a["url"], headers={"User-Agent": UA, "Accept-Language": "tr-TR,tr;q=0.9"}), timeout=20) as r:
            raw = r.read(3_000_000)
            cs = r.headers.get_content_charset() or "utf-8"
            son, kod = r.geturl(), r.status
        html = raw.decode(cs, "replace")
        p = Metin(a["url"]); p.feed(html); p._kes()
        m = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
        return {"yol": "duz", "kod": kod, "son": son, "baslik": re.sub(r"\s+", " ", m.group(1)).strip()[:120] if m else "", "sat": suz(p.satirlar)}
    except Exception as e:  # noqa: BLE001
        return {"yol": "duz", "hata": str(e)[:120], "sat": []}


def tarayici(grup):
    from playwright.sync_api import sync_playwright
    out = []
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        ctx = b.new_context(user_agent=UA, locale="tr-TR", viewport={"width": 412, "height": 900})
        for a in grup:
            pg = ctx.new_page()
            try:
                r0 = pg.goto(a["url"], timeout=20000, wait_until="domcontentloaded")
                pg.wait_for_timeout(3500)
                r = pg.evaluate(JS_OKU)
                sat = suz([(re.sub(r"\s+", " ", t).strip(), None) for t in r["text"].split("\n")])
                sat = [(t, r["a"].get(t)) for t, _ in sat]
                out.append((a, {"yol": "tarayici", "kod": r0.status if r0 else None, "son": pg.url, "baslik": pg.title()[:120], "sat": sat}))
            except Exception as e:  # noqa: BLE001
                out.append((a, {"yol": "tarayici", "hata": str(e)[:120], "sat": []}))
            finally:
                pg.close()
        b.close()
    return out


def main():
    with ThreadPoolExecutor(12) as ex:
        ilk = list(zip(ADAY, ex.map(duz, ADAY)))
    kalan = [a for a, r in ilk if not r["sat"] or a.get("js")]
    sonuc = {a["url"]: (a, r) for a, r in ilk}
    gr = [kalan[i::4] for i in range(4)]
    with ThreadPoolExecutor(4) as ex:
        for grup in ex.map(tarayici, [g for g in gr if g]):
            for a, r in grup:
                r["duz_hata"] = sonuc[a["url"]][1].get("hata")
                sonuc[a["url"]] = (a, r)
    cikti = [{**a, **{k: v for k, v in r.items() if k != "sat"}, "satir": len(r["sat"]), "ornek": [[t, h] for t, h in r["sat"]][:400]} for a, r in sonuc.values()]
    (ROOT / "izleme/ornek.json").write_text(json.dumps(cikti, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(len(cikti), "aday;", sum(1 for c in cikti if c["satir"]), "okundu")


if __name__ == "__main__":
    main()
