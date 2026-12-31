"""Mezipaměť čtení dresů: postavy, texty z OCR (Apple Vision) a barvy dresů jedné fotky.

Pro tytéž pixely, tentýž výřez a tutéž verzi macOS přečte Apple Vision vždy totéž. Po opravě v Kontrole
(„Hledám na dalších fotkách…“) se proto dresy nečtou znovu, jen se přečtené znovu POROVNÁ s aktuální
databází, soupiskami a barvami týmů. Ukládá se jen to, co na nich nezávisí – nikdy výsledek rozpoznání.
Čtení, při kterém Vision selhal, se neukládá (příště se zkusí znovu).
Platnost: otisk obrazu + CRC všech pixelů + podpis (kód čtení, verze macOS, OpenCV a pyobjc)."""
import hashlib
import json
import platform
import threading
from collections import OrderedDict
from pathlib import Path

import cv2

from . import dresy
from . import nastaveni as N
from .i18n import _

VERZE = 1
MAX_PAMET = 800                # fotek v paměti (≈ 1–3 kB na fotku)
MAX_DISK = 20000               # souborů na disku; nejstarší se smažou
_PAMET = OrderedDict()
_ZAMEK = threading.Lock()
ZAPSANO = [0]                  # kolik souborů přibylo od posledního úklidu
_KOD = hashlib.sha1(b"".join(Path(f).read_bytes() for f in (__file__, dresy.__file__)), usedforsecurity=False).hexdigest()[:12]
_PODPIS = [None]


def slozka():
    return N.MEZIPAMET / "dresy_fotek"


def podpis():
    if _PODPIS[0] is None:
        verze = ""
        try:
            import objc
            verze = objc.__version__
        except Exception:
            pass
        _PODPIS[0] = hashlib.sha1("|".join([_KOD, cv2.__version__, platform.mac_ver()[0], platform.machine(), verze]).encode(),
                                  usedforsecurity=False).hexdigest()[:16]
    return _PODPIS[0]


def _cesta(otisk):
    k = hashlib.sha1(f"{VERZE}|{otisk}|{podpis()}".encode(), usedforsecurity=False).hexdigest()[:24]
    return slozka() / f"{k}.json"


class Cteni:
    """Co se z jedné fotky přečetlo. obraz() dekóduje fotku, až když v mezipaměti něco chybí."""

    def __init__(self, otisk, crc=None, obraz=None):
        """crc: součet pixelů dekódované fotky; None = fotka se nedekódovala (soubor se od minula nezměnil)."""
        self.otisk, self.crc, self._obraz = otisk, crc, obraz
        self.data, self.zmena = {}, False
        cesta = _cesta(otisk)
        with _ZAMEK:
            z = _PAMET.get(cesta.name)
            if z is not None:
                _PAMET.move_to_end(cesta.name)
        if z is not None and not cesta.exists():
            z = None                               # mezipaměť na disku někdo smazal – nevěřit ani paměti
        if z is None:
            try:
                z = json.loads(cesta.read_text(encoding="utf-8"))
                if z.get("v") != VERZE or z.get("otisk") != otisk or not isinstance(z.get("data"), dict):
                    z = None
            except Exception:
                z = None
        if z is not None and (crc is None or z.get("crc") == crc):
            self.crc = z.get("crc")
            self.data = dict(z["data"])

    def __bool__(self):
        return bool(self.data)

    def obraz(self):
        if callable(self._obraz):
            from .zpracovani import otisk_obrazu
            img = self._obraz()
            if img is None or otisk_obrazu(img) != self.otisk:       # fotku mezitím někdo přesunul nebo změnil
                raise ValueError(_("nelze načíst obrázek"))
            self._obraz = img
        return self._obraz

    def cti(self, klic, spocti):
        """Uložená hodnota pro klíč, jinak spocti() – uloží se, jen když u ní Vision neselhal."""
        klic = json.dumps(klic)
        if klic in self.data:
            return json.loads(self.data[klic])
        pred = dresy.pocet_selhani()
        v = spocti()
        if not dresy.STAV["vypnuto"] and dresy.pocet_selhani() == pred:
            self.data[klic] = json.dumps(v)
            self.zmena = True
        return v

    def uloz(self):
        if not self.zmena or self.crc is None:
            return
        self.zmena = False
        cesta = _cesta(self.otisk)
        z = {"v": VERZE, "otisk": self.otisk, "crc": self.crc, "data": dict(self.data)}
        with _ZAMEK:
            _PAMET[cesta.name] = z
            _PAMET.move_to_end(cesta.name)
            while len(_PAMET) > MAX_PAMET:
                _PAMET.popitem(last=False)
        try:
            N.zapis_atomicky(cesta, json.dumps(z, separators=(",", ":")))
            ZAPSANO[0] += 1
        except OSError:
            pass
