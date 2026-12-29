"""Rychlá kontrola přečtené soupisky (jen výpočet nad už přečteným textem, žádné další čtení fotky).

1. dopln_radky – řádek hráče, u kterého OCR nepřečetlo číslo (nebo jméno), se nezahodí: zůstane v tabulce s upozorněním.
2. mezery      – řádky zápisu, ze kterých se nepřečetl hráč: mají registrační číslo, nebo je po nich v pravidelné tabulce díra.
                 Počet hráčů v zápisu (t["radku"]) = přečtení hráči + tyto řádky; okno ho průběžně porovnává s počtem na export.
3. porovnej    – jména a čísla proti soupisce klubu v databázi.

Upozornění je jen rada, nic neblokuje. U člověka je v o["pozor"] = {typ, …}, u týmu v t["pozor"] = [{typ, …}]:
  cislo     číslo se nepřečetlo             dvakrat  stejné číslo {n} už má {j}
  odhad     číslo {n} je odhad              jmeno    jméno se nepřečetlo
  z_db      číslo {n} doplněné z databáze   db_cislo v databázi má číslo {n}
  db_jmeno  v databázi je podobný {j}
  mezera    (tým) mezi č. {po} a č. {pred} chybí {n} řádků     cisla (tým) {n} hráčů má v databázi jiné číslo"""
import difflib
import re

# jen záměny, které nemají jiný rozumný výklad; „S“ může být 5 i 8, to ať doplní člověk
_ZAMENY = str.maketrans({"B": "8", "&": "8", "O": "0", "o": "0", "Q": "0", "I": "1", "l": "1", "|": "1", "Z": "2", "z": "2"})
_NENI_HRAC = re.compile(r"^(trener|asistent|vedouci|lekar|maser|fyzioterapeut|kustod|kondicni|hlavni|rozhod|carov|nahradni|delegat|"
                        r"zapisovatel|technick|registrace|prijmeni|jmeno)")


def _cy(s):
    return (s["y0"] + s["y1"]) / 2


def _registrace(t):
    return bool(re.fullmatch(r"[\dOoIlBS]{7,12}", t)) and sum(c.isdigit() for c in t) >= 6


def _cislo(texty):
    """[„B“] -> („8“, odhad) · [„8.“] -> („8“, jisté) · [„S“] -> („“, neví se)"""
    t = "".join(texty)
    cista = re.sub(r"[^\w&|]", "", t)
    if re.fullmatch(r"\d{1,2}", cista):
        return str(int(cista)), False
    z = cista.translate(_ZAMENY)
    return (str(int(z)), True) if re.fullmatch(r"\d{1,2}", z) else ("", False)


def dopln_radky(radky, kotvy, hraci):
    """Řádky s registračním číslem hráče, které _hraci nepřečetlo. Sloupce se poznají podle nejbližších přečtených hráčů."""
    from .zapis import _bez, _je_jmeno, _tym_pro, _ZNACKA_POSTU
    znami = {t: [h for h in hraci if h["tym"] == t] for t in ("A", "B")}
    prectena = {id(h["s"]) for h in hraci}
    navic, nectene = [], []
    for ir, r in enumerate(radky):
        for reg in r:
            if not _registrace(reg["t"]):
                continue
            nej = None
            for t, sez in znami.items():
                na_strane = [h for h in sez if h["p"] == reg["p"]]
                if len(na_strane) < 3:
                    continue
                h = min(na_strane, key=lambda h: abs(h["y"] - _cy(reg)))
                dal = abs(h["y"] - _cy(reg))
                if not 0 < reg["x0"] - h["xj"] < 0.35 or dal > 6 * (h["s"]["y1"] - h["s"]["y0"]):     # daleko od tabulky hráčů
                    continue
                # týmy vedle sebe: platí bližší sloupec vlevo; týmy pod sebou: bližší řádek
                if nej is None or (dal < abs(nej["y"] - _cy(reg)) if abs(h["xj"] - nej["xj"]) < 0.1 else h["xj"] > nej["xj"]):
                    nej = h
            if nej is None:
                continue
            sirka = nej["xj"] - nej["x"]                              # od čísla ke jménu
            bunka = [w for w in r if nej["x"] - sirka * 0.6 - 0.01 < w["x0"] < reg["x0"] - 0.002]
            if any(id(w) in prectena for w in bunka) or any(_registrace(w["t"]) for w in bunka):
                continue
            cisla, jm = [], []
            for w in bunka:
                x = w["t"].strip(",")
                m = re.fullmatch(r"(\d{1,2})([^\W\d_]{2,})", x)       # „8DEMEL“
                if m and not jm:
                    cisla, jm = [m[1]], [m[2]]
                elif not jm and w["x0"] < nej["xj"] - sirka * 0.4:
                    cisla.append(x)
                elif _je_jmeno(x) and len(jm) < 4 and not (jm and _ZNACKA_POSTU.match(x)):
                    jm.append(x)
                elif jm:
                    break
            if any(_NENI_HRAC.match(_bez(w)) for w in jm + cisla):
                continue
            k = _tym_pro(bunka[0], kotvy) if bunka else None
            if bunka and (not k or k["typ"] != "tym" or k["tym"] != nej["tym"]):
                continue
            cislo, odhad = _cislo(cisla)
            if not jm and (not cislo or odhad):
                nectene.append({"tym": nej["tym"], "y": _cy(reg), "p": reg["p"]})      # nic použitelného – ohlásí to mezery()
                continue
            pozor = {"typ": "jmeno"} if len(jm) < 2 else {"typ": "odhad", "n": cislo} if odhad else {"typ": "cislo"} if not cislo else None
            za = r[next(i for i, w in enumerate(r) if w is reg) + 1:][:1]
            navic.append({"tym": nej["tym"], "cislo": cislo, "slova": jm, "post": "brankář" if za and za[0]["t"].upper() == "GK" else "",
                          "x": nej["x"], "xj": nej["xj"], "y": _cy(bunka[0]), "p": reg["p"], "ir": ir, "s": bunka[0],
                          "pozor": pozor, "ma_reg": True})
    return sorted(hraci + navic, key=lambda h: h["ir"]), nectene      # stálé řazení: pořadí jako v zápisu


def brankari_facr(slova, hraci):
    """Fotbalový zápis má post jen písmenem u jména („B“ = brankář), často na druhém řádku buňky. Slouží jen k řazení,
    text pro Photo Mechanic se nemění. Jiné zápisy (bez značek „(LS)“) se přeskočí – B tam může znamenat něco jiného."""
    if sum(w["t"].strip("()[]{}.,") == "LS" for w in slova) < 5:
        return
    for w in slova:
        if w["t"] == "B":
            nad = [h for h in hraci if h["p"] == w["p"] and 0.03 < w["x0"] - h["xj"] < 0.2 and -0.004 < _cy(w) - h["y"] < 0.02]
            if nad:
                max(nad, key=lambda h: h["y"])["brankar"] = True


def mezery(radky, hraci, nectene, tym):
    """Řádky zápisu, ze kterých se nepřečetl hráč: [{typ, po, pred, n}] = mezi kterými čísly chybí a kolik jich je."""
    from .zapis import _bez
    out = []
    for p in sorted({h["p"] for h in hraci}):
        sez = sorted((h for h in hraci if h["p"] == p and h["tym"] == tym), key=lambda h: h["y"])
        if not sez:
            continue
        sirotci = [n["y"] for n in nectene if n["p"] == p and n["tym"] == tym]
        rozdily = [b["y"] - a["y"] for a, b in zip(sez, sez[1:])]
        roztec = sorted(rozdily)[len(rozdily) // 2] if len(rozdily) >= 6 else 0
        pravidelna = roztec > 0 and sum(0.75 < d / roztec < 1.25 for d in rozdily) >= 0.8 * len(rozdily)
        for a, b in zip([None] + sez, sez + [None]):
            od, do = a["y"] if a else -1, b["y"] if b else 9
            n = sum(od < y < do for y in sirotci)
            if a and b and pravidelna and 1.6 < (do - od) / roztec < 4.4:
                uvnitr = [w["t"] for r in radky for w in r if w["p"] == p and od + 0.4 * roztec < _cy(w) < do - 0.4 * roztec
                          and a["x"] - 0.03 < w["x0"] < a["xj"] + 0.2]
                if not any(_NENI_HRAC.match(_bez(w)) for w in uvnitr):    # „Náhradníci“ mezi hráči není chybějící hráč
                    n = max(n, round((do - od) / roztec) - 1)
            if n:
                out.append({"typ": "mezera", "po": a["cislo"] if a else "", "pred": b["cislo"] if b else "", "n": n})
    return out


def _klic(jmeno):
    """Na pořadí jména a příjmení nezáleží."""
    from .kody import klic_nazvu
    return "".join(sorted(filter(None, map(klic_nazvu, str(jmeno or "").split()))))


def porovnej(tymy):
    """Čísla a jména proti soupisce klubu v databázi; klub, který v databázi není, se přeskočí."""
    from . import sprava as S
    from .kody import klic_nazvu
    kluby = {klic_nazvu(k): k for k in S._kluby()}
    for t in tymy:
        klub = kluby.get(klic_nazvu(t.get("nazev") or ""))
        if not klub:
            continue
        db = {_klic(j): (str(c or ""), j) for c, j, _p in S._cti_soupisku(klub)}
        hraci = [o for o in t["lide"] if o["cislo"] or (o.get("pozor") or {}).get("typ") in ("cislo", "dvakrat", "odhad")]
        klice = {id(o): _klic(o["jmeno"]) for o in hraci}
        v_zapisu, pouzita = set(klice.values()), {o["cislo"] for o in hraci if o["cislo"]}
        jina, stejnych = [], 0
        for o in hraci:
            k, pozor = klice[id(o)], (o.get("pozor") or {}).get("typ")
            if not k:
                continue
            if k in db:
                c, stejnych = db[k][0], stejnych + 1
                if c and pozor == "odhad" and c == o["cislo"]:
                    o.pop("pozor")                                    # odhad potvrdila databáze
                elif c and pozor in ("cislo", "dvakrat", "odhad") and c not in pouzita:
                    o["cislo"], o["pozor"] = c, {"typ": "z_db", "n": c}
                    pouzita.add(c)
                elif c and not pozor and c != o["cislo"]:
                    jina.append((o, c))
            elif not pozor:
                nej, nej_p = None, 0
                for k2, (c, j) in db.items():
                    if k2 in v_zapisu or not k2:
                        continue
                    mez, m = 0.75 if c and c == o["cislo"] else 0.88, difflib.SequenceMatcher(None, k, k2)
                    if m.real_quick_ratio() >= mez and m.quick_ratio() >= mez and (p := m.ratio()) >= mez and p > nej_p:
                        nej, nej_p = j, p
                if nej:
                    o["pozor"] = {"typ": "db_jmeno", "j": nej}
        if len(jina) > 5 and len(jina) * 3 > stejnych:                # nová sezona: čísla se změnila skoro všem
            t["pozor"].append({"typ": "cisla", "n": len(jina)})
        else:
            for o, c in jina:
                o["pozor"] = {"typ": "db_cislo", "n": c}
