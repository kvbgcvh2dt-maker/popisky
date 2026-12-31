"""Soupiska z dokumentu: zápis o utkání (fotka z telefonu nebo PDF) -> Code Replacements pro Photo Mechanic.

1. extrahuj_slova(cesta)  – slova s polohou na stránce (macOS: Apple Vision / PDFKit, jinak pdftotext / tesseract)
2. rozeber(slova)          – týmy, hráči (číslo, jméno, brankář), trenéři, soutěž, datum, místo
3. radky_cr(tym)           – řádky „V12<TAB>Jan Novák z Domácích“

Rozbor je záměrně tolerantní: výsledek se zobrazí v tabulce, kde ho fotograf zkontroluje a opraví.
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

from .nastaveni import jmeno_prijmeni

PRIPONY_FOTO = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".tif", ".tiff", ".webp"}


# ------------------------------------------------------------------ 1) slova z dokumentu
def _slovo(t, x0, y0, x1, y1, p):
    return {"t": t, "x0": float(x0), "y0": float(y0), "x1": float(x1), "y1": float(y1), "p": int(p)}


def _pdf_pdfkit(cesta):
    """macOS: text PDF i s polohou každého znaku (bez OCR – přesné)."""
    import Quartz  # noqa: F401  (PDFKit je v pyobjc-framework-Quartz)
    from Foundation import NSURL
    from Quartz import PDFDocument
    doc = PDFDocument.alloc().initWithURL_(NSURL.fileURLWithPath_(str(cesta)))
    if doc is None:
        raise ValueError("PDF nejde otevřít")
    slova = []
    for p in range(doc.pageCount()):
        page = doc.pageAtIndex_(p)
        box = page.boundsForBox_(0)                 # kPDFDisplayBoxMediaBox
        W, H = box.size.width, box.size.height
        text = page.string() or ""
        akt, b = "", None
        for i, ch in enumerate(text):
            if ch.isspace():
                if akt:
                    slova.append(_slovo(akt, b[0] / W, 1 - b[3] / H, b[2] / W, 1 - b[1] / H, p))
                akt, b = "", None
                continue
            r = page.characterBoundsAtIndex_(i)
            x0, y0, x1, y1 = r.origin.x, r.origin.y, r.origin.x + r.size.width, r.origin.y + r.size.height
            if b is not None and (x0 < b[0] - 2 or abs(y0 - b[1]) > max(4, (y1 - y0))):    # nový řádek uvnitř „slova“
                slova.append(_slovo(akt, b[0] / W, 1 - b[3] / H, b[2] / W, 1 - b[1] / H, p))
                akt, b = "", None
            akt += ch
            b = [x0, y0, x1, y1] if b is None else [min(b[0], x0), min(b[1], y0), max(b[2], x1), max(b[3], y1)]
        if akt:
            slova.append(_slovo(akt, b[0] / W, 1 - b[3] / H, b[2] / W, 1 - b[1] / H, p))
    return slova


def _pdf_na_obrazky(cesta, dpi=200):
    """Naskenované PDF (bez textu): stránky jako obrázky (macOS: PDFKit)."""
    from Foundation import NSURL
    from Quartz import PDFDocument
    doc = PDFDocument.alloc().initWithURL_(NSURL.fileURLWithPath_(str(cesta)))
    out = []
    for p in range(min(doc.pageCount(), 10)):            # zápis o utkání má 1–2 strany; ochrana paměti
        page = doc.pageAtIndex_(p)
        box = page.boundsForBox_(0)
        k = min(dpi / 72, 4000 / max(box.size.width, box.size.height, 1))   # delší strana nejvýš 4000 px
        img = page.thumbnailOfSize_forBox_((box.size.width * k, box.size.height * k), 0)
        tiff = img.TIFFRepresentation()
        out.append(bytes(tiff))
    return out


def _vision(data, p=0, jazykove_opravy=True):
    """Apple Vision OCR (macOS): slova s polohou. data = bajty obrázku (JPEG, HEIC, PNG, TIFF…).
    jazykove_opravy=False: druhé čtení jednoho řádku – osamocené číslo se nesmí „opravit“ na písmeno."""
    import Vision
    from Foundation import NSData
    req = Vision.VNRecognizeTextRequest.alloc().init()
    for nastav in (lambda: req.setRecognitionLevel_(0), lambda: req.setUsesLanguageCorrection_(jazykove_opravy),
                   lambda: req.setRecognitionLanguages_(["cs-CZ", "sk-SK", "en-US"])):
        try:
            nastav()
        except Exception:
            pass
    h = Vision.VNImageRequestHandler.alloc().initWithData_options_(NSData.dataWithBytes_length_(data, len(data)), None)
    ok = h.performRequests_error_([req], None)
    if isinstance(ok, tuple) and ok and ok[0] is False:
        raise RuntimeError(str(ok[1]))
    slova = []
    for obs in req.results() or []:
        kand = (obs.topCandidates_(1) or [None])[0]
        if kand is None:
            continue
        text = str(kand.string())
        bb = obs.boundingBox()
        sklon = None                                      # směr řádku na fotce (naklonění), jen když ho Vision zná
        try:
            l, r = obs.topLeft(), obs.topRight()
            if r.x - l.x > 0.01:
                sklon = -(r.y - l.y) / (r.x - l.x)
        except Exception:
            pass
        for m in re.finditer(r"\S+", text):
            box = None
            try:
                r = kand.boundingBoxForRange_error_((m.start(), m.end() - m.start()), None)
                r = r[0] if isinstance(r, tuple) else r
                if r is not None:
                    box = r.boundingBox()
            except Exception:
                box = None
            if box is not None:
                x0, y0, w, hh = box.origin.x, box.origin.y, box.size.width, box.size.height
            else:                                         # odhad podle pořadí znaků
                n = max(1, len(text))
                x0 = bb.origin.x + bb.size.width * m.start() / n
                w = bb.size.width * (m.end() - m.start()) / n
                y0, hh = bb.origin.y, bb.size.height
            slova.append(_slovo(m.group(0), x0, 1 - (y0 + hh), x0 + w, 1 - y0, p) | ({"sklon": sklon} if sklon else {}))
    return slova


def _pdftotext(cesta):
    html = subprocess.run(["pdftotext", "-bbox", str(cesta), "-"], capture_output=True, text=True, timeout=60).stdout
    slova, p, W, H = [], -1, 1.0, 1.0
    for radek in html.splitlines():
        m = re.search(r'<page width="([\d.]+)" height="([\d.]+)"', radek)
        if m:
            p += 1
            W, H = float(m.group(1)), float(m.group(2))
            continue
        m = re.search(r'xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>', radek)
        if m:
            import html as _h
            slova.append(_slovo(_h.unescape(m.group(5)), float(m.group(1)) / W, float(m.group(2)) / H,
                                float(m.group(3)) / W, float(m.group(4)) / H, p))
    return slova


def _tesseract(cesta, p=0):
    import cv2
    img = cv2.imread(str(cesta))
    H, W = img.shape[:2]
    jazyk = "ces+eng" if "ces" in subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True).stdout else "eng"
    tsv = subprocess.run(["tesseract", str(cesta), "-", "-l", jazyk, "--psm", "11", "tsv"],
                         capture_output=True, text=True, timeout=180).stdout
    slova = []
    for radek in tsv.splitlines()[1:]:
        c = radek.split("\t")
        if len(c) < 12 or not c[11].strip():
            continue
        try:
            if float(c[10]) < 30:
                continue
            x, y, w, h = (int(v) for v in c[6:10])
        except ValueError:
            continue
        slova.append(_slovo(c[11].strip(), x / W, y / H, (x + w) / W, (y + h) / H, p))
    return slova


def _obrazek(data, cesta=None):
    """Fotka pro výřezy (BGR, otočená podle EXIF jako ve Vision). HEIC neumí OpenCV přečíst, převede ho sips."""
    import cv2
    import numpy as np
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None and cesta and shutil.which("sips"):
        out = Path(cesta).with_name(Path(cesta).stem + "_vyrez.jpg")
        try:
            subprocess.run(["sips", "-s", "format", "jpeg", str(cesta), "--out", str(out)], capture_output=True, timeout=30)
            img = cv2.imread(str(out)) if out.exists() else None
        finally:
            out.unlink(missing_ok=True)
    return img


def _jpeg(img):
    import cv2
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 95])[1].tobytes()


def _docti(slova, obrazek, cti):
    """Nepřečtené řádky zkusí přečíst ještě jednou z výřezu. Když se to nepovede, platí první čtení."""
    try:
        from . import zapis_kontrola as ZK
        return ZK.docti(slova, obrazek, cti)
    except Exception as e:  # noqa: BLE001
        from . import diagnostika as DG
        DG.zapis_vyjimku("druhé čtení řádků zápisu", e)
        return slova


def _precteno(slova):
    """Kolik hráčů se ze slov pozná (s číslem i jménem, registrace je navíc) – měřítko, které čtení je lepší."""
    if len(slova) < 20:
        return 0
    radky = _radky(slova)
    return sum(1 + 0.5 * h["ma_reg"] for h in _hraci(radky, _kotvy(radky), slova))


def _cti_fotku(fotka, cti, p=0):
    """Přečte fotku, i když je zápis nakloněný, vyfocený zešikma nebo na boku. fotka() -> BGR nebo None, volá se jen při potřebě;
    cti(img) -> slova, None = původní soubor. Vrátí (slova, funkce na fotku, která slovům odpovídá). Rovnou fotku nemění."""
    from . import zapis_srovnani as SR

    def srovnane(slova, fotka):
        M = SR.matice(slova)
        if M is None:
            return slova, fotka
        rovna, hotova = SR.srovnej(slova, M), []

        def rovna_fotka():
            if not hotova:
                img = fotka()
                hotova.append(None if img is None else SR.srovnej_fotku(img, M))
            return hotova[0]
        sikmo = SR.sikmo(M)
        # u hodně nakloněné fotky se v původních řádcích čísla spojují s cizími jmény, jejich počet se proto nedá brát vážně
        if _precteno(rovna) < _precteno(slova) * (0.6 if sikmo > 0.1 else 1):
            return slova, fotka
        if sikmo > 0.1 and rovna_fotka() is not None:       # víc než asi 6°: text na srovnané fotce se čte líp
            znovu = cti(rovna_fotka())
            if _precteno(znovu) > _precteno(rovna):
                rovna = znovu
        return rovna, rovna_fotka

    puvodni = cti(None)
    slova, obr = srovnane(puvodni, fotka)
    if _precteno(slova) >= 5 or len(puvodni) < 20:
        return slova, obr
    img = fotka()                                                 # nic se nepoznalo: zápis může ležet na boku nebo vzhůru nohama
    for otoc in (1, 3, 2) if img is not None else ():
        import numpy as np
        otocena = np.ascontiguousarray(np.rot90(img, otoc))
        s, o = srovnane(cti(otocena), lambda: otocena)
        if _precteno(s) >= 5:
            return s, o
    return slova, obr


def _bezpecne_srovnane(fotka, cti, p=0):
    """_cti_fotku, a když srovnání selže, obyčejné čtení."""
    try:
        return _cti_fotku(fotka, cti, p)
    except Exception as e:  # noqa: BLE001
        from . import diagnostika as DG
        DG.zapis_vyjimku("srovnání nakloněného zápisu", e)
        return cti(None), fotka


def extrahuj_slova(cesta):
    """Slova z fotky nebo PDF. Vrátí (slova, způsob)."""
    cesta = Path(cesta)
    pdf = cesta.suffix.lower() == ".pdf"
    if sys.platform == "darwin":
        if pdf:
            slova = _pdf_pdfkit(cesta)
            if len(slova) >= 30:
                return slova, "PDF (text)"
            slova, strany = [], []
            for p, data in enumerate(_pdf_na_obrazky(cesta)):
                s, fotka = _bezpecne_srovnane(lambda data=data: _obrazek(data),
                                              lambda img, data=data, p=p: _vision(data if img is None else _jpeg(img), p), p)
                slova += s
                strany.append(fotka)
            return _docti(slova, lambda p: strany[p](), lambda png: _vision(png, 0, False)), "PDF (rozpoznaný sken)"
        data = cesta.read_bytes()
        slova, fotka = _bezpecne_srovnane(lambda: _obrazek(data, cesta), lambda img: _vision(data if img is None else _jpeg(img)))
        return _docti(slova, lambda p: fotka(), lambda png: _vision(png, 0, False)), "fotka (Apple Vision)"
    if pdf and shutil.which("pdftotext"):
        return _pdftotext(cesta), "PDF (pdftotext)"
    if not pdf and shutil.which("tesseract"):
        return _tesseract(cesta), "fotka (tesseract)"
    raise RuntimeError("Rozpoznání textu funguje jen na macOS.")


def nahled_zapisu(cesta, max_px=1600):
    """JPEG náhled zápisu (fotka i první stránka PDF) pro historii – aby šlo jména porovnat s originálem.
    Když nejde udělat, vrátí None (historie se uloží i bez náhledu)."""
    cesta = Path(cesta)
    try:
        if sys.platform == "darwin" and shutil.which("sips"):          # umí i HEIC a PDF
            out = cesta.with_name(cesta.stem + "_nahled.jpg")
            subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "75", "-Z", str(max_px),
                            str(cesta), "--out", str(out)], capture_output=True, timeout=60)
            if out.exists():
                b = out.read_bytes()
                out.unlink(missing_ok=True)
                if b:
                    return b
        import cv2
        if cesta.suffix.lower() == ".pdf":
            if not shutil.which("pdftoppm"):
                return None
            pref = cesta.with_name(cesta.stem + "_str")
            subprocess.run(["pdftoppm", "-jpeg", "-f", "1", "-l", "1", "-scale-to", str(max_px), str(cesta), str(pref)],
                           capture_output=True, timeout=60)
            hotove = sorted(cesta.parent.glob(pref.name + "*.jpg"))
            if not hotove:
                return None
            b = hotove[0].read_bytes()
            for f in hotove:
                f.unlink(missing_ok=True)
            return b
        img = cv2.imread(str(cesta))
        if img is None:
            return None
        h, w = img.shape[:2]
        k = max_px / max(h, w)
        if k < 1:
            img = cv2.resize(img, (round(w * k), round(h * k)), interpolation=cv2.INTER_AREA)
        return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 75])[1].tobytes()
    except Exception:
        return None


# ------------------------------------------------------------------ 2) řádky
_SLEPENE = [re.compile(x, re.I) for x in (
    r"^(dom[aá]c[ií]|hostuj[ií]c[ií])(t[yý]m)(\([AB]\))?$", r"^(t[yý]m)(\([AB]\))$", r"^(hr[aá][cč]i)(dom[aá]c[ií]|host[eé])$",
    r"^([^\W\d_]{3,})(\((?:LS|K|A|C)\).*)$",                    # „Jan(LS)“
    r"^[NB]?(\d{8})[.,]((?:19|20)\d\d)?\D*$")]                 # „91234567, 2021“ = ID a ročník v sestavě FAČR


def _rozdel(s):
    """Slepené slovo na části (polohy podle počtu znaků)."""
    for v in _SLEPENE:
        m = v.match(s["t"])
        if m:
            k = (s["x1"] - s["x0"]) / len(s["t"])
            return [dict(s, t=m[i], x0=s["x0"] + k * m.start(i), x1=s["x0"] + k * m.end(i)) for i in range(1, len(m.groups()) + 1) if m[i]]
    return [s]


def _radky(slova):
    """Slova do řádků i na mírně šikmé fotce: slovo navazuje na řádek, jehož poslední slovo je vlevo a ve stejné výšce."""
    vysledek = []
    cista = []
    for s in (x for s in slova for x in _rozdel(s)):      # čáry tabulky, které OCR přečte jako „|“, „[“, „_“
        t = s["t"].strip("|[]\\_—–=‘’'\"“”„{}")
        if t and re.search(r"\w", t):
            cista.append(dict(s, t=t))
    slova = cista
    for p in sorted({s["p"] for s in slova}):
        na_strane = sorted((s for s in slova if s["p"] == p), key=lambda s: s["x0"])
        if not na_strane:
            continue
        vysky = sorted(s["y1"] - s["y0"] for s in na_strane)
        vh = vysky[len(vysky) // 2] or 0.01
        radky = []
        for s in na_strane:
            cy = (s["y0"] + s["y1"]) / 2
            nej, nej_d = None, None
            for r in radky:
                posl = r[-1]
                if posl["x0"] > s["x0"]:
                    continue
                d = abs((posl["y0"] + posl["y1"]) / 2 - cy)
                mezera = s["x0"] - posl["x1"]
                if d < 0.55 * vh and mezera < 0.5 and (nej is None or d < nej_d):
                    nej, nej_d = r, d
            if nej is not None:
                nej.append(s)
            else:
                radky.append([s])
        radky.sort(key=lambda r: min((x["y0"] + x["y1"]) / 2 for x in r))
        vysledek += radky
    return vysledek


def _cy(s):
    return (s["y0"] + s["y1"]) / 2


_STOP = re.compile(r"^(střelci|strelci|tresty|osobní|osobni|funkcionáři|funkcionari|souhrn|evidence|rozhodčí|rozhodci|"
                   r"góly|goly|branky|pořadatelé|poradatele)$", re.I)
# audit 8 Z: „Náhradníci“ uprostřed soupisky týmu není konec sekce – náhradníci patří k týmu nad nimi
_DOMA = re.compile(r"^(domácí|domaci|domácích|domáci|home)$", re.I)
_HOSTE = re.compile(r"^(hosté|hoste|hostující|hostujici|hostů|away|hostia)$", re.I)
_ROLE = [("asistent trenéra brankářů", "asistent trenéra brankářů"), ("trenér brankářů", "trenér brankářů"),
         ("kondiční trenér", "kondiční trenér"), ("asistent trenéra", "asistent trenéra"), ("hlavní trenér", "trenér"),
         ("trenér", "trenér"), ("asistent", "asistent trenéra"), ("vedoucí týmu", "vedoucí týmu"), ("vedoucí", "vedoucí týmu"),
         ("lékař", "lékař"), ("masér", "masér"), ("fyzioterapeut", "fyzioterapeut"), ("kustod", "kustod"),
         ("tiskový mluvčí", "tiskový mluvčí")]
_ROLE_KODY = {"trenér": "T", "trenér brankářů": "TB", "kondiční trenér": "TK", "vedoucí týmu": "VT", "lékař": "L",
              "masér": "M", "fyzioterapeut": "F", "kustod": "K", "tiskový mluvčí": "TM", "asistent trenéra brankářů": "ATB"}
_SLOVO_JMENA = re.compile(r"^[^\W\d_][^\W\d_'’\-.]*(?:[-'’´`][^\W\d_]+)*(?:(?<=[dtlDTL])['’´`])?$")   # „LET'“ = přečtené „LEŤ“


def _bez(t):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c)).casefold()


def _kotvy(radky):
    """Nadpisy týmů (Hráči domácí / Hostující tým) a konce sekcí (Střelci, Funkcionáři…)."""
    kotvy = []
    for r in radky:
        slova = [s["t"].strip(":,.()") for s in r]
        for i, s in enumerate(r):
            w = slova[i]
            if _STOP.match(w):
                typ = "stop"
                # „Funkcionáři a pořadatelé domácí“ – sekce funkcionářů daného týmu
                zbytek = slova[i + 1:i + 5]
                tym = "A" if any(_DOMA.match(x) for x in zbytek) else ("B" if any(_HOSTE.match(x) for x in zbytek) else None)
                if _bez(w).startswith("funkcionar") and tym:
                    typ = "staff"
                kotvy.append({"typ": typ, "tym": tym, "x": s["x0"], "y": _cy(s), "p": s["p"]})
            elif _bez(w) in ("tym", "team") and i + 1 < len(slova) and slova[i + 1] in ("A", "B") \
                    and r[i + 1]["t"].startswith("("):
                kotvy.append({"typ": "tym", "tym": slova[i + 1], "x": r[max(0, i - 1)]["x0"], "y": _cy(s), "p": s["p"]})
            elif _DOMA.match(w) or _HOSTE.match(w):
                if i + 1 < len(slova) and _bez(slova[i + 1]) in ("tym", "team"):
                    continue                          # „Domácí tým (A)“ – kotvu přidá „tým (A)“
                pred = _bez(slova[i - 1]) if i else ""
                if pred.startswith("funkcionar") or pred in ("a", "porad", "poradatele") or pred.startswith("strelci") \
                        or pred.startswith("tresty"):
                    continue
                kotvy.append({"typ": "tym", "tym": "A" if _DOMA.match(w) else "B", "x": r[max(0, i - 1)]["x0"] if
                              pred in ("hraci", "hráči") else s["x0"], "y": _cy(s), "p": s["p"]})
    return _dopln_kotvy(radky, kotvy)


def _dopln_kotvy(radky, kotvy):
    """Nadpis týmu se nepřečetl: v zápisu jsou právě dvě tabulky hráčů, první (horní nebo levá) patří domácím."""
    if {k["tym"] for k in kotvy if k["typ"] == "tym"} >= {"A", "B"}:
        return kotvy
    vsude = [{"typ": "tym", "tym": "?", "x": x / 5, "y": -1, "p": 0} for x in range(6)]
    hraci = sorted((h for h in _hraci(radky, vsude, None) if h["reg"]), key=lambda h: (h["p"], h["y"]))
    sloupce = []
    for h in hraci:
        sl = next((s for s in sloupce if s[-1]["p"] == h["p"] and abs(s[-1]["x"] - h["x"]) < 0.1), None)
        sl.append(h) if sl else sloupce.append([h])
    tabulky = []
    for sl in sorted(sloupce, key=lambda s: (s[0]["p"], s[0]["x"])):
        rozdily = sorted(b["y"] - a["y"] for a, b in zip(sl, sl[1:]))
        roztec, cast = rozdily[len(rozdily) // 3] if rozdily else 0, [sl[0]]
        for a, b in zip(sl, sl[1:]):
            if b["y"] - a["y"] > 4.5 * roztec:                        # mezi tabulkami jsou podpisy a hlavička
                tabulky.append((cast, roztec))
                cast = []
            cast.append(b)
        tabulky.append((cast, roztec))
    tabulky = [t for t in tabulky if len(t[0]) >= 5]
    if len(tabulky) != 2:
        return kotvy
    ma = [_tym_pro(t[0]["s"], kotvy) for t, _r in tabulky]
    ma = [k["tym"] if k and k["typ"] == "tym" else None for k in ma]
    for i, tym in enumerate("AB"):
        if ma[i] != tym and ma[1 - i] in (None, "BA"[i], tym if i else None):
            t, roztec = tabulky[i]
            kotvy.append({"typ": "tym", "tym": tym, "x": t[0]["x"], "y": t[0]["y"] - 2.2 * roztec, "p": t[0]["p"]})
    return kotvy


def _tym_pro(s, kotvy, sirka_sloupce=0.22):
    """Ke kterému týmu slovo patří: nejbližší kotva nad ním ve stejném sloupci (i z předchozí stránky)."""
    nad = [k for k in kotvy if (k["p"] < s["p"] or (k["p"] == s["p"] and k["y"] < _cy(s) + 0.002))
           and abs(k["x"] - s["x0"]) < sirka_sloupce]
    if not nad:
        return None
    k = max(nad, key=lambda k: (k["p"], k["y"]))
    return k


_NE_NAZEV = re.compile(r"^(góly|goly|gól|tresty|pozitivní|pozitivni|negativní|negativni|post|č\.|registrace|příjmení|"
                       r"prijmeni|jméno|jmeno|souhrn|hráči|hraci|stadion|výsledek|vysledek|rozhodčí)$", re.I)


def _nazvy_tymu(radky):
    """Názvy týmů: slova vpravo od „Domácí“ / „Hosté“ / „tým (A)“ (ve stejném řádku nebo o řádek výš/níž)."""
    slova = [w for r in radky for w in r]
    vysky = sorted(w["y1"] - w["y0"] for w in slova) or [0.01]
    vh = vysky[len(vysky) // 2]
    nazvy = {}
    for r in radky:
        texty = [w["t"].strip(":") for w in r]
        for i, w in enumerate(texty):
            if _DOMA.match(w) or _HOSTE.match(w):
                tym = "A" if _DOMA.match(w) else "B"
                pred = _bez(texty[i - 1]) if i else ""
                if pred in ("hraci", "funkcionari", "poradatele", "strelci", "a") or pred.startswith("tresty"):
                    continue
                konec = i
                if i + 2 < len(texty) and _bez(texty[i + 1]) in ("tym", "team") and texty[i + 2].strip("()") in ("A", "B"):
                    konec = i + 2
            elif _bez(w) in ("tym", "team") and i + 1 < len(texty) and texty[i + 1].strip("()") in ("A", "B") \
                    and r[i + 1]["t"].startswith("(") and not (i and (_DOMA.match(texty[i - 1]) or _HOSTE.match(texty[i - 1]))):
                tym, konec = texty[i + 1].strip("()"), i + 1
            else:
                continue
            if tym in nazvy:
                continue
            a = r[konec]
            dalsi = [x for x in r[konec + 1:] if _DOMA.match(x["t"].strip(":")) or _HOSTE.match(x["t"].strip(":"))]
            x_max = min([a["x1"] + 0.36] + [x["x0"] for x in dalsi])
            stitek = {id(x) for x in r[i:konec + 1]}
            kand = [x for x in slova if x["p"] == a["p"] and a["x1"] - 0.06 < x["x0"] < x_max and id(x) not in stitek
                    and abs(_cy(x) - _cy(a)) < 1.7 * vh]
            ids = {id(x) for x in kand}
            kand = [x for r2 in radky for x in r2 if id(x) in ids]      # po řádcích (i šikmých), zleva
            cast = []
            for x in kand:
                t = x["t"]
                if _NE_NAZEV.match(t.strip(":()")) or (t.startswith("(") and t not in ("(A)", "(B)")):
                    break
                cast.append(t)
            text = " ".join(cast)
            text = re.sub(r"\(\s*[AB]\s*\)", "", text)
            text = re.sub(r"(^|\s)[\dA-Z]*\d[\dA-Z]*(?=\s|$)", " ", text)        # registrační čísla klubu
            text = re.sub(r"[,\s]*\b(a\.\s?s\.|z\.\s?s\.|s\.\s?r\.\s?o\.|o\.\s?s\.|spol\.)\s*,?", " ", text, flags=re.I)
            text = " ".join(w for w in text.replace(" - ", " ").split() if w != "-").strip(" ,-")
            if sum(1 for w in text.split() if len([c for c in w if c.isalpha()]) >= 3) >= 1 and len(text) >= 4:
                nazvy[tym] = _hezky_nazev(text)
    return nazvy


def _hezky_nazev(t):
    """„FK TEPLICE“ -> „FK Teplice“ (zkratky klubu zůstanou velkými)."""
    out = []
    for w in t.split():
        if w.isupper() and len(w) > 3 and w.isalpha():
            w = w.capitalize()
        out.append(w)
    return " ".join(out)


_ZNACKA_POSTU = re.compile(r"^(GK|BR|KAP|NAHR)$")      # brankář, kapitán, náhradník za jménem hráče


def _je_jmeno(w):
    return bool(_SLOVO_JMENA.match(w)) and not (len(w) == 1)


def _hraci(radky, kotvy, slova_vse):
    """Řádky „číslo  Příjmení Jméno  (tagy)  ID  [post]“."""
    hraci = []
    for ir, r in enumerate(radky):
        for i, s in enumerate(r):
            if not re.fullmatch(r"\d{1,2}", s["t"]):
                continue
            # číslo musí začínat buňku: vlevo od něj na řádku nic blízko (jinak je to ID, minuta…)
            if i and s["x0"] - r[i - 1]["x1"] < 0.012:
                continue
            jm, j = [], i + 1
            while j < len(r) and len(jm) < 4 and _je_jmeno(r[j]["t"].strip(",")) and r[j]["x0"] - (r[j - 1]["x1"]) < 0.05 \
                    and not (jm and _ZNACKA_POSTU.match(r[j]["t"].strip(","))):     # audit 8 Z: „NOVÁK Jan GK“ – GK není jméno
                jm.append(r[j]["t"].strip(","))
                j += 1
            if not jm:
                continue
            k = _tym_pro(s, kotvy)
            if not k or k["typ"] != "tym":
                continue
            # zalomené jméno v buňce („Lichtenberg“ / „Kryštof (LS)“): pokračování na dalším řádku pod jménem
            if len(jm) == 1:
                x_jm = r[i + 1]["x0"]
                for r2 in radky[ir + 1:ir + 3]:
                    if any(re.fullmatch(r"\d{1,2}", w["t"]) and w["x0"] < x_jm for w in r2):
                        break                                    # další řádek je už další hráč
                    pod = [w for w in r2 if abs(w["x0"] - x_jm) < 0.03 and w["p"] == s["p"]
                           and 0 < _cy(w) - _cy(s) < 4 * (s["y1"] - s["y0"]) and _je_jmeno(w["t"].strip(","))]
                    if pod:
                        jm.append(pod[0]["t"].strip(","))
                        break
            if len(jm) < 2:
                continue
            zbytek, reg = [], None
            for w in r[j:j + 6]:                     # audit 8 Z: jen buňky tohoto hráče – ne „GK“ hráče z vedlejšího sloupce
                if re.fullmatch(r"\d{1,2}", w["t"]):
                    break
                zbytek.append(w["t"])
                if reg is None and re.fullmatch(r"\d{7,12}", w["t"]):
                    reg = w
            post = ""
            if any(w.upper() in ("GK", "G", "B", "BR", "BR.") for w in zbytek if not re.search(r"\d", w)) and \
                    any(w.upper() == "GK" for w in zbytek):
                post = "brankář"
            hraci.append({"tym": k["tym"], "cislo": str(int(s["t"])), "slova": jm, "post": post, "x": s["x0"], "y": _cy(s), "p": s["p"],
                          "xj": r[i + 1]["x0"], "s": s, "reg": reg, "ma_reg": bool(reg),
                          "pozor": {"typ": "odhad", "n": str(int(s["t"]))} if s.get("nejiste") else None})
    return hraci


def _trenri(radky, kotvy):
    """Funkce + jméno („Trenér Frťala Zdenko“, nebo „Trenér“ a pod ním „Jiří Weintritt“)."""
    out = []
    for ir, r in enumerate(radky):
        texty = [w["t"].strip(":,") for w in r]
        low = [_bez(t) for t in texty]
        for i in range(len(r)):
            for nazev, funkce in _ROLE:
                n = _bez(nazev).split()
                if low[i:i + len(n)] != n:
                    continue
                jm, j = [], i + len(n)
                while j < len(r) and re.fullmatch(r"\d|/|zdravotn[ií]k|\(?[a-z]\)?", low[j]):
                    j += 1                                   # „Asistent 1“, „Lékař / Zdravotník“
                while j < len(r) and len(jm) < 3 and _je_jmeno(texty[j]) and not (
                        jm and r[j]["x0"] - r[j - 1]["x1"] > 0.05) and not any(      # další sloupec už ke jménu nepatří
                        low[j:j + len(_bez(x).split())] == _bez(x).split() for x, _f in _ROLE):
                    jm.append(texty[j])
                    j += 1
                pod = None
                if len(jm) < 2:                              # jméno zalomené, nebo až na dalším řádku
                    x_od = r[j]["x0"] if j < len(r) else r[i]["x0"]
                    for r2 in radky[ir + 1:ir + 3]:
                        kand = [w for w in r2 if w["p"] == r[i]["p"] and abs(w["x0"] - x_od) < 0.08 and _je_jmeno(w["t"].strip(",:"))]
                        kand = [w for w in kand if 0 < _cy(w) - _cy(r[i]) < 0.04]
                        if kand:
                            pod = [w["t"].strip(",:") for w in sorted(kand, key=lambda w: w["x0"])][:3 - len(jm)]
                            break
                    if pod:
                        jm += pod
                if len(jm) < 2:
                    break
                k = _tym_pro(r[i], kotvy)
                if k and k.get("tym"):
                    out.append({"tym": k["tym"], "post": funkce, "slova": jm, "x": r[i]["x0"], "y": _cy(r[i]),
                                "p": r[i]["p"], "pod": bool(pod) and len(pod) == len(jm)})
                break
    # stejný člověk vícekrát (víc rolí) -> jednou
    vid, uniq = set(), []
    for t in out:
        klic = (t["tym"], " ".join(t["slova"]).casefold())
        if klic not in vid:
            vid.add(klic)
            uniq.append(t)
    return uniq


_PREDLOZKY = {"de", "da", "di", "do", "dos", "du", "la", "le", "van", "von", "der", "den", "el", "al"}


def _jmeno_z_poradi(slova, prijmeni_prvni):
    """[„ZHUKOV“, „Maksim“] -> „Maksim Zhukov“; [„Trmal“, „Matouš“] + příjmení první -> „Matouš Trmal“."""
    velka = [w.isupper() and len(w) > 1 for w in slova]
    if any(velka) and not all(velka):
        return jmeno_prijmeni(" ".join(slova))
    if prijmeni_prvni and len(slova) >= 2:
        n = 1                                                # „De Azevedo Dyjan Carlos“ -> „Dyjan Carlos De Azevedo“
        while n < len(slova) - 1 and slova[n - 1].casefold() in _PREDLOZKY:
            n += 1
        slova = slova[n:] + slova[:n]
    return jmeno_prijmeni(" ".join(slova))


def _metadata(radky):
    text = "\n".join(" ".join(w["t"] for w in r) for r in radky)
    out = {}
    den = r"(\d{1,2})\.\s?(\d{1,2})\.\s?(\d{4})"          # den zápasu má přednost před datem tisku v záhlaví
    m = re.search(r"\b(?:Den|Datum)\b:?\s*" + den, text) or re.search(den, text)
    if m:
        out["datum"] = f"{int(m.group(1))}.{int(m.group(2))}.{m.group(3)}"
    m = re.search(r"Soutěž:?\s*(.+?)(?:\s+(?:Místo|Kolo|Číslo|Datum)\b|$)", text, re.M)
    if m:
        out["soutez"] = " ".join(m.group(1).split())[:80]
    m = re.search(r"Kolo:?\s*(\d+)", text)
    if m:
        out["kolo"] = m.group(1)
    m = re.search(r"(?:Místo|Stadion):?\s*(.+?)(?:\s+(?:Datum|Výsledek|Den)\b|$)", text, re.M)
    if m:
        out["misto"] = " ".join(m.group(1).split()).strip(" ,")[:80]
    return out


def rozeber(slova):
    """-> {"tymy": [{"tym": "A", "nazev", "lide": [{"cislo","jmeno","post"}]}], "info": {...}}"""
    radky = _radky(slova)
    kotvy = _kotvy(radky)
    from . import zapis_kontrola as ZK
    hraci = ZK.dopln_radky(radky, kotvy, _hraci(radky, kotvy, slova))
    ZK.brankari_facr(slova, hraci)
    treneri = _trenri(radky, kotvy)
    nazvy = _nazvy_tymu(radky)
    # pořadí jmen: VELKÉ příjmení poznáme samo; jinak tabulky „Příjmení a jméno“ = příjmení první
    texty = " ".join(_bez(w["t"]) for w in slova)
    # u nečitelné hlavičky pomůže značka „(LS)“ za jménem – má ji jen zápis FAČR, a ten píše příjmení první
    prijmeni_prvni = "prijmeni" in texty or sum(1 for w in slova if _bez(w["t"]).strip("()[]{}.,") == "ls") >= 5
    velka_prijmeni = sum(1 for h in hraci if any(w.isupper() and len(w) > 1 for w in h["slova"])) > len(hraci) / 2
    tymy = []
    for t in ("A", "B"):
        lide, cisla = [], {}
        for h in hraci:
            if h["tym"] != t:
                continue
            jmeno, pozor, cislo = _jmeno_z_poradi(h["slova"], prijmeni_prvni), h.get("pozor"), h["cislo"]
            if cislo in cisla:                               # druhý hráč se stejným číslem = jedno je špatně přečtené
                if not h["ma_reg"] or cisla[cislo] == jmeno:
                    continue
                pozor, cislo = {"typ": "dvakrat", "n": cislo, "j": cisla[cislo]}, ""
            if cislo:
                cisla[cislo] = jmeno
            lide.append({"cislo": cislo, "jmeno": jmeno, "post": h["post"]} | ({"pozor": pozor} if pozor else {})
                        | ({"brankar": True} if h.get("brankar") else {}))
        hracu = len(lide)
        for tr in treneri:
            if tr["tym"] == t:
                # u hokejového zápisu jsou hráči VELKÝM příjmením, trenér pod nadpisem přirozeně „Jméno Příjmení“
                prvni = prijmeni_prvni and not velka_prijmeni and not tr["pod"]
                lide.append({"cislo": "", "jmeno": _jmeno_z_poradi(tr["slova"], prvni), "post": tr["post"]})
        if lide or t in nazvy:
            tymy.append({"tym": t, "nazev": nazvy.get(t, "Domácí" if t == "A" else "Hosté"), "lide": lide,
                         "pozor": [], "radku": hracu})
    return {"tymy": tymy, "info": _metadata(radky)}


# ------------------------------------------------------------------ 3) kódy a přípony
def _mesto(nazev):
    """Poslední „městské“ slovo názvu klubu („Berani Zlín“ -> Zlín, „FK Teplice“ -> Teplice)."""
    for w in reversed(nazev.replace(",", " ").split()):
        if re.search(r"(ý|y|í|á|é|ého|ské|ská|cké)$", w.lower()) and len(w) > 4:
            continue                                      # přídavné jméno („Valašský“), ne město
        if w.isalpha() and w[0].isupper() and not w.isupper() and len(w) > 2:
            return w
        if w.isalpha() and w.isupper() and len(w) > 3:
            return w.capitalize()
    return ""


def pripona(nazev):
    """Návrh přípony do popisku: Kladno -> „z Kladna“, Zlín -> „ze Zlína“, Teplice -> „z Teplic“, Praha -> „z Prahy“."""
    if nazev in ("Domácí", "Hosté"):
        return ""
    m = _mesto(nazev)
    if not m:
        return ""
    low = m.lower()
    if low.endswith("ice"):
        g = m[:-1]
    elif low.endswith("ín") or low.endswith("ov") or low.endswith("ín"):
        g = m + "a"
    elif low.endswith("o"):
        g = m[:-1] + "a"
    elif low.endswith("a"):
        g = m[:-1] + ("i" if low[-2] in "cčjřšžď" else "y")
    elif low.endswith("eň"):
        g = m[:-2] + "ně"
    elif low.endswith("ec"):
        g = m[:-2] + "ce"
    elif low.endswith("y"):
        g = m[:-1]
    elif low.endswith("c"):
        g = m + "e"                                       # Olomouc -> Olomouce
    elif low[-1] in "bcčdďfghjklmnňprřsštťvzž":
        g = m + "a"
    else:
        g = m
    pred = "ze" if (low[0] in "szšž" and len(low) > 1 and low[1] not in "aeiouyáéíóúůý") or low[:2] in ("vs", "zl", "zn", "sv", "sp", "st", "šp") else "z"
    if low[0] in "szšž" and low[1:2] in ("l", "n", "m", "r", "v", "k", "t", "p"):
        pred = "ze"
    return f"{pred} {g}"


def predpona(nazev, obsazene=()):
    """Písmeno zkratky: první písmeno města (Kladno -> K), když je obsazené, další možnost."""
    kand = [c for c in (_mesto(nazev) or nazev) if c.isalpha()] + [c for c in nazev if c.isalpha()]
    for c in kand:
        c = c.upper()
        if c not in obsazene:
            return c
    return "X"


def poradi(o):
    """Klíč řazení soupisky: brankáři podle čísla, ostatní hráči podle čísla, hráči bez přečteného čísla, trenéři a doprovod
    (v původním pořadí). Totéž dělá zpPoradi v okně."""
    post, cislo = _bez(str(o.get("post") or "")).strip(), str(o.get("cislo") or "").strip()
    if cislo.isdigit():
        return (0 if o.get("brankar") or post in ("brankar", "goalkeeper", "goalie", "kapus") else 1, int(cislo))
    return (2 if post in ("", "brankar") else 3, 0)


def kody_lidi(lide, pred):
    """Kódy: hráči pred+číslo, trenér predT, asistent pred+A+první písmeno příjmení, trenér brankářů predTB…"""
    pouzite, out = set(), []
    for o in lide:
        if o.get("cislo"):
            kod = f"{pred}{o['cislo']}"
        else:
            post = o.get("post", "")
            if post == "asistent trenéra":
                pr = [c for c in _bez((o["jmeno"].split() or ["X"])[-1]).upper() if c.isalpha()] or ["X"]
                zakl = f"{pred}A{pr[0]}"
                for d in range(2, min(4, len(pr)) + 1):        # Hejkal a Hašek -> AH, AHA
                    if zakl not in pouzite:
                        break
                    zakl = f"{pred}A{''.join(pr[:d])}"
            else:
                zakl = f"{pred}{_ROLE_KODY.get(post, 'X')}"
                pr = [c for c in _bez((o["jmeno"].split() or ["X"])[-1]).upper() if c.isalpha()] or ["X"]
                for d in range(1, min(3, len(pr)) + 1):           # dva maséři -> PM, PMH (bez čísel – ty patří hráčům)
                    if zakl not in pouzite:
                        break
                    zakl = f"{pred}{_ROLE_KODY.get(post, 'X')}{''.join(pr[:d])}"
            kod = zakl
            while kod in pouzite:
                kod += "X"
        pouzite.add(kod)
        out.append(kod)
    return out


def text_cr(o, pripona_txt, s_funkci=True):
    casti = []
    if s_funkci and o.get("post"):
        casti.append(o["post"])
    casti.append(o["jmeno"])
    if pripona_txt:
        casti.append(pripona_txt)
    return " ".join(casti)


def navrh(slova):
    """Kompletní návrh pro obrazovku: týmy s předponou, příponou a kódy."""
    r = rozeber(slova)
    try:
        from . import cizi_pismena as CP, zapis_kontrola as ZK
        CP.srovnej_tymy(r["tymy"], cteni=True)
        ZK.porovnej(r["tymy"])
    except Exception as e:  # noqa: BLE001 – kontrola je jen rada, čtení zápisu kvůli ní nesmí spadnout
        from . import diagnostika as DG
        DG.zapis_vyjimku("kontrola soupisky", e)
    obsazene = set()
    for t in r["tymy"]:
        t["predpona"] = predpona(t["nazev"], obsazene)
        obsazene.add(t["predpona"])
        t["pripona"] = pripona(t["nazev"])
        for i, o in enumerate(t["lide"]):
            o["por"] = i                                     # pořadí v zápisu – tlačítko „Jako v zápisu“
        t["lide"].sort(key=poradi)
        for o, kod in zip(t["lide"], kody_lidi(t["lide"], t["predpona"])):
            # hráč, jehož číslo se nepřečetlo: kód vznikne až s číslem, do té doby je vypnutý
            o["kod"] = t["predpona"] if (o.get("pozor") or {}).get("typ") in ("cislo", "dvakrat", "prazdny") else kod
            # hráči a trenéři ano; masér, kustod, lékař… jsou v tabulce, ale vypnutí (zapneš jedním kliknutím)
            o["zahrnout"] = bool(o.get("cislo")) or o.get("post") in ("trenér", "asistent trenéra", "trenér brankářů")
    return r


# ------------------------------------------------------------------ 4) uložení
def duplicitni_kody(tymy):
    """[(kód, [jména])] – kódy, které má víc zaškrtnutých lidí (i napříč týmy: kódy v PM platí pro všechny)."""
    kody = {}
    for t in tymy or []:
        for o in t.get("lide") or []:
            if not isinstance(o, dict) or not o.get("zahrnout", True):
                continue
            kod = re.sub(r"\s+", "", str(o.get("kod") or ""))[:12]
            jmeno = " ".join(str(o.get("jmeno") or "").split())[:120]
            if kod and jmeno:
                kody.setdefault(kod.upper(), (kod, []))[1].append(jmeno)
    return [(k, j) for k, j in kody.values() if len(j) > 1]


def radky_souboru(tymy, s_funkci=True, jen_soubor=()):
    """Zkontroluje soupisku z obrazovky a připraví obsah: (kluby, řádky pro PM, řádky do databáze, název souboru).
    ValueError = hláška pro uživatele. Nic nezapisuje – volá se i před oknem pro výběr místa uložení."""
    from .pm import _bezpecny_nazev
    radky_pm, radky_db, kluby = [], [], []
    for ti, t in enumerate(tymy):
        klub = " ".join(str(t.get("klub") or "").split())[:120]
        prip = " ".join(str(t.get("pripona") or "").split())[:80]
        if not klub:
            raise ValueError("Doplň název klubu.")
        kluby.append(klub)
        # soubor je seřazený, i když se číslo opravilo až v tabulce; oi = pořadí v tabulce (jen_soubor)
        for oi, o in sorted(enumerate(t.get("lide") or []), key=lambda x: 0 if t.get("razeni") == "zapis" else poradi(x[1])):
            if not o.get("zahrnout", True):
                continue
            kod = re.sub(r"\s+", "", str(o.get("kod") or ""))[:12]
            jmeno = " ".join(str(o.get("jmeno") or "").split())[:120]
            if not kod or not jmeno:
                continue
            txt = text_cr({"jmeno": jmeno, "post": " ".join(str(o.get("post") or "").split())[:60]}, prip, s_funkci)
            radky_pm.append(f"{kod}\t{txt}")
            if (ti, oi) not in jen_soubor:
                radky_db.append(f"{kod}\t{txt}\t{klub}")
    if not radky_pm:
        raise ValueError("Není co uložit – zaškrtni aspoň jednoho člověka.")
    dvojice = duplicitni_kody(tymy)
    if dvojice:                       # B12 u dvou lidí: v Photo Mechanicu by jeden přepsal druhého
        from .i18n import _
        k, jm = dvojice[0]
        raise ValueError(_("Kód {k} mají {j} – každý kód smí být jen jednou. Oprav ho v tabulce.", k=k, j=", ".join(jm)))
    return kluby, radky_pm, radky_db, f"{_bezpecny_nazev(' - '.join(kluby))} – code replacements.txt"


def uloz(tymy, s_funkci=True, nahrat=False, akce=None, sport="", jen_soubor=(), cil=None, jmena=None):
    """tymy: [{klub, predpona, pripona, lide: [{kod, jmeno, post, zahrnout}]}] z obrazovky.
    cil: kam uložit .txt pro Photo Mechanic (kód<TAB>text) – vybral ho uživatel; bez něj se žádný soubor nezapíše
    (do složky programu se sám neukládá). Volitelně nahraje do databáze a vytvoří popisek zápasu.
    jen_soubor: {(pořadí týmu, pořadí člověka)} – do souboru ano, do databáze ne (nezaškrtnutý přestup).
    jmena: {(pořadí týmu, pořadí člověka): jméno v databázi} – jmenovci z prestupy_zapis.rozbor, v souboru zůstane jméno ze zápisu."""
    from . import nastaveni as N
    from .pm import _bezpecny_nazev
    kluby, radky_pm, radky_db, nazev_souboru = radky_souboru(tymy, s_funkci, jen_soubor)
    vysledek = {"nazev": nazev_souboru, "radku": len(radky_pm)}
    if cil:
        try:
            Path(cil).write_text("\n".join(radky_pm) + "\n", encoding="utf-8")
        except OSError:
            raise ValueError("Soubor se sem nepodařilo uložit. Vyber jiné místo.")
        vysledek |= {"soubor": str(cil), "nazev": Path(cil).name}
    if nahrat:
        from .kody import import_kodu, klic_nazvu, rozeber_text
        vysledek["import"] = import_kodu("\n".join(radky_db), nazev_souboru, {
            (klic_nazvu(kluby[ti]), klic_nazvu(rozeber_text(tymy[ti]["lide"][oi]["jmeno"])[0])): j for (ti, oi), j in (jmena or {}).items()})
        # audit 2 A: import mohl tým spojit s existujícím klubem (stejní hráči pod jiným názvem) – dál se pracuje
        # s klubem, kam hráči opravdu šli (sport, týmy akce)
        kam = {klic_nazvu(x.get("zdroj", "")): x["klub"] for x in vysledek["import"] if x.get("zdroj")}
        kluby = [kam.get(klic_nazvu(_bezpecny_nazev(k)), k) for k in kluby]
        sport = " ".join(str(sport or "").split())[:80]
        if sport:                                  # kluby ze zápisu patří k vybranému sportu (jen když ho ještě nemají)
            from . import sporty as SP
            from .sprava import nastav_sport_klubu, _najdi_klub
            for k in kluby:
                kk = _najdi_klub(k)
                if kk and not (SP.sport_klubu(kk)[0]):
                    nastav_sport_klubu(kk, sport)
    if akce and akce.get("vytvorit"):
        nazev = _bezpecny_nazev(" ".join(str(akce.get("nazev") or " - ".join(kluby)).split()))[:100]
        tymy_db = []
        from .databaze import Databaze
        db = Databaze()
        for k in kluby:
            tymy_db.append((db.najdi_klub(k) or k, ""))
        a = N.Akce(nazev=nazev, popisek=str(akce.get("popisek") or "%JMENA%"), format_jmena=str(akce.get("format") or "{pm}"),
                   tymy=tymy_db, mesto=" ".join(str(akce.get("mesto") or "").split())[:80],
                   klicova_slova=[x for x in kluby])
        if sport:
            a.skupiny = [sport]
        N.uloz_akci(a, N.AKCE / f"{nazev}.txt")
        vysledek["akce"] = nazev
    return vysledek


def uloz_soupisku(d, cil=None):
    """Celé uložení soupisky – /api/zapis/uloz ji jen zavolá, stejně jde použít i pro soupisku schválenou v mobilu.
    d: {tymy, s_funkci, nahrat, sport, info: {datum…}, akce, hid, zpusob, puvodni_soubor, prestupy: [id z prestupy_zapis.navrh],
    z_mobilu: id čekajícího zápisu z mobilu}
    cil: soubor pro Photo Mechanic na místě, které uživatel vybral (None = soubor se neukládá).
    „prestupy“ = zaškrtnuté přestupy. Kdo v seznamu není, zůstane v databázi, jak byl (jen v souboru pro PM bude).
    Vrátí {soubor (jen s cil), nazev, radku, import, akce, hid, sdileni, jmenovci, prestupy: {hotovo, vratit, nechano}}. ValueError = hláška pro uživatele."""
    from . import diagnostika as DG, historie_soupisek as HS, opravy as O, prestupy_zapis as PZ
    tymy, nahrat = d.get("tymy"), bool(d.get("nahrat"))
    if not isinstance(tymy, list) or not all(isinstance(t, dict) for t in tymy):
        raise ValueError("Neplatný požadavek.")
    from .cizi_pismena import srovnej_tymy
    srovnej_tymy(tymy)                         # jméno opravené v databázi platí i v souboru pro Photo Mechanic
    info = d.get("info") if isinstance(d.get("info"), dict) else {}
    sport = str(d.get("sport") or "")
    pred_dresy, navrhy, vybrane, jmena, jmenovci = None, [], set(), {}, []
    if nahrat:                                 # jiná čísla dresů u hráčů, kteří už v klubu jsou → kolegům
        jm = [str((h or {}).get("jmeno") or "") for t in tymy for h in (t.get("lide") or []) if isinstance(h, dict)]
        navrhy, jmena, jmenovci = PZ.rozbor(tymy, info.get("datum"), sport)
        pred_dresy = O.snimek_dresu([j for j in [*jm, *jmena.values()] if j])
        vybrane = {str(x) for x in d.get("prestupy")} if isinstance(d.get("prestupy"), list) else set()
    r = uloz(tymy, s_funkci=bool(d.get("s_funkci", True)), nahrat=nahrat,
             akce=d.get("akce") if isinstance(d.get("akce"), dict) else None, sport=sport,
             jen_soubor={tuple(x["radek"]) for x in navrhy if x["id"] not in vybrane}, cil=cil, jmena=jmena)
    if jmenovci:
        r["jmenovci"] = jmenovci               # jmenovec z jiného sportu: vznikl nový člověk, dosavadní se nezměnil
    if navrhy:
        r["prestupy"] = PZ.proved([x for x in navrhy if x["id"] in vybrane])
        r["prestupy"]["nechano"] = [x["jmeno"] for x in navrhy if x["id"] not in vybrane]
        PZ.zapamatuj(navrhy, vybrane)
        for x in r.get("import") or []:        # vrátil se do klubu, odkud dřív přestoupil – „nevráceno“ už neplatí
            x["prestoupili"] = [j for j in x.get("prestoupili") or [] if j not in r["prestupy"]["hotovo"]]
    if pred_dresy:
        try:
            r["sdileni"] = O.zaznamenej_dresy(pred_dresy, O.snimek_dresu(list(pred_dresy)))
        except Exception as e:  # noqa: BLE001
            DG.zapis_vyjimku("čísla dresů pro kolegy", e)
    try:
        r["hid"] = HS.uloz(str(d.get("hid") or ""), tymy, info, s_funkci=bool(d.get("s_funkci", True)), sport=d.get("sport"),
                           soubor=r.get("nazev"), nahrano=nahrat, akce=r.get("akce"), zpusob=d.get("zpusob"),
                           puvodni_soubor=d.get("puvodni_soubor"))
    except Exception as e:  # noqa: BLE001 – historie nesmí zkazit uložení soupisky
        DG.zapis_vyjimku("historie soupisek", e)
    if d.get("z_mobilu"):                      # uložený zápis z mobilu už nečeká (náhled má historie)
        from . import zapis_mobil as ZM
        try:
            ZM.smaz(d["z_mobilu"])
        except ValueError:
            pass
    return r
