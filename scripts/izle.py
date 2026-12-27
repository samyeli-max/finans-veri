"""YALNIZ DENEME DALI: üç bankanın açılmış kampanya listelerini kart kart, gereken ayrıntı sayfalarını yavaşça okur (izleme/ornek.json).
main'e birleştirilmez."""
import json, re, sys, time
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from izle_asil import Metin, UA  # noqa: E402

ADAY = """() => {
  const re = /^(daha fazla)(\\s+(kampanya|göster|gör|yükle)\\S*){0,3}\\s*$/i;
  document.querySelectorAll('[data-df]').forEach(e => e.removeAttribute('data-df'));
  let n = 0;
  for (const e of document.querySelectorAll('button, a, [role=button], span, div')) {
    const t = (e.innerText || '').replace(/\\s+/g, ' ').trim();
    if (!t || t.length > 40 || !re.test(t.toLocaleLowerCase('tr'))) continue;
    if ([...e.children].some(c => (c.innerText || '').replace(/\\s+/g, ' ').trim() === t)) continue;
    const r = e.getBoundingClientRect(); if (r.width < 5 || r.height < 5) continue;
    const a = e.closest('a'); const h = a ? a.getAttribute('href') || '' : '';
    if (h && !h.startsWith('#') && !h.toLowerCase().startsWith('javascript')) continue;
    e.setAttribute('data-df', n++);
  }
  return n;
}"""
KART = """(yol) => { const m = {}; for (const a of document.querySelectorAll('a[href]')) { let u; try { u = new URL(a.href); } catch { continue; }
    if (!u.pathname.includes(yol) || u.pathname.replace(/\\/$/, '').endsWith(yol.replace(/\\/$/, ''))) continue;
    let e = a, son = a; for (let i = 0; i < 7 && e; i++) { const t = (e.innerText || '').trim(); const adet = new Set([...e.querySelectorAll('a[href]')].map(x => x.href.split('#')[0]).filter(h => h.includes(yol))).size; if (t.length > 700 || adet > 1) break; son = e; e = e.parentElement; }
    const k = u.href.split('#')[0]; const t = (son.innerText || '').replace(/\\s*\\n\\s*/g, ' ‖ ').trim(); if (!m[k] || t.length > m[k].length) m[k] = t; }
  return m; }"""
SITE = {
    "Kuveyt Türk": ("https://www.kuveytturk.com.tr/kampanyalar", "/kampanyalar/kendim-icin/"),
    "Albaraka": ("https://www.albaraka.com.tr/tr/kampanyalar", "/kampanyalar/detay/"),
    "Dünya Katılım": ("https://dunyakatilim.com.tr/kampanyalar", "/kampanyalar/"),
}
ISTENMEYEN = re.compile(r"akaryak|\bmil\b|miles|ara[çc] kirala|enterprise|u[çc]ak|havalar|kasko|sigorta|\bİMM\b|\bimm\b|scooter|bes ek|pratik bes|yolcu360|windy", re.I)


def al(url):
    try:
        with urlopen(Request(url, headers={"User-Agent": UA, "Accept-Language": "tr-TR,tr;q=0.9"}), timeout=25) as r:
            html = r.read(3_000_000).decode(r.headers.get_content_charset() or "utf-8", "replace")
        p = Metin(url); p.feed(html); p._kes()
        return [t for t, _ in p.satirlar if len(t) > 5]
    except Exception as e:  # noqa: BLE001
        return ["HATA " + str(e)[:90]]


def main():
    from playwright.sync_api import sync_playwright
    out = {}
    with sync_playwright() as pw:
        b = pw.chromium.launch(); ctx = b.new_context(user_agent=UA, locale="tr-TR", viewport={"width": 1280, "height": 1000})
        for ad, (url, yol) in SITE.items():
            pg = ctx.new_page(); k = {"kart": {}, "ayrinti": {}}
            try:
                pg.goto(url, timeout=40000, wait_until="domcontentloaded"); pg.wait_for_timeout(4000)
                for ret in ("Reddet", "Tümünü Reddet", "Çerezleri Reddet"):
                    try:
                        e = pg.get_by_text(ret, exact=True).first
                        if e.count(): e.click(timeout=1500); break
                    except Exception: pass
                bos = 0
                for _ in range(45):
                    n = pg.evaluate(ADAY)
                    if not n: break
                    once = len(pg.evaluate("document.body.innerText"))
                    try:
                        e = pg.locator(f'[data-df="{n - 1}"]').first; e.scroll_into_view_if_needed(timeout=2000); e.click(timeout=2500, force=True)
                    except Exception: break
                    for _ in range(10):
                        pg.wait_for_timeout(400)
                        if len(pg.evaluate("document.body.innerText")) > once + 40: break
                    else:
                        bos += 1
                        if bos > 1: break
                k["kart"] = pg.evaluate(KART, yol)
            except Exception as e:  # noqa: BLE001
                k["hata"] = str(e)[:150]
            finally:
                pg.close()
            out[ad] = k; print(ad, len(k["kart"]), k.get("hata"))
        b.close()
    DK = {"schafer-1000", "sochic", "turkcell-pasaj", "veteriner-ve-pet-shop", "vaillant", "vatan", "vestel", "yatas", "twist", "zsa-zsa-zsu", "troy-pttavm"}
    for ad, k in out.items():
        n = 0
        for u, t in k["kart"].items():
            baslik = t.split(" ‖ ")[0] + " " + t
            if ad == "Dünya Katılım":
                if u.rstrip("/").split("/")[-1] not in DK: continue
            elif ad == "Kuveyt Türk":
                if ISTENMEYEN.search(baslik) or (re.search(r"taksit", baslik, re.I) and not re.search(r"indirim|puan|iade|hediye|do[ğg]al ?gaz", baslik, re.I)): continue
            elif ISTENMEYEN.search(baslik): continue
            if n >= 60: break
            n += 1; m = al(u); k["ayrinti"][u] = m; time.sleep(1.5 if ad == "Dünya Katılım" else 0.8)
        say = {}
        for m in k["ayrinti"].values():
            for t in set(m): say[t] = say.get(t, 0) + 1
        esik = max(2, len(k["ayrinti"]) * 0.3)
        k["ayrinti"] = {u: [t[:520] for t in m if say[t] <= esik][:30] for u, m in k["ayrinti"].items()}
        print(ad, "ayrıntı", n)
    (ROOT / "izleme/ornek.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


main()
