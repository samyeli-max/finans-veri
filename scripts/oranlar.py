#!/usr/bin/env python3
"""karpayihesapla.com'dan katılma hesabı kâr payı oranlarını çeker (TL/USD/EUR × 1/3/6/12 ay) → oranlar.json.
Siteyi gerçek tarayıcıyla açar, formu doldurur, sonucu okur. Her sonucun başlığı (para, vade) doğrulanır;
doğrulanamayan kombinasyon atlanır ve önceki değeri korunur. Hiçbiri okunamazsa dosya değişmez ve betik hata verir."""
import datetime, json, pathlib, re, sys
from playwright.sync_api import sync_playwright

KOK = pathlib.Path(__file__).resolve().parent.parent
DOSYA = KOK / "oranlar.json"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
PARA = {"tl": ("₺ Türk Lirası", "₺"), "usd": ("$ Amerikan Doları", "$"), "eur": ("€ Euro", "€")}
VADE = {"1": "1 Ay", "3": "3 Ay", "6": "6 Ay", "12": "12 Ay"}
SATIR = re.compile(r"\n\d+\n([^\n]+)\nKar Payı Oranı\n%([\d.,]+)")
BASLIK = re.compile(r"Katılım Bankaları Karşılaştırma Sonuçları\n([^\n]+)\n([^\n]+)\n([^\n]+)")

def sayi(s): return float(s.replace(".", "").replace(",", "."))

def sec(pg, mevcut_etiketler, hedef):
    """Özel açılır listede (select değil) değeri seç"""
    for et in mevcut_etiketler:
        b = pg.locator("button", has_text=re.compile(rf"^\s*{re.escape(et)}\s*$"))
        if b.count():
            b.first.click(); pg.wait_for_timeout(400)
            pg.get_by_text(hedef, exact=True).last.click(); pg.wait_for_timeout(400)
            return True
    return False

def oku(pg, para, vade):
    ad, simge = PARA[para]
    if not sec(pg, [p[0] for p in PARA.values()], ad): return None
    if not sec(pg, list(VADE.values()), VADE[vade]): return None
    pg.get_by_role("button", name=re.compile("Kar Payı Hesapla")).first.click()
    pg.wait_for_timeout(1800)
    t = pg.inner_text("body")
    m = BASLIK.search(t)
    if not m: return None
    tutar, vd, _ = m.groups()
    if simge not in tutar or vd.strip() != VADE[vade]:
        print(f"  doğrulanamadı {para}/{vade}: başlık={m.groups()}")
        return None
    rows = [{"ad": a.strip(), "oran": sayi(o)} for a, o in SATIR.findall(t)]
    return rows or None

def main():
    eski = json.loads(DOSYA.read_text(encoding="utf-8")) if DOSYA.exists() else {}
    oranlar = eski.get("oranlar", {}) if eski.get("surum") == 2 else {}
    ok = bad = 0
    with sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_context(user_agent=UA, locale="tr-TR").new_page()
        pg.goto("https://karpayihesapla.com/", wait_until="networkidle", timeout=60000)
        pg.wait_for_timeout(2500)
        for para in PARA:
            for vade in VADE:
                try:
                    rows = oku(pg, para, vade)
                except Exception as e:
                    print(f"  hata {para}/{vade}: {e}"); rows = None
                if rows:
                    oranlar.setdefault(para, {})[vade] = rows; ok += 1
                    print(f"{para}/{vade}: {len(rows)} banka, en yüksek {rows[0]['ad']} %{rows[0]['oran']}")
                else:
                    bad += 1
        br.close()
    print(f"başarılı {ok}, başarısız {bad}")
    if not ok:
        sys.exit(1)
    d = {"surum": 2, "guncellendi": datetime.date.today().isoformat() if not bad else eski.get("guncellendi", datetime.date.today().isoformat()),
         "kaynak": "karpayihesapla.com", "not": "Brüt yıllık kâr payı oranı (%), standart hesap; gösterge niteliğindedir, taahhüt değildir.",
         "oranlar": oranlar}
    DOSYA.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

main()
