#!/usr/bin/env python3
"""Alan taramalarının parçalarını (parcalar/*.json) tek kampanyalar.json'da birleştirir.

Kurallar
- Bitiş tarihi geçmiş kampanyalar çıkar.
- Bitiş tarihi belirsiz kampanya, parçası 21 günden eskiyse çıkar (kimse yeniden görmemiş demek).
- Geleneksel (mevduat) bankalarının faizli fırsatları çıkar: hoş geldin faizi, yüksek mevduat faizi, faizli kredi.
  Katılım bankaları ve faizsiz fırsatlar kalır. Banka türü kaynaklar.json'dan okunur.
- Kullanıcının istemediği türler çıkar: yakıt, çekiliş, araç kiralama, mil, otobüs/uçak bileti, scooter,
  Turkcell/Vodafone aboneliği şartı olanlar, sigorta kampanyaları; BES kampanyaları yalnız kaynakta
  açıkça tamamen masrafsız (giriş aidatı ve yönetim gider kesintisi yok) yazıyorsa kalır (fonksiyon: istenmeyen).
- Aynı kampanya birden fazla parçada varsa birleşir (id → aynı kurum+link → aynı kurum+bitiş+benzer başlık).
  En yeni parçadaki kayıt esas alınır, boş alanları diğerinden tamamlanır.
- "eklenme": kampanyanın ilk görüldüğü gün; önceki kampanyalar.json'dan korunur.

Kullanım: python3 scripts/birlestir.py [--bugun YYYY-MM-DD]   (depo kökünde çalıştır)
Çıkış kodu 0 değilse doğrulama hatası vardır; kampanyalar.json yazılmaz.
"""
import hashlib
import json
import re
import sys
import unicodedata
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UYGUNLUK = {"uygun", "kontrol", "yeni-musteri", "kredi-karti", "maas-emekli"}
UYGUNLUK_METNI = {"uygun": "Uygun", "kontrol": "Kontrol et", "yeni-musteri": "Yeni müşteri şartı",
                  "kredi-karti": "Kredi kartı gerekir", "maas-emekli": "Maaş/emekli şartı"}
FAIZLI_TUR = {"hoş geldin faizi", "yüksek mevduat faizi", "mevduat faizi", "düşük faizli kredi", "faizli kredi"}
FAIZ_KELIME = re.compile(r"(hoş ?geldin faiz|mevduat faiz|yüksek faiz|faiz oranı|%\s*\d+[.,]?\d*\s*faiz|vadeli mevduat|günlük kazandıran|gecelik faiz)", re.I)
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
GENEL_LINK = re.compile(r"/(kampanyalar|campaigns|firsatlar|kampanya)/?$", re.I)


def fold(s: str) -> str:
    s = (s or "").replace("ı", "i").replace("İ", "I")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def kid(kurum: str, kampanya: str) -> str:
    return hashlib.sha1(f"{kurum}|{kampanya}".encode()).hexdigest()[:10]


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def banka_turleri() -> dict:
    """kurum adı (katlanmış) → tip (katilim / mevduat / ...)"""
    out = {}
    p = ROOT / "kaynaklar.json"
    if not p.exists():
        return out
    for alan in load(p).get("alanlar", {}).values():
        for k in alan:
            for ad in [k["kurum"], *k.get("diger_adlar", [])]:
                out[fold(ad)] = k.get("tip", "")
    return out


def alias_gruplari() -> list:
    """kaynaklar.json'daki kurum + diğer adları (katlanmış) gruplar halinde. Kişisel bilgi içermez."""
    k = ROOT / "kaynaklar.json"
    out = []
    if k.exists():
        for alan in load(k).get("alanlar", {}).values():
            for x in alan:
                out.append({fold(a) for a in [x["kurum"], *x.get("diger_adlar", [])] if fold(a)})
    return out


def kurum_anahtarlari(kurum: str, gruplar: list) -> list:
    """Kampanyanın kurumunu tanıyan katlanmış adlar. Uygulama bunları kullanıcının kendi (telefondaki)
    hesap listesiyle karşılaştırır; 'hesabın var mı / yeni müşteri mi' kararı telefonda verilir, burada değil."""
    parcalar = {fold(p) for p in re.split(r"[/(),]", kurum) if fold(p)} | {fold(kurum)}
    out = set(parcalar)
    for g in gruplar:
        if g & parcalar:
            out |= g
    return sorted(out)


def geleneksel_banka(kurum: str, tipler: dict) -> bool:
    f = fold(kurum)
    tip = tipler.get(f)
    if tip is None:  # "Ziraat Bankası / Bankkart" gibi
        tip = next((t for ad, t in tipler.items() if ad and (f.startswith(ad) or ad.startswith(f))), "")
    return tip == "mevduat"


# Kullanıcının istemediği kampanyalar (uygulamadaki src/firsat/data.ts excludedReason ile aynı kurallar):
# yakıt, çekiliş, araç kiralama, mil, otobüs/uçak bileti, Turkcell/Vodafone aboneliği şartı olanlar.
def _low(s):
    return (s or "").replace("İ", "i").replace("I", "ı").lower()


RX_YAKIT = re.compile(r"yak[ıi]t|akaryak[ıi]t|benzin|motorin|otogaz|\blpg\b|\bopet\b|\bshell\b|petrol ofisi|aytemiz|totalenergies")
RX_KIRALAMA = re.compile(r"araç kirala|arac kirala|rent ?a ?car|oto kirala|kiralık araç")
RX_MIL = re.compile(r"\bmil\b|mil[- ]?puan|miles ?(&|and) ?smiles|\bmiles\b|\bmil(ler|leri|lerini|ini|i)\b")
RX_BILET = re.compile(r"otobüs|otobus|uçak|ucak|havayolu|hava yolu|uçuş|ucus|pegasus|bolpuan|bolbol|\bthy\b|türk hava|turkish airlines|\bajet\b|sunexpress|pamukkale (seyahat|turizm)|kamil koç")
RX_OPERATOR = re.compile(r"(vodafone|turkcell)\s*['’]?\s*(l[ıi]|abone|müşteri|musteri|platinum|faturan|hatt|kullanıc)")
# Scooter: yalnız başlık ve kurum (genel iade kampanyalarında örnek olarak geçen "Hop" sayılmaz)
RX_SCOOTER = re.compile(r"scooter|sk[uü]ter|\bhop\b|binbin|\bmart[ıi] (scooter|sürüş|surus|moped|e-?bisiklet)")
# BES: kurum emeklilik şirketi, tür "bes ek katkı" ya da başlıkta BES geçen kampanyalar
RX_BES = re.compile(r"\bbes\b|bireysel emeklilik|otomatik katılım|otomatik katilim|devlet katkı")
RX_MASRAFSIZ = re.compile(
    r"masrafs[ıi]z (bes|emeklilik|plan|sözleşme)|(bes|plan|sözleşme)\S* (tamamen )?masrafs[ıi]z|tamamen masrafs[ıi]z|"
    r"hiçbir (kesinti|masraf)|(tüm )?kesintiler(i)? (yok|alınmaz|uygulanmaz)|"
    r"giriş aidat[ıi] (ve|,) yönetim gider(i)? kesintisi (yok|alınmaz|alinmaz|uygulanmaz)|"
    r"yönetim gider(i)? kesintisi (ve|,) giriş aidat[ıi] (yok|alınmaz|alinmaz|uygulanmaz)")
# Sigorta: poliçe/ürün kelimeleri başlık + faydada ya da kurum sigorta şirketi.
# Kredi kampanyalarındaki "sigortalı" (ör. hayat sigortalı faizsiz kredi) sayılmaz.
RX_SIGORTA = re.compile(r"sigortas[ıi]|sigortada|sigortay|kasko|poliçe|\bpolice\b|\btss\b|\bdask\b|tamamlay[ıi]c[ıi] sağl|"
                        r"bütünleşik sigorta|sigortam\.?net|tamsağlık|ferdi kaza")
RX_SIGORTA_KURUM = re.compile(r"sigorta|^(allianz|axa|mapfre|sompo|aksigorta|neova|zurich|generali|unico|groupama|eureko|quick)\b")


def bes_mi(c: dict) -> bool:
    k = _low(c.get("kurum", ""))
    return bool(re.search(r"emeklilik|^agesa", k) or _low(c.get("tur")) == "bes ek katkı" or RX_BES.search(_low(c.get("kampanya", ""))))


def masrafsiz(c: dict) -> bool:
    return bool(RX_MASRAFSIZ.search(_low(f"{c.get('kampanya', '')} {c.get('fayda', '')} {c.get('kosul', '')}")))


def sigorta_mi(c: dict) -> bool:
    return bool(RX_SIGORTA_KURUM.search(_low(c.get("kurum", ""))) or RX_SIGORTA.search(_low(f"{c.get('kampanya', '')} {c.get('fayda', '')}")))


def istenmeyen(c: dict):
    t = _low(f"{c.get('kampanya', '')} {c.get('fayda', '')}")
    k = _low(c.get("kurum", ""))
    if RX_YAKIT.search(t) or re.match(r"(opet|shell|petrol ofisi|aytemiz|totalenergies)", k):
        return "yakıt"
    if c.get("tur") == "çekiliş" or re.search(r"çekiliş|cekilis", _low(c.get("kampanya", ""))):
        return "çekiliş"
    if RX_KIRALAMA.search(t):
        return "araç kiralama"
    tkpay = k.startswith("tkpay") or "tkpay" in t  # TKPAY (THY'nin cüzdanı) kullanıcı istediği için kalır
    if RX_MIL.search(t) and not tkpay:
        return "mil"
    if not tkpay and RX_BILET.search(t) or re.match(r"(obilet|pegasus|thy|türk hava|ajet|sunexpress|biletall|flypgs|kamil koç|metro turizm|pamukkale)", k):
        return "bilet"
    hepsi = _low(f"{c.get('kampanya', '')} {c.get('fayda', '')} {c.get('kosul', '')} {c.get('uygunlukMetni', '')}")
    if re.match(r"(turkcell|vodafone)\b", k) and not re.search(r"\bpay\b", k):
        return "operatör"
    if RX_OPERATOR.search(hepsi) or (re.match(r"(paycell|vodafone pay)", k) and re.search(r"faturana yans[ıi]t", hepsi)):
        return "operatör"
    if RX_SCOOTER.search(_low(c.get("kampanya", ""))) or re.match(r"(hop|binbin|martı scooter)\b", k):
        return "scooter"
    if bes_mi(c):
        return None if masrafsiz(c) else "masraflı BES"
    if sigorta_mi(c):
        return "sigorta"
    return None


def faizli(c: dict, tipler: dict) -> bool:
    if not geleneksel_banka(c["kurum"], tipler):
        return False
    if "faizsiz" in fold(c.get("tur", "")) or "faizsiz" in fold(c.get("kampanya", "")):
        return False
    if c.get("tur", "").lower() in FAIZLI_TUR:
        return True
    return bool(FAIZ_KELIME.search(f"{c.get('kampanya', '')} {c.get('fayda', '')}"))


def normalize(c: dict, parca_tarih: str, alan: str) -> dict:
    c = dict(c)
    c["kurum"] = c["kurum"].strip()
    c["kampanya"] = re.sub(r"\s+", " ", c["kampanya"]).strip()
    c["id"] = c.get("id") or kid(c["kurum"], c["kampanya"])
    for k in ("baslangic", "bitis"):
        v = c.get(k)
        c[k] = v if isinstance(v, str) and DATE_RE.match(v) else None
    kosul = (c.get("kosul") or "").strip()
    if kosul.startswith("(teyitsiz)"):
        kosul = kosul[len("(teyitsiz)"):].strip()
        c["teyitsiz"] = True
    c["kosul"] = kosul
    c["teyitsiz"] = bool(c.get("teyitsiz")) or "teyit edilemedi" in kosul.lower()
    if c.get("uygunluk") not in UYGUNLUK:
        c["uygunluk"] = "kontrol"
    c["uygunlukMetni"] = c.get("uygunlukMetni") or UYGUNLUK_METNI[c["uygunluk"]]
    c["link"] = c.get("link") or None
    c["oneCikan"] = bool(c.get("oneCikan"))
    c["fayda"] = (c.get("fayda") or "").strip()
    c["tur"] = (c.get("tur") or "diğer").strip().lower()
    c["alan"] = c.get("alan") or alan
    et = c.get("etiketler")
    if isinstance(et, list):
        et = [str(x).strip().lower() for x in et if str(x).strip()]
        c["etiketler"] = sorted(set(et)) or None
    else:
        c.pop("etiketler", None)
    if not c.get("etiketler"):
        c.pop("etiketler", None)
    c["_parca_tarih"] = parca_tarih
    return c


def baslik_benzer(a: str, b: str) -> bool:
    ta, tb = set(fold(a).split()), set(fold(b).split())
    if not ta or not tb:
        return False
    return len(ta & tb) / min(len(ta), len(tb)) >= 0.7


def ayri_sayfa(a, b) -> bool:
    """Aynı sitenin aynı bölümündeki iki ayrı ayrıntı sayfası: başlıkları benzese de ayrı kampanyalardır
    ("Fakir'de 3.000 TL ParafPara" / "Barbour'da 3.000 TL ParafPara")."""
    if not a or not b or GENEL_LINK.search(a) or GENEL_LINK.search(b):
        return False
    (ka, sa), (kb, sb) = (re.sub(r"^https?://(www\.)?", "", x.lower()).split("?")[0].rstrip("/").rpartition("/")[::2] for x in (a, b))
    return bool(ka and "/" in ka) and ka == kb and sa != sb


def birlestir(kayitlar: list) -> list:
    """Aynı kampanyaları birleştir; en yeni parça esas."""
    kayitlar = sorted(kayitlar, key=lambda c: c["_parca_tarih"], reverse=True)
    out: list = []
    for c in kayitlar:
        hit = None
        for o in out:
            if o["id"] == c["id"]:
                hit = o
            elif fold(o["kurum"]) == fold(c["kurum"]):
                if c["link"] and o["link"] == c["link"] and not GENEL_LINK.search(c["link"]):
                    hit = o
                elif o["bitis"] == c["bitis"] and baslik_benzer(o["kampanya"], c["kampanya"]) and not ayri_sayfa(o["link"], c["link"]):
                    hit = o
            if hit:
                break
        if hit:
            for k, v in c.items():
                if hit.get(k) in (None, "", False) and v not in (None, ""):
                    hit[k] = v
            hit["oneCikan"] = hit["oneCikan"] or c["oneCikan"]
            hit.setdefault("_ids", set()).add(c["id"])
        else:
            out.append(c)
    return out


def main(argv):
    bugun = date.today().isoformat()
    if "--bugun" in argv:
        bugun = argv[argv.index("--bugun") + 1]
    eski_tarih = (date.fromisoformat(bugun) - timedelta(days=21)).isoformat()
    cok_eski = (date.fromisoformat(bugun) - timedelta(days=120)).isoformat()
    tipler = banka_turleri()
    gruplar = alias_gruplari()

    onceki = {}
    hedef = ROOT / "kampanyalar.json"
    if hedef.exists():
        for c in load(hedef).get("kampanyalar", []):
            onceki[c["id"]] = c.get("eklenme")

    kayitlar, hatalar, cikan = [], [], {"biten": 0, "eski": 0, "faizli": 0}
    for p in sorted((ROOT / "parcalar").glob("*.json")):
        d = load(p)
        pt = d.get("tarih")
        if not (isinstance(pt, str) and DATE_RE.match(pt)):
            hatalar.append(f"{p.name}: 'tarih' YYYY-MM-DD olmalı")
            continue
        for i, c in enumerate(d.get("kampanyalar", [])):
            if not c.get("kurum") or not c.get("kampanya"):
                hatalar.append(f"{p.name}[{i}]: kurum/kampanya eksik")
                continue
            c = normalize(c, pt, p.stem)
            if c["bitis"] and c["bitis"] < bugun:
                cikan["biten"] += 1
                continue
            # Bitiş tarihi olmayanlar: parça 21 günden eskiyse ya da kampanya 120 günden uzun süredir listedeyse
            ilk = onceki.get(kid(c["kurum"], c["kampanya"]))
            if not c["bitis"] and (pt < eski_tarih or (ilk and ilk < cok_eski)):
                cikan["eski"] += 1
                continue
            if faizli(c, tipler):
                cikan["faizli"] += 1
                continue
            if istenmeyen(c):
                cikan["istenmeyen"] = cikan.get("istenmeyen", 0) + 1
                continue
            c.pop("musteri", None)
            c.pop("yeniMusteri", None)
            c["ka"] = kurum_anahtarlari(c["kurum"], gruplar)
            kayitlar.append(c)

    if hatalar:
        print("HATA:\n" + "\n".join(hatalar[:30]))
        return 1

    sonuc = birlestir(kayitlar)
    for c in sonuc:
        ilk = [onceki.get(i) for i in {c["id"], *c.pop("_ids", set())} if onceki.get(i)]
        if isinstance(c.get("eklenme"), str) and DATE_RE.match(c["eklenme"]):
            ilk.append(c["eklenme"])
        c["eklenme"] = min(ilk) if ilk else bugun
        c.pop("_parca_tarih", None)
    sonuc.sort(key=lambda c: (not c["oneCikan"], c["bitis"] or "9999", fold(c["kurum"])))
    ids = [c["id"] for c in sonuc]
    if len(ids) != len(set(ids)):
        print("HATA: tekrar eden id")
        return 1
    if not sonuc:
        print("HATA: hiç kampanya yok, yazılmadı")
        return 1

    g, a, y = bugun[8:10], bugun[5:7], bugun[0:4]
    out = {"kaynak": f"Kampanya taraması – {g}.{a}.{y}", "tarih": bugun, "kampanyalar": sonuc}
    hedef.write_text(json.dumps(out, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    yeni = sum(1 for c in sonuc if c["eklenme"] == bugun)
    print(f"OK: {len(sonuc)} kampanya ({yeni} yeni) · çıkarılan: {cikan['biten']} biten, {cikan['eski']} eskimiş, {cikan['faizli']} faizli (geleneksel banka), {cikan.get('istenmeyen', 0)} istenmeyen tür")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
