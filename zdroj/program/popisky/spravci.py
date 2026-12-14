"""Správci sdílené databáze – kdo smí provádět opravy pro všechny.

Všichni kolegové mají stejný přístupový klíč ke GitHubu, GitHub je tedy nerozliší. Proto rozhodují
DIGITÁLNÍ PODPISY (Ed25519):
- každý správce má v Macu vlastní soukromý podpisový klíč (Klíčenka, jinak soubor jen pro vlastníka),
- seznam správců (spravci.json v repozitáři) musí být podepsaný hlavním klíčem (ten, kterým se podepisují
  aktualizace – jeho veřejná část je v programu) nebo správcem, kterému už důvěřuji,
- „hlavní“ správce (založený hlavním klíčem) nemůže odebrat nikdo jiný než hlavní klíč,
- aplikace přijme jen novější seznam (číslo verze) – starý podepsaný seznam nejde podstrčit znovu,
- opravu pro všechny provede aplikace jen tehdy, když ji podepsal správce ze seznamu.
"""
import base64
import json
import os
import time

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from . import nastaveni as N
from .i18n import _

SOUBOR_REPO = "spravci.json"
LOKALNI = N.KOREN / ".aktualizace" / "spravci.json"      # poslední přijatý (důvěryhodný) seznam
MUJ_SOUBOR = N.KOREN / ".spravce_klic"
SLUZBA = "cz.lukaskabon.popisky"
UCET = "spravce-ed25519"


class ChybaSpravcu(Exception):
    pass


# ------------------------------------------------------------------ pomocné
def kanon(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _b64(b):
    return base64.b64encode(b).decode()


def hlavni_verejny():
    """Veřejný hlavní klíč (stejný jako pro aktualizace) – je součástí programu."""
    from .aktualizace import KLIC
    return KLIC.read_text().strip()


def _verejny_z_b64(t):
    return Ed25519PublicKey.from_public_bytes(base64.b64decode(t))


def over_podpis(klic_b64, data_bytes, podpis_b64):
    try:
        _verejny_z_b64(klic_b64).verify(base64.b64decode(podpis_b64), data_bytes)
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


# ------------------------------------------------------------------ můj podpisový klíč
def _klicenka():
    from .synchronizace import _klicenka as k
    return k()


_MUJ_CACHE = {"k": None, "t": 0.0}


def _muj_soukromy():
    """Klíč se z Klíčenky čte jen jednou za čas – Klíčenka bývá pomalá a při souběžném čtení
    z více vláken občas selže (pak by aplikace na chvíli „zapomněla“, že jsem správce).
    Bez Klíčenky (soubor) se čte vždy přímo – je to rychlé a změna se projeví hned."""
    import time as _t
    if _klicenka() is None:
        return _muj_soukromy_nacti()
    if _MUJ_CACHE["k"] is not None and _t.time() - _MUJ_CACHE["t"] < 600:
        return _MUJ_CACHE["k"]
    k = _muj_soukromy_nacti()
    if k is not None:
        _MUJ_CACHE.update(k=k, t=_t.time())
    elif _MUJ_CACHE["k"] is not None:
        return _MUJ_CACHE["k"]            # Klíčenka teď neodpověděla – platí naposledy načtený klíč
    return k


def _muj_soukromy_nacti():
    kr = _klicenka()
    t = None
    if kr:
        try:
            t = kr.get_password(SLUZBA, UCET)
        except Exception:
            t = None
    if not t and MUJ_SOUBOR.exists():
        t = MUJ_SOUBOR.read_text().strip()
    if not t:
        return None
    try:
        return Ed25519PrivateKey.from_private_bytes(base64.b64decode(t))
    except Exception:
        return None


def _uloz_muj(k: Ed25519PrivateKey):
    _MUJ_CACHE.update(k=None, t=0.0)
    raw = k.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    kr = _klicenka()
    if kr:
        try:
            kr.set_password(SLUZBA, UCET, _b64(raw))
            MUJ_SOUBOR.unlink(missing_ok=True)
            return
        except Exception:
            pass
    fd = os.open(MUJ_SOUBOR, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(_b64(raw))
    os.chmod(MUJ_SOUBOR, 0o600)


def muj_klic(vytvorit=False):
    k = _muj_soukromy()
    if k is None and vytvorit:
        k = Ed25519PrivateKey.generate()
        _uloz_muj(k)
    return k


def muj_verejny(vytvorit=False):
    k = muj_klic(vytvorit)
    if k is None:
        return None
    return _b64(k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))


def podepis(data: dict, klic: Ed25519PrivateKey = None):
    """Vrátí kopii data s poli „klic“ (kdo podepsal) a „podpis“."""
    klic = klic or muj_klic()
    if klic is None:
        raise ChybaSpravcu(_("Nemáš podpisový klíč správce."))
    d = {k: v for k, v in data.items() if k not in ("klic", "podpis")}
    d["klic"] = _b64(klic.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))
    d["podpis"] = _b64(klic.sign(kanon(d)))
    return d


def podpis_plati(obj):
    if not isinstance(obj, dict) or not obj.get("klic") or not obj.get("podpis"):
        return False
    d = {k: v for k, v in obj.items() if k != "podpis"}
    return over_podpis(obj["klic"], kanon(d), obj["podpis"])


# ------------------------------------------------------------------ seznam správců
def seznam():
    """Poslední přijatý seznam: {"verze": n, "spravci": [{"jmeno","klic","hlavni"}], ...}"""
    try:
        d = json.loads(LOKALNI.read_text(encoding="utf-8"))
        if isinstance(d.get("spravci"), list):
            return d
    except Exception:
        pass
    return {"verze": 0, "spravci": []}


def duveryhodne_klice():
    """{veřejný klíč: jméno} – kdo smí podepisovat opravy (hlavní klíč vždy)."""
    out = {hlavni_verejny(): _("Hlavní klíč")}
    for s in seznam().get("spravci", []):
        if isinstance(s, dict) and s.get("klic"):
            out[s["klic"]] = s.get("jmeno", "")
    return out


def jsem_spravce():
    m = muj_verejny()
    return bool(m) and m in duveryhodne_klice()


def jsem_hlavni():
    m = muj_verejny()
    return bool(m) and any(s.get("klic") == m and s.get("hlavni") for s in seznam().get("spravci", []))


def prijmi(obj, i_stejnou=False):
    """Ověří seznam správců z repozitáře; když je platný a novější, uloží ho. Vrací True/False.
    i_stejnou: přijmout i stejné číslo verze (střet dvou současných změn – vyhraje ta v repozitáři)."""
    if not podpis_plati(obj) or not isinstance(obj.get("spravci"), list):
        return False
    try:
        verze = int(obj.get("verze", 0))
    except (TypeError, ValueError):
        return False
    ted = seznam()
    if verze < int(ted.get("verze", 0)) or (verze == int(ted.get("verze", 0)) and not i_stejnou):
        return False
    if obj.get("podpis") == ted.get("podpis"):
        return False
    podepsal = obj["klic"]
    if podepsal != hlavni_verejny():
        duvera = {s["klic"] for s in ted.get("spravci", []) if isinstance(s, dict) and s.get("klic")}
        if podepsal not in duvera:
            return False
        # hlavní správce smí změnit jen hlavní klíč
        hlavni_ted = {s["klic"] for s in ted.get("spravci", []) if s.get("hlavni")}
        hlavni_nove = {s.get("klic") for s in obj["spravci"] if isinstance(s, dict) and s.get("hlavni")}
        if hlavni_ted != hlavni_nove:
            return False
    for s in obj["spravci"]:
        if not isinstance(s, dict) or not isinstance(s.get("klic"), str) or not isinstance(s.get("jmeno", ""), str):
            return False
        try:
            _verejny_z_b64(s["klic"])
        except Exception:
            return False
    LOKALNI.parent.mkdir(parents=True, exist_ok=True)
    LOKALNI.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    return True


def _novy_seznam(spravci, klic=None):
    obj = podepis({"verze": int(seznam().get("verze", 0)) + 1, "spravci": spravci,
                   "kdy": time.strftime("%Y-%m-%d %H:%M")}, klic)
    if not prijmi(obj):
        raise ChybaSpravcu(_("Seznam správců se nepodařilo podepsat."))
    return obj


def zalozit_hlavniho(pem_bytes, jmeno):
    """Hlavní správce se jednou ověří soukromým klíčem aktualizací (.pem). Klíč se nikam neukládá."""
    try:
        root = serialization.load_pem_private_key(pem_bytes, password=None)
    except Exception:
        raise ChybaSpravcu(_("Soubor není platný soukromý klíč (.pem)."))
    if not isinstance(root, Ed25519PrivateKey):
        raise ChybaSpravcu(_("Soubor není platný soukromý klíč (.pem)."))
    pub = _b64(root.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))
    if pub != hlavni_verejny():
        raise ChybaSpravcu(_("Tohle není hlavní klíč Popisky."))
    muj = muj_verejny(vytvorit=True)
    jmeno = " ".join(str(jmeno or "").split())[:60] or _("Hlavní správce")
    spravci = [s for s in seznam().get("spravci", []) if s.get("klic") != muj]
    spravci.insert(0, {"jmeno": jmeno, "klic": muj, "hlavni": True})
    return _novy_seznam(spravci, klic=root)


def pridat(jmeno, klic):
    if not jsem_spravce():
        raise ChybaSpravcu(_("Tohle smí jen správce."))
    try:
        _verejny_z_b64(klic)
    except Exception:
        raise ChybaSpravcu(_("Neplatný klíč žádosti."))
    spravci = [s for s in seznam().get("spravci", []) if s.get("klic") != klic]
    spravci.append({"jmeno": " ".join(str(jmeno).split())[:60], "klic": klic, "hlavni": False})
    return _novy_seznam(spravci)


def odebrat(klic):
    if not jsem_spravce():
        raise ChybaSpravcu(_("Tohle smí jen správce."))
    spravci = seznam().get("spravci", [])
    if any(s.get("klic") == klic and s.get("hlavni") for s in spravci):
        raise ChybaSpravcu(_("Hlavního správce odebrat nejde."))
    return _novy_seznam([s for s in spravci if s.get("klic") != klic])


def zadost(jmeno):
    """Žádost o správcovství – obsahuje jen můj VEŘEJNÝ klíč."""
    return {"jmeno": " ".join(str(jmeno or "").split())[:60], "klic": muj_verejny(vytvorit=True),
            "kdy": time.strftime("%Y-%m-%d %H:%M")}
