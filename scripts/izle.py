"""YALNIZ DENEME DALI: "Daha fazla" düğmesine basınca hangi sayfalarda yeni kampanya çıktığını ölçer (izleme/ornek.json). main'e birleştirilmez."""
import asyncio, json, re, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from izle_asil import ANAHTAR, UA, kaynaklar  # noqa: E402

EK = ["https://dunyakatilim.com.tr/kampanyalar", "https://www.kuveytturk.com.tr/kampanyalar/kendim-icin/kart-kampanyalari",
      "https://www.albaraka.com.tr/tr/world-dunyasi/kampanyalar", "https://www.albaraka.com.tr/tr/kampanyalar?slug=trend"]
OKU = """() => ({ t: document.body ? document.body.innerText : '', u: location.href })"""
BAS = """() => {
  const re = /^(\\+\\s*)?(daha fazla|daha çok|devamını|tümünü|tüm kampanyaları|diğer kampanyaları|sonraki kampanyalar)(\\s+(kampanya|fırsat|göster|gör|yükle|listele|sonuç|ürün|içerik|görüntüle|oku)\\S*){0,3}\\s*$/i;
  for (const e of document.querySelectorAll('button, a, [role=button], input[type=button], span, div')) {
    const t = (e.innerText || e.value || '').replace(/\\s+/g, ' ').trim();
    if (!t || t.length > 40 || !re.test(t.toLocaleLowerCase('tr'))) continue;
    if (e.children.length > 3) continue;
    const r = e.getBoundingClientRect(); if (r.width < 5 || r.height < 5) continue;
    const st = getComputedStyle(e); if (st.visibility === 'hidden' || st.display === 'none') continue;
    if (e.tagName === 'A') { const h = e.getAttribute('href') || ''; if (h && !h.startsWith('#') && !h.startsWith('javascript')) continue; }
    if (e.disabled) continue;
    e.scrollIntoView({ block: 'center' }); e.click(); return t;
  }
  return null;
}"""
KART = """() => { const out = []; for (const a of document.querySelectorAll('a[href*="/kampanyalar/"]')) { if (!/Kampanya Detay/i.test(a.innerText)) continue; let e = a; for (let i = 0; i < 6; i++) { e = e.parentElement; if (!e) break; if (/Kampanya Biti/i.test(e.innerText)) break; } out.push([a.href, e ? e.innerText.replace(/\\s*\\n\\s*/g, ' ‖ ') : '']); } return out; }"""


def satirlar(m):
    s = []
    for t in m.split("\n"):
        t = re.sub(r"\s+", " ", t).strip()
        if 12 <= len(t) <= 400 and ANAHTAR.search(t):
            s.append(t)
    return s


async def bak(ctx, ad, url, sinir=20):
    k = {"ad": ad}
    pg = await ctx.new_page()
    try:
        await pg.goto(url, timeout=30000, wait_until="domcontentloaded")
        await pg.wait_for_timeout(3500)
        r = await pg.evaluate(OKU); ilk = satirlar(r["t"]); son = ilk; k["once"] = len(set(ilk)); u0 = r["u"]
        n = 0
        for _ in range(sinir):
            b = await pg.evaluate(BAS)
            if not b: break
            k["dugme"] = b; n += 1
            await pg.wait_for_timeout(1500)
            r = await pg.evaluate(OKU)
            if r["u"].split("#")[0] != u0.split("#")[0]: k["gitti"] = r["u"]; break
            y = satirlar(r["t"])
            if len(set(y)) <= len(set(son)): break
            son = y
        k["basilan"] = n; k["sonra"] = len(set(son)); k["yeni"] = [t for t in dict.fromkeys(son) if t not in set(ilk)][:400 if "dunyakatilim" in url or "kuveytturk.com.tr/kampanyalar" in url or "albaraka" in url else 25]
        if "dunyakatilim" in url: k["kart"] = await pg.evaluate(KART)
    except Exception as e:  # noqa: BLE001
        k["hata"] = str(e)[:120]
    finally:
        await pg.close()
    return url, k


async def main():
    from playwright.async_api import async_playwright
    t0 = time.time()
    L = [(x["ad"], x["url"]) for x in kaynaklar()]
    L = [("ek", u) for u in EK] + [(a, u) for a, u in L if u not in EK]
    out = {}
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        ctx = await b.new_context(user_agent=UA, locale="tr-TR", viewport={"width": 412, "height": 900})
        sem = asyncio.Semaphore(6)

        async def bir(a, u):
            async with sem:
                if time.time() - t0 > 1200: return u, {"ad": a, "hata": "süre"}
                return await asyncio.wait_for(bak(ctx, a, u, 40 if a == "ek" else 20), 150)
        for r in await asyncio.gather(*(bir(a, u) for a, u in L), return_exceptions=True):
            if isinstance(r, Exception): continue
            out[r[0]] = r[1]
        await b.close()
    (ROOT / "izleme/ornek.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(len(out), "sayfa", round(time.time() - t0), "sn")


asyncio.run(main())
