"""Čtení a zápis IPTC/XMP přes exiftool (běží trvale, kvůli rychlosti)."""
import json
import shutil
import subprocess
import threading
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


class ExifTool:
    def __init__(self):
        self.p = subprocess.Popen(
            najdi_exiftool() + ["-stay_open", "True", "-@", "-"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.zamek = threading.Lock()

    def spust(self, *args):
        with self.zamek:
            radky = []
            for a in args:
                # řídicí znaky by mohly do exiftoolu propašovat další příkazy → pryč (kromě konce řádku, ten řeší _cstr)
                a = "".join(c for c in str(a) if c == "\n" or c.isprintable() or c == "\t").replace("\t", " ")
                radky.append(_cstr(a) if ("\n" in a or "\\" in a) else a)
            self.p.stdin.write(("\n".join(radky) + "\n-execute\n").encode("utf-8"))
            self.p.stdin.flush()
            out = b""
            while not out.rstrip().endswith(b"{ready}"):
                kus = self.p.stdout.read1(65536)
                if not kus:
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

    def zapis(self, soubor, popisek=None, osoby=None, pridat_slova=(), odebrat_slova=(), pole=None, dalsi=None):
        args = ["-overwrite_original", "-m", "-charset", "iptc=UTF8", "-IPTC:CodedCharacterSet=UTF8"]
        for tag, v in (dalsi or {}).items():
            v = cista_hodnota(v)
            if not (platny_tag(tag) and v):
                continue
            iptc = DALSI_ZNAME.get(tag, (None, None))[1]
            if tag in SEZNAMY:                       # „SPORT, HOKEJ“ → dvě kategorie, ne jedna
                for polozka in [x.strip() for x in v.split(",") if x.strip()][:20]:
                    args.append(f"-{tag}={polozka}")
                    if iptc:
                        args.append(f"-{iptc}={polozka}")
                continue
            args.append(f"-{tag}={v}")
            if iptc:
                args.append(f"-{iptc}={v}")
        for k, v in (pole or {}).items():
            if k in POLE and str(v).strip():
                iptc, xmp = POLE[k]
                args += [f"-{iptc}={v}", f"-{xmp}={v}"]
                if k == "prava":
                    args += ["-XMP-xmpRights:Marked=True"]
        if popisek is not None:
            args += [f"-IPTC:Caption-Abstract={popisek}", f"-XMP-dc:Description={popisek}"]
        if osoby is not None:
            # více přiřazení v jednom příkazu = seznam se nahradí přesně těmito jmény (bez duplicit)
            if osoby:
                args += [f"-XMP-iptcExt:PersonInImage={o}" for o in dict.fromkeys(osoby)]
            else:
                args += ["-XMP-iptcExt:PersonInImage="]
        for s in list(odebrat_slova) + list(pridat_slova):
            args += [f"-IPTC:Keywords-={s}", f"-XMP-dc:Subject-={s}"]
        for s in pridat_slova:
            args += [f"-IPTC:Keywords+={s}", f"-XMP-dc:Subject+={s}"]
        args += [str(Path(soubor).resolve())]   # vždy absolutní cesta – nikdy nezačne „-“
        return self.spust(*args)
