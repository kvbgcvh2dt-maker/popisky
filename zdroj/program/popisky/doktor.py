"""Nástroje správce sdílené databáze.

- Doktor: kontrola konzistence sdíleného repozitáře (seznam správců, opravy, souběžná přejmenování, stav kolegů,
  duplicity napříč balíčky, smazané tváře, návrhy, příkazy). U nálezu nabídne nápravu – vždy jako běžnou
  podepsanou opravu / příkaz, takže se rozešle stejnou cestou jako ostatní opravy.
- Stav kolegů: každá aplikace při synchronizaci zapíše stav/<jméno>.json (verze programu, verze seznamu správců,
  přijaté a odmítnuté opravy, poslední synchronizace a chyba, model, počty). Správce vidí tabulku s upozorněními.
- Příkazy na dálku: prikazy/<id>.json podepsané správcem (cíl: kolega nebo všichni, platnost do). Aplikace
  příkaz provede jednou a výsledek zapíše do svého stavu.
"""
import json
import re
import secrets
import time
from pathlib import Path

from .i18n import _
from .nastaveni import normalizuj, uplynulo

STAV_SLOZKA = "stav/"
PRIKAZY = "prikazy/"
PRIKAZY_TYPY = ("resync", "znovu_opravy", "prepocitat_naucene", "konvergence")
STAV_INTERVAL = 6 * 3600                 # stav se nahrává při změně, jinak nejvýš jednou za 6 hodin
ZASTARALY_DNI = 14
_KDY = "%Y-%m-%dT%H:%M:%S"


def _ted():
    return time.strftime(_KDY)


def _verze_tuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v or ""))[:4])


def _Y():
    from . import synchronizace as Y
    return Y


# ------------------------------------------------------------------ stav kolegy (zapisuje každý klient)
def muj_stav(souhrn=None):
    from . import spravci as SP
    Y = _Y()
    st = Y.nacti_stav()
    sez = SP.seznam()
    try:
        from .modely import aktivni_id
        model = aktivni_id("tvare")
    except Exception:
        model = ""
    try:
        from .databaze import Databaze
        osob = len(Databaze().osoby)
    except Exception:
        osob = 0
    opravy = st.get("opravy", {})
    return {
        "jmeno": Y.nastaveni()["jmeno"], "verze_programu": Y._verze(), "model": model, "osob": osob,
        "seznam_verze": int(sez.get("verze", 0) or 0), "seznam_podpis": str(sez.get("podpis", ""))[:16],
        "jsem_spravce": SP.jsem_spravce(), "prijate_opravy": len(opravy),
        "nejnovejsi_oprava": max((str(o.get("kdy", "")) for o in opravy.values() if isinstance(o, dict)), default=""),
        "odmitnute_opravy": len(st.get("opravy_neplatne", [])),
        "ceka_na_odeslani": len(st.get("k_odeslani", {})), "moje_navrhy": len(st.get("moje_navrhy", {})),
        "posledni_chyba": st.get("posledni_chyba") or {},
        "prikazy": dict(list((st.get("prikazy_hotove") or {}).items())[-20:]),
        "nahrano": bool((souhrn or {}).get("nahrano")),
    }


def zapis_stav(repo, vetev, jmeno, souhrn=None):
    """Nahraje stav/<jméno>.json – jen při změně (bez času) nebo jednou za STAV_INTERVAL."""
    Y = _Y()
    d = muj_stav(souhrn)
    d.pop("nahrano", None)
    otisk = json.dumps(d, sort_keys=True, ensure_ascii=False)
    st = Y.nacti_stav()
    if st.get("stav_otisk") == otisk and uplynulo(st.get("stav_nahran", 0)) < STAV_INTERVAL:
        return False
    d["kdy"] = _ted()
    Y.zapis_do_repa(repo, vetev, {f"{STAV_SLOZKA}{Y.cisty_clen(jmeno)}.json": json.dumps(d, ensure_ascii=False, indent=1).encode("utf-8")},
                    f"Popisky: stav – {jmeno}")
    with Y.STAV_ZAMEK:
        s = Y.nacti_stav()
        s["stav_otisk"], s["stav_nahran"] = otisk, time.time()
        Y._uloz_stav(s)
    return True


def _upozorneni_kolegy(d, ja_verze, seznam_verze, min_verze):
    out = []
    if min_verze and _verze_tuple(d.get("verze_programu")) < _verze_tuple(min_verze):
        out.append(_("starší verze programu než požadovaná {v}", v=min_verze))
    elif ja_verze and _verze_tuple(d.get("verze_programu")) < _verze_tuple(ja_verze):
        out.append(_("starší verze programu"))
    if int(d.get("seznam_verze", 0) or 0) < seznam_verze:
        out.append(_("nemá aktuální seznam správců"))
    if int(d.get("odmitnute_opravy", 0) or 0) > 0:
        out.append(_("odmítnuté opravy: {n}", n=d.get("odmitnute_opravy")))
    try:
        stari = (time.time() - time.mktime(time.strptime(str(d.get("kdy", ""))[:19], _KDY))) / 86400
    except (ValueError, OverflowError):
        stari = None
    if stari is not None and stari > ZASTARALY_DNI:
        out.append(_("nesynchronizoval {n} dní", n=int(stari)))
    ch = d.get("posledni_chyba") or {}
    if isinstance(ch, dict) and ch.get("text"):
        out.append(_("chyba: {t}", t=str(ch["text"])[:120]))
    return out


# ------------------------------------------------------------------ čtení repozitáře
def _repo_data():
    """Strom repozitáře + funkce pro čtení malých JSON souborů."""
    Y = _Y()
    nas = Y.nastaveni()
    if not nas["repo"] or not Y.ma_klic():
        raise ValueError(_("Sdílení není nastavené – otevři Databáze → Sdílení."))
    p = Y.over_pristup(nas["repo"])
    _c, strom = Y._hlava(p["repo"], p["vetev"])
    soubory = Y._strom(p["repo"], strom)

    def cti(cesta, limit=Y.MAX_INFO):
        e = soubory.get(cesta)
        if not e or int(e.get("size") or 0) > limit:
            return None
        try:
            raw = Y._maly_blob(p["repo"], e["sha"], limit)
            if len(raw) > limit:
                return None
            d = json.loads(raw)
            return d if isinstance(d, dict) else None
        except Exception:
            return None
    return soubory, cti


def stav_kolegu(data=None):
    """Tabulka pro správce: stav každého kolegy (ze stav/<jméno>.json) s upozorněními."""
    from . import spravci as SP
    Y = _Y()
    soubory, cti = data or _repo_data()
    sez = SP.seznam()
    sv = int(sez.get("verze", 0) or 0)
    minv = str(sez.get("min_verze", "") or "")
    ja = Y._verze()
    clenove = {c.split("/")[1] for c in soubory if c.startswith(Y.SLOZKA + "/") and c.count("/") == 2}
    out = {}
    for c in soubory:
        if c.startswith(STAV_SLOZKA) and c.endswith(".json") and c.count("/") == 1:
            d = cti(c, 64 * 1024)
            if not d:
                continue
            jm = Y.cisty_clen(c[len(STAV_SLOZKA):-5])
            zaz = {k: d.get(k) for k in ("verze_programu", "model", "osob", "seznam_verze", "prijate_opravy",
                                         "odmitnute_opravy", "ceka_na_odeslani", "kdy", "jsem_spravce",
                                         "nejnovejsi_oprava", "posledni_chyba", "prikazy")}
            zaz["jmeno"] = jm
            zaz["upozorneni"] = _upozorneni_kolegy(d, ja, sv, minv)
            out[jm] = zaz
    for jm in clenove - set(out):
        out[jm] = {"jmeno": jm, "upozorneni": [_("stav neznámý – starší verze programu")], "kdy": ""}
    return sorted(out.values(), key=lambda z: (not z["upozorneni"], z["jmeno"].casefold()))


# ------------------------------------------------------------------ příkazy na dálku
def vytvor_prikaz(typ, cil="*", dni=7):
    from . import opravy as O
    from . import spravci as SP
    Y = _Y()
    if not SP.jsem_spravce():
        raise SP.ChybaSpravcu(_("Tohle smí jen správce."))
    if typ not in PRIKAZY_TYPY:
        raise SP.ChybaSpravcu(_("Neplatný požadavek."))
    cil = "*" if cil in ("*", "", None) else Y.cisty_clen(str(cil))
    try:
        dni = max(1, min(60, int(dni)))
    except (TypeError, ValueError):
        dni = 7
    d = SP.podepis({"id": secrets.token_hex(8), "typ": typ, "cil": cil, "kdo": O._ja(), "kdy": _ted(),
                    "do": time.strftime(_KDY, time.localtime(time.time() + dni * 86400))})
    O.do_fronty(f"{PRIKAZY}{d['id']}.json", d)
    return d


def _platny_prikaz(d, ja):
    from . import spravci as SP
    return (isinstance(d, dict) and isinstance(d.get("id"), str) and re.fullmatch(r"[0-9a-f]{8,32}", d["id"])
            and d.get("typ") in PRIKAZY_TYPY and isinstance(d.get("do"), str) and d["do"] >= _ted()
            and (d.get("cil") == "*" or (ja and d.get("cil") == ja))
            and SP.podpis_plati(d) and SP.klic_plati(d.get("klic"), d.get("kdy", "")))


def _zrusene(s):
    """Zrušené opravy – jako opravy.filtr(): i moje čekající návrhy „zrušit“ (např. znovu založená osoba)."""
    vse = [o for o in list(s.get("opravy", {}).values()) + list(s.get("moje_navrhy", {}).values()) if isinstance(o, dict)]
    return {o["data"].get("id") for o in vse if o.get("typ") == "zrusit" and isinstance(o.get("data"), dict)}


def proved_prikaz(typ):
    from . import opravy as O
    Y = _Y()
    if typ == "resync":
        with Y.STAV_ZAMEK:
            s = Y.nacti_stav()
            s["stazeno"] = {}                        # data kolegů se stáhnou znovu (hned v této synchronizaci)
            Y._uloz_stav(s)
        return _("data kolegů se stáhnou znovu")
    if typ == "znovu_opravy":
        with Y.STAV_ZAMEK:
            s = Y.nacti_stav()
            s["opravy_neplatne"] = []
            Y._uloz_stav(s)
            vse = list(s.get("opravy", {}).values())
        zrusene = _zrusene(s)
        n = 0
        for o in sorted((o for o in vse if isinstance(o, dict) and o.get("typ") not in ("zrusit",)
                         and o.get("id") not in zrusene and O.platna_oprava(o)), key=O._poradi):
            O.proved(o)
            n += 1
        O.znovu_upravy()
        O.konvergence()
        return _("znovu provedeno oprav: {n}", n=n)
    if typ == "prepocitat_naucene":
        from . import sprava as S
        from .zpracovani import VYREZY_DIR
        from .tvare import TvarovyModel
        d = VYREZY_DIR()
        m = TvarovyModel()
        n = 0
        for sl in sorted(d.iterdir()) if d.exists() else []:
            if sl.is_dir():
                S._prepocitej_naucene(sl.name, m)
                n += 1
        return _("přepočítáno osob: {n}", n=n)
    if typ == "konvergence":
        return _("sjednoceno osob: {n}", n=len(O.konvergence()))
    return ""


def proved_prikazy(soubory, maly_json, hlaseni=lambda *_a: None):
    Y = _Y()
    ja = Y.nastaveni()["jmeno"]
    with Y.STAV_ZAMEK:
        hotove = dict(Y.nacti_stav().get("prikazy_hotove") or {})
    for c, e in sorted(soubory.items()):
        if not (c.startswith(PRIKAZY) and c.endswith(".json")):
            continue
        pid = c[len(PRIKAZY):-5]
        if pid in hotove:
            continue
        try:
            d = maly_json(e)
        except Exception:
            continue
        if not _platny_prikaz(d, ja) or d["id"] != pid:
            continue
        try:
            v = proved_prikaz(d["typ"])
        except Exception as ex:                      # noqa: BLE001 – výsledek se zapíše správci
            v = _("chyba: {t}", t=str(ex)[:200])
        hlaseni(_("Příkaz správce ({k}): {t} – {v}", k=d.get("kdo", "?"), t=d["typ"], v=v))
        with Y.STAV_ZAMEK:
            s = Y.nacti_stav()
            h = s.setdefault("prikazy_hotove", {})
            h[pid] = {"typ": d["typ"], "kdy": _ted(), "vysledek": v}
            if len(h) > 200:
                for k in sorted(h, key=lambda x: h[x].get("kdy", ""))[:len(h) - 200]:
                    h.pop(k)
            Y._uloz_stav(s)
            hotove = dict(h)


# ------------------------------------------------------------------ vyčištění naučených tváří osoby u všech
def vycistit_naucene(jmeno):
    """Správce smaže všechny naučené tváře osoby (výřezy i otisky) u sebe i u všech kolegů."""
    from . import opravy as O
    from . import spravci as SP
    from .databaze import vyrezy_osoby
    from .sdileni import _dhash_souboru
    if not SP.jsem_spravce():
        raise SP.ChybaSpravcu(_("Tohle smí jen správce."))
    jmeno = " ".join(str(jmeno or "").split())[:200]
    if not jmeno:
        raise SP.ChybaSpravcu(_("Zadej jméno."))
    k = normalizuj(jmeno)
    from .databaze import Databaze, slozka_vyrezu
    if k not in Databaze().osoby and not slozka_vyrezu(k).exists():      # překlep by se rozeslal všem jako oprava
        raise SP.ChybaSpravcu(_("Osobu {o} jsem v databázi nenašel.", o=jmeno))
    dh = []
    for typ in ("plus", "minus"):
        for f in vyrezy_osoby(k, typ):
            h = _dhash_souboru(f)
            if h is not None:
                dh.append(format(h, "x"))
    dh = list(dict.fromkeys(dh))[:O.MAX_DHASHU]
    O.proved({"typ": "vycistit_naucene", "data": {"jmeno": jmeno, "dhashe": dh}})
    r = O.zaznamenej("vycistit_naucene", {"jmeno": jmeno, "dhashe": dh})
    return {"smazano": len(dh), "sdileni": r}


# ------------------------------------------------------------------ Doktor
def _nalez(uroven, text, napravit=None, data=None, popis_napravy=""):
    return {"uroven": uroven, "text": text, "napravit": napravit, "data": data or {}, "tlacitko": popis_napravy}


def kontrola():
    """Kontrola sdíleného repozitáře. Vrací {"nalezy": [...], "kolegove": [...], "cas": …}."""
    from . import opravy as O
    from . import spravci as SP
    Y = _Y()
    soubory, cti = _repo_data()
    nalezy = []
    st = Y.nacti_stav()
    ja_spravce = SP.jsem_spravce()

    # --- seznam správců
    mistni = SP.seznam()
    vzd = cti(SP.SOUBOR_REPO, 64 * 1024)
    if not vzd:
        if mistni.get("spravci"):
            nalezy.append(_nalez("chyba", _("Seznam správců ve sdílené databázi chybí."), "spravci_obnovit", {},
                                 _("Nahrát znovu")))
        else:
            nalezy.append(_nalez("info", _("Sdílená databáze zatím nemá správce.")))
    else:
        if not SP.podpis_plati(vzd):
            nalezy.append(_nalez("chyba", _("Seznam správců ve sdílené databázi není platně podepsaný."),
                                 "spravci_obnovit", {}, _("Obnovit platný seznam")))
        elif int(vzd.get("verze", 0) or 0) < int(mistni.get("verze", 0) or 0):
            nalezy.append(_nalez("chyba", _("Seznam správců ve sdílené databázi se vrátil na starší verzi ({a} < {b}).",
                                            a=vzd.get("verze"), b=mistni.get("verze")),
                                 "spravci_obnovit", {}, _("Obnovit platný seznam")))
        nelze = SP.nelze_overit(vzd if SP.podpis_plati(vzd) else mistni)
        if nelze:
            nalezy.append(_nalez("varovani", _("Nový kolega neověří tyto správce (seznam ze starší verze): {j}. "
                                              "Hlavní správce: Přepodepsat seznam hlavním klíčem.", j=", ".join(nelze))))
    navrat = st.get("spravci_navrat")
    if navrat:
        nalezy.append(_nalez("varovani", _("Seznam správců byl {k} ve sdílené databázi starší (verze {a}) – obnoveno na verzi {b}.",
                                          k=navrat.get("kdy", ""), a=navrat.get("v_repu"), b=navrat.get("mistni"))))
    minv = str(mistni.get("min_verze", "") or "")
    if minv and _verze_tuple(Y._verze()) < _verze_tuple(minv):
        nalezy.append(_nalez("varovani", _("Tvoje verze programu je starší než požadovaná {v} – aktualizuj.", v=minv)))

    # --- opravy v repozitáři
    znam = st.get("opravy", {})
    v_repu = {}
    for c, e in soubory.items():
        if not (c.startswith("opravy/") and c.endswith(".json")):
            continue
        d = cti(c, 64 * 1024)
        oid = c.rsplit("-", 1)[-1][:-5]
        if d is None or not O.platna_oprava(d) or d.get("id") != oid:
            moje = znam.get(oid)
            if moje and O.platna_oprava(moje):
                nalezy.append(_nalez("chyba", _("Oprava „{p}“ je ve sdílené databázi přepsaná neplatným obsahem.",
                                                p=O.popis(moje)), "obnovit_opravu", {"id": oid}, _("Obnovit")))
            else:
                kdo = SP.jmeno_klice(d.get("klic")) if isinstance(d, dict) else "?"
                nalezy.append(_nalez("varovani", _("Neplatná oprava (neznámý podpis nebo poškozený soubor): {c} ({k})",
                                                   c=c, k=kdo), "smazat_soubor", {"cesta": c}, _("Smazat soubor")))
            continue
        v_repu[oid] = d
    for oid, o in znam.items():
        if isinstance(o, dict) and oid not in v_repu and O.platna_oprava(o) and O.cesta_opravy(o) not in soubory:
            nalezy.append(_nalez("varovani", _("Oprava „{p}“ ve sdílené databázi chybí.", p=O.popis(o)),
                                 "obnovit_opravu", {"id": oid}, _("Nahrát znovu")))

    # --- souběžná přejmenování téže osoby na různá jména
    vse = list({**znam, **v_repu}.values())
    zrusene = {o["data"].get("id") for o in vse if o.get("typ") == "zrusit" and isinstance(o.get("data"), dict)}
    prej = {}
    for o in sorted((o for o in vse if o.get("typ") in ("prejmenovat", "sloucit") and o.get("id") not in zrusene),
                    key=O._poradi):
        z = o["data"].get("z", "")
        cil = o["data"].get("na") or o["data"].get("do") or ""
        prej.setdefault(normalizuj(z), []).append((cil, o))
    prevod, _zt = O.filtr()
    for kz, lst in prej.items():
        cile = {normalizuj(c) for c, _o in lst}
        if len(cile) > 1:
            vitez = prevod(lst[-1][0]) or lst[-1][0]
            for c, o in lst[:-1]:
                if normalizuj(c) != normalizuj(vitez):
                    nalezy.append(_nalez("varovani", _("Souběžné přejmenování: {z} → {a} ({k1}) i → {b} ({k2}). Platí {b}.",
                                                       z=o["data"].get("z"), a=c, k1=o.get("kdo", "?"), b=vitez,
                                                       k2=lst[-1][1].get("kdo", "?")),
                                         "sjednotit", {"z": c, "na": vitez}, _("Sjednotit u všech")))

    # --- kolegové (stav/*.json)
    kolegove = stav_kolegu((soubory, cti))
    for k in kolegove:
        if k["upozorneni"]:
            nalezy.append(_nalez("info" if k["upozorneni"] == [_("stav neznámý – starší verze programu")] else "varovani",
                                 f"{k['jmeno']}: " + "; ".join(k["upozorneni"]),
                                 "prikaz" if k.get("kdy") else None, {"typ": "znovu_opravy", "cil": k["jmeno"]},
                                 _("Poslat příkaz: znovu provést opravy") if k.get("kdy") else ""))

    # --- osoby v balíčcích kolegů: staré (přejmenované / smazané) a duplicity jmen
    import unicodedata
    from .cizi_pismena import klic as klic_ciziho
    from .kody import bez_diakritiky
    bez = lambda t: bez_diakritiky(normalizuj(t))
    jmena = {}
    for c in soubory:
        cc = c.split("/")
        if len(cc) == 3 and cc[0] == Y.SLOZKA and cc[2] == "info.json":
            info = cti(c) or {}
            for x in (info.get("osoby") or [])[:5000]:
                if not isinstance(x, dict) or not isinstance(x.get("j"), str):
                    continue
                jm = " ".join(x["j"].split())[:120]
                p = prevod(jm)
                if p is None or normalizuj(p) != normalizuj(jm):
                    nalezy.append(_nalez("info", _("{c} má v balíčku ještě „{j}“ (oprava se u něj provede při synchronizaci).",
                                                   c=cc[1], j=jm), "prikaz", {"typ": "znovu_opravy", "cil": cc[1]},
                                         _("Poslat příkaz: znovu provést opravy")))
                    continue
                jmena.setdefault(bez(jm), {}).setdefault(jm, set()).add(cc[1])
    # při stejném počtu kolegů má přednost jméno s diakritikou (bez ní je to skoro vždy neúplný zápis)
    hacku = lambda t: sum(1 for c in unicodedata.normalize("NFD", t) if unicodedata.combining(c))
    for varianty in jmena.values():
        if len(varianty) > 1:
            poradi = sorted(varianty.items(), key=lambda kv: (-len(kv[1]), -hacku(kv[0]), kv[0]))
            cil = poradi[0][0]
            for jm, kdo in poradi[1:]:
                if klic_ciziho(jm) == klic_ciziho(cil):       # „Hämäläinen“ × „Hamalainen“ si každý počítač spáruje sám
                    continue
                nalezy.append(_nalez("varovani", _("Stejná osoba pod více jmény: „{a}“ ({ka}) a „{b}“ ({kb}).",
                                                   a=jm, ka=", ".join(sorted(kdo)), b=cil,
                                                   kb=", ".join(sorted(varianty[cil]))),
                                     "sloucit", {"z": jm, "do": cil}, _("Sloučit u všech do „{b}“", b=cil)))

    # --- smazané tváře, které u mě pořád jsou
    from .sdileni import _dhash_souboru
    from .databaze import Databaze, FOTO_PRIPONY
    _prevod, zahodit = O.filtr()
    zbyle = 0
    # jen osoby, kterých se smazání tváří týká (dhash všech fotek databáze by u velké databáze trval dlouho)
    dotcene = set()
    for o in st.get("opravy", {}).values():
        if isinstance(o, dict) and o.get("typ") == "smazat_tvar" and isinstance(o.get("data"), dict):
            j = _prevod(str(o["data"].get("jmeno", "")))
            if j:
                dotcene.add(normalizuj(j))
    for k, o in Databaze().osoby.items():
        if o.slozka and k in dotcene:
            for f in o.reference:
                try:
                    if str(f).lower().endswith(tuple(FOTO_PRIPONY)) and zahodit(o.jmeno, _dhash_souboru(Path(f))):
                        zbyle += 1
                except OSError:
                    pass
    if zbyle:
        nalezy.append(_nalez("varovani", _("U mě je ještě {n} tváří, které správce smazal.", n=zbyle),
                             "uklidit_tvare", {}, _("Uklidit")))

    # --- návrhy a příkazy
    for nid, n in (st.get("moje_navrhy") or {}).items():
        if f"navrhy/{nid}.json" not in soubory:
            nalezy.append(_nalez("info", _("Můj návrh „{p}“ ve sdílené databázi chybí – pošle se znovu.", p=O.popis(n))))
    for c in soubory:
        if c.startswith(PRIKAZY) and c.endswith(".json"):
            d = cti(c, 64 * 1024)
            if not d or str(d.get("do", "")) < _ted():
                nalezy.append(_nalez("info", _("Příkaz s prošlou platností: {c}", c=c), "smazat_soubor", {"cesta": c},
                                     _("Smazat soubor")))
    if not ja_spravce:
        for n in nalezy:
            n["napravit"] = None
    poradi = {"chyba": 0, "varovani": 1, "info": 2}
    nalezy.sort(key=lambda n: poradi.get(n["uroven"], 3))
    for i, n in enumerate(nalezy):
        n["id"] = i
    return {"nalezy": nalezy[:500], "kolegove": kolegove, "cas": time.time()}


SMAZATELNE = ("opravy/", "prikazy/", "navrhy/", "zadosti/", "vyrizene/", "stav/")


def napravit(akce, data):
    """Náprava nálezu Doktora – vždy podepsaná správcem a rozeslaná běžnou cestou."""
    from . import opravy as O
    from . import spravci as SP
    if not SP.jsem_spravce():
        raise SP.ChybaSpravcu(_("Tohle smí jen správce."))
    data = data if isinstance(data, dict) else {}
    if akce == "spravci_obnovit":
        m = SP.seznam()
        if not m.get("podpis") or not SP.podpis_plati(m):
            raise SP.ChybaSpravcu(_("Nemám platný seznam správců."))
        O.do_fronty(SP.SOUBOR_REPO, m)
        return _("Seznam správců se nahraje znovu.")
    if akce == "obnovit_opravu":
        o = _Y().nacti_stav().get("opravy", {}).get(str(data.get("id", "")))
        if not o or not O.platna_oprava(o):
            raise SP.ChybaSpravcu(_("Oprava nenalezena."))
        O.do_fronty(O.cesta_opravy(o), o)
        return _("Oprava se nahraje znovu.")
    if akce == "smazat_soubor":
        c = str(data.get("cesta", ""))
        if not (c.startswith(SMAZATELNE) and c.endswith(".json") and ".." not in c and "\\" not in c):
            raise SP.ChybaSpravcu(_("Neplatný požadavek."))
        O.do_fronty(c, None)
        return _("Soubor se smaže.")
    if akce == "sjednotit":
        z, na = str(data.get("z", "")), str(data.get("na", ""))
        if not z or not na:
            raise SP.ChybaSpravcu(_("Neplatný požadavek."))
        O.proved({"typ": "prejmenovat", "data": {"z": z, "na": na}})
        O.zaznamenej("prejmenovat", {"z": z, "na": na})
        return _("Přejmenování se rozešle všem.")
    if akce == "sloucit":
        z, do = str(data.get("z", "")), str(data.get("do", ""))
        if not z or not do or normalizuj(z) == normalizuj(do):
            raise SP.ChybaSpravcu(_("Neplatný požadavek."))
        O.proved({"typ": "sloucit", "data": {"z": z, "do": do}})
        O.zaznamenej("sloucit", {"z": z, "do": do})
        return _("Sloučení se rozešle všem.")
    if akce == "prikaz":
        vytvor_prikaz(str(data.get("typ", "")), str(data.get("cil", "*")), data.get("dni", 7))
        return _("Příkaz se odešle.")
    if akce == "uklidit_tvare":
        st = _Y().nacti_stav()
        vse = list(st.get("opravy", {}).values())
        zrusene = _zrusene(st)
        n = 0
        for o in sorted(vse, key=O._poradi):
            if isinstance(o, dict) and o.get("typ") == "smazat_tvar" and o.get("id") not in zrusene:
                O.proved(o)
                n += 1
        return _("Znovu provedeno oprav: {n}", n=n)
    raise SP.ChybaSpravcu(_("Neplatný požadavek."))
