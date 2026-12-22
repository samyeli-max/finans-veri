"""Bir iş akışı başarısız olunca Telegram'a kısa uyarı gönderir (G7).

İş akışlarının son adımı:  if: failure()  ->  python3 scripts/hata_bildir.py
GitHub'ın kendi ortam değişkenlerini (GITHUB_WORKFLOW, GITHUB_SERVER_URL, GITHUB_REPOSITORY, GITHUB_RUN_ID) kullanır.
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from degisim import gonder, esc

ad = os.environ.get('GITHUB_WORKFLOW', 'Bir iş')
url = '{}/{}/actions/runs/{}'.format(os.environ.get('GITHUB_SERVER_URL', 'https://github.com'),
                                       os.environ.get('GITHUB_REPOSITORY', ''), os.environ.get('GITHUB_RUN_ID', ''))
adim = os.environ.get('HATA_ADIM')
if adim:
    gonder(f'⚠️ <b>Uyarı sistemi hata verdi</b>\n{esc(ad)} · {esc(adim)}\nBu çalışmadaki uyarılar gelmemiş olabilir.\n<a href="{esc(url)}">Ayrıntıya bak</a>')
else:
    gonder(f'⚠️ <b>Veri işi başarısız oldu</b>\n{esc(ad)}\nUygulamadaki ilgili veri eski kalabilir.\n<a href="{esc(url)}">Ayrıntıya bak</a>')
