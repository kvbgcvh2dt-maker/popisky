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
# Každý záznam správce nese CERTIFIKÁT: podpis toho, kdo ho přidal („pridal“ = jeho veřejný klíč).
# Řetěz hlavní klíč → hlavní správce → další správci se tak dá ověřit z jediného souboru spravci.json
# (nový kolega nebo kolega, který byl dlouho offline, nepotřebuje znát předchozí verze seznamu).
# Odebraní správci jsou v „byvali“ s časem odebrání: jejich dřívější opravy zůstávají platné,
# nové (podepsané po odebrání) ne.
def _cert_data(e):
    return kanon({"jmeno": str(e.get("jmeno", "")), "klic": e.get("klic"), "hlavni": bool(e.get("hlavni")),
                  "pridal": e.get("pridal"), "pridan": str(e.get("pridan", ""))})


def _s_certifikatem(e, klic: Ed25519PrivateKey):
    e = {k: v for k, v in e.items() if k not in ("pridal", "cert")}
    e["pridal"] = _b64(klic.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))
    e["cert"] = _b64(klic.sign(_cert_data(e)))
    return e


def _cert_plati(e):
    return (isinstance(e, dict) and isinstance(e.get("pridal"), str) and isinstance(e.get("cert"), str)
            and over_podpis(e["pridal"], _cert_data(e), e["cert"]))


def _retez(obj, koreny, vyloucit=()):
    """Klíče správců ze seznamu obj, které jdou certifikáty dovést ke kořenům (hlavní klíč / klíče, kterým už věřím)."""
    koreny = set(koreny)
    over = set()
    zaznamy = [e for e in obj.get("spravci", []) if isinstance(e, dict) and e.get("klic") not in vyloucit]
    zmena = True
    while zmena:
        zmena = False
        for e in zaznamy:
            if e["klic"] in over or not _cert_plati(e):
                continue
            if e["pridal"] in koreny or e["pridal"] in over:
                if e.get("hlavni") and e["pridal"] != hlavni_verejny():
                    continue                       # hlavního správce smí ustanovit jen hlavní klíč
                over.add(e["klic"])
                zmena = True
    return over


def seznam():
    """Poslední přijatý seznam: {"verze": n, "spravci": [{"jmeno","klic","hlavni","pridal","cert"}], "byvali": […]}"""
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


def byvali():
    """{klíč: {"jmeno", "odebran"}} – odebraní správci (jejich dřívější opravy platí dál)."""
    out = {}
    aktivni = duveryhodne_klice()
    for s in seznam().get("byvali", []) or []:
        if isinstance(s, dict) and isinstance(s.get("klic"), str) and s["klic"] not in aktivni:
            out[s["klic"]] = {"jmeno": str(s.get("jmeno", ""))[:60], "odebran": str(s.get("odebran", ""))[:19],
                              "pridan": str(s.get("pridan", ""))[:19]}
    return out


def _o_chvili(kdy, minut):
    try:
        return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.mktime(time.strptime(kdy[:19], "%Y-%m-%dT%H:%M:%S")) + minut * 60))
    except (ValueError, OverflowError, TypeError):
        return ""


def klic_plati(klic, kdy=""):
    """Smí klíč podepsat opravu s časem kdy? Hlavní klíč vždy; správce od chvíle, kdy byl přidán
    (podpis z doby, kdy správcem ještě nebyl, neplatí – rezerva jeden den na rozdíl hodin mezi počítači),
    odebraný správce jen do chvíle odebrání (jeho dřívější opravy zůstávají platné)."""
    if klic == hlavni_verejny():
        return True
    kdy = kdy if isinstance(kdy, str) else ""
    for s in seznam().get("spravci", []):
        if isinstance(s, dict) and s.get("klic") == klic:
            od = _o_chvili(str(s.get("pridan", "")), -1440) if s.get("pridan") else ""
            if not od or (kdy and kdy >= od):
                return True
    # dřívější období (odebraný správce, nebo znovu přidaný – jeho opravy z prvního období platí dál)
    for od, do in obdobi(klic):
        od = _o_chvili(od, -1440) if od else ""
        if kdy and do and kdy <= do and (not od or kdy >= od):
            return True
    return False


OBDOBI = N.KOREN / ".aktualizace" / "spravci_obdobi.json"


def _obdobi_seznamu(obj):
    out = []
    for b in (obj or {}).get("byvali", []) or []:
        if isinstance(b, dict) and isinstance(b.get("klic"), str) and b.get("odebran"):
            out.append((b["klic"], str(b.get("pridan", ""))[:19], str(b["odebran"])[:19]))
    for b in (obj or {}).get("obdobi", []) or []:
        if isinstance(b, dict) and isinstance(b.get("klic"), str) and b.get("do"):
            out.append((b["klic"], str(b.get("od", ""))[:19], str(b["do"])[:19]))
    return out


def _nacti_obdobi():
    try:
        d = json.loads(OBDOBI.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def obdobi(klic):
    """Všechna známá dřívější období správce [(od, do)] – ze seznamu i zapamatovaná z dřívějších seznamů."""
    out = {(od, do) for k, od, do in _obdobi_seznamu(seznam()) if k == klic}
    out |= {tuple(x) for x in _nacti_obdobi().get(klic, []) if isinstance(x, list) and len(x) == 2}
    return sorted(out)


def _zapamatuj_obdobi(*seznamy):
    d = _nacti_obdobi()
    zmena = False
    for obj in seznamy:
        for k, od, do in _obdobi_seznamu(obj):
            v = d.setdefault(k, [])
            if [od, do] not in v:
                v.append([od, do])
                zmena = True
    if zmena:
        N.zapis_atomicky(OBDOBI, json.dumps(d, ensure_ascii=False))


def jmeno_klice(klic):
    return duveryhodne_klice().get(klic) or (byvali().get(klic) or {}).get("jmeno") or "?"


def otisk_klice(klic):
    """Krátký otisk veřejného klíče (pro kontrolu žádosti: správce i žadatel vidí stejné znaky)."""
    import hashlib
    try:
        h = hashlib.sha256(base64.b64decode(klic)).hexdigest()[:12].upper()
    except Exception:
        return ""
    return " ".join(h[i:i + 4] for i in range(0, 12, 4))


def jsem_spravce():
    m = muj_verejny()
    return bool(m) and m in duveryhodne_klice()


def jsem_hlavni():
    m = muj_verejny()
    return bool(m) and any(s.get("klic") == m and s.get("hlavni") for s in seznam().get("spravci", []))


def _struktura_ok(obj):
    if not isinstance(obj.get("spravci"), list) or not isinstance(obj.get("byvali", []), list):
        return False
    for s in list(obj["spravci"]) + list(obj.get("byvali", [])):
        if not isinstance(s, dict) or not isinstance(s.get("klic"), str) or not isinstance(s.get("jmeno", ""), str):
            return False
        try:
            _verejny_z_b64(s["klic"])
        except Exception:
            return False
    return True


def over_seznam(obj, i_stejnou=False):
    """Prošel by seznam správců ověřením (podpis, novější verze, důvěra v podepisujícího)? Nic neukládá."""
    if not isinstance(obj, dict) or not podpis_plati(obj) or not _struktura_ok(obj):
        return False
    try:
        verze = int(obj.get("verze", 0))
    except (TypeError, ValueError):
        return False
    ted = seznam()
    tv = int(ted.get("verze", 0) or 0)
    if verze < tv or (verze == tv and not i_stejnou):
        return False
    if obj.get("podpis") == ted.get("podpis"):
        return False
    root = hlavni_verejny()
    podepsal = obj["klic"]
    if podepsal == root:
        return True
    mistni = {s["klic"] for s in ted.get("spravci", []) if isinstance(s, dict) and s.get("klic")}
    odebrani = {s.get("klic") for s in ted.get("byvali", []) or [] if isinstance(s, dict)} - mistni
    odebrani |= {s.get("klic") for s in obj.get("byvali", []) or [] if isinstance(s, dict)}
    hlavni_ted = {s["klic"] for s in ted.get("spravci", []) if isinstance(s, dict) and s.get("hlavni")}
    hlavni_nove = {s.get("klic") for s in obj["spravci"] if isinstance(s, dict) and s.get("hlavni")}
    if podepsal in mistni:
        # správce, kterému už věřím: hlavního správce měnit nesmí
        return hlavni_ted == hlavni_nove
    # podepsal někdo, koho zatím neznám (jsem nový / dlouho offline): musí jít ověřit řetězem certifikátů
    over = _retez(obj, {root} | (mistni - odebrani), vyloucit=odebrani)
    if podepsal not in over:
        return False
    if tv and not hlavni_ted <= hlavni_nove:
        return False                               # hlavního správce odebrat nejde
    return all(k in over or k in hlavni_ted for k in hlavni_nove)


def prijmi(obj, i_stejnou=False):
    """Ověří seznam správců z repozitáře; když je platný a novější, uloží ho. Vrací True/False.
    i_stejnou: přijmout i stejné číslo verze (střet dvou současných změn – vyhraje ta v repozitáři)."""
    if not over_seznam(obj, i_stejnou):
        return False
    _zapamatuj_obdobi(seznam(), obj)          # období odebraných správců platí dál, i když je nový seznam nezná
    N.zapis_atomicky(LOKALNI, json.dumps(obj, ensure_ascii=False, indent=1))
    return True


def nelze_overit(obj=None):
    """Záznamy správců, které nový kolega neověří (chybí certifikát – seznam ze starší verze programu)."""
    obj = obj or seznam()
    if not obj.get("spravci"):
        return []
    if obj.get("klic") == hlavni_verejny():
        return []
    over = _retez(obj, {hlavni_verejny()})
    return [s.get("jmeno", "?") for s in obj["spravci"] if isinstance(s, dict) and s.get("klic") not in over]


def _novy_seznam(spravci, klic=None, byvali_=None, **navic):
    ted = seznam()
    obj = {"verze": int(ted.get("verze", 0)) + 1, "spravci": spravci,
           "byvali": byvali_ if byvali_ is not None else list(ted.get("byvali", []) or []),
           "kdy": time.strftime("%Y-%m-%d %H:%M")}
    if ted.get("min_verze"):
        obj["min_verze"] = ted["min_verze"]
    if ted.get("obdobi"):
        obj["obdobi"] = list(ted["obdobi"])[-200:]
    obj.update(navic)
    obj = podepis(obj, klic)
    if not prijmi(obj):
        raise ChybaSpravcu(_("Seznam správců se nepodařilo podepsat."))
    return obj


def _nacti_root(pem_bytes):
    try:
        root = serialization.load_pem_private_key(pem_bytes, password=None)
    except Exception:
        raise ChybaSpravcu(_("Soubor není platný soukromý klíč (.pem)."))
    if not isinstance(root, Ed25519PrivateKey):
        raise ChybaSpravcu(_("Soubor není platný soukromý klíč (.pem)."))
    pub = _b64(root.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))
    if pub != hlavni_verejny():
        raise ChybaSpravcu(_("Tohle není hlavní klíč Popisky."))
    return root


def zalozit_hlavniho(pem_bytes, jmeno):
    """Hlavní správce se jednou ověří soukromým klíčem aktualizací (.pem). Klíč se nikam neukládá.
    Hlavní klíč zároveň potvrdí (certifikuje) všechny dosavadní správce."""
    root = _nacti_root(pem_bytes)
    muj = muj_verejny(vytvorit=True)
    jmeno = " ".join(str(jmeno or "").split())[:60] or _("Hlavní správce")
    spravci = [_s_certifikatem(s, root) for s in seznam().get("spravci", []) if s.get("klic") != muj]
    puv = next((s for s in seznam().get("spravci", []) if s.get("klic") == muj), {})
    spravci.insert(0, _s_certifikatem({"jmeno": jmeno, "klic": muj, "hlavni": True,
                                       # dosavadní správce (i bez data přidání) si nechá své – jeho dřívější opravy platí dál
                                       "pridan": puv.get("pridan", "") if puv else time.strftime("%Y-%m-%dT%H:%M:%S")},
                                      root))
    byv = [s for s in seznam().get("byvali", []) or [] if isinstance(s, dict) and s.get("klic") != muj]
    return _novy_seznam(spravci, klic=root, byvali_=byv)


def prepodepsat(pem_bytes, min_verze=None):
    """Nástroj hlavního správce: celý seznam podepíše a všechny správce certifikuje hlavním klíčem
    (po přechodu ze starší verze, kdy seznam certifikáty neměl; nebo po souběžných změnách).
    min_verze: nejnižší verze programu, kterou mají kolegové mít (jen upozornění)."""
    root = _nacti_root(pem_bytes)
    ted = seznam()
    if not ted.get("spravci"):
        raise ChybaSpravcu(_("Seznam správců je prázdný."))
    spravci = [_s_certifikatem(s, root) for s in ted["spravci"] if isinstance(s, dict) and s.get("klic")]
    navic = {}
    if min_verze is not None:
        navic["min_verze"] = str(min_verze).strip()[:20]
    return _novy_seznam(spravci, klic=root, **navic)


def nastav_min_verze(verze):
    """Správce nastaví nejnižší doporučenou verzi programu (kolegům se starší verzí se zobrazí upozornění)."""
    if not jsem_spravce():
        raise ChybaSpravcu(_("Tohle smí jen správce."))
    v = str(verze or "").strip()[:20]
    if v and not all(c.isdigit() or c == "." for c in v):
        raise ChybaSpravcu(_("Neplatná verze."))
    return _novy_seznam(list(seznam().get("spravci", [])), min_verze=v)


def pridat(jmeno, klic):
    if not jsem_spravce():
        raise ChybaSpravcu(_("Tohle smí jen správce."))
    try:
        _verejny_z_b64(klic)
    except Exception:
        raise ChybaSpravcu(_("Neplatný klíč žádosti."))
    spravci = [s for s in seznam().get("spravci", []) if s.get("klic") != klic]
    spravci.append(_s_certifikatem({"jmeno": " ".join(str(jmeno).split())[:60], "klic": klic, "hlavni": False,
                                    "pridan": time.strftime("%Y-%m-%dT%H:%M:%S")}, muj_klic()))
    byv = [s for s in seznam().get("byvali", []) or [] if isinstance(s, dict) and s.get("klic") != klic]
    # znovu přidaný správce: jeho dřívější období zůstane v seznamu (opravy z té doby platí dál i pro nové kolegy)
    driv = [{"klic": klic, "od": od, "do": do} for k, od, do in _obdobi_seznamu(seznam()) if k == klic]
    navic = {"obdobi": (list(seznam().get("obdobi", []) or []) + driv)[-200:]} if driv else {}
    return _novy_seznam(spravci, byvali_=byv, **navic)


def odebrat(klic):
    if not jsem_spravce():
        raise ChybaSpravcu(_("Tohle smí jen správce."))
    spravci = seznam().get("spravci", [])
    if any(s.get("klic") == klic and s.get("hlavni") for s in spravci):
        raise ChybaSpravcu(_("Hlavního správce odebrat nejde."))
    puv = next((s for s in spravci if s.get("klic") == klic), None)
    byv = [s for s in seznam().get("byvali", []) or [] if isinstance(s, dict) and s.get("klic") != klic]
    if puv:
        byv.append({"jmeno": puv.get("jmeno", ""), "klic": klic, "pridan": str(puv.get("pridan", "")),
                    "odebran": time.strftime("%Y-%m-%dT%H:%M:%S")})
    return _novy_seznam([s for s in spravci if s.get("klic") != klic], byvali_=byv[-200:])


def zadost(jmeno):
    """Žádost o správcovství – obsahuje jen můj VEŘEJNÝ klíč."""
    return {"jmeno": " ".join(str(jmeno or "").split())[:60], "klic": muj_verejny(vytvorit=True),
            "kdy": time.strftime("%Y-%m-%d %H:%M")}
