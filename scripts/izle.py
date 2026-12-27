"""YALNIZ DENEME DALI: "Daha fazla" düğmesine basınca hangi sayfalarda yeni kampanya çıktığını ölçer (izleme/ornek.json). main'e birleştirilmez."""
import asyncio, json, re, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from izle_asil import ANAHTAR, UA, kaynaklar  # noqa: E402

EK = ["https://dunyakatilim.com.tr/kampanyalar", "https://www.kuveytturk.com.tr/kampanyalar/kendim-icin/kart-kampanyalari",
      "https://www.albaraka.com.tr/tr/world-dunyasi/kampanyalar", "https://www.albaraka.com.tr/tr/kampanyalar?slug=trend"]
OKU = """() => ({ t: document.body ? document.body.innerText : '', u: location.href })"""
ADAY = """() => {
  const re = /^(\\+\\s*)?(daha fazla|daha çok|tümünü|tüm kampanyaları|diğer kampanyaları|sonraki kampanyalar)(\\s+(kampanya|fırsat|göster|gör|yükle|listele|sonuç|görüntüle)\\S*){0,3}\\s*$/i;
  document.querySelectorAll('[data-df]').forEach(e => e.removeAttribute('data-df'));
  let n = 0; const out = [];
  for (const e of document.querySelectorAll('button, a, [role=button], input[type=button], span, div, p, li')) {
    const t = (e.innerText || e.value || '').replace(/\\s+/g, ' ').trim();
    if (!t || t.length > 40 || !re.test(t.toLocaleLowerCase('tr'))) continue;
    if ([...e.children].some(c => (c.innerText || '').replace(/\\s+/g, ' ').trim() === t)) continue; // en içteki öğe
    const r = e.getBoundingClientRect(); if (r.width < 5 || r.height < 5) continue;
    const a = e.closest('a'); const h = a ? a.getAttribute('href') || '' : '';
    if (h && !h.startsWith('#') && !h.toLowerCase().startsWith('javascript')) continue;
    e.setAttribute('data-df', n); out.push([n++, t, e.tagName, (e.className || '').toString().slice(0, 60), Math.round(r.top + scrollY)]);
  }
  return out;
}"""
KART = """() => { const out = []; for (const a of document.querySelectorAll('a[href*="/kampanyalar/"]')) { if (!/Kampanya Detay/i.test(a.innerText)) continue; let e = a; for (let i = 0; i < 6; i++) { e = e.parentElement; if (!e) break; if (/Kampanya Biti/i.test(e.innerText)) break; } out.push([a.href, e ? e.innerText.replace(/\\s*\\n\\s*/g, ' ‖ ') : '']); } return out; }"""


def satirlar(m):
    s = []
    for t in m.split("\n"):
        t = re.sub(r"\s+", " ", t).strip()
        if 12 <= len(t) <= 400 and ANAHTAR.search(t):
            s.append(t)
    return s


async def bak(ctx, ad, url, sinir=40):
    k = {"ad": ad, "adim": []}
    pg = await ctx.new_page()
    try:
        await pg.goto(url, timeout=30000, wait_until="domcontentloaded")
        await pg.wait_for_timeout(4000)
        for ret in ("Reddet", "Tümünü Reddet", "Çerezleri Reddet", "Hepsini Reddet"):
            try:
                e = pg.get_by_text(ret, exact=True).first
                if await e.count(): await e.click(timeout=1500); await pg.wait_for_timeout(400); break
            except Exception: pass
        r = await pg.evaluate(OKU); ilk = satirlar(r["t"]); son = ilk; k["once"] = len(set(ilk)); u0 = r["u"].split("#")[0]
        oldu = True; n = 0
        while oldu and n < sinir:
            oldu = False
            for i, t, tag, cls, y in reversed(await pg.evaluate(ADAY)):  # listenin düğmesi genelde en alttaki
                try:
                    e = pg.locator(f'[data-df="{i}"]').first
                    await e.scroll_into_view_if_needed(timeout=2000)
                    await e.click(timeout=2500, force=True)
                except Exception as x:  # noqa: BLE001
                    k["adim"].append([t, tag, cls, y, "tıklanamadı " + str(x)[:50]]); continue
                n += 1
                for _ in range(8):
                    await pg.wait_for_timeout(500)
                    r = await pg.evaluate(OKU)
                    if r["u"].split("#")[0] != u0 or len(set(satirlar(r["t"]))) > len(set(son)): break
                if r["u"].split("#")[0] != u0: k["gitti"] = r["u"]; k["adim"].append([t, tag, cls, y, "gitti"]); n = 999; break
                yy = satirlar(r["t"]); k["adim"].append([t, tag, cls, y, len(set(yy))])
                if len(set(yy)) > len(set(son)): son = yy; oldu = True; break
                if n >= sinir: break
        k["adim"] = k["adim"][:12]
        k["basilan"] = n; k["sonra"] = len(set(son)); k["yeni"] = [t for t in dict.fromkeys(son) if t not in set(ilk)][:400]
        if "dunyakatilim" in url: k["kart"] = await pg.evaluate(KART)
    except Exception as e:  # noqa: BLE001
        k["hata"] = str(e)[:160]
    finally:
        await pg.close()
    return url, k


async def main():
    from playwright.async_api import async_playwright
    t0 = time.time()
    L = [(x["ad"], x["url"]) for x in kaynaklar()]
    SEC = re.compile(r"kuveytturk\.com|albaraka\.com|vakifkatilim|qnbcard|isbank\.com\.tr/kampanyalar|getirfinans|yf\.com\.tr|fibabanka|alternatifbank|nkolay|kartavantaj|enuygunfinans|youthall|ziraatkatilim|emlakkatilim|turkiyefinans|akbank|bankkart|enpara|paycell|hayatpay|tami\.com")
    L = [("ek", u) for u in EK] + [(a, u) for a, u in L if u not in EK and SEC.search(u)]
    out = {}
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        ctx = await b.new_context(user_agent=UA, locale="tr-TR", viewport={"width": 412, "height": 900})
        sem = asyncio.Semaphore(6)

        async def bir(a, u):
            async with sem:
                if time.time() - t0 > 1200: return u, {"ad": a, "hata": "süre"}
                return await asyncio.wait_for(bak(ctx, a, u), 240)
        for r in await asyncio.gather(*(bir(a, u) for a, u in L), return_exceptions=True):
            if isinstance(r, Exception): continue
            out[r[0]] = r[1]
        await b.close()
    (ROOT / "izleme/ornek.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(len(out), "sayfa", round(time.time() - t0), "sn")


asyncio.run(main())
