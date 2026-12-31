"""Jména s cizími písmeny (ä ö å ø ł …): „Ville Hämäläinen“ ze zápisu a „Ville Hamalainen“ v databázi je jeden člověk.

- klic()          stejný klíč pro jména, která se liší jen cizím písmenem; česká, slovenská a maďarská písmena rozlišuje dál
                  („Novák“ a „Novak“ stejný klíč nemají, to porovnává kody.klic_nazvu)
- Databazova      jak je člověk napsaný v databázi – oprava jména v databázi má přednost před zápisem i daty kolegů
- do_cestiny()    ä → a, ö → o, ü → u… u lidí ze zápisu a z kódů Photo Mechanicu, kteří v databázi ještě nejsou (jen české popisky)
"""
import functools
import re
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


_APOSTROF = re.compile(r"([dtlDTL])['’´`ʼ]")          # „Lad'a“, „Št’astný“: čtečka napíše háček u ď, ť, ľ jako apostrof


def _jen_doplni(jmeno, vzor, i_zamena=False):
    """vzor = totéž jméno, jen má navíc háčky a čárky, které ve jméně chybí („Matej Vzorovsky“ × „Matěj Vzorovský“).
    i_zamena: znaménko smí být i jiné („Kúr“ × „Kůr“). Kde ho jméno má a vzor ne, neplatí to nikdy."""
    a, b = (" ".join(_APOSTROF.sub(lambda m: m[1] + "\u030c", str(x)).split()) for x in (jmeno, vzor))
    a, b = do_cestiny(a).lower(), unicodedata.normalize("NFC", b).lower()        # přehláska přečtená místo čárky = bez znaménka
    return len(a) == len(b) and all(x == y or x == _zaklad(y) or i_zamena and y != _zaklad(y) == _zaklad(x) for x, y in zip(a, b))


class _Hacky:
    """Vision u drobného písma vynechá nebo splete háčky a čárky. Lidé podle jména bez diakritiky: v jednotlivých klubech a v celé databázi."""

    def __init__(self):
        from . import sprava as S
        from .kody import klic_nazvu, nacti
        self._klic, self._kluby, self._vsichni = klic_nazvu, {}, {}
        lide = [(kl, j) for kl in S._kluby() for _c, j, _p in S._cti_soupisku(kl)]
        lide += [(kl, o["jmeno"]) for kl, z in nacti().items() if isinstance(z, dict)
                 for o in z.get("osoby") or [] if isinstance(o, dict) and o.get("jmeno")]
        lide += [("", o.name) for sk in (N.TVARE.iterdir() if N.TVARE.exists() else []) if sk.is_dir() and not sk.name.startswith(".")
                 for o in sk.iterdir() if o.is_dir() and not o.name.startswith(".")]
        for kl, j in lide:
            j = unicodedata.normalize("NFC", N.bez_rozliseni(str(j)))
            for d in (self._vsichni, self._kluby.setdefault(klic_nazvu(kl), {})) if kl else (self._vsichni,):
                d.setdefault(klic_nazvu(j), {}).setdefault(normalizuj(j), j)

    def najdi(self, jmeno, kluby, cteni=False):
        """Jméno podle databáze, „“ = nechat. Hráč klubu má přednost před jmenovcem odjinud. Háčky a čárky se jen doplňují,
        nikdy neubírají: jméno bez nich se do databáze mohlo dostat dřívějším špatným čtením a ruční oprava v tabulce platí.
        cteni: právě přečteno z fotky – u hráče klubu se opraví i spletené znaménko. U lidí odjinud ne, Kovać a Kováč můžou být dva."""
        k = self._klic(jmeno)
        for kl in kluby:
            v_klubu = self._kluby.get(self._klic(kl), {}).get(k, {}) if k and kl else {}
            if v_klubu:
                if len(v_klubu) > 1 or normalizuj(jmeno) in v_klubu:
                    return ""
                j = next(iter(v_klubu.values()))
                return j if _jen_doplni(jmeno, j, cteni) else ""
        jinde = self._vsichni.get(k, {}) if k else {}
        j = next(iter(jinde.values())) if len(jinde) == 1 else ""
        return j if j and _jen_doplni(jmeno, j) else ""


def srovnej_tymy(tymy, cteni=False):
    """Jména v soupisce podle databáze, u nových lidí bez přehlásek (mění tymy na místě).
    cteni: jména právě přečtená z fotky; při ukládání tabulky ne, tam mohl znaménko opravit člověk."""
    lide = [(o, [t.get("klub"), t.get("nazev")]) for t in tymy or [] if isinstance(t, dict) and isinstance(t.get("lide"), list)
            for o in t["lide"] if isinstance(o, dict) and o.get("jmeno")]
    if not lide:
        return
    db, hacky = Databazova(), _Hacky()
    for o, kluby in lide:
        jmeno = str(o["jmeno"])
        h = hacky.najdi(jmeno, kluby, cteni)
        if h:
            o["jmeno"] = h
        elif not db.zna(jmeno):
            o["jmeno"] = db.najdi(jmeno) or do_cestiny(jmeno)
