"""Čtení a zápis IPTC/XMP přes exiftool (běží trvale, kvůli rychlosti)."""
import json
import shutil
import subprocess
import threading
import time
import unicodedata
from pathlib import Path

from .nastaveni import PROGRAM
from .i18n import _


def najdi_exiftool():
    for vlastni in (PROGRAM.parent / ".nastroje" / "exiftool" / "exiftool", PROGRAM / "exiftool" / "exiftool"):
        if vlastni.exists():
            return [("/usr/bin/perl" if Path("/usr/bin/perl").exists() else (shutil.which("perl") or "perl")), str(vlastni)]
    for kandidat in ("exiftool", "/opt/homebrew/bin/exiftool", "/usr/local/bin/exiftool"):
        cesta = shutil.which(kandidat)
        if cesta:
            return [cesta]
    raise RuntimeError(_("Nenašel jsem exiftool. Spusť znovu Instalaci."))


# pole jako v Photo Mechanicu: klíč -> (IPTC, XMP)
POLE = {
    "mesto": ("IPTC:City", "XMP-photoshop:City"),
    "kraj": ("IPTC:Province-State", "XMP-photoshop:State"),
    "zeme": ("IPTC:Country-PrimaryLocationName", "XMP-photoshop:Country"),
    "zdroj": ("IPTC:Source", "XMP-photoshop:Source"),
    "autor": ("IPTC:By-line", "XMP-dc:Creator"),
    "prava": ("IPTC:CopyrightNotice", "XMP-dc:Rights"),
    "nalehavost": ("IPTC:Urgency", "XMP-photoshop:Urgency"),
    "instrukce": ("IPTC:SpecialInstructions", "XMP-photoshop:Instructions"),
}


# ---------------------------------------------------------------- další pole z šablon PM
# Zapisovat se smí jen textová pole IPTC v XMP – nikdy systémová (FileName, Directory…) ani EXIF.
import re as _re
import re
_SKUPINY_DALSI = ("photoshop", "iptcCore", "iptcExt", "dc", "xmpRights", "plus")
_TAG_RE = _re.compile(r"^XMP-(" + "|".join(_SKUPINY_DALSI) + r"):([A-Za-z][A-Za-z0-9]{0,62})$")
# pole, která program plní sám (nesmí se zdvojit)
OBSLUHOVANE = {x for par in POLE.values() for x in par if x.startswith("XMP-")} | {
    "XMP-dc:Description", "XMP-dc:Subject", "XMP-iptcExt:PersonInImage", "XMP-xmpRights:Marked",
    "XMP-photoshop:DateCreated", "XMP-dc:Format", "XMP-photoshop:ColorMode", "XMP-photoshop:ICCProfile",
    "XMP-photoshop:History", "XMP-photoshop:DocumentAncestors", "XMP-photoshop:LegacyIPTCDigest"}
# obvyklá další pole Photo Mechanicu (popisek v okně) a jejich IPTC dvojče
DALSI_ZNAME = {
    "XMP-photoshop:Headline": ("Headline", "IPTC:Headline"),
    "XMP-dc:Title": ("Title / Object Name", "IPTC:ObjectName"),
    "XMP-iptcCore:Location": ("Sublocation", "IPTC:Sub-location"),
    "XMP-iptcCore:CountryCode": ("Country Code", "IPTC:Country-PrimaryLocationCode"),
    "XMP-photoshop:TransmissionReference": ("Job ID / Transmission Reference", "IPTC:OriginalTransmissionReference"),
    "XMP-photoshop:Category": ("Category", "IPTC:Category"),
    "XMP-photoshop:SupplementalCategories": ("Supplemental Categories", "IPTC:SupplementalCategories"),
    "XMP-photoshop:Credit": ("Credit", "IPTC:Credit"),
    "XMP-photoshop:CaptionWriter": ("Caption Writer", "IPTC:Writer-Editor"),
    "XMP-photoshop:AuthorsPosition": ("Creator's Job Title", "IPTC:By-lineTitle"),
    "XMP-iptcCore:IntellectualGenre": ("Intellectual Genre", "IPTC:ObjectAttributeReference"),
    "XMP-xmpRights:UsageTerms": ("Rights Usage Terms", None),
    "XMP-xmpRights:WebStatement": ("Copyright Info URL", None),
    "XMP-iptcExt:Event": ("Event", None),
    "XMP-iptcExt:OrganisationInImageName": ("Organisation in Image", None),
}


# jedinečné identifikátory konkrétní fotky (AP Item Id, GUID…) se do šablony nikdy nepřebírají –
# stejné ID ve všech fotkách by agenturám rozbilo jejich systém
JEDINECNE = re.compile(r"(ImageID|ImageGUID|DigitalImageGUID|ImageUniqueID|DocumentID|InstanceID|Registry|ImageSupplierID"
                       r"|ImageCreatorImageID|CopyrightOwnerImageID|LicensorImageID)", re.I)
# pole, která mají více hodnot (zapisují se jako seznam)
SEZNAMY = {"XMP-photoshop:SupplementalCategories": "IPTC:SupplementalCategories"}


def platny_tag(tag):
    tag = str(tag or "")
    return bool(_TAG_RE.match(tag)) and tag not in OBSLUHOVANE and not JEDINECNE.search(tag)


def cista_hodnota(v, max_delka=2000):
    v = " ".join(str(v if v is not None else "").split())
    return "".join(c for c in v if c.isprintable())[:max_delka]


def _cstr(s):
    return "#[CSTR]" + s.replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "")


# délkové limity IPTC (IIM 4.2, v bajtech UTF-8): exiftool s -m by delší hodnotu zapsal mimo normu
# a agenturní systémy ji pak odmítnou nebo uříznou uprostřed znaku. XMP dostane vždy plnou hodnotu.
IPTC_LIMITY = {"Keywords": 64, "Caption-Abstract": 2000, "By-line": 32, "By-lineTitle": 32, "City": 32,
               "Sub-location": 32, "Province-State": 32, "Country-PrimaryLocationName": 64,
               "Country-PrimaryLocationCode": 3, "Source": 32, "Credit": 32, "CopyrightNotice": 128,
               "Headline": 256, "ObjectName": 64, "Writer-Editor": 32, "OriginalTransmissionReference": 32,
               "SupplementalCategories": 32, "Category": 3, "Urgency": 1, "SpecialInstructions": 256,
               "ObjectAttributeReference": 68}


def iptc_hodnota(tag, v):
    """Hodnota zkrácená na limit IPTC pole (po celých znacích UTF-8)."""
    n = IPTC_LIMITY.get(str(tag).split(":")[-1])
    v = str(v)
    if n and len(v.encode("utf-8")) > n:
        v = v.encode("utf-8")[:n].decode("utf-8", "ignore").rstrip()
    return v


class ChybaZapisu(RuntimeError):
    pass


class ExifTool:
    LIMIT = 180                 # s na jeden příkaz – zaseknutý exiftool se restartuje, program nezamrzne

    def __init__(self):
        self.zamek = threading.Lock()
        self.chyby = []
        self._start()

    def _start(self):
        self.p = subprocess.Popen(
            najdi_exiftool() + ["-stay_open", "True", "-@", "-"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        # chybové hlášky (vadná fotka, karta zamčená proti zápisu) se musí průběžně číst – jinak se po ~64 kB
        # nepřečteného stderr exiftool zablokuje a program „zamrzne“
        threading.Thread(target=self._cti_chyby, args=(self.p,), daemon=True).start()

    def _cti_chyby(self, p):
        try:
            for radek in iter(p.stderr.readline, b""):
                self.chyby.append(radek.decode("utf-8", "replace").strip())
                del self.chyby[:-200]
        except Exception:
            pass

    def spust(self, *args):
        with self.zamek:
            radky = []
            for a in args:
                # řídicí znaky by mohly do exiftoolu propašovat další příkazy → pryč (kromě konce řádku, ten řeší _cstr)
                # nezlomitelná a úzká mezera (Alt+mezerník, „5 000“) nejsou řídicí znaky – slova by se slepila (audit 8 M)
                a = "".join(c for c in str(a) if c == "\n" or c.isprintable() or c == "\t"
                            or unicodedata.category(c) == "Zs").replace("\t", " ")
                radky.append(_cstr(a) if ("\n" in a or "\\" in a or a != a.strip()) else a)
            del self.chyby[:]                  # hláška k chybě zápisu musí patřit tomuto příkazu
            self.p.stdin.write(("\n".join(radky) + "\n-execute\n").encode("utf-8"))
            self.p.stdin.flush()
            out = b""
            import select
            konec = time.monotonic() + self.LIMIT
            while not out.rstrip().endswith(b"{ready}"):
                zbyva = konec - time.monotonic()
                if zbyva <= 0 or not select.select([self.p.stdout], [], [], zbyva)[0]:
                    try:
                        self.p.kill()
                    except Exception:
                        pass
                    self._start()
                    raise RuntimeError("exiftool neodpověděl – spuštěn znovu")
                kus = self.p.stdout.read1(65536)
                if not kus:
                    self._start()
                    raise RuntimeError("exiftool se neočekávaně ukončil")
                out += kus
            return out.rstrip()[:-len(b"{ready}")].decode("utf-8", "replace")

    def zavri(self):
        try:
            self.p.stdin.write(b"-stay_open\nFalse\n")
            self.p.stdin.flush()
            self.p.wait(timeout=5)
        except Exception:
            self.p.kill()

    # ------------------------------------------------------------------
    def precti(self, soubor):
        tagy = [t for par in POLE.values() for t in par]
        out = self.spust("-j", "-G", "-charset", "iptc=UTF8",
                         "-IPTC:Caption-Abstract", "-XMP-dc:Description",
                         "-XMP-iptcExt:PersonInImage", "-IPTC:Keywords", "-XMP-dc:Subject",
                         "-EXIF:DateTimeOriginal", "-XMP-photoshop:DateCreated", "-IPTC:DateCreated",
                         *[f"-{t}" for t in tagy], str(Path(soubor).resolve()))
        try:
            d = json.loads(out)[0]
        except Exception:
            d = {}

        def seznam(v):
            if v is None:
                return []
            return [str(x) for x in v] if isinstance(v, list) else [str(v)]

        popisek = d.get("XMP:Description") or d.get("IPTC:Caption-Abstract") or ""
        pole = {}
        for k, (iptc, xmp) in POLE.items():
            v = d.get("XMP:" + xmp.split(":")[1]) or d.get(iptc)
            if isinstance(v, list):
                v = ", ".join(str(x) for x in v)
            if v not in (None, ""):
                v = str(v)
                if k == "nalehavost":
                    v = "".join(c for c in v if c.isdigit())[:1]
                if v:
                    pole[k] = v
        datum = str(d.get("EXIF:DateTimeOriginal") or d.get("XMP:DateCreated") or d.get("IPTC:DateCreated") or "")
        return {
            "popisek": str(popisek), "pole": pole, "datum": datum,
            "osoby": seznam(d.get("XMP:PersonInImage")),
            "klicova_slova": list(dict.fromkeys(seznam(d.get("IPTC:Keywords")) + seznam(d.get("XMP:Subject")))),
        }

    def precti_dalsi(self, soubor):
        """Všechna další textová pole IPTC/XMP (např. z .XMP šablony kolegy), která program sám neplní."""
        # -struct: struktury (Registry, ImageSupplier…) zůstanou celé a přeskočí se – nerozpadnou se na nesmysly
        out = self.spust("-j", "-G1", "-struct", "-XMP:all", str(Path(soubor).resolve()))
        try:
            d = json.loads(out)[0]
        except Exception:
            return {}
        vysledek = {}
        for k, v in d.items():
            if not platny_tag(k) or isinstance(v, dict):
                continue
            if isinstance(v, list):
                if any(isinstance(x, dict) for x in v):
                    continue
                v = ", ".join(str(x) for x in v)
            v = cista_hodnota(v)
            if v:
                vysledek[k] = v
        return vysledek

    def _iptc_na_utf8(self, cesta):
        """IPTC ze starého programu bez CodedCharacterSet (Latin-1/cp1252): zápis nastaví UTF-8, ale pole, která
        program nepíše (Credit, By-line…), by zůstala v původních bajtech → „Den\ufffdk“. Nejdřív je převést (audit 8 M).
        IPTC, které je bez označení už v UTF-8, se nepřevádí (jen se označí při zápisu)."""
        try:
            d = json.loads(self.spust("-j", "-charset", "iptc=Latin", "-IPTC:all", str(cesta)))[0]
        except Exception:
            return
        if "CodedCharacterSet" in d:
            return
        texty = []
        for v in d.values():
            texty += [str(x) for x in v] if isinstance(v, list) else [str(v)]
        surove = []
        for t in texty:
            if all(ord(c) < 128 for c in t):
                continue
            try:
                b = b"".join(c.encode("cp1252") if ord(c) > 255 else bytes([ord(c)]) for c in t)
            except UnicodeEncodeError:
                return
            surove.append(b)
        if not surove:
            return
        try:
            for b in surove:
                b.decode("utf-8")
            return                                   # bajty jsou platné UTF-8 – jen chybělo označení
        except UnicodeDecodeError:
            pass
        out = self.spust("-overwrite_original", "-m", "-charset", "iptc=Latin", "-tagsFromFile", "@", "-IPTC:all",
                         "-IPTC:CodedCharacterSet=UTF8", "-Photoshop:IPTCDigest=new", str(cesta))
        if "1 image files updated" not in out and "1 image files unchanged" not in out:
            time.sleep(0.05)
            chyba = next((c for c in reversed(self.chyby) if c), "") or out.strip()
            raise ChybaZapisu(_("Do fotky {f} se nepodařilo zapsat: {e}", f=Path(cesta).name, e=chyba[:300]))

    def zapis(self, soubor, popisek=None, osoby=None, pridat_slova=(), odebrat_slova=(), pole=None, dalsi=None,
              exif_popisek=None):
        """exif_popisek: popisek, který ve fotce zůstává (popisek=None) – zapíše se jen do EXIF:ImageDescription,
        ať v něm nezůstane starý text (portál ho čte jako první)."""
        # -Photoshop:IPTCDigest=new: IPTC a XMP jsou po zápisu v souladu – jinak Adobe programy vezmou
        # IPTC (zkrácené na limity normy) jako novější než plné XMP (audit 8 M)
        args = ["-overwrite_original", "-m", "-charset", "iptc=UTF8", "-IPTC:CodedCharacterSet=UTF8",
                "-Photoshop:IPTCDigest=new"]
        for tag, v in (dalsi or {}).items():
            v = cista_hodnota(v)
            if not (platny_tag(tag) and v):
                continue
            iptc = DALSI_ZNAME.get(tag, (None, None))[1]
            if tag in SEZNAMY:                       # „SPORT, HOKEJ“ → dvě kategorie, ne jedna
                for polozka in [x.strip() for x in v.split(",") if x.strip()][:20]:
                    args.append(f"-{tag}={polozka}")
                    if iptc:
                        args.append(f"-{iptc}={iptc_hodnota(iptc, polozka)}")
                continue
            args.append(f"-{tag}={v}")
            if iptc:
                args.append(f"-{iptc}={iptc_hodnota(iptc, v)}")
        for k, v in (pole or {}).items():
            if k in POLE and str(v).strip():
                iptc, xmp = POLE[k]
                args += [f"-{iptc}={iptc_hodnota(iptc, v)}", f"-{xmp}={v}"]
                if k == "prava":
                    args += ["-XMP-xmpRights:Marked=True"]
        if popisek is not None:
            # + EXIF:ImageDescription: redakční portály ho čtou jako první a když chybí, vezmou Title
            # (Lightroom Classic 16.1 ho při exportu přestal zapisovat; starý text v něm by jinak zůstal)
            args += [f"-IPTC:Caption-Abstract={iptc_hodnota('Caption-Abstract', popisek)}", f"-XMP-dc:Description={popisek}",
                     f"-EXIF:ImageDescription={popisek}"]
        elif exif_popisek is not None and str(exif_popisek).strip():
            args += [f"-EXIF:ImageDescription={exif_popisek}"]
        if osoby is not None:
            # více přiřazení v jednom příkazu = seznam se nahradí přesně těmito jmény (bez duplicit)
            if osoby:
                from .nastaveni import bez_rozliseni      # 2.9.0: „Jakub Lev (Plzeň)“ → „Jakub Lev“
                args += [f"-XMP-iptcExt:PersonInImage={o}" for o in dict.fromkeys(bez_rozliseni(x) for x in osoby)]
            else:
                args += ["-XMP-iptcExt:PersonInImage="]
        for s in list(odebrat_slova) + list(pridat_slova):
            args += [f"-IPTC:Keywords-={s}", f"-XMP-dc:Subject-={s}"]
            if iptc_hodnota("Keywords", s) != s:
                args += [f"-IPTC:Keywords-={iptc_hodnota('Keywords', s)}"]     # i zkrácená podoba
        for s in pridat_slova:
            args += [f"-IPTC:Keywords+={iptc_hodnota('Keywords', s)}", f"-XMP-dc:Subject+={s}"]
        cesta = Path(soubor).resolve()
        # zbytek přerušeného zápisu (pád, odpojený disk) by další zápis zablokoval
        tmp = cesta.with_name(cesta.name + "_exiftool_tmp")
        try:
            if tmp.exists() and time.time() - tmp.stat().st_mtime > 120:
                tmp.unlink()
        except OSError:
            pass
        self._iptc_na_utf8(cesta)
        args += [str(cesta)]                     # vždy absolutní cesta – nikdy nezačne „-“
        out = self.spust(*args)
        # zápis se nepovedl (karta zamčená proti zápisu, plný disk, poškozený soubor) – nesmí se tvářit jako hotový
        if "1 image files updated" not in out and "1 image files unchanged" not in out:
            time.sleep(0.05)                   # chybový výstup chodí souběžně
            chyba = next((c for c in reversed(self.chyby) if c), "") or out.strip()
            raise ChybaZapisu(_("Do fotky {f} se nepodařilo zapsat: {e}", f=cesta.name, e=chyba[:300]))
        return out


class _SdilenyExifTool(ExifTool):
    """Jeden dlouho běžící exiftool pro Kontrolu a okno (start exiftoolu stojí na Macu desetiny sekundy)."""
    def zavri(self):
        pass                                     # zůstává běžet; při konci programu skončí sám (zavřený stdin)


_SDILENY = {"et": None, "cteni": None}
_SDILENY_ZAMEK = threading.Lock()


def sdileny(cteni=False):
    """cteni=True: zvláštní exiftool jen pro čtení – otevření fotky v Kontrole nečeká, až se na pozadí
    dopíše jiná fotka (zápis do 45Mpx JPEGu na externím disku trvá i sekundy)."""
    k = "cteni" if cteni else "et"
    with _SDILENY_ZAMEK:
        et = _SDILENY[k]
        if et is None or et.p.poll() is not None:
            et = _SDILENY[k] = _SdilenyExifTool()
        return et
