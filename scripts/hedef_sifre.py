"""Hedef fiyat listesinin şifreli hali: hedef/tum.enc.json (AES-256-GCM).

Liste depoda açık durmasın diye yalnız şifreli hali yayımlanır; uygulama kendi anahtarıyla açar.
Parola GitHub → Settings → Secrets and variables → Actions → HEDEF_ANAHTAR (en az 20 harf; finans-app'te de aynısı).
AES anahtarı paroladan PBKDF2-SHA256 ile türetilir (finans-app/scripts/hedef-anahtar.mjs ile aynı tuz ve tur sayısı).
Parola yoksa dosya YAZILMAZ (açık hali yanlışlıkla yayımlanmasın). Parola ve anahtar loglara yazılmaz.

Aynı anahtarla şifreli duran diğer dosyalar (DOSYALAR): kaynaklarının koşulları yeniden yayına izin vermeyen
bilanço (İş Yatırım) ve fiyat (Yahoo) türevleri. Her biri kendi etiketiyle şifrelenir (birbirinin yerine geçemez);
finans-app/src/invest/sifreliVeri.ts aynı etiketlerle açar. veri_yaz açık dosyayı depodan siler."""
import base64, hashlib, json, os, unicodedata

DOSYA = 'hedef/tum.enc.json'
YEREL = '.yerel/hedef_tum.json'   # yalnız iş akışı içinde, .gitignore'da


TUZ = b'finans-hedef-v1'
TUR = 200_000


def turet(parola):
    p = unicodedata.normalize('NFC', (parola or '').strip())
    if len(p) < 20:
        raise SystemExit('HEDEF_ANAHTAR en az 20 harf olmalı: hedef dosyası yazılmadı')
    return hashlib.pbkdf2_hmac('sha256', p.encode(), TUZ, TUR, 32)


def anahtar():
    if not os.environ.get('HEDEF_ANAHTAR', '').strip():
        raise SystemExit('HEDEF_ANAHTAR ayarlı değil: hedef dosyası yazılmadı')
    return turet(os.environ['HEDEF_ANAHTAR'])


# yol (uzantısız) -> etiket; finans-app/src/invest/sifreliVeri.ts SIFRELI ile aynı
DOSYALAR = {
    'bilanco/temel': 'bilanco-temel',
    'bilanco/puanlar': 'bilanco-puanlar',
    'piyasa/araclar': 'piyasa-araclar',
    'arindirma/endeks': 'arindirma-endeks',
}


def _aad(guncelleme, etiket='hedef'):
    return f'finans|{etiket}|1|{guncelleme or ""}'.encode()


def sifrele(doc, key=None, etiket='hedef'):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    key = key or anahtar()
    iv = os.urandom(12)
    g = doc.get('guncelleme')
    veri = AESGCM(key).encrypt(iv, json.dumps(doc, ensure_ascii=False, separators=(',', ':')).encode(), _aad(g, etiket))
    return {'guncelleme': g, 'app': 'finans', 'enc': 1, 'alg': 'aes-256-gcm',
            'iv': base64.b64encode(iv).decode(), 'data': base64.b64encode(veri).decode()}


def coz(enc, key=None, etiket='hedef'):
    """Şifreli belgeyi açar; belge yoksa None döner. Anahtar yanlışsa hata verir."""
    if not enc or enc.get('enc') != 1 or enc.get('alg') != 'aes-256-gcm':
        return None
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    key = key or anahtar()
    duz = AESGCM(key).decrypt(base64.b64decode(enc['iv']), base64.b64decode(enc['data']), _aad(enc.get('guncelleme'), etiket))
    return json.loads(duz)


def yaz(doc):
    """Açık hali yalnız iş akışı içinde (.yerel/), şifreli hali depoya."""
    key = anahtar()
    # İki deponun parolası aynı mı diye karşılaştırmak için kısa iz (anahtarı vermez)
    print('hedef anahtarı izi:', hashlib.sha256(b'finans-hedef-iz|' + key).hexdigest()[:8])
    enc = sifrele(doc, key)
    os.makedirs('.yerel', exist_ok=True)
    os.makedirs('hedef', exist_ok=True)
    open(YEREL, 'w', encoding='utf8').write(json.dumps(doc, ensure_ascii=False, separators=(',', ':')))
    open(DOSYA, 'w', encoding='utf8').write(json.dumps(enc, separators=(',', ':')))
    if os.path.exists('hedef/tum.json'):
        os.remove('hedef/tum.json')


def veri_oku(yol):
    """DOSYALAR'daki bir dosyanın son halini açar: şifreliyse çözer, yoksa (geçiş) eski açık dosyayı okur; ikisi de yoksa None."""
    etiket = DOSYALAR[yol]
    if os.path.exists(f'{yol}.enc.json'):
        return coz(json.load(open(f'{yol}.enc.json', encoding='utf8')), etiket=etiket)
    if os.path.exists(f'{yol}.json'):
        return json.load(open(f'{yol}.json', encoding='utf8'))
    return None


def veri_yaz(yol, doc):
    """DOSYALAR'daki bir dosyayı yalnız şifreli yazar (yol.enc.json) ve varsa açık halini siler."""
    enc = sifrele(doc, anahtar(), DOSYALAR[yol])
    os.makedirs(os.path.dirname(yol), exist_ok=True)
    open(f'{yol}.enc.json', 'w', encoding='utf8').write(json.dumps(enc, separators=(',', ':')))
    if os.path.exists(f'{yol}.json'):
        os.remove(f'{yol}.json')
