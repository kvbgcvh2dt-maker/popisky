"""Nástroj pro VYDAVATELE aktualizací (běžný uživatel ho nepotřebuje).

  Vytvořit klíče (jednou):
    python vydat_aktualizaci.py klic --soukromy ~/Popisky-klic.pem
    -> veřejný klíč vypíše; patří do program/aktualizace_klic.pub

  Vydat aktualizaci (programu a/nebo modelů):
    python vydat_aktualizaci.py vydat --klic ~/Popisky-klic.pem --vystup ./web \\
        [--program ../] [--model ./muj-model] [--doporuceny] [--poznamky "Co je nového"]
    -> do --vystup zapíše manifest.json + zip soubory; celou složku nahraj na web
       (např. https://www.example.cz/popisky/) a v aplikaci nastav adresu .../manifest.json

  Pro GitHub (manifest.json do kořene repozitáře, zipy do složky soubory/):
    python vydat_aktualizaci.py vydat --klic … --vystup … --program ../ --github ucet/popisky
    -> adresy v manifestu míří na https://raw.githubusercontent.com/ucet/popisky/main/soubory/…
       a do manifestu se převezmou modely z už zveřejněného manifestu.

  Model = složka s model.json (id, typ, engine, soubor, verze, …) a souborem modelu.
"""
import argparse, base64, hashlib, json, sys, time, zipfile
from pathlib import Path


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for kus in iter(lambda: f.read(1 << 20), b""):
            h.update(kus)
    return h.hexdigest()


def kanonicky(m):
    return json.dumps({k: v for k, v in m.items() if k != "podpis"}, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def zabal(slozka: Path, cil: Path, vynechat=(".venv", "__pycache__", ".nova_verze"), bez_onnx=False):
    with zipfile.ZipFile(cil, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(slozka.rglob("*")):
            if bez_onnx and f.suffix == ".onnx" and f.parent.name == "modely":
                continue          # vestavěné modely se neposílají (převezmou se z instalace)
            if f.is_file() and not any(v in f.parts for v in vynechat):
                z.write(f, f.relative_to(slozka).as_posix())


def prikaz_klic(a):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization
    p = Path(a.soukromy).expanduser()
    if p.exists():
        sys.exit(f"{p} už existuje – nepřepisuji.")
    k = Ed25519PrivateKey.generate()
    p.write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                  serialization.NoEncryption()))
    p.chmod(0o600)
    pub = k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    print(base64.b64encode(pub).decode())


def podepis(manifest, klic_pem):
    from cryptography.hazmat.primitives import serialization
    k = serialization.load_pem_private_key(Path(klic_pem).expanduser().read_bytes(), password=None)
    manifest["podpis"] = base64.b64encode(k.sign(kanonicky(manifest))).decode()
    return manifest


def zverejneny_manifest(repo):
    """Stáhne aktuálně zveřejněný manifest z GitHubu (kvůli seznamu dřívějších modelů)."""
    import urllib.request
    try:
        with urllib.request.urlopen(f"https://raw.githubusercontent.com/{repo}/main/manifest.json", timeout=20) as r:
            m = json.loads(r.read())
    except Exception:
        return None
    if m.get("format") != "popisky-aktualizace":
        return None
    # zveřejněný manifest musí mít platný podpis – jinak by vydavatel podepsal podvržené modely z GitHubu
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    pub = Path(__file__).resolve().parent.parent / "aktualizace_klic.pub"
    try:
        Ed25519PublicKey.from_public_bytes(base64.b64decode(pub.read_text().strip())).verify(
            base64.b64decode(m.get("podpis", "")),
            json.dumps({k: v for k, v in m.items() if k != "podpis"}, ensure_ascii=False, sort_keys=True,
                       separators=(",", ":")).encode("utf-8"))
    except Exception:
        sys.exit("CHYBA: zveřejněný manifest na GitHubu nemá platný podpis – vydání zastaveno (možný podvrh).")
    return m


def prikaz_vydat(a):
    out = Path(a.vystup); out.mkdir(parents=True, exist_ok=True)
    mp = out / "manifest.json"
    m = json.loads(mp.read_text(encoding="utf-8")) if mp.exists() else None
    repo = getattr(a, "github", None)
    if m is None and repo:
        m = zverejneny_manifest(repo)
    m = m or {"format": "popisky-aktualizace", "verze_formatu": 1, "modely": []}
    m.pop("podpis", None)
    pozn = {"cs": a.poznamky} if a.poznamky else {}
    if getattr(a, "poznamky_soubor", None):          # {"cs": "...", "en": "...", "sk": "...", "hu": "..."}
        pozn = json.loads(Path(a.poznamky_soubor).read_text(encoding="utf-8"))
    if a.program:
        prog = Path(a.program).resolve()
        prog = prog / "program" if (prog / "program" / "app.py").exists() else prog
        verze = (prog / "verze.txt").read_text().strip()
        z = out / f"program-{verze}.zip"; zabal(prog, z, bez_onnx=True)
        if not pozn and (prog / "novinky.json").exists():          # novinky přímo z programu
            vlastni = json.loads((prog / "novinky.json").read_text(encoding="utf-8"))
            pozn = next((h["poznamky"] for h in vlastni if h.get("verze") == verze), {})
            for h in vlastni:
                if h.get("verze") != verze and not any(x.get("verze") == h.get("verze") for x in m.get("historie", [])):
                    m.setdefault("historie", []).append(h)
        m["aplikace"] = {"verze": verze, "url": z.name, "sha256": sha(z), "velikost": z.stat().st_size, "poznamky": pozn}
        # historie novinek – kdo přeskočí několik verzí, uvidí novinky ze všech
        hist = [h for h in m.get("historie", []) if h.get("verze") != verze]
        hist.insert(0, {"verze": verze, "datum": time.strftime("%Y-%m-%d"), "poznamky": pozn})
        m["historie"] = hist[:40]
    for d in a.model or []:
        d = Path(d).resolve(); info = json.loads((d / "model.json").read_text(encoding="utf-8"))
        z = out / f"model-{info['id']}-{info.get('verze', '1')}.zip"; zabal(d, z)
        m["modely"] = [x for x in m.get("modely", []) if x.get("id") != info["id"]]
        m["modely"].append({"id": info["id"], "typ": info["typ"], "verze": str(info.get("verze", "1")), "url": z.name,
                            "sha256": sha(z), "velikost": z.stat().st_size, "doporuceny": bool(a.doporuceny),
                            **{k: info[k] for k in ("nazev", "popis", "presnost", "licence", "zdroj", "engine", "min_opencv") if k in info}})
    if repo:   # soubory leží v repozitáři ve složce soubory/, manifest v kořeni
        zaklad = f"https://raw.githubusercontent.com/{repo}/main/soubory/"
        if a.program and m.get("aplikace"):
            m["aplikace"]["url"] = zaklad + Path(m["aplikace"]["url"]).name
        nove = {json.loads((Path(d) / "model.json").read_text(encoding="utf-8"))["id"] for d in (a.model or [])}
        for x in m.get("modely", []):
            if x["id"] in nove:
                x["url"] = zaklad + Path(x["url"]).name
    for mid in getattr(a, "doporuc", None) or []:       # doporučený model bez nového balíčku
        typ = next((x["typ"] for x in m.get("modely", []) if x.get("id") == mid), None)
        if not typ:
            raise SystemExit(f"Model {mid} v manifestu není.")
        for x in m.get("modely", []):
            if x.get("typ") == typ:
                x["doporuceny"] = x.get("id") == mid
    m["vydano"] = time.strftime("%Y-%m-%d")
    m["sekvence"] = int(time.time())          # klient odmítne starší manifest (ochrana proti vrácení)
    mp.write_text(json.dumps(podepis(m, a.klic), ensure_ascii=False, indent=1), encoding="utf-8")
    print("Hotovo:", mp)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest="cmd", required=True)
    k = sub.add_parser("klic"); k.add_argument("--soukromy", required=True); k.set_defaults(f=prikaz_klic)
    v = sub.add_parser("vydat"); v.add_argument("--klic", required=True); v.add_argument("--vystup", required=True)
    v.add_argument("--program"); v.add_argument("--model", action="append"); v.add_argument("--doporuceny", action="store_true"); v.add_argument("--doporuc", action="append")
    v.add_argument("--poznamky", default=""); v.add_argument("--poznamky-soubor", dest="poznamky_soubor")
    v.add_argument("--github", help="ucet/repozitar")
    v.set_defaults(f=prikaz_vydat)
    a = ap.parse_args(); a.f(a)
