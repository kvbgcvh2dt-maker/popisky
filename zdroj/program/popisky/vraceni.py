"""„Vrátit u všech“ (2.9.2): oprava si nese původní hodnotu a vrácení ji opravdu obnoví – u mě i u kolegů.

- Původní hodnota je v podepsané opravě v poli data["pred"]. Starší verze programu pole neznají a přejdou ho.
- Vrácení = „zrusit“ (jako dřív) + obyčejná oprava s původní hodnotou. Tu umí provést i starší verze programu,
  takže se hodnota vrátí i kolegům, kteří ještě neaktualizovali.
- Vrací se jen to, co od opravy nikdo nezměnil. Novější úpravu vrácení nikdy nepřepíše.
- Oprava bez uložené původní hodnoty (starší verze programu), sloučení a smazání klubu, skupiny nebo strany
  vrátit nejdou a program to ani nenabízí.
"""
from . import nastaveni as N
from . import spravci as SP
from .i18n import _
from .nastaveni import normalizuj

HODNOTOVE = ("upravit", "dres", "smazat_tvar", "klub", "skupina", "strana")
_NASTAVENI = {"klub": ("zkratka", "sport"), "skupina": ("typ",)}


def _stejny(a, b):
    return normalizuj(" ".join(str(a or "").split())) == normalizuj(" ".join(str(b or "").split()))


def pred(o):
    """Platná původní hodnota opravy, jinak None. Vadné pole „pred“ opravu nezneplatní – jen nejde vrátit."""
    from . import opravy as O
    typ, d = o.get("typ"), o.get("data")
    p = d.get("pred") if isinstance(d, dict) else None
    if typ == "dres":
        nove = {normalizuj(j): c for j, c in d.get("hraci") or []} if isinstance(p, list) else {}
        if not isinstance(p, list) or not O._platny_dres({"klub": d.get("klub"), "hraci": p}):
            return None
        p = [[j, c] for j, c in p if c and nove.get(normalizuj(j)) not in (None, c)]
        return p or None
    if not isinstance(p, dict) or not p:
        return None
    if typ == "upravit":
        z = d.get("zmeny") or {}
        if not O._platna_uprava(p):
            return None
        nove = dict(O._pole_upravy(z))
        zbyva = {k: v for k, v in O._pole_upravy(p) if k in nove and nove[k] != v}
        return _sloz(zbyva) or None
    if typ == "smazat_tvar":
        return p if p.get("typ") in ("foto", "plus") and isinstance(p.get("soubor"), str) and len(p["soubor"]) <= 200 else None
    a = d.get("akce")
    if typ in ("klub", "skupina", "strana") and a == "prejmenovat":
        return p if p.get("slouceno") is False else None        # sloučené názvy už od sebe nikdo neoddělí
    if a in _NASTAVENI.get(typ, ()):
        v = p.get(a)
        return p if isinstance(v, str) and len(v) <= 60 and v != (d.get(a) or "") else None
    return None


def _sloz(pole):
    """{(pole, jazyk|None): hodnota} → {"strana": …, "popisy": {jazyk: …}} (opak opravy._pole_upravy)."""
    out = {}
    for (k, j), v in pole.items():
        if j is None:
            out[k] = v
        else:
            out.setdefault(k, {})[j] = v
    return out


def vratna(o):
    if o.get("typ") in ("prejmenovat", "smazat_osobu"):
        return True
    return o.get("typ") in HODNOTOVE and pred(o) is not None


def duvod(o):
    """Proč oprava vrátit nejde: „stara“ = vznikla ve verzi, která původní hodnotu neukládala, jinak „nejde“."""
    d = o.get("data") if isinstance(o.get("data"), dict) else {}
    if o.get("typ") in ("upravit", "dres", "smazat_tvar") and "pred" not in d:
        return "stara"
    if o.get("typ") in ("klub", "skupina", "strana") and d.get("akce") in ("prejmenovat", "zkratka", "sport", "typ") and "pred" not in d:
        return "stara"
    return "nejde"


def popis(o):
    """Co se vrácením obnoví (do potvrzovacího okna)."""
    from . import opravy as O
    p, d = (pred(o), o.get("data") or {}) if o.get("typ") in HODNOTOVE else (None, {})
    if p is None:
        return ""
    if o["typ"] == "upravit":
        return O._popis_zmen(p)
    if o["typ"] == "dres":
        return ", ".join(f"{j} {c}" for j, c in p[:12]) + (" …" if len(p) > 12 else "")
    if o["typ"] == "smazat_tvar":
        return _("tvář se vrátí z koše k osobě {a}", a=d.get("jmeno"))
    if d.get("akce") == "prejmenovat":
        return f"{d.get('na')} → {d.get('z')}"
    return O._popis_struktury(_(o["typ"]), dict(d, **p))


# ------------------------------------------------------------------ původní hodnota před změnou
def pred_prejmenovanim(co, stary, novy):
    """Přejmenování na název, který už existuje, je ve skutečnosti sloučení – to vrátit nejde."""
    from . import sprava as S
    from .kody import klic_nazvu
    nazvy = {"klub": S._kluby, "strana": lambda: list(S._vsechny_strany()),
             "skupina": lambda: [p.name for p in S.TVARE.iterdir() if p.is_dir()] if S.TVARE.exists() else []}[co]()
    k = klic_nazvu(S._cisty(novy))
    stejny = klic_nazvu(str(stary)) == k if co == "strana" else False      # strany se poznají bez ohledu na diakritiku
    return {"slouceno": not stejny and any(x != stary and klic_nazvu(x) == k for x in nazvy)}


def pred_nastavenim(typ, akce, nazev):
    """Dnešní zkratka / sport klubu nebo typ skupiny."""
    from . import sporty as SPT
    if akce == "zkratka":
        from .pm import nacti_zkratky
        return {"zkratka": str(nacti_zkratky().get(nazev) or "")}
    if akce == "sport":
        return {"sport": SPT.sport_klubu(nazev)[0] or ""}
    return {"typ": SPT.typ_skupiny(nazev)}


def dopln_pred(typ, data):
    """Správce schvaluje návrh: původní hodnota se bere z JEHO databáze (to je stav, který mají všichni);
    co tam nenajde nebo už je změněné, vezme z návrhu. Návrh ze starší verze nebo z mobilu ji nemá vůbec."""
    if typ not in HODNOTOVE:
        return data
    try:
        p = _z_databaze(typ, data)
    except Exception:  # noqa: BLE001 – bez původní hodnoty se návrh schválí taky, jen nepůjde vrátit
        p = None
    if p is None:
        return data
    return dict(data, pred=p)


def _z_databaze(typ, d):
    from . import opravy as O
    from . import sprava as S
    stary = pred({"typ": typ, "data": d})
    if typ == "upravit":
        a = O.snimek_udaju([d["jmeno"]]).get(d["jmeno"])
        pole = dict(O._pole_upravy(stary or {}))
        for (k, j), v in O._pole_upravy(d["zmeny"]) if a else []:
            ted = a[k].get(j, "") if j else a[k]
            if not _stejny(ted, v):
                pole[(k, j)] = ted
        return _sloz(pole) or None
    if typ == "dres":
        kl = _dnesni_klub(d["klub"], "")
        ted = {normalizuj(j): str(c) for c, j, _p in S._cti_soupisku(kl)} if kl else {}
        out = {normalizuj(j): [j, c] for j, c in stary or []}
        for j, c in d["hraci"]:
            if ted.get(normalizuj(j)) not in (None, c):
                out[normalizuj(j)] = [j, ted[normalizuj(j)]]
        return list(out.values()) or None
    if typ == "smazat_tvar":
        from .databaze import FOTO_PRIPONY, slozka_vyrezu
        from .sdileni import _dhash_souboru, _stejne
        h, sl = int(d["dhash"], 16), S._slozka_osoby(d["jmeno"])
        for druh, slozka in (("foto", sl), ("plus", slozka_vyrezu(normalizuj(d["jmeno"])) / "plus")):
            for f in sorted(slozka.iterdir()) if slozka and slozka.is_dir() else []:
                if f.suffix.lower() in FOTO_PRIPONY and _stejne(_dhash_souboru(f), h):
                    return {"typ": druh, "soubor": f.name}
        return stary
    if d.get("akce") == "prejmenovat":
        je = {"klub": O._klub_je, "skupina": O._skupina_je, "strana": lambda n: S._najdi_stranu(n)}[typ](d["z"])
        return pred_prejmenovanim(typ, d["z"], d["na"]) if je else stary
    if d.get("akce") in _NASTAVENI.get(typ, ()):
        a = d["akce"]
        p = pred_nastavenim(typ, a, d["klub"] if typ == "klub" else d["skupina"])
        return stary if p[a] == (d.get(a) or "") else p
    return None


# ------------------------------------------------------------------ vrácení
def _dnesni_klub(klub, kdy):
    """Klub mezitím mohl být přejmenovaný nebo sloučený."""
    from . import prestupy as PR
    from . import sprava as S
    if S._najdi_klub(klub):
        return S._najdi_klub(klub)
    return S._najdi_klub(PR._cilovy_klub({"do": klub, "kdy": str(kdy or "")}) or "") or ""


def _dnesni_osoba(jmeno):
    from . import opravy as O
    return O.filtr()[0](jmeno) or ""


def _nic(proc):
    return SP.ChybaSpravcu(proc)


def _zmeneno():
    return _nic(_("Tenhle údaj mezitím změnila novější úprava, ta zůstane. Vrátit není co."))


def proved(o):
    """Vrátí původní hodnotu v mé databázi. → (typ, data, hláška) opravy, která totéž provede u kolegů
    (typ None = stačí zrušení opravy). Když se nic nevrátilo, vyhodí ChybaSpravcu a nic se nezapíše."""
    from . import sprava as S
    p = pred(o)
    if p is None:
        raise _nic(proc_nejde(o))
    try:
        return {"upravit": _udaje, "dres": _dresy, "smazat_tvar": _tvar}.get(o["typ"], _struktura)(o, p)
    except (S.Chyba, OSError, ValueError) as e:
        raise _nic(str(e)) from e


def proc_nejde(o):
    if duvod(o) == "stara":
        return _("Tahle oprava vznikla ve starší verzi, která si původní hodnotu neukládala. Vrátit ji nejde, oprav údaj ručně.")
    return _("Sloučení a smazání klubu, skupiny nebo strany vrátit nejde.")


def _udaje(o, p):
    from . import opravy as O
    from . import sprava as S
    jmeno = _dnesni_osoba(o["data"]["jmeno"])
    ted = O.snimek_udaju([jmeno]).get(jmeno) if jmeno else None
    if not ted:
        raise _nic(_("Osobu {o} jsem v databázi nenašel.", o=o["data"]["jmeno"]))
    nove = dict(O._pole_upravy(o["data"]["zmeny"]))
    zpet, puv, zustalo = {}, {}, {}
    for (k, j), v in O._pole_upravy(p):
        t = ted[k].get(j, "") if j else ted[k]
        if k == "strana" and v:
            v = O.filtr_stran()(v)                      # strana mezitím přejmenovaná / smazaná u všech
        if k == "skupina" and not S._najdi_skupinu(v):
            zustalo[(k, j)] = t                         # smazanou skupinu vrácení nezakládá znovu
        elif not _stejny(t, nove[(k, j)]) or t == v:
            zustalo[(k, j)] = t                         # novější úprava má přednost
        else:
            zpet[(k, j)], puv[(k, j)] = v, t
    if not zpet:
        raise _zmeneno()
    zmeny = _sloz(zpet)
    S.uloz_osobu(jmeno, zmeny, cast=list(zmeny))
    return "upravit", {"jmeno": jmeno, "zmeny": zmeny, "pred": _sloz(puv)}, _hlaska(O._popis_zmen(_sloz(zustalo)))


def _hlaska(zustalo):
    return _("Vráceno u všech. Beze změny zůstalo: {x}.", x=zustalo) if zustalo else ""


def _dresy(o, p):
    from . import opravy as O
    from . import sprava as S
    import time
    klub = _dnesni_klub(o["data"]["klub"], o.get("kdy"))
    if not klub:
        raise _nic(_("Klub neexistuje."))
    nove = {normalizuj(j): c for j, c in o["data"]["hraci"]}
    ted = {normalizuj(j): (j, str(c)) for c, j, _p in S._cti_soupisku(klub)}
    chci, zustalo = [], []
    for j, c in p:
        dnes = ted.get(normalizuj(_dnesni_osoba(j) or j))
        if dnes and dnes[1] == nove[normalizuj(j)]:
            chci.append([dnes[0], c])
        else:
            zustalo.append(j)
    if not chci:
        raise _zmeneno()
    O._proved_strukturu("dres", {"klub": klub, "hraci": chci, "_kdy": time.strftime("%Y-%m-%dT%H:%M:%S")})
    po = {normalizuj(j): str(c) for c, j, _p in S._cti_soupisku(klub)}
    hotovo = [[j, c] for j, c in chci if po.get(normalizuj(j)) == c]
    zustalo += [j for j, c in chci if po.get(normalizuj(j)) != c]
    if not hotovo:
        raise _nic(_("Původní číslo už má v klubu jiný hráč. Uprav čísla ručně."))
    data = {"klub": klub, "hraci": hotovo, "pred": [[j, ted[normalizuj(j)][1]] for j, _c in hotovo]}
    return "dres", data, _hlaska(", ".join(zustalo))


def _tvar(o, p):
    from . import sprava as S
    d = o["data"]
    jmeno = _dnesni_osoba(d["jmeno"])
    if not jmeno or not S._slozka_osoby(jmeno):
        raise _nic(_("Osobu {o} jsem v databázi nenašel.", o=d["jmeno"]))
    if not S.obnov_tvar_z_kose(d["jmeno"], jmeno, int(d["dhash"], 16), p["typ"], p["soubor"]):
        raise _nic(_("Fotka už v koši není, vrátit ji nejde. Přidej ji k osobě znovu."))
    return None, None, ""


def _struktura(o, p):
    from . import opravy as O
    from . import sprava as S
    typ, d, a = o["typ"], o["data"], o["data"]["akce"]
    if a == "prejmenovat":
        najdi = {"klub": S._najdi_klub, "skupina": S._najdi_skupinu, "strana": S._najdi_stranu}[typ]
        if not najdi(d["na"]):
            raise _nic(_("Název „{a}“ už v databázi není. Vrátit není co.", a=d["na"]))
        if pred_prejmenovanim(typ, najdi(d["na"]), d["z"])["slouceno"]:
            raise _nic(_("Název „{a}“ mezitím používá někdo jiný. Vrácením by se obojí sloučilo.", a=d["z"]))
        data = {"akce": a, "z": najdi(d["na"]), "na": d["z"], "pred": {"slouceno": False}}
    else:
        klic = "klub" if typ == "klub" else "skupina"
        nazev = _dnesni_klub(d[klic], o.get("kdy")) if typ == "klub" else S._najdi_skupinu(d[klic])
        if not nazev:
            raise _nic(_("Klub neexistuje.") if typ == "klub" else _("Skupina neexistuje."))
        ted = pred_nastavenim(typ, a, nazev)
        if ted[a] != (d.get(a) or "") or ted[a] == p[a]:
            raise _zmeneno()
        if a == "sport" and p[a] and not S._najdi_skupinu(p[a]):
            raise _nic(_("Skupina neexistuje."))
        data = {"akce": a, klic: nazev, a: p[a], "pred": ted}
    O._proved_strukturu(typ, data)
    return typ, data, ""


def po_zruseni(puv):
    """Kolegovi přišlo vrácení smazané tváře: jeho vlastní „Zapomenout“ ji už nesmí odmítat."""
    from . import sprava as S
    if isinstance(puv, dict) and puv.get("typ") == "smazat_tvar" and isinstance(puv.get("data"), dict):
        try:
            S.zrus_zapomenuti(puv["data"]["jmeno"], int(puv["data"]["dhash"], 16))
            S.zrus_zapomenuti(_dnesni_osoba(puv["data"]["jmeno"]), int(puv["data"]["dhash"], 16))
        except (OSError, ValueError, KeyError, TypeError):
            pass
