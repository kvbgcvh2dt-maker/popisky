"""Rychlá kontrola přečtené soupisky.

1. dopln_radky – hráč, u kterého OCR nepřečetlo číslo, jméno nebo celý řádek, se nezahodí: zůstane v tabulce s upozorněním.
   Řádek se pozná podle registračního čísla, nebo podle díry v pravidelné tabulce; když se z něj nepřečetlo nic, je prázdný.
2. docti       – jen nepřečtené řádky se jednou vyříznou z fotky, zvětší a přečtou znovu (volá se hned po čtení fotky).
3. porovnej    – jména a čísla proti soupisce klubu v databázi.

Všechny vzdálenosti sloupců se měří na přečtených hráčích, ne pevným zlomkem šířky fotky (výřez zápisu má sloupce dál od sebe).
Upozornění je jen rada, nic neblokuje. U člověka je v o["pozor"] = {typ, …}, u týmu v t["pozor"] = [{typ, …}]:
  cislo     číslo se nepřečetlo             dvakrat  stejné číslo {n} už má {j}
  odhad     číslo {n} je k ověření          jmeno    jméno se nepřečetlo
  z_db      číslo {n} doplněné z databáze   db_cislo v databázi má číslo {n}
  db_jmeno  v databázi je podobný {j}       prazdny  mezi č. {po} a č. {pred} se nepřečetlo nic
  cisla     (tým) {n} hráčů má v databázi jiné číslo"""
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


def _median(x):
    return sorted(x)[len(x) // 2] if x else 0


def _tabulky(hraci):
    """Rozměry tabulky každého týmu na každé straně, změřené na přečtených hráčích."""
    out = []
    for t, p in sorted({(h["tym"], h["p"]) for h in hraci}):
        sez = sorted((h for h in hraci if h["tym"] == t and h["p"] == p), key=lambda h: h["y"])
        if len(sez) < 3:
            continue
        s_reg = [h for h in sez if h["reg"]]
        rozdily = [b["y"] - a["y"] for a, b in zip(sez, sez[1:])]
        nejm = sorted(rozdily)[len(rozdily) // 5]                      # ne medián: když chybí každý druhý řádek, byl by dvojnásobný
        roztec = _median([d for d in rozdily if 0.75 * nejm <= d <= 1.25 * nejm])
        out.append({"tym": t, "p": p, "sez": sez, "roztec": roztec,
                    "do_reg": _median([h["reg"]["x0"] - h["xj"] for h in s_reg]),
                    "sirka_reg": _median([h["reg"]["x1"] - h["reg"]["x0"] for h in s_reg]),
                    "sklon": _median([(_cy(h["reg"]) - h["y"]) / (h["reg"]["x0"] - h["x"]) for h in s_reg]),
                    "pravidelna": len(rozdily) >= 6 and roztec > 0
                    and sum(0.75 < d / roztec < 1.25 for d in rozdily) >= 0.75 * len(rozdily)})
    return out


def _bunky(slova, vzor, do_reg):
    """(texty čísla, slova jména, první slovo) z buněk jednoho řádku; None = řádek nepatří hráči."""
    from .zapis import _bez, _je_jmeno, _ZNACKA_POSTU
    sirka = vzor["xj"] - vzor["x"]                                    # od čísla ke jménu
    bunka = sorted((w for w in slova if vzor["x"] - sirka * 0.6 - 0.01 < w["x0"] < vzor["xj"] + (do_reg * 0.97 or 0.2)), key=lambda w: w["x0"])
    cisla, jm = [], []
    for w in bunka:
        x = w["t"].strip(",")
        m = re.fullmatch(r"(\d{1,2})([^\W\d_]{2,})", x)               # „8NOVAK“
        if m and not jm:
            cisla, jm = [m[1]], [m[2]]
        elif not jm and w["x0"] < vzor["xj"] - sirka * 0.4:
            cisla.append(x)
        elif _je_jmeno(x) and len(jm) < 4 and not (jm and _ZNACKA_POSTU.match(x)):
            jm.append(x)
        elif jm:
            break
    if any(_NENI_HRAC.match(_bez(w)) for w in jm + cisla):
        return None
    return cisla, jm, bunka[0] if bunka else None


def _novy(tab, vzor, bunky, y, post=""):
    cisla, jm, prvni = bunky
    cislo, odhad = _cislo(cisla)
    if not jm and odhad:
        cislo = ""
    typ = "prazdny" if not cislo and not jm else "cislo" if not cislo else "jmeno" if len(jm) < 2 else "odhad" if odhad else ""
    return {"tym": tab["tym"], "p": tab["p"], "cislo": cislo, "slova": jm, "post": post, "x": vzor["x"], "xj": vzor["xj"], "y": y,
            "s": prvni, "reg": None, "ma_reg": True, "pozor": {"typ": typ, **({"n": cislo} if typ == "odhad" else {})} if typ else None}


def dopln_radky(radky, kotvy, hraci):
    """Přečtení hráči + ti, které _hraci nepřečetlo (v pořadí zápisu)."""
    from .zapis import _bez, _tym_pro
    if not hraci:
        return hraci
    tabulky, navic = _tabulky(hraci), []
    prectena = {id(h["s"]) for h in hraci}
    # 1) řádky s registračním číslem hráče
    for r in radky:
        for i, reg in enumerate(r):
            if not _registrace(reg["t"]):
                continue
            nej = None
            for tab in tabulky:
                if tab["p"] != reg["p"] or not tab["do_reg"]:
                    continue
                h = min(tab["sez"], key=lambda h: abs(h["y"] - _cy(reg)))
                dal = abs(h["y"] - _cy(reg))
                if abs(reg["x0"] - h["xj"] - tab["do_reg"]) < 0.25 * tab["do_reg"] and dal < 5 * tab["roztec"] and (nej is None or dal < nej[2]):
                    nej = tab, h, dal
            if nej is None:
                continue
            tab, vzor, _d = nej
            vlevo = [w for w in r if w["x0"] < reg["x0"] - 0.002]
            if any(id(w) in prectena and w["x0"] > vzor["x"] - 0.6 * (vzor["xj"] - vzor["x"]) - 0.01 for w in vlevo):
                continue
            bunky = _bunky(vlevo, vzor, tab["do_reg"])
            if bunky is None:
                continue
            if bunky[2]:
                k = _tym_pro(bunky[2], kotvy)
                if not k or k["typ"] != "tym" or k["tym"] != tab["tym"]:
                    continue
            y = _cy(reg) - tab["sklon"] * (reg["x0"] - vzor["x"])
            if any(abs(h["y"] - y) < 0.4 * tab["roztec"] for h in tab["sez"]):          # hráč přečtený je, jen se rozpadl jeho řádek
                continue
            navic.append(_novy(tab, vzor, bunky, y, "brankář" if [w["t"].upper() for w in r[i + 1:i + 2]] == ["GK"] else ""))
    # 2) díry v pravidelné tabulce: z řádku se nepřečetlo ani registrační číslo
    for tab in tabulky:
        if not tab["pravidelna"]:
            continue
        sez = sorted(tab["sez"] + [h for h in navic if h["tym"] == tab["tym"] and h["p"] == tab["p"]], key=lambda h: h["y"])
        for a, b in zip(sez, sez[1:]):
            dil = (b["y"] - a["y"]) / tab["roztec"]
            if not 1.6 < dil < 4.4:
                continue
            n = round(dil)
            blizko = [w for r in radky for w in r if w["p"] == tab["p"] and a["x"] - 0.03 < w["x0"] < a["xj"] + (tab["do_reg"] or 0.2)]
            v_dire = [w for w in blizko if a["y"] + 0.4 * tab["roztec"] < _cy(w) < b["y"] - 0.4 * tab["roztec"]]
            if any(_NENI_HRAC.match(_bez(w["t"])) for w in v_dire):    # „Náhradníci“ mezi hráči není chybějící hráč
                continue
            for i in range(1, n):
                y = a["y"] + (b["y"] - a["y"]) * i / n
                slova = [w for w in blizko if abs(_cy(w) - tab["sklon"] * (w["x0"] - a["x"]) - y) < 0.4 * tab["roztec"]]
                navic.append(_novy(tab, a, _bunky(slova, a, tab["do_reg"]) or ([], [], None), y))
    if not navic:
        return hraci
    out = list(hraci)
    for h in sorted(navic, key=lambda h: h["y"]):                      # za nejbližšího předchozího hráče týmu
        pred = [i for i, x in enumerate(out) if x["tym"] == h["tym"] and (x["p"], x["y"]) < (h["p"], h["y"])]
        prvni = [i for i, x in enumerate(out) if x["tym"] == h["tym"]]
        out.insert(max(pred) + 1 if pred else min(prvni), h)
    for t in ("A", "B"):
        sez = [h for h in out if h["tym"] == t]
        for i, h in enumerate(sez):
            if (h.get("pozor") or {}).get("typ") == "prazdny":
                h["pozor"] |= {"po": next((x["cislo"] for x in reversed(sez[:i]) if x["cislo"]), ""),
                               "pred": next((x["cislo"] for x in sez[i + 1:] if x["cislo"]), "")}
    return out


def _ocisti(vyrez):
    """Výřez řádku bez čar tabulky a bez useknutých písmen sousedních řádků (u osamocené číslice matou čtení nejvíc)."""
    import cv2
    import numpy as np
    s = cv2.cvtColor(vyrez, cv2.COLOR_BGR2GRAY)
    v, w = s.shape
    pozadi = cv2.medianBlur(s, max(3, min(v // 2 * 2 - 1, 101)))
    tmave = ((pozadi.astype(int) - s) > 35).astype(np.uint8) * 255
    svisle = cv2.morphologyEx(cv2.dilate(tmave, np.ones((1, 3), np.uint8)), cv2.MORPH_OPEN, np.ones((int(v * 0.7), 1), np.uint8))
    vodorovne = cv2.morphologyEx(cv2.dilate(tmave, np.ones((3, 1), np.uint8)), cv2.MORPH_OPEN, np.ones((1, int(v * 1.5)), np.uint8))
    cary = cv2.dilate(cv2.bitwise_or(svisle, vodorovne), np.ones((3, 3), np.uint8))
    zbytek = cv2.bitwise_and(tmave, cv2.bitwise_not(cary))
    n, stitky, stat, _s = cv2.connectedComponentsWithStats(zbytek, connectivity=8)
    pryc = [i for i in range(1, n) if (stat[i][1] <= 1 or stat[i][1] + stat[i][3] >= v - 1) and stat[i][3] < v * 0.45]
    maska = cv2.bitwise_or(cary, cv2.dilate(np.isin(stitky, pryc).astype(np.uint8) * 255, np.ones((5, 5), np.uint8)))
    s = np.where(maska > 0, pozadi, s).astype(np.float32) / np.maximum(pozadi, 1)      # stín na papíru pryč, pozadí bílé
    return cv2.cvtColor(np.clip(s * 255, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)


def _vyrez(img, h, tab):
    """Zvětšený řádek h (číslo až registrace) a převod: (výřez, x0, y0, zvětšení, šířka, výška fotky) nebo None."""
    import cv2
    H, W = img.shape[:2]
    sirka, roz, do_reg = h["xj"] - h["x"], tab["roztec"], tab["do_reg"] or 0.2
    x0, x1 = max(0, h["x"] - 0.8 * sirka), min(1, h["xj"] + do_reg + tab["sirka_reg"] * 1.05)
    konec_y = h["y"] + tab["sklon"] * (x1 - h["x"])
    y0, y1 = max(0, min(h["y"], konec_y) - 0.65 * roz), min(1, max(h["y"], konec_y) + 0.65 * roz)
    vyrez = img[int(y0 * H):int(y1 * H), int(x0 * W):int(x1 * W)]
    if vyrez.shape[0] < 8 or vyrez.shape[1] < 40:
        return None
    k = min(4.0, max(1.0, 90 / (roz * H)), 4000 / vyrez.shape[1])      # řádek vysoký aspoň 90 px
    return cv2.resize(vyrez, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC), x0, y0, k, W, H


def _znaky(cisty, od, do):
    """Obrázky znaků 24×36 zleva doprava (z očištěného řádku, mezi sloupci od–do v px) a jejich výšky."""
    import cv2
    import numpy as np
    s = cisty[:, :, 0]
    _n, bw = cv2.threshold(s, 150, 255, cv2.THRESH_BINARY_INV)
    n, _st, stat, _c = cv2.connectedComponentsWithStats(bw, connectivity=8)
    v = s.shape[0]
    out = []
    for x, y, w, h, plocha in sorted(map(tuple, stat[1:n])):
        if not od <= x + w / 2 <= do or h < v * 0.2 or h > v * 0.75 or w > h * 1.1:
            continue
        z = np.zeros((36, 24), np.float32)                             # jednotná výška, šířka zachovaná: „1“ se neroztáhne
        nw = max(1, min(24, round(w * 36 / h)))
        z[:, (24 - nw) // 2:(24 - nw) // 2 + nw] = cv2.resize(255 - s[y:y + h, x:x + w], (nw, 36), interpolation=cv2.INTER_AREA)
        z -= z.mean()
        out.append((z / (np.linalg.norm(z) or 1), h))
    return out


def _vzory(img, tab):
    """Vzory číslic z téhož zápisu: registrační čísla přečtených hráčů (stejné písmo, stejná fotka, známý obsah)."""
    out = {}
    for h in tab["sez"]:
        if not h["reg"]:
            continue
        v = _vyrez(img, h, tab)
        if not v:
            continue
        obr, x0, _y0, k, W, _H = v
        px = lambda x: (x - x0) * W * k
        okraj = 0.06 * (px(h["reg"]["x1"]) - px(h["reg"]["x0"]))
        zn = _znaky(_ocisti(obr), px(h["reg"]["x0"]) - okraj, px(h["reg"]["x1"]) + okraj)
        if len(zn) == len(h["reg"]["t"]):                              # jen když je každá číslice zvlášť
            for (z, vyska), c in zip(zn, h["reg"]["t"]):
                out.setdefault(c, []).append((z, vyska))
        if sum(map(len, out.values())) >= 120:
            break
    return out


def _cislo_podle_vzoru(cisty, od, do, vzory):
    """(číslo, míra podoby, náskok před druhou nejlepší číslicí) – porovnání se vzory z téhož zápisu, bez OCR."""
    zn = _znaky(cisty, od, do)
    if not 1 <= len(zn) <= 2 or len(vzory) < 8:
        return "", 0, 0
    cislo, podoba, naskok = "", 1.0, 1.0
    for z, _v in zn:
        # průměr tří nejpodobnějších vzorů každé číslice: jeden špatně označený vzor nerozhodne
        body = sorted(((sum(sorted((float((z * v).sum()) for v, _h in sez), reverse=True)[:3]) / min(3, len(sez)), c)
                       for c, sez in vzory.items()), reverse=True)
        cislo, podoba, naskok = cislo + body[0][1], min(podoba, body[0][0]), min(naskok, body[0][0] - body[1][0])
    return cislo, podoba, naskok


def docti(slova, obrazek, cti, cas=2.5, nejvys=40):
    """Druhé čtení jen těch řádků, kde se nepřečetlo číslo nebo jméno: výřez řádku z fotky se zvětší a přečte znovu.
    obrazek(p) -> fotka strany (BGR) nebo None; cti(png) -> slova výřezu (souřadnice 0–1). Bez takových řádků se nedělá nic.
    Osamocená číslice se pozná porovnáním s číslicemi registračních čísel z téže fotky, OCR je až druhá možnost.
    Nové slovo nahradí jen buňku, která chyběla; co bylo přečtené, zůstává."""
    import time
    from .zapis import _hraci, _kotvy, _radky, _je_jmeno
    import cv2
    radky = _radky(slova)
    kotvy = _kotvy(radky)
    hraci = dopln_radky(radky, kotvy, _hraci(radky, kotvy, slova))
    def cti_radek(vyrez, h, tab, x0, y0, k, W, H):
        """Slova výřezu přepočtená na souřadnice celé fotky, jen z výšky tohoto řádku."""
        vyrez = cv2.copyMakeBorder(vyrez, 40, 40, 40, 40, cv2.BORDER_CONSTANT, value=(255, 255, 255))
        vh, vw = vyrez.shape[:2]
        nova = []
        for w in cti(cv2.imencode(".png", vyrez)[1].tobytes()):
            w = dict(w, p=h["p"], t=w["t"].strip("|[]\\_—–=‘’'\"“”„{}"))
            for a, celek, posun, delka in (("x", vw, x0, W), ("y", vh, y0, H)):
                for z in "01":
                    w[a + z] = posun + (w[a + z] * celek - 40) / k / delka
            if w["t"] and abs(_cy(w) - tab["sklon"] * (w["x0"] - h["x"]) - h["y"]) < 0.4 * tab["roztec"]:
                nova.append(w)
        return sorted(nova, key=lambda w: w["x0"])

    chybi = [h for h in hraci if (h.get("pozor") or {}).get("typ") in ("prazdny", "cislo", "jmeno", "odhad")][:nejvys]
    if not chybi:
        return slova
    konec, fotky, vzory, out, zbyva = time.monotonic() + cas, {}, {}, list(slova), []
    tabulky = {(t["tym"], t["p"]): t for t in _tabulky([h for h in hraci if not h.get("pozor")])}
    for h in chybi:
        tab = tabulky.get((h["tym"], h["p"]))
        if not tab or time.monotonic() > konec:
            continue
        if h["p"] not in fotky:
            fotky[h["p"]] = obrazek(h["p"])
        img = fotky[h["p"]]
        if img is None:
            continue
        v = _vyrez(img, h, tab)
        if not v:
            continue
        vyrez, x0, y0, k, W, H = v
        sirka, roz, do_reg = h["xj"] - h["x"], tab["roztec"], tab["do_reg"] or 0.2

        def v_radku(w, h=h, tab=tab, roz=roz):                        # h, tab…: volá se i po konci smyčky
            return w["p"] == h["p"] and abs(_cy(w) - tab["sklon"] * (w["x0"] - h["x"]) - h["y"]) < 0.4 * roz
        hranice = h["xj"] - 0.4 * sirka
        chci_cislo, chci_jmeno = not h["cislo"] or h["pozor"]["typ"] == "odhad", len(h["slova"]) < 2

        def dopln_cislo(cislo, jiste, h=h, tab=tab, sirka=sirka, hranice=hranice, v_radku=v_radku):
            # číslo na své místo, i kdyby bylo slepené se jménem; nejisté zůstane k ověření, dokud ho nepotvrdí databáze
            nonlocal out
            out = [w for w in out if not (v_radku(w) and h["x"] - 0.6 * sirka - 0.01 < w["x0"] < hranice)]
            s = tab["sez"][0]["s"]
            v = (s["y1"] - s["y0"]) / 2
            out.append({"t": cislo, "x0": h["x"], "x1": h["x"] + sirka * 0.4, "y0": h["y"] - v, "y1": h["y"] + v, "p": h["p"],
                        **({} if jiste else {"nejiste": True})})

        if chci_cislo:                                                # nejdřív podle číslic z registrací (Vision osamocenou číslici vynechává)
            klic = (h["tym"], h["p"])
            if klic not in vzory:
                vzory[klic] = _vzory(img, tab)
            cislo, podobne, naskok = _cislo_podle_vzoru(_ocisti(vyrez), (h["x"] - 0.6 * sirka - x0) * W * k,
                                                        (h["xj"] - 0.12 * sirka - x0) * W * k, vzory[klic])
            if cislo and cislo[0] != "0" and podobne >= 0.7 and naskok >= 0.06:
                dopln_cislo(cislo, podobne >= 0.8 and naskok >= 0.12 and len(vzory[klic]) == 10)
                chci_cislo = False
        if chci_cislo or chci_jmeno:
            zbyva.append((h, tab, v, chci_cislo, chci_jmeno, dopln_cislo, v_radku))
    # 2) co nestačilo, přečte OCR z výřezu (pomalejší, proto až po všech číslicích)
    for h, tab, v, chci_cislo, chci_jmeno, dopln_cislo, v_radku in zbyva[:8]:
        vyrez, x0, y0, k, W, H = v
        do_reg = tab["do_reg"] or 0.2
        hranice = h["xj"] - 0.4 * (h["xj"] - h["x"])
        for podoba in (_ocisti, lambda x: x):                         # bez čar tabulky, a když to nestačí, tak jak je
            if not (chci_cislo or chci_jmeno) or time.monotonic() > konec:
                break
            nova = cti_radek(podoba(vyrez), h, tab, x0, y0, k, W, H)
            bunky = _bunky(nova, h, do_reg)
            if not bunky:
                continue
            cislo, odhad = _cislo(bunky[0])
            if chci_cislo and cislo and not odhad:
                dopln_cislo(cislo, False)                             # i druhé čtení se může splést (90 → 9)
                chci_cislo = False
            jmena = [w for w in nova if hranice <= w["x0"] < h["xj"] + do_reg * 0.97 and _je_jmeno(w["t"].strip(","))]
            if chci_jmeno and len(jmena) >= 2:
                out = [w for w in out if not (v_radku(w) and hranice <= w["x0"] < h["xj"] + do_reg * 0.97)] + jmena
                chci_jmeno = False
    return out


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


def _klic(jmeno):
    """Na pořadí jména a příjmení nezáleží."""
    from .kody import klic_nazvu
    return "".join(sorted(filter(None, map(klic_nazvu, str(jmeno or "").split()))))


def porovnej(tymy):
    """Čísla a jména proti soupisce klubu v databázi; klub, který v databázi není, se přeskočí."""
    from . import sprava as S
    from .kody import klic_nazvu
    from .nastaveni import bez_rozliseni
    kluby = {klic_nazvu(k): k for k in S._kluby()}
    for t in tymy:
        klub = kluby.get(klic_nazvu(t.get("nazev") or ""))
        if not klub:
            continue
        db = {_klic(bez_rozliseni(j)): (str(c or ""), j) for c, j, _p in S._cti_soupisku(klub)}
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
