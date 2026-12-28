"""Správa sdílené databáze z mobilu.

Mobil (webová stránka na GitHub Pages, přidaná na plochu iPhonu) čte sdílenou databázi přímo ze soukromého
repozitáře a opravy zapisuje jako NÁVRHY (navrhy/…). Klíč správce v mobilu NENÍ: návrh je jen podepsaný
tajným „párovacím“ klíčem (HMAC-SHA256), který zná tento Mac a propojený mobil. Popisky správce při
synchronizaci takový návrh poznají, samy ho podepíšou klíčem správce a rozešlou jako běžnou opravu.

Návrh, jehož HMAC nesedí (nebo mobil byl odpojen), zůstane obyčejným návrhem ke schválení v okně.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import time

from . import nastaveni as N
from .i18n import _

ADRESA = "https://kvbgcvh2dt-maker.github.io/popisky/sprava/"
SLUZBA = "cz.lukaskabon.popisky"
UCET = "mobil-sprava"
SOUBOR = N.KOREN / ".aktualizace" / "mobil_klic"


class ChybaMobilu(Exception):
    pass


def _klicenka():
    from .synchronizace import _klicenka as k
    return k()


def _b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _z_b64u(t: str) -> bytes:
    return base64.urlsafe_b64decode(t + "=" * (-len(t) % 4))


def _cti(ucet=UCET, soubor=SOUBOR):
    kr = _klicenka()
    t = None
    if kr:
        try:
            t = kr.get_password(SLUZBA, ucet)
        except Exception:
            t = None
    if not t and soubor.exists():
        t = soubor.read_text().strip()
    try:
        return _z_b64u(t) if t else None
    except Exception:
        return None


def _zapis(raw, ucet=UCET, soubor=SOUBOR):
    kr = _klicenka()
    if kr:
        try:
            if raw is None:
                try:
                    kr.delete_password(SLUZBA, ucet)
                except Exception:
                    pass
            else:
                kr.set_password(SLUZBA, ucet, _b64u(raw))
                soubor.unlink(missing_ok=True)
                return
        except Exception:
            pass
    if raw is None:
        soubor.unlink(missing_ok=True)
        return
    soubor.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(soubor, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(_b64u(raw))
    os.chmod(soubor, 0o600)


def propojeno():
    return _cti() is not None


def _odkaz(tajemstvi):
    from . import synchronizace as SY
    nas = SY.nastaveni()
    token = SY._klic()
    if not (nas.get("repo") and token):
        raise ChybaMobilu(_("Nejdřív nastav sdílení databáze."))
    data = {"r": nas["repo"], "t": token, "k": _b64u(tajemstvi), "j": f"{nas.get('jmeno') or '?'} (mobil)"}
    return ADRESA + "#p=" + _b64u(json.dumps(data, ensure_ascii=False).encode("utf-8"))


def qr_svg(text):
    from .qrcodegen import QrCode
    qr = QrCode.encode_text(text, QrCode.Ecc.LOW)
    n, okraj = qr.get_size(), 3
    cesty = "".join(f"M{x + okraj},{y + okraj}h1v1h-1z" for y in range(n) for x in range(n) if qr.get_module(x, y))
    v = n + 2 * okraj
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {v} {v}" shape-rendering="crispEdges">'
            f'<rect width="100%" height="100%" fill="#fff"/><path d="{cesty}" fill="#000"/></svg>')


def stav(s_odkazem=False):
    from . import spravci as SP
    r = {"propojeno": propojeno(), "jsem_spravce": SP.jsem_spravce(), "adresa": ADRESA}
    if s_odkazem and r["propojeno"] and r["jsem_spravce"]:
        r["odkaz"] = _odkaz(_cti())
        r["qr"] = qr_svg(r["odkaz"])
    return r


def propojit():
    """Nový párovací klíč (starý mobil tím přestane platit) → odkaz a QR kód pro iPhone."""
    from . import spravci as SP
    if not SP.jsem_spravce():
        raise ChybaMobilu(_("Propojit mobil smí jen správce."))
    tajemstvi = secrets.token_bytes(32)
    odkaz = _odkaz(tajemstvi)                         # ověří i nastavení sdílení
    _zapis(tajemstvi)
    return {"propojeno": True, "odkaz": odkaz, "qr": qr_svg(odkaz), "adresa": ADRESA}


def odpojit():
    _zapis(None)
    return {"propojeno": False}


def podpis(text):
    """HMAC textu párovacím klíčem (pro nálezy, které čte jen propojený mobil); bez propojení ''."""
    tajemstvi = _cti()
    return base64.b64encode(hmac.new(tajemstvi, text.encode("utf-8"), hashlib.sha256).digest()).decode() if tajemstvi else ""


def over(navrh):
    """Návrh z propojeného mobilu → data návrhu (dict), jinak None."""
    m = navrh.get("mobil") if isinstance(navrh, dict) else None
    tajemstvi = _cti()
    if not tajemstvi or not isinstance(m, dict):
        return None
    obsah, podpis = m.get("obsah"), m.get("hmac")
    if not isinstance(obsah, str) or not isinstance(podpis, str) or len(obsah) > 32 * 1024:
        return None
    ocek = base64.b64encode(hmac.new(tajemstvi, obsah.encode("utf-8"), hashlib.sha256).digest()).decode()
    if not hmac.compare_digest(ocek, podpis):
        return None
    try:
        d = json.loads(obsah)
    except ValueError:
        return None
    if not isinstance(d, dict) or d.get("id") != navrh.get("id") or not isinstance(d.get("id"), str):
        return None
    # audit 10 M: starý podepsaný návrh (zkopírovaný z historie repozitáře) se po vypršení evidence vyřízených
    # nesmí provést znovu – návrh z mobilu platí MAX_STARI dní, pak už je jen obyčejným návrhem ke schválení
    kdy = d.get("kdy")
    try:
        t = time.mktime(time.strptime(str(kdy)[:19], "%Y-%m-%dT%H:%M:%S"))
    except (TypeError, ValueError, OverflowError):
        return None
    if not (time.time() - MAX_STARI * 86400 < t < time.time() + 86400):
        return None
    return {k: d.get(k) for k in ("id", "typ", "data", "kdo", "kdy")}


MAX_STARI = 30


def platne_vyrizeni(z_mobilu):
    """Audit 10 M: pokyn z mobilu „vyřídit návrh kolegy“ – {navrh: id, vysledek: schvalit|zamitnout, typ, data}."""
    from . import opravy as O
    d = z_mobilu.get("data") if isinstance(z_mobilu, dict) else None
    if z_mobilu.get("typ") != "vyridit_navrh" or not isinstance(d, dict):
        return False
    if not (isinstance(d.get("navrh"), str) and 0 < len(d["navrh"]) <= 40 and d.get("vysledek") in ("schvalit", "zamitnout")):
        return False
    return d["vysledek"] == "zamitnout" or O._platna_data(d.get("typ"), d.get("data"))
