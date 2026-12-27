"""Správa (2.9.2): panel Kluby a soupisky a panel Zdraví databáze.

Nic nového o databázi nezjišťuje dvakrát: nálezy bere z Kvality, Podezřelých fotek tváří, možných duplicit
a přehledu záměn, počty fotek tváře počítá stejně jako Příprava před zápasem. Jen čte – nic neslučuje ani nemaže.
"""
import re

from . import nastaveni as N
from .kody import bez_diakritiky

# ------------------------------------------------------------------ možní dvojníci klubů
_OBECNA = set("hc fc sk mfk fk tj ac afc sfc bk hk sc ask vsk cf sv as bc vk sokol club klub hokej fotbal 1".split())
# jiné družstvo téhož klubu není dvojník („Sparta Praha“ × „Sparta Praha U20“ × „Sparta Praha ženy“)
_DRUZSTVO = re.compile(r"^(u?\d+|[bcdw]|ii|iii|zeny|zen|women|divky|junior\w*|dorost\w*|zaci|zactvo|mladez|rezerva|akademie|academy|para)$")


def _slova_klubu(nazev):
    """(jméno klubu, družstvo) jako množiny slov: „HC Verva Litvínov U20“ -> ({verva, litvinov}, {u20})."""
    slova = re.findall(r"[a-z0-9]+", bez_diakritiky(nazev).casefold())
    druzstvo = {s for i, s in enumerate(slova) if _DRUZSTVO.match(s) and not (i == 0 and s == "1")}
    return {s for s in slova if s not in _OBECNA and s not in druzstvo}, druzstvo


def _podobny_nazev(a, b):
    from .duplicity import _vzdalenost
    (ja, da), (jb, db_) = a, b
    if not ja or not jb or da != db_:
        return False
    if ja <= jb or jb <= ja:
        return True
    ta, tb = "".join(sorted(ja)), "".join(sorted(jb))
    return len(ja) == len(jb) and min(len(ta), len(tb)) >= 8 and _vzdalenost(ta, tb, 1) <= 1


def _klic_dvojniku(a, b):
    return "dvojnik_klub|" + "|".join(sorted((a, b)))


def _spolu_v_akci():
    """Dvojice klubů, které hrály proti sobě – ty dvojníci nejsou."""
    out = set()
    for p in N.seznam_akci():
        try:
            tymy = sorted({k for k, _b in N.nacti_akci(p).tymy})
        except Exception:
            continue
        out |= {(a, b) for i, a in enumerate(tymy) for b in tymy[i + 1:]}
    return out


def dvojnici(soupisky, sport):
    """[{"zdroj", "cil", "spolecnych", "klic"}] – nejspíš jeden klub pod dvěma názvy (stejní hráči nebo podobný název).
    sport = {klub: sport}; hokejová a fotbalová Sparta dvojníci nejsou."""
    from .sprava import podobne_kluby
    out = {tuple(sorted((a, b))): {"zdroj": a, "cil": b, "spolecnych": n} for a, b, n in podobne_kluby(soupisky)}
    kluby = sorted(soupisky)
    slova = {k: _slova_klubu(k) for k in kluby}
    dalsi = []
    for i, a in enumerate(kluby):
        for b in kluby[i + 1:]:
            sa, sb = N.normalizuj(sport.get(a) or ""), N.normalizuj(sport.get(b) or "")
            if (a, b) not in out and (not sa or not sb or sa == sb) and _podobny_nazev(slova[a], slova[b]):
                dalsi.append((a, b))
    if dalsi:
        spolu = _spolu_v_akci()
        for a, b in dalsi:
            if (a, b) not in spolu:
                # do klubu s víc hráči; při shodě do delšího názvu
                zdroj, cil = sorted((a, b), key=lambda k: (len(soupisky[k]), len(k)))
                spol = len({N.normalizuj(h[1]) for h in soupisky[a]} & {N.normalizuj(h[1]) for h in soupisky[b]})
                out[(a, b)] = {"zdroj": zdroj, "cil": cil, "spolecnych": spol}
    return [dict(x, klic=_klic_dvojniku(*par)) for par, x in sorted(out.items())]


def _rozdel_skryte(polozky):
    """(ukázat, skryté) podle „Nejsou stejné“ – ukládá se spolu s „Je to v pořádku“ z Kvality."""
    from .kvalita import _ignor
    ign = _ignor()
    return [x for x in polozky if x["klic"][:200] not in ign], [x for x in polozky if x["klic"][:200] in ign]


def _sporty(db):
    from . import sporty as SPT
    mapa = SPT.nacti_kluby()
    return {k: SPT.sport_klubu(k, db, mapa)[0] or "" for k in db.soupisky}


# ------------------------------------------------------------------ kluby a soupisky
_NEHRAC = re.compile(r"tren[ei]r|asisten|maser|lekar|fyzio|kustod|vedouc|manazer|manager|predsed|reditel|rozhodc|mluvc|zdravot"
                     r"|coach|doctor|physio|referee|edzo|orvos|gyuro|veduc|riaditel")


def _je_hrac(post, o):
    """Trenér, lékař nebo masér číslo dresu nemá – v soupisce mu nechybí."""
    texty = [post] + (list(o.popisy.values()) if o else [])
    return not _NEHRAC.search(bez_diakritiky(" ".join(str(x or "") for x in texty)).casefold())


def kluby(s_hraci=False):
    """Přehled soupisek: kdy se naposledy změnily, komu chybí číslo nebo fotky tváře a možní dvojníci.
    s_hraci = u klubu i celá soupiska [{jmeno, cislo, tvari}] (pro mobil správce)."""
    from . import kody
    from .databaze import Databaze
    from .priprava import DOST, pocitadlo_tvari
    db = Databaze()
    pocet = pocitadlo_tvari(db)
    kd, sport = kody.nacti(), _sporty(db)
    out = []
    for klub, soupiska in db.soupisky.items():
        hraci, videl = [], set()
        zaz = kd.get(klub)
        lide = list(soupiska) + [(None, z.get("jmeno", ""), z.get("post", ""))
                                 for z in (zaz.get("osoby", []) if isinstance(zaz, dict) else []) if isinstance(z, dict)]
        for cislo, jmeno, post in lide:
            k = N.normalizuj(jmeno or "")
            o = db.osoby.get(k)
            if not k or k in videl or (cislo is None and (not o or o.klub != klub)) or not _je_hrac(post, o):
                continue
            videl.add(k)
            hraci.append({"jmeno": o.jmeno if o else jmeno, "cislo": str(cislo or ""), "tvari": sum(pocet(k))})
        malo = [h for h in hraci if 0 < h["tvari"] < DOST]
        bez_fotky = [h for h in hraci if not h["tvari"]]
        try:
            zmeneno = (N.SOUPISKY / f"{klub}.csv").stat().st_mtime
        except OSError:
            zmeneno = 0
        out.append({"nazev": klub, "sport": sport[klub], "zmeneno": zmeneno, "hracu": len(hraci),
                    "hotovo": sum(1 for h in hraci if h["cislo"] and h["tvari"] >= DOST),
                    "bez_cisla": [h["jmeno"] for h in hraci if not h["cislo"]],
                    "bez_fotky": [h["jmeno"] for h in bez_fotky],
                    "malo_fotek": [h["jmeno"] for h in malo], **({"hraci": hraci} if s_hraci else {})})
    dv, skryte = _rozdel_skryte(dvojnici(db.soupisky, sport))
    return {"kluby": out, "dvojnici": dv, "skryte": skryte, "dost": DOST}


# ------------------------------------------------------------------ zdraví databáze
# pořadí = co opravit jako první: nejdřív to, kvůli čemu program napíše ŠPATNÉ jméno, pak koho nepozná, nakonec pořádek
PORADI = ("zameny", "foto", "duplicity", "stejne_cislo", "dvojnici", "jmeno", "bez_fotky", "stejna_zkratka",
          "stejny_kod", "bez_klubu", "bez_skupiny")
MIN_ZAMEN = 2                 # jedna záměna je náhoda, opakovaná ukazuje na špatnou fotku tváře


def _zameny(osoby):
    """[(s kým si program plete, koho, kolikrát)] – bez načítání modelu a fotek (na rozdíl od zameny.prehled)."""
    from collections import Counter
    from . import zameny
    c = Counter((x["spatne"], x["spravne"]) for x in zameny.nacti())
    return [(a, b, n) for (a, b), n in c.most_common() if n >= MIN_ZAMEN and a in osoby and b in osoby]


def _duplicity(db):
    """Stejné dvojice jako duplicity.najdi(), jen bez porovnání tváří (to potřebuje model)."""
    from . import duplicity as D
    from .synchronizace import nacti_stav
    nejsou = set(map(tuple, nacti_stav().get("nejsou_duplicity", [])))
    jm = sorted(D.vsechna_jmena(db).items())
    kl = [D.klic_jmena(j) for _k, j in jm]
    return [(jm[i][0], jm[j][0]) for i, j in D._kandidati(kl)
            if D._podobne(jm[i][1], jm[j][1], kl[i], kl[j]) and tuple(sorted((jm[i][0], jm[j][0]))) not in nejsou]


def prehled():
    """{"skore", "osob", "bez_zavady", "ukoly": [{"typ", "pocet", "priklady"}], "foto": neprovereno|bezi|hotovo}.
    Skóre = kolik procent osob nemá žádnou závadu, takže každá oprava je na něm vidět."""
    from . import kvalita, podezrele
    from .databaze import Databaze
    db = Databaze()
    pocty, priklady, vadne = {}, {}, set()

    def pridej(typ, popis, klice=()):
        pocty[typ] = pocty.get(typ, 0) + 1
        if len(priklady.setdefault(typ, [])) < 3 and popis not in priklady[typ]:
            priklady[typ].append(popis)
        vadne.update(k for k in klice if k in db.osoby)

    jmeno = lambda k: db.osoby[k].jmeno                                                          # noqa: E731
    for a, b, _n in _zameny(db.osoby):
        pridej("zameny", f"{jmeno(a)} × {jmeno(b)}", (a,))
    pz = podezrele.prehled()
    for x in pz["nalezy"] or []:
        if x["vaha"] >= 2:
            pridej("foto", x["jmeno"], (N.normalizuj(x["jmeno"]),))
    for a, b in _duplicity(db):
        pridej("duplicity", f"{jmeno(a)} × {jmeno(b)}", (a, b))
    for x in _rozdel_skryte(dvojnici(db.soupisky, _sporty(db)))[0]:
        pridej("dvojnici", f"{x['zdroj']} × {x['cil']}")
    for x in kvalita.kontrola(limit=None)["nalezy"]:
        if x["vaha"] >= 1:                              # jméno o jednom slově bývá v pořádku (umělecké jméno)
            lide = [] if x["typ"] == "stejna_zkratka" else [N.normalizuj(j) for j in x["jmeno"].split(" · ")]
            pridej(x["typ"], x["jmeno"], lide)
    osob, zdravych = len(db.osoby), len(db.osoby) - len(vadne)
    # 100 % jen když opravdu nic nezbývá (1 599 z 1 600 není 100)
    skore = 100 if not vadne else min(99, round(100 * zdravych / osob))
    return {"skore": skore, "osob": osob, "bez_zavady": zdravych,
            "ukoly": [{"typ": x, "pocet": pocty[x], "priklady": priklady[x]} for x in PORADI if x in pocty],
            "foto": "bezi" if pz["bezi"] else "neprovereno" if pz["nalezy"] is None else "hotovo"}
