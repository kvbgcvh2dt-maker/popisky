"""Přejmenování a smazání popisku (2.9.2).

- Smazaný popisek se jen odloží do akce/.smazane, takže jde vrátit a Kontrola podle něj dál dopíše fotky,
  které na ni ještě čekají (tvar jmen, jazyk, skupiny). Fotek ani hotových popisků ve fotkách se nic nedotkne.
- Přejmenování převede i vše, co na popisek odkazuje: záznamy Kontroly, hvězdičku, rozepsaný popisek
  a naučené barvy dresů. Složka hotovo/<starý název> zůstane, kde je.
"""
import json
import os
import unicodedata

from . import nastaveni as N
from .i18n import _


class ChybaPopisku(ValueError):
    pass


def cisty_nazev(nazev):
    return "".join(c for c in str(nazev or "").strip() if c not in '/\\:*?"<>|' and c.isprintable()).strip()


def _klic(nazev):
    return unicodedata.normalize("NFC", nazev).casefold()


def _soubor(nazev, slozka=None):
    nazev = str(nazev or "")
    if not nazev or nazev != cisty_nazev(nazev) or nazev.startswith("."):
        raise ChybaPopisku(_("Neplatný název akce."))
    return (slozka or N.AKCE) / f"{nazev}.txt"


def _existujici(nazev):
    p = _soubor(nazev)
    if not p.is_file():
        raise ChybaPopisku(_("Popisek „{n}“ už neexistuje.", n=nazev))
    return p


def smazane():
    """Názvy smazaných popisků, naposledy smazaný první."""
    if not N.AKCE_SMAZANE.is_dir():
        return []
    return [p.stem for p in sorted(N.AKCE_SMAZANE.glob("*.txt"), key=lambda p: -p.stat().st_mtime)]


def smaz(nazev):
    p = _existujici(nazev)
    N.AKCE_SMAZANE.mkdir(parents=True, exist_ok=True)
    cil = N.AKCE_SMAZANE / p.name
    os.replace(p, cil)
    os.utime(cil)                                  # pořadí v seznamu smazaných
    _koncept(nazev, None)


def obnov(nazev):
    p = _soubor(nazev, N.AKCE_SMAZANE)
    if not p.is_file():
        raise ChybaPopisku(_("Popisek „{n}“ už neexistuje.", n=nazev))
    if any(_klic(x.stem) == _klic(nazev) for x in N.seznam_akci()):
        raise ChybaPopisku(_("Popisek „{n}“ už existuje. Zvol jiný název.", n=nazev))
    os.replace(p, N.AKCE / p.name)


def obnov_vic(nazvy):
    """Vrátí víc smazaných najednou; co vrátit nejde (název je mezitím obsazený), zůstane mezi smazanými."""
    hotovo = []
    for n in nazvy:
        try:
            obnov(n)
            hotovo.append(n)
        except ChybaPopisku:
            continue
    return hotovo


def prejmenuj(stary, novy):
    """Vrací nový název. Existující popisek se nikdy nepřepíše."""
    p, novy = _existujici(stary), cisty_nazev(novy)
    if not novy:
        raise ChybaPopisku(_("Zadej název akce."))
    cil = _soubor(novy)
    if novy == stary:
        return novy
    if any(x.stem != p.stem and _klic(x.stem) == _klic(novy) for x in N.seznam_akci()):
        raise ChybaPopisku(_("Popisek „{n}“ už existuje. Zvol jiný název.", n=novy))
    a = N.nacti_akci(p)
    a.nazev = novy
    tmp = p.with_name(f".{p.stem}.presun")        # i jen změna velkých písmen (disk Macu je nerozlišuje)
    os.replace(p, tmp)
    try:
        os.replace(tmp, cil)
    except OSError:
        os.replace(tmp, p)                         # třeba příliš dlouhý název – popisek zůstane, jak byl
        raise ChybaPopisku(_("Neplatný název akce."))
    N.uloz_akci(a, cil)
    _zaznamy(stary, novy)
    _hvezdicka(stary, novy)
    _koncept(stary, novy)
    _barvy(stary, novy)
    _nedavne(stary, novy)
    return novy


def _zaznamy(stary, novy):
    """Fotky v Kontrole patří dál k témuž popisku."""
    if not N.ZAZNAMY.exists():
        return
    hledat = (json.dumps(stary), json.dumps(stary, ensure_ascii=False))
    for p in N.ZAZNAMY.glob("*.json"):
        try:
            t = p.read_text(encoding="utf-8")
            if not any(h in t for h in hledat):
                continue
            z = json.loads(t)
            if z.get("akce") != stary and stary not in (z.get("akce_vse") or []):
                continue
            if z.get("akce") == stary:
                if not z.get("cesta"):             # starý záznam hledal fotku podle názvu popisku
                    z["cesta"] = str(N.HOTOVO / stary / z.get("soubor", ""))
                z["akce"] = novy
            if z.get("akce_vse"):
                z["akce_vse"] = list(dict.fromkeys(novy if x == stary else x for x in z["akce_vse"]))
            cas = p.stat().st_mtime_ns
            N.zapis_atomicky(p, json.dumps(z, separators=(",", ":")))
            os.utime(p, ns=(cas, cas + 1000))      # pořadí záznamů zůstane, mezipaměť seznamu změnu pozná
        except (OSError, ValueError):
            continue


def _hvezdicka(stary, novy):
    try:
        v = json.loads(str(N.nacti_nastaveni().get("OBLIBENE_POPISKY") or "[]"))
    except ValueError:
        return
    if isinstance(v, list) and stary in v:
        N.nastav_hodnotu("OBLIBENE_POPISKY", json.dumps(list(dict.fromkeys(novy if x == stary else x for x in v)),
                                                        ensure_ascii=False))


def _koncept(stary, novy):
    from .sablony import _koncept_soubor
    p = _koncept_soubor()
    try:
        k = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(k, dict) or k.get("zaklad") != stary:
        return
    if novy is None:
        p.unlink(missing_ok=True)
        return
    k["zaklad"] = novy
    if isinstance(k.get("data"), dict) and k["data"].get("nazev") == stary:
        k["data"]["nazev"] = novy
    N.zapis_atomicky(p, json.dumps(k, ensure_ascii=False))


def _barvy(stary, novy):
    from .zpracovani import soubor_barev
    a, b = soubor_barev(stary), soubor_barev(novy)
    if a != b and a.exists():
        os.replace(a, b)


def _nedavne(stary, novy):
    p = N.MEZIPAMET / "nedavne_jmena.json"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if isinstance(d, list) and any(isinstance(x, dict) and x.get("a") == stary for x in d):
        N.zapis_atomicky(p, json.dumps([dict(x, a=novy) if isinstance(x, dict) and x.get("a") == stary else x for x in d],
                                       ensure_ascii=False))
