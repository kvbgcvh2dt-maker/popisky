"""Hlavní logika: rozpoznání osob na snímku, sestavení popisku, zápis, učení."""
import base64
import csv
import hashlib
import json
import re
import shutil
import threading
import time
import zlib
from collections import OrderedDict
from pathlib import Path

import cv2
import numpy as np

from . import cteni as C
from . import dresy
from . import modely as M
from . import nastaveni as N
from .databaze import Databaze, nacti_naucene, uloz_naucene, uloz_vyrez, vyrezy_osoby
from .metadata import ExifTool
from .nastaveni import (HOTOVO, MEZIPAMET, PRIPONY, ZAZNAMY, Akce, nacti_nastaveni, nastaveni_explicitni, normalizuj,
                        normalizuj_format, normalizuj_znacky)
from .tvare import TvarovyModel, podobnost, proc_neucit
from .i18n import _


def emb_kod(e):
    """Otisk tváře do textu: float16 + base64 (≈ 350 znaků místo ≈ 2,5 kB)."""
    return base64.b64encode(np.asarray(e, np.float16).tobytes()).decode()


def emb_dekod(s):
    if s is None:
        return None
    if isinstance(s, list):                       # starší záznamy
        v = np.asarray(s, np.float32)
    else:
        v = np.frombuffer(base64.b64decode(s), np.float16).astype(np.float32)
    return v / (np.linalg.norm(v) + 1e-9)


def otisk_obrazu(img):
    return hashlib.sha1(np.ascontiguousarray(img[::16, ::16]).tobytes(), usedforsecurity=False).hexdigest()[:20]


# ------------------------------------------------------------ mezipaměť: tváře nalezené ve fotce (2.8.8)
# Hledání tváří (YuNet ve třech měřítkách + druhý pohled) a otisky (SFace) jsou ~85 % času rozpoznání fotky.
# Pro tytéž pixely a tytéž modely vyjdou vždy stejně – po opravě v Kontrole (přepočet „Hledám na dalších
# fotkách…“) nebo při „Načíst znovu“ se proto jen znovu POROVNAJÍ s aktuální galerií. Ukládá se jen to, co
# na galerii nezávisí (rámečky, body obličeje, ověření, otisky), nikdy výsledek rozpoznání.
# Platnost: otisk obrazu + CRC všech pixelů + rozměr + podpis modelů a kódu detekce (TvarovyModel.podpis).
TVARE_VERZE = 2                # 2: přibyla ostrost tváře
TVARE_MAX_PAMET = 800          # fotek v paměti (≈ 10 kB na fotku)
TVARE_MAX_DISK = 20000         # souborů na disku (≈ 6–9 kB na fotku, tj. nejvýš ≈ 180 MB); nejstarší se smažou
_TVARE_PAMET = OrderedDict()
_TVARE_ZAMEK = threading.Lock()
_TVARE_ZAPSANO = [0]           # kolik souborů přibylo od posledního úklidu


def tvare_dir():
    return MEZIPAMET / "tvare_fotek"


def crc_obrazu(img):
    return zlib.crc32(np.ascontiguousarray(img).data) if img is not None else None


def _klic_tvari(otisk, podpis):
    return hashlib.sha1(f"{TVARE_VERZE}|{otisk}|{podpis}".encode(), usedforsecurity=False).hexdigest()[:24]


def _tvare_kopie(tvare):
    # nové slovníky (analyzuj do nich píše), pole se sdílí – nikdo je na místě nemění
    return [dict(t) for t in tvare]


def nacti_tvare(otisk, tvar, podpis, crc=None):
    """Tváře fotky z mezipaměti, nebo None.
    Bez dekódované fotky (soubor se od minula nezměnil – stejná velikost a čas změny): tvar=None, crc=None,
    vrátí (tváře, rozměr obrazu)."""
    klic = _klic_tvari(otisk, podpis)
    soubor = tvare_dir() / f"{klic}.json"
    with _TVARE_ZAMEK:
        z = _TVARE_PAMET.get(klic)
        if z is not None:
            _TVARE_PAMET.move_to_end(klic)
    if z is not None and not soubor.exists():
        z = None                 # mezipaměť na disku někdo smazal (úklid, test) – nevěřit ani paměti
    if z is None:
        try:
            d = json.loads(soubor.read_text(encoding="utf-8"))
            if d.get("v") != TVARE_VERZE or d.get("otisk") != otisk or len(d.get("tvar") or []) < 2:
                return None
            tv = []
            for x in d["tvare"]:
                t = {"box": tuple(x["box"]), "skore": x["skore"], "overeno": x["overeno"],
                     "_f": np.frombuffer(base64.b64decode(x["f"]), np.float32).copy()}
                if x.get("pohled") is not None:
                    t["pohled"] = tuple(x["pohled"])
                if x.get("h"):
                    t["_e_hotovo"] = True
                    t["emb"] = np.frombuffer(base64.b64decode(x["e"]), np.float32).copy() if x.get("e") else None
                    t["ostrost"] = x.get("os")
                tv.append(t)
            z = {"crc": d.get("crc"), "tvar": tuple(d["tvar"]), "tvare": tv}
        except Exception:
            return None
        _uloz_do_pameti(klic, z)
    if tvar is None:
        return _tvare_kopie(z["tvare"]), z["tvar"]
    if tuple(tvar) != z["tvar"] or crc is None or z.get("crc") != crc:
        return None
    return _tvare_kopie(z["tvare"])


def _uloz_do_pameti(klic, z):
    with _TVARE_ZAMEK:
        _TVARE_PAMET[klic] = z
        _TVARE_PAMET.move_to_end(klic)
        while len(_TVARE_PAMET) > TVARE_MAX_PAMET:
            _TVARE_PAMET.popitem(last=False)


def uloz_tvare(otisk, tvar, podpis, crc, tvare):
    """Uloží tváře fotky (jen skutečné nálezy detektoru – s body obličeje „_f“)."""
    if any(t.get("_f") is None for t in tvare):
        return                    # podvržené nálezy (testy, jiný zdroj) se neukládají
    klic = _klic_tvari(otisk, podpis)
    vse = []
    for t in tvare:
        x = {"box": [float(v) for v in t["box"]], "skore": float(t["skore"]), "overeno": bool(t.get("overeno", True)),
             "f": base64.b64encode(np.asarray(t["_f"], np.float32).tobytes()).decode()}
        if t.get("pohled") is not None:
            x["pohled"] = [float(v) for v in t["pohled"]]
        if t.get("emb") is not None or t.get("_e_hotovo"):
            x["h"] = 1
            x["os"] = t.get("ostrost")
            x["e"] = base64.b64encode(np.asarray(t["emb"], np.float32).tobytes()).decode() if t.get("emb") is not None else None
        vse.append(x)
    _uloz_do_pameti(klic, {"crc": crc, "tvar": tuple(tvar), "tvare": _tvare_kopie(tvare)})
    try:
        N.zapis_atomicky(tvare_dir() / f"{klic}.json",
                         json.dumps({"v": TVARE_VERZE, "otisk": otisk, "tvar": list(tvar), "crc": crc, "tvare": vse},
                                    separators=(",", ":")))
        _TVARE_ZAPSANO[0] += 1
    except OSError:
        pass


def uklid_tvari(maximum=None, slozka=None):
    """Na disku nejvýš TVARE_MAX_DISK souborů – nejstarší (podle času zápisu) pryč."""
    maximum = TVARE_MAX_DISK if maximum is None else maximum
    try:
        soubory = list((slozka or tvare_dir()).glob("*.json"))
        if len(soubory) <= maximum:
            return 0
        soubory.sort(key=lambda f: f.stat().st_mtime_ns)
        smazat = soubory[:len(soubory) - maximum]
        for f in smazat:
            f.unlink(missing_ok=True)
        return len(smazat)
    except OSError:
        return 0


def tvare_kompletni(tvare):
    """Mají všechny tváře spočítaný otisk? (pak se rozpoznání obejde bez pixelů fotky)"""
    return all(t.get("_e_hotovo") or t.get("emb") is not None for t in tvare)


def spoj_jmena(jmena, zleva, spojka="a"):
    if not jmena:
        return ""
    if len(jmena) == 1:
        t = jmena[0]
    else:
        t = ", ".join(jmena[:-1]) + f" {spojka or 'a'} " + jmena[-1]
        if zleva:
            t = f"{zleva} {t}"
    return t


MESICE = {
    "cs": "ledna února března dubna května června července srpna září října listopadu prosince".split(),
    "sk": "januára februára marca apríla mája júna júla augusta septembra októbra novembra decembra".split(),
    "en": "January February March April May June July August September October November December".split(),
    "hu": "január február március április május június július augusztus szeptember október november december".split(),
}


MESICE_AP = "Jan. Feb. March April May June July Aug. Sept. Oct. Nov. Dec.".split()
DNY_EN = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()


def datum_slovy(exif, jazyk="cs"):
    """'2026:12:08 09:08:04' -> '8. prosince 2026' (podle jazyka). Prázdné, když datum chybí."""
    m = re.match(r"(\d{4})[:-](\d{2})[:-](\d{2})", str(exif or ""))
    if not m:
        return ""
    r, mes, den = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if not 1 <= mes <= 12:
        return ""
    if jazyk == "ap":                    # styl agentury AP: „Thursday, Dec. 10, 2026“
        import datetime as _dt
        try:
            den_tydne = DNY_EN[_dt.date(r, mes, den).weekday()]
        except ValueError:
            return ""
        return f"{den_tydne}, {MESICE_AP[mes - 1]} {den}, {r}"
    nazev = MESICE.get(jazyk, MESICE["cs"])[mes - 1]
    if jazyk == "en":
        return f"{den} {nazev} {r}"
    if jazyk == "hu":
        return f"{r}. {nazev} {den}."
    return f"{den}. {nazev} {r}"


def _jmena_do_vety(t, jmena_text):
    """%JMENA% se nahradí přesně tak, jak to fotograf napsal – velikost písmen se nemění
    („(zleva)“ zůstane malým, „(Zleva)“ velkým, i na začátku věty)."""
    return t.replace("%JMENA%", jmena_text)


def vypln_popisek(sablona, jmena_text, nahrady=None):
    def sekce(m):
        return m.group(1) if jmena_text else ""
    from .nastaveni import normalizuj_znacky
    t = normalizuj_znacky(sablona)
    for k, v in (nahrady or {}).items():
        t = t.replace(k, v or "")
    t = re.sub(r"\[\[(.*?)\]\]", sekce, t, flags=re.S)
    t = _jmena_do_vety(t, jmena_text)
    t = re.sub(r",(\s*,)+", ",", t)                    # prázdné datum/město nezanechá „, ,“
    t = re.sub(r",\s*([.;:])", r"\1", t)               # ani „Akce,.“
    t = re.sub(r"[ \t]{2,}", " ", t)
    t = re.sub(r" +([.,;:])", r"\1", t)
    return dokonci_vetu(t.strip(), sablona, jmena_text)


def dokonci_vetu(t, sablona, jmena_text):
    """Tečka na konci: popisek, který končí jmény, dostane tečku sám (fotograf ji psát nemusí);
    když ji napsal a jména chybí, nezůstanou na konci dvě. Tři tečky (…) zůstávají."""
    t = re.sub(r"(?<!\.)\.\s*\.(?!\.)", ".", t)
    from .nastaveni import normalizuj_znacky
    sab = normalizuj_znacky(sablona or "").rstrip()
    # jen popisek o víc větách („…, Město. %JMENA%“) – samotná jména (%JMENA%) zůstanou bez tečky
    konci_jmeny = bool(re.search(r"%JMENA%\s*(\]\])?$", sab)) and "." in sab.split("%JMENA%")[0]
    if konci_jmeny and jmena_text and t and t[-1] not in ".!?…":
        t += "."
    return t


def vymen_jmena(ted, zaznam, jmena_text):
    """Popisek, který fotograf upravil v PM: vymění jen jména z minulého zápisu. Když nová jména nejsou žádná,
    vyřízne se celá vyplněná část se jmény ([[Na snímku …]]), aby nezůstalo „Na snímku .“
    Jména v textu najít nejde -> None (popisek se nemění)."""
    stary = (zaznam or {}).get("jmena_text") or ""
    if not stary or stary not in ted:
        return None
    if not jmena_text and zaznam.get("sablona"):
        plny = vypln_popisek(zaznam["sablona"], stary, zaznam.get("nahrady"))
        prazdny = vypln_popisek(zaznam["sablona"], "", zaznam.get("nahrady"))
        # vyplněná sekce = rozdíl plného a prázdného popisku
        a = 0
        while a < min(len(plny), len(prazdny)) and plny[a] == prazdny[a]:
            a += 1
        b = 0
        while b < min(len(plny), len(prazdny)) - a and plny[-1 - b] == prazdny[-1 - b]:
            b += 1
        sekce = plny[a:len(plny) - b]
        if sekce and stary in sekce and sekce in ted:
            return re.sub(r"\s{2,}", " ", ted.replace(sekce, prazdny[a:len(prazdny) - b], 1)).strip()
    return ted.replace(stary, jmena_text, 1)


def formatuj_jmeno(fmt, osoba, jmeno, jazyk=None):
    """jazyk = jazyk popisku: funkce i podoba jména se vezmou v něm (chybějící funkce zůstane prázdná)."""
    t = re.sub(r"[ \t]{2,}", " ", normalizuj_format(fmt))  # dlouhé úseky mezer by regexy níž zpomalily (ReDoS)
    jmeno = N.bez_rozliseni(jmeno)            # 2.9.0: „Jakub Lev (Plzeň)“ → v popisku „Jakub Lev“
    if osoba and jazyk:
        jmeno = osoba.jmena.get(jazyk) or jmeno
        funkce = osoba.funkce(jazyk)
    else:
        funkce = osoba.popis if osoba else ""
    if osoba and funkce and funkce == osoba.klub and "{klub}" in t:
        funkce = ""                     # bez funkce se místo ní bere klub – ten už ve formátu je
    # {pm} = text přesně jako z kódu v Photo Mechanicu („brankář Jan Novák z Domácích“), jinak jen jméno
    if "{pm}" in t:
        from .databaze import odhad_jazyka
        pm_ok = osoba and getattr(osoba, "pm", "") and (not jazyk or odhad_jazyka(osoba.pm, "cs") == jazyk)
        t = t.replace("{pm}", osoba.pm if pm_ok else jmeno)
    for k, v in (("kod", getattr(osoba, "kod", "") if osoba else ""), ("jmeno", jmeno), ("popis", funkce), ("strana", osoba.strana if osoba else ""),
                 ("klub", osoba.klub if osoba else ""), ("cislo", osoba.cislo if osoba else "")):
        if not v:   # prázdný údaj vezme s sebou i spojku před ním („Jan Novák z {klub}“ → „Jan Novák“)
            t = re.sub(r"\s+(?:z|ze|zo|from|of|for|č\.|no\.|#|,|–|-)\s*\{" + k + r"\}", "", t, flags=re.I)
        t = t.replace("{" + k + "}", v or "")
    t = re.sub(r"\(\s*[,;]\s*", "(", t)
    t = re.sub(r"\s*[,;]\s*\)", ")", t)
    t = re.sub(r"\(\s*\)|\[\s*\]", "", t)
    t = re.sub(r"\s{2,}", " ", t).strip(" ,–-")
    return t


def chybejici_funkce(fmt, osoby, jazyk):
    """Jména osob, kterým v jazyce popisku chybí funkce, ačkoli ji formát jmen chce."""
    if "{popis}" not in normalizuj_format(fmt):
        return []
    return [o.jmeno for o in osoby if o is not None and not o.funkce(jazyk)]


def text_chybi_funkce(jmena, jazyk):
    return _("chybí funkce ({j}): {o}", j=jazyk.upper(), o=", ".join(jmena))


def vypln_dalsi(dalsi, nahrady, jmena_text=""):
    """Další pole (Headline…) smí obsahovat značky <DATUM>, <MESTO> i <JMENA> – vyplní se jako v popisku."""
    return {k: vypln_popisek(v, jmena_text, nahrady) if "%" in N_normalizuj(v) else v for k, v in (dalsi or {}).items()}


def N_normalizuj(v):
    from .nastaveni import normalizuj_znacky
    return normalizuj_znacky(str(v))


def _omez_vlakna():
    """Jedno jádro procesoru nechá volné – při popisování velké dávky Mac dál plynule reaguje."""
    import os
    try:
        cv2.setNumThreads(max(1, (os.cpu_count() or 2) - 1))
    except Exception:
        pass


def _velke_tvare_hlavni(subj):
    """Pojmenovaná tvář, která je velká (aspoň 60 % největší tváře na fotce), je vždy hlavní osoba – jinak
    by byla v Kontrole zeleně, ale do popisku by se nezapsala."""
    tvare = [s["b"][2] for s in subj if s.get("tvar") and s.get("b") and not s.get("ignorovat")]
    if not tvare:
        return
    nej = max(tvare)
    for s in subj:
        if s.get("osoba") and s.get("tvar") and s.get("b") and not s.get("ignorovat") and not s.get("hlavni") \
                and s["b"][2] >= 0.6 * nej:
            s["hlavni"] = True


def hlava_postavy(tvar, postava):
    """Leží střed tváře (x, y, w, h) v horní části postavy, tedy tam, kde má postava hlavu?"""
    tx, ty, tw, th = (float(v) for v in tvar[:4])
    x, y, w, h = (float(v) for v in postava[:4])
    cx, cy = tx + tw / 2, ty + th / 2
    lezi = w > h * 1.2                          # postava na šířku = hráč leží / padá: hlava je na boku, ne nahoře
    return x <= cx <= x + w and y <= cy <= y + h * (1.0 if lezi else 0.45)


def _vedle_stredu(tvar, postava):
    """Jak daleko je střed tváře od svislého středu postavy (v šířkách postavy)."""
    return abs(float(tvar[0]) + float(tvar[2]) / 2 - (float(postava[0]) + float(postava[2]) / 2)) / max(float(postava[2]), 1)


def oprav_prehozene_postavy(subjekty):
    """Dva hráči v souboji: větší tvář si při přiřazování vybírá první a může zabrat postavu souseda. Sousedova tvář pak
    zůstane bez postavy a skutečná postava prvního hráče bez tváře (v Kontrole navíc jako „neznámý“). Když tvář bez
    postavy sedí na zabranou postavu lépe a pro první tvář je volná jiná, postavy se vymění. Jindy se nic nemění."""
    for a in [s for s in subjekty if not s["postava"]]:
        ta = a["tvar"]["box"]
        moznosti = []
        for s in subjekty:
            if not s["postava"] or s["tvar"] is None or not hlava_postavy(ta, s["box"]):
                continue
            tb = s["tvar"]["box"]
            if ta[2] < 0.6 * tb[2] or _vedle_stredu(ta, s["box"]) >= _vedle_stredu(tb, s["box"]):
                continue                        # malá tvář = divák vzadu, postavu hráči v popředí nevezme
            moznosti += [(_vedle_stredu(tb, v["box"]), i, s) for i, v in enumerate(subjekty)
                         if v["postava"] and v["tvar"] is None and hlava_postavy(tb, v["box"])]
        if moznosti:
            _d, i, s = min(moznosti, key=lambda m: m[:2])
            subjekty[i]["tvar"], s["tvar"] = s["tvar"], a["tvar"]
            a["tvar"] = None
    subjekty[:] = [s for s in subjekty if s["postava"] or s["tvar"] is not None]


def serad_zleva(subj):
    """Subjekty zleva doprava podle středu tváře (rámeček „b“, poměrově 0–1). „x“ je střed odhadnuté postavy:
    u kraje snímku je oříznutá jen z jedné strany, takže velká tvář u okraje „ujela“ ke středu a menší
    soused vedle ní vyšel v popisku jako první. Starší záznamy bez rámečků se řadí podle „x“."""
    subj = list(subj)
    if subj and all(s.get("b") and len(s["b"]) >= 3 for s in subj):
        return sorted(subj, key=lambda s: (float(s["b"][0]) + float(s["b"][2]) / 2, s.get("x", 0)))
    return sorted(subj, key=lambda s: s.get("x", 0))


def _vzdalenost(a, b, strop=3):
    """Levenshteinova vzdálenost (přečtené písmeno navíc / chybějící / jiné)."""
    if abs(len(a) - len(b)) > strop:
        return strop + 1
    pred = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        akt = [i]
        for j, cb in enumerate(b, 1):
            akt.append(min(pred[j] + 1, akt[j - 1] + 1, pred[j - 1] + (ca != cb)))
        pred = akt
    return pred[-1]


def _najdi_prijmeni(slovo, mapa):
    """Příjmení ze zad dresu: přesně, nebo s jedním chybně přečteným písmenem (STRÁNSY = STRÁNSKÝ),
    u dlouhých jmen se dvěma. Jen když to jednoznačně ukazuje na jednoho hráče."""
    if slovo in mapa:
        return mapa[slovo]
    if len(slovo) < 5:
        return None
    tolerance = 2 if len(slovo) >= 9 else 1
    blizke = [k for k in mapa if abs(len(k) - len(slovo)) <= tolerance and _vzdalenost(slovo, k, tolerance) <= tolerance]
    return mapa[blizke[0]] if len(blizke) == 1 else None


def soubor_barev(nazev):
    """Barvy dresů naučené z fotek popisku."""
    return MEZIPAMET / f"barvy-{''.join(c for c in nazev if c.isalnum() or c in ' -_')[:80]}.json"


class Popisovac:
    """Připraví modely a galerie pro jednu akci a popisuje snímky."""

    def _dalsi_vyplnena(self, nahrady, jmena_text):
        return vypln_dalsi(self.akce.dalsi, nahrady, jmena_text)

    def __init__(self, akce: Akce, hlaseni=print, na_miste=False):
        _omez_vlakna()
        self.akce = akce
        self.na_miste = na_miste       # True = zapisovat přímo do fotek, bez kopií v hotovo
        n0 = nacti_nastaveni()
        self.pole = akce.pole()        # prázdné autor/copyright/zdroj doplní „Moje údaje“ z Nastavení
        for k, klic in (("autor", "MOJE_AUTOR"), ("prava", "MOJE_PRAVA"), ("zdroj", "MOJE_ZDROJ")):
            if not self.pole.get(k):
                self.pole[k] = str(n0.get(klic, "") or "")
        self.hlaseni = hlaseni
        self.n = nacti_nastaveni()
        self.db = Databaze()
        self.model = TvarovyModel()
        explicitni = nastaveni_explicitni()
        for k, v in self.model.prahy.items():      # prahy patří k modelu, nastaveni.txt je může přebít
            if k not in explicitni:
                self.n[k] = v
        if not nacti_naucene(self.model.id) and any(p.is_dir() for p in VYREZY_DIR().glob("*")):
            preindexuj(self.model, hlaseni)          # nový model: přepočítat naučené tváře z výřezů
        self.et = ExifTool()
        self.vystup = HOTOVO / akce.nazev
        self.vystup.mkdir(parents=True, exist_ok=True)

        # týmy a soupisky
        self.tymy = []   # [(klub, rgb)]
        for nazev, barva in akce.tymy:
            klub = self.db.najdi_klub(nazev)
            if not klub:
                hlaseni(_("Chybí soupiska pro tým „{t}“ (databaze/soupisky/{t}.csv)", t=nazev))
                continue
            rgb = dresy.barva_na_rgb(barva)
            if barva and rgb is None:
                hlaseni(_("Neznám barvu „{b}“ – zadej např. bílá, červená nebo #RRGGBB", b=barva))
            self.tymy.append((klub, rgb))
        # barvy dresů naučené z fotek této akce (doplní / opraví zadané barvy)
        self._barvy_soubor = soubor_barev(akce.nazev)
        try:
            self.vzorky_barev = {k: [tuple(v) for v in vz] for k, vz in
                                 json.loads(self._barvy_soubor.read_text(encoding="utf-8")).items()}
        except Exception:
            self.vzorky_barev = {}
        self._barvy_hlaseny = set()
        if akce.cisla_dresu and not dresy.DOSTUPNE:
            hlaseni(_("{c} Rozpoznávám jen tváře.", c=dresy.CHYBA))

        # kandidáti na rozpoznání tváří
        self._sestav_galerii(akce, {k for k, _ in self.tymy}, hlaseni)

    def _sestav_galerii(self, akce, kluby, hlaseni=print):
        """Galerie tváří (fotky tváře + naučené z popsaných fotek) a „tohle není on“ pro rozpoznávání.
        Používá ji i Kontrola, když fotku otevře znovu (mezitím přibyly fotky a naučené tváře)."""
        vse = any(normalizuj(s) in ("vše", "vse", "všechny", "vsechny", "*") for s in akce.skupiny)
        skup = {normalizuj(s) for s in akce.skupiny}
        ref, self.problemy = self.db.reference_embeddingy(self.model, hlaseni)
        self.naucene = nacti_naucene()
        from .samouceni import otisky as _samo_otisky
        samo = _samo_otisky(self.model)            # tváře, které se program naučil sám z velmi jistých shod (2.9.1)
        self.galerie, self.minus, self.slabe_fotky = {}, {}, {}
        # Porovnává se se VŠEMI lidmi v databázi. Skupiny a kluby akce jen určují, koho program čeká:
        # člověka mimo ně (např. politik na fotbale) zapíše jen při velmi jisté shodě, jinak ho navrhne ke kontrole.
        self.v_akci = set()
        for k, o in self.db.osoby.items():
            if vse or normalizuj(o.skupina) in skup or o.klub in kluby:
                self.v_akci.add(k)
            casti = []
            if k in ref:
                casti.append(ref[k])
            nau = self.naucene.get(k)
            if nau and nau.get("plus"):
                casti.append(np.stack(nau["plus"]))
            if k in samo and (not casti or samo[k].shape[1] == casti[0].shape[1]):
                casti.append(samo[k])
            if casti:
                g = np.concatenate(casti)
                # nepovedená fotka (zátylek, rozmazaná) by z osoby udělala „magnet“ na všechny zátylky a loga
                dobre = [i for i in range(len(g)) if not self.model.je_sum(g[i])]
                if len(dobre) < len(g):
                    self.slabe_fotky[k] = len(g) - len(dobre)
                if dobre:
                    self.galerie[k] = g[dobre]
            if nau and nau.get("minus"):
                self.minus[k] = np.stack(nau["minus"])
        if self.slabe_fotky:
            hlaseni(_("Nepovedené fotky tváře (zátylek, rozmazané) se nepoužijí: {s}",
                      s=", ".join(f"{self.db.osoby[k].jmeno} ({n})" for k, n in sorted(self.slabe_fotky.items()) if k in self.db.osoby)))
        hlaseni(_("Připraveno: {n} osob s tváří", n=len(self.galerie))
                + (_(", {n} hráčů na soupiskách", n=sum(len(self.db.soupisky[k]) for k, _b in self.tymy)) if self.tymy else ""))

    def zavri(self):
        self.et.zavri()
        self._uloz_otisky()
        if _TVARE_ZAPSANO[0]:
            _TVARE_ZAPSANO[0] = 0
            uklid_tvari()
        if C.ZAPSANO[0]:
            C.ZAPSANO[0] = 0
            uklid_tvari(C.MAX_DISK, C.slozka())

    # ------------------------------------------------------------ mezipaměť: soubor → otisk obrazu
    # Už popsanou fotku pozná program podle názvu, velikosti a času změny bez otevření (rychlé opakované načtení
    # složky). Jakákoli změna souboru (třeba úprava popisku v Photo Mechanicu) znamená nové přečtení – jako dřív.
    _OTISKY = MEZIPAMET / "otisky_souboru.json"
    MAX_OTISKU = 50000

    def _otisky(self):
        if getattr(self, "_otisky_mapa", None) is None:
            try:
                self._otisky_mapa = json.loads(self._OTISKY.read_text(encoding="utf-8"))
                if not isinstance(self._otisky_mapa, dict):
                    self._otisky_mapa = {}
            except Exception:
                self._otisky_mapa = {}
            self._otisky_zmena = False
        return self._otisky_mapa

    @staticmethod
    def _stopa(soubor):
        st = soubor.stat()
        return [st.st_size, st.st_mtime_ns]

    def _zapamatuj_otisk(self, soubor, otisk):
        try:
            self._otisky()[str(soubor)] = self._stopa(soubor) + [otisk]
            self._otisky_zmena = True
        except OSError:
            pass

    def _uloz_otisky(self):
        if not getattr(self, "_otisky_zmena", False):
            return
        m = self._otisky_mapa
        if len(m) > self.MAX_OTISKU:                       # nejstarší pryč (pořadí vložení)
            m = dict(list(m.items())[-self.MAX_OTISKU:])
        try:
            MEZIPAMET.mkdir(parents=True, exist_ok=True)
            tmp = self._OTISKY.with_suffix(".tmp")
            tmp.write_text(json.dumps(m, separators=(",", ":")), encoding="utf-8")
            tmp.replace(self._OTISKY)
            self._otisky_zmena = False
        except OSError:
            pass

    def _otisk_souboru(self, p):
        """Otisk obrazu souboru – z mezipaměti (stejná velikost a čas změny), jinak se spočítá."""
        try:
            st = self._stopa(p)
            z = self._otisky().get(str(p))
            if z and z[:2] == st:
                return z[2]
            img = self.nacti_obraz(p)
            if img is None:
                return None
            o = otisk_obrazu(img)
            self._otisky()[str(p)] = st + [o]
            self._otisky_zmena = True
            return o
        except OSError:
            return None

    def _podobny_zaznam(self, subj, datum=""):
        """Fotka znovu uložená jinde (export z PM, jiná komprese, zmenšenina) má jiný otisk obrazu. Najde se
        záznam se stejnými tvářemi na stejných místech, který prošel Kontrolou – jeho rozhodnutí platí dál."""
        tv = [s for s in subj if s.get("e")]
        if not tv:
            return None, {}
        if getattr(self, "_index_rucnich", None) is None:
            self._index_rucnich = []
            for zp in ZAZNAMY.glob("*.json") if ZAZNAMY.exists() else []:
                try:
                    z = json.loads(zp.read_text(encoding="utf-8"))
                except Exception:
                    continue
                if z.get("m", "sface-2021dec") != self.model.id:
                    continue
                if not (any(x.get("rucne") for x in z.get("subjekty", [])) or z.get("slova_rucne") or z.get("slova_bez")):
                    continue
                rt = [(i, x) for i, x in enumerate(z.get("subjekty", [])) if x.get("e") and x.get("b")]
                if not rt:
                    continue
                try:
                    E = np.stack([np.asarray(emb_dekod(x["e"]), np.float32) for _i, x in rt])
                except Exception:
                    continue
                self._index_rucnich.append((z, rt, E))
        E_ted = np.stack([np.asarray(emb_dekod(s["e"]), np.float32) for s in tv])
        nej, nej_par = None, {}
        for z, rt, E in self._index_rucnich:
            if abs(len(rt) - len(tv)) > max(1, len(rt) // 5):
                continue
            if datum and z.get("datum") and z["datum"] != datum:
                continue                         # jiný snímek série (jiný čas pořízení), ne kopie téže fotky
            sim = E_ted @ E.T
            par = {}
            for a in range(len(tv)):
                ca = (tv[a]["b"][0] + tv[a]["b"][2] / 2, tv[a]["b"][1] + tv[a]["b"][3] / 2)
                kand = []
                for b in range(len(rt)):
                    x = rt[b][1]["b"]
                    d = max(abs(ca[0] - (x[0] + x[2] / 2)), abs(ca[1] - (x[1] + x[3] / 2)))
                    # oříznutí / zmenšení posune zarovnání tváře a otisk se změní víc (0,75–0,9):
                    # tvář na skoro stejném místě stačí podobná, tvář o kus dál musí být téměř stejná
                    # (celý záznam musí navíc sedět z 80 % – jde o tutéž scénu, ne jen o člověka na stejném místě)
                    if (sim[a, b] >= 0.9 and d <= 0.03) or (sim[a, b] >= 0.7 and d <= 0.015) \
                            or (sim[a, b] >= 0.5 and d <= 0.008):
                        kand.append((sim[a, b], b))
                kand = [kb for kb in sorted(kand, reverse=True) if kb[1] not in par.values()]
                if kand:
                    par[a] = kand[0][1]
            if len(par) >= max(1, int(np.ceil(0.8 * len(rt)))) and len(par) > len(nej_par):
                nej, nej_par = z, {id(tv[a]): rt[b][1] for a, b in par.items()}
        return nej, nej_par

    def _cil(self, soubor):
        return soubor if self.na_miste else self.vystup / soubor.name

    def _uz_zapsana(self, zaznam, cil):
        return bool(zaznam) and not zaznam.get("nanecisto") and zaznam.get("cesta") == str(cil) \
            and (self.na_miste or cil.exists())

    def lze_preskocit(self, soubor, znovu=False):
        """Fotka je už popsaná a od té doby se nezměnila → přeskočí se, aniž by se otevírala."""
        if znovu:
            return False
        z = self._otisky().get(str(soubor))
        try:
            if not z or self._stopa(soubor) != z[:2]:
                return False
            zaznam = json.loads((ZAZNAMY / f"{z[2]}.json").read_text(encoding="utf-8"))
        except Exception:
            return False
        return self._uz_zapsana(zaznam, self._cil(soubor))

    def _bez_dekodovani(self, soubor):
        """(otisk, tváře, rozměr) pro fotku, která se od posledního rozpoznání nezměnila (velikost a čas změny
        jako v mezipaměti otisků) a jejíž tváře i otisky jsou v mezipaměti – pak není potřeba ji dekódovat.
        Jinak (None, None, None). U zápasu musí být v mezipaměti i přečtené dresy; kdyby některý výřez chyběl,
        dekóduje se fotka až kvůli němu (Cteni.obraz)."""
        try:
            z = self._otisky().get(str(soubor))
            if not z or self._stopa(soubor) != z[:2]:
                return None, None, None
            if self.tymy and dresy.DOSTUPNE and not C.Cteni(z[2]):
                return None, None, None
            r = nacti_tvare(z[2], None, self.model.podpis())
        except Exception:
            return None, None, None
        if r is None or not tvare_kompletni(r[0]):
            return None, None, None
        return z[2], r[0], r[1]

    @staticmethod
    def nacti_obraz(soubor):
        return cv2.imread(str(soubor), cv2.IMREAD_REDUCED_COLOR_2)

    # ------------------------------------------------------------ rozpoznání
    def rozpoznej_tvar(self, emb, prisneji=0.0):
        """-> (klíč osoby | None, úroveň 'jista'/'mozna'/None, skóre)
        prisneji: o kolik zvýšit prahy (malá tvář, dav lidí)."""
        self.posledni_odstup = 0.0               # náskok před druhým kandidátem (samoučení, 2.9.1)
        if not self.galerie:
            return None, None, 0.0
        skore = sorted(zip(self._podobnosti(emb), self.galerie), reverse=True)
        # „tohle není on“: když je tvář blíž zapamatovanému omylu než fotkám toho člověka, kandidát vypadává
        # (dřív ho program navrhl znovu jako „možná X“) a bere se další v pořadí
        platne = [(sk, k) for sk, k in skore if not (k in self.minus and float(np.max(self.minus[k] @ emb)) > sk)]
        if not platne:
            return None, None, skore[0][0]
        # audit 7 L: přísnější práh pro lidi mimo akci platí i pro pořadí – hokejista podobný o 0,03 víc
        # nesmí na fotbale „zastínit“ hráče akce (program pak navrhoval hokejistu). Odstup se dál měří
        # od nejbližšího jiného člověka bez úlevy – jistá shoda tím nevznikne snáz než dřív.
        navic = self.n["NAVIC_MIMO_AKCI"]
        s1, k1 = max(platne, key=lambda x: x[0] - (0 if x[1] in self.v_akci else navic))
        s2 = max((sk for sk, k in platne if k != k1), default=-1)
        self.posledni_odstup = s1 - s2
        mimo = 0 if k1 in self.v_akci else navic
        mozna = self.n["MOZNA_SHODA"] + prisneji + mimo          # politik na hokeji jen při opravdu velké podobnosti
        prah = self.n["JISTA_SHODA"] + mimo + prisneji
        if s1 >= prah and s1 - s2 >= self.n["ODSTUP"]:
            return k1, "jista", s1
        if s1 >= mozna:
            return k1, "mozna", s1
        return None, None, s1

    # „velmi jistá“ shoda (2.9.1): o tolik víc než jistá. Změřeno na 1600 lidech: z takových shod se program
    # nenaučil ani jednu cizí tvář, z obyčejných jistých ano.
    VELMI_JISTA_NAVIC = 0.10
    VELMI_ODSTUP_NAVIC = 0.07

    def velmi_jista(self, klic, skore, prisneji=0.0):
        """Platí pro poslední volání rozpoznej_tvar, které vrátilo „jista“."""
        mimo = 0 if klic in self.v_akci else self.n["NAVIC_MIMO_AKCI"]
        return (skore >= self.n["JISTA_SHODA"] + self.VELMI_JISTA_NAVIC + mimo + prisneji
                and getattr(self, "posledni_odstup", 0.0) >= self.n["ODSTUP"] + self.VELMI_ODSTUP_NAVIC)

    # rozpor tváře a čísla dresu (2.9.1)
    def _tvar_proti_cislu(self, emb, fk, sk, ck):
        """Číslo dresu patří ck, ale tvář se podobá fk. Hlásí se jen skutečný rozpor: tvář je fk zřetelně blíž než
        fotkám ck; když ck žádnou fotku tváře nemá, jen u člověka z této akce (jinak by náhodná podoba
        s někým z 1600 lidí posílala do Kontroly každého hráče bez fotek)."""
        g = self.galerie.get(ck)
        if g is None:
            return fk in self.v_akci
        return sk - podobnost(emb, g) >= self.n["ODSTUP"]

    # rozmazaní lidé v pozadí (2.9.1): změřeno na hokeji – diváci za sklem mají ostrost většinou do 0,125 a nejvýš
    # 0,6 ostrosti hráče, na kterého se ostřilo; žádný hráč, kterého fotograf určil, neměl ostrost pod 0,13
    POZADI_OSTROST = 0.126
    POZADI_POMER = 0.60
    POZADI_MIN_TVAR = 30       # px v polovičním rozlišení; u menších tváří ostrost nic neříká

    def _rozmazane_pozadi(self, subjekty):
        """Zápas: neznámá rozmazaná tvář vedle ostrého poznaného hráče je divák – není hlavní a nejde do Kontroly
        (dá se na ni dál kliknout). Jen u akcí s týmy: na jevišti nebo na tiskovce může být neostrý člověk vzadu
        důležitý. Tvář, kterou program aspoň tuší („možná X“), i hráč s přečteným číslem se hlásí dál."""
        if not self.tymy:
            return
        if not any(s["osoba"] and s["hlavni"] and s["typ"] == "tvar" for s in subjekty):
            return
        ostre = [s["tvar"].get("ostrost") or 0.0 for s in subjekty
                 if s["hlavni"] and s["tvar"] is not None and (s["osoba"] or s["navrh"])]
        strop = min(self.POZADI_OSTROST, self.POZADI_POMER * max(ostre))
        for s in subjekty:
            t = s["tvar"]
            if t is None or not s["hlavni"] or s["osoba"] or s["navrh"] or s["cislo"] or s.get("_duvod"):
                continue
            os_t = t.get("ostrost")
            if os_t is not None and t["box"][2] >= self.POZADI_MIN_TVAR and os_t <= strop:
                s["hlavni"], s["problem"] = False, ""

    def _index_galerie(self):
        """Všechny fotky galerie v jedné matici (jedno násobení místo smyčky přes 1300 lidí). Sestaví se znovu,
        když se galerie vymění nebo změní (jiný slovník, jiné matice u lidí)."""
        g = self.galerie
        ix = getattr(self, "_gix", None)
        if ix is not None and ix["g"] is g and len(ix["pole"]) == len(g) \
                and all(g.get(k) is a for k, a in zip(ix["klice"], ix["pole"])):
            return ix
        klice, pole = list(g), list(g.values())
        delky = np.array([len(a) for a in pole], np.int64)
        dim = {a.shape[1] if getattr(a, "ndim", 0) == 2 else -1 for a in pole if len(a)}
        ix = {"g": g, "klice": klice, "pole": pole, "M": None}
        if len(dim) == 1 and min(delky, default=0) > 0 and all(getattr(a, "dtype", None) == np.float32 for a in pole):
            ix["M"] = np.ascontiguousarray(np.concatenate(pole).astype(np.float32, copy=False))
            ix["seg"] = np.repeat(np.arange(len(pole)), delky)
            ix["zac"] = np.concatenate([[0], np.cumsum(delky)[:-1]]).astype(np.int64)
            ix["delky"] = delky
            ix["k"] = np.where(delky < 4, 1, np.where(delky < 8, 2, 3))
        self._gix = ix
        return ix

    def _podobnosti(self, emb):
        """[podobnost(emb, galerie[k]) pro k v pořadí galerie] – stejná čísla jako tvare.podobnost (průměr
        1–3 nejlepších shod podle počtu fotek), jen spočítaná naráz pro celou galerii."""
        ix = self._index_galerie()
        emb = np.asarray(emb)
        if ix["M"] is None or ix["M"].shape[1] != emb.shape[0] or emb.dtype != ix["M"].dtype:
            return [podobnost(emb, g) for g in ix["pole"]]
        sims = ix["M"] @ emb
        # v každém člověku sestupně: nejlepší, druhá, třetí shoda
        por = np.lexsort((-sims, ix["seg"]))
        s = sims[por]
        zac, k = ix["zac"], ix["k"]
        a1 = s[zac]
        a2 = s[np.minimum(zac + 1, len(s) - 1)]
        a3 = s[np.minimum(zac + 2, len(s) - 1)]
        # průměr jako np.mean vzestupně seřazených (float32): ((3. + 2.) + 1.) / 3
        vys = np.where(k == 1, a1, np.where(k == 2, (a2 + a1) / np.float32(2), ((a3 + a2) + a1) / np.float32(3)))
        return [float(v) for v in vys]

    # ------------------------------------------------------------ barvy dresů
    MIN_VZORKU = 3          # od kolika jistých hráčů se barva týmu bere z fotek
    PREBIT_VZORKU = 5       # od kolika vzorků naučená barva přebije špatně zadanou

    def barvy_tymu(self):
        """[(klub, rgb)] – zadaná barva, naučená z fotek, nebo naučená místo zjevně špatně zadané."""
        out = []
        for klub, zadana in self.tymy:
            vz = self.vzorky_barev.get(klub, [])
            naucena = dresy.stredni_barva(vz) if len(vz) >= self.MIN_VZORKU else None
            barva = zadana
            if naucena is not None:
                if zadana is None:
                    barva = naucena
                    self._ohlas_barvu(klub, naucena, None)
                elif len(vz) >= self.PREBIT_VZORKU and dresy.vzdalenost(zadana, naucena) > 35:
                    barva = naucena
                    self._ohlas_barvu(klub, naucena, zadana)
            out.append((klub, barva))
        return out

    def _ohlas_barvu(self, klub, rgb, zadana):
        if klub in self._barvy_hlaseny:
            return
        self._barvy_hlaseny.add(klub)
        if zadana is None:
            self.hlaseni(_("{k}: barvu dresu jsem poznal z fotek – {b} ({h}).", k=klub,
                           b=dresy.nejblizsi_nazev(rgb), h=dresy.rgb_na_hex(rgb)))
        else:
            self.hlaseni(_("{k}: hráči mají na fotkách jinou barvu, než je zadaná – používám {b} ({h}).", k=klub,
                           b=dresy.nejblizsi_nazev(rgb), h=dresy.rgb_na_hex(rgb)))

    def uc_barvu(self, klub, rgb):
        if rgb is None or klub not in {k for k, _b in self.tymy}:
            return
        vz = self.vzorky_barev.setdefault(klub, [])
        vz.append(tuple(int(v) for v in rgb))
        del vz[:-40]
        try:
            self._barvy_soubor.parent.mkdir(parents=True, exist_ok=True)
            self._barvy_soubor.write_text(json.dumps(self.vzorky_barev), encoding="utf-8")
        except OSError:
            pass

    def _prijmeni_tymu(self):
        """{PŘÍJMENÍ bez diakritiky: [(klub, klíč osoby)]} pro hráče týmů akce – čtení jmen ze zad dresu."""
        if getattr(self, "_prijmeni", None) is None:
            from .kody import bez_diakritiky
            self._prijmeni = {}
            for klub, _b in self.tymy:
                for _c, j, _p in self.db.soupisky.get(klub, []):
                    slova = [w for w in j.split() if w.lower().strip(".") not in ("ml", "st", "jr", "sr")]
                    if len(slova) >= 2 and len(slova[-1]) >= 4:
                        self._prijmeni.setdefault(bez_diakritiky(slova[-1]).upper(), []).append((klub, normalizuj(j)))
        return self._prijmeni

    def _tym_vylucenim(self, rgb):
        """Dva týmy, barvu známe jen u jednoho a dres má úplně jinou barvu -> je to ten druhý tým."""
        if rgb is None or len(self.tymy) != 2:
            return None
        barvy = self.barvy_tymu()
        zname = [(k, c) for k, c in barvy if c is not None]
        if len(zname) != 1:
            return None
        k, c = zname[0]
        if dresy.vzdalenost(rgb, c) > 55:
            return next(kk for kk, _ in barvy if kk != k)
        return None

    def rozpoznej_cislo(self, img, box):
        """-> (klíč osoby | None, číslo | None, důvod problému[, zdroj, surové texty OCR])"""
        r = self.rozpoznej_dres(img, box)
        return r[0], r[1], r[2]

    def _cteni_pro(self, img):
        """Mezipaměť čtení právě zpracovávané fotky (nastavuje zpracuj); jinak prázdná, která se neukládá."""
        ct = getattr(self, "_cteni", None)
        return ct if ct is not None else C.Cteni("", crc=-1, obraz=img)

    @staticmethod
    def _barva(ct, box):
        """Barva dresu (stejný výřez = stejná barva)."""
        v = ct.cti(["barva"] + [float(q) for q in box], lambda: dresy.barva_dresu(ct.obraz(), box))
        return tuple(v) if v is not None else None

    def rozpoznej_dres(self, img, box, natocit=False, cely=False):
        """Číslo dresu, případně příjmení na zádech. -> (klíč | None, číslo | None, důvod, zdroj, texty OCR)
        cely=True: čte se celý zadaný rámeček (okolí tváře), ne jen horní část postavy."""
        x, y, w, h = box
        ct = self._cteni_pro(img)
        H, W = img.shape[:2] if img is not None else self._rozmer
        if cely:
            x0, y0, x1, y1 = max(0, int(x)), max(0, int(y)), min(W, int(x + w)), min(H, int(y + h))
        else:
            x0, y0 = max(0, int(x - w * 0.05)), max(0, int(y))
            x1, y1 = min(W, int(x + w * 1.05)), min(H, int(y + h * 0.8))
        if x1 - x0 < 8 or y1 - y0 < 8:
            return None, None, "", "", []
        # natočené čtení jen u hráče s tváří (padá, leží) – u postavy bez tváře by přidalo jen falešná čísla
        cteni = dresy.precti_dres_natocene if natocit else dresy.precti_dres
        jist = self.n["JISTOTA_CISLA"]
        r = ct.cti(["dres", x0, y0, x1, y1, bool(natocit), float(jist)], lambda: cteni(ct.obraz()[y0:y1, x0:x1], jist))
        cisla, texty = r["cisla"], r["texty"][:15]
        if not cisla and not r["slova"]:
            return None, None, "", "", texty
        rgb = self._barva(ct, box)
        tym = dresy.urci_tym(rgb, self.barvy_tymu()) or self._tym_vylucenim(rgb)
        nejasne = None
        for cislo, _sk in cisla:
            kluby = [k for k, _ in self.tymy if any(c == cislo for c, _, _ in self.db.soupisky[k])]
            if len(kluby) == 1 and cislo == cisla[0][0]:
                self.uc_barvu(kluby[0], rgb)      # číslo má jen jeden tým = jistý vzorek barvy dresu
            if tym and tym in kluby:
                kluby = [tym]
            if len(kluby) == 1:
                jm = next(j for c, j, _ in self.db.soupisky[kluby[0]] if c == cislo)
                return normalizuj(jm), cislo, "", _("číslo {c}", c=cislo), texty
            if len(kluby) > 1 and nejasne is None:
                nejasne = cislo
        # příjmení na zádech dresu (NOVÁK, SVOBODA…)
        from .kody import bez_diakritiky
        mapa = self._prijmeni_tymu()
        for slovo, _j in r["slova"]:
            kand = _najdi_prijmeni(bez_diakritiky(slovo).upper(), mapa) if len(slovo) >= 4 else None
            if not kand:
                continue
            if tym:
                kand = [kk for kk in kand if kk[0] == tym] or kand
            if len({kk[1] for kk in kand}) == 1:
                if len(kand) == 1:
                    self.uc_barvu(kand[0][0], rgb)
                return kand[0][1], (nejasne or ""), "", _("jméno na dresu"), texty
        if nejasne:
            return None, nejasne, _("číslo {c} mají oba týmy, nepoznal jsem barvu dresu", c=nejasne), "", texty
        return None, (cisla[0][0] if cisla else None), "", "", texty

    @staticmethod
    def _okoli_tvare(t, jine, W, H):
        """Oblast kolem tváře pro číslo ležícího / padajícího hráče (vlevo, vpravo i pod hlavou).
        Když v ní je jiná tvář, nečte se nic – číslo by mohlo patřit sousedovi."""
        tx, ty, tw, th = t
        x0, y0 = max(0.0, tx - 2.5 * tw), max(0.0, ty - 0.5 * th)
        x1, y1 = min(float(W), tx + 3.5 * tw), min(float(H), ty + 3.0 * th)
        if x1 - x0 < 8 or y1 - y0 < 8:
            return None
        for jx, jy, jw, jh in jine:
            cx, cy = jx + jw / 2, jy + jh / 2
            if x0 <= cx <= x1 and y0 <= cy <= y1:
                return None
        return (x0, y0, x1 - x0, y1 - y0)

    MALA_TVAR = 70          # px (v obrázku pro rozpoznání): menší tváře se rozpoznávají přísněji
    DAV = 12                # od kolika tváří je to dav (fanoušci) – přísnější rozpoznání

    PUBLIKUM_HLAVNICH = 4   # u publika se zkusí poznat jen pár největších tváří (výrazný člověk v popředí)

    PUBLIKUM_DOMINANTNI = 2.0      # tvář aspoň 2× větší než běžná tvář v davu = hlavní osoba, ne publikum

    def _publikum_od(self):
        try:
            return max(0, int(float(self.n.get("PUBLIKUM_OD", 20))))
        except (TypeError, ValueError):
            return 20

    PUBLIKUM_ODSTUP = 1.6          # … a zároveň aspoň 1,6× větší než 4. největší tvář (hlediště v perspektivě má víc velkých tváří vpředu)

    @classmethod
    def je_publikum(cls, sirky):
        """Hodně tváří: je to publikum, nebo hráč / řečník v popředí před plnou tribunou?
        Hlavní osoby vyčnívají – jedna až tři tváře výrazně větší než všechny ostatní. V hledišti
        focném zepředu nebo šikmo jsou ale tváře v první řadě taky velké (perspektiva): tam jsou
        velké hned čtyři a víc, takže to zůstane publikum."""
        s = sorted(sirky)
        if not s:
            return False
        vycniva = s[-1] >= cls.PUBLIKUM_DOMINANTNI * s[len(s) // 2] and s[-1] >= cls.PUBLIKUM_ODSTUP * s[-min(4, len(s))]
        return not vycniva

    @staticmethod
    def je_hlediste(sirky):
        """Šikmo focené hlediště, kde divák nejblíž u fotoaparátu vyčnívá: velikosti tváří ubývají plynule
        (první je před čtvrtou méně, než čtvrtá před běžnou tváří). Řečník nebo herec před sálem má za sebou
        naopak skok a dav podobně velkých tváří."""
        s = sorted(sirky)
        if not s:
            return False
        ctvrta = s[-min(4, len(s))]
        return s[-1] * s[len(s) // 2] < ctvrta * ctvrta

    def _publikum(self, img, tvare):
        """Fotka publika (fanoušci, sál): žádné dresy ani neznámé osoby, nic ke kontrole.
        Jméno dostane jen výrazná tvář v popředí, kterou program pozná jistě."""
        H, W = img.shape[:2]
        out = []
        for t in sorted(tvare, key=lambda t: -t["box"][2])[:self.PUBLIKUM_HLAVNICH]:
            tx, ty, tw, th = t["box"]
            if not t.get("overeno", True) or tw < max(self.n["MIN_TVAR"], 0.04) * W:
                continue
            if self.model.dopln_otisk(img, t).get("emb") is None or self.model.je_sum(t["emb"]):
                continue
            fk, uroven, sk = self.rozpoznej_tvar(t["emb"], self._prisneji(t, True))
            if uroven != "jista":
                continue
            bx0, by0 = max(0.0, tx - tw * 1.5), max(0.0, ty)
            out.append({"box": (bx0, by0, min(W, tx + tw * 2.5) - bx0, min(H, ty + th * 6) - by0), "postava": False,
                        "tvar": t, "hlavni": True, "osoba": fk, "zdroj": _("tvář"), "typ": "tvar", "navrh": None,
                        "problem": "", "cislo": "", "ocr": [], "skore": round(sk, 3), "_uroven": uroven})
        return out

    def pro_vlakno(self, model):
        """Kopie pro čtení dresů předem na pozadí: vlastní model a stav, nic se neučí ani nehlásí."""
        import copy
        q = copy.copy(self)
        q.model, q._predane_tvare, q._cteni = model, None, None
        q.hlaseni = lambda *_a: None
        q.uc_barvu = lambda *_a: None
        q._barvy_hlaseny = set()
        return q

    def cti_dresy_predem(self, img, otisk, tvare):
        """Na pozadí (kopie z pro_vlakno): přečte z fotky totéž, co za chvíli bude potřebovat zpracuj(), a uloží to
        do mezipaměti čtení. Projde se celé rozpoznání, takže se čtou právě ty dresy, které se číst mají; jeho
        výsledek se zahodí – jména určuje jen zpracuj(). Co by chybělo, přečte si zpracuj() samo."""
        if not (self.tymy and dresy.DOSTUPNE) or dresy.PREDEM["vypnuto"] or dresy.STAV["vypnuto"]:
            return
        dresy.na_pozadi(True)
        try:
            self._cteni = C.Cteni(otisk, crc_obrazu(img), img)
            self.analyzuj(img, tvare)
            self._cteni.uloz()
        finally:
            self._cteni = None
            dresy.na_pozadi(False)

    def tvare_fotky(self, img, otisk=None, model=None, ulozit=True):
        """Tváře fotky: dict(box, skore, overeno, _f, pohled[, emb]) jako model.najdi(img, bez_otisku=True),
        u fotky, která není publikum, rovnou s otisky. Z mezipaměti, jinak se spočítají a uloží.
        model: vlastní instance modelu pro vlákno na pozadí (detektor OpenCV se mezi vlákny sdílet nesmí)."""
        model = model or self.model
        otisk = otisk or otisk_obrazu(img)
        try:
            podpis = model.podpis()
        except Exception:
            podpis = None                     # podvržený model (testy) – bez mezipaměti
        crc = crc_obrazu(img)
        if podpis is not None:
            tv = nacti_tvare(otisk, img.shape, podpis, crc)
            if tv is not None:
                return tv
        tvare = model.najdi(img, bez_otisku=True)
        lim = self._publikum_od()
        if not (lim and len(tvare) >= lim and self.je_publikum([t["box"][2] for t in tvare])):
            for t in tvare:                   # publikum: otisky jen pár největších tváří, až v _publikum
                model.dopln_otisk(img, t)
        if podpis is not None and ulozit:
            uloz_tvare(otisk, img.shape, podpis, crc, tvare)
        return tvare

    def analyzuj(self, img, tvare=None, rozmer=None):
        """tvare: nálezy z mezipaměti (tvare_fotky). img=None jen s kompletními tvářemi a bez čtení dresů –
        pak rozmer=(H, W)."""
        if tvare is None and img is None and getattr(self, "_predane_tvare", None):
            tvare, rozmer = self._predane_tvare
        H, W = img.shape[:2] if img is not None else rozmer[:2]
        # otisky až po rozhodnutí o publiku: u plné tribuny se rozpoznává jen pár největších tváří (36 tváří: 1,8 -> 0,6 s)
        if tvare is None:
            tvare = self.tvare_fotky(img)
        self.posledni_publikum = False
        lim = self._publikum_od()
        asi_hlediste = False
        if lim and len(tvare) >= lim:
            # publikum = hodně tváří podobné velikosti; hráč / řečník v popředí před plnou tribunou
            # (tvář výrazně větší než ostatní) se popisuje normálně – včetně čísel dresů
            if self.je_publikum([t["box"][2] for t in tvare]):
                self.posledni_publikum = True
                return self._publikum(img, tvare)
            # u zápasu ne: hráči různě daleko před tribunou vypadají velikostmi stejně jako hlediště
            asi_hlediste = not self.tymy and self.je_hlediste([t["box"][2] for t in tvare])
        dav = len(tvare) >= self.DAV
        tvare = [t for t in tvare if self.model.dopln_otisk(img, t).get("emb") is not None]
        # otisk jako zátylek / logo / rozmazaná plocha = není to tvář, kterou jde rozpoznat (neukazuje se ani jako neznámý)
        tvare = [t for t in tvare if not self.model.je_sum(t["emb"])]
        # nález, který neprošel ověřením (ucho, ruka, logo), se bere jen když ho program bezpečně pozná – i s rezervou
        tvare = [t for t in tvare if t.get("overeno", True)
                 or self.rozpoznej_tvar(t["emb"], self._prisneji(t, dav) + self.SLABY_PRISNEJI)[1] == "jista"]
        ct = self._cteni_pro(img)
        self._rozmer = (H, W)
        postavy = []
        if self.tymy and dresy.DOSTUPNE:
            postavy = [tuple(b) for b in ct.cti(["postavy"], lambda: [tuple(float(q) for q in b) for b in dresy.najdi_postavy(ct.obraz())])]
        subjekty = [{"box": b, "postava": True, "tvar": None} for b in postavy]
        # přiřaď tváře k postavám – k té, jejíž střed je tváři nejblíž (u překrývajících se hráčů)
        for t in sorted(tvare, key=lambda t: -t["box"][2]):
            tx, ty, tw, th = t["box"]
            cx, cy = tx + tw / 2, ty + th / 2
            nej, nej_d = None, None
            for s in subjekty:
                x, y, w, h = s["box"]
                lezi = w > h * 1.2                  # postava na šířku = hráč leží / padá: hlava je na boku, ne nahoře
                if s["postava"] and s["tvar"] is None and x <= cx <= x + w and y <= cy <= y + h * (1.0 if lezi else 0.45):
                    d = abs(cx - (x + w / 2)) / max(w, 1)
                    if nej is None or d < nej_d:
                        nej, nej_d = s, d
            if nej:
                nej["tvar"] = t
            else:
                # odhad postavy pod tváří, oříznutý na snímek (velký detail tváře nesmí „přerůst“ ostatní)
                bx0, by0 = max(0.0, tx - tw * 1.5), max(0.0, ty)
                subjekty.append({"box": (bx0, by0, min(W, tx + tw * 2.5) - bx0, min(H, ty + th * 6) - by0),
                                 "postava": False, "tvar": t})
        oprav_prehozene_postavy(subjekty)
        if not subjekty:
            return []
        # hlavní osoby podle velikosti
        # u samotné tváře se bere odhad postavy z velikosti tváře – oříznutý rámeček u kraje snímku
        # by velkou tvář v popředí „zmenšil“ na úroveň lidí v pozadí
        velikost = lambda s: s["box"][3] if s["postava"] else s["tvar"]["box"][3] * 6
        maxv = max(velikost(s) for s in subjekty)
        for s in subjekty:
            s["hlavni"] = velikost(s) >= self.n["RELATIVNI_VELIKOST"] * maxv
            if not s["postava"] and s["tvar"]["box"][2] < self.n["MIN_TVAR"] * W:
                s["hlavni"] = False
        # identita
        cist_dresy = bool(self.tymy) and dresy.DOSTUPNE and bool(self.akce.cisla_dresu)
        for s in subjekty:
            s.update(osoba=None, zdroj="", typ="", navrh=None, problem="", cislo="", ocr=[])
            fk, uroven, sk = (None, None, 0.0)
            if s["tvar"] is not None:
                s["_pp"] = self._prisneji(s["tvar"], dav)
                fk, uroven, sk = self.rozpoznej_tvar(s["tvar"]["emb"], s["_pp"])
                s["_vj"] = uroven == "jista" and self.velmi_jista(fk, sk, s["_pp"])
            s["skore"] = round(sk, 3)
            ck, cislo, duvod, zdroj_c = (None, None, "", "")
            # dres čteme u postav i u samotných tváří (detail, hráč v zákrytu) – oblast pod tváří
            if s["hlavni"] and cist_dresy and (s["postava"] or uroven != "jista"):
                ck, cislo, duvod, zdroj_c, s["ocr"] = self.rozpoznej_dres(img, s["box"], natocit=s["tvar"] is not None)
                s["cislo"] = cislo or ""
                if not ck and duvod and cislo and uroven == "mozna" and any(
                        c == cislo and normalizuj(j) == fk for k, _b in self.tymy for c, j, _p in self.db.soupisky.get(k, [])):
                    # audit 7 L: číslo mají oba týmy, ale tvář napovídá hráče, který ho nosí – dohromady je to on
                    ck, duvod, zdroj_c = fk, "", _("tvář + číslo {c}", c=cislo)
                if not ck and not cislo and s["tvar"] is not None:
                    okoli = self._okoli_tvare(s["tvar"]["box"], [x["tvar"]["box"] for x in subjekty if x is not s and x["tvar"] is not None], W, H)
                    if okoli:
                        ck2, c2, _d2, _z2, o2 = self.rozpoznej_dres(img, okoli, natocit=True, cely=True)
                        s["ocr"] = (s["ocr"] + o2)[:15]
                        if ck2:
                            s["_vedle"] = (ck2, c2)
            vedle = s.pop("_vedle", None)
            if vedle and uroven != "jista":
                ck2, c2 = vedle
                s["cislo"] = c2
                if uroven == "mozna" and fk == ck2:
                    # tvář napovídá X a číslo vedle hlavy patří X → shodují se, je to on
                    ck, cislo, zdroj_c = ck2, c2, _("tvář + číslo {c}", c=c2)
                else:
                    # číslo vedle hlavy může patřit i sousedovi – jen návrh ke Kontrole
                    fk, uroven = ck2, "mozna_cislo"
                    s["navrh"] = ck2
                    s["problem"] = _("číslo {c} vedle tváře: možná {a}", c=c2, a=self.jmeno(ck2))
            if uroven == "jista":
                s["osoba"], s["zdroj"], s["typ"] = fk, _("tvář"), "tvar"
                o = self.db.osoby.get(fk)
                if s["postava"] and o and o.klub and not ck:
                    self.uc_barvu(o.klub, self._barva(ct, s["box"]))   # poznaný podle tváře
                if ck and ck != fk:
                    s["problem"] = _("tvář = {a}, ale číslo {c} = {b}", a=self.jmeno(fk), c=cislo, b=self.jmeno(ck))
            elif uroven == "mozna_cislo":
                pass                                       # návrh z čísla vedle tváře je už nastavený výš
            elif ck:
                s["osoba"], s["zdroj"], s["typ"] = ck, zdroj_c or _("číslo {c}", c=cislo), "cislo"
                if uroven == "mozna" and fk == ck:
                    s["_vj"] = True                        # tvář i číslo dresu nezávisle ukazují na téhož člověka
                elif uroven == "mozna" and not proc_neucit(*(s["tvar"].get("pohled") or (None, None))) \
                        and self._tvar_proti_cislu(s["tvar"]["emb"], fk, sk, ck):       # helma z profilu nic nedokazuje
                    # jméno podle čísla zůstává (číslo má přednost), ale fotograf se má podívat
                    s["problem"] = _("číslo {c} = {b}, ale tvář se podobá: {a}", c=cislo, b=self.jmeno(ck), a=self.jmeno(fk))
                    s["_zamena"] = fk
            elif uroven == "mozna":
                s["navrh"] = fk
                s["problem"] = _("nejistá shoda: možná {a}", a=self.jmeno(fk))
                if duvod:                                  # číslo přečtené, ale nejasné (oba týmy) – ať je to vidět
                    s["problem"] += " · " + duvod
                elif cislo:                                # číslo přečtené, ale nikdo ho na soupisce nemá
                    s["problem"] += " · " + _("číslo {c} není na soupisce", c=cislo)
            elif duvod:
                s["problem"] = duvod
            elif s["hlavni"]:
                s["problem"] = _("neznámá osoba") + (_(" (číslo {c} není na soupisce)", c=cislo) if cislo else "")
            s["_uroven"] = uroven
            s["_duvod"] = duvod
            # postava bez tváře, u které se nepřečetlo číslo ani jméno (divák za sklem, odraz):
            # nehlásit jako neznámou osobu
            if s["tvar"] is None and not s["osoba"] and not duvod and not cislo:
                s["hlavni"], s["problem"] = False, ""
        # jeden člověk je na fotce jen jednou: když ho program „vidí“ víckrát (dav), nechá jen nejlepší shodu
        podle = {}
        for s in subjekty:
            if s["osoba"] and s["typ"] == "tvar":
                podle.setdefault(s["osoba"], []).append(s)
        for k, sez in podle.items():
            if len(sez) > 1:
                sez.sort(key=lambda s: -s["skore"])
                for s in sez[1:]:
                    s.update(osoba=None, zdroj="", typ="", navrh=None,
                             problem=_("neznámá osoba") if s["hlavni"] else "")
        # tentýž člověk podle tváře i podle čísla dresu (nebo dvakrát podle čísla) – jeden z nich je špatně
        vse = {}
        for s in subjekty:
            if s["osoba"] and s["hlavni"]:
                vse.setdefault(s["osoba"], []).append(s)
        for k, sez in vse.items():
            # postava poznaná podle čísla dresu a tvář téhož člověka v místě její hlavy = jeden člověk: tvář se jen
            # přiřadila k postavě spoluhráče v zákrytu
            hlavy = [s["tvar"]["box"] for s in sez if s["tvar"] is not None]
            for s in sez:
                if s["tvar"] is None and any(hlava_postavy(b, s["box"]) for b in hlavy):
                    s.update(osoba=None, navrh=None, zdroj="", typ="", problem="", hlavni=False)
            sez = [s for s in sez if s["hlavni"]]
            if len(sez) > 1:
                for s in sez:
                    if not s["problem"]:
                        s["problem"] = _("{a} je na fotce dvakrát – zkontroluj", a=self.jmeno(k))
        self._rozmazane_pozadi(subjekty)
        if asi_hlediste and not any(s["osoba"] or (s["hlavni"] and s["navrh"]) for s in subjekty):
            # rozhodne se až po rozpoznání: koho program poznal nebo aspoň tuší (herec na jevišti), o toho fotka nepřijde
            self.posledni_publikum = True
            return []
        return subjekty

    SLABY_NALEZ = 0.80      # skóre detektoru: pod tím jsou často zátylky, uši, loga, rozmazané hlavy
    SLABY_PRISNEJI = 0.12

    def _prisneji(self, t, dav):
        """Malá tvář, dav lidí nebo slabý nález = méně spolehlivé otisky -> vyšší prahy."""
        p = 0.0
        if t["box"][2] < self.MALA_TVAR:
            p += 0.06
        if t.get("skore", 1.0) < self.SLABY_NALEZ:
            p += self.SLABY_PRISNEJI
        if dav:
            p += 0.05
        return p

    def z_popisku(self, subjekty, text):
        """Jména (nebo kódy) v popisku, který už ve fotce je, přiřadí neznámým tvářím.
        Vrátí klíče osob z popisku, které se nepodařilo přiřadit žádné tváři (do popisku se zapíšou i tak)."""
        from .kody import najdi_v_textu
        from .kody import kluby_akce
        zminene = najdi_v_textu(text, self.db, {k for k, _ in self.tymy} or kluby_akce(self.akce, self.db))
        if not zminene:
            return []
        zname = {s["osoba"] for s in subjekty if s.get("osoba")}
        zbyle = [k for k in zminene if k not in zname]
        # zleva podle středu tváře (levý okraj odhadnuté postavy u velké tváře „začíná“ víc vlevo)
        volne = sorted((s for s in subjekty if s.get("hlavni") and not s.get("osoba") and s.get("tvar") is not None),
                       key=lambda s: s["tvar"]["box"][0] + s["tvar"]["box"][2] / 2)

        def sedi(s, k):
            """Člověka, kterého program zná podle tváře, nepřiřadí tváři, která mu vůbec není podobná
            (např. agenturní popisek zmiňuje někoho jiného, než je na fotce)."""
            e = s["tvar"]["emb"]
            g = self.galerie.get(k)
            if g is not None and k in self.minus and float(np.max(self.minus[k] @ e)) >= podobnost(e, g):
                return False                 # fotograf u podobné tváře řekl „Není to X“
            return g is None or podobnost(e, g) >= self.n["MOZNA_SHODA"]
        if zbyle and volne and len(zbyle) == len(volne) and all(sedi(s, k) for s, k in zip(volne, zbyle)):
            for s, k in zip(volne, zbyle):
                s.update(osoba=k, zdroj=_("popisek ve fotce"), typ="popisek", problem="", navrh=None)
            return []
        if zbyle and len(volne) == 1:
            # „možná X“ a X je v popisku = potvrzeno (návrh je vždy někdo z galerie – proto před filtrem níž)
            nav = [k for k in zbyle if k == volne[0].get("navrh")]
            if nav:
                volne[0].update(osoba=nav[0], zdroj=_("popisek ve fotce"), typ="popisek", problem="", navrh=None)
                zbyle.remove(nav[0])
                volne = []
        zbyle = [k for k in zbyle if k not in self.galerie]     # známé tváře, které na fotce nejsou, nepřidávat
        # nepřiřazená jména zůstanou v popisku jen tehdy, když na fotce někdo neznámý je
        # a ten člověk do akce patří (cizí text, např. agenturní popisek, nepřidá nikoho navíc)
        if not volne:
            return []
        return [k for k in zbyle if k in self.v_akci]

    def jmeno(self, klic):
        o = self.db.osoby.get(klic)
        return o.jmeno if o else str(klic)

    # ------------------------------------------------------------ jeden soubor
    def zpracuj(self, soubor: Path, znovu=False, nanecisto=False, img=None):
        """Rozpozná a popíše jednu fotku.
        nanecisto=True: jen „Načíst fotky“ – rozpozná, uloží záznam (náhled popisku), do fotky nic nezapíše.
        Když pro fotku existuje záznam z načtení (případně opravený v Kontrole), „Popsat fotky“ zapíše přesně ten."""
        cil = self._cil(soubor)
        if not nanecisto and not self.na_miste and cil.exists():
            # v hotovo už je soubor stejného jména: stejná fotka = přeskočit (není-li „znovu“),
            # jiná fotka (IMG_0001 ze dvou karet) = vlastní název, nic se nepřepíše ani tiše nevynechá
            zdroj_ot = self._otisk_souboru(soubor)
            n = 2
            while cil.exists() and self._otisk_souboru(cil) != zdroj_ot:
                cil = self.vystup / f"{soubor.stem}-{n}{soubor.suffix}"
                n += 1
            if cil.exists() and not znovu:
                return None
        if self.lze_preskocit(soubor, znovu):
            return None
        t0 = time.time()
        tvare_pred, rozmer = None, None
        if img is None:                                     # img = fotka načtená předem na pozadí
            # přepočet po opravě v Kontrole: nezměněná fotka s tvářemi v mezipaměti se ani nedekóduje
            otisk, tvare_pred, rozmer = self._bez_dekodovani(soubor)
            if tvare_pred is None:
                img = self.nacti_obraz(soubor)
                if img is None:
                    raise ValueError(_("nelze načíst obrázek"))
        if img is not None:
            otisk = otisk_obrazu(img)
        zp = ZAZNAMY / f"{otisk}.json"
        drivejsi = None
        if zp.exists():
            try:
                drivejsi = json.loads(zp.read_text(encoding="utf-8"))
            except Exception:
                drivejsi = None
        nacteny = drivejsi if (drivejsi and drivejsi.get("nanecisto") and drivejsi.get("cesta") == str(soubor)
                               and drivejsi.get("akce") == self.akce.nazev) else None
        if not znovu and self._uz_zapsana(drivejsi, cil):
            self._zapamatuj_otisk(soubor, otisk)
            # tahle fotka už popsaná je – přeskočí ji i „Načíst“: jinak by se rozpoznávala znovu od nuly,
            # záznam by se přepsal na nezapsaný a opravy z Kontroly by zmizely
            return None
        H, W = img.shape[:2] if img is not None else rozmer[:2]
        puvodni = self.et.precti(soubor)

        publikum = False
        # tatáž fotka (stejné pixely – kopie v jiné složce, přejmenovaná, s jinými metadaty) už prošla Kontrolou:
        # rozhodnutí fotografa platí dál (určení, osoby v pozadí, „Není to X“, lidé bez tváře) – i při „Popsat znovu“
        prevzaty, prevzaty_rychle = None, False
        if nacteny is None and drivejsi and drivejsi.get("m", "sface-2021dec") == self.model.id \
                and (any(x.get("rucne") for x in drivejsi.get("subjekty", []))
                     or drivejsi.get("slova_rucne") or drivejsi.get("slova_bez") or drivejsi.get("funkce_ok")):
            prevzaty = drivejsi
        elif nacteny is None and not znovu and drivejsi and drivejsi.get("m", "sface-2021dec") == self.model.id \
                and drivejsi.get("z") == M.ZAROVNANI \
                and drivejsi.get("subjekty") and all("b" in x for x in drivejsi["subjekty"]) \
                and not (self.akce.cisla_dresu and self.tymy) and not drivejsi.get("publikum"):
            # stejné pixely bez ručního zásahu (kopie složky): detekce dá totéž – stačí znovu porovnat uložené otisky
            # s aktuální databází (5× rychlejší než nové rozpoznávání)
            prevzaty = drivejsi
            prevzaty_rychle = True
        # záznam této fotky na tomto místě, do které program už zapsal (popisek mohl fotograf mezitím upravit v PM)
        drivejsi_zde = drivejsi if (drivejsi and not drivejsi.get("nanecisto")
                                    and drivejsi.get("cesta") in (str(cil), str(soubor))) else None
        if nacteny is not None and (not nanecisto or any(x.get("rucne") for x in nacteny.get("subjekty", []))):
            # zápis podle načtení (včetně oprav z Kontroly) – žádné nové rozpoznávání
            subj = nacteny.get("subjekty", [])
            _velke_tvare_hlavni(subj)
            navic = [k for k in nacteny.get("z_popisku", []) if k in self.db.osoby]
            pocet_osob = len(subj)
            publikum = bool(nacteny.get("publikum"))
        elif prevzaty is not None:
            subj = [dict(x) for x in prevzaty.get("subjekty", [])]
            if prevzaty_rychle:
                # tváře určené programem se určí znovu (databáze se mohla změnit), jména z popisku zůstanou
                for x in subj:
                    if x.get("e") and x.get("typ") in ("tvar", "serie", "", None) and not x.get("rucne"):
                        x.pop("vj", None)
                        x.update(osoba=None, navrh=None, zdroj="", typ="",
                                 problem=_("neznámá osoba") if x.get("hlavni") else "")
            na_fotce = {x.get("osoba") for x in subj if x.get("osoba")}
            for x in sorted(subj, key=lambda x: -(x.get("b") or [0, 0, 0])[2]):
                # neurčené tváře bez rozhodnutí fotografa: zkusit znovu s tím, co se program mezitím naučil
                if x.get("rucne") or x.get("ignorovat") or x.get("osoba") or not x.get("e"):
                    continue
                emb = emb_dekod(x["e"])
                if emb is None:
                    continue
                k, uroven, _sk = self.rozpoznej_tvar(emb, float(x.get("pp", self.SLABY_PRISNEJI)))
                if uroven == "jista" and k not in na_fotce:
                    x.update(osoba=k, navrh=None, zdroj=_("tvář"), typ="tvar", problem="")
                    na_fotce.add(k)
                elif prevzaty_rychle and uroven == "mozna" and x.get("hlavni") and k not in na_fotce:
                    x.update(navrh=k, problem=_("nejistá shoda: možná {a}", a=self.jmeno(k)))
            _velke_tvare_hlavni(subj)
            navic = [k for k in prevzaty.get("z_popisku", []) if k in self.db.osoby]
            pocet_osob = len(subj)
            publikum = bool(prevzaty.get("publikum"))
        else:
            # tváře z mezipaměti se předají vedle (analyzuj(img) tak zůstává volatelné jako dřív)
            self._predane_tvare = (tvare_pred, rozmer) if tvare_pred is not None else None
            if self.tymy and dresy.DOSTUPNE:
                self._cteni = C.Cteni(otisk, crc_obrazu(img), img if img is not None else lambda: self.nacti_obraz(soubor))
            try:
                subjekty = self.analyzuj(img)
                if getattr(self, "_cteni", None) is not None:
                    self._cteni.uloz()
            finally:
                self._predane_tvare = self._cteni = None
            publikum = bool(getattr(self, "posledni_publikum", False))
            # jména, která fotograf už napsal do popisku (třeba kódem v Photo Mechanicu)
            # do fotky, kam už program psal, se nebere popisek, který napsal on sám (jinak by obešel „Není to X“):
            # použije se popisek, jaký ve fotce byl před prvním zápisem
            text_pop = puvodni.get("popisek", "") or ""
            if drivejsi_zde is not None:
                if text_pop == (drivejsi_zde.get("popisek") or ""):
                    text_pop = drivejsi_zde.get("puvodni_popisek", "") or ""
                elif drivejsi_zde.get("jmena_text"):
                    text_pop = text_pop.replace(drivejsi_zde["jmena_text"], "")
            navic = self.z_popisku(subjekty, text_pop)
            pocet_osob = len(subjekty)

            def norm_box(s):
                x, y, w, h = s["tvar"]["box"] if s["tvar"] is not None else s["box"]
                if s["tvar"] is None:                      # postava přes okraj fotky: jen viditelná část
                    x2, y2 = min(W, x + w), min(H, y + h)
                    x, y = max(0.0, x), max(0.0, y)
                    w, h = max(0.0, x2 - x), max(0.0, y2 - y)
                return [round(max(0.0, x / W), 4), round(max(0.0, y / H), 4), round(w / W, 4), round(h / H, 4)]
            subj = [{
                "x": round(float(s["box"][0] + s["box"][2] / 2), 1), "hlavni": bool(s["hlavni"]),
                "osoba": s["osoba"], "navrh": s["navrh"], "zdroj": s["zdroj"], "problem": s["problem"],
                "typ": s.get("typ", ""), "b": norm_box(s), "tvar": s["tvar"] is not None,
                "e": emb_kod(s["tvar"]["emb"]) if s["tvar"] is not None else None,
                **({"pp": round(float(s["_pp"]), 3)} if s.get("_pp") is not None else {}),
                **({"po": list(s["tvar"]["pohled"])} if s["tvar"] is not None and s["tvar"].get("pohled") else {}),
                **({"t": s["ocr"]} if s.get("ocr") else {}),
                **({"c": str(s["cislo"])} if s.get("cislo") else {}),
                **({"os": s["tvar"]["ostrost"]} if s["tvar"] is not None and s["tvar"].get("ostrost") is not None else {}),
                **({"vj": 1} if s.get("_vj") and s["osoba"] and not s["problem"] else {}),
                **({"zam": s["_zamena"]} if s.get("_zamena") and s["problem"] else {}),
            } for s in subjekty if s["hlavni"] or s["osoba"] or s["tvar"] is not None and s["tvar"]["box"][2] >= 0.01 * W]

        _velke_tvare_hlavni(subj)
        if drivejsi is None and nacteny is None and prevzaty is None:
            podobny, pary = self._podobny_zaznam(subj, str(puvodni.get("datum") or "")[:40])
            if podobny is not None:
                # stejná fotka znovu uložená (export): rozhodnutí fotografa z Kontroly platí i tady
                for s in subj:
                    r = pary.get(id(s))
                    if r and r.get("rucne"):
                        for k in ("osoba", "hlavni", "ignorovat", "rucne", "zdroj", "typ", "problem"):
                            if k in r:
                                s[k] = r[k]
                        s["navrh"] = None
                pomery = sorted(float(q["x"]) / (q["b"][0] + q["b"][2] / 2) for q in subj
                                if q.get("b") and q.get("x") and (q["b"][0] + q["b"][2] / 2) > 0.02)
                sirka = pomery[len(pomery) // 2] if pomery else W / 2
                for r in podobny.get("subjekty", []):
                    if r.get("pridano") and r.get("b"):          # člověk bez tváře, kterého fotograf přidal ručně
                        q = dict(r)
                        q["x"] = round((r["b"][0] + r["b"][2] / 2) * sirka, 1)
                        subj.append(q)
                navic = list(dict.fromkeys(navic + [k for k in podobny.get("z_popisku", []) if k in self.db.osoby]))
                prevzaty = {"slova_rucne": podobny.get("slova_rucne"), "slova_bez": podobny.get("slova_bez"),
                            "funkce_ok": podobny.get("funkce_ok"), "slova": podobny.get("slova")}
        hlavni = serad_zleva(s for s in subj if s.get("hlavni") or s.get("osoba"))
        klice, problemy = [], []
        for s in hlavni:
            if s.get("problem") and s.get("hlavni"):
                problemy.append(s["problem"])
            if s.get("osoba") and s["osoba"] not in klice and s.get("hlavni"):
                klice.append(s["osoba"])
        for k in navic:
            if k not in klice:
                klice.append(k)
        jf = N.jazyk_funkci(self.akce.jazyk)
        jmena = [formatuj_jmeno(self.akce.format_jmena, self.db.osoby.get(k), self.jmeno(k), jf) for k in klice]
        chybi = chybejici_funkce(self.akce.format_jmena, [self.db.osoby.get(k) for k in klice], jf)
        funkce_ok = bool((nacteny or prevzaty or {}).get("funkce_ok"))
        if chybi and not funkce_ok:
            problemy.append(text_chybi_funkce(chybi, jf))
        jmena_text = spoj_jmena(jmena, self.akce.zleva, self.akce.spojka)

        strazce = getattr(self, "pred_zapisem", None)
        if strazce is not None and not strazce(zp):
            return None                  # přepočet: fotograf fotku mezitím vyřešil v Kontrole – jeho rozhodnutí platí
        if not nanecisto and not self.na_miste:
            shutil.copy2(soubor, cil)
        sablona = None
        # „Popsat znovu“ u fotky, do které program už jednou zapsal: šablona (%JMENA%) ve fotce už není,
        # použije se ta z minulého zápisu – pokud fotograf popisek mezitím sám nezměnil
        minule = drivejsi if (drivejsi and not drivejsi.get("nanecisto") and drivejsi.get("cesta") == str(cil)
                              and (drivejsi.get("popisek") or "") == (puvodni.get("popisek") or "")) else None
        if "%JMENA%" in normalizuj_znacky(puvodni["popisek"]):
            sablona = normalizuj_znacky(puvodni["popisek"])
        elif minule and minule.get("sablona") and not (self.akce.popisek and self.akce.prepsat_popisek):
            sablona = minule["sablona"]
        elif self.akce.popisek and (self.akce.prepsat_popisek or not puvodni["popisek"].strip()):
            sablona = self.akce.popisek
        nahrady = {"%DATUM%": datum_slovy(puvodni.get("datum"), self.akce.jazyk or N.jazyk_popisku()), "%MESTO%": self.akce.mesto}
        popisek = vypln_popisek(sablona, jmena_text, nahrady) if sablona is not None else None
        if popisek is None and minule is None and drivejsi_zde is not None:
            # „Popsat znovu“ po úpravě popisku v PM: text fotografa zůstane, vymění se jen jména z minulého zápisu
            popisek = vymen_jmena(puvodni.get("popisek") or "", drivejsi_zde, jmena_text)

        kontrola = self.n["KLICOVE_SLOVO_KONTROLA"]
        slova = list(self.akce.klicova_slova) + [self.jmeno(k) for k in klice]
        slova += list(dict.fromkeys(self.db.osoby[k].klub for k in klice if self.db.osoby.get(k) and self.db.osoby[k].klub))
        # klíčová slova, která fotograf u fotky upravil v Kontrole (přidaná navíc / odebraná)
        _z0 = nacteny or prevzaty or drivejsi_zde or minule or {}
        rucne_slova, bez_slov = list(_z0.get("slova_rucne") or []), list(_z0.get("slova_bez") or [])
        slova = [x for x in dict.fromkeys(slova + rucne_slova) if x not in bez_slov]
        if problemy:
            slova.append(kontrola)
        # klíčová slova akce z minulého zápisu do této fotky: opravené / odebrané v akci ve fotce nezůstanou (audit 8 M)
        stara_akce = [x for x in (drivejsi_zde or {}).get("slova_akce") or [] if x not in slova]
        if not nanecisto:
            try:
                self.et.zapis(cil, popisek=popisek, osoby=[self.jmeno(k) for k in klice],
                              pridat_slova=slova, pole=self.pole,
                              odebrat_slova=([x for x in (minule or drivejsi_zde or prevzaty or {}).get("slova", []) + bez_slov
                                              if x not in slova]
                                             + stara_akce + ([] if problemy else [kontrola])),
                              dalsi=self._dalsi_vyplnena(nahrady, jmena_text),
                              # popisek fotografa zůstává – i v EXIF:ImageDescription, které portál čte jako první
                              exif_popisek=puvodni.get("popisek") if popisek is None else None)
            except Exception:
                if not self.na_miste:
                    cil.unlink(missing_ok=True)      # kopie bez popisku by se příště přeskočila jako hotová
                raise

        # záznam pro Kontrolu a pozdější učení – jen hlavní osoby, otisky ve float16 (pár stovek bajtů)
        zapsana_slova = [self.jmeno(k) for k in klice] + list(dict.fromkeys(
            self.db.osoby[k].klub for k in klice if self.db.osoby.get(k) and self.db.osoby[k].klub))
        zaznam = {
            "v": 3, "m": self.model.id, "z": M.ZAROVNANI, "datum": str(puvodni.get("datum") or "")[:40],
            "cesta": str(soubor if nanecisto else cil), "soubor": soubor.name,
            "akce": self.akce.nazev, "nauceno": None, "cas": time.time(), "sablona": sablona, "nahrady": nahrady,
            "kontrola": problemy, "slova": zapsana_slova,
            "popisek": popisek if popisek is not None else puvodni["popisek"], "subjekty": subj,
            "z_popisku": navic, "puvodni_popisek": puvodni.get("popisek", "")[:2000], "jmena_text": jmena_text,
            "slova_akce": list(dict.fromkeys(self.akce.klicova_slova)),
        }
        # jeden obraz = jeden záznam: další kopie téže fotky (jiná složka) si záznam pamatuje, aby oprava
        # v Kontrole došla do všech kopií a fotka nezmizela z Kontroly původní akce
        if drivejsi and not drivejsi.get("nanecisto"):
            kopie = []
            for c in [drivejsi.get("cesta")] + list(drivejsi.get("kopie") or []):
                if c and c != zaznam["cesta"] and c not in kopie and Path(c).is_file():
                    kopie.append(c)
            if kopie:
                zaznam["kopie"] = kopie
        if drivejsi:
            akce_vse = [a for a in dict.fromkeys(list(drivejsi.get("akce_vse") or []) + [drivejsi.get("akce"), self.akce.nazev]) if a]
            if len(akce_vse) > 1:
                zaznam["akce_vse"] = akce_vse
        if chybi:
            zaznam["chybi_funkce"] = True
        if funkce_ok:
            zaznam["funkce_ok"] = True
        if rucne_slova or bez_slov:
            zaznam["slova_rucne"], zaznam["slova_bez"] = rucne_slova, bez_slov
            zaznam["slova"] = [x for x in dict.fromkeys(zapsana_slova + rucne_slova) if x not in bez_slov]
        if nanecisto:
            zaznam["nanecisto"] = True
        if publikum:
            zaznam["publikum"] = True
        N.zapis_atomicky(zp, json.dumps(zaznam, separators=(",", ":")))
        self._zapamatuj_otisk(soubor, otisk)               # až po zápisu do fotky – čas změny je ten nový

        vysledek = {
            "soubor": soubor.name, "jmena": [self.jmeno(k) for k in klice],
            "cisla": [self.db.osoby[k].cislo if k in self.db.osoby else "" for k in klice],
            "kody": [self.db.osoby[k].kod if k in self.db.osoby else "" for k in klice],
            "zdroje": [next((s.get("zdroj", "") for s in hlavni if s.get("osoba") == k), _("popisek ve fotce")) for k in klice],
            "typy": [next((s.get("typ", "") for s in hlavni if s.get("osoba") == k), "popisek") for k in klice],
            "kontrola": problemy, "popisek": popisek if popisek is not None else puvodni["popisek"],
            "cas": round(time.time() - t0, 2), "osob": pocet_osob, "cesta": str(soubor if nanecisto else cil),
            "id": otisk, "nacteno": bool(nanecisto), "publikum": publikum,
        }
        if not nanecisto:
            self._prehled(vysledek)
        from .statistiky import pricti
        pricti(**{"fotek_nacteno" if nanecisto else "fotek_popsano": 1}, tvari_poznano=len(klice),
               ke_kontrole=1 if problemy else 0,
               tvari_nejiste=sum(1 for s in hlavni if s.get("problem") and not s.get("osoba")))
        return vysledek

    def _prehled(self, v):
        p = self.vystup / "_prehled.csv"
        novy = not p.exists()
        with p.open("a", encoding="utf-8-sig" if novy else "utf-8", newline="") as f:
            w = csv.writer(f, delimiter=";")
            if novy:
                w.writerow(["soubor", "jména", "podle", "ke kontrole", "popisek"])
            w.writerow([v["soubor"], ", ".join(v["jmena"]), ", ".join(v["zdroje"]),
                        " | ".join(v["kontrola"]), v["popisek"]])


MAX_FOTKA = 400 * 1024 * 1024


def pocet_vlaken_predcitani():
    """Kolik fotek se připravuje souběžně (čtení + hledání tváří + otisky) – OpenCV uvolňuje zámek Pythonu,
    takže vlákna běží opravdu paralelně. Na stroji s méně než 4 jádry 1 = jako dřív (na pozadí se jen čte
    další fotka, tváře se hledají v hlavním vlákně). Víc než 2 už jen zvětšuje paměť (fotka ≈ 35 MB).
    POPISKY_PREDCITANI=<n> v prostředí: ruční volba (měření na konkrétním Macu)."""
    import os
    try:
        v = int(os.environ.get("POPISKY_PREDCITANI", "0"))
        if v > 0:
            return min(v, 4)
    except ValueError:
        pass
    return 2 if (os.cpu_count() or 1) >= 4 else 1


def _model_pro_vlakno(model):
    """Kopie modelu s vlastním detektorem a rozpoznávačem (objekty OpenCV nejsou bezpečné pro více vláken).
    Nastavení instance (prahy, konstanty) zůstanou stejná. Podvržený model (testy) -> None."""
    import copy
    try:
        m = copy.copy(model)
        m.detektor = M.Detektor(model.detektor.m)
        m.rozpoznavac = M.Rozpoznavac(model.rozpoznavac.m)
        m._sum = getattr(model, "_sum", None)
        if m.podpis() != model.podpis():
            return None
        return m
    except Exception:
        return None


def _bude_rozpoznavat(p, otisk, znovu):
    """Odhad, zda zpracuj() fotku opravdu rozpozná (jinak by tváře na pozadí hledalo zbytečně):
    fotka bez záznamu ano; se záznamem jen při „znovu“ a bez ručních zásahů z Kontroly.
    Odhad nic nemění na výsledku – jen kde se tváře spočítají (na pozadí, nebo až v zpracuj)."""
    zp = ZAZNAMY / f"{otisk}.json"
    if not zp.exists():
        return True
    if not znovu:
        return False
    try:
        z = json.loads(zp.read_text(encoding="utf-8"))
    except Exception:
        return True
    return not (any(x.get("rucne") for x in z.get("subjekty", [])) or z.get("slova_rucne") or z.get("slova_bez")
                or z.get("funkce_ok"))


def s_predcitanim(soubory, p, znovu=False, vlaken=None):
    """Prochází fotky a další fotky přitom na pozadí čte z disku, dekóduje a hledá v nich tváře (včetně otisků),
    zatímco se popisuje ta předchozí. OpenCV při tom uvolní zámek Pythonu, takže to běží opravdu souběžně
    (2.8.8: víc fotek najednou, každé vlákno s vlastní kopií modelu). Nalezené tváře jdou do mezipaměti tváří,
    zpracuj() je odtamtud jen převezme – výsledek je stejný, jako by je hledal sám. Vrací (soubor, obraz nebo None)."""
    import os
    from concurrent.futures import ThreadPoolExecutor
    dano = vlaken
    vlaken = pocet_vlaken_predcitani() if vlaken is None else max(1, int(vlaken))
    # jedno vlákno: jen čtení na pozadí (jako před 2.8.8) – hledání tváří ve stejném vlákně by čtení zdrželo
    # (u 1–3 fotek, třeba při hlídání složky, se kopie modelu pro vlákna nevyplatí)
    hledat = vlaken >= 2 and len(soubory) >= 4
    # zápas: na pozadí se předem čtou i dresy (Apple Vision počítá mimo procesor – proto o vlákno víc)
    dresy_predem = hledat and bool(getattr(p, "tymy", None)) and dresy.DOSTUPNE and hasattr(p, "pro_vlakno")
    if dresy_predem and dano is None and vlaken == 2 and (os.cpu_count() or 1) >= 8 and not os.environ.get("POPISKY_PREDCITANI"):
        vlaken = 3
    lokalni = threading.local()

    def priprav(f):
        img = p.nacti_obraz(f)
        if img is None or not hledat:
            return img
        try:
            if getattr(lokalni, "model", 0) == 0:
                lokalni.model = _model_pro_vlakno(p.model)
            if lokalni.model is not None:
                otisk = otisk_obrazu(img)
                if _bude_rozpoznavat(p, otisk, znovu):
                    tvare = p.tvare_fotky(img, otisk=otisk, model=lokalni.model)
                    if dresy_predem:
                        if getattr(lokalni, "p", None) is None:
                            lokalni.p = p.pro_vlakno(lokalni.model)
                        lokalni.p.cti_dresy_predem(img, otisk, tvare)
        except Exception:
            pass                       # nevadí – zpracuj() tváře najde sám
        return img

    ex = ThreadPoolExecutor(vlaken)
    cekajici = {}
    try:
        def zadej(i):
            if i < len(soubory) and i not in cekajici and not p.lze_preskocit(soubory[i], znovu):
                cekajici[i] = ex.submit(priprav, soubory[i])

        for i in range(vlaken):
            zadej(i)
        for i, f in enumerate(soubory):
            zadej(i + vlaken)
            img = None
            if i in cekajici:
                try:
                    img = cekajici.pop(i).result()
                except Exception:
                    img = None
            yield f, img
    finally:
        for fut in cekajici.values():
            fut.cancel()
        ex.shutdown(wait=True)


def je_jpeg(p: Path):
    """Skutečný JPEG (podle obsahu, ne jen přípony), rozumná velikost, ne odkaz jinam."""
    try:
        if p.is_symlink() or not p.is_file():
            return False
        if not 0 < p.stat().st_size <= MAX_FOTKA:
            return False
        with open(p, "rb") as f:
            return f.read(3) == b"\xff\xd8\xff"
    except OSError:
        return False


def soubory_ve_slozce(slozka: Path, vynechat=()):
    # odkazy (symlinky) se přeskakují – program nesmí přes ně zapisovat mimo vybranou složku;
    # už zpracované (vynechat) se ani neotevírají – hlídání složky pak nezatěžuje disk
    return sorted(p for p in slozka.iterdir()
                  if p.name not in vynechat and p.suffix.lower() in PRIPONY and not p.name.startswith(".") and je_jpeg(p))


# ================================================================ učení
def _stopa_zaznamu(zp):
    st = zp.stat()
    return (st.st_mtime_ns, st.st_size, st.st_ino)     # zapis_atomicky = nový soubor (jiný inode)


def _uloz_zaznam_uceni(zp, zaznam, stopa_z):
    """Záznam po učení zpět – jen když ho mezitím nikdo nezměnil (Kontrola, zápis na pozadí, přepočet).
    Jinak by se rozhodnutí fotografa ztratilo; fotka se projde při dalším učení (audit 3 F)."""
    with N.ZAMEK_DB:
        try:
            if _stopa_zaznamu(zp) != stopa_z:
                return False
        except OSError:
            return False
        N.zapis_atomicky(zp, json.dumps(zaznam, separators=(",", ":")))
        return True


def _rozesli_smazani_vyrezu(jmeno, f):
    """Audit 7 P: Učení vrací naučenou tvář (fotograf opravil jméno v PM). Když už výřez odešel kolegům,
    musí zmizet i u nich (oprava smazat_tvar podle dhash) – jinak tam zůstane cizí obličej pod jménem."""
    try:
        from . import opravy as O
        if not O.mozna_u_kolegu(f):
            return
        from .sdileni import _dhash_souboru
        h = _dhash_souboru(f)
        if h is not None:
            O.zaznamenej("smazat_tvar", {"jmeno": jmeno, "dhash": format(h, "x")})
    except Exception:
        pass


def naucit(hlaseni=print):
    """Projde popsané fotky (podle záznamů), porovná opravené popisky s návrhy a rozšíří galerie.
    Co se z fotky naučilo, si záznam pamatuje (naucene_z) – po další opravě v PM se to nejdřív vrátí,
    aby nezůstala stará (špatná) naučená tvář."""
    from .kody import najdi_v_textu
    from .databaze import id_vyrezu, slozka_vyrezu
    from .sprava import zrus_omyl_vyrez
    db = Databaze()
    n = nacti_nastaveni()
    et = ExifTool()
    stat = {"fotek": 0, "potvrzeno": 0, "opraveno": 0, "chyb": 0}
    mapa_jmen = {k: o.jmeno for k, o in db.osoby.items()}

    model = TvarovyModel()
    gal = nacti_naucene(model.id)
    cache_vyrezu = {}
    prepocitat = set()                  # osoby, kterým se vrátilo dřívější učení -> otisky znovu z výřezů
    pridane = []                        # nové otisky [(klíč, typ, otisk, id výřezu)] – na konci do AKTUÁLNÍ galerie

    def vyrez_pro(soubor, emb):
        """Najde ve fotce tvář s daným otiskem a vrátí její 112×112 výřez (pro budoucí modely)."""
        if soubor not in cache_vyrezu:
            img = cv2.imread(str(soubor), cv2.IMREAD_REDUCED_COLOR_2)
            cache_vyrezu.clear()
            cache_vyrezu[soubor] = model.najdi(img, s_vyrezem=True) if img is not None else []
        nej = max(cache_vyrezu[soubor], key=lambda t: float(t["emb"] @ emb), default=None)
        return nej if nej is not None and float(nej["emb"] @ emb) > 0.9 else None

    def pridej(klic, typ, emb, soubor, nauc):
        if typ == "plus" and model.je_sum(np.asarray(emb, np.float32)):
            return                       # zátylek / logo se jako tvář nenaučí
        nej = vyrez_pro(soubor, np.asarray(emb, np.float32))
        if nej is None or nej.get("vyrez") is None:
            return                       # naučené = vždy s výřezem, aby bylo v Databázi vidět (a dalo se smazat)
        if typ == "plus" and nej.get("pohled"):
            from .tvare import proc_neucit
            if proc_neucit(*nej["pohled"], sirka=2 * float(nej["box"][2])):   # obrázek je zmenšený na polovinu
                return                   # profil / helma z boku / malá tvář: jméno ano, učit se ne
        v = nej["vyrez"]
        vid = id_vyrezu(v)
        if not vid:
            return
        opak = "minus" if typ == "plus" else "plus"
        if (slozka_vyrezu(klic) / opak / f"{vid}.jpg").exists():
            # tatáž tvář dřív naučená opačně (omyl a pak oprava) – platí poslední rozhodnutí
            if opak == "plus":
                _rozesli_smazani_vyrezu(mapa_jmen.get(klic, klic), slozka_vyrezu(klic) / opak / f"{vid}.jpg")
                (slozka_vyrezu(klic) / opak / f"{vid}.jpg").unlink(missing_ok=True)
            else:
                zrus_omyl_vyrez(klic, slozka_vyrezu(klic) / opak / f"{vid}.jpg")
            prepocitat.add(klic)
        nauc.append([klic, typ, vid])
        if (slozka_vyrezu(klic) / typ / f"{vid}.jpg").exists():
            return                       # stejná tvář už naučená – žádný duplicitní otisk
        z = gal.setdefault(klic, {"jmeno": mapa_jmen.get(klic, klic), "plus": [], "minus": []})
        z[typ].append(np.asarray(emb, dtype=np.float32))
        uloz_vyrez(klic, typ, v)
        pridane.append((klic, typ, np.asarray(emb, dtype=np.float32), vid))
        if len(z[typ]) > n["MAX_NAUCENYCH"]:
            prepocitat.add(klic)         # limit: nejstarší výřezy i otisky pryč (_prepocitej_naucene)

    zameny = []                         # opravená jména pro Přehled záměn
    _ref = {}

    def cizi_tvar(klic, emb):
        """audit 7 L: tvář přiřazená jen podle pořadí jmen v popisku, která se fotkám člověka jasně nepodobá
        (popisek jmenuje někoho, kdo na fotce není) – stejné pravidlo jako „nepodobná“ v Kontrole."""
        from .kontrola import NESHODA_REZERVA
        if "r" not in _ref:
            try:
                _ref["r"] = db.reference_embeddingy(model, lambda *_a: None)[0]
            except Exception:
                _ref["r"] = {}
        casti = [np.asarray(_ref["r"][klic], np.float32)] if klic in _ref["r"] else []
        if (gal.get(klic) or {}).get("plus"):
            casti.append(np.stack([np.asarray(x, np.float32) for x in gal[klic]["plus"]]))
        g = np.concatenate(casti) if casti else None
        if g is None or len(g) < 3 or g.shape[1] != len(emb):
            return False
        return podobnost(np.asarray(emb, np.float32), g) < float(model.prahy.get("MOZNA_SHODA", 0.38)) - NESHODA_REZERVA

    _ka = {}

    def _kluby_akce_zaznamu(zaznam):
        """Kódy PM jen z klubů akce / sportu akce (stejné písmeno v hokeji a fotbale se nesplete)."""
        nazev = zaznam.get("akce") or ""
        if nazev not in _ka:
            from .kody import kluby_akce
            try:
                p = N.cesta_akce(nazev)
                _ka[nazev] = kluby_akce(N.nacti_akci(p), db) if nazev and p.exists() else None
            except Exception:
                _ka[nazev] = None
        return _ka[nazev]

    def jmena_ve_fotce(zaznam, meta):
        """Finální jména podle fotky: z popisku (celé jméno i jiné podoby, s hranicí slova, kódy PM)
        a z Person Shown. Pořadí podle popisku, jinak podle Person Shown."""
        z_textu = najdi_v_textu(meta.get("popisek") or "", db, _kluby_akce_zaznamu(zaznam),
                                {s.get("osoba") for s in zaznam.get("subjekty", []) if s.get("osoba")})
        if z_textu:
            return z_textu                      # popisek je to, co fotograf opravuje – platí přednostně
        # v popisku jména nejsou: buď je fotograf smazal (program je tam psal), nebo popisek jména nikdy
        # neměl (vlastní text z PM, jen Person Shown) – pak platí Person Shown
        if zaznam.get("jmena_text") and zaznam.get("sablona") and zaznam["jmena_text"] in (zaznam.get("popisek") or ""):
            return []
        from .kody import klice_z_person_shown
        return [k for k in klice_z_person_shown(meta.get("osoby") or [], db, zaznam) if k in mapa_jmen]

    from .kompakt import smaz_stare_zaznamy
    smaz_stare_zaznamy(int(n["ZAZNAMY_DNU"]))
    try:
        for zp in sorted(ZAZNAMY.glob("*.json")) if ZAZNAMY.exists() else []:
            try:
                stopa_z = _stopa_zaznamu(zp)
                zaznam = json.loads(zp.read_text(encoding="utf-8"))
            except Exception:
                continue
            if zaznam.get("nanecisto"):
                continue                     # jen načtená fotka – do fotky se nic nezapsalo, není z čeho se učit
            soubor = Path(zaznam["cesta"]) if zaznam.get("cesta") else HOTOVO / zaznam.get("akce", "") / zaznam.get("soubor", "")
            if not soubor.is_file():
                continue
            if zaznam.get("m", "sface-2021dec") != model.id:
                continue                     # záznam z jiného modelu – otisky nejsou porovnatelné
            from .kontrola import ceka_zapis
            if zaznam.get("zapis_ceka") or ceka_zapis(soubor):
                continue                     # Kontrola do fotky ještě zapisuje – ve fotce je starý popisek (omyl by se naučil)
            st = soubor.stat()
            stopa = [st.st_size, st.st_mtime_ns]
            if zaznam.get("nauceno") is not None and zaznam.get("stopa_uceni") == stopa:
                continue                     # fotka se od minulého učení nezměnila – exiftool netřeba
            meta = et.precti(soubor)
            finalni = jmena_ve_fotce(zaznam, meta)
            if zaznam.get("nauceno") == finalni:
                zaznam["stopa_uceni"] = stopa
                _uloz_zaznam_uceni(zp, zaznam, stopa_z)
                continue
            stat["fotek"] += 1
            # dřívější učení z této fotky vrátit (fotograf mezitím v PM opravil jména)
            for klic, typ, vid in zaznam.get("naucene_z") or []:
                f = slozka_vyrezu(klic) / typ / f"{vid}.jpg"
                if f.exists():
                    if typ == "plus":
                        _rozesli_smazani_vyrezu(mapa_jmen.get(klic, klic), f)
                        f.unlink()
                    else:
                        zrus_omyl_vyrez(klic, f)
                    prepocitat.add(klic)
            from .samouceni import zrus as _samo_zrus
            _samo_zrus(zp.stem)                  # co se program z fotky naučil sám, nahrazuje potvrzené jméno
            nauc = []
            subj = [dict(s, emb=emb_dekod(s.get("e", s.get("emb"))), _i=i) for i, s in enumerate(zaznam["subjekty"])]
            subj = [s for s in subj if s["emb"] is not None]
            # prohozená jména: program zapsal A, B (zleva), fotograf opravil na B, A -> tváře poznané programem
            # nesedí s pořadím; neučit je jako potvrzené, ale přiřadit znovu podle pořadí zleva
            from .nastaveni import nacti_akci as _nacti_akci
            p_akce = N.cesta_akce(zaznam.get("akce", ""))
            zleva = True
            try:
                zleva = bool(_nacti_akci(p_akce).zleva) if p_akce.exists() else True
            except Exception:
                pass
            hlavni_auto = [s["osoba"] for s in serad_zleva(subj) if s.get("osoba") and s.get("hlavni")]
            v_poradi = [k for k in finalni if k in hlavni_auto]
            prohozeno = zleva and len(v_poradi) >= 2 and v_poradi != [k for k in hlavni_auto if k in v_poradi]
            vysvetleno = set()
            zbyle = []
            for s in subj:
                k = s.get("osoba")
                if k and k in finalni and s.get("typ") == "serie" and not s.get("rucne"):
                    vysvetleno.add(k)            # jméno ze sousedního snímku série je odhad – neučí se z něj (2.9.1)
                elif k and k in finalni and not (prohozeno and s.get("hlavni")):
                    # audit 7 L: tvář určená v Kontrole už je u člověka jako fotka tváře – podruhé (jako naučená) ne
                    z_kontroly = s.get("rucne") and k in db.osoby and any(
                        f.name.startswith(f"kontrola-{zp.stem[:8]}-{s['_i']}.") for f in db.osoby[k].reference)
                    if not s.get("neuceno") and not z_kontroly:     # Kontrola: „Jen zapsat jméno“ / profil / nepodobná – jméno ano, učit ne
                        pridej(k, "plus", s["emb"], soubor, nauc); stat["potvrzeno"] += 1
                    vysvetleno.add(k)
                else:
                    # omyl jen u jména, které program do popisku napsal a fotograf ho smazal; správně poznaný
                    # člověk v pozadí v popisku nebyl nikdy – to není omyl
                    if k and s.get("hlavni") and k not in finalni:
                        pridej(k, "minus", s["emb"], soubor, nauc); stat["chyb"] += 1
                        if s.get("rucne"):
                            # audit 7 L: určení z Kontroly fotograf opravil v PM – fotka tváře, kterou Kontrola
                            # k omylem určenému člověku přidala, pryč (jinak u něj zůstane cizí tvář jako magnet)
                            from .kontrola import _zrus_referenci_kontroly
                            _zrus_referenci_kontroly(db, k, zp.stem, s["_i"])
                    if s["hlavni"]:
                        zbyle.append(s)
            # jména, která v popisku byla už před popsáním (bez tváře na fotce – trenér, autor citace), se k neznámé
            # tváři nepřiřazují: hrozilo by naučit cizí obličej
            nevysvetlena = [k for k in finalni if k not in vysvetleno and k not in (zaznam.get("z_popisku") or [])]
            if nevysvetlena and len(nevysvetlena) == len(zbyle) and (zleva or len(zbyle) == 1):
                for k, s in zip(nevysvetlena, serad_zleva(zbyle)):
                    if s.get("osoba") and s["osoba"] != k and s.get("e") and not s.get("rucne"):
                        zameny.append({"spatne": s["osoba"], "spravne": k, "zid": zp.stem, "i": s["_i"], "e": s["e"], "m": model.id})
                    if s.get("neuceno") or cizi_tvar(k, s["emb"]):
                        continue                 # tvář, ze které se podle Kontroly učit nemá (profil, helma, cizí)
                    pridej(k, "plus", s["emb"], soubor, nauc); stat["opraveno"] += 1
            zaznam["nauceno"] = finalni
            zaznam["naucene_z"] = nauc
            zaznam["stopa_uceni"] = stopa
            _uloz_zaznam_uceni(zp, zaznam, stopa_z)
    finally:
        et.zavri()
    # audit 2 B: učení trvá i minuty – galerie načtená na začátku je stará (mezitím Zapomenout tvář, sloučení dat
    # kolegy, přejmenování). Uložit ji celou by tyto změny tiše vrátilo; do aktuální galerie se jen přidá nové.
    from .nastaveni import ZAMEK_DB
    with ZAMEK_DB:
        g_ted = nacti_naucene(model.id)
        for klic, typ, emb, vid in pridane:
            if (slozka_vyrezu(klic) / typ / f"{vid}.jpg").exists():
                g_ted.setdefault(klic, {"jmeno": mapa_jmen.get(klic, klic), "plus": [], "minus": []})[typ].append(emb)
        uloz_naucene(g_ted, model.id)
        if prepocitat:
            from .sprava import _prepocitej_naucene
            for k in prepocitat:
                _prepocitej_naucene(k, model)
    if zameny:
        from .zameny import zapis as zapis_zameny
        zapis_zameny(zameny)
    from .statistiky import pricti
    pricti(nauceno=stat["potvrzeno"] + stat["opraveno"] + stat["chyb"])
    hlaseni(_("Prošel jsem {f} nových/opravených fotek: potvrzeno {p}, naučeno z oprav {o}, zapamatované omyly {c}.",
              f=stat["fotek"], p=stat["potvrzeno"], o=stat["opraveno"], c=stat["chyb"]))
    return stat


# ================================================================ změna modelu
def VYREZY_DIR():
    from .databaze import VYREZY
    return VYREZY


def preindexuj(model=None, hlaseni=print):
    """Přepočítá naučené tváře pro (nový) model z uložených 112×112 výřezů."""
    model = model or TvarovyModel()
    d = VYREZY_DIR()
    g = {}
    pocet = 0
    db = Databaze()
    if d.exists():
        for osoba in sorted(p for p in d.iterdir() if p.is_dir()):
            klic = normalizuj(osoba.name)
            z = {"jmeno": db.osoby[klic].jmeno if klic in db.osoby else osoba.name, "plus": [], "minus": []}
            for typ in ("plus", "minus"):
                for f in vyrezy_osoby(klic, typ):
                    img = cv2.imread(str(f))
                    if img is not None:
                        z[typ].append(model.otisk_vyrezu(img))
                        pocet += 1
            if z["plus"] or z["minus"]:
                g[klic] = z
    uloz_naucene(g, model.id)
    if hlaseni:
        hlaseni(_("Naučené tváře přepočítány pro model {m}: {n} výřezů.", m=model.id, n=pocet))
    return pocet
