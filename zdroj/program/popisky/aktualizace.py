"""Automatické aktualizace aplikace a modelů.

Manifest (JSON, např. https://…/popisky/manifest.json nebo soubor na sdíleném disku):
{
  "format": "popisky-aktualizace", "verze_formatu": 1, "vydano": "2027-01-15",
  "aplikace": {"verze": "1.1.0", "url": "program-1.1.0.zip", "sha256": "…", "poznamky": {"cs": "…"}},
  "modely": [{"id": "…", "typ": "tvare", "verze": "1", "url": "….zip", "sha256": "…",
              "doporuceny": true, "poznamky": {"cs": "…"}}],
  "podpis": "<Ed25519 podpis base64>"
}
Bezpečnost: manifest musí být podepsaný soukromým klíčem vydavatele (veřejný klíč je
v program/aktualizace_klic.pub) a každý stažený soubor musí mít shodný SHA-256.
Nová verze programu se rozbalí do Popisky/program_nova a vymění se při příštím startu
(spouštěč při chybě sám vrátí předchozí verzi). Data uživatele (databaze, akce,
nastaveni.txt) leží mimo složku programu a aktualizace se jich nedotkne.
"""
import base64

import cv2
import hashlib
import json
import shutil
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

from . import modely as M
from . import nastaveni as N
from .i18n import _

FORMAT = "popisky-aktualizace"
STAV = N.KOREN / ".aktualizace" / "stav.json"
NOVA = N.KOREN / "program_nova"
KLIC = N.PROGRAM / "aktualizace_klic.pub"
MAX_STAHOVANI = 2 * 1024 ** 3
INTERVAL = 3 * 3600          # nová verze se najde nejpozději za pár hodin (manifest má jen pár kB)


class ChybaAktualizace(Exception):
    pass


def verze_programu():
    p = N.PROGRAM / "verze.txt"
    return p.read_text(encoding="utf-8").strip() if p.exists() else "0.0.0"


def _v(s):
    out = []
    for c in str(s).split("."):
        num = "".join(ch for ch in c if ch.isdigit())
        out.append(int(num) if num else 0)
    return tuple(out + [0] * (3 - len(out)))


def novejsi(a, b):
    return _v(a) > _v(b)


# ------------------------------------------------------------------ podpis
def kanonicky(manifest):
    m = {k: v for k, v in manifest.items() if k != "podpis"}
    return json.dumps(m, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def over_podpis(manifest):
    if not KLIC.exists():
        raise ChybaAktualizace(_("Chybí klíč pro ověření aktualizací."))
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        from cryptography.exceptions import InvalidSignature
    except ImportError:
        raise ChybaAktualizace(_("Chybí knihovna pro ověření podpisu – spusť znovu Instalaci."))
    try:
        klic = Ed25519PublicKey.from_public_bytes(base64.b64decode(KLIC.read_text().strip()))
        klic.verify(base64.b64decode(manifest.get("podpis", "")), kanonicky(manifest))
    except (InvalidSignature, ValueError, TypeError):
        raise ChybaAktualizace(_("Podpis aktualizace nesouhlasí – aktualizace odmítnuta."))


# ------------------------------------------------------------------ stahování
def _otevri(url, timeout=30):
    u = urllib.parse.urlparse(url)
    if u.scheme == "http":
        raise ChybaAktualizace(_("Aktualizace se stahují jen přes zabezpečené https://."))
    if u.scheme in ("", "file"):
        p = Path(urllib.request.url2pathname(u.path)) if u.scheme == "file" else Path(url)
        return open(p, "rb")
    if u.scheme != "https":
        raise ChybaAktualizace(_("Neplatná adresa aktualizací."))
    from .sit import otevri
    req = urllib.request.Request(url, headers={"User-Agent": f"Popisky/{verze_programu()}"})
    return otevri(req, timeout=timeout)


def _absolutni(url, zaklad):
    if "://" in url or url.startswith("/"):
        return url
    if "://" in zaklad:
        return urllib.parse.urljoin(zaklad, url)
    return str(Path(zaklad).parent / url)


def stahni(url, sha256, cil: Path, prubeh=None):
    h = hashlib.sha256()
    n = 0
    cil.parent.mkdir(parents=True, exist_ok=True)
    try:
        with _otevri(url, timeout=60) as r, open(cil, "wb") as f:
            while True:
                kus = r.read(1 << 20)
                if not kus:
                    break
                n += len(kus)
                if n > MAX_STAHOVANI:
                    raise ChybaAktualizace(_("Soubor aktualizace je příliš velký."))
                h.update(kus)
                f.write(kus)
                if prubeh:
                    prubeh(n)
    except ChybaAktualizace:
        raise
    except Exception as e:
        raise ChybaAktualizace(_("Stažení se nepovedlo: {e}", e=e))
    if h.hexdigest().lower() != str(sha256).lower():
        cil.unlink(missing_ok=True)
        raise ChybaAktualizace(_("Stažený soubor je poškozený (nesouhlasí kontrolní součet)."))
    return cil


def _bezpecne_rozbal(zip_cesta, cil: Path):
    with zipfile.ZipFile(zip_cesta) as z:
        for n in z.namelist():
            p = PurePosixPath(n)
            if p.is_absolute() or ".." in p.parts or "\\" in n:
                raise ChybaAktualizace(_("Balíček obsahuje nebezpečné cesty – import zrušen."))
        if sum(i.file_size for i in z.infolist()) > 2 * 1024 ** 3:
            raise ChybaAktualizace(_("Soubor aktualizace je příliš velký."))
        z.extractall(cil)


# ------------------------------------------------------------------ stav
def nacti_stav():
    return N.cti_json(STAV)            # audit 8 S: i „[1]“ / null – jinak by spadlo každé okno (/api/stav)


def uloz_stav(s):
    STAV.parent.mkdir(parents=True, exist_ok=True)
    N.zapis_atomicky(STAV, json.dumps(s, ensure_ascii=False, indent=1))


def adresa():
    return str(N.nacti_nastaveni().get("AKTUALIZACE_URL", "") or "").strip()


# ------------------------------------------------------------------ kontrola
def nacti_manifest(url=None):
    url = url or adresa()
    if not url:
        raise ChybaAktualizace(_("Adresa aktualizací není nastavená."))
    try:
        with _otevri(url) as r:
            data = r.read(5_000_000)
        m = json.loads(data)
    except ChybaAktualizace:
        raise
    except Exception as e:
        raise ChybaAktualizace(_("Nepodařilo se zjistit aktualizace: {e}", e=e))
    if not isinstance(m, dict) or m.get("format") != FORMAT:
        raise ChybaAktualizace(_("Neplatný soubor s aktualizacemi."))
    over_podpis(m)
    # ochrana proti podstrčení staršího (i platně podepsaného) manifestu – zablokování oprav, vrácení vadného modelu
    sek = m.get("sekvence")
    st = nacti_stav()
    if st.get("max_sekvence") and (not isinstance(sek, int) or sek < int(st["max_sekvence"])):
        # i starší manifest z doby před sekvencemi (bez pole) je „starší“ – jinak by šel ochranou protáhnout
        raise ChybaAktualizace(_("Server nabízí starší seznam aktualizací než minule – odmítnuto."))
    if isinstance(sek, int):
        m["_sekvence"] = sek
    m["_url"] = url
    return m


def novinky_od(m, verze):
    """Novinky všech verzí novějších než `verze` (i přeskočených), od nejnovější."""
    hist = [h for h in (m.get("historie") or []) if isinstance(h, dict) and isinstance(h.get("poznamky"), dict)]
    app = m.get("aplikace") or {}
    if app.get("verze") and not any(h.get("verze") == app["verze"] for h in hist) and isinstance(app.get("poznamky"), dict):
        hist.insert(0, {"verze": app["verze"], "poznamky": app["poznamky"]})
    out = [{"verze": str(h["verze"]), "datum": str(h.get("datum", "")),
            "poznamky": {k: str(v)[:4000] for k, v in h["poznamky"].items() if k in ("cs", "en", "sk", "hu")}}
           for h in hist if h.get("verze") and novejsi(h["verze"], verze)]
    return sorted(out, key=lambda h: _v(h["verze"]), reverse=True)[:20]


def co_je_nove(m):
    """Vrátí {'aplikace': položka|None, 'modely': [položky]} – jen to, co tu ještě není."""
    out = {"aplikace": None, "modely": []}
    app = m.get("aplikace")
    if isinstance(app, dict) and novejsi(app.get("verze", "0"), verze_programu()):
        pripravena = (NOVA / "verze.txt").read_text().strip() if (NOVA / "verze.txt").exists() else None
        out["aplikace"] = dict(app, pripravena=pripravena == app.get("verze"))
        out["aplikace"]["novinky"] = novinky_od(m, verze_programu())
    nainstalovane = M.seznam()
    for pol in m.get("modely", []) or []:
        if not isinstance(pol, dict) or pol.get("typ") not in M.TYPY or not pol.get("id"):
            continue
        ted = nainstalovane.get(pol["id"])
        if ted is None or novejsi(pol.get("verze", "0"), ted.get("verze", "0")):
            out["modely"].append(pol)
    return out


_POLE_NABIDKY = ("id", "typ", "verze", "nazev", "popis", "presnost", "licence", "zdroj", "velikost", "engine",
                 "min_opencv", "doporuceny", "url", "sha256")


def nabidka(m):
    """Všechny modely v manifestu (i ty, které tu nejsou) – v Nastavení se nabídnou ke stažení."""
    out = []
    for pol in m.get("modely", []) or []:
        if isinstance(pol, dict) and pol.get("typ") in M.TYPY and pol.get("id"):
            out.append({k: pol[k] for k in _POLE_NABIDKY if k in pol})
    return out


def stahni_model(mid, hlaseni=None):
    """Stáhne (podepsaný) model z manifestu a rovnou ho začne používat."""
    m = nacti_manifest()
    pol = next((x for x in m.get("modely", []) or [] if isinstance(x, dict) and x.get("id") == mid), None)
    if not pol:
        raise ChybaAktualizace(_("Model {m} v nabídce není.", m=mid))
    if hlaseni:
        hlaseni(_("Stahuji model {m}…", m=pol.get("nazev") or mid))
    byl = M.seznam().get(mid)
    # nový model se rovnou použije; novější verze už staženého jen nahradí starou (aktivní zůstane aktivní)
    instaluj_model(pol, adresa(), aktivovat=byl is None or M.aktivni_id(pol["typ"]) == mid, hlaseni=hlaseni)
    zkontroluj(vynutit=True)
    return mid


def zkontroluj(vynutit=False):
    s = nacti_stav()
    if not vynutit and N.uplynulo(s.get("posledni_kontrola", 0)) < INTERVAL:
        return s
    try:
        m = nacti_manifest()
        nove = co_je_nove(m)
        s.update(posledni_kontrola=time.time(), chyba=None, nove=nove, vydano=m.get("vydano"), nabidka=nabidka(m))
        if m.get("_sekvence"):
            s["max_sekvence"] = max(int(s.get("max_sekvence") or 0), int(m["_sekvence"]))
    except ChybaAktualizace as e:
        s.update(posledni_kontrola=time.time(), chyba=str(e))
    uloz_stav(s)
    return s


# ------------------------------------------------------------------ instalace
def aktivovat_doporuceny(pol):
    """Doporučený model se sám použije jen u toho, kdo si model nikdy sám nevybral
    (kdo v Nastavení klikl „Použít“ u jiného modelu, tomu se nic nepřepne)."""
    return bool(pol.get("doporuceny")) and not str(N.nacti_nastaveni().get(M.KLIC_NASTAVENI[pol["typ"]], "") or "")


def instaluj_model(pol, zaklad_url, aktivovat=None, hlaseni=None):
    with tempfile.TemporaryDirectory() as tmp:
        z = stahni(_absolutni(pol["url"], zaklad_url), pol["sha256"], Path(tmp) / "model.zip")
        roz = Path(tmp) / "obsah"
        _bezpecne_rozbal(z, roz)
        mj = roz / "model.json"
        if not mj.exists():
            kandidati = list(roz.glob("*/model.json"))
            if len(kandidati) != 1:
                raise ChybaAktualizace(_("Balíček modelu je neplatný."))
            mj = kandidati[0]
        info = json.loads(mj.read_text(encoding="utf-8"))
        if info.get("id") != pol["id"] or info.get("typ") != pol["typ"]:
            raise ChybaAktualizace(_("Balíček modelu je neplatný."))
        if not M.podporovany(dict(info, slozka=str(mj.parent))):
            if info.get("test_otisk") and M.podporovany({k: v for k, v in info.items() if k != "test_otisk"}):
                raise ChybaAktualizace(_("Model {m} na tomto počítači nepočítá správně (OpenCV {v}) – zůstává původní model.",
                                         m=info.get("nazev") or pol["id"], v=cv2.__version__))
            raise ChybaAktualizace(_("Model {m} potřebuje novější verzi programu nebo OpenCV.", m=info.get("nazev") or pol["id"]))
        if info.get("soubor") and not (mj.parent / info["soubor"]).exists():
            raise ChybaAktualizace(_("Balíček modelu je neplatný."))
        cil = M.STAZENE / pol["id"]
        docasny = M.STAZENE / (pol["id"] + ".novy")
        shutil.rmtree(docasny, ignore_errors=True)
        M.STAZENE.mkdir(parents=True, exist_ok=True)
        shutil.copytree(mj.parent, docasny)
        if cil.exists():
            shutil.rmtree(cil)
        docasny.rename(cil)
    if aktivovat is None:
        aktivovat = aktivovat_doporuceny(pol)
    if aktivovat:
        N.nastav_hodnotu(M.KLIC_NASTAVENI[pol["typ"]], pol["id"])
        if pol["typ"] == "tvare":
            from .zpracovani import preindexuj
            preindexuj(hlaseni=hlaseni)        # naučené tváře se přepočítají z výřezů
    return pol["id"]


def priprav_aplikaci(pol, zaklad_url):
    """Stáhne a rozbalí novou verzi do program_nova. Vymění se při příštím startu."""
    with tempfile.TemporaryDirectory() as tmp:
        z = stahni(_absolutni(pol["url"], zaklad_url), pol["sha256"], Path(tmp) / "program.zip")
        roz = Path(tmp) / "obsah"
        _bezpecne_rozbal(z, roz)
        koren = roz / "program" if (roz / "program" / "app.py").exists() else roz
        if not (koren / "app.py").exists() or not (koren / "popisky" / "__init__.py").exists():
            raise ChybaAktualizace(_("Balíček programu je neplatný."))
        if (koren / "verze.txt").read_text().strip() != pol.get("verze"):
            raise ChybaAktualizace(_("Balíček programu je neplatný."))
        # velké soubory vestavěných modelů se v balíčku neposílají – převezmou se z nainstalovaného programu
        reg = json.loads((koren / "modely" / "modely.json").read_text(encoding="utf-8")) \
            if (koren / "modely" / "modely.json").exists() else {"modely": []}
        for m in reg.get("modely", []):
            f = m.get("soubor")
            if f and not (koren / "modely" / f).exists():
                zdroj = N.PROGRAM / "modely" / f
                if not zdroj.exists():
                    raise ChybaAktualizace(_("Balíček programu je neplatný."))
                shutil.copy2(zdroj, koren / "modely" / f)
        # audit 8 S: nejdřív do dočasné složky a teprve hotová kopie se přejmenuje – spouštěč pozná připravenou
        # verzi podle app.py a verze.txt, takže kopie přerušená plným diskem / zavřením by se jinak nasadila
        # bez části souborů (a návrat by ji nevrátil, když program naběhne)
        docasna = NOVA.with_name(NOVA.name + ".tmp")
        shutil.rmtree(docasna, ignore_errors=True)
        try:
            shutil.copytree(koren, docasna)
            shutil.rmtree(NOVA, ignore_errors=True)
            docasna.rename(NOVA)
        except OSError as e:
            shutil.rmtree(docasna, ignore_errors=True)
            raise ChybaAktualizace(_("Stažení se nepovedlo: {e}", e=e))
    return pol["verze"]


def nainstaluj_vse(hlaseni=None, jen_kontrola=False):
    """Zkontroluje a (podle nastavení) nainstaluje vše nové. Vrací souhrn."""
    s = zkontroluj(vynutit=True)
    if s.get("chyba") or jen_kontrola:
        return s
    m_url = adresa()
    souhrn = {"modely": [], "aplikace": None, "chyby": []}
    nainstalovane = M.seznam()
    for pol in (s.get("nove") or {}).get("modely", []):
        # samo se stáhne jen doporučený model nebo novější verze modelu, který už tu je;
        # ostatní se jen nabídnou v Nastavení (nikdo nemusí stahovat desítky MB, které nechce)
        if not (pol.get("doporuceny") or pol.get("id") in nainstalovane):
            continue
        if pol.get("id") not in nainstalovane and not M.podporovany({k: v for k, v in pol.items() if k != "test_otisk"}):
            continue                     # starší OpenCV: doporučený model tu nepoběží – zůstává dosavadní
        try:
            souhrn["modely"].append(instaluj_model(pol, m_url, hlaseni=hlaseni))
        except (ChybaAktualizace, OSError, ValueError, zipfile.BadZipFile) as e:   # audit 8 S: plný disk aj.
            souhrn["chyby"].append(str(e))
    app = (s.get("nove") or {}).get("aplikace")
    if app and not app.get("pripravena"):
        try:
            souhrn["aplikace"] = priprav_aplikaci(app, m_url)
        except (ChybaAktualizace, OSError, ValueError, zipfile.BadZipFile) as e:
            souhrn["chyby"].append(str(e))
    s = zkontroluj(vynutit=True)
    s["posledni_instalace"] = souhrn
    uloz_stav(s)
    return s


def automaticky(hlaseni=None):
    """Volá se po startu na pozadí: nejvýš jednou za ~den, a jen když je zapnuto."""
    n = N.nacti_nastaveni()
    if not adresa():
        return None
    s = nacti_stav()
    if N.uplynulo(s.get("posledni_kontrola", 0)) < INTERVAL:
        return s
    auto = str(n.get("AKTUALIZACE_AUTO", "ano")).lower() in ("ano", "a", "yes", "1", "true")
    return nainstaluj_vse(hlaseni=hlaseni, jen_kontrola=not auto)
