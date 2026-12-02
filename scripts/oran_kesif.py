#!/usr/bin/env python3
"""Kâr payı sitelerinin yapısını yoklar (geçici keşif betiği): düz istek, Playwright ve ağ çağrıları."""
import json, re, sys
URLS = [
  "https://www.hangikredi.com/yatirim-araclari/kar-payi-hesaplama/listeleme?amount=100000&currencyType=1&maturity=32&isClicked=",
  "https://karpayihesapla.com/",
]
import urllib.request
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
for u in URLS:
    print("=" * 80, "\nDÜZ İSTEK", u)
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=30)
        b = r.read().decode("utf-8", "ignore")
        print(r.status, len(b), "Hadi" in b, "Kuveyt" in b, "__NEXT_DATA__" in b)
    except Exception as e:
        print("HATA", e)
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    br = p.chromium.launch()
    for u in URLS:
        print("=" * 80, "\nTARAYICI", u)
        ctx = br.new_context(user_agent=UA, locale="tr-TR")
        pg = ctx.new_page()
        calls = []
        pg.on("response", lambda r: calls.append((r.status, r.request.resource_type, r.url[:150])) if r.request.resource_type in ("xhr", "fetch") else None)
        try:
            pg.goto(u, wait_until="networkidle", timeout=60000)
            pg.wait_for_timeout(4000)
            t = pg.inner_text("body")
            print("metin uzunluğu", len(t))
            print(t[:2500])
        except Exception as e:
            print("HATA", e)
        print("--- xhr/fetch çağrıları")
        for c in calls[:25]:
            print(c)
        ctx.close()
    br.close()
