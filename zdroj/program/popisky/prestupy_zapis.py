"""Přestupy poznané ze Soupisky ze zápisu: hráč je v zápisu za jiný klub, než ve kterém je v databázi.

- navrh()   – ještě před uložením vrátí hráče, kteří jsou v databázi v jiném klubu (jen čte)
- proved()  – zaškrtnuté přestupy: hráč zůstane jen v novém klubu, kolegům jde běžný záznam přestupu
- vrat()    – „Vrátit“ hned po uložení (původní klub, číslo i kód pro Photo Mechanic)
Uložení soupisky i s přestupy je zapis.uloz_soupisku(). Nic tu nezávisí na okně aplikace.

Sám nic nepřesouvá. Nezaškrtnutý hráč zůstane v databázi, jak byl (původní klub i číslo), jen v souboru pro Photo
Mechanic k zápasu je. Co bývá omyl (jmenovec, jiný sport, béčko a mládež, starý zápis, prohozené týmy), není předem
zaškrtnuté a má důvod. Reprezentace není přestup, ta se nenabízí vůbec.
Mezi různými sporty se přestup nenabízí: fotbalista Jan Novák zůstane, jak je, a hokejista téhož jména vznikne
v databázi samostatně jako „Jan Novák (HC Olomouc)“ (závorka do popisku ani do Photo Mechanicu nejde).
"""
import json
import re
import secrets
import time

from . import nastaveni as N
from .i18n import _
from .nastaveni import normalizuj, pod_zamkem

STARY_ZAPIS_DNI = 60
_VRATIT = {}                         # značka -> přesný stav před potvrzením (jen do ukončení programu)

_KATEGORIE = re.compile(r"(?:[uw]?\d{2}|[abcuw]|ii|zeny|women|junior\w*|dorost\w*|mladez\w*|zaci|starsi|mladsi|"
                        r"akademie|academy|tym|team|do|let)")
_ZKRATKY = {"fc", "fk", "sk", "hc", "tj", "mfk", "afc", "hk", "bk", "sc", "ac", "sfc", "bc", "as"}
_REPRE = re.compile(r"\brepre|\bnarodni\s+t[iy]m|\bnarodny\s+tim|\bnational\s+team|valogatott")
_STATY = set("""cr|cesko|ceska republika|czech republic|czechia|csehorszag|slovensko|slovenska republika|slovakia|szlovakia|
polsko|poland|nemecko|germany|rakousko|rakusko|austria|madarsko|hungary|magyarorszag|slovinsko|slovenia|chorvatsko|croatia|
srbsko|serbia|bosna a hercegovina|cerna hora|cierna hora|severni makedonie|albanie|kosovo|rumunsko|bulharsko|recko|turecko|
italie|taliansko|italy|francie|francuzsko|france|spanelsko|spain|portugalsko|portugal|anglie|anglicko|england|skotsko|scotland|
wales|irsko|ireland|severni irsko|velka britanie|great britain|nizozemsko|holandsko|netherlands|belgie|belgium|lucembursko|
svycarsko|svajciarsko|switzerland|dansko|denmark|svedsko|sweden|norsko|norway|finsko|finland|island|iceland|estonsko|
lotyssko|latvia|litva|ukrajina|ukraine|belorusko|bielorusko|rusko|russia|moldavsko|gruzie|armenie|azerbajdzan|kazachstan|
izrael|kypr|malta|gibraltar|andorra|san marino|lichtenstejnsko|faerske ostrovy|usa|spojene staty|spojene staty americke|
kanada|canada|mexiko|brazilie|argentina|japonsko|japan|korea|jizni korea|cina|australie""".replace("\n", "").split("|"))


def _slova(klub):
    from .kody import bez_diakritiky
    return re.findall(r"[a-z0-9]+", bez_diakritiky(str(klub or "")).casefold())


def _zaklad(klub):
    """Název klubu bez béčka, mládeže a zkratek: „FC Domácí B“ i „Domácí U19“ -> „domaci“."""
    return " ".join(w for w in _slova(klub) if w not in _ZKRATKY and not _KATEGORIE.fullmatch(w))


def je_reprezentace(klub):
    slova = _slova(klub)
    return bool(_REPRE.search(" ".join(slova))) or \
        " ".join(w for w in slova if not _KATEGORIE.fullmatch(w)) in _STATY


def _datum(text):
    """„12.10.2026“ -> „2026-10-12“; nečitelné datum nebo datum v budoucnosti -> „“."""
    m = re.fullmatch(r"\s*(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})\s*", str(text or ""))
    if not m:
        return ""
    try:
        d = time.strftime("%Y-%m-%d", time.strptime(f"{m[3]}-{m[2]}-{m[1]}", "%Y-%m-%d"))
    except ValueError:
        return ""
    return d if d <= time.strftime("%Y-%m-%d", time.localtime(time.time() + 86400)) else ""


def _clenstvi():
    """{normalizované jméno: {klub: (číslo, jméno)}} ze soupisek i kódů PM (trenéři, hráči bez čísla)."""
    from . import sprava as S
    from .kody import nacti
    out = {}
    for kl in S._kluby():
        for c, j, _p in S._cti_soupisku(kl):
            out.setdefault(normalizuj(j), {})[kl] = (str(c), j)
    for kl, zaz in nacti().items():
        for o in (zaz.get("osoby") or []) if isinstance(zaz, dict) else []:
            if isinstance(o, dict) and o.get("jmeno"):
                out.setdefault(normalizuj(o["jmeno"]), {}).setdefault(kl, ("", o["jmeno"]))
    return out


# ------------------------------------------------------------------ „minule jsi ho nechal v původním klubu“
def _soubor_nechat():
    return N.SOUPISKY / ".nechat_v_klubech.json"


def _nacti_nechat():
    d = N.cti_json(_soubor_nechat())
    return {k: v for k, v in d.items() if isinstance(v, list)} if isinstance(d, dict) else {}


@pod_zamkem
def zapamatuj(navrhy, zaskrtnute):
    """Koho fotograf odškrtl, toho příště program předem nezaškrtne; zaškrtnutím se to zase zruší."""
    d, pred = _nacti_nechat(), json.dumps(_nacti_nechat(), sort_keys=True)
    for x in navrhy:
        jm, _sep, do = x["id"].partition("|")
        kluby = d.setdefault(jm, [])
        if x["id"] in zaskrtnute:
            d[jm] = [k for k in kluby if k != do]
        elif not x["duvod"] and do not in kluby:
            kluby.append(do)
    d = {k: v for k, v in d.items() if v}
    if json.dumps(d, sort_keys=True) != pred:
        N.SOUPISKY.mkdir(parents=True, exist_ok=True)
        N.zapis_atomicky(_soubor_nechat(), json.dumps(d, ensure_ascii=False))


# ------------------------------------------------------------------ rozpoznání
def _lide_tymu(tym):
    """[(pořadí v tabulce, jméno, číslo)] zaškrtnutých lidí – číslo podle kódu, stejně jako při nahrání do databáze."""
    from .kody import _KOD, rozeber_text
    out = []
    lide = tym.get("lide")
    for i, o in enumerate(lide if isinstance(lide, list) else []):
        if not isinstance(o, dict) or not o.get("zahrnout", True):
            continue
        kod = re.sub(r"\s+", "", str(o.get("kod") or ""))[:12]
        jmeno = " ".join(str(o.get("jmeno") or "").split())[:120]
        jmeno = rozeber_text(jmeno)[0] if jmeno else ""
        if kod and jmeno:
            m = _KOD.match(kod)
            out.append((i, jmeno, str(int(m.group(2))) if m else ""))
    return out


def navrh(tymy, datum="", sport=""):
    """Hráči a trenéři ze zápisu, kteří jsou v databázi v jiném klubu. Nic nezapisuje.

    tymy:  jako pro zapis.uloz – [{klub, lide: [{kod, jmeno, zahrnout}]}]
    datum: den zápasu „12.10.2026“ (info.datum z přečteného zápisu), prázdné = neznámé
    sport: sport vybraný na stránce – platí pro klub, který svůj ještě nemá
    Vrátí [{id, jmeno, z: [{klub, cislo}], do, cislo, zaskrtnuto, duvod, radek}]:
    - id vrať v seznamu „prestupy“ při uložení (zapis.uloz_soupisku), je stálé i po úpravě tabulky
    - duvod: "" | jmenovec | sport | rezerva | neznamy | stary | novejsi | hromadne | minule (texty v okně: zpr_d_<duvod>)
    - radek: [pořadí týmu, pořadí člověka v tabulce]
    Kdo je v databázi jen v klubu jiného sportu (hokejista a fotbalista stejného jména), se nenabízí – viz rozbor()."""
    return rozbor(tymy, datum, sport)[0]


def _ktery(kandidati, cleni, klub, cislo):
    """Jeden z jmenovců v klubu: jediný, jinak ten se stejným číslem dresu."""
    if len(kandidati) > 1:
        kandidati = [x for x in kandidati if cislo and cleni[x][klub][0] == cislo]
    return kandidati[0] if len(kandidati) == 1 else None


def rozbor(tymy, datum="", sport=""):
    """(přestupy jako navrh(), jména, jmenovci). Nic nezapisuje.
    jména:    {(pořadí týmu, pořadí člověka): jméno v databázi}, když se liší od zápisu – „Jan Novák (HC Olomouc)“
    jmenovci: jména lidí, kteří vzniknou nově vedle jmenovce z jiného sportu"""
    from . import prestupy as PR, sporty as SP
    from .kody import _existujici_klub, _klub_se_stejnymi_hraci, klic_nazvu
    from .pm import _bezpecny_nazev
    cleni, nechat, platne = _clenstvi(), _nacti_nechat(), PR.platne()
    podle_klice = {}                                         # „Jan Novák“ i „Jan Novák (HC Olomouc)“ pod jedním klíčem
    plne = {k: next(iter(m.values()))[1] for k, m in cleni.items()}
    for k, j in plne.items():
        podle_klice.setdefault(klic_nazvu(N.bez_rozliseni(j)), []).append(k)
    den = _datum(datum)
    stary = bool(den) and den < time.strftime("%Y-%m-%d", time.localtime(time.time() - STARY_ZAPIS_DNI * 86400))
    zapis, v_zapisu, pocty, jmena = [], {}, {}, {}
    for ti, tym in enumerate(tymy if isinstance(tymy, list) else []):
        nazev = " ".join(str(tym.get("klub") or "").split())[:120] if isinstance(tym, dict) else ""
        if not nazev:
            continue
        lide = _lide_tymu(tym)
        nazev = _bezpecny_nazev(nazev)                       # stejné určení klubu jako kody.import_kodu
        do = _existujici_klub(nazev) or _klub_se_stejnymi_hraci([{"jmeno": j, "cislo": c} for _i, j, c in lide]) or nazev
        for i, j, c in lide:
            k = normalizuj(j)
            if do not in cleni.get(k, {}):
                stejni = [x for x in podle_klice.get(klic_nazvu(j), []) if klic_nazvu(plne[x]) == klic_nazvu(j)]
                v_klubu = [x for x in stejni if do in cleni[x]][:1] or podle_klice.get(klic_nazvu(j), [])
                tady = _ktery([x for x in v_klubu if do in cleni[x]], cleni, do, c)
                if tady:
                    k = tady
                    if N.bez_rozliseni(plne[k]) != plne[k]:
                        jmena[ti, i] = plne[k]
                elif k not in cleni and len(stejni) == 1:    # „Matous Babka“ v zápisu = „Matouš Bábka“ v databázi
                    k = stejni[0]
            zapis.append((ti, i, k, c, do))
            v_zapisu.setdefault(k, set()).add(do)
            pocty[do] = pocty.get(do, 0) + 1
    sporty, db = {}, []

    def sp(klub):
        """(sport, jen odhad podle názvu): nastavený, u klubu ze zápisu vybraný na stránce, podle hráčů, podle názvu."""
        if klub not in sporty:
            s = SP.sport_klubu(klub)[0] or (str(sport or "") if klub in pocty else "")
            if not s:
                from .databaze import Databaze
                db[:] = db or [Databaze()]
                s = SP.sport_klubu(klub, db[0])[0]
            sporty[klub] = (s, False) if s else (SP.sport_z_nazvu(klub), True)
        return sporty[klub]

    def odkud(k, do):
        """Kluby, ze kterých mohl přestoupit: {klub: vztah sportů}; bez reprezentace a klubů jiného sportu."""
        out = {}
        for kl in sorted(cleni.get(k, {})):
            if kl != do and not je_reprezentace(kl):
                vztah = SP.porovnej_sporty(sp(kl), sp(do))
                if vztah != "jiny":
                    out[kl] = vztah
        return out

    out, samostatni, videno = [], [], set()
    for ti, i, k, c, do in zapis:
        if (k, do) in videno or je_reprezentace(do):
            continue
        videno.add((k, do))
        moje = cleni.get(k, {})
        ostatni = [kl for kl in sorted(moje) if kl != do and not je_reprezentace(kl)]
        if not ostatni:
            continue
        kluby = odkud(k, do)
        jmenovec = len(podle_klice.get(klic_nazvu(N.bez_rozliseni(plne[k])), [])) > 1 or 0 < len(kluby) < len(ostatni)
        if not kluby:                                        # je jen v klubu jiného sportu, tedy někdo jiný
            if do in moje:
                continue
            jini = [x for x in podle_klice.get(klic_nazvu(plne[k]), []) if x != k and odkud(x, do)]
            if len(jini) != 1:
                samostatni.append((ti, i, k, c, do, ostatni))
                continue
            k = jini[0]                                      # „Jan Novák (Litvínov)“ hraje stejný sport: nabídnout toho
            moje, kluby = cleni[k], odkud(k, do)
            jmena[ti, i] = plne[k]
        if len(v_zapisu.get(k, ())) > 1:                     # stejné jméno v obou týmech není přestup
            continue
        p = platne.get(k) or {}
        posledni = str(p.get("kdy", ""))[:10]
        vraci_se = do not in moje and klic_nazvu(p.get("z", "")) == klic_nazvu(do)
        if jmenovec:
            duvod = "jmenovec"
        elif "asi_jiny" in kluby.values():
            duvod = "sport"
        elif _zaklad(do) and any(_zaklad(kl) == _zaklad(do) for kl in kluby):
            duvod = "rezerva"
        elif "" in kluby.values():
            duvod = "neznamy"                                # sport klubu se nedá zjistit: může to být jmenovec
        elif stary:
            duvod = "stary"
        elif posledni and (den < posledni if den else vraci_se):
            duvod = "novejsi"                                # po zápase už přestoupil (nebo den zápasu neznáme)
        elif klic_nazvu(do) in nechat.get(klic_nazvu(k), []):
            duvod = "minule"
        else:
            duvod = ""
        out.append(_polozka(k, moje, kluby, do, c, duvod, ti, i))
    # většina týmu z jednoho jiného klubu = spíš prohozené týmy, špatně zvolený klub nebo sport než hromadný přestup
    for do, celkem in pocty.items():
        hromada = lambda sez: len(sez) >= 5 and len(sez) * 2 >= celkem
        for kl in {kl for s in samostatni if s[4] == do for kl in s[5]}:
            stejni = [s for s in samostatni if s[4] == do and kl in s[5]]
            if hromada(stejni):                              # ani dvacet nových jmenovců nevznikne potichu
                samostatni = [s for s in samostatni if s not in stejni]
                out += [_polozka(k, cleni[k], ostatni, do, c, "hromadne", ti, i) for ti, i, k, c, do, ostatni in stejni]
        for kl in {z["klub"] for x in out if x["do"] == do for z in x["z"]}:
            stejni = [x for x in out if x["do"] == do and any(z["klub"] == kl for z in x["z"])]
            if hromada(stejni):
                for x in stejni:
                    x["duvod"], x["zaskrtnuto"] = x["duvod"] or "hromadne", False
    nove = []
    for ti, i, k, _c, do, _ostatni in samostatni:
        jmena[ti, i] = f"{N.bez_rozliseni(plne[k])} ({' '.join(re.sub('[()]', ' ', do).split())})"
        nove.append(jmena[ti, i])
    return sorted(out, key=lambda x: (x["radek"][0], bool(x["duvod"]), x["radek"][1])), jmena, nove


def _polozka(k, moje, kluby, do, cislo, duvod, ti, i):
    from .kody import klic_nazvu
    z = [{"klub": kl, "cislo": moje[kl][0]} for kl in kluby]
    return {"id": f"{klic_nazvu(k)}|{klic_nazvu(do)}", "jmeno": moje[z[0]["klub"]][1], "z": z, "do": do, "cislo": cislo,
            "zaskrtnuto": not duvod, "duvod": duvod, "radek": [ti, i]}


# ------------------------------------------------------------------ potvrzení a vrácení
def _vyjmi(jmeno, klub, archiv=False):
    """Odebere hráče z klubu (soupiska i kódy PM); vrátí (řádek soupisky, záznam z kódů) pro „Vrátit“."""
    from . import sprava as S
    from .kody import nacti, uloz
    k = normalizuj(jmeno)
    hraci = S._cti_soupisku(klub)
    radek = next((h for h in hraci if normalizuj(h[1]) == k), None)
    if radek:
        S._zapis_soupisku(klub, [h for h in hraci if normalizuj(h[1]) != k])
    kd = nacti()
    zaz = kd.get(klub) if isinstance(kd.get(klub), dict) else {}
    osoba = next((o for o in zaz.get("osoby", []) if normalizuj(o.get("jmeno", "")) == k), None)
    if osoba:
        zaz["osoby"] = [o for o in zaz["osoby"] if normalizuj(o.get("jmeno", "")) != k]
        uloz(kd)
        if archiv:
            S._byvali_uloz(klub, (k,), osoba)
    return radek, osoba


def _vloz(jmeno, klub, cislo="", post="", osoba=None):
    """Přidá hráče do klubu; číslo, které tam má někdo jiný, nedostane. Ostatních klubů se nedotkne."""
    from . import sprava as S
    from .kody import nacti, uloz
    k = normalizuj(jmeno)
    cislo = str(int(cislo)) if str(cislo).isdecimal() else ""
    if cislo and any(str(c) == cislo and normalizuj(j) != k for c, j, _p in S._cti_soupisku(klub)):
        cislo = ""
    if cislo:
        S._pridej_na_soupisku(klub, cislo, jmeno, post)
    osoba = osoba or S._byvali_vezmi(klub, (k,))
    if osoba or not cislo:
        kd = nacti()
        zaz = kd.setdefault(klub, {"pripona": "", "osoby": []})
        novy = dict({"kod": "", "post": post, "pm": ""}, **(osoba or {}))
        if str(novy.get("cislo") or "") != cislo:
            novy["kod"] = ""
        novy.update(jmeno=jmeno, cislo=cislo)
        zaz["osoby"] = [o for o in zaz.get("osoby", []) if normalizuj(o.get("jmeno", "")) != k] + [novy]
        uloz(kd)


def _skupina(jmeno):
    from . import sprava as S
    slozka = S._slozka_osoby(jmeno)
    return slozka.parent.name if slozka else ""


@pod_zamkem
def proved(osoby):
    """Potvrzené přestupy z navrh(). Vrátí {hotovo: [jména], vratit: značka}."""
    from . import opravy as O, prestupy as PR, sprava as S, sporty as SP
    from .kody import oznac_mistni
    cleni, puvodni = _clenstvi(), []
    pred = O.snimek_udaju([str(x.get("jmeno") or "") for x in osoby or [] if isinstance(x, dict)])
    for x in [x for x in osoby or [] if isinstance(x, dict)][:200]:
        jmeno, do = str(x.get("jmeno") or ""), S._najdi_klub(str(x.get("do") or ""))
        moje = cleni.get(normalizuj(jmeno), {})
        chce = {str(z.get("klub")) for z in x.get("z") or [] if isinstance(z, dict)}
        z = [kl for kl in sorted(moje) if kl in chce and kl != do]
        if not do or not z:                                  # mezitím ho přesunul někdo jiný / synchronizace
            continue
        jmeno = moje[z[0]][1]
        byl = []
        for kl in z:
            radek, osoba = _vyjmi(jmeno, kl, archiv=True)
            byl.append({"klub": kl, "cislo": moje[kl][0], "post": radek[2] if radek else "", "osoba": osoba})
        if do not in moje:                                   # vrací se do klubu, odkud dřív přestoupil
            _vloz(jmeno, do, str(x.get("cislo") or ""), byl[0]["post"])
        # přestup do klubu jiného sportu: skupina jde s ním, pokud byla sportem starého klubu (jako dialog Přestup)
        skupina, novy_sport = _skupina(jmeno), SP.sport_klubu(do)[0] or ""
        stary_sport = SP.sport_klubu(z[0])[0] or ""
        zmena = bool(skupina and novy_sport and stary_sport and normalizuj(skupina) == normalizuj(stary_sport)
                     and normalizuj(novy_sport) != normalizuj(stary_sport))
        if zmena:
            S.uloz_osobu(jmeno, {"skupina": novy_sport}, cast=("skupina",))
        oznac_mistni(do, [jmeno])
        c = next((str(c) for c, j, _p in S._cti_soupisku(do) if normalizuj(j) == normalizuj(jmeno)), "")
        PR.zaznamenej(jmeno, z[0], do, c, novy_sport, z_cislo=byl[0]["cislo"])
        puvodni.append({"jmeno": jmeno, "do": do, "cislo": c, "z": byl, "skupina": skupina if zmena else ""})
    O.zaznamenej_upravy(pred)                                # skupina (jiný sport) i kolegům
    znacka = secrets.token_hex(8) if puvodni else ""
    if znacka:
        _VRATIT.clear()                                      # vrátit jde jen poslední potvrzení
        _VRATIT[znacka] = puvodni
    return {"hotovo": [p["jmeno"] for p in puvodni], "vratit": znacka}


def jde_vratit(znacka):
    return bool(znacka) and znacka in _VRATIT


@pod_zamkem
def vrat(znacka):
    """Vrátí poslední potvrzení: hráč je zase jen v původním klubu se svým číslem a kódem. Vrátí jména."""
    from . import opravy as O, prestupy as PR, sprava as S, sporty as SP
    from .kody import oznac_mistni
    puvodni = _VRATIT.pop(str(znacka or ""), None)
    if not puvodni:
        raise ValueError(_("Tyhle přestupy už vrátit nejde."))
    hotovo, pred = [], O.snimek_udaju([p["jmeno"] for p in puvodni])
    for p in puvodni:
        jmeno = p["jmeno"]
        if p["do"] not in _clenstvi().get(normalizuj(jmeno), {}):
            continue                                         # mezitím se změnil jinak – nesahat
        z = [b for b in p["z"] if S._najdi_klub(b["klub"]) == b["klub"]]
        if not z:
            continue
        _vyjmi(jmeno, p["do"])
        for b in z:
            _vloz(jmeno, b["klub"], b["cislo"], b["post"], b["osoba"])
            oznac_mistni(b["klub"], [jmeno])
        if p["skupina"]:
            S.uloz_osobu(jmeno, {"skupina": p["skupina"]}, cast=("skupina",))
        PR.zaznamenej(jmeno, p["do"], z[0]["klub"], z[0]["cislo"], SP.sport_klubu(z[0]["klub"])[0] or "", z_cislo=p["cislo"])
        hotovo.append(jmeno)
    O.zaznamenej_upravy(pred)                                # skupina (jiný sport) i kolegům
    return hotovo
