"""Opravy sdílené databáze, které se provedou u všech (přejmenování, sloučení, smazání osoby či tváře,
úprava údajů osoby – strana, skupina, funkce v jazycích).

- Správce opravu PODEPÍŠE → uloží se do repozitáře (opravy/…) a každá aplikace ji při synchronizaci provede.
- Kolega, který správcem není, opraví jen u sebe → vznikne NÁVRH (navrhy/…), který správce schválí nebo zamítne.
- Platné opravy se uplatní i na data, která přijdou od kolegů (starý název se tak už nevrátí).
- Každá oprava má autora a čas → historie; správce ji může vrátit.
"""
import json
import secrets
import time

from . import nastaveni as N
from . import spravci as SP
from .i18n import _
from .nastaveni import normalizuj

TYPY = ("prejmenovat", "sloucit", "smazat_osobu", "smazat_tvar", "zrusit", "upravit")
POLE_UPRAVY = ("strana", "skupina", "popisy")


def _platna_uprava(z):
    """upravit: {"strana": text, "skupina": text, "popisy": {jazyk: text}} – aspoň jedno pole; prázdný text = smazat."""
    if not isinstance(z, dict) or not z or set(z) - set(POLE_UPRAVY):
        return False
    for k, v in z.items():
        if k == "popisy":
            if not isinstance(v, dict) or not v or not all(j in N.JAZYKY_POPISKU and isinstance(t, str) and len(t) <= 200
                                                         for j, t in v.items()):
                return False
        elif not isinstance(v, str) or len(v) > (60 if k == "skupina" else 200):
            return False
    return True


def _zamek():
    from .synchronizace import STAV_ZAMEK
    return STAV_ZAMEK


def _stav():
    from .synchronizace import nacti_stav
    return nacti_stav()


def do_fronty(cesta, obj):
    """Soubor k odeslání do repozitáře při příští synchronizaci (None = smazat)."""
    with _zamek():
        s = _stav()
        s.setdefault("k_odeslani", {})[cesta] = None if obj is None else json.dumps(obj, ensure_ascii=False)
        _uloz(s)


def _uloz(s):
    from .synchronizace import _uloz_stav
    _uloz_stav(s)


def _ja():
    from .synchronizace import nastaveni
    return nastaveni()["jmeno"] or "?"


def _platna_data(typ, data):
    if typ not in TYPY or not isinstance(data, dict):
        return False
    tx = lambda k: isinstance(data.get(k), str) and 0 < len(data[k]) <= 200
    return {"prejmenovat": tx("z") and tx("na"), "sloucit": tx("z") and tx("do"),
            "smazat_osobu": tx("jmeno"), "smazat_tvar": tx("jmeno") and tx("dhash"),
            "zrusit": tx("id"), "upravit": tx("jmeno") and _platna_uprava(data.get("zmeny"))}[typ]


# ------------------------------------------------------------------ vznik opravy / návrhu
def zaznamenej(typ, data):
    """Volá se po změně v Databázi. Správce → podepsaná oprava, ostatní → návrh. Vrací "oprava"/"navrh"/None."""
    from .synchronizace import je_nesdileny, nastaveno
    if not nastaveno() or not _platna_data(typ, data):
        return None
    if typ != "zrusit" and je_nesdileny(*(data.get(k) for k in ("z", "na", "do", "jmeno"))):
        return None                                   # nesdílená osoba – nic o ní neposílat
    zaklad = {"id": secrets.token_hex(8), "typ": typ, "data": data, "kdo": _ja(),
              "kdy": time.strftime("%Y-%m-%dT%H:%M:%S")}
    with _zamek():
        r = _zaznamenej(zaklad)
    from .statistiky import pricti
    pricti(**{"oprav" if r == "oprava" else "navrhu": 1})
    return r


def _zaznamenej(zaklad):
    s = _stav()
    fronta = s.setdefault("k_odeslani", {})
    if SP.jsem_spravce():
        o = SP.podepis(zaklad)
        s.setdefault("opravy", {})[o["id"]] = o           # u mě už provedená
        fronta[cesta_opravy(o)] = json.dumps(o, ensure_ascii=False)
        _uloz(s)
        return "oprava"
    s.setdefault("moje_navrhy", {})[zaklad["id"]] = zaklad
    fronta[f"navrhy/{zaklad['id']}.json"] = json.dumps(zaklad, ensure_ascii=False)
    _uloz(s)
    return "navrh"


def cesta_opravy(o):
    return f"opravy/{o['kdy'].replace(':', '').replace('-', '')}-{o['id']}.json"


def schval_navrh(navrh):
    """Správce schválí návrh kolegy → podepsaná oprava (autor návrhu zůstane zapsaný) a návrh zmizí."""
    if not SP.jsem_spravce():
        raise SP.ChybaSpravcu(_("Tohle smí jen správce."))
    if not _platna_data(navrh.get("typ"), navrh.get("data")):
        raise SP.ChybaSpravcu(_("Neplatný návrh."))
    o = SP.podepis({"id": secrets.token_hex(8), "typ": navrh["typ"], "data": navrh["data"],
                    "kdo": _ja(), "navrhl": str(navrh.get("kdo", ""))[:60],
                    "kdy": time.strftime("%Y-%m-%dT%H:%M:%S")})
    proved(o)
    with _zamek():
        _uloz_schvalenou(o, navrh)
    return o


def _uloz_schvalenou(o, navrh):
    s = _stav()
    s.setdefault("opravy", {})[o["id"]] = o
    s.setdefault("k_odeslani", {})[cesta_opravy(o)] = json.dumps(o, ensure_ascii=False)
    s["k_odeslani"][f"navrhy/{navrh['id']}.json"] = None
    s.get("navrhy", {}).pop(navrh["id"], None)
    _uloz(s)


def zamitni_navrh(navrh_id):
    if not SP.jsem_spravce():
        raise SP.ChybaSpravcu(_("Tohle smí jen správce."))
    with _zamek():
        s = _stav()
        s.setdefault("k_odeslani", {})[f"navrhy/{navrh_id}.json"] = None
        s.get("navrhy", {}).pop(navrh_id, None)
        _uloz(s)


def vrat(oprava_id):
    """Vrácení opravy: smazání/sloučení se přestane uplatňovat (data se vrátí od kolegů),
    přejmenování se vrátí opačným přejmenováním."""
    from . import sprava as S
    s = _stav()
    o = s.get("opravy", {}).get(oprava_id)
    if not o:
        raise SP.ChybaSpravcu(_("Oprava nenalezena."))
    zaznamenej("zrusit", {"id": oprava_id})
    if o["typ"] == "prejmenovat":
        try:
            S.uloz_osobu(o["data"]["na"], {"jmeno": o["data"]["z"]}, cast=["jmeno"])
        except S.Chyba:
            pass
        zaznamenej("prejmenovat", {"z": o["data"]["na"], "na": o["data"]["z"]})


def znovu_zalozene():
    """Osoba, kterou správce dřív smazal, je teď v mé databázi znovu (fotograf ji založil podruhé –
    omyl při mazání nebo jiný člověk se stejným jménem). Smazání se zruší, jinak by ji kolegové nikdy nedostali.
    Smazání, které teprve přišlo, se provede dřív (v _sprava_faze), takže tu zůstanou jen opravdu nově založené."""
    from .databaze import Databaze
    s = _stav()
    vse = list(s.get("opravy", {}).values()) + list(s.get("moje_navrhy", {}).values())
    zrusene = {o["data"].get("id") for o in vse if o.get("typ") == "zrusit" and isinstance(o.get("data"), dict)}
    smazane = [o for o in s.get("opravy", {}).values()
               if o.get("typ") == "smazat_osobu" and o.get("id") not in zrusene and isinstance(o.get("data"), dict)]
    if not smazane:
        return []
    mam = set(Databaze().osoby)
    out = []
    for o in smazane:
        if normalizuj(str(o["data"].get("jmeno", ""))) in mam:
            zaznamenej("zrusit", {"id": o["id"]})
            out.append(o["data"].get("jmeno"))
    return out


# ------------------------------------------------------------------ provedení u mě
def proved(o):
    """Provede platnou opravu v mé databázi. Chybějící osoba nevadí (prostě tu není)."""
    from . import sprava as S
    from .sdileni import _dhash_souboru, _stejne
    typ, d = o.get("typ"), o.get("data", {})
    try:
        if typ == "prejmenovat":
            if S._slozka_osoby(d["z"]) or _na_soupisce(d["z"]):
                if (S._slozka_osoby(d["na"]) or _na_soupisce(d["na"])) and normalizuj(d["z"]) != normalizuj(d["na"]):
                    S.slouc_osoby(d["z"], d["na"])
                else:
                    S.uloz_osobu(d["z"], {"jmeno": d["na"]}, cast=["jmeno"])
        elif typ == "sloucit":
            if S._slozka_osoby(d["z"]) or _na_soupisce(d["z"]):
                if S._slozka_osoby(d["do"]) or _na_soupisce(d["do"]):
                    S.slouc_osoby(d["z"], d["do"])
                else:
                    S.uloz_osobu(d["z"], {"jmeno": d["do"]}, cast=["jmeno"])
        elif typ == "smazat_osobu":
            if S._slozka_osoby(d["jmeno"]) or _na_soupisce(d["jmeno"]):
                S.smaz_osoby([d["jmeno"]])
        elif typ == "upravit":
            if S._slozka_osoby(d["jmeno"]):
                z = d["zmeny"]
                udaje = {k: (" ".join(v.split()) if isinstance(v, str) else v) for k, v in z.items()}
                S.uloz_osobu(d["jmeno"], udaje, cast=list(udaje))
        elif typ == "smazat_tvar":
            h = int(d["dhash"], 16)
            sl = S._slozka_osoby(d["jmeno"])
            if sl:
                for f in list(sl.iterdir()):
                    if f.suffix.lower() in (".jpg", ".jpeg", ".png") and _stejne(_dhash_souboru(f), h):
                        S._do_kose(f)
            from .databaze import slozka_vyrezu
            v = slozka_vyrezu(normalizuj(d["jmeno"])) / "plus"
            if v.exists():
                smazano = False
                for f in list(v.glob("*.jpg")):
                    if _stejne(_dhash_souboru(f), h):
                        S._do_kose(f); smazano = True
                if smazano:
                    S._prepocitej_naucene(normalizuj(d["jmeno"]))
    except (S.Chyba, OSError, KeyError, ValueError):
        return False
    return True


def _na_soupisce(jmeno):
    from . import sprava as S
    k = normalizuj(jmeno)
    return any(normalizuj(j) == k for kl in S._kluby() for _c, j, _p in S._cti_soupisku(kl))


def zpracuj_z_repa(soubory_opravy, hlaseni=lambda *_a: None):
    """soubory_opravy: [obj] z repozitáře. Provede nové platné opravy (podepsané správcem), ostatní zahodí."""
    s = _stav()
    znama = s.setdefault("opravy", {})
    spatne = set(s.get("opravy_neplatne", []))
    if s.get("znam_typy") != list(TYPY):              # nová verze zná víc typů oprav → zkusit znovu
        spatne = set()
        s["znam_typy"] = list(TYPY)
    klice = SP.duveryhodne_klice()
    nove = []
    for o in soubory_opravy:
        if not isinstance(o, dict) or o.get("id") in znama or o.get("id") in spatne:
            continue
        if not (SP.podpis_plati(o) and o.get("klic") in klice and _platna_data(o.get("typ"), o.get("data"))):
            spatne.add(str(o.get("id")))
            continue
        nove.append(o)
    nove.sort(key=lambda o: str(o.get("kdy", "")))
    for o in nove:
        if o["typ"] != "zrusit":
            proved(o)
        znama[o["id"]] = o
        hlaseni(_("Oprava od {k}: {p}", k=o.get("kdo", "?"), p=popis(o)))
    s["opravy_neplatne"] = sorted(spatne)[-500:]
    _uloz(s)
    return len(nove)


def popis(o):
    d = o.get("data", {})
    if o.get("typ") == "zrusit" and isinstance(d, dict):
        puv = _stav().get("opravy", {}).get(d.get("id"))
        if puv and puv.get("typ") != "zrusit":
            return _("vrácení opravy") + ": " + popis(puv)
    return {"prejmenovat": _("přejmenování {a} → {b}", a=d.get("z"), b=d.get("na")),
            "sloucit": _("sloučení {a} → {b}", a=d.get("z"), b=d.get("do")),
            "smazat_osobu": _("smazání osoby {a}", a=d.get("jmeno")),
            "smazat_tvar": _("smazání jedné tváře u {a}", a=d.get("jmeno")),
            "zrusit": _("vrácení opravy"),
            "upravit": _("úprava údajů {a}: {z}", a=d.get("jmeno"), z=_popis_zmen(d.get("zmeny")))}.get(o.get("typ"), "?")


def _popis_zmen(z):
    if not isinstance(z, dict):
        return ""
    casti = []
    for k, v in z.items():
        if k == "popisy" and isinstance(v, dict):
            casti += [f"{_('funkce')} {j}: {t or '—'}" for j, t in v.items()]
        else:
            casti.append(f"{ {'strana': _('strana'), 'skupina': _('skupina')}.get(k, k)}: {v or '—'}")
    return ", ".join(casti)


def znovu_upravy():
    """Úpravy údajů platí i po sloučení s daty kolegů (ta mohou přinést starou hodnotu) – provede je znovu."""
    s = _stav()
    vse = list(s.get("opravy", {}).values())
    zrusene = {o["data"]["id"] for o in vse if o.get("typ") == "zrusit" and isinstance(o.get("data"), dict)}
    for o in sorted((o for o in vse if o.get("typ") == "upravit" and o.get("id") not in zrusene),
                    key=lambda o: str(o.get("kdy", ""))):
        proved(o)


# ------------------------------------------------------------------ filtr pro data od kolegů
def filtr():
    """(prevod(jmeno) -> nové jméno | None = smazaný, zahodit_tvar(jmeno, dhash) -> bool)
    z platných oprav (bez vrácených) a mých čekajících návrhů."""
    s = _stav()
    vse = list(s.get("opravy", {}).values()) + list(s.get("moje_navrhy", {}).values())
    zrusene = {o["data"]["id"] for o in vse if o.get("typ") == "zrusit"}
    vse = sorted((o for o in vse if o.get("typ") != "zrusit" and o.get("id") not in zrusene),
                 key=lambda o: str(o.get("kdy", "")))
    mapa, tvare = {}, []

    def nastav(a, b):
        ka = normalizuj(a)
        if b is not None:
            mapa.pop(normalizuj(b), None)                  # cíl je teď platné jméno
            for k, v in list(mapa.items()):
                if v is not None and normalizuj(v) == ka:
                    mapa[k] = b
        mapa[ka] = b

    for o in vse:
        d = o.get("data", {})
        if o["typ"] == "prejmenovat":
            nastav(d["z"], d["na"])
        elif o["typ"] == "sloucit":
            nastav(d["z"], d["do"])
        elif o["typ"] == "smazat_osobu":
            nastav(d["jmeno"], None)
        elif o["typ"] == "smazat_tvar":
            try:
                tvare.append((normalizuj(d["jmeno"]), int(d["dhash"], 16)))
            except ValueError:
                pass

    def prevod(jmeno):
        k = normalizuj(jmeno)
        return mapa[k] if k in mapa else jmeno

    def zahodit_tvar(jmeno, h):
        from .sdileni import _stejne
        k = normalizuj(jmeno)
        return any(k == kj and _stejne(h, hh) for kj, hh in tvare)

    return prevod, zahodit_tvar


def _sdileni_nastaveno():
    try:
        from .synchronizace import nastaveno
        return nastaveno()
    except Exception:
        return False


def prehled():
    """Pro záložku Správa."""
    s = _stav()
    klice = SP.duveryhodne_klice()
    opravy = sorted(s.get("opravy", {}).values(), key=lambda o: str(o.get("kdy", "")), reverse=True)
    zrusene = {o["data"]["id"] for o in opravy if o.get("typ") == "zrusit"}
    return {
        "jsem_spravce": SP.jsem_spravce(), "jsem_hlavni": SP.jsem_hlavni(), "sdileni_nastaveno": _sdileni_nastaveno(),
        "muj_klic": SP.muj_verejny(), "spravci": SP.seznam().get("spravci", []),
        "zadosti": list(s.get("zadosti", {}).values()),
        "navrhy": sorted(s.get("navrhy", {}).values(), key=lambda o: str(o.get("kdy", ""))),
        "moje_navrhy": list(s.get("moje_navrhy", {}).values()),
        "historie": [{"id": o["id"], "typ": o["typ"], "data": o.get("data", {}), "popis": popis(o), "kdo": o.get("kdo", ""),
                      "navrhl": o.get("navrhl", ""), "kdy": o.get("kdy", ""), "vraceno": o["id"] in zrusene,
                      "podepsal": klice.get(o.get("klic"), "?")} for o in opravy[:300]],
        "ceka_na_odeslani": len(s.get("k_odeslani", {})),
        **_prestupy(),
        "hlaseni": _hlaseni(),
        "hlaseni_historie": _hlaseni_historie(),
    }


def _hlaseni_historie():
    try:
        from . import hlaseni as HL
        return HL.historie()[:500]
    except Exception:
        return []


def _hlaseni():
    try:
        from . import hlaseni as HL
        return HL.seznam()
    except Exception:
        return []


def _prestupy():
    try:
        from . import prestupy as PR
        p = PR.prehled()
        return {"prestupy": p["prestupy"], "prestupy_nove": p["nove"]}
    except Exception:
        return {"prestupy": [], "prestupy_nove": 0}
