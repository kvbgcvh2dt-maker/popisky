"""Hlavní logika: rozpoznání osob na snímku, sestavení popisku, zápis, učení."""
import base64
import csv
import hashlib
import json
import re
import shutil
import time
from pathlib import Path

import cv2
import numpy as np

from . import dresy
from . import nastaveni as N
from .databaze import Databaze, nacti_naucene, uloz_naucene, uloz_vyrez, vyrezy_osoby
from .metadata import ExifTool
from .nastaveni import (HOTOVO, MEZIPAMET, PRIPONY, ZAZNAMY, Akce, nacti_nastaveni, nastaveni_explicitni, normalizuj,
                        normalizuj_format, normalizuj_znacky)
from .tvare import TvarovyModel, podobnost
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


def formatuj_jmeno(fmt, osoba, jmeno, jazyk=None):
    """jazyk = jazyk popisku: funkce i podoba jména se vezmou v něm (chybějící funkce zůstane prázdná)."""
    t = normalizuj_format(fmt)
    if osoba and jazyk:
        jmeno = osoba.jmena.get(jazyk) or jmeno
        funkce = osoba.funkce(jazyk)
    else:
        funkce = osoba.popis if osoba else ""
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
        self._barvy_soubor = MEZIPAMET / f"barvy-{''.join(c for c in akce.nazev if c.isalnum() or c in ' -_')[:80]}.json"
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

    @staticmethod
    def nacti_obraz(soubor):
        return cv2.imread(str(soubor), cv2.IMREAD_REDUCED_COLOR_2)

    # ------------------------------------------------------------ rozpoznání
    def rozpoznej_tvar(self, emb, prisneji=0.0):
        """-> (klíč osoby | None, úroveň 'jista'/'mozna'/None, skóre)
        prisneji: o kolik zvýšit prahy (malá tvář, dav lidí)."""
        if not self.galerie:
            return None, None, 0.0
        skore = sorted(((podobnost(emb, g), k) for k, g in self.galerie.items()), reverse=True)
        # „tohle není on“: když je tvář blíž zapamatovanému omylu než fotkám toho člověka, kandidát vypadává
        # (dřív ho program navrhl znovu jako „možná X“) a bere se další v pořadí
        platne = [(sk, k) for sk, k in skore if not (k in self.minus and float(np.max(self.minus[k] @ emb)) > sk)]
        if not platne:
            return None, None, skore[0][0]
        s1, k1 = platne[0]
        s2 = platne[1][0] if len(platne) > 1 else -1
        mimo = 0 if k1 in self.v_akci else self.n["NAVIC_MIMO_AKCI"]
        mozna = self.n["MOZNA_SHODA"] + prisneji + mimo          # politik na hokeji jen při opravdu velké podobnosti
        prah = self.n["JISTA_SHODA"] + mimo + prisneji
        if s1 >= prah and s1 - s2 >= self.n["ODSTUP"]:
            return k1, "jista", s1
        if s1 >= mozna:
            return k1, "mozna", s1
        return None, None, s1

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

    def rozpoznej_dres(self, img, box):
        """Číslo dresu, případně příjmení na zádech. -> (klíč | None, číslo | None, důvod, zdroj, texty OCR)"""
        x, y, w, h = box
        H, W = img.shape[:2]
        x0, y0 = max(0, int(x - w * 0.05)), max(0, int(y))
        x1, y1 = min(W, int(x + w * 1.05)), min(H, int(y + h * 0.8))
        if x1 - x0 < 8 or y1 - y0 < 8:
            return None, None, "", "", []
        r = dresy.precti_dres(img[y0:y1, x0:x1], self.n["JISTOTA_CISLA"])
        cisla, texty = r["cisla"], r["texty"][:15]
        if not cisla and not r["slova"]:
            return None, None, "", "", texty
        rgb = dresy.barva_dresu(img, box)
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

    MALA_TVAR = 70          # px (v obrázku pro rozpoznání): menší tváře se rozpoznávají přísněji
    DAV = 12                # od kolika tváří je to dav (fanoušci) – přísnější rozpoznání

    PUBLIKUM_HLAVNICH = 4   # u publika se zkusí poznat jen pár největších tváří (výrazný člověk v popředí)

    PUBLIKUM_DOMINANTNI = 2.0      # tvář aspoň 2× větší než běžná tvář v davu = hlavní osoba, ne publikum

    def _publikum_od(self):
        try:
            return max(0, int(float(self.n.get("PUBLIKUM_OD", 20))))
        except (TypeError, ValueError):
            return 20

    def _publikum(self, img, tvare):
        """Fotka publika (fanoušci, sál): žádné dresy ani neznámé osoby, nic ke kontrole.
        Jméno dostane jen výrazná tvář v popředí, kterou program pozná jistě."""
        H, W = img.shape[:2]
        out = []
        for t in sorted(tvare, key=lambda t: -t["box"][2])[:self.PUBLIKUM_HLAVNICH]:
            tx, ty, tw, th = t["box"]
            if not t.get("overeno", True) or tw < max(self.n["MIN_TVAR"], 0.04) * W:
                continue
            fk, uroven, sk = self.rozpoznej_tvar(t["emb"], self._prisneji(t, True))
            if uroven != "jista":
                continue
            bx0, by0 = max(0.0, tx - tw * 1.5), max(0.0, ty)
            out.append({"box": (bx0, by0, min(W, tx + tw * 2.5) - bx0, min(H, ty + th * 6) - by0), "postava": False,
                        "tvar": t, "hlavni": True, "osoba": fk, "zdroj": _("tvář"), "typ": "tvar", "navrh": None,
                        "problem": "", "cislo": "", "ocr": [], "skore": round(sk, 3), "_uroven": uroven})
        return out

    def analyzuj(self, img):
        H, W = img.shape[:2]
        tvare = self.model.najdi(img)
        self.posledni_publikum = False
        lim = self._publikum_od()
        if lim and len(tvare) >= lim:
            # publikum = hodně tváří podobné velikosti; hráč / řečník v popředí před plnou tribunou
            # (tvář výrazně větší než ostatní) se popisuje normálně – včetně čísel dresů
            sirky = sorted(t["box"][2] for t in tvare)
            if sirky[-1] < self.PUBLIKUM_DOMINANTNI * sirky[len(sirky) // 2]:
                self.posledni_publikum = True
                return self._publikum(img, tvare)
        dav = len(tvare) >= self.DAV
        # otisk jako zátylek / logo / rozmazaná plocha = není to tvář, kterou jde rozpoznat (neukazuje se ani jako neznámý)
        tvare = [t for t in tvare if not self.model.je_sum(t["emb"])]
        # nález, který neprošel ověřením (ucho, ruka, logo), se bere jen když ho program bezpečně pozná – i s rezervou
        tvare = [t for t in tvare if t.get("overeno", True)
                 or self.rozpoznej_tvar(t["emb"], self._prisneji(t, dav) + self.SLABY_PRISNEJI)[1] == "jista"]
        postavy = dresy.najdi_postavy(img) if (self.tymy and dresy.DOSTUPNE) else []
        subjekty = [{"box": b, "postava": True, "tvar": None} for b in postavy]
        # přiřaď tváře k postavám – k té, jejíž střed je tváři nejblíž (u překrývajících se hráčů)
        for t in sorted(tvare, key=lambda t: -t["box"][2]):
            tx, ty, tw, th = t["box"]
            cx, cy = tx + tw / 2, ty + th / 2
            nej, nej_d = None, None
            for s in subjekty:
                x, y, w, h = s["box"]
                if s["postava"] and s["tvar"] is None and x <= cx <= x + w and y <= cy <= y + h * 0.45:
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
            s["skore"] = round(sk, 3)
            ck, cislo, duvod, zdroj_c = (None, None, "", "")
            # dres čteme u postav i u samotných tváří (detail, hráč v zákrytu) – oblast pod tváří
            if s["hlavni"] and cist_dresy and (s["postava"] or uroven != "jista"):
                ck, cislo, duvod, zdroj_c, s["ocr"] = self.rozpoznej_dres(img, s["box"])
                s["cislo"] = cislo or ""
            if uroven == "jista":
                s["osoba"], s["zdroj"], s["typ"] = fk, _("tvář"), "tvar"
                o = self.db.osoby.get(fk)
                if s["postava"] and o and o.klub and not ck:
                    self.uc_barvu(o.klub, dresy.barva_dresu(img, s["box"]))   # poznaný podle tváře
                if ck and ck != fk:
                    s["problem"] = _("tvář = {a}, ale číslo {c} = {b}", a=self.jmeno(fk), c=cislo, b=self.jmeno(ck))
            elif ck:
                s["osoba"], s["zdroj"], s["typ"] = ck, zdroj_c or _("číslo {c}", c=cislo), "cislo"
            elif uroven == "mozna":
                s["navrh"] = fk
                s["problem"] = _("nejistá shoda: možná {a}", a=self.jmeno(fk))
            elif duvod:
                s["problem"] = duvod
            elif s["hlavni"]:
                s["problem"] = _("neznámá osoba") + (_(" (číslo {c} není na soupisce)", c=cislo) if cislo else "")
            s["_uroven"] = uroven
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
        zminene = najdi_v_textu(text, self.db, {k for k, _ in self.tymy} or None)
        if not zminene:
            return []
        zname = {s["osoba"] for s in subjekty if s.get("osoba")}
        zbyle = [k for k in zminene if k not in zname]
        volne = sorted((s for s in subjekty if s.get("hlavni") and not s.get("osoba") and s.get("tvar") is not None),
                       key=lambda s: s["box"][0])

        def sedi(s, k):
            """Člověka, kterého program zná podle tváře, nepřiřadí tváři, která mu vůbec není podobná
            (např. agenturní popisek zmiňuje někoho jiného, než je na fotce)."""
            g = self.galerie.get(k)
            return g is None or podobnost(s["tvar"]["emb"], g) >= self.n["MOZNA_SHODA"]
        if zbyle and volne and len(zbyle) == len(volne) and all(sedi(s, k) for s, k in zip(volne, zbyle)):
            for s, k in zip(volne, zbyle):
                s.update(osoba=k, zdroj=_("popisek ve fotce"), typ="popisek", problem="", navrh=None)
            return []
        zbyle = [k for k in zbyle if k not in self.galerie]     # známé tváře, které na fotce nejsou, nepřidávat
        if zbyle and len(volne) == 1:
            nav = [k for k in zbyle if k == volne[0].get("navrh")]
            if nav:
                volne[0].update(osoba=nav[0], zdroj=_("popisek ve fotce"), typ="popisek", problem="", navrh=None)
                zbyle.remove(nav[0])
                volne = []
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
        if not nanecisto and not self.na_miste and cil.exists() and not znovu:
            return None
        if self.lze_preskocit(soubor, znovu):
            return None
        t0 = time.time()
        if img is None:                                     # img = fotka načtená předem na pozadí
            img = self.nacti_obraz(soubor)
        if img is None:
            raise ValueError(_("nelze načíst obrázek"))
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
        H, W = img.shape[:2]
        puvodni = self.et.precti(soubor)

        publikum = False
        if nacteny is not None and (not nanecisto or any(x.get("rucne") for x in nacteny.get("subjekty", []))):
            # zápis podle načtení (včetně oprav z Kontroly) – žádné nové rozpoznávání
            subj = nacteny.get("subjekty", [])
            _velke_tvare_hlavni(subj)
            navic = [k for k in nacteny.get("z_popisku", []) if k in self.db.osoby]
            pocet_osob = len(subj)
            publikum = bool(nacteny.get("publikum"))
        else:
            subjekty = self.analyzuj(img)
            publikum = bool(getattr(self, "posledni_publikum", False))
            # jména, která fotograf už napsal do popisku (třeba kódem v Photo Mechanicu)
            navic = self.z_popisku(subjekty, puvodni.get("popisek", ""))
            pocet_osob = len(subjekty)

            def norm_box(s):
                x, y, w, h = s["tvar"]["box"] if s["tvar"] is not None else s["box"]
                return [round(max(0.0, x / W), 4), round(max(0.0, y / H), 4), round(w / W, 4), round(h / H, 4)]
            subj = [{
                "x": round(float(s["box"][0] + s["box"][2] / 2), 1), "hlavni": bool(s["hlavni"]),
                "osoba": s["osoba"], "navrh": s["navrh"], "zdroj": s["zdroj"], "problem": s["problem"],
                "typ": s.get("typ", ""), "b": norm_box(s), "tvar": s["tvar"] is not None,
                "e": emb_kod(s["tvar"]["emb"]) if s["tvar"] is not None else None,
                **({"pp": round(float(s["_pp"]), 3)} if s.get("_pp") is not None else {}),
                **({"t": s["ocr"]} if s.get("ocr") else {}),
            } for s in subjekty if s["hlavni"] or s["osoba"] or s["tvar"] is not None and s["tvar"]["box"][2] >= 0.01 * W]

        _velke_tvare_hlavni(subj)
        hlavni = sorted((s for s in subj if s.get("hlavni") or s.get("osoba")), key=lambda s: s["x"])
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
        if (chybi := chybejici_funkce(self.akce.format_jmena, [self.db.osoby.get(k) for k in klice], jf)):
            problemy.append(text_chybi_funkce(chybi, jf))
        jmena_text = spoj_jmena(jmena, self.akce.zleva, self.akce.spojka)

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

        kontrola = self.n["KLICOVE_SLOVO_KONTROLA"]
        slova = list(self.akce.klicova_slova) + [self.jmeno(k) for k in klice]
        slova += list(dict.fromkeys(self.db.osoby[k].klub for k in klice if self.db.osoby.get(k) and self.db.osoby[k].klub))
        # klíčová slova, která fotograf u fotky upravil v Kontrole (přidaná navíc / odebraná)
        _z0 = nacteny or minule or {}
        rucne_slova, bez_slov = list(_z0.get("slova_rucne") or []), list(_z0.get("slova_bez") or [])
        slova = [x for x in dict.fromkeys(slova + rucne_slova) if x not in bez_slov]
        if problemy:
            slova.append(kontrola)
        if not nanecisto:
            self.et.zapis(cil, popisek=popisek, osoby=[self.jmeno(k) for k in klice],
                          pridat_slova=slova, pole=self.pole,
                          odebrat_slova=([x for x in (minule or {}).get("slova", []) + bez_slov if x not in slova]
                                         + ([] if problemy else [kontrola])),
                          dalsi=self._dalsi_vyplnena(nahrady, jmena_text))

        # záznam pro Kontrolu a pozdější učení – jen hlavní osoby, otisky ve float16 (pár stovek bajtů)
        zapsana_slova = [self.jmeno(k) for k in klice] + list(dict.fromkeys(
            self.db.osoby[k].klub for k in klice if self.db.osoby.get(k) and self.db.osoby[k].klub))
        zaznam = {
            "v": 3, "m": self.model.id, "cesta": str(soubor if nanecisto else cil), "soubor": soubor.name,
            "akce": self.akce.nazev, "nauceno": None, "cas": time.time(), "sablona": sablona, "nahrady": nahrady,
            "kontrola": problemy, "slova": zapsana_slova,
            "popisek": popisek if popisek is not None else puvodni["popisek"], "subjekty": subj,
            "z_popisku": navic, "puvodni_popisek": puvodni.get("popisek", "")[:2000], "jmena_text": jmena_text,
        }
        if rucne_slova or bez_slov:
            zaznam["slova_rucne"], zaznam["slova_bez"] = rucne_slova, bez_slov
            zaznam["slova"] = [x for x in dict.fromkeys(zapsana_slova + rucne_slova) if x not in bez_slov]
        if nanecisto:
            zaznam["nanecisto"] = True
        if publikum:
            zaznam["publikum"] = True
        zp.write_text(json.dumps(zaznam, separators=(",", ":")), encoding="utf-8")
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
               ke_kontrole=1 if problemy else 0)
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


def s_predcitanim(soubory, p, znovu=False):
    """Prochází fotky a další fotku přitom čte z disku a dekóduje na pozadí, zatímco se rozpoznává ta předchozí
    (OpenCV při čtení uvolní zámek Pythonu, takže to běží opravdu souběžně). Vrací (soubor, obraz nebo None)."""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(1) as ex:
        cekajici = {}

        def zadej(i):
            if i < len(soubory) and not p.lze_preskocit(soubory[i], znovu):
                cekajici[i] = ex.submit(p.nacti_obraz, soubory[i])

        zadej(0)
        for i, f in enumerate(soubory):
            zadej(i + 1)
            img = None
            if i in cekajici:
                try:
                    img = cekajici.pop(i).result()
                except Exception:
                    img = None
            yield f, img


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
def naucit(hlaseni=print):
    """Projde popsané fotky (podle záznamů), porovná opravené popisky s návrhy a rozšíří galerie."""
    db = Databaze()
    n = nacti_nastaveni()
    et = ExifTool()
    stat = {"fotek": 0, "potvrzeno": 0, "opraveno": 0, "chyb": 0}
    mapa_jmen = {k: o.jmeno for k, o in db.osoby.items()}

    model = TvarovyModel()
    gal = nacti_naucene(model.id)
    cache_vyrezu = {}

    def vyrez_pro(soubor, emb):
        """Najde ve fotce tvář s daným otiskem a vrátí její 112×112 výřez (pro budoucí modely)."""
        if soubor not in cache_vyrezu:
            img = cv2.imread(str(soubor), cv2.IMREAD_REDUCED_COLOR_2)
            cache_vyrezu.clear()
            cache_vyrezu[soubor] = model.najdi(img, s_vyrezem=True) if img is not None else []
        nej = max(cache_vyrezu[soubor], key=lambda t: float(t["emb"] @ emb), default=None)
        return nej["vyrez"] if nej is not None and float(nej["emb"] @ emb) > 0.9 else None

    def pridej(klic, typ, emb, soubor=None):
        if typ == "plus" and model.je_sum(np.asarray(emb, np.float32)):
            return                       # zátylek / logo se jako tvář nenaučí
        v = vyrez_pro(soubor, np.asarray(emb, np.float32)) if soubor is not None else None
        if soubor is not None and v is None:
            return                       # naučené = vždy s výřezem, aby bylo v Databázi vidět (a dalo se smazat)
        z = gal.setdefault(klic, {"jmeno": mapa_jmen.get(klic, klic), "plus": [], "minus": []})
        z[typ].append(np.asarray(emb, dtype=np.float32))
        z[typ] = z[typ][-n["MAX_NAUCENYCH"]:]
        if v is not None:
            uloz_vyrez(klic, typ, v)

    from .kompakt import smaz_stare_zaznamy
    smaz_stare_zaznamy(int(n["ZAZNAMY_DNU"]))
    try:
        for zp in sorted(ZAZNAMY.glob("*.json")) if ZAZNAMY.exists() else []:
            try:
                zaznam = json.loads(zp.read_text(encoding="utf-8"))
            except Exception:
                continue
            soubor = Path(zaznam["cesta"]) if zaznam.get("cesta") else HOTOVO / zaznam.get("akce", "") / zaznam.get("soubor", "")
            if not soubor.is_file():
                continue
            if zaznam.get("m", "sface-2021dec") != model.id:
                continue                     # záznam z jiného modelu – otisky nejsou porovnatelné
            meta = et.precti(soubor)
            text = normalizuj(meta["popisek"])
            if text:
                pozice = {k: text.find(k) for k in mapa_jmen if k in text}
            else:
                pozice = {normalizuj(o): i for i, o in enumerate(meta["osoby"]) if normalizuj(o) in mapa_jmen}
            finalni = sorted(pozice, key=pozice.get)
            if zaznam.get("nauceno") == finalni:
                continue
            stat["fotek"] += 1
            subj = [dict(s, emb=emb_dekod(s.get("e", s.get("emb")))) for s in zaznam["subjekty"]]
            subj = [s for s in subj if s["emb"] is not None]
            vysvetleno = set()
            zbyle = []
            for s in subj:
                k = s.get("osoba")
                if k and k in finalni:
                    pridej(k, "plus", s["emb"], soubor); vysvetleno.add(k); stat["potvrzeno"] += 1
                else:
                    # omyl jen u jména, které program do popisku napsal a fotograf ho smazal; správně poznaný
                    # člověk v pozadí v popisku nebyl nikdy – to není omyl
                    if k and s.get("hlavni"):
                        pridej(k, "minus", s["emb"], soubor); stat["chyb"] += 1
                    if s["hlavni"]:
                        zbyle.append(s)
            # jména, která v popisku byla už před popsáním (bez tváře na fotce – trenér, autor citace), se k neznámé
            # tváři nepřiřazují: hrozilo by naučit cizí obličej
            nevysvetlena = [k for k in finalni if k not in vysvetleno and k not in (zaznam.get("z_popisku") or [])]
            if nevysvetlena and len(nevysvetlena) == len(zbyle):
                for k, s in zip(nevysvetlena, sorted(zbyle, key=lambda s: s["x"])):
                    pridej(k, "plus", s["emb"], soubor); stat["opraveno"] += 1
            zaznam["nauceno"] = finalni
            zp.write_text(json.dumps(zaznam, separators=(",", ":")), encoding="utf-8")
    finally:
        et.zavri()
    uloz_naucene(gal, model.id)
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
