"""Databáze osob: referenční tváře, soupisky, naučené galerie."""
import csv
import io
import io
import json
import pickle
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from .nastaveni import (TVARE, SOUPISKY, NAUCENE, MEZIPAMET, PRIPONY, normalizuj)
from .i18n import _

GALERIE_SOUBOR = NAUCENE / "galerie.pkl"          # starý název (jen pro převod)
VYREZY = NAUCENE / "vyrezy"                        # 112×112 výřezy naučených tváří (pro přepočet při změně modelu)
CACHE_SOUBOR = MEZIPAMET / "reference.npz"


@dataclass
class Osoba:
    jmeno: str
    popis: str = ""
    skupina: str = ""
    klub: str = ""
    cislo: str = ""
    strana: str = ""
    vlastni_popis: str = ""                          # popis zadaný u osoby (bez doplněného klubu)
    slozka: Path | None = None                       # složka s fotkami
    reference: list = field(default_factory=list)   # cesty k fotkám


FOTO_PRIPONY = PRIPONY | {".png"}


def cti_info(slozka: Path) -> dict:
    """Údaje osoby ze souboru osoba.txt (popis:, strana:), případně starší popis.txt."""
    info = {"popis": "", "strana": ""}
    p = slozka / "osoba.txt"
    if p.exists():
        for radek in _cti_text(p).splitlines():
            if ":" in radek:
                k, v = radek.split(":", 1)
                k = k.strip().lower()
                if k in info:
                    info[k] = v.strip()
    pt = slozka / "popis.txt"
    if pt.exists() and not info["popis"]:
        t = _cti_text(pt).strip()
        info["popis"] = t.splitlines()[0].strip() if t else ""
    return info


def zapis_info(slozka: Path, popis: str, strana: str):
    slozka.mkdir(parents=True, exist_ok=True)
    (slozka / "osoba.txt").write_text(f"popis: {popis.strip()}\nstrana: {strana.strip()}\n", encoding="utf-8")
    (slozka / "popis.txt").unlink(missing_ok=True)


def _cti_text(p: Path) -> str:
    data = p.read_bytes()
    for kod in ("utf-8-sig", "cp1250", "mac_roman"):
        try:
            return data.decode(kod)
        except UnicodeDecodeError:
            pass
    return data.decode("utf-8", "replace")


def nacti_soupisku(p: Path):
    """CSV: cislo;jmeno[;post] – hlavička nepovinná, oddělovač ; nebo ,"""
    text = _cti_text(p)
    oddel = ";" if text.count(";") >= text.count(",") else ","
    hraci = []
    for radek in csv.reader(io.StringIO(text), delimiter=oddel):
        radek = [c.strip() for c in radek]
        if len(radek) < 2 or not radek[0]:
            continue
        cislo = radek[0].lstrip("#").strip()
        if not cislo.isdigit():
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
    def __init__(self):
        self.osoby: dict[str, Osoba] = {}      # klíč = normalizované jméno
        self.soupisky: dict[str, list] = {}    # klub -> [(cislo, jmeno, post)]
        self.nacti()

    # ------------------------------------------------------------ načtení
    def nacti(self):
        self.osoby.clear()
        self.soupisky.clear()
        if TVARE.exists():
            for skup in sorted(p for p in TVARE.iterdir() if p.is_dir() and not p.name.startswith(".")):
                for oso in sorted(p for p in skup.iterdir() if p.is_dir() and not p.name.startswith(".")):
                    info = cti_info(oso)
                    o = self._osoba(oso.name, skupina=skup.name)
                    o.popis = info["popis"] or o.popis
                    o.vlastni_popis, o.strana, o.slozka = info["popis"], info["strana"], oso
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
        return None

    def osoba(self, jmeno):
        return self.osoby.get(normalizuj(jmeno))

    # ------------------------------------------------------------ galerie
    def reference_embeddingy(self, model, hlaseni=None):
        """Spočítá (a uloží do mezipaměti) otisky referenčních fotek.
        Vrací dict klíč osoby -> matice, a seznam problémů."""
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
        for k, o in self.osoby.items():
            embs = []
            for i, f in enumerate(list(o.reference)):
                if not f.exists():
                    continue
                st = f.stat()
                klic = f"{model.id}|{f}|{st.st_mtime_ns}|{st.st_size}"
                if klic in cache:
                    zaznam = cache[klic]
                else:
                    if hlaseni:
                        hlaseni(_("Učím se tvář: {o} – {f}", o=o.jmeno, f=f.name))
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
                            klic = f"{model.id}|{f}|{st.st_mtime_ns}|{st.st_size}"
                        except OSError:
                            pass
                nova[klic] = zaznam
                if zaznam["emb"] is None:
                    problemy.append(_("{o}: na fotce {f} nebyla nalezena tvář", o=o.jmeno, f=f.name))
                else:
                    embs.append(np.asarray(zaznam["emb"], np.float32))
                    if zaznam["pocet"] > 1:
                        problemy.append(_("{o}: na fotce {f} je víc tváří ({n}) – použita největší", o=o.jmeno, f=f.name, n=zaznam["pocet"]))
            if embs:
                vysledek[k] = np.stack(embs)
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


def uloz_vyrez(klic, typ, vyrez):
    """Uloží 112×112 výřez naučené tváře (≈ 4 kB). Duplicitní výřezy se neukládají."""
    import hashlib
    ok, buf = cv2.imencode(".jpg", vyrez, [cv2.IMWRITE_JPEG_QUALITY, 90])
    if not ok:
        return None
    d = slozka_vyrezu(klic) / typ
    d.mkdir(parents=True, exist_ok=True)
    p = d / (hashlib.sha1(buf.tobytes(), usedforsecurity=False).hexdigest()[:16] + ".jpg")
    if not p.exists():
        p.write_bytes(buf.tobytes())
    return p


def vyrezy_osoby(klic, typ):
    d = slozka_vyrezu(klic) / typ
    return sorted(d.glob("*.jpg")) if d.exists() else []
