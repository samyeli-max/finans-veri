#!/usr/bin/env python3
"""Geçici keşif: karpayihesapla ana sayfası adres parametreleriyle farklı vade/para için sonuç veriyor mu?"""
import re
from playwright.sync_api import sync_playwright
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
def parse(t):
    return re.findall(r"\n\d+\n([^\n]+)\nKar Payı Oranı\n%([\d.,]+)", t)
with sync_playwright() as p:
    br = p.chromium.launch()
    for q in ["", "?tutar=100000&para=TL&vade=1", "?tutar=100000&para=USD&vade=1", "?tutar=100000&para=TL&vade=6", "?para=EUR&vade=12"]:
        ctx = br.new_context(user_agent=UA, locale="tr-TR")
        pg = ctx.new_page()
        pg.goto("https://karpayihesapla.com/" + q, wait_until="networkidle", timeout=60000)
        pg.wait_for_timeout(3000)
        t = pg.inner_text("body")
        m = re.search(r"Katılım Bankaları Karşılaştırma Sonuçları\n([^\n]+)\n([^\n]+)\n([^\n]+)", t)
        print("URL", q or "(yok)", "|", m.groups() if m else None, "|", parse(t)[:4])
        ctx.close()
    # form üzerinden: 1 Ay + USD
    pg = br.new_context(user_agent=UA, locale="tr-TR").new_page()
    pg.goto("https://karpayihesapla.com/", wait_until="networkidle", timeout=60000)
    print("SELECTLER:", pg.eval_on_selector_all("select", "els => els.map(e => [e.name, e.id, [...e.options].map(o => o.value+':'+o.text)])"))
    print("INPUTLAR:", pg.eval_on_selector_all("input", "els => els.map(e => [e.name, e.id, e.type, e.value])"))
    print("BUTONLAR:", pg.eval_on_selector_all("button", "els => els.map(e => e.innerText.trim()).filter(Boolean).slice(0,30)"))
    br.close()
