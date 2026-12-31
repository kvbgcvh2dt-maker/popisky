"""Opravy sdílené databáze, které se provedou u všech (přejmenování, sloučení, smazání osoby či tváře,
úprava údajů osoby – strana, skupina, funkce v jazycích).

- Správce opravu PODEPÍŠE → uloží se do repozitáře (opravy/…) a každá aplikace ji při synchronizaci provede.
- Kolega, který správcem není, opraví jen u sebe → vznikne NÁVRH (navrhy/…), který správce schválí nebo zamítne.
- Platné opravy se uplatní i na data, která přijdou od kolegů (starý název se tak už nevrátí).
- Každá oprava má autora a čas → historie; správce ji může vrátit.
"""
import json
from collections import Counter
import secrets
import time

from . import nastaveni as N
from . import spravci as SP
from .i18n import _
from .nastaveni import normalizuj

TYPY = ("prejmenovat", "sloucit", "smazat_osobu", "smazat_tvar", "zrusit", "upravit", "vycistit_naucene",
        "klub", "skupina", "strana", "dres")
MAX_HISTORIE = 3000          # kolik oprav dostane okno (hledá se ve všech, najednou se jich ukáže 300)
OSOBNI = ("prejmenovat", "sloucit", "smazat_osobu", "smazat_tvar", "upravit", "vycistit_naucene")
MAX_HRACU_DRES = 120
MAX_DHASHU = 2000
POLE_UPRAVY = ("strana", "skupina", "popisy", "jmena")   # audit 7 P: i jméno v jiném jazyce (okno osoby)
# audit 7 P: s novým polem úprav se dřív odmítnuté opravy (starší verze je brala jako neplatné) zkusí znovu
ZNAME_TYPY = list(TYPY) + ["upravit:jmena"]


def _platna_uprava(z):
    """upravit: {"strana": text, "skupina": text, "popisy": {jazyk: text}} – aspoň jedno pole; prázdný text = smazat."""
    if not isinstance(z, dict) or not z or set(z) - set(POLE_UPRAVY):
        return False
    for k, v in z.items():
        if k in ("popisy", "jmena"):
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
            "zrusit": tx("id"), "upravit": tx("jmeno") and _platna_uprava(data.get("zmeny")),
            "vycistit_naucene": tx("jmeno") and _platne_dhashe(data.get("dhashe")),
            "klub": _platna_struktura("klub", data), "skupina": _platna_struktura("skupina", data),
            "strana": _platna_struktura("strana", data), "dres": _platny_dres(data)}[typ]


# klub / skupina / strana: {"akce": …, …} – přejmenování, sloučení, smazání a nastavení (zkratka, sport, typ)
_STRUKTURA = {
    "klub": {"prejmenovat": ("z", "na"), "sloucit": ("z", "do"), "smazat": ("nazev",),
             "zkratka": ("klub",), "sport": ("klub",)},
    "skupina": {"prejmenovat": ("z", "na"), "smazat": ("nazev",), "typ": ("skupina",)},
    "strana": {"prejmenovat": ("z", "na"), "smazat": ("nazev",)},
}


def _platna_struktura(co, d):
    pov = _STRUKTURA[co].get(d.get("akce"))
    if pov is None or not all(isinstance(d.get(k), str) and 0 < len(d[k]) <= 120 for k in pov):
        return False
    for k in ("zkratka", "sport", "typ", "do_skupiny"):          # volitelné texty (prázdné = zrušit)
        if k in d and not (isinstance(d[k], str) and len(d[k]) <= 60):
            return False
    return "i_hrace" not in d or isinstance(d["i_hrace"], bool)


def _platny_dres(d):
    """dres: {"klub": název, "hraci": [[jméno, číslo], …]} – změněná čísla dresů v klubu."""
    h = d.get("hraci")
    return (isinstance(d.get("klub"), str) and 0 < len(d["klub"]) <= 120 and isinstance(h, list)
            and 0 < len(h) <= MAX_HRACU_DRES and all(
                isinstance(x, list) and len(x) == 2 and isinstance(x[0], str) and 0 < len(x[0]) <= 200
                and isinstance(x[1], str) and len(x[1]) <= 4 and (x[1] == "" or x[1].isdecimal()) for x in h))


def _platne_dhashe(v):
    import re
    return isinstance(v, list) and len(v) <= MAX_DHASHU and all(
        isinstance(h, str) and re.fullmatch(r"[0-9a-f]{1,64}", h) for h in v)


# ------------------------------------------------------------------ vznik opravy / návrhu
def zaznamenej(typ, data):
    """Volá se po změně v Databázi. Správce → podepsaná oprava, ostatní → návrh. Vrací "oprava"/"navrh"/None."""
    from .synchronizace import je_nesdileny, nastaveno
    if not nastaveno() or not _platna_data(typ, data):
        return None
    if typ in OSOBNI and je_nesdileny(*(data.get(k) for k in ("z", "na", "do", "jmeno"))):
        return None                                   # nesdílená osoba – nic o ní neposílat
    zaklad = {"id": secrets.token_hex(8), "typ": typ, "data": data, "kdo": _ja(),
              "kdy": time.strftime("%Y-%m-%dT%H:%M:%S"), "ms": _ms()}
    with _zamek():
        r = _zaznamenej(zaklad)
    from .statistiky import pricti
    pricti(**{"oprav" if r == "oprava" else "navrhu": 1})
    return r


def _zaznamenej(zaklad):
    s = _stav()
    fronta = s.setdefault("k_odeslani", {})
    if zaklad["typ"] == "zrusit":
        s["stazeno"] = {}                              # vrácená oprava: data kolegů se při synchronizaci sloučí znovu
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
    from . import vraceni as V
    zpet = None
    if navrh["typ"] == "zrusit":
        # vrácení z mobilu: i tady se vrátí původní hodnota (2.9.2). Když to nejde (starší oprava, novější úprava),
        # platí dosavadní chování – oprava se jen přestane uplatňovat.
        puv = _stav().get("opravy", {}).get(navrh["data"]["id"])
        if puv and puv.get("typ") in V.HODNOTOVE and puv["id"] not in _zrusene_id():
            try:
                zpet = V.proved(puv)
            except SP.ChybaSpravcu:
                pass
    o = SP.podepis({"id": secrets.token_hex(8), "typ": navrh["typ"], "data": V.dopln_pred(navrh["typ"], navrh["data"]),
                    "kdo": _ja(), "navrhl": str(navrh.get("kdo", ""))[:60],
                    "navrh_id": str(navrh.get("id", ""))[:40],
                    "kdy": time.strftime("%Y-%m-%dT%H:%M:%S"), "ms": _ms()})
    proved(o)
    with _zamek():
        _uloz_schvalenou(o, navrh)
    if zpet and zpet[0]:
        zaznamenej(zpet[0], zpet[1])
    return o


def _zrusene_id():
    return {o["data"].get("id") for o in _stav().get("opravy", {}).values()
            if isinstance(o, dict) and o.get("typ") == "zrusit" and isinstance(o.get("data"), dict)}


def _uloz_schvalenou(o, navrh):
    s = _stav()
    s.setdefault("opravy", {})[o["id"]] = o
    s.setdefault("k_odeslani", {})[cesta_opravy(o)] = json.dumps(o, ensure_ascii=False)
    s["k_odeslani"][f"navrhy/{navrh['id']}.json"] = None
    if o.get("typ") == "zrusit":
        s["stazeno"] = {}                              # audit 10 M: jako u vlastní opravy – data kolegů sloučit znovu
    s.get("navrhy", {}).pop(navrh["id"], None)
    _uloz(s)


def zamitni_navrh(navrh_id):
    if not SP.jsem_spravce():
        raise SP.ChybaSpravcu(_("Tohle smí jen správce."))
    zaz = SP.podepis({"id": str(navrh_id)[:40], "vysledek": "zamitnuto", "kdo": _ja(),
                      "kdy": time.strftime("%Y-%m-%dT%H:%M:%S")})
    with _zamek():
        s = _stav()
        s.setdefault("k_odeslani", {})[f"navrhy/{navrh_id}.json"] = None
        # vyřízení se eviduje – navrhovatel tak pozná zamítnutí od ztráty návrhu (ztracený pošle znovu)
        s["k_odeslani"][f"vyrizene/{navrh_id}.json"] = json.dumps(zaz, ensure_ascii=False)
        s.get("navrhy", {}).pop(navrh_id, None)
        _uloz(s)


def vrat(oprava_id):
    """Vrácení opravy u všech → hláška pro správce ("" = vrátilo se všechno). Smazaná osoba se vrátí z koše,
    přejmenování opačným přejmenováním, úprava údajů, čísel, klubů, skupin a stran uloženou původní hodnotou
    (vraceni.py, 2.9.2). Co vrátit nejde, se odmítne a nic se nezapíše."""
    from . import vraceni as V
    from . import sprava as S
    s = _stav()
    o = s.get("opravy", {}).get(oprava_id)
    if not o:
        raise SP.ChybaSpravcu(_("Oprava nenalezena."))
    if o.get("typ") == "vycistit_naucene":
        # smazané naučené tváře jsou u kolegů pryč – vrátit je nejde, naučí se znovu z Kontroly
        raise SP.ChybaSpravcu(_("Vyčištění naučených tváří nejde vrátit. Program se osobu naučí znovu při Kontrole."))
    if o.get("typ") in NEVRATNE:
        # sloučení spojí fotky, naučené tváře i soupisky dvou osob a u kolegů už je provedené –
        # „vrácení“ by nic nerozdělilo, jen by se přestalo uplatňovat na nová data. Poctivě: nevratné.
        raise SP.ChybaSpravcu(_("Sloučení nejde vrátit. Pokud šlo o dva různé lidi, založ druhou osobu znovu a přesuň k ní fotky."))
    if o.get("typ") == "smazat_osobu":
        # audit 2 B: osoba se vrátí z koše (u mě i u kolegů) – dřív jen náhodou ze zastaralého balíčku kolegy
        zaznamenej("zrusit", {"id": oprava_id, "z_kose": "ano"})
        if not _vrat_smazanou(o) and not S._slozka_osoby(str(o["data"].get("jmeno") or "")):
            return _("V koši tohohle počítače už osoba není. Vrátí se, jen pokud ji v koši ještě má některý kolega.")
        return ""
    if o.get("typ") == "zrusit":
        raise SP.ChybaSpravcu(_("Neplatný požadavek."))
    if oprava_id in _zrusene_id():
        raise SP.ChybaSpravcu(_("Tahle oprava už je vrácená."))
    if o["typ"] == "prejmenovat":
        ted = V._dnesni_osoba(o["data"]["na"]) or o["data"]["na"]        # mezitím znovu přejmenovaná osoba
        if ted == o["data"]["z"]:
            raise SP.ChybaSpravcu(_("Tenhle údaj mezitím změnila novější úprava, ta zůstane. Vrátit není co."))
        if S._slozka_osoby(ted) or _na_soupisce(ted):
            try:
                S.uloz_osobu(ted, {"jmeno": o["data"]["z"]}, cast=["jmeno"])
            except S.Chyba as e:
                # původní jméno už patří někomu jinému – rozeslané vrácení by oba lidi u kolegů sloučilo
                raise SP.ChybaSpravcu(str(e))
        zaznamenej("zrusit", {"id": oprava_id})
        zaznamenej("prejmenovat", {"z": ted, "na": o["data"]["z"]})
        return ""
    typ, data, hlaska = V.proved(o)
    zaznamenej("zrusit", {"id": oprava_id})
    if typ:
        zaznamenej(typ, data)
    return hlaska


NEVRATNE = ("sloucit", "vycistit_naucene")


def _vrat_smazanou(puv):
    """Vrácené smazání osoby: složka a naučené tváře z koše (jen když osoba v databázi zase není)."""
    from . import sprava as S
    if isinstance(puv, dict) and puv.get("typ") == "smazat_osobu" and isinstance(puv.get("data"), dict):
        try:
            return S.obnov_z_kose(str(puv["data"].get("jmeno") or ""))
        except (OSError, S.Chyba):
            return False
    return False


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


def po_obnove_zalohy():
    """Audit 2 B: obnova místní zálohy vrátí databázi do stavu před dny, ale evidence oprav (sdileni.json) v záloze
    není – opravy správců od té doby by se už nikdy neprovedly. Hůř: osoby smazané po vytvoření zálohy by
    znovu_zalozene vzalo jako „znovu založené“ a smazání zrušilo pro všechny. Proto se po obnově provedou všechny
    platné opravy znovu (jsou idempotentní, jako u nového kolegy) a data kolegů se příště sloučí znovu."""
    s = _stav()
    vse = list(s.get("opravy", {}).values())
    if not vse:
        # audit 8 S: i bez oprav – obnovená (starší) databáze nemá data kolegů z doby po záloze; s původní
        # evidencí stažení by se už nikdy znovu nestáhla (stahuje se jen kolega, který se změnil)
        with _zamek():
            st = _stav()
            if st.get("stazeno"):
                st["stazeno"] = {}
                _uloz(st)
        return 0
    zrusene = {o["data"].get("id") for o in vse if o.get("typ") == "zrusit" and isinstance(o.get("data"), dict)}
    n = 0
    for o in sorted((o for o in vse if isinstance(o, dict) and o.get("typ") in OSOBNI and o.get("id") not in zrusene
                     and isinstance(o.get("data"), dict)), key=_poradi):
        try:
            if o["typ"] == "vycistit_naucene":
                n += _vycisti_jen_dhashe(o["data"])     # tváře naučené až po vyčištění zůstanou
            elif proved(dict(o)):
                n += 1
        except Exception:
            continue
    znovu_strukturu()                                  # kluby, skupiny, strany, čísla – smazání jen u převzatých dat
    with _zamek():
        st = _stav()
        st["stazeno"] = {}
        _uloz(st)
    return n


def _vycisti_jen_dhashe(d):
    """Vyčištění naučených tváří znovu (po obnově zálohy): jen výřezy z opravy (podle dhash), ne celá osoba."""
    from . import sprava as S
    from .databaze import slozka_vyrezu
    from .sdileni import _dhash_souboru, _stejne
    k = normalizuj(d.get("jmeno", ""))
    hashe = [int(h, 16) for h in d.get("dhashe") or []]
    smazano = 0
    for typ_v in ("plus", "minus"):
        sl = slozka_vyrezu(k) / typ_v
        for f in list(sl.glob("*.jpg")) if sl.exists() else []:
            if any(_stejne(_dhash_souboru(f), h) for h in hashe):
                S._do_kose(f)
                smazano += 1
    if smazano:
        S._prepocitej_naucene(k)
    return 1 if smazano else 0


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
            if not S._slozka_osoby(d["jmeno"]):
                from .cizi_pismena import Databazova
                d = dict(d, jmeno=Databazova(rozliseni=True).najdi(d["jmeno"]) or d["jmeno"])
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
        elif typ == "zrusit":
            if d.get("z_kose"):                            # schválený návrh „vrátit smazání“
                _vrat_smazanou(_stav().get("opravy", {}).get(d.get("id")))
        elif typ in ("klub", "skupina", "strana", "dres"):
            return _proved_strukturu(typ, dict(d, _kdy=o.get("kdy", "")) if typ == "dres" else d)
        elif typ == "vycistit_naucene":
            from .databaze import slozka_vyrezu
            k = normalizuj(d["jmeno"])
            if slozka_vyrezu(k).exists():
                for typ_v in ("plus", "minus"):
                    for f in list((slozka_vyrezu(k) / typ_v).glob("*.jpg")) if (slozka_vyrezu(k) / typ_v).exists() else []:
                        S._do_kose(f)
                S._prepocitej_naucene(k)
            else:
                S._smaz_z_naucenych(d["jmeno"])
    except (S.Chyba, OSError, KeyError, ValueError):
        return False
    return True


def _na_soupisce(jmeno):
    """Je osoba na soupisce nebo v kódech Photo Mechanicu (trenér, hráč bez čísla)?"""
    from . import sprava as S
    from .kody import nacti as nacti_kody
    k = normalizuj(jmeno)
    if any(normalizuj(j) == k for kl in S._kluby() for _c, j, _p in S._cti_soupisku(kl)):
        return True
    return any(normalizuj(o.get("jmeno", "")) == k for zaz in nacti_kody().values() if isinstance(zaz, dict)
               for o in zaz.get("osoby", []) if isinstance(o, dict))


_PRIORITA = {"prejmenovat": 0, "sloucit": 0, "smazat_osobu": 1}


def _ms():
    """Audit 7 P: pořadí vzniku i uvnitř jedné vteřiny (dvě úpravy téže funkce rychle po sobě)."""
    _MS["n"] = max(_MS["n"] + 1, int(time.time() * 1000))
    return _MS["n"]


_MS = {"n": 0}


def _poradi(o):
    """Pořadí oprav: čas; ve stejné vteřině nejdřív přejmenování / sloučení (úprava údajů na NOVÉ jméno pak
    osobu najde), pak pořadí vzniku (audit 7 P: dvě úpravy téhož pole ve stejné vteřině – jinak by vyhrála
    náhodná podle id), pak id – stejné u všech, výsledek nezávisí na pořadí stažení."""
    ms = o.get("ms")
    return (str(o.get("kdy", "")), _PRIORITA.get(o.get("typ"), 2), ms if isinstance(ms, int) and not isinstance(ms, bool) else 0,
            str(o.get("id", "")))


def platna_oprava(o):
    return (isinstance(o, dict) and isinstance(o.get("id"), str) and 0 < len(o["id"]) <= 40
            and SP.podpis_plati(o) and SP.klic_plati(o.get("klic"), o.get("kdy", ""))
            and _platna_data(o.get("typ"), o.get("data")))


def zpracuj_z_repa(soubory_opravy, hlaseni=lambda *_a: None):
    """soubory_opravy: [obj] nebo [(obj, sha souboru)] z repozitáře. Provede nové platné opravy
    (podepsané správcem), ostatní zahodí. Neplatné se evidují podle OBSAHU (sha), ne podle id –
    podvrh se stejným id tak nezablokuje pravou opravu; nejdřív se vždy berou platné."""
    s = _stav()
    znama = s.setdefault("opravy", {})
    spatne = set(s.get("opravy_neplatne", []))
    verze_sez = int(SP.seznam().get("verze", 0) or 0)
    if s.get("znam_typy") != ZNAME_TYPY or s.get("neplatne_seznam") != verze_sez:
        spatne = set()                                 # nová verze programu / jiný seznam správců → zkusit znovu
        s["znam_typy"] = ZNAME_TYPY
        s["neplatne_seznam"] = verze_sez
    polozky = [(x if isinstance(x, tuple) else (x, None)) for x in soubory_opravy]
    nove, neplatne = {}, []
    for o, sha in polozky:
        klic_sp = sha or ("id:" + str(o.get("id")) if isinstance(o, dict) else "")
        if not isinstance(o, dict) or o.get("id") in znama or klic_sp in spatne:
            continue
        if platna_oprava(o):
            nove.setdefault(o["id"], o)
        else:
            neplatne.append(klic_sp)
    spatne |= set(neplatne)
    nove = sorted(nove.values(), key=_poradi)
    for o in nove:
        if o["typ"] != "zrusit":
            proved(o)
        elif o["data"].get("z_kose"):
            _vrat_smazanou(znama.get(o["data"].get("id")))
        else:
            from .vraceni import po_zruseni
            po_zruseni(znama.get(o["data"].get("id")))
        znama[o["id"]] = o
        hlaseni(_("Oprava od {k}: {p}", k=o.get("kdo", "?"), p=popis(o)))
    # audit 2 B: provedené opravy samy mění stav synchronizace (přejmenování přesune evidenci převzatých souborů,
    # přestup se zaznamená…) – uložit jen to, co se změnilo tady, do AKTUÁLNÍHO stavu (ne starou kopii celou)
    akt = _stav()
    akt.setdefault("opravy", {}).update({o["id"]: o for o in nove})
    for k in ("znam_typy", "neplatne_seznam"):
        if k in s:
            akt[k] = s[k]
    if any(o["typ"] == "zrusit" for o in nove):
        akt["stazeno"] = {}                            # vrácená oprava: data kolegů se musí sloučit znovu
    akt["opravy_neplatne"] = sorted(spatne)[-2000:]
    akt["odmitnute_pocet"] = len(spatne)
    _uloz(akt)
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
            "upravit": _("úprava údajů {a}: {z}", a=d.get("jmeno"), z=_popis_zmen(d.get("zmeny"))),
            "vycistit_naucene": _("vyčištění naučených tváří {a}", a=d.get("jmeno")),
            "klub": _popis_struktury(_("klub"), d), "skupina": _popis_struktury(_("skupina"), d),
            "strana": _popis_struktury(_("strana"), d),
            "dres": _("čísla dresů v klubu {k}: {h}", k=d.get("klub"),
                      h=", ".join(f"{j} {c}" for j, c in (d.get("hraci") or [])[:6]))}.get(o.get("typ"), "?")


def _popis_struktury(co, d):
    a = d.get("akce")
    if a in ("prejmenovat", "sloucit"):
        return _("{co}: {a} → {b}", co=co, a=d.get("z"), b=d.get("na") or d.get("do"))
    if a == "smazat":
        return _("{co}: smazání {a}", co=co, a=d.get("nazev"))
    if a == "zkratka":
        return _("{co} {a}: zkratka pro PM {b}", co=co, a=d.get("klub"), b=d.get("zkratka") or "–")
    if a == "sport":
        return _("{co} {a}: sport {b}", co=co, a=d.get("klub"), b=d.get("sport") or "–")
    if a == "typ":
        return _("{co} {a}: typ {b}", co=co, a=d.get("skupina"), b=d.get("typ") or "–")
    return co


def _popis_zmen(z):
    if not isinstance(z, dict):
        return ""
    casti = []
    for k, v in z.items():
        if k == "popisy" and isinstance(v, dict):
            casti += [f"{_('funkce')} {j}: {t or '—'}" for j, t in v.items()]
        elif k == "jmena" and isinstance(v, dict):
            casti += [f"{_('jméno')} {j}: {t or '—'}" for j, t in v.items()]
        else:
            casti.append(f"{ {'strana': _('strana'), 'skupina': _('skupina')}.get(k, k)}: {v or '—'}")
    return ", ".join(casti)


def _klub_je(nazev):
    from . import sprava as S
    return bool(nazev) and (S.SOUPISKY / f"{nazev}.csv").exists()


def _skupina_je(nazev):
    from . import sprava as S
    return bool(nazev) and (S.TVARE / nazev).is_dir()


def _proved_strukturu(typ, d, jen_od_kolegu=None):
    """Provede úpravu klubu / skupiny / strany / čísel dresů. Je idempotentní – jde pouštět opakovaně.
    jen_od_kolegu(cesta) → smazání se při opakování týká jen věcí, které přišly od kolegů (ne znovu založených)."""
    from . import sprava as S
    from . import sporty as SPT
    a = d.get("akce")
    if typ == "klub":
        if a in ("prejmenovat", "sloucit"):
            z, na = d["z"], d.get("na") or d.get("do")
            if _klub_je(z) and z != na:
                if _klub_je(na):
                    S.sluc_kluby(z, na)
                else:
                    S.prejmenuj_klub(z, na)
        elif a == "smazat":
            if _klub_je(d["nazev"]) and (jen_od_kolegu is None or jen_od_kolegu(f"soupisky/{d['nazev']}.csv")):
                S.smaz_klub(d["nazev"], bool(d.get("i_hrace")))
        elif a == "zkratka":
            from .pm import nacti_zkratky, uloz_zkratky
            z = nacti_zkratky()
            from .pm import cista_zkratka
            nova = cista_zkratka(d.get("zkratka"))
            if z.get(d["klub"], "") != nova:
                if nova:
                    z[d["klub"]] = nova
                else:
                    z.pop(d["klub"], None)
                uloz_zkratky(z)
        elif a == "sport":
            if _klub_je(d["klub"]) and (SPT.sport_klubu(d["klub"])[0] or "") != (d.get("sport") or ""):
                S.nastav_sport_klubu(d["klub"], d.get("sport") or "")
    elif typ == "skupina":
        if a == "prejmenovat":
            if _skupina_je(d["z"]) and d["z"] != d["na"]:
                S.prejmenuj_skupinu(d["z"], d["na"])
        elif a == "smazat":
            n = d["nazev"]
            if _skupina_je(n):
                if jen_od_kolegu is not None:
                    vse = [str(f.relative_to(N.DATABAZE)) for f in (S.TVARE / n).rglob("*") if f.is_file()]
                    if not all(jen_od_kolegu(f) for f in vse):
                        return True                    # skupinu tu někdo založil znovu – nechat
                S.smaz_skupinu(n, d.get("do_skupiny") or None)
        elif a == "typ":
            if _skupina_je(d["skupina"]) and SPT.typ_skupiny(d["skupina"]) != (d.get("typ") or ""):
                S.nastav_typ_skupiny(d["skupina"], d.get("typ") or "")
    elif typ == "strana":
        if a == "prejmenovat":
            S.prejmenuj_stranu(d["z"], d["na"])
        elif a == "smazat" and jen_od_kolegu is None:
            S.smaz_stranu(d["nazev"])
    elif typ == "dres":
        klub = d["klub"]
        if not _klub_je(klub):
            # audit 2 A: klub mezitím přejmenovaný / sloučený → čísla platí v jeho dnešním klubu
            from . import prestupy as _PR
            klub = S._najdi_klub(_PR._cilovy_klub({"do": klub, "kdy": str(d.get("_kdy") or "")}) or "") or ""
            if not klub:
                return True
        radky = S._cti_soupisku(klub)
        zmena = False
        from .cizi_pismena import klic as klic_ciziho
        from .kody import mistni_kdy
        from . import prestupy as PR
        kdy_opravy = str(d.get("_kdy") or "")
        prestupy_ = PR.platne() if kdy_opravy else {}
        puvodni = list(radky)
        zmenene = []
        for jmeno, cislo in d["hraci"]:
            k = normalizuj(jmeno)
            i = next((i for i, (_c, j, _p) in enumerate(radky) if normalizuj(j) == k), None)
            if i is None:                                    # „Hämäläinen“ od správce = „Hamalainen“ u mě
                stejni = [i for i, (_c, j, _p) in enumerate(radky) if klic_ciziho(j) == klic_ciziho(jmeno)]
                if len(stejni) == 1:
                    i = stejni[0]
                    jmeno = radky[i][1]
                    k = normalizuj(jmeno)
            if i is None or str(radky[i][0]) == cislo or not cislo:
                continue
            # moje pozdější změna (import CR, úprava) nebo pozdější přestup hráče má přednost před starou opravou
            if kdy_opravy and (mistni_kdy(klub, jmeno) > kdy_opravy or str((prestupy_.get(k) or {}).get("kdy", "")) > kdy_opravy):
                continue
            radky[i] = (cislo, radky[i][1], radky[i][2]); zmenene.append(i)
        # 2.8.4: obsazenost se posuzuje až po celé opravě – prohození čísel (12 ↔ 15) projde; číslo, které by
        # nakonec měli dva hráči, se nezmění (dva hráči se stejným číslem = špatné jméno v PM)
        for _ in range(len(zmenene) + 1):
            pocet = Counter(str(c) for c, _j, _p in radky if str(c))
            vratit = [i for i in zmenene if pocet[str(radky[i][0])] > 1]
            if not vratit:
                break
            for i in vratit:
                radky[i] = puvodni[i]
                zmenene.remove(i)
        zmena = bool(zmenene)
        if zmena:
            S._zapis_soupisku(klub, radky)
    return True


def znovu_strukturu(nove_kluby=()):
    """Po sloučení s daty kolegů (mohou mít starý název klubu / skupiny, smazaný klub, staré číslo dresu)
    se úpravy klubů, skupin, stran a čísel provedou znovu. Smazání se týká jen toho, co přišlo od kolegů."""
    s = _stav()
    vse = list(s.get("opravy", {}).values())
    zrusene = {o["data"]["id"] for o in vse if o.get("typ") == "zrusit" and isinstance(o.get("data"), dict)}
    cizi = set(s.get("cizi", []))
    # audit 2 A: moje novější nastavení (zkratka, sport, typ), které čeká jako návrh u správce, stará oprava
    # nepřepíše – jinak by se mi zkratka při každém stažení dat kolegů vracela. Zamítnutý návrh zmizí → platí oprava.
    _nast = lambda o: (o.get("typ"), o["data"].get("akce"), normalizuj(o["data"].get("klub") or o["data"].get("skupina") or ""))
    moje = {}
    for n in s.get("moje_navrhy", {}).values():
        if isinstance(n, dict) and isinstance(n.get("data"), dict) and n["data"].get("akce") in ("zkratka", "sport", "typ"):
            moje[_nast(n)] = max(moje.get(_nast(n), ""), str(n.get("kdy", "")))
    for o in sorted((o for o in vse if o.get("typ") in ("klub", "skupina", "strana", "dres")
                     and o.get("id") not in zrusene and isinstance(o.get("data"), dict)), key=_poradi):
        if o["data"].get("akce") in ("zkratka", "sport", "typ") and moje.get(_nast(o), "") > str(o.get("kdy", "")):
            continue
        try:
            _proved_strukturu(o["typ"], dict(o["data"], _kdy=o.get("kdy", "")) if o["typ"] == "dres" else o["data"],
                              jen_od_kolegu=lambda f: f in cizi or (
                f.startswith("soupisky/") and f[len("soupisky/"):-len(".csv")] in nove_kluby))
        except Exception:
            continue


def snimek_dresu(jmena):
    """{jméno: {klub: číslo}} podle soupisek – pro zjištění změněných čísel dresů."""
    from . import sprava as S
    chci = {normalizuj(str(j)): str(j) for j in jmena or []}
    out = {}
    for kl in S._kluby():
        for c, j, _p in S._cti_soupisku(kl):
            if normalizuj(j) in chci:
                out.setdefault(normalizuj(j), {})[kl] = str(c)
    return out


def zaznamenej_dresy(pred, po, prejmenovani=None):
    """Hráči, kteří zůstali ve stejném klubu, ale mají jiné číslo → oprava „dres“ (po klubech).
    Přestupy (jiný klub) řeší prestupy.py."""
    prejmenovani = {normalizuj(a): b for a, b in (prejmenovani or {}).items()}
    jmena = {}
    for k, kl_pred in pred.items():
        nk = normalizuj(prejmenovani.get(k, k))
        for kl, c in (po.get(nk) or {}).items():
            if kl in kl_pred and kl_pred[kl] != c and c:
                jmena.setdefault(kl, []).append([nk, c, kl_pred[kl]])
    vysl = None
    for kl, hraci in jmena.items():
        # skutečné jméno ze soupisky (normalizovaný klíč se do opravy nedává)
        from . import sprava as S
        skut = {normalizuj(j): j for _c, j, _p in S._cti_soupisku(kl)}
        hraci = hraci[:MAX_HRACU_DRES]
        vysl = zaznamenej("dres", {"klub": kl, "hraci": [[skut.get(k, k), c] for k, c, _p in hraci],
                                   "pred": [[skut.get(k, k), p] for k, _c, p in hraci]}) or vysl
    return vysl


def znovu_upravy():
    """Úpravy údajů platí i po sloučení s daty kolegů (ta mohou přinést starou hodnotu) – provede je znovu."""
    s = _stav()
    vse = list(s.get("opravy", {}).values())
    zrusene = {o["data"]["id"] for o in vse if o.get("typ") == "zrusit" and isinstance(o.get("data"), dict)}
    # audit 7 P: moje novější úprava téže osoby a pole, která čeká jako návrh u správce, má přednost (jinak by ji
    # starší oprava při každé synchronizaci tiše vrátila; zamítnutý návrh z moje_navrhy zmizí → platí oprava)
    moje = {}
    for n in s.get("moje_navrhy", {}).values():
        if isinstance(n, dict) and n.get("typ") == "upravit" and isinstance(n.get("data"), dict) \
                and isinstance(n["data"].get("zmeny"), dict):
            for k_, v_ in _pole_upravy(n["data"]["zmeny"]):
                kl_ = (normalizuj(str(n["data"].get("jmeno") or "")), k_)
                moje[kl_] = max(moje.get(kl_, ""), str(n.get("kdy", "")))
    for o in sorted((o for o in vse if o.get("typ") == "upravit" and o.get("id") not in zrusene), key=_poradi):
        if moje and isinstance(o.get("data"), dict) and isinstance(o["data"].get("zmeny"), dict):
            kdo_ = normalizuj(str(o["data"].get("jmeno") or ""))
            zmeny = {}
            for (pole, jz), v in _pole_upravy(o["data"]["zmeny"]):
                if moje.get((kdo_, (pole, jz)), "") >= str(o.get("kdy", "")) and (kdo_, (pole, jz)) in moje:
                    continue
                if jz is None:
                    zmeny[pole] = v
                else:
                    zmeny.setdefault(pole, {})[jz] = v
            if not zmeny:
                continue
            o = dict(o, data=dict(o["data"], zmeny=zmeny))
        proved(o)


def _pole_upravy(z):
    """[((pole, jazyk|None), hodnota)] – úprava rozložená na jednotlivá pole (funkce a jména po jazycích)."""
    out = []
    for k, v in z.items():
        if isinstance(v, dict):
            out += [((k, j), t) for j, t in v.items()]
        else:
            out.append(((k, None), v))
    return out


# ------------------------------------------------------------------ filtr pro data od kolegů
def filtr():
    """(prevod(jmeno) -> nové jméno | None = smazaný, zahodit_tvar(jmeno, dhash, typ="foto") -> bool)
    z platných oprav (bez vrácených) a mých čekajících návrhů.
    - přejmenování se řetězí (A → B → C) a dvě přejmenování téže osoby na různá jména se sejdou
      u pozdějšího (všichni skončí u stejného jména),
    - smazaná tvář platí i pod pozdějším jménem osoby (přejmenování, sloučení)."""
    s = _stav()
    vse = list(s.get("opravy", {}).values()) + list(s.get("moje_navrhy", {}).values())
    zrusene = {o["data"].get("id") for o in vse if o.get("typ") == "zrusit" and isinstance(o.get("data"), dict)}
    vse = sorted((o for o in vse if isinstance(o, dict) and o.get("typ") != "zrusit" and o.get("id") not in zrusene
                  and isinstance(o.get("data"), dict)), key=_poradi)
    mapa, tvare, vycistene = {}, [], []

    def nastav(a, b, hloubka=0):
        ka = normalizuj(a)
        predtim = mapa.get(ka)
        if b is not None:
            mapa.pop(normalizuj(b), None)                  # cíl je teď platné jméno
        # dřívější jména téže osoby vedou na nové jméno – i při smazání (A → B, pak smazat B: A je taky smazaná;
        # jinak by balíček offline kolegy se starým jménem A osobu B vzkřísil)
        for k, v in list(mapa.items()):
            if v is not None and normalizuj(v) == ka:
                mapa[k] = b
        mapa[ka] = b
        # stejnou osobu dřív přejmenoval někdo jinak (souběžně) → platí pozdější jméno i pro to dřívější
        if (b is not None and predtim is not None and hloubka < 20
                and normalizuj(predtim) not in (normalizuj(b), ka)):
            nastav(predtim, b, hloubka + 1)

    for o in vse:
        d = o["data"]
        try:
            if o["typ"] == "prejmenovat":
                nastav(d["z"], d["na"])
            elif o["typ"] == "sloucit":
                nastav(d["z"], d["do"])
            elif o["typ"] == "smazat_osobu":
                nastav(d["jmeno"], None)
            elif o["typ"] == "smazat_tvar":
                tvare.append((normalizuj(d["jmeno"]), int(d["dhash"], 16)))
            elif o["typ"] == "vycistit_naucene":
                vycistene += [(normalizuj(d["jmeno"]), int(h, 16)) for h in d.get("dhashe", [])]
        except (KeyError, ValueError, TypeError, AttributeError):
            continue

    def prevod(jmeno):
        k = normalizuj(jmeno)
        return mapa[k] if k in mapa else jmeno

    def _ted(kj):
        v = mapa.get(kj, kj)
        return None if v is None else normalizuj(v)

    def zahodit_tvar(jmeno, h, typ="foto"):
        from .sdileni import _stejne
        k = normalizuj(jmeno)
        if typ in ("foto", "plus") and any((k == kj or k == _ted(kj)) and _stejne(h, hh) for kj, hh in tvare):
            return True
        return typ in ("plus", "minus") and any((k == kj or k == _ted(kj)) and _stejne(h, hh) for kj, hh in vycistene)

    return prevod, zahodit_tvar


def filtr_stran():
    """strana(text z dat kolegy) -> platný název podle oprav stran: přejmenovaná → nový název (řetězí se),
    smazaná → "" (audit 2 B: balíček offline kolegy jinak smazanou stranu doplnil zpět – sloučení jen doplňuje
    prázdná pole a opakované smazání se na data kolegů neprovádí)."""
    from .kody import klic_nazvu
    s = _stav()
    vse = list(s.get("opravy", {}).values())
    zrusene = {o["data"].get("id") for o in vse if o.get("typ") == "zrusit" and isinstance(o.get("data"), dict)}
    mapa = {}
    for o in sorted((o for o in vse if o.get("typ") == "strana" and o.get("id") not in zrusene
                     and isinstance(o.get("data"), dict)), key=_poradi):
        d = o["data"]
        if d.get("akce") == "prejmenovat":
            z, na = str(d.get("z") or ""), " ".join(str(d.get("na") or "").split())
        elif d.get("akce") == "smazat":
            z, na = str(d.get("nazev") or ""), ""
        else:
            continue
        kz = klic_nazvu(z)
        if na:
            mapa.pop(klic_nazvu(na), None)                 # název je zase platný
        for k, v in list(mapa.items()):
            if v and klic_nazvu(v) == kz:
                mapa[k] = na
        mapa[kz] = na

    def strana(text):
        t = str(text or "")
        k = klic_nazvu(t) if t else ""
        return mapa[k] if k in mapa else t
    return strana


def konvergence():
    """Po přijetí oprav a sloučení dat kolegů: osoby, které podle oprav mají jiné jméno (souběžné přejmenování,
    data kolegy pod starým jménem), se u mě přejmenují / sloučí. Smazané se tu nemažou (to dělá oprava sama).
    Sjednocují se JEN:
    - osoby, které samy vznikly přejmenováním / sloučením (souběžné přejmenování téže osoby dvěma správci),
    - osoby, jejichž všechny fotky přišly od kolegů (data pod starým jménem).
    Osobu, kterou fotograf po opravě založil sám (jiný člověk se stejným jménem), nechá být."""
    from .databaze import Databaze
    from pathlib import Path
    prevod, _z = filtr()
    s = _stav()
    vse = list(s.get("opravy", {}).values()) + list(s.get("moje_navrhy", {}).values())
    zrusene = {o["data"].get("id") for o in vse if o.get("typ") == "zrusit" and isinstance(o.get("data"), dict)}
    cile = {normalizuj(str(o["data"].get("na") or o["data"].get("do") or "")) for o in vse
            if isinstance(o, dict) and o.get("typ") in ("prejmenovat", "sloucit") and o.get("id") not in zrusene
            and isinstance(o.get("data"), dict)}
    cizi = set(s.get("cizi", []))

    def jen_prevzata(o):
        if not o.slozka:
            return False
        fotky = [str(Path(f).relative_to(N.DATABAZE)) for f in o.reference
                 if Path(f).parent == Path(o.slozka) and str(f).startswith(str(N.DATABAZE))]
        return bool(fotky) and all(f in cizi for f in fotky)
    zmeny = []
    for k, o in list(Databaze().osoby.items()):
        cil = prevod(o.jmeno)
        if cil is None or normalizuj(cil) == k:
            continue
        if k not in cile and not jen_prevzata(o):
            continue                                   # vlastní, ručně založená osoba – nechat
        if proved({"typ": "prejmenovat", "data": {"z": o.jmeno, "na": cil}}):
            zmeny.append((o.jmeno, cil))
    return zmeny


# ------------------------------------------------------------------ úpravy údajů (strana, skupina, funkce) z Databáze
def snimek_udaju(jmena):
    """Údaje osob před úpravou: {jméno: {"strana", "skupina", "popisy"}}."""
    from . import sprava as S
    from .databaze import cti_info
    out = {}
    for j in jmena or []:
        sl = S._slozka_osoby(str(j))
        if sl:
            i = cti_info(sl)
            out[str(j)] = {"strana": i.get("strana", ""), "skupina": sl.parent.name, "popisy": dict(i.get("popisy", {})),
                           "jmena": dict(i.get("jmena", {}))}
    return out


def zaznamenej_upravy(pred, prejmenovani=None):
    """Po úpravě v Databázi (uložení osoby, hromadná úprava, přesun funkcí) porovná údaje a změny rozešle
    jako opravu „upravit“ (správce) nebo návrh (kolega). prejmenovani: {staré jméno: nové}."""
    prejmenovani = prejmenovani or {}
    po = snimek_udaju([prejmenovani.get(j, j) for j in pred])
    vysl = None
    for j, a in pred.items():
        nj = prejmenovani.get(j, j)
        b = po.get(nj)
        if not b:
            continue
        zmeny, pred_ = {}, {}                      # pred = původní hodnoty pro „Vrátit u všech“ (2.9.2)
        for pole in ("strana", "skupina"):
            if (a.get(pole) or "") != (b.get(pole) or ""):
                zmeny[pole], pred_[pole] = b.get(pole) or "", a.get(pole) or ""
        pp = {jz: b["popisy"].get(jz, "") for jz in set(a["popisy"]) | set(b["popisy"])
              if a["popisy"].get(jz, "") != b["popisy"].get(jz, "")}
        if pp:
            zmeny["popisy"], pred_["popisy"] = pp, {jz: a["popisy"].get(jz, "") for jz in pp}
        if zmeny and _platna_uprava(zmeny):
            vysl = zaznamenej("upravit", {"jmeno": nj, "zmeny": zmeny, "pred": pred_}) or vysl
        # audit 7 P: jméno v jiném jazyce (hu „Babiš Andrej“) – zvlášť, aby starší verze kolegů, které pole
        # „jmena“ neznají, nezahodily s ním i stranu / skupinu / funkci
        aj, bj = a.get("jmena") or {}, b.get("jmena") or {}
        pj = {jz: bj.get(jz, "") for jz in set(aj) | set(bj) if aj.get(jz, "") != bj.get(jz, "")}
        if pj and _platna_uprava({"jmena": pj}):
            vysl = zaznamenej("upravit", {"jmeno": nj, "zmeny": {"jmena": pj},
                                          "pred": {"jmena": {jz: aj.get(jz, "") for jz in pj}}}) or vysl
    return vysl


def mozna_u_kolegu(soubor):
    """Audit 7 P: mohl soubor odejít kolegům? (sdílení zapnuté a od jeho vzniku proběhlo nahrání) – smazání,
    které program dělá sám (Kontrola), se pak rozešle jako oprava; čerstvé soubory nikdo jiný nemá."""
    try:
        from pathlib import Path
        return _sdileni_nastaveno() and float(_stav().get("posledni_nahrani") or 0) >= Path(soubor).stat().st_mtime
    except (OSError, TypeError, ValueError):
        return False


def _sdileni_nastaveno():
    try:
        from .synchronizace import nastaveno
        return nastaveno()
    except Exception:
        return False


def prehled():
    """Pro záložku Správa."""
    from . import vraceni as V
    s = _stav()
    klice = SP.duveryhodne_klice()
    opravy = sorted(s.get("opravy", {}).values(), key=_poradi, reverse=True)
    zrusene = {o["data"]["id"] for o in opravy if o.get("typ") == "zrusit"}
    return {
        "jsem_spravce": SP.jsem_spravce(), "jsem_hlavni": SP.jsem_hlavni(), "sdileni_nastaveno": _sdileni_nastaveno(),
        "muj_klic": SP.muj_verejny(), "spravci": SP.seznam().get("spravci", []),
        "zadosti": list(s.get("zadosti", {}).values()),
        "navrhy": sorted(s.get("navrhy", {}).values(), key=lambda o: str(o.get("kdy", ""))),
        "moje_navrhy": list(s.get("moje_navrhy", {}).values()),
        "historie": [{"id": o["id"], "typ": o["typ"], "data": o.get("data", {}), "popis": popis(o), "kdo": o.get("kdo", ""),
                      "navrhl": o.get("navrhl", ""), "kdy": o.get("kdy", ""), "vraceno": o["id"] in zrusene,
                      "podepsal": klice.get(o.get("klic")) or SP.jmeno_klice(o.get("klic")),
                      "vrati": V.popis(o),              # co se vrácením obnoví (do potvrzení)
                      **({} if o.get("typ") == "zrusit" or V.vratna(o) else {"nevratna": True, "proc": V.duvod(o)})}
                     for o in opravy[:MAX_HISTORIE]],
        "ceka_na_odeslani": len(s.get("k_odeslani", {})),
        "muj_otisk": SP.otisk_klice(SP.muj_verejny()) if SP.muj_verejny() else "",
        "spravci_neovereni": SP.nelze_overit(),
        "seznam_verze": int(SP.seznam().get("verze", 0) or 0),
        "min_verze": str(SP.seznam().get("min_verze", "") or ""),
        "verze_programu": _verze_programu(),
        "spravci_navrat": s.get("spravci_navrat") or {},
        "odmitnute_opravy": len(s.get("opravy_neplatne", [])),
        **_prestupy(),
        # hlášení kolegů (popis problému, jméno, diagnostika) jen správcům – ostatním se vůbec neposílají
        "hlaseni": _hlaseni() if SP.jsem_spravce() else [],
        "hlaseni_historie": _hlaseni_historie() if SP.jsem_spravce() else [],
    }


def _verze_programu():
    try:
        from .synchronizace import _verze
        return _verze()
    except Exception:
        return ""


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

# 2.8.4: všechny zápisy databáze pod jedním zámkem (N.ZAMEK_DB, RLock – vnořená volání nevadí)
def _pod_zamkem(f):
    from .nastaveni import pod_zamkem
    return pod_zamkem(f)


for _jm in ('proved', 'po_obnove_zalohy', 'znovu_strukturu', 'znovu_upravy', 'konvergence', 'znovu_zalozene', '_proved_strukturu'):
    globals()[_jm] = _pod_zamkem(globals()[_jm])
