import json, urllib.request, time
from datetime import datetime, timezone, timedelta
UA = {'User-Agent': 'Mozilla/5.0'}
TR = timezone(timedelta(hours=3))
m = json.load(open('arindirma/uyeler.json'))
for code in m['arindirmasiz']:
    t = json.loads(urllib.request.urlopen(urllib.request.Request(f'https://query1.finance.yahoo.com/v8/finance/chart/{code}.IS?range=1y&interval=1d', headers=UA), timeout=30).read())
    r = t['chart']['result'][0]; ts = r['timestamp']; c = r['indicators']['quote'][0]['close']; adj = (r['indicators'].get('adjclose') or [{}])[0].get('adjclose')
    pairs = [(datetime.fromtimestamp(a, TR).strftime('%Y-%m-%d'), x) for a, x in zip(ts, c) if x]
    big = [(pairs[i][0], round(pairs[i][1] / pairs[i-1][1] - 1, 3)) for i in range(1, len(pairs)) if abs(pairs[i][1] / pairs[i-1][1] - 1) > 0.15]
    print(code, 'ilk', pairs[0], 'son', pairs[-1], '1y%', round((pairs[-1][1]/pairs[0][1]-1)*100), 'adj var' if adj else 'adj yok', 'büyük', big[:6], 'gün', len(pairs))
    time.sleep(0.3)
