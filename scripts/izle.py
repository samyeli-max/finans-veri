"""YALNIZ DENEME DALI: Dünya Katılım'ın Paraf kampanya sayfalarını bulur (izleme/ornek.json). main'e birleştirilmez."""
import json, re, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from izle_asil import Metin, UA  # noqa: E402

KOK = "https://dunyakatilim.com.tr"


def ham(url):
    with urlopen(Request(url, headers={"User-Agent": UA, "Accept-Language": "tr-TR,tr;q=0.9"}), timeout=25) as r:
        return r.read(6_000_000).decode(r.headers.get_content_charset() or "utf-8", "replace")


def al(url):
    try:
        p = Metin(url); p.feed(ham(url)); p._kes()
        return url, [t for t, _ in p.satirlar], None
    except Exception as e:  # noqa: BLE001
        return url, [], str(e)[:100]


def main():
    from playwright.sync_api import sync_playwright
    out = {"harita": {}, "liste": {}, "ayrinti": {}}
    adr = set()
    for s in ("/robots.txt", "/sitemap.xml", "/sitemap-0.xml", "/sitemap_index.xml", "/tr/sitemap.xml"):
        try:
            m = ham(KOK + s)
            u = re.findall(r"https?://[^\s<>\"']+", m)
            out["harita"][s] = {"uzunluk": len(m), "adres": len(u), "kampanya": sum("kampanya" in x for x in u), "ornek": u[:5]}
            adr |= {x for x in u if "/kampanyalar/" in x}
            for alt in [x for x in u if x.endswith(".xml")][:8]:
                try:
                    v = re.findall(r"https?://[^\s<>\"']+", ham(alt)); adr |= {x for x in v if "/kampanyalar/" in x}
                    out["harita"][alt] = {"adres": len(v), "kampanya": sum("kampanya" in x for x in v)}
                except Exception as e:  # noqa: BLE001
                    out["harita"][alt] = str(e)[:80]
        except Exception as e:  # noqa: BLE001
            out["harita"][s] = str(e)[:80]
    OKU = """() => ({ text: document.body.innerText, a: [...document.querySelectorAll('a[href]')].map(e => [(e.innerText||'').replace(/\\s+/g,' ').trim(), e.href]), b: [...document.querySelectorAll('button,[role=tab],select option')].map(e => (e.innerText||e.textContent||'').replace(/\\s+/g,' ').trim()).filter(Boolean) })"""
    with sync_playwright() as pw:
        b = pw.chromium.launch(); ctx = b.new_context(user_agent=UA, locale="tr-TR", viewport={"width": 1280, "height": 1000})
        for u in (KOK + "/kampanyalar", KOK + "/kampanyalar/pazarama-paraf", KOK + "/kampanyalar?kategori=paraf", KOK + "/paraf-kampanyalari", KOK + "/kampanyalar/paraf-kampanyalari"):
            pg = ctx.new_page()
            try:
                pg.goto(u, timeout=35000, wait_until="domcontentloaded"); pg.wait_for_timeout(4000)
                for _ in range(10): pg.mouse.wheel(0, 3000); pg.wait_for_timeout(300)
                r = pg.evaluate(OKU); k = {"son": pg.url, "satir": [t for t in r["text"].split("\n") if len(t.strip()) > 3][:160], "bag": [x for x in r["a"] if "kampanya" in x[1]][:120], "dugme": r["b"][:60]}
                adr |= {x[1].split("#")[0].split("?")[0] for x in r["a"] if "/kampanyalar/" in x[1]}
                if u.endswith("/kampanyalar"):
                    for ad in ("Paraf Kampanyaları", "Paraf", "Kart Kampanyaları", "Taksit Kampanyaları", "Tümü", "Daha Fazla"):
                        try:
                            e = pg.get_by_text(ad, exact=False).first
                            if e.count() == 0: continue
                            e.click(timeout=3000); pg.wait_for_timeout(2500)
                            r2 = pg.evaluate(OKU); y = {x[1].split("#")[0].split("?")[0] for x in r2["a"] if "/kampanyalar/" in x[1]}
                            k.setdefault("tik", {})[ad] = {"son": pg.url, "yeni": sorted(y - adr)[:80]}; adr |= y
                        except Exception as e:  # noqa: BLE001
                            k.setdefault("tik", {})[ad] = str(e)[:100]
                out["liste"][u] = k
            except Exception as e:  # noqa: BLE001
                out["liste"][u] = str(e)[:140]
            finally:
                pg.close()
        b.close()
    L = sorted({x.split("#")[0].split("?")[0] for x in adr if x.startswith(KOK)})[:260]
    with ThreadPoolExecutor(4) as ex:
        S = list(ex.map(al, L))
    say = {}
    for _, m, _ in S:
        for t in set(m): say[t] = say.get(t, 0) + 1
    esik = max(2, len(L) * 0.25)
    for u, m, h in S:
        out["ayrinti"][u] = h or [t[:420] for t in m if len(t) > 5 and say[t] <= esik][:22]
    out["say"] = {"adres": len(L)}
    (ROOT / "izleme/ornek.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(len(L), "kampanya sayfası")


main()
