"""Databáze osob: referenční tváře, soupisky, naučené galerie."""
import csv
import io
import json
import pickle
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

import re
import unicodedata

from .nastaveni import (TVARE, SOUPISKY, NAUCENE, MEZIPAMET, PRIPONY, JAZYKY_POPISKU, jazyk_popisku, normalizuj)
from .i18n import _

GALERIE_SOUBOR = NAUCENE / "galerie.pkl"          # starý název (jen pro převod)
VYREZY = NAUCENE / "vyrezy"                        # 112×112 výřezy naučených tváří (pro přepočet při změně modelu)
CACHE_SOUBOR = MEZIPAMET / "reference.npz"


@dataclass
class Osoba:
    jmeno: str
    popis: str = ""                                  # funkce v jazyce popisků z nastavení (nebo klub)
    skupina: str = ""
    klub: str = ""
    cislo: str = ""
    strana: str = ""
    vlastni_popis: str = ""                          # funkce zadaná u osoby v jazyce popisků (bez doplněného klubu)
    slozka: Path | None = None                       # složka s fotkami
    reference: list = field(default_factory=list)   # cesty k fotkám
    popisy: dict = field(default_factory=dict)       # funkce podle jazyka {"cs": "předseda vlády", "en": "Prime Minister"}
    jmena: dict = field(default_factory=dict)        # jiná podoba jména pro jazyk (např. maďarské pořadí)
    kod: str = ""                                    # kód z Photo Mechanicu (V12, VT…)
    pm: str = ""                                     # text z Photo Mechanicu („brankář X Y z Domácích“) pro {pm}

    def funkce(self, jazyk):
        """Funkce v daném jazyce. Když chybí, NIKDY se nevezme jiný jazyk (do anglického popisku nesmí čeština) –
        jen klub, který je ve všech jazycích stejný."""
        return self.popisy.get(jazyk) or self.klub or ""

    def jmeno_v(self, jazyk):
        return self.jmena.get(jazyk) or self.jmeno


FOTO_PRIPONY = PRIPONY | {".png"}

# ------------------------------------------------------------------ odhad jazyka starých funkcí (bez označení jazyka)
_SLOVA = {
    "en": set("""prime of the and for mayor chairman chairwoman coach head director governor leader member deputy party
              player captain ceo manager spokesman spokeswoman spokesperson secretary ambassador chief former vice speaker
              regional czech slovak hungarian foreign interior defense defence goalkeeper forward defender striker midfielder
              referee owner founder lawmaker opposition actor actress singer artist writer police officer firefighter
              chief president's mp minister's state city council councillor councilor head-coach""".split()),
    "sk": set("""predseda podpredseda predsednicka podpredsednicka vnutra financii hospodarstva ministerka poslankyna
              zahranicnych veci obrany""".split()),
    "cs": set("""starosta starostka ministr ministryne hejtman hejtmanka poslanec poslankyne primator primatorka trener reditel reditelka mluvci kapitan brankar utocnik obrance zpevak
              herec herecka spisovatel kandidat vlady mesta kraje strany hnuti""".split()),
    "hu": set("""miniszter miniszterelnok polgarmester elnok kepviselo edzo igazgato szovivo kapitany jatekos alpolgarmester
              allamtitkar orszaggyulesi parti""".split()),
}


def _bez_diakritiky(t):
    return "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))


def odhad_jazyka(text, vychozi="cs"):
    """Funkce ze starších verzí nemají jazyk. Odhadne ho podle písmen a slov; když nic nenapoví, platí výchozí."""
    vychozi = vychozi if vychozi in JAZYKY_POPISKU else "cs"
    t = str(text or "").lower()
    if not t.strip():
        return vychozi
    if re.search(r"[ľĺŕôä]", t):
        return "sk"
    if re.search(r"[ěřů]", t):
        return "cs"
    if re.search(r"[őűöü]", t):
        return "hu"
    slova = re.findall(r"[a-z'\-]+", _bez_diakritiky(t))
    body = {j: sum(1 for w in slova if w in s) for j, s in _SLOVA.items()}
    nej = max(body, key=body.get)
    if body[nej]:
        if nej == "cs":
            return "sk" if vychozi == "sk" else "cs"
        if nej == "en" and re.search(r"[áíéýščžťďňú]", t):
            pass                                          # „CEO společnosti“ – čeština s anglickým slovem
        else:
            return nej
    if re.search(r"[áíéýščžťďňú]", t):
        return vychozi if vychozi in ("cs", "sk", "hu") else "cs"
    return vychozi


def _klic_jazyka(k, predpona):
    if k.startswith(predpona) and k[len(predpona):] in JAZYKY_POPISKU:
        return k[len(predpona):]
    return None


def rozeber_info(text, vychozi=None):
    """Obsah osoba.txt -> {"strana", "popisy": {jazyk: funkce}, "jmena": {jazyk: jméno}}.
    Řádek „popis:“ bez jazyka (starší verze) platí, jen když žádná jazyková verze není – jazyk se odhadne."""
    info = {"strana": "", "popisy": {}, "jmena": {}}
    stary = ""
    for radek in str(text or "").splitlines():
        if ":" not in radek:
            continue
        k, v = radek.split(":", 1)
        k, v = k.strip().lower(), " ".join(v.split())[:200]
        if k == "popis":
            stary = v
        elif k == "strana":
            info["strana"] = v
        elif (j := _klic_jazyka(k, "popis_")) and v:
            info["popisy"][j] = v
        elif (j := _klic_jazyka(k, "jmeno_")) and v:
            info["jmena"][j] = v
    if stary and not info["popisy"]:
        info["popisy"][odhad_jazyka(stary, vychozi or jazyk_popisku())] = stary
    return info


def text_info(info):
    """-> obsah osoba.txt. Řádek „popis:“ (čeština) zůstává kvůli kolegům se starší verzí programu –
    ti tak nikdy nedostanou anglickou funkci jako českou."""
    popisy = {j: v for j, v in (info.get("popisy") or {}).items() if j in JAZYKY_POPISKU and str(v).strip()}
    jmena = {j: v for j, v in (info.get("jmena") or {}).items() if j in JAZYKY_POPISKU and str(v).strip()}
    radky = [f"popis: {popisy.get('cs', '')}"]
    radky += [f"popis_{j}: {' '.join(str(popisy[j]).split())}" for j in JAZYKY_POPISKU if j in popisy]
    radky += [f"jmeno_{j}: {' '.join(str(jmena[j]).split())}" for j in JAZYKY_POPISKU if j in jmena]
    radky += [f"strana: {' '.join(str(info.get('strana') or '').split())}"]
    return "\n".join(radky) + "\n"


def prazdne_info():
    return {"strana": "", "popisy": {}, "jmena": {}}


def cti_info(slozka: Path, vychozi=None) -> dict:
    """Údaje osoby ze souboru osoba.txt, případně starší popis.txt."""
    p = slozka / "osoba.txt"
    info = rozeber_info(_cti_text(p), vychozi) if p.exists() else prazdne_info()
    pt = slozka / "popis.txt"
    if pt.exists() and not info["popisy"]:
        t = _cti_text(pt).strip()
        if t:
            prvni = t.splitlines()[0].strip()
            info["popisy"][odhad_jazyka(prvni, vychozi or jazyk_popisku())] = prvni
    return info


def zapis_info(slozka: Path, info: dict):
    slozka.mkdir(parents=True, exist_ok=True)
    tmp = slozka / "osoba.txt.tmp"
    tmp.write_text(text_info(info), encoding="utf-8")
    tmp.replace(slozka / "osoba.txt")
    (slozka / "popis.txt").unlink(missing_ok=True)


def sluc_info(moje, cizi):
    """Sloučení údajů po jazycích: doplní se jen to, co u mě chybí. -> (nové info, [(pole, moje, cizí) rozdíly])"""
    nove = {"strana": moje.get("strana", ""), "popisy": dict(moje.get("popisy") or {}), "jmena": dict(moje.get("jmena") or {})}
    rozdily = []
    if cizi.get("strana") and not nove["strana"]:
        nove["strana"] = cizi["strana"]
    elif cizi.get("strana") and normalizuj(cizi["strana"]) != normalizuj(nove["strana"]):
        rozdily.append(("strana", nove["strana"], cizi["strana"]))
    for druh, nazev in (("popisy", "popis"), ("jmena", "jmeno")):
        for j, v in (cizi.get(druh) or {}).items():
            if j not in JAZYKY_POPISKU or not str(v).strip():
                continue
            if not nove[druh].get(j):
                nove[druh][j] = v
            elif normalizuj(v) != normalizuj(nove[druh][j]):
                rozdily.append((f"{nazev} ({j})", nove[druh][j], v))
    return nove, rozdily


from .modely import ZAROVNANI as _ZAROVNANI  # noqa: E402
_VYBRANO_Z_VICE = {}      # klíč fotky -> vybraný otisk (aby se nedetekovalo pořád znovu)


def _vyber_z_vice(model, f, zaznam, jednoduche):
    """Otisk pro referenční fotku s víc obličeji: bez fotek s jedním obličejem největší (jako dřív),
    jinak obličej nejpodobnější těmto fotkám; žádný podobný -> None (fotka se nepoužije)."""
    if not jednoduche:
        return zaznam["emb"]
    ref = np.stack([np.asarray(e, np.float32) for e in jednoduche])
    prah = float(getattr(model, "prahy", {}).get("MOZNA_SHODA", 0.38))
    e0 = np.asarray(zaznam["emb"], np.float32)
    if float(np.max(ref @ e0)) >= prah:
        return zaznam["emb"]
    st = f.stat()
    k = (str(f), st.st_mtime_ns, st.st_size, model.id, len(jednoduche))
    if k not in _VYBRANO_Z_VICE:
        img = cv2.imread(str(f), cv2.IMREAD_COLOR)
        tv = model.najdi(img, max_strana=1600) if img is not None else []
        nej = max(tv, key=lambda t: float(np.max(ref @ np.asarray(t["emb"], np.float32))), default=None)
        _VYBRANO_Z_VICE[k] = nej["emb"] if nej is not None and float(np.max(ref @ np.asarray(nej["emb"], np.float32))) >= prah else None
    return _VYBRANO_Z_VICE[k]


def pocty_tvari(slozka: Path) -> dict:
    """{soubor: počet tváří} pro fotky osoby podle mezipaměti otisků (bez nové detekce).
    Fotky, které mezipaměť nezná (nebo se od té doby změnily), ve výsledku nejsou."""
    vysledek = {}
    try:
        if not CACHE_SOUBOR.exists() or not slozka or not slozka.is_dir():
            return vysledek
        meta, _p = _nacti_npz(CACHE_SOUBOR)
        aktualni = {}
        for f in slozka.iterdir():
            if f.suffix.lower() in FOTO_PRIPONY:
                st = f.stat()
                aktualni[f"{f}|{st.st_mtime_ns}|{st.st_size}"] = f.name
        for klic, pocet, _i in meta:
            casti = str(klic).split("|")
            zbytek = "|".join(casti[2:] if len(casti) > 1 and casti[1][:1] == "z" and casti[1][1:].isdecimal() else casti[1:])
            if zbytek in aktualni:
                vysledek[aktualni[zbytek]] = max(int(pocet), vysledek.get(aktualni[zbytek], 0))
    except Exception:
        return {}
    return vysledek


def dekoduj_text(data: bytes) -> str:
    """Text souboru od fotografa (soupiska CSV, Code Replacements z PM): UTF-8 (i s BOM), UTF-16 (Windows
    „Unicode“, s BOM i bez), jinak Windows-1250 (Excel / Poznámkový blok) a Mac Roman. BOM se nikdy nevrací."""
    import codecs
    data = bytes(data or b"")
    if data.startswith(codecs.BOM_UTF8):
        return data[3:].decode("utf-8", "replace")
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16", "replace").lstrip("\ufeff")
    if len(data) >= 4 and data.count(0) >= len(data) // 4:          # UTF-16 bez BOM: každý druhý bajt nulový
        lichych = data[1::2].count(0)
        return data.decode("utf-16-le" if lichych >= data[0::2].count(0) else "utf-16-be", "replace")
    for kod in ("utf-8", "cp1250", "mac_roman"):
        try:
            return data.decode(kod)
        except UnicodeDecodeError:
            pass
    return data.decode("utf-8", "replace")


def _cti_text(p: Path) -> str:
    return dekoduj_text(p.read_bytes())


def nacti_soupisku(p: Path):
    """CSV: cislo;jmeno[;post] – hlavička nepovinná, oddělovač ; nebo ,"""
    text = _cti_text(p)
    # oddělovač: středník (Excel v češtině), tabulátor (kopie z tabulky) nebo čárka
    pocty = {o: text.count(o) for o in (";", "\t", ",")}
    oddel = max(pocty, key=lambda o: (pocty[o], o == ";", o == "\t"))
    hraci, radky = [], csv.reader(io.StringIO(text), delimiter=oddel)
    while True:
        try:
            radek = [c.strip() for c in next(radky)]
        except StopIteration:
            break
        except csv.Error:                    # poškozený řádek (neuzavřená uvozovka) – zbytek soupisky platí dál
            continue
        if len(radek) < 2 or not radek[0]:
            continue
        cislo = radek[0].lstrip("#").strip()
        if not cislo.isdecimal() or len(cislo) > 9:
            continue  # hlavička nebo nesmysl
        hraci.append((str(int(cislo)), radek[1], radek[2] if len(radek) > 2 else ""))
    return hraci



# ------------------------------------------------------------------ bezpečné ukládání (bez pickle)
# pickle umí při načtení spustit libovolný kód – proto jen čistá data: JSON + numpy pole (allow_pickle=False)
def _uloz_npz(p: Path, meta, pole: dict):
    p.parent.mkdir(parents=True, exist_ok=True)
    buf = io.BytesIO()
    np.savez_compressed(buf, __meta__=np.frombuffer(json.dumps(meta, ensure_ascii=False).encode("utf-8"), np.uint8), **pole)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_bytes(buf.getvalue())
    tmp.replace(p)


def _nacti_npz(p: Path):
    with np.load(p, allow_pickle=False) as z:
        meta = json.loads(bytes(z["__meta__"]).decode("utf-8"))
        return meta, {k: z[k] for k in z.files if k != "__meta__"}


class _BezpecnyUnpickler(pickle.Unpickler):
    """Jen pro jednorázový převod starých souborů (≤ 1.2.0): povolí pouze numpy pole a základní typy."""
    POVOLENE = {("numpy.core.multiarray", "_reconstruct"), ("numpy._core.multiarray", "_reconstruct"),
                ("numpy", "ndarray"), ("numpy", "dtype"), ("numpy.core.multiarray", "scalar"),
                ("numpy._core.multiarray", "scalar"), ("builtins", "dict"), ("builtins", "list")}

    def find_class(self, modul, jmeno):
        if (modul, jmeno) in self.POVOLENE:
            return super().find_class(modul, jmeno)
        raise pickle.UnpicklingError(f"zakázaný typ {modul}.{jmeno}")


def _stary_pickle(p: Path):
    try:
        return _BezpecnyUnpickler(io.BytesIO(p.read_bytes())).load()
    except Exception:
        return None


class Databaze:
    def __init__(self, tvare=True):
        """tvare=False (audit 6 S): bez složek s fotkami – jen soupisky a kódy PM. Stačí, když jde jen o klub
        a číslo osoby (klub se určuje jen ze soupisek a kódů); 1300 složek se pak nemusí číst při každém uložení."""
        self.osoby: dict[str, Osoba] = {}      # klíč = normalizované jméno
        self.soupisky: dict[str, list] = {}    # klub -> [(cislo, jmeno, post)]
        self._tvare = tvare
        self.nacti()

    # ------------------------------------------------------------ načtení
    def nacti(self):
        self.osoby.clear()
        self.soupisky.clear()
        jp = self.jazyk = jazyk_popisku()
        if TVARE.exists() and getattr(self, "_tvare", True):
            for skup in sorted(p for p in TVARE.iterdir() if p.is_dir() and not p.name.startswith(".")):
                for oso in sorted(p for p in skup.iterdir() if p.is_dir() and not p.name.startswith(".")):
                    info = cti_info(oso, jp)
                    o = self._osoba(oso.name, skupina=skup.name)
                    o.popisy, o.jmena = info["popisy"], info["jmena"]
                    o.popis = info["popisy"].get(jp) or o.popis
                    o.vlastni_popis, o.strana, o.slozka = info["popisy"].get(jp, ""), info["strana"], oso
                    o.reference += sorted(f for f in oso.iterdir()
                                          if f.suffix.lower() in FOTO_PRIPONY and not f.name.startswith("."))
        if SOUPISKY.exists():
            for p in sorted(SOUPISKY.glob("*.csv")):
                klub = p.stem
                self.soupisky[klub] = nacti_soupisku(p)
                for cislo, jmeno, post in self.soupisky[klub]:
                    o = self._osoba(jmeno)
                    o.klub, o.cislo = klub, cislo
                    if not o.popis:
                        o.popis = klub
            # kódy z Photo Mechanicu: kód, původní text a i lidé bez čísla (trenéři, hráči bez čísla)
            from .kody import nacti as nacti_kody
            from .pm import nacti_zkratky
            zkr = nacti_zkratky()
            for klub, pred in zkr.items():
                for cislo, jmeno, _p in self.soupisky.get(klub, []):
                    o = self.osoby.get(normalizuj(jmeno))
                    if o and not o.kod and pred:
                        o.kod = f"{pred}{cislo}"
            v_soupisce = {}                     # klub -> normalizovaná jména (dřív se soupiska procházela pro každý kód)
            _kd = nacti_kody()
            for klub, zaz in _kd.items():
                for z in zaz.get("osoby", []) if isinstance(zaz, dict) else []:
                    if not z.get("jmeno"):
                        continue
                    o = self._osoba(z["jmeno"])
                    if not o.klub:
                        if klub not in v_soupisce:
                            v_soupisce[klub] = {normalizuj(j) for _c, j, _p in self.soupisky.get(klub, [])}
                        na_soup = normalizuj(z["jmeno"]) in v_soupisce[klub]
                        # číslo jen ze soupisky (2.8.4) – staré číslo z kódů by dalo špatný kód
                        o.klub, o.cislo = klub, (z.get("cislo", "") if na_soup else "")
                        if not na_soup and z.get("cislo"):
                            z = dict(z, cislo="", kod="")
                    elif o.klub == klub and o.cislo:
                        z = dict(z, cislo=o.cislo)
                    if z.get("kod"):
                        # hráč s číslem: kód = aktuální zkratka klubu + číslo (stejně jako export pro PM),
                        # takže změna zkratky (L → C) platí hned; uložený kód z PM jen pro lidi bez čísla
                        from .kody import kod_osoby
                        o.kod = kod_osoby(klub, z, zkr)
                    if not z.get("pm") and not o.pm and (z.get("post") or zaz.get("pripona")):
                        from .kody import _text_pm      # audit 8 Z: stejný text jako v souboru pro PM
                        z = dict(z, pm=_text_pm(z, zaz.get("pripona", "")))
                    o.pm = z.get("pm", "") or o.pm
                    post = z.get("post", "")
                    if post and not o.popisy.get("cs"):
                        o.popisy = {"cs": post, **o.popisy}
                        if not o.vlastni_popis and jp == "cs":
                            o.popis = o.vlastni_popis = post
                    elif not o.popis:
                        o.popis = klub
            # audit 8 Z: hráč přidaný v aplikaci do klubu z PM – {pm} jako u spoluhráčů („Jan Novák z Vítkovic“)
            from .kody import _text_pm
            for klub, zaz in _kd.items():
                prip = str((zaz or {}).get("pripona") or "").strip() if isinstance(zaz, dict) else ""
                if not prip:
                    continue
                for _c, jmeno, _p in self.soupisky.get(klub, []):
                    o = self.osoby.get(normalizuj(jmeno))
                    if o and o.klub == klub and not o.pm:
                        o.pm = _text_pm({"jmeno": o.jmeno}, prip)

    def _osoba(self, jmeno, skupina=""):
        k = normalizuj(jmeno)
        if k not in self.osoby:
            self.osoby[k] = Osoba(jmeno=jmeno.strip(), skupina=skupina)
        elif skupina and not self.osoby[k].skupina:
            self.osoby[k].skupina = skupina
        return self.osoby[k]

    def skupiny(self):
        if not TVARE.exists():
            return []
        return sorted(p.name for p in TVARE.iterdir() if p.is_dir() and not p.name.startswith("."))

    def najdi_klub(self, nazev):
        n = normalizuj(nazev)
        for k in self.soupisky:
            if normalizuj(k) == n:
                return k
        from .kody import klic_nazvu           # „HC domaci hoste“ = „HC Domácí Hosté“
        kn = klic_nazvu(nazev)
        return next((k for k in self.soupisky if klic_nazvu(k) == kn), None)

    def osoba(self, jmeno):
        return self.osoby.get(normalizuj(jmeno))

    # ------------------------------------------------------------ galerie
    def reference_embeddingy(self, model, hlaseni=None, jen=None):
        """Spočítá (a uloží do mezipaměti) otisky referenčních fotek.
        Vrací dict klíč osoby -> matice, a seznam problémů.
        jen = množina klíčů osob (audit 6 S): spočítá jen je, mezipaměť ostatních zůstane, jak byla."""
        cache = {}
        try:
            if CACHE_SOUBOR.exists():
                meta, pole = _nacti_npz(CACHE_SOUBOR)
                for klic, pocet, idx in meta:
                    cache[klic] = {"emb": pole["emb"][idx] if idx >= 0 else None, "pocet": pocet}
        except Exception:
            cache = {}
        (MEZIPAMET / "reference.pkl").unlink(missing_ok=True)     # stará nebezpečná mezipaměť
        from .nastaveni import nacti_nastaveni
        from . import kompakt
        zmensovat = str(nacti_nastaveni()["ZMENSOVAT_FOTKY"]).lower() in ("ano", "a", "yes", "1", "true")
        nova, vysledek, problemy = {}, {}, []
        self.nove_naucene = {"tvari": 0, "osoby": []}          # nově naučené referenční tváře v tomhle běhu
        # audit 7 L: přejmenování osoby / skupiny a sloučení fotky jen přesune (název, velikost i čas změny zůstanou)
        # – otisk se najde i podle nich, jinak by se celá skupina při dalším popisování počítala znovu
        presunute = {}
        for klic_c, z_c in cache.items():
            try:
                hlava, mt, vel = klic_c.rsplit("|", 2)
                mid, zar, cesta = hlava.split("|", 2)
            except ValueError:
                continue
            presunute[(mid, zar, Path(cesta).name, mt, vel)] = z_c
        for k, o in self.osoby.items():
            if jen is not None and k not in jen:
                continue
            embs, vice = [], []
            for i, f in enumerate(list(o.reference)):
                if not f.exists():
                    continue
                st = f.stat()
                klic = f"{model.id}|z{_ZAROVNANI}|{f}|{st.st_mtime_ns}|{st.st_size}"
                presun = (model.id, f"z{_ZAROVNANI}", f.name, str(st.st_mtime_ns), str(st.st_size))
                if klic in cache:
                    zaznam = cache[klic]
                elif presun in presunute:
                    zaznam = presunute[presun]
                else:
                    if hlaseni:
                        hlaseni(_("Učím se tvář: {o} – {f}", o=o.jmeno, f=f.name))
                    self.nove_naucene["tvari"] += 1
                    if o.jmeno not in self.nove_naucene["osoby"]:
                        self.nove_naucene["osoby"].append(o.jmeno)
                    img = cv2.imread(str(f), cv2.IMREAD_COLOR)
                    zaznam = {"emb": None, "pocet": 0}
                    tv = []
                    if img is not None:
                        tv = model.najdi(img, max_strana=1600)
                        zaznam["pocet"] = len(tv)
                        if tv:
                            nejvetsi = max(tv, key=lambda t: t["box"][2] * t["box"][3])
                            zaznam["emb"] = nejvetsi["emb"]
                    if img is not None and zmensovat and kompakt.potrebuje_zmensit(f):
                        try:
                            f = kompakt.zmensi(f, img=img, tvare=tv)
                            o.reference[i] = f
                            st = f.stat()
                            klic = f"{model.id}|z{_ZAROVNANI}|{f}|{st.st_mtime_ns}|{st.st_size}"
                        except OSError:
                            pass
                nova[klic] = zaznam
                if zaznam["emb"] is None:
                    problemy.append(_("{o}: na fotce {f} nebyla nalezena tvář", o=o.jmeno, f=f.name))
                elif zaznam["pocet"] > 1:
                    vice.append((klic, f))
                    problemy.append(_("{o}: na fotce {f} je víc tváří ({n}) – použita největší; správnou vyber v úpravě osoby", o=o.jmeno, f=f.name, n=zaznam["pocet"]))
                else:
                    embs.append(np.asarray(zaznam["emb"], np.float32))
            # fotka s víc obličeji, kde fotograf ještě nevybral: největší obličej nemusí být ten člověk
            # (soused v popředí). Když má osoba i fotky s jedním obličejem, vezme se obličej, který se jim podobá;
            # když se nepodobá žádný, fotka se nepoužije (jinak by z člověka byl „magnet“ na souseda).
            for klic, f in vice:
                e = _vyber_z_vice(model, f, nova[klic], embs)
                if e is not None:
                    nova[klic] = {"emb": e, "pocet": nova[klic]["pocet"]}
                    embs.append(np.asarray(e, np.float32))
            if embs:
                vysledek[k] = np.stack(embs)
        if jen is not None:
            if all(cache.get(k) is z for k, z in nova.items()):
                return vysledek, problemy          # nic nového – mezipaměť se nepřepisuje
            nova = {**cache, **nova}
        try:
            meta, embs = [], []
            for klic, z in nova.items():
                idx = -1
                if z["emb"] is not None:
                    idx = len(embs)
                    embs.append(np.asarray(z["emb"], np.float32))
                meta.append([klic, int(z["pocet"]), idx])
            _uloz_npz(CACHE_SOUBOR, meta, {"emb": np.stack(embs) if embs else np.zeros((0, 1), np.float32)})
        except OSError:
            pass
        return vysledek, problemy


def _aktivni_model():
    from .modely import aktivni_id
    return aktivni_id("tvare")


def galerie_soubor(model_id=None):
    return NAUCENE / f"galerie-{model_id or _aktivni_model()}.npz"


def nacti_naucene(model_id=None):
    """klíč osoby -> {"jmeno":..., "plus":[emb float32], "minus":[emb float32]} pro daný model."""
    model_id = model_id or _aktivni_model()
    p = galerie_soubor(model_id)
    if not p.exists():
        stary = p.with_suffix(".pkl")
        if not stary.exists() and GALERIE_SOUBOR.exists() and model_id == "sface-2021dec":
            stary = GALERIE_SOUBOR
        if stary.exists():                          # převod ze starší verze (bezpečně, jen numpy data)
            g = _stary_pickle(stary)
            if isinstance(g, dict):
                try:
                    uloz_naucene({str(k): z for k, z in g.items() if isinstance(z, dict)}, model_id)
                except Exception:
                    pass
            stary.unlink(missing_ok=True)
    if p.exists():
        try:
            meta, pole = _nacti_npz(p)
            g = {}
            for k, z in meta.items():
                g[k] = {"jmeno": z.get("jmeno", k),
                        "plus": [e.astype(np.float32) for e in pole.get(f"p{z['i']}", [])],
                        "minus": [e.astype(np.float32) for e in pole.get(f"m{z['i']}", [])]}
            # otisky jiné délky (jiný model, poškozená nebo podvržená data) by shodily rozpoznávání –
            # platí jen ty s délkou, kterou má většina (a jen konečná čísla)
            from collections import Counter
            delky = Counter(e.shape[0] for z in g.values() for t in ("plus", "minus") for e in z[t]
                            if getattr(e, "ndim", 0) == 1)
            if delky:
                d = delky.most_common(1)[0][0]
                for z in g.values():
                    for t in ("plus", "minus"):
                        z[t] = [e for e in z[t] if getattr(e, "ndim", 0) == 1 and e.shape[0] == d and np.all(np.isfinite(e))]
            # 2.8.4: klíče uložené staršími verzemi s rozloženou diakritikou (NFD z Finderu) → NFC, jinak by se
            # naučené tváře těchto lidí po aktualizaci nenašly; stejný člověk pod oběma zápisy se spojí
            if any(normalizuj(k) != k for k in g):
                spojene = {}
                for k, z in g.items():
                    nk = normalizuj(k)
                    if nk in spojene:
                        spojene[nk]["plus"] += z["plus"]
                        spojene[nk]["minus"] += z["minus"]
                    else:
                        spojene[nk] = z
                g = spojene
            return g
        except Exception:
            pass
    return {}


def uloz_naucene(g, model_id=None):
    """Ukládá se v float16 (polovina místa, přesnost pro rozpoznání stačí)."""
    p = galerie_soubor(model_id)
    meta, pole = {}, {}
    for i, (k, z) in enumerate(g.items()):
        meta[k] = {"jmeno": z.get("jmeno", k), "i": i}
        for typ, zn in (("plus", "p"), ("minus", "m")):
            e = [np.asarray(x, np.float16).ravel() for x in z.get(typ, [])]
            if e:
                pole[f"{zn}{i}"] = np.stack(e)
    _uloz_npz(p, meta, pole)


def slozka_vyrezu(klic):
    from .sprava import _cisty
    return VYREZY / (_cisty(klic) or "_")


def id_vyrezu(vyrez):
    """Id výřezu = začátek SHA1 jeho JPEGu (stejné jako název souboru u uloz_vyrez)."""
    import hashlib
    ok, buf = cv2.imencode(".jpg", vyrez, [cv2.IMWRITE_JPEG_QUALITY, 90])
    return hashlib.sha1(buf.tobytes(), usedforsecurity=False).hexdigest()[:16] if ok else None


def uloz_vyrez(klic, typ, vyrez):
    """Uloží 112×112 výřez naučené tváře (≈ 4 kB). Duplicitní výřezy se neukládají."""
    import hashlib
    ok, buf = cv2.imencode(".jpg", vyrez, [cv2.IMWRITE_JPEG_QUALITY, 90])
    if not ok:
        return None
    d = slozka_vyrezu(klic) / typ
    from .nastaveni import zaznamenej_zmenu
    zaznamenej_zmenu()                                 # učení / Kontrola během synchronizace (audit 2 B)
    d.mkdir(parents=True, exist_ok=True)
    p = d / (hashlib.sha1(buf.tobytes(), usedforsecurity=False).hexdigest()[:16] + ".jpg")
    if not p.exists():
        p.write_bytes(buf.tobytes())
        if typ == "minus":
            from .sprava import plati_omyl
            plati_omyl(klic, p)
    return p


def vyrezy_osoby(klic, typ):
    d = slozka_vyrezu(klic) / typ
    return sorted(d.glob("*.jpg")) if d.exists() else []
