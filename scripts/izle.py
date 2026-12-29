"""Kampanya sayfalarını izler (GitHub Actions'ta her gün, yapay zekâ kullanmadan).

kaynaklar.json'daki her kurum/derleme/forum sayfasını çeker, görünen metni satırlara böler,
kampanyaya benzeyen satırlardan daha önce HİÇ görülmemiş olanları izleme/bekleyen.json'a ekler.
Haftalık görev yalnız bu yeni satırları okur; sayfaları yeniden gezmez.

izleme/gorulen.json : kaynak → görülmüş satırların kısa özetleri (sha1[:10])
izleme/bekleyen.json: kaynak → henüz işlenmemiş yeni satırlar (metin + varsa link)
izleme/durum.json   : kaynak → son çekme sonucu (ok / bos / hata)
kaynaklar.json > "daha_fazla": kampanyalarını "Daha fazla" düğmesinin arkasında saklayan sayfalar. "yol" yazanlar satır satır
değil kart kart işlenir (scripts/kartlar.py); ötekilerde düğmeye basıldıktan sonra görünen satırlar okunur.
"""
import hashlib, json, re, sys, time, unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
IZ = ROOT / "izleme"
UA = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36"
SATIR_SINIR = 60          # kaynak başına bekleyende tutulan en fazla satır
TEKRAR_BEKLE = 60         # sn; sonuna kadar açılan listeler yanıt vermezse yeniden denemeden önce
GORULEN_SINIR = 6000      # kaynak başına hatırlanan satır özeti
ANAHTAR = re.compile(
    r"kampanya|f[ıi]rsat|indirim|iade|cashback|puan|chip|bonus|hediye|kazan|[öo]d[üu]l|taksit|kupon|"
    r"davet|arkada[şs]|yeni m[üu][şs]teri|ho[şs] geldin|[çc]ekili[şs]|bedava|[üu]cretsiz|son g[üu]n|"
    r"\d+\s*(?:tl|₺)|₺\s*\d|%\s*\d|\d\s*%|\d{1,2}[./]\d{1,2}[./]\d{2,4}",
    re.I,
)
BLOK = {"p", "div", "li", "tr", "td", "th", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "br", "a", "span", "button", "dt", "dd"}
ATLA = {"script", "style", "noscript", "svg", "template", "head", "iframe"}


class Metin(HTMLParser):
    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base, self.atla, self.parca, self.satirlar, self.href = base, 0, [], [], None

    def _kes(self):
        t = re.sub(r"\s+", " ", " ".join(self.parca)).strip()
        if t:
            self.satirlar.append((t, self.href))
        self.parca = []

    def handle_starttag(self, tag, attrs):
        if tag in ATLA:
            self.atla += 1
        elif tag in BLOK:
            self._kes()
            if tag == "a":
                h = dict(attrs).get("href")
                self.href = urljoin(self.base, h) if h and not h.startswith(("javascript:", "#", "mailto:", "tel:")) else None

    def handle_endtag(self, tag):
        if tag in ATLA:
            self.atla = max(0, self.atla - 1)
        elif tag in BLOK:
            self._kes()
            if tag == "a":
                self.href = None

    def handle_data(self, d):
        if not self.atla:
            self.parca.append(d)


def slug(s):
    s = unicodedata.normalize("NFKD", s.lower().replace("ı", "i")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:60]


def kaynaklar():
    k = json.loads((ROOT / "kaynaklar.json").read_text(encoding="utf-8"))
    out = []
    for alan, liste in k["alanlar"].items():
        for x in liste:
            if x.get("url"):
                out.append({"ad": x["kurum"], "alan": alan, "url": x["url"]})
            for u in x.get("ek_url", []) or []:
                out.append({"ad": x["kurum"], "alan": alan, "url": u})
    for grup, alan in (("derleme", "sosyal"), ("forum", "sosyal")):
        for x in k.get(grup, []):
            if x.get("url"):
                out.append({"ad": x["ad"], "alan": alan, "url": x["url"]})
    for x in k.get("izle", []):  # elle eklenen ek sayfalar (forum bölümleri vb.)
        out.append({"ad": x["ad"], "alan": x.get("alan", "sosyal"), "url": x["url"]})
    seen, uniq = set(), []
    for x in out:
        if x["url"] not in seen:
            seen.add(x["url"])
            x["id"] = slug(x["ad"]) + "-" + hashlib.sha1(x["url"].encode()).hexdigest()[:6]
            uniq.append(x)
    return uniq


def cek(x):
    try:
        req = Request(x["url"], headers={"User-Agent": UA, "Accept-Language": "tr-TR,tr;q=0.9"})
        with urlopen(req, timeout=25) as r:
            raw = r.read(3_000_000)
            cs = r.headers.get_content_charset() or "utf-8"
        p = Metin(x["url"])
        p.feed(raw.decode(cs, "replace"))
        p._kes()
        sat = []
        for t, h in p.satirlar:
            if 12 <= len(t) <= 400 and ANAHTAR.search(t):
                sat.append((t, h))
        return x, "ok" if sat else "bos", None, sat
    except Exception as e:  # noqa: BLE001
        return x, "hata", str(e)[:120], []


JS_OKU = """() => {
  const a = {};
  for (const e of document.querySelectorAll('a[href]')) { const t = (e.innerText || '').replace(/\\s+/g, ' ').trim(); if (t) a[t] = e.href; }
  return { text: document.body ? document.body.innerText : '', a };
}"""


JS_DAHA = """() => {
  const re = /^(daha fazla)(\\s+(kampanya|fırsat|göster|gör|yükle)\\S*){0,3}$/;
  document.querySelectorAll('[data-df]').forEach(e => e.removeAttribute('data-df'));
  let n = 0;
  for (const e of document.querySelectorAll('button, a, [role=button], span, div')) {
    const t = (e.innerText || '').replace(/\\s+/g, ' ').trim();
    if (!t || t.length > 40 || !re.test(t.toLocaleLowerCase('tr'))) continue;
    if ([...e.children].some(c => (c.innerText || '').replace(/\\s+/g, ' ').trim() === t)) continue;  // en içteki öğe
    const r = e.getBoundingClientRect(); if (r.width < 5 || r.height < 5) continue;
    const a = e.closest('a'), h = a ? a.getAttribute('href') || '' : '';
    if (h && !h.startsWith('#') && !h.toLowerCase().startsWith('javascript')) continue;  // başka sayfaya giden bağlantı
    e.setAttribute('data-df', n++);
  }
  return n;
}"""
JS_KART = """(yol) => {
  const m = {}, son0 = yol.replace(/\\/$/, '');
  for (const a of document.querySelectorAll('a[href]')) {
    let u; try { u = new URL(a.href); } catch { continue; }
    if (!u.pathname.includes(yol) || u.pathname.replace(/\\/$/, '').endsWith(son0)) continue;
    let e = a, kutu = a;
    for (let i = 0; i < 7 && e; i++) {  // tek kampanyayı saran en büyük kutu
      const adet = new Set([...e.querySelectorAll('a[href]')].map(x => x.href.split('#')[0]).filter(h => h.includes(yol))).size;
      if ((e.innerText || '').trim().length > 700 || adet > 1) break;
      kutu = e; e = e.parentElement;
    }
    const k = u.href.split('#')[0], t = (kutu.innerText || '').replace(/\\s*\\n\\s*/g, ' ‖ ').trim();
    if (!m[k] || t.length > m[k].length) m[k] = t;
  }
  return m;
}"""


def hepsini_ac(pg, sinir=45):
    """"Daha fazla" düğmesine yeni içerik geldikçe basar (listenin düğmesi sayfanın en altındaki)"""
    for ret in ("Reddet", "Tümünü Reddet", "Çerezleri Reddet"):  # çerez penceresi düğmeyi örtmesin
        try:
            e = pg.get_by_text(ret, exact=True).first
            if e.count():
                e.click(timeout=1500)
                break
        except Exception:  # noqa: BLE001
            pass
    bos = 0
    for _ in range(sinir):
        n = pg.evaluate(JS_DAHA)
        if not n:
            return
        once = len(pg.evaluate("document.body.innerText"))
        try:
            e = pg.locator(f'[data-df="{n - 1}"]').first
            e.scroll_into_view_if_needed(timeout=2000)
            e.click(timeout=2500, force=True)
        except Exception:  # noqa: BLE001
            return
        for _ in range(12):
            pg.wait_for_timeout(400)
            if len(pg.evaluate("document.body.innerText")) > once + 40:
                bos = 0
                break
        else:
            bos += 1
            if bos > 1:
                return


def tarayici(liste, genis=None, kartlar=None):
    """urllib ile okunamayan (engelli ya da JavaScript'le yüklenen) sayfalar için gerçek tarayıcı (Playwright). Yoksa atlanır.
    genis: "Daha fazla" düğmesi olan sayfalar; "yol" yazanların kampanya kartları kartlar sözlüğüne konur."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {}
    out = {}
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        ctx = b.new_context(user_agent=UA, locale="tr-TR", viewport={"width": 412, "height": 900})
        for x in liste:
            pg = ctx.new_page()
            try:
                pg.goto(x["url"], timeout=30000, wait_until="domcontentloaded")
                pg.wait_for_timeout(3500)
                g = (genis or {}).get(x["url"])
                if g:
                    hepsini_ac(pg)
                r = pg.evaluate(JS_OKU)
                if g and g.get("yol") and kartlar is not None:
                    k = pg.evaluate(JS_KART, g["yol"])
                    if k:  # menu: liste sayfasının bütün satırları (gizli menüler dahil); ayrıntı sayfalarındaki aynı satırlar atılır
                        p = Metin(x["url"])
                        p.feed(pg.content())
                        p._kes()
                        kartlar[x["url"]] = {"ad": x["ad"], "alan": x["alan"], "kart": k,
                                             "menu": [re.sub(r"\s+", " ", t).strip() for t in r["text"].split("\n")] + [t for t, _ in p.satirlar]}
                sat = []
                for t in r["text"].split("\n"):
                    t = re.sub(r"\s+", " ", t).strip()
                    if 12 <= len(t) <= 400 and ANAHTAR.search(t):
                        sat.append((t, r["a"].get(t)))
                out[x["url"]] = ("ok" if sat else "bos", None, sat)
            except Exception as e:  # noqa: BLE001
                out[x["url"]] = ("hata", str(e)[:120], [])
            finally:
                pg.close()
        b.close()
    return out


def oku(p, bos):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else bos


def main():
    bugun = date.today().isoformat()
    IZ.mkdir(exist_ok=True)
    gorulen = oku(IZ / "gorulen.json", {})
    bekleyen = oku(IZ / "bekleyen.json", {"kaynaklar": {}})
    durum = {}
    liste = kaynaklar()
    with ThreadPoolExecutor(16) as ex:
        sonuc = list(ex.map(cek, liste))
    # kaynaklar.json > "tarayici": listesi JavaScript'le yüklenen sayfalar (düz çekim yalnız menüyü görür)
    kj = json.loads((ROOT / "kaynaklar.json").read_text(encoding="utf-8"))
    genis = {g["url"]: g for g in kj.get("daha_fazla", [])}
    zorunlu = set(kj.get("tarayici", [])) | set(genis)
    kart = {}
    tekrar = tarayici([x for x, d, _, _ in sonuc if d != "ok" or x["url"] in zorunlu], genis, kart)
    # Sonuna kadar açılan listeler günün asıl kaynağı: site o an yanıt vermediyse (29.12.2026, Kuveyt Türk) biraz bekleyip iki kez daha dene
    for _ in range(2):
        eksik = [x for x, *_r in sonuc if x["url"] in genis and (tekrar.get(x["url"], ("hata",))[0] != "ok" or (genis[x["url"]].get("yol") and x["url"] not in kart))]
        if not eksik:
            break
        print("Yeniden deneniyor: " + ", ".join(f"{x['ad']} ({tekrar.get(x['url'], ('', 'yok'))[1]})" for x in eksik))
        time.sleep(TEKRAR_BEKLE)
        tekrar.update({u: v for u, v in tarayici(eksik, genis, kart).items() if v[0] == "ok"})
    sonuc = [(x, *tekrar[x["url"]], ) if x["url"] in tekrar and tekrar[x["url"]][0] == "ok" else (x, d, h, s) for x, d, h, s in sonuc]
    tarayicili = sum(1 for x, d, _, _ in sonuc if x["url"] in tekrar and d == "ok")
    yeni_top = 0
    for x, d, hata, sat in sonuc:
        durum[x["id"]] = {"ad": x["ad"], "alan": x["alan"], "url": x["url"], "durum": d, "satir": len(sat), "tarih": bugun, **({"hata": hata} if hata else {})}
        if d != "ok":
            continue
        ilk_kez = x["id"] not in gorulen
        g = gorulen.setdefault(x["id"], [])
        gs = set(g)
        yeni = []
        for t, h in sat:
            k = hashlib.sha1(t.lower().encode()).hexdigest()[:10]
            if k in gs:
                continue
            gs.add(k)
            g.append(k)
            yeni.append({"t": t, **({"link": h} if h else {}), "ilk": bugun})
        del g[:-GORULEN_SINIR]
        if ilk_kez or not yeni or x["url"] in kart:  # ilk çekiş yalnız taban çizgisi; kartlı sayfaları kartlar.py işler
            continue
        b = bekleyen["kaynaklar"].setdefault(x["id"], {"ad": x["ad"], "alan": x["alan"], "url": x["url"], "satirlar": []})
        b["satirlar"] = (b["satirlar"] + yeni)[-SATIR_SINIR:]
        yeni_top += len(yeni)
    bekleyen["guncel"] = bugun
    for ad, v in (("gorulen.json", gorulen), ("bekleyen.json", bekleyen), ("durum.json", durum)):
        (IZ / ad).write_text(json.dumps(v, ensure_ascii=False, indent=0 if ad != "gorulen.json" else None, sort_keys=True) + "\n", encoding="utf-8")
    if kart:
        try:
            import kartlar
            print(kartlar.isle(kart, bugun=bugun))
        except Exception as e:  # noqa: BLE001  (kart işleme bozulursa günlük izleme yine kaydedilsin)
            print(f"UYARI kartlar işlenemedi: {type(e).__name__} {str(e)[:200]}")
    say = {k: sum(1 for v in durum.values() if v["durum"] == k) for k in ("ok", "bos", "hata")}
    print(f"Tarayıcıyla kurtarılan: {tarayicili}")
    print(f"İzleme: {len(liste)} sayfa · ok {say['ok']} · boş {say['bos']} · hata {say['hata']} · yeni satır {yeni_top} · bekleyen kaynak {len(bekleyen['kaynaklar'])}")


if __name__ == "__main__":
    sys.exit(main())
