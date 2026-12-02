"""Haftalık görevin bulduğu kampanyaları parcalar/<alan>.json'a ekler / günceller, sonra birleştirir.

Kullanım:
  python3 scripts/ekle.py yeni.json        # yeni.json: [{alan, kurum, kampanya, tur, fayda, ...}]
  python3 scripts/ekle.py yeni.json --bitti   # bu kayıtları bitmiş say (bitis = dün)
Her çalıştırmada: tüm parçaların tarihi bugüne çekilir, izleme/bekleyen.json boşaltılır, birlestir.py çalışır.
"""
import json, subprocess, sys
from datetime import date, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from birlestir import kid  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ALANLAR = {"bankalar", "fintech", "yatirim", "alisveris", "ekgelir", "sosyal"}
ALANLAR_DOSYA = ROOT / "parcalar"


def main(argv):
    bugun = date.today().isoformat()
    yeni = json.loads(Path(argv[0]).read_text(encoding="utf-8")) if argv and not argv[0].startswith("--") else []
    bitti = "--bitti" in argv
    sayac = {"eklenen": 0, "guncellenen": 0}
    gruplu = {}
    for c in yeni:
        a = c.pop("alan", "sosyal")
        gruplu.setdefault(a if a in ALANLAR else "sosyal", []).append(c)
    for p in sorted(ALANLAR_DOSYA.glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        liste = d.get("kampanyalar", [])
        idx = {kid(c["kurum"], c["kampanya"]): i for i, c in enumerate(liste) if c.get("kurum") and c.get("kampanya")}
        for c in gruplu.pop(p.stem, []):
            if bitti:
                c["bitis"] = (date.today() - timedelta(days=1)).isoformat()
            i = idx.get(kid(c["kurum"], c["kampanya"]))
            if i is None:
                if bitti:
                    continue
                liste.append(c)
                sayac["eklenen"] += 1
            else:
                liste[i] = {**liste[i], **{k: v for k, v in c.items() if v is not None}}
                sayac["guncellenen"] += 1
        d["kampanyalar"], d["tarih"] = liste, bugun
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for a, liste in gruplu.items():  # dosyası olmayan alan
        (ALANLAR_DOSYA / f"{a}.json").write_text(json.dumps({"alan": a, "tarih": bugun, "kampanyalar": liste}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        sayac["eklenen"] += len(liste)
    bp = ROOT / "izleme/bekleyen.json"
    if bp.exists():
        b = json.loads(bp.read_text(encoding="utf-8"))
        b["kaynaklar"], b["islendi"] = {}, bugun
        bp.write_text(json.dumps(b, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(f"Parçalar: +{sayac['eklenen']} yeni, {sayac['guncellenen']} güncellendi")
    return subprocess.call([sys.executable, str(ROOT / "scripts/birlestir.py")])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
