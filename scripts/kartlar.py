"""Kampanyalarını kart kart yayımlayan bankalar (kaynaklar.json > "daha_fazla" içinde "yol" yazanlar). Yapay zekâ kullanmaz.

izle.py sayfayı gerçek tarayıcıyla açar, "Daha fazla" düğmesine sonuna kadar basar ve kartları buraya verir:
1) Kayıtlı kampanyanın bitişi sitede ileri alınmışsa kaydımız da uzar (ay başında yenilenen kampanyalar listeden düşmesin).
2) "X mağazasında N taksit" kartları banka başına TEK özet kayıtta toplanır (parcalar/taksit.json; elle düzenlenmez).
3) Kalanlardan yeni ya da metni değişmiş olanlar, resmi sayfanın metniyle izleme/bekleyen.json'a yazılır; haftalık görev kaydeder.
izleme/kartlar.json: görülen kartların başlığı, tarihi ve ayrıntı metninin özeti.
"""
import hashlib, json, re, sys, time
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.parse import unquote, urlparse
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).parent))
from birlestir import istenmeyen  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
AYLAR = {a: i for i, a in enumerate("ocak şubat mart nisan mayıs haziran temmuz ağustos eylül ekim kasım aralık".split(), 1)}
AY = "(" + "|".join(AYLAR) + ")"
BEKLEYEN_SINIR = 200   # banka başına bekleyende tutulan en fazla kart
AYRINTI_SINIR = 70     # banka başına bir günde açılan en fazla ayrıntı sayfası
EN_AZ_KART = 3         # bundan az kart geldiyse sayfa eksik okunmuştur, hiçbir şey değiştirilmez
OZET_BASLIK = "Mağazalarda vade farksız taksit listesi"


def kucuk(s):
    return (s or "").replace("İ", "i").replace("I", "ı").lower()


def norm_link(u):
    p = urlparse(u or "")
    return (p.netloc.lower().removeprefix("www.") + unquote(p.path).rstrip("/")).lower()


def _iso(g, a, y):
    a = AYLAR.get(a) if isinstance(a, str) and not a.isdigit() else int(a)
    try:
        return date(int(y), a, int(g)).isoformat()
    except (TypeError, ValueError):
        return None


def tarihler(metin):
    """(başlangıç, bitiş): kartta ya da ayrıntı metninde yazan ilk açık tarih aralığı"""
    t = kucuk(metin)
    m = re.search(rf"(\d{{1,2}}) {AY} (\d{{4}})\s*[-–]\s*(\d{{1,2}}) {AY} (\d{{4}})", t)
    if m:
        return _iso(*m.group(1, 2, 3)), _iso(*m.group(4, 5, 6))
    m = re.search(r"\b(\d{1,2})[./](\d{1,2})[./](\d{4})\s*[-–]\s*(\d{1,2})[./](\d{1,2})[./](\d{4})", t)
    if m:
        return _iso(*m.group(1, 2, 3)), _iso(*m.group(4, 5, 6))
    m = re.search(rf"\b(\d{{1,2}})(?: {AY})?\s*[-–]\s*(\d{{1,2}}) {AY} (\d{{4}})", t)  # "1 - 31 Aralık 2026", "1 Ekim – 31 Aralık 2026"
    if m:
        return _iso(m.group(1), m.group(2) or m.group(4), m.group(5)), _iso(*m.group(3, 4, 5))
    m = re.search(rf"bitiş[^:\d]{{0,12}}:?\s*(\d{{1,2}}) {AY} (\d{{4}})", t) or re.search(rf"(\d{{1,2}}) {AY} (\d{{4}}) tarihine kadar", t)
    return (None, _iso(*m.group(1, 2, 3))) if m else (None, None)


META = re.compile(
    r"^(\d+ gün kaldı!?|son \d+ gün|son gün\b.*|bugün son.*|kampanya (aralığı|bitiş)\b.*|devam ediyor|sona erdi|kampanya detayları|kampanyayı keşfet|"
    r"detaylı bilgi|hemen (katıl|başvur)|[a-zçğıöşü ]{3,24} kampanyaları|öne çıkanlar|ilginizi çekebilir)$")


def kart_oku(metin):
    """Kart metni → (başlık, açıklama, başlangıç, bitiş)"""
    par = [re.sub(r"\s+", " ", x).strip() for x in (metin or "").split("‖")]
    par = [x for x in par if x and not META.match(kucuk(x))]
    bas, bit = tarihler(metin)
    return (par[0] if par else "", " ".join(par[1:]), bas, bit)


ODUL = re.compile(r"puan|indirim|iade|hediye|parafpara|bonus|\btl\b|%")
GENEL = re.compile(r"sağlık|eğitim|okul|vergi|doğal ?gaz|pasaport|fatura|kırtasiye|igdaş|harcı|umre|hac |yeni sağlam|troy|finansman|kâr pay|kar pay")
TAKSIT = re.compile(r"\b(\d{1,2})(?:['’‘]?\s?(?:e|ye|a|ya))?\s*(?:aya?\s+)?(?:varan\s+)?(?:vade farksız\s+)?taksit")


def taksit_magaza(baslik):
    """'Hepsiburada'da Peşin Fiyatına 6 Aya Varan Taksit Fırsatı!' → ('Hepsiburada', 6); mağaza taksiti değilse None"""
    k = kucuk(baslik)
    n = TAKSIT.search(k)
    if not n or ODUL.search(k) or GENEL.search(k):
        return None
    b = re.sub(r"^(Dünya Katılım )?Paraf [İi]le ", "", baslik)
    m = re.match(r"^(.*?)['’‘]\s?(?:de|da|te|ta|nda|nde|ya|ye)\b", b, re.I)
    if not m or re.search(r"\s\d{1,2}$", m.group(1)):  # "İşbir Yatak ile 6'ya varan": kesme işareti sayının
        m = re.match(r"^(\S+) (?:de|da|te|ta)\s", b) or re.match(r"^(.*?)\s+(?:ile|mağaza\w*|alışveriş\w*|harcama\w*)\b", b, re.I)
    if not m:
        return None
    ad = re.sub(r"\s+(mağaza\w*|resmi web.*|alışveriş\w*|harcama\w*)$", "", m.group(1), flags=re.I)
    ad = re.sub(r"\.com(\.tr)?$", "", ad, flags=re.I).strip(" -")
    return (ad, int(n.group(1))) if 2 <= len(ad) <= 40 and 2 <= int(n.group(1)) <= 24 else None


_SIRA = {h: i for i, h in enumerate("0123456789abcçdefgğhıijklmnoöpqrsştuüvwxyz")}


def tr_sira(s):
    return [_SIRA.get(h, -1) for h in kucuk(s)]


def taksit_kaydi(kurum, url, magazalar):
    """[(mağaza, taksit, bitiş)] → tek özet kayıt"""
    tekil = {}
    for ad, n, bit in magazalar:
        a = kucuk(ad)
        if a not in tekil or n > tekil[a][1]:
            tekil[a] = (ad, n, bit)
    liste = sorted(tekil.values(), key=lambda x: (-x[1], tr_sira(x[0])))
    if not liste:
        return None
    say = Counter(b for _, _, b in liste if b)
    ortak = say.most_common(1)[0][0] if say else None
    grup = {}
    for ad, n, bit in liste:
        ek = f" (son gün {bit[8:10]}.{bit[5:7]}.{bit[:4]})" if bit and bit != ortak else ""
        grup.setdefault(n, []).append(ad + ek)
    sayilar = sorted(grup)
    return {
        "kurum": kurum, "kampanya": OZET_BASLIK, "tur": "faizsiz taksit",
        "fayda": f"{len(liste)} mağazada {sayilar[0]}-{sayilar[-1]} taksit" if len(sayilar) > 1 else f"{len(liste)} mağazada {sayilar[0]} taksit",
        "baslangic": None, "bitis": ortak,
        "kosul": f"{kurum} kredi kartıyla, vade farksız. " + " · ".join(f"{n} taksit: {', '.join(grup[n])}" for n in reversed(sayilar))
                 + ". Taksit sayısı ürüne ve sepet tutarına göre azalabilir; ödeme ekranında taksiti seç.",
        "teyitsiz": False, "uygunluk": "kredi-karti", "link": url, "oneCikan": False, "kaynak": "resmi", "alan": "bankalar",
    }


KALIP = re.compile(  # her sayfada aynı olan hukuki / genel cümleler: haftalık görev okumasın
    r"sms.{0,3}i ücretsiz|operatörler|saklı tutar|geriye dönük|geçmişe yönelik|iptal ve iade|iade ve iptal|iadesi ile birlikte|kişisel veri|6563|5549|"
    r"sektör bilgisinin|parafpara transfer|kullanılarak yapılan|kullanarak yapılan|kayıp, çalıntı|başarılı satış|bilgisinin verilmesinden sonra|"
    r"kayıtlı cep telefonu numara|t\.c\. kimlik|kabul e(d|t)|aydınlatma metni|müşteri iletişim merkezi|hemen başvur|paylaş$|bankacılığın keyfini|yasal (mevzuat|düzenleme)", re.I)


def ayrinti(url, menu):
    """Resmi sayfanın kendine özgü satırları (menü ve kalıp cümleler çıkarılmış)"""
    from izle import Metin, UA
    with urlopen(Request(url, headers={"User-Agent": UA, "Accept-Language": "tr-TR,tr;q=0.9"}), timeout=25) as r:
        html = r.read(3_000_000).decode(r.headers.get_content_charset() or "utf-8", "replace")
    p = Metin(url)
    p.feed(html)
    p._kes()
    out = []
    for t, _ in p.satirlar:
        if len(t) < 6 or t in menu or t in out:
            continue
        if re.match(r"^(diğer|benzer|ilgili|ilginizi çekebilecek)\b.{0,20}(kampanya|fırsat)", kucuk(t)):
            break
        out.append(t)
    if any("requested url was rejected" in t.lower() for t in out):
        raise OSError("site isteği geri çevirdi")
    return out


def _ozet(satirlar):
    """Kampanyanın özü: tutarlar, yüzdeler, taksit sayıları ve SMS kodları (tarih ve sayfa düzeni sayılmaz). Aynıysa kampanya aynıdır."""
    t = kucuk(" ".join(satirlar))
    oz = set(re.findall(r"\d[\d.,]*\s*(?:tl|₺)", t)) | set(re.findall(r"%\s*\d+(?:[.,]\d+)?", t)) | set(re.findall(r"(\S+) yaz(?:ıp|arak|ılarak)", t)) | set(re.findall(r"\d+ (?:aya varan )?taksit", t))
    return hashlib.sha1("|".join(sorted(re.sub(r"[\s“”\"]", "", x) for x in oz)).encode()).hexdigest()[:12]


BOS_OZET = _ozet([])


def isle(sayfalar, *, bugun=None, cek=ayrinti, bekle=1.2, kok=ROOT):
    """sayfalar: {url: {"ad", "alan", "kart": {link: metin}, "menu": [...]}} · dönüş: özet metni"""
    bugun = bugun or date.today().isoformat()
    dp, bp = kok / "izleme/kartlar.json", kok / "izleme/bekleyen.json"
    durum = json.loads(dp.read_text(encoding="utf-8")) if dp.exists() else {"kart": {}}
    gor = durum["kart"]
    parca = {p: json.loads(p.read_text(encoding="utf-8")) for p in sorted((kok / "parcalar").glob("*.json")) if p.name != "taksit.json"}
    kayit = {}
    for d in parca.values():
        for c in d.get("kampanyalar", []):
            if c.get("link"):
                kayit.setdefault(norm_link(c["link"]), []).append(c)
    bekleyen = json.loads(bp.read_text(encoding="utf-8")) if bp.exists() else {"kaynaklar": {}}
    tp = kok / "parcalar/taksit.json"
    ozetler = {c["kurum"]: c for c in (json.loads(tp.read_text(encoding="utf-8"))["kampanyalar"] if tp.exists() else [])}
    say = Counter()
    magazalar = {}
    for url, s in sayfalar.items():
        if len(s["kart"]) < EN_AZ_KART:
            say["eksik sayfa"] += 1
            continue
        bugunku = {norm_link(l) for l in s["kart"]}
        eski_baslik = {v["baslik"]: k for k, v in gor.items() if v["ad"] == s["ad"] and k not in bugunku}
        menu, acilan, yeni = set(s.get("menu") or []), 0, []
        for link, metin in s["kart"].items():
            b, a, bas, bit = kart_oku(metin)
            if not b:
                continue
            say["kart"] += 1
            k = norm_link(link)
            e = gor.get(k)
            if bit and bit < bugun:  # "geçmiş kampanyalar" da sayfada duruyor olabilir
                say["bitmiş"] += 1
                continue
            m = taksit_magaza(b)
            if m:
                magazalar.setdefault((s["ad"], url), []).append((*m, bit))
                gor[k] = {"ad": s["ad"], "baslik": b, "bit": bit, "ilk": (e or {}).get("ilk", bugun), "son": bugun}
                continue
            kay = kayit.get(k) or []
            if not kay and b in eski_baslik:  # aynı kampanya, bu ay yeni adresle
                kay = kayit.get(eski_baslik[b]) or []
                e = e or gor.get(eski_baslik[b])
            if not kay and istenmeyen({"kurum": s["ad"], "kampanya": b, "fayda": a, "kosul": "", "tur": ""}):
                say["istenmeyen"] += 1
                continue
            det, dh = None, (e or {}).get("dh")
            # sitede duruyor ama bildiğimiz tarih yeni geçmiş: uzatılmış olabilir, 10 gün boyunca yeni tarihi sor
            sure_doldu = bool(e) and bool(e.get("bit")) and 0 < (date.fromisoformat(bugun) - date.fromisoformat(e["bit"])).days <= 10
            if (e is None or k not in gor or e["baslik"] != b or (bit and bit != e.get("bit")) or not dh or sure_doldu) and acilan < AYRINTI_SINIR:
                acilan += 1
                try:
                    det = cek(link, menu)
                    dh = _ozet(det)
                    if not bit:
                        bas, bit = tarihler(" ".join(det))
                except Exception:  # noqa: BLE001  (sayfa açılmadı: kartın kendi bilgisiyle sürer, yarın yeniden denenir)
                    say["ayrıntı açılmadı"] += 1
                if bekle:
                    time.sleep(bekle)
            bit = bit or (e or {}).get("bit")
            if bit and bit < bugun:
                say["bitmiş"] += 1
                gor[k] = {"ad": s["ad"], "baslik": b, "bit": bit, "ilk": (e or {}).get("ilk", bugun), "son": bugun, **({"dh": dh} if dh else {})}
                continue
            # başlık oynamış (ya da karta menü yazısı karışmış) olabilir: adres ve kampanyanın özü aynıysa kampanya aynıdır
            ayni_kart = bool(e) and (e["baslik"] == b or (det is not None and dh != BOS_OZET and e.get("dh") == dh and _ozet([e["baslik"]]) == _ozet([b])))
            ayni_metin = ayni_kart and (det is None or not e.get("dh") or e["dh"] == dh)
            for c in kay:  # sitede uzatılan ya da yeni ayda yenilenen kampanya
                # kaydımız kartı ilk gördüğümüzde zaten bitmişse koşulları eskidir: uzatılmaz, haftalık görev yeniden yazar
                if ayni_kart and bit and c.get("bitis") and e["ilk"] <= c["bitis"] < bit:
                    c["bitis"], c["link"] = bit, link
                    if bas:
                        c["baslangic"] = bas
                    say["uzatılan"] += 1
            gecerli = any((c.get("bitis") or "9999") >= bugun for c in kay)
            if not (gecerli if e is None else ayni_metin):
                yeni.append({"t": b + (f" — {a}" if a and kucuk(a) != kucuk(b) else "") + (f" · {bas or '?'} → {bit}" if bit else ""), "link": link, "ilk": bugun,
                             **({"detay": [t[:320] for t in det if not KALIP.search(t)][:16]} if det else {})})
            gor[k] = {"ad": s["ad"], "baslik": b, "bit": bit, "ilk": (e or {}).get("ilk", bugun), "son": bugun, **({"dh": dh} if dh else {})}
        if yeni:
            kid = "kart-" + hashlib.sha1(url.encode()).hexdigest()[:8]
            q = bekleyen["kaynaklar"].setdefault(kid, {"ad": s["ad"], "alan": s["alan"], "url": url, "satirlar": []})
            linkler = {x["link"] for x in yeni}
            q["satirlar"] = ([x for x in q["satirlar"] if x.get("link") not in linkler] + yeni)[-BEKLEYEN_SINIR:]
            say["yeni"] += len(yeni)
    for (ad, url), liste in magazalar.items():  # aynı bankanın iki liste sayfası varsa mağazalar birleşir
        tum = [x for (a2, _), l in magazalar.items() if a2 == ad for x in l]
        r = taksit_kaydi(ad, next(u for (a2, u) in magazalar if a2 == ad), tum)
        if r:
            ozetler[ad] = r
    for k in [k for k, v in gor.items() if (date.fromisoformat(bugun) - date.fromisoformat(v["son"])).days > 120]:
        del gor[k]
    for p, d in parca.items():
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if ozetler:
        tp.write_text(json.dumps({"alan": "bankalar", "tarih": bugun, "kampanyalar": [ozetler[a] for a in sorted(ozetler)]}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    durum["guncel"] = bugun
    dp.write_text(json.dumps(durum, ensure_ascii=False, indent=0, sort_keys=True) + "\n", encoding="utf-8")
    bp.write_text(json.dumps(bekleyen, ensure_ascii=False, indent=0, sort_keys=True) + "\n", encoding="utf-8")
    return "Kartlar: " + (" · ".join(f"{k} {v}" for k, v in say.items()) or "yok") + "".join(f" · {a}: {c['fayda']}" for a, c in sorted(ozetler.items()))
