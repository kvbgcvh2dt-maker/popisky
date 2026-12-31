"""Kódy z Photo Mechanicu (Code Replacements) a jména v hotových popiscích.

Soubor kódů vypadá u fotografů různě – např.
    V27<TAB>Petr Svoboda z Domácích
    V28<TAB>brankář Jan Novák z Domácích
    VT<TAB>trenér Karel Dvořák z Domácích
    V<TAB>Tomáš Černý z Domácích          (hráč bez čísla)
Z textu se oddělí funkce na začátku („brankář“, „trenér“…) a přípona na konci („z Domácích“) –
do databáze jde čisté „Jméno Příjmení“, původní text zůstane jako {pm} pro popisek.

Uloženo v databaze/soupisky/.kody.json:
    {klub: {"pripona": "z Domácích", "osoby": [{"kod","cislo","jmeno","post","pm"}]}}
"""
import json
import re
import unicodedata
from collections import Counter, defaultdict

from . import nastaveni as N
from .cizi_pismena import BEZ_ROZKLADU, do_cestiny, klic as klic_ciziho
from .nastaveni import SOUPISKY, jmeno_prijmeni, normalizuj

SOUBOR = SOUPISKY / ".kody.json"

# funkce na začátku textu (nejdelší první); porovnává se bez diakritiky a velikosti písmen
_FUNKCE = sorted("""
asistent trenéra brankářů|trenér brankářů|asistent trenéra|hlavní trenér|kondiční trenér|video trenér|videotrenér|
trenér|asistent|brankář|gólman|golman|kapitán|vedoucí týmu|vedoucí mužstva|masér|fyzioterapeut|lékař|kustod|
generální manažer|sportovní manažer|sportovní ředitel|manažer|předseda|ředitel|rozhodčí|útočník|obránce|záložník|
head coach|assistant coach|goalkeeper coach|goalie coach|coach|goalkeeper|goalie|captain|edző|kapus|tréner|brankár
""".replace("\n", "").split("|"), key=len, reverse=True)
_FUNKCE = [f.strip() for f in _FUNKCE if f.strip()]
_PRIPONA = re.compile(r"^(?P<jm>.+?)\s+(?P<p>(?:z|ze|from|of|zo)\s+\S.*)$", re.I)
_KOD = re.compile(r"^([^\d\s]*)(\d{1,3})$")


def bez_diakritiky(t):
    return "".join(c for c in unicodedata.normalize("NFKD", str(t or "").translate(BEZ_ROZKLADU)) if not unicodedata.combining(c))


def klic_nazvu(t):
    """Porovnání názvů bez diakritiky, velikosti písmen a mezer („HC domaci hoste“ = „HC Domácí Hosté“)."""
    return re.sub(r"[^0-9a-z]", "", bez_diakritiky(t).casefold())


def rozeber_text(text):
    """„brankář Jan Novák z Domácích“ -> (jméno, funkce, přípona)."""
    t = " ".join(str(text or "").split())
    post = ""
    bd = bez_diakritiky(t).casefold()
    for f in _FUNKCE:
        fb = bez_diakritiky(f).casefold()
        if bd.startswith(fb + " ") and len(t.split()) > len(f.split()) + 1:
            post = t[:len(f)].strip()
            post = post[0].lower() + post[1:]
            t = t[len(f):].strip()
            break
    pripona = ""
    m = _PRIPONA.match(t)
    if m and len(m.group("jm").split()) >= 2:
        t, pripona = m.group("jm").strip(), m.group("p").strip()
    return jmeno_prijmeni(t), post, pripona


def nacti():
    from .nastaveni import cti_json
    return cti_json(SOUBOR)            # audit 8 S: poškozený soubor zůstane vedle (.poskozeny), další zápis ho nepřepíše


def _uloz_surove(d):
    SOUPISKY.mkdir(parents=True, exist_ok=True)
    from .nastaveni import zapis_atomicky
    zapis_atomicky(SOUBOR, json.dumps(d, ensure_ascii=False, indent=1))


def uloz(d):
    SOUPISKY.mkdir(parents=True, exist_ok=True)
    from .nastaveni import zapis_atomicky
    zapis_atomicky(SOUBOR, json.dumps(d, ensure_ascii=False, indent=1))


def kody_klubu(klub):
    return nacti().get(klub, {})


def _existujici_klub(nazev):
    k = klic_nazvu(nazev)
    if SOUPISKY.exists():
        for p in sorted(SOUPISKY.glob("*.csv")):
            if klic_nazvu(p.stem) == k:
                return p.stem
    return None


def _klub_se_stejnymi_hraci(osoby, min_shoda=0.5):
    """Existující klub, na jehož soupisce je většina importovaných hráčů (jiný název souboru, stejný tým)."""
    from .databaze import nacti_soupisku
    nove = {normalizuj(o["jmeno"]) for o in osoby if o.get("cislo")}
    if len(nove) < 2 or not SOUPISKY.exists():
        return None
    nej, nej_s = None, 0
    for p in sorted(SOUPISKY.glob("*.csv")):
        stare = {normalizuj(rozeber_text(j)[0]) for _c, j, _p in nacti_soupisku(p)}
        spol = len(nove & stare)
        if spol > nej_s and spol >= min_shoda * min(len(nove), len(stare) or 1):
            nej, nej_s = p.stem, spol
    return nej


# ------------------------------------------------------------------ import
def _je_v_klubu(jmeno, klub, vsechny):
    from .databaze import nacti_soupisku
    kk, k = klic_nazvu(klub), normalizuj(jmeno)
    for p in (SOUPISKY.glob("*.csv") if SOUPISKY.exists() else []):
        if klic_nazvu(p.stem) == kk and any(normalizuj(j) == k for _c, j, _p in nacti_soupisku(p)):
            return True
    return any(klic_nazvu(kl) == kk and any(isinstance(o, dict) and normalizuj(o.get("jmeno", "")) == k
                                             for o in zaz.get("osoby", []))
               for kl, zaz in vsechny.items() if isinstance(zaz, dict))


def import_kodu(text, nazev_souboru="kódy", jmena=None):
    """Code Replacements -> soupisky + kódy. Klub se spojí s existujícím klubem stejného názvu (i bez diakritiky).
    jmena: {(klic_nazvu klubu, klic_nazvu jména): jméno v databázi} – kdo je kdo mezi jmenovci (prestupy_zapis.rozbor).
    Vrátí [{klub, hracu, predpona, bez_cisla, spojeno}]."""
    from .databaze import nacti_soupisku
    from .pm import nacti_zkratky, uloz_zkratky, _bezpecny_nazev
    from .sprava import _zapis_soupisku
    radky = []
    if isinstance(text, (bytes, bytearray)):
        from .databaze import dekoduj_text
        text = dekoduj_text(text)
    for radek in str(text or "").lstrip("\ufeff").splitlines():   # audit 8 Z: BOM z Windows se nesmí stát součástí kódu
        radek = radek.replace("\ufeff", "")
        if not radek.strip() or radek.lstrip().startswith("//"):
            continue
        sl = [s.strip() for s in radek.split("\t")]
        if len(sl) < 2:
            # audit 8 Z: soupiska uložená z Excelu (kód;text;klub nebo kód,text) – dřív se celý soubor tiše zahodil
            m = re.match(r"^\s*\"?([^\s;,\"]+)\"?\s*([;,])\s*(.+)$", radek)
            if m:
                import csv as _csv
                pole = next(_csv.reader([m.group(3)], delimiter=m.group(2)), [])
                pole = [p.strip() for p in pole]
                if m.group(2) == "," and len(pole) > 1:
                    pole = [", ".join(p for p in pole if p)]          # čárka může být i v textu – klub jen se středníkem
                sl = [m.group(1)] + pole[:2]
            else:
                sl = radek.strip().split(None, 1)            # i oddělení mezerami
            if len(sl) < 2:
                continue
        if not sl[0] or not sl[1]:
            continue
        if bez_diakritiky(sl[0]).casefold().strip("\"'#") in ("kod", "code", "cislo"):
            continue                                         # hlavička tabulky („Kód;Jméno;Klub“)
        radky.append((sl[0], sl[1], sl[2] if len(sl) > 2 else ""))
    # předpony z kódů s číslem
    predpony = Counter(m.group(1) for kod, _t, _k in radky if (m := _KOD.match(kod)))
    def predpona_kodu(kod):
        m = _KOD.match(kod)
        if m:
            return m.group(1), str(int(m.group(2)))
        nej = max((p for p in predpony if p and kod.upper().startswith(p.upper())), key=len, default=None)
        return nej, ""                       # kód bez čísla patří jen k předponě, která má i kódy s čísly
    skupiny = defaultdict(list)
    for kod, text_pm, klub in radky:
        pred, cislo = predpona_kodu(kod)
        if pred is None:
            continue                         # „POZN  poznámka“ apod. – není to člověk z týmu
        jmeno, post, pripona = rozeber_text(text_pm)
        if not jmeno:
            continue
        # skupina = předpona + klub ze 3. sloupce: dva kluby se stejným písmenem (Domácí D, Dobrovice D) se nesmíchají
        skupiny[(pred, klub)].append({"kod": kod if (cislo or kod != pred) else "", "cislo": cislo, "jmeno": jmeno,
                                      "post": post, "pm": text_pm, "pripona": pripona})
    zaklad = re.sub(r"\.(txt|tsv|csv)$", "", nazev_souboru or "kódy", flags=re.I)
    zkratky, vsechny = nacti_zkratky(), nacti()
    zkratky_puvodni = dict(zkratky)
    # 2.8.4: jména z PM se párují s databází i bez diakritiky – opravený „Matouš Bábka“ se znovu nezaloží jako „Matous Babka“
    from .databaze import Databaze
    podle_klice = {}
    for _o in Databaze().osoby.values():
        podle_klice.setdefault(klic_nazvu(_o.jmeno), set()).add(_o.jmeno)
    vytvoreno, hotove_kluby = [], set()
    for (pred, klub3), osoby in skupiny.items():
        podle_cisla = {}                     # stejné číslo dvakrát -> platí poslední řádek
        for o in osoby:
            podle_cisla[o["cislo"] or f"-{len(podle_cisla)}"] = o
        osoby = list(podle_cisla.values())
        if klub3:
            nazev = klub3
        else:
            nazev = f"{zaklad} {pred}".strip() if len({k[0] for k in skupiny}) > 1 else zaklad
        nazev = _bezpecny_nazev(nazev)
        existujici = _existujici_klub(nazev) or _klub_se_stejnymi_hraci(osoby)
        klub = existujici or nazev
        # soupiska: hráči s číslem; import přepíše stejné číslo, ostatní hráči zůstanou
        p = SOUPISKY / f"{klub}.csv"
        klubovi = {klic_nazvu(j): j for _c, j, _p in (nacti_soupisku(p) if p.exists() else [])}
        klubovi.update({klic_nazvu(x.get("jmeno", "")): x["jmeno"] for x in vsechny.get(klub, {}).get("osoby", [])
                        if isinstance(x, dict) and x.get("jmeno")})
        # „Jan Novák (HC Olomouc)“ v klubu = „Jan Novák“ v souboru: jmenovec v jiném klubu se sem nepřidá
        jmenovci = defaultdict(set)
        for j in klubovi.values():
            jmenovci[klic_nazvu(N.bez_rozliseni(j))].add(j)
        for o in osoby:
            kk = klic_nazvu(o["jmeno"])
            jm = (jmena or {}).get((klic_nazvu(klub3), kk)) or klubovi.get(kk) \
                or (next(iter(jmenovci[kk])) if len(jmenovci.get(kk, ())) == 1 else None) or (next(iter(podle_klice[kk])) if len(podle_klice.get(kk, ())) == 1 else None)
            if not jm and kk not in podle_klice:
                jm = do_cestiny(o["jmeno"])          # nový člověk: česky bez přehlásek
            if jm and jm != o["jmeno"]:
                o["pm"] = _oprav_jmeno_v_textu(o["pm"], jm, o.get("pripona", ""), dict(o, jmeno=jm))
                o["jmeno"] = jm
        # 2.8.4: hráč, který z tohoto klubu přestoupil a v klubu už není, se starým souborem z PM nevrátí
        # (zpět do klubu ho vrátí tlačítko Přestup…)
        try:
            from .prestupy import platne as _platne_prestupy
            _pr = _platne_prestupy()
        except Exception:
            _pr = {}
        kk_klub, odesli = klic_nazvu(klub), []
        for o in list(osoby):
            d = _pr.get(normalizuj(o["jmeno"]))
            if (d and klic_nazvu(o["jmeno"]) not in klubovi and klic_nazvu(d.get("z", "")) == kk_klub
                    and d.get("do") and klic_nazvu(d.get("do", "")) != kk_klub
                    and _je_v_klubu(o["jmeno"], d["do"], vsechny)):         # přestup pořád platí (hráč tam je)
                osoby.remove(o)
                odesli.append(o["jmeno"])
        stavajici = {c: (j, po) for c, j, po in (nacti_soupisku(p) if p.exists() else [])}
        nove_jmena = {normalizuj(o["jmeno"]) for o in osoby}
        stavajici = {c: v for c, v in stavajici.items() if normalizuj(v[0]) not in nove_jmena}
        vytlaceni = []                    # audit 2 A: číslo dostal jiný hráč – dosavadní zůstane v klubu bez čísla
        for o in osoby:
            if o["cislo"]:
                if o["cislo"] in stavajici:
                    vytlaceni.append(stavajici[o["cislo"]])
                stavajici[o["cislo"]] = (o["jmeno"], o["post"])
        _zapis_soupisku(klub, [(c, j, po) for c, (j, po) in stavajici.items()])
        pripony = Counter(o["pripona"] for o in osoby if o["pripona"])
        nove = [dict({k: o[k] for k in ("kod", "cislo", "jmeno", "post", "pm")}, pred=pred) for o in osoby]
        if klub in hotove_kluby:                    # druhá předpona téhož klubu ve stejném souboru -> přidat
            vsechny[klub]["osoby"] += nove
        else:
            # 2.8.4: kódy klubu se doplní, nepřepíšou – lidé, kteří v souboru nejsou (trenéři, hráči bez čísla
            # přidaní v aplikaci), v klubu zůstanou; stejný člověk z importu nahradí svůj starý záznam
            nk = {normalizuj(o["jmeno"]) for o in nove}
            zustava = [x for x in vsechny.get(klub, {}).get("osoby", [])
                       if isinstance(x, dict) and normalizuj(x.get("jmeno", "")) not in nk]
            vsechny[klub] = {"pripona": pripony.most_common(1)[0][0] if pripony else vsechny.get(klub, {}).get("pripona", ""),
                             "osoby": nove + zustava}
        zname = {normalizuj(x.get("jmeno", "")) for x in vsechny[klub]["osoby"] if isinstance(x, dict)}
        vsechny[klub]["osoby"] += [{"kod": "", "cislo": "", "jmeno": j, "post": po, "pm": ""}
                                   for j, po in vytlaceni if normalizuj(j) not in zname]
        if pred and not zkratky_puvodni.get(klub) and (klub not in hotove_kluby or len(pred) < len(zkratky.get(klub, pred + "xx"))):
            zkratky[klub] = pred                    # u více předpon téhož klubu platí ta nejkratší (hráči);
                                                    # zkratku, kterou klub už má, import nepřepíše (2.8.4)
        hotove_kluby.add(klub)
        oznac_mistni(klub, [o["jmeno"] for o in osoby])
        vytvoreno.append({"klub": klub, "hracu": sum(1 for o in osoby if o["cislo"]), "predpona": pred,
                          "bez_cisla": sum(1 for o in osoby if not o["cislo"]), "spojeno": bool(existujici and existujici != nazev),
                          "prestoupili": odesli, "zdroj": nazev})
    uloz_zkratky(zkratky)
    uloz(vsechny)
    return vytvoreno


# ------------------------------------------------------------------ oprava dat z verzí ≤ 1.8.2
ZNACKA_OPRAVY = SOUPISKY / ".oprava-1.8.3"


def _lepsi_nazev(a, b):
    """Ze dvou zápisů téhož klubu vybere ten s diakritikou a velkými písmeny („HC Domácí Hosté“)."""
    skore = lambda s: (sum(1 for c in s if ord(c) > 127), sum(1 for c in s if c.isupper()))
    return a if skore(a) >= skore(b) else b


def sluc_duplicitni_kluby():
    """Kluby lišící se jen velikostí písmen / diakritikou / mezerami spojí do jednoho. Vrátí ["a → b"]."""
    from .sprava import sluc_kluby
    if not SOUPISKY.exists():
        return []
    podle = defaultdict(list)
    for p in sorted(SOUPISKY.glob("*.csv")):
        podle[klic_nazvu(p.stem)].append(p.stem)
    zmeny = []
    for nazvy in podle.values():
        if len(nazvy) < 2:
            continue
        cil = nazvy[0]
        for n in nazvy[1:]:
            cil = _lepsi_nazev(cil, n)
        for n in nazvy:
            if n != cil:
                sluc_kluby(n, cil)
                zmeny.append(f"{n} → {cil}")
    return zmeny


def oprav_soupisky(vynutit=False):
    """Při každém startu: sloučí duplicitní kluby. Jednorázově: jména na soupiskách „brankář X Y z Domácích“
    -> „X Y“ (+ funkce, + text pro {pm}). Vrátí přehled změn."""
    from .databaze import nacti_soupisku
    from .pm import nacti_zkratky, uloz_zkratky
    from .sprava import _zapis_soupisku
    if not SOUPISKY.exists():
        return {}
    if ZNACKA_OPRAVY.exists() and not vynutit:
        kluby = sluc_duplicitni_kluby()
        return {"jmena": 0, "kluby": kluby} if kluby else {}
    zmeny = {"jmena": 0, "kluby": []}
    kody, zkratky = nacti(), nacti_zkratky()
    # čištění jmen
    for p in sorted(SOUPISKY.glob("*.csv")):
        klub, hraci, zmena = p.stem, [], False
        osoby = {o.get("cislo"): o for o in kody.get(klub, {}).get("osoby", []) if o.get("cislo")}
        pripony = Counter()
        for c, j, po in nacti_soupisku(p):
            jm, post, pripona = rozeber_text(j)
            if (post or pripona) and jm and normalizuj(jm) != normalizuj(j):
                zmena = True
                zmeny["jmena"] += 1
                pripony[pripona] += 1 if pripona else 0
                pred = zkratky.get(klub, "")
                osoby[c] = {"kod": f"{pred}{c}" if pred else "", "cislo": c, "jmeno": jm, "post": post or po, "pm": j}
                hraci.append((c, jm, post or po))
            else:
                hraci.append((c, j, po))
        if zmena:
            _zapis_soupisku(klub, hraci)
            zaz = kody.setdefault(klub, {"pripona": "", "osoby": []})
            bez_cisla = [o for o in zaz.get("osoby", []) if not o.get("cislo")]
            zaz["osoby"] = bez_cisla + list(osoby.values())
            if pripony and not zaz.get("pripona"):
                zaz["pripona"] = pripony.most_common(1)[0][0]
    uloz_zkratky(zkratky)
    if kody:
        uloz(kody)
    zmeny["kluby"] = sluc_duplicitni_kluby()          # až po vyčištění jmen – stejní lidé se pak nezdvojí
    try:
        ZNACKA_OPRAVY.write_text("ok", encoding="utf-8")
    except OSError:
        pass
    return zmeny


def _prejmenuj_klub_v_akcich(stary, novy):
    for p in N.seznam_akci():
        try:
            a = N.nacti_akci(p)
        except Exception:
            continue
        if any(normalizuj(k) == normalizuj(stary) for k, _ in a.tymy):
            tymy, videno = [], set()
            for k, b in a.tymy:
                k = novy if normalizuj(k) == normalizuj(stary) else k
                if k not in videno:
                    videno.add(k); tymy.append((k, b))
            a.tymy = tymy
            N.uloz_akci(a, p)
    # naučené barvy dresů v mezipaměti
    for f in N.MEZIPAMET.glob("barvy-*.json") if N.MEZIPAMET.exists() else []:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            if stary in d:
                d.setdefault(novy, []).extend(d.pop(stary))
                f.write_text(json.dumps(d), encoding="utf-8")
        except Exception:
            pass
    try:                                       # i v mých šablonách a v rozpracovaném popisku (audit 2)
        from . import sablony as SB
        SB.prepis_nazev("tymy", stary, novy)
    except Exception:
        pass


# ------------------------------------------------------------------ jména a kódy v textu popisku
@__import__("functools").lru_cache(maxsize=16384)   # audit 3 F: 1300 osob > cache modulu re (512) – jinak se pro
def _vzor_jmena(jmeno):                              # každou fotku všechny vzory kompilovaly znovu
    slova = [re.escape(s) for s in bez_diakritiky(jmeno).casefold().split()]
    return re.compile(r"(?<![0-9a-z])" + r"\s+".join(slova) + r"(?![0-9a-z])") if slova else None


def kluby_sportu(sporty, db=None):
    """Kluby, jejichž sport je mezi zadanými (hokej i fotbal můžou mít stejné písmeno pro PM – nepletou se,
    protože akce hledá jen kódy svého sportu)."""
    from . import sporty as SPT
    chci = {normalizuj(s) for s in sporty or [] if s}
    if not chci:
        return set()
    mapa = SPT.nacti_kluby()
    vse = set(nacti()) | set(mapa) | (set(db.soupisky) if db is not None else set())
    return {k for k in vse if normalizuj(SPT.sport_klubu(k, db, mapa)[0] or "") in chci}


def kluby_akce(akce, db=None):
    """Kluby, jejichž kódy pro PM v akci platí: týmy akce, jinak kluby sportu akce (skupiny akce, které jsou sport).
    None = akce bez týmů i sportu (všechny kluby; stejný kód u dvou klubů se pak nepoužije)."""
    if akce is None:
        return None
    tymy = {k for k, _b in (getattr(akce, "tymy", None) or [])}
    if tymy:
        return tymy
    from . import sporty as SPT
    typy = SPT.nacti_typy()
    sp = [s for s in (getattr(akce, "skupiny", None) or []) if SPT.je_sport(s, typy)]
    return kluby_sportu(sp, db) or None


def klice_z_person_shown(jmena, db, zaznam=None):
    """2.9.0: jména z Person Shown → klíče osob. Program tam píše jména bez rozlišení jmenovců („Jakub Lev“ místo
    „Jakub Lev (Plzeň)“) – takové jméno se přiřadí, když sedí na jediného člověka, jinak na toho, kdo už na fotce
    byl (záznam). Nerozhodnutelné jméno se vynechá."""
    na_fotce = {s.get("osoba") for s in (zaznam or {}).get("subjekty", []) if s.get("osoba")}
    vysl = []
    for o in jmena or []:
        k = normalizuj(o)
        if k in db.osoby:
            vysl.append(k); continue
        kand = [kk for kk, oo in db.osoby.items() if normalizuj(N.bez_rozliseni(oo.jmeno)) == k]
        if not kand:                             # „Ville Hämäläinen“ na fotce = „Ville Hamalainen“ v databázi
            kc = klic_ciziho(o)
            kand = [kk for kk, oo in db.osoby.items() if klic_ciziho(N.bez_rozliseni(oo.jmeno)) == kc]
        if len(kand) > 1:
            kand = [kk for kk in kand if kk in na_fotce]
        if len(kand) == 1:
            vysl.append(kand[0])
    return list(dict.fromkeys(vysl))


def najdi_v_textu(text, db, kluby=None, na_fotce=None):
    """Osoby zmíněné v hotovém popisku (celé jméno, nebo kód z Photo Mechanicu, např. =V12= nebo V12).
    kluby: omezení kódů na kluby akce. Vrátí [klíč osoby] v pořadí výskytu v textu."""
    if not text or not text.strip():
        return []
    t = bez_diakritiky(text).casefold()
    nalezy = []
    for k, o in db.osoby.items():
        if len(o.jmeno.split()) < 2:
            continue
        for jm in {o.jmeno, N.bez_rozliseni(o.jmeno), *o.jmena.values()}:
            v = _vzor_jmena(jm)
            m = v.search(t) if v else None
            if m:
                nalezy.append((m.start(), -len(jm), k))
                break
    # 2.9.0 jmenovci: „Jakub Lev“ v textu sedí na víc lidí → platí ten z týmů akce; když se to nedá rozhodnout,
    # nepoužije se nikdo (lepší nic než špatný člověk)
    _pozice = defaultdict(list)
    for x in nalezy:
        _pozice[(x[0], x[1])].append(x)
    if any(len(v) > 1 for v in _pozice.values()):
        _kk = {klic_nazvu(k) for k in (kluby or [])}
        nalezy2 = []
        for v in _pozice.values():
            if len(v) > 1:
                v1 = [x for x in v if _kk and klic_nazvu(getattr(db.osoby[x[2]], "klub", "") or "") in _kk]
                if len(v1) != 1 and na_fotce:            # kdo z jmenovců byl podle programu na fotce
                    v1 = [x for x in (v1 or v) if x[2] in na_fotce]
                if len(v1) != 1:
                    continue
                v = v1
            nalezy2 += v
        nalezy = nalezy2
    # kódy: =V12=, \V12\, #V12# nebo samostatné V12
    kody = {}
    from .pm import nacti_zkratky
    _zkr = nacti_zkratky()
    if kluby:                       # audit 2 A: tým akce i pod jiným zápisem názvu (bez diakritiky, velikost písmen)
        _kk = {klic_nazvu(k) for k in kluby}
        kluby = {k for k in set(nacti()) | set(_zkr) | set(db.soupisky) if klic_nazvu(k) in _kk} or set(kluby)
    for klub, zaz in nacti().items():
        if kluby and klub not in kluby:
            continue
        for o in zaz.get("osoby", []):
            if kod_osoby(klub, o, _zkr):
                kody[kod_osoby(klub, o, _zkr).casefold()] = normalizuj(o["jmeno"])
    for klub, pred in nacti_zkratky().items():
        if (kluby and klub not in kluby) or not pred:
            continue
        for c, j, _p in db.soupisky.get(klub, []):
            kody.setdefault(f"{pred}{c}".casefold(), normalizuj(j))
    # stejný kód u dvou různých lidí (dva kluby se stejným písmenem) je nejednoznačný – nepoužije se
    sporne = set()
    for klub, zaz in nacti().items():
        if kluby and klub not in kluby:
            continue
        for o in zaz.get("osoby", []):
            ko = kod_osoby(klub, o, _zkr)
            if ko and kody.get(ko.casefold()) not in (None, normalizuj(o["jmeno"])):
                sporne.add(ko.casefold())
    for klub, pred in nacti_zkratky().items():
        if (kluby and klub not in kluby) or not pred:
            continue
        for c, j, _p in db.soupisky.get(klub, []):
            if kody.get(f"{pred}{c}".casefold()) not in (None, normalizuj(j)):
                sporne.add(f"{pred}{c}".casefold())
    for k in sporne:
        kody.pop(k, None)
    if kody:
        for m in re.finditer(r"(?<![0-9A-Za-zÀ-ž])[=\\#/]?([A-Za-z]{1,4}\d{0,3})[=\\#/]?(?![0-9A-Za-zÀ-ž])", text):
            kod = m.group(1)
            if not any(ch.isdigit() for ch in kod) and not kod.isupper():
                continue                                    # obyčejné slovo („a“, „Ve“) není kód
            k = kody.get(kod.casefold())
            if k and k in db.osoby:
                nalezy.append((m.start(), 0, k))
    nalezy.sort()
    vysledek = []
    for _pos, _d, k in nalezy:
        if k not in vysledek:
            vysledek.append(k)
    return vysledek


MISTNI = SOUPISKY / ".mistni_zmeny.json"


def oznac_mistni(klub, jmena):
    """2.8.4: kdy jsem já (ne synchronizace) naposledy změnil hráče v klubu – import CR / zápisu, úprava osoby,
    čísla z názvů fotek. Starší přestup nebo starší oprava čísla od kolegy pak moji změnu nepřepíše."""
    if not klub or not jmena:
        return
    import time as _t
    try:
        d = json.loads(MISTNI.read_text(encoding="utf-8"))
        d = d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        d = {}
    kdy = _t.strftime("%Y-%m-%dT%H:%M:%S")
    zk = d.setdefault(klub, {})
    for j in jmena:
        if j:
            zk[normalizuj(j)] = kdy
    from .nastaveni import zapis_atomicky
    zapis_atomicky(MISTNI, json.dumps(d, ensure_ascii=False))


def mistni_kdy(klub, jmeno):
    try:
        d = json.loads(MISTNI.read_text(encoding="utf-8"))
        return str((d.get(klub) or {}).get(normalizuj(jmeno), "")) if isinstance(d, dict) else ""
    except (OSError, ValueError):
        return ""


def _text_pm(o, pripona):
    return " ".join(x for x in (str(o.get("post") or "").strip(), N.bez_rozliseni(str(o.get("jmeno") or "").strip()),
                                str(pripona or "").strip()) if x)


def _oprav_jmeno_v_textu(pm, jmeno, pripona, o):
    """Text pro PM po opravě jména: „brankář Matous Babka z Vítkovic“ → „brankář Matouš Bábka z Vítkovic“.
    Když se jméno v textu nenajde ani bez diakritiky, text se složí znovu (funkce + jméno + přípona klubu)."""
    pm, jmeno = unicodedata.normalize("NFC", str(pm or "")), N.bez_rozliseni(jmeno)       # závorka jmenovců do PM nejde
    if not pm or normalizuj(jmeno) in normalizuj(pm):
        return pm
    b, kj = bez_diakritiky(pm).casefold(), bez_diakritiky(jmeno).casefold()
    i = b.find(kj)
    if i >= 0 and len(b) == len(pm):
        return pm[:i] + jmeno + pm[i + len(kj):]
    return _text_pm(o, pripona)


def srovnej():
    """2.8.4: kódy Photo Mechanicu (.kody.json) podle soupisek. Soupiska je jediný zdroj čísla dresu:
    – hráč v soupisce klubu: číslo a kód = zkratka klubu + číslo ze soupisky, jméno ze soupisky;
    – hráč s číslem, který v soupisce klubu není (přestup, odebrané číslo, sloučení klubů): v soupisce jiného klubu
      → z kódů tohoto klubu pryč, jinak zůstane v klubu bez čísla (bez starého kódu, aby se v CR nezdvojil);
    – lidé bez čísla (trenéři): kód sleduje zkratku klubu (VVT → VITT po změně VV → VIT);
    – text pro PM obsahuje aktuální jméno (oprava diakritiky, přejmenování);
    – stejný člověk v klubu jen jednou. Vrací True, když se něco změnilo."""
    from .databaze import nacti_soupisku
    from .pm import nacti_zkratky
    if not SOUBOR.exists():
        return False
    vsechny, zkr = nacti(), nacti_zkratky()
    soup = {p.stem: nacti_soupisku(p) for p in sorted(SOUPISKY.glob("*.csv"))} if SOUPISKY.exists() else {}
    kde = {}
    for kl, hr in soup.items():
        for _c, j, _p in hr:
            kde.setdefault(normalizuj(j), set()).add(kl)
    po_klici = {}
    for kl in soup:
        po_klici.setdefault(klic_nazvu(kl), kl)
    zmena = False
    for klub, zaz in vsechny.items():
        if not isinstance(zaz, dict):
            continue
        # soupiska klubu i pod jiným zápisem názvu (bez diakritiky, NFD z Finderu) – jinak by se jeho hráči
        # považovali za „přestoupivší“ a přišli o funkci a text pro PM
        sk = klub if klub in soup else po_klici.get(klic_nazvu(klub))
        if sk is None:
            continue                                       # klub bez soupisky: kódy nechat, jak jsou
        rad = {normalizuj(j): (str(c), j) for c, j, _p in soup.get(sk, [])}
        pred = str(zkr.get(klub) or zkr.get(sk) or "").strip()
        nove, videne = [], set()
        for o in zaz.get("osoby", []):
            if not isinstance(o, dict) or not str(o.get("jmeno") or "").strip():
                zmena = True
                continue
            k = normalizuj(o["jmeno"])
            if k in videne:
                zmena = True
                continue
            videne.add(k)
            puv = dict(o)
            if k in rad:
                c, j = rad[k]
                stare_c = str(o.get("cislo") or "")
                o["jmeno"], o["cislo"] = j, c
                if pred:
                    o["kod"], o["pred"] = f"{pred}{c}", pred
                elif stare_c != c:
                    o["kod"] = ""                          # klub bez zkratky: starý kód k novému číslu nepatří
            elif str(o.get("cislo") or "").strip():
                if {x for x in kde.get(k, set()) if klic_nazvu(x) != klic_nazvu(klub)}:
                    zmena = True
                    continue                               # přestoupil – patří do kódů nového klubu
                o["cislo"], o["kod"] = "", ""
            else:
                kod, stara = str(o.get("kod") or ""), str(o.get("pred") or "")
                if not kod and pred and str(o.get("post") or "").strip():
                    # audit 8 Z: trenér / lékař přidaný v aplikaci neměl kód, takže v souborech pro PM chyběl
                    o["kod"], o["pred"] = _kod_funkce(pred, o, {str(x.get("kod") or "").casefold()
                                                                  for x in zaz.get("osoby", []) if isinstance(x, dict)}), pred
                if kod and pred:
                    if stara and stara != pred and kod.upper().startswith(stara.upper()):
                        o["kod"] = pred + kod[len(stara):]
                    if o["kod"].upper().startswith(pred.upper()):
                        o["pred"] = pred
            if o.get("pm"):
                o["pm"] = _oprav_jmeno_v_textu(o["pm"], o["jmeno"], zaz.get("pripona", ""), o)
            if o != puv:
                zmena = True
            nove.append(o)
        zaz["osoby"] = nove
    if zmena:
        _uloz_surove(vsechny)
    return zmena


def _kod_funkce(pred, o, obsazene):
    """Kód pro člověka bez čísla s funkcí: zkratka + písmeno funkce (VT trenér, VAN asistent Novák, VL lékař…)
    jako u soupisky ze zápisu; obsazený kód -> další písmena příjmení, pak X. Nikdy číslice (ty jsou hráčů)."""
    from .zapis import kody_lidi, _ROLE
    post = " ".join(str(o.get("post") or "").split())
    pb = bez_diakritiky(post).casefold()
    anglicky = {"head coach": "trenér", "coach": "trenér", "assistant coach": "asistent trenéra",
                "goalkeeper coach": "trenér brankářů", "goalie coach": "trenér brankářů", "doctor": "lékař",
                "physiotherapist": "fyzioterapeut", "physio": "fyzioterapeut", "masseur": "masér",
                "team manager": "vedoucí týmu", "kit manager": "kustod", "trener": "trenér", "edzo": "trenér"}
    funkce = next((f for nazev, f in _ROLE if bez_diakritiky(nazev).casefold() == pb), anglicky.get(pb, post))
    prijmeni = [c for c in bez_diakritiky((str(o.get("jmeno") or "X").split() or ["X"])[-1]).upper() if c.isalpha()] or ["X"]
    zaklad = kody_lidi([{"cislo": "", "jmeno": o.get("jmeno") or "X", "post": funkce}], pred)[0]
    kand = [zaklad] + [zaklad + "".join(prijmeni[:d]) for d in range(1, min(3, len(prijmeni)) + 1)]
    for k in kand:
        if k.casefold() not in obsazene:
            return k
    k = kand[-1]
    while k.casefold() in obsazene:
        k += "X"
    return k


def kod_osoby(klub, o, zkratky):
    """Platný kód pro PM: hráč s číslem = aktuální zkratka klubu + číslo (po změně zkratky L → C platí hned),
    jinak kód uložený z Photo Mechanicu (trenéři, lidé bez čísla)."""
    pred = str((zkratky or {}).get(klub) or "").strip()
    cislo = str(o.get("cislo") or "").strip()
    if pred and cislo:
        return f"{pred}{cislo}"
    return str(o.get("kod") or "")

# 2.8.4: všechny zápisy databáze pod jedním zámkem (N.ZAMEK_DB, RLock – vnořená volání nevadí)
def _pod_zamkem(f):
    from .nastaveni import pod_zamkem
    return pod_zamkem(f)


for _jm in ('uloz', 'import_kodu', 'sluc_duplicitni_kluby', 'oprav_soupisky'):
    globals()[_jm] = _pod_zamkem(globals()[_jm])
