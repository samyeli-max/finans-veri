"""Web sayfasının anahtar zarfı: web/anahtar.json (finans-veri deposuna konur: scripts/web_anahtar.py).

Verileri açan anahtar (HEDEF_ANAHTAR'dan türetilir), WEB_PAROLA'dan türetilen ayrı bir anahtarla AES-256-GCM kilitlenir.
Böylece web sayfası kendi parolasıyla açılır; HEDEF_ANAHTAR değişmez, telefondaki uygulama etkilenmez.
İki parola da yalnız GitHub Secrets'ta durur; loglara ve depoya yazılmaz.
Dosya herkese açık olduğu için WEB_PAROLA uzun ve rastgele olmalı (en az 20 karakter).
Parola değişirse eski zarf git geçmişinde kalır: eski parola sızdıysa HEDEF_ANAHTAR da değişmelidir."""
import base64, hashlib, json, os, sys, unicodedata

DOSYA = 'web/anahtar.json'
TUR = 600_000


def zarfla(veri_anahtari, parola, tur=TUR):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    p = unicodedata.normalize('NFC', (parola or '').strip())
    if len(p) < 20:
        raise SystemExit('WEB_PAROLA ayarlı değil ya da 20 karakterden kısa: anahtar dosyası yazılmadı')
    if len(set(p)) < 10:
        raise SystemExit('WEB_PAROLA çok tekdüze: şifre yöneticisinin ürettiği rastgele bir parola kullan')
    salt = base64.b64encode(os.urandom(16)).decode()
    iv = os.urandom(12)
    kilit = hashlib.pbkdf2_hmac('sha256', p.encode(), base64.b64decode(salt), tur, 32)
    data = AESGCM(kilit).encrypt(iv, veri_anahtari, f'finans|web-anahtar|1|{tur}|{salt}'.encode())
    return {'app': 'finans', 'enc': 1, 'tur': 'web-anahtar', 'kdf': 'pbkdf2-sha256', 'iter': tur,
            'salt': salt, 'iv': base64.b64encode(iv).decode(), 'data': base64.b64encode(data).decode()}


def main():
    from hedef_sifre import anahtar, coz
    key = anahtar()
    # HEDEF_ANAHTAR gerçekten bugünkü dosyaları açıyor mu? Açmıyorsa zarf yazılmaz.
    if coz(json.load(open('hedef/tum.enc.json', encoding='utf8')), key) is None:
        sys.exit('hedef dosyası şifreli değil: anahtar denetlenemedi')
    zarf = zarfla(key, os.environ.get('WEB_PAROLA'))
    os.makedirs('web', exist_ok=True)
    with open(DOSYA, 'w', encoding='utf8') as f:
        json.dump(zarf, f, separators=(',', ':'))
    print('web/anahtar.json yazıldı')


if __name__ == '__main__':
    main()
