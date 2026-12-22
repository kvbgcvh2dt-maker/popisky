"""Nově přidaní lidé (rychle v Kontrole) – „k doplnění“. Jen místní značka, nesdílí se.

databaze/.nove.json: {klíč osoby: {"jmeno", "kdy", "akce", "fotka"}}
Značka zmizí, jakmile fotograf člověka upraví v Databázi (nebo klikne ✓ Hotovo), smaže ho nebo sloučí.
"""
import json
import time

from .nastaveni import DATABAZE, normalizuj, zapis_atomicky

SOUBOR = DATABAZE / ".nove.json"


def nacti():
    try:
        d = json.loads(SOUBOR.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _uloz(d):
    SOUBOR.parent.mkdir(parents=True, exist_ok=True)
    zapis_atomicky(SOUBOR, json.dumps(d, ensure_ascii=False, indent=1))


def oznac(jmeno, akce="", fotka=""):
    d = nacti()
    d[normalizuj(jmeno)] = {"jmeno": jmeno, "kdy": time.time(), "akce": akce, "fotka": fotka}
    _uloz(d)


def hotovo(*jmena):
    d = nacti()
    zmena = False
    for j in jmena:
        if d.pop(normalizuj(j or ""), None) is not None:
            zmena = True
    if zmena:
        _uloz(d)


def prejmenuj(stare, nove):
    d = nacti()
    z = d.pop(normalizuj(stare), None)
    if z:
        z["jmeno"] = nove
        d[normalizuj(nove)] = z
        _uloz(d)
