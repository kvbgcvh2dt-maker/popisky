"""Jména s cizími písmeny (ä ö å ø ł …): „Ville Hämäläinen“ ze zápisu a „Ville Hamalainen“ v databázi je jeden člověk.

- klic()          stejný klíč pro jména, která se liší jen cizím písmenem; česká, slovenská a maďarská písmena rozlišuje dál
                  („Novák“ a „Novak“ stejný klíč nemají, to porovnává kody.klic_nazvu)
- Databazova      jak je člověk napsaný v databázi – oprava jména v databázi má přednost před zápisem i daty kolegů
- do_cestiny()    ä → a, ö → o, ü → u… u lidí ze zápisu a z kódů Photo Mechanicu, kteří v databázi ještě nejsou (jen české popisky)
"""
import functools
import unicodedata

from . import nastaveni as N
from .nastaveni import normalizuj

# písmena, která rozklad Unicode na základní písmeno a znaménko nerozdělí
BEZ_ROZKLADU = str.maketrans({"ø": "o", "Ø": "O", "ł": "l", "Ł": "L", "đ": "d", "Đ": "D", "ð": "d", "Ð": "D", "ı": "i",
                              "æ": "ae", "Æ": "AE", "œ": "oe", "Œ": "OE", "þ": "th", "Þ": "Th", "ß": "ss", "ẞ": "SS"})
_DOMACI = set("áčďéěíňóřšťúůýž" "ľĺŕô" "őű")

_PREHLASKY = str.maketrans("äëïöüÿÄËÏÖÜŸ", "aeiouyAEIOUY")


def _zaklad(t):
    return "".join(c for c in unicodedata.normalize("NFKD", t.translate(BEZ_ROZKLADU)) if not unicodedata.combining(c))


@functools.lru_cache(maxsize=1 << 16)
def klic(jmeno):
    return "".join(c if c in _DOMACI else _zaklad(c) for c in normalizuj(str(jmeno or "")))


def do_cestiny(jmeno):
    """Přehlásky na základní písmeno, když se popisuje česky: „Ville Hämäläinen“ → „Ville Hamalainen“, „Müller“ → „Muller“.
    Česká písmena, å, ø, ł, ő… zůstávají. V jiném jazyce popisků se jméno nemění."""
    t = unicodedata.normalize("NFC", str(jmeno or ""))
    return t.translate(_PREHLASKY) if N.jazyk_popisku() == "cs" else t


class Databazova:
    """najdi(jméno) → jak je tentýž člověk napsaný v databázi, „“ = není tam, je tam přesně takhle, nebo to nejde rozhodnout.
    rozliseni=False: poznámka jmenovců v závorce se nebere v úvahu a nevrací (do popisku nepatří)."""

    def __init__(self, rozliseni=False):
        from . import sprava as S
        from .kody import nacti
        self._uprav = (lambda j: j) if rozliseni else N.bez_rozliseni
        jmena = [o.name for sk in (N.TVARE.iterdir() if N.TVARE.exists() else []) if sk.is_dir() and not sk.name.startswith(".")
                 for o in sk.iterdir() if o.is_dir() and not o.name.startswith(".")]
        jmena += [j for kl in S._kluby() for _c, j, _p in S._cti_soupisku(kl)]
        jmena += [o["jmeno"] for z in nacti().values() if isinstance(z, dict)
                  for o in z.get("osoby") or [] if isinstance(o, dict) and o.get("jmeno")]
        self._podle = {}
        for j in jmena:
            self.pridej(j)

    def pridej(self, jmeno):
        j = unicodedata.normalize("NFC", self._uprav(str(jmeno)))
        self._podle.setdefault(klic(j), {}).setdefault(normalizuj(j), j)

    def zna(self, jmeno):
        return normalizuj(jmeno) in self._podle.get(klic(jmeno), {})

    def najdi(self, jmeno):
        stejni = self._podle.get(klic(jmeno), {})
        return "" if len(stejni) != 1 or normalizuj(jmeno) in stejni else next(iter(stejni.values()))


def srovnej_tymy(tymy):
    """Jména v soupisce podle databáze, u nových lidí bez přehlásek (mění tymy na místě)."""
    lide = [o for t in tymy or [] if isinstance(t, dict) and isinstance(t.get("lide"), list) for o in t["lide"]
            if isinstance(o, dict) and o.get("jmeno")]
    db = Databazova() if lide else None
    for o in lide:
        jmeno = str(o["jmeno"])
        if not db.zna(jmeno):
            o["jmeno"] = db.najdi(jmeno) or do_cestiny(jmeno)
