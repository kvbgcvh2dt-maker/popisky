"""Přestupy hráčů mezi kluby – smí je udělat kdokoli a projeví se u všech kolegů.

- Při přestupu v Databázi (jinak klub u osoby) vznikne záznam prestupy/<čas>-<id>.json ve sdíleném repozitáři.
- Každá aplikace při synchronizaci záznamy stáhne a u každého hráče platí NEJNOVĚJŠÍ přestup
  (provede se znovu i po sloučení dat od kolegů, kteří ho ještě nemají – hráč se tak nevrátí do starého klubu).
- Správci vidí přestupy v Editaci databáze (kdo, kdy, odkud kam) a můžou je vrátit (= nový opačný přestup).
"""
import json
import re
import secrets
import time

from .i18n import _
from .nastaveni import normalizuj

SLOZKA = "prestupy/"


def _stav():
    from .synchronizace import nacti_stav
    return nacti_stav()


def _uloz(s):
    from .synchronizace import _uloz_stav
    _uloz_stav(s)


def _zamek():
    from .synchronizace import STAV_ZAMEK
    return STAV_ZAMEK


def _txt(v, n=120):
    return " ".join(str(v or "").split())[:n]


KDY = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")


def platny(d):
    return bool(isinstance(d, dict) and isinstance(d.get("id"), str) and re.fullmatch(r"[0-9a-f]{8,32}", d["id"])
                and isinstance(d.get("jmeno"), str) and 0 < len(d["jmeno"]) <= 200 and _txt(d["jmeno"])
                and isinstance(d.get("z", ""), str) and isinstance(d.get("do", ""), str)
                and len(d.get("z", "")) <= 200 and len(d.get("do", "")) <= 200 and (d.get("z") or d.get("do"))
                and isinstance(d.get("kdy"), str) and KDY.fullmatch(d["kdy"])
                and re.fullmatch(r"\d{0,3}", str(d.get("cislo") or "")) is not None
                and re.fullmatch(r"\d{0,3}", str(d.get("z_cislo") or "")) is not None)


def _nejpozdeji():
    """Přestup „z budoucnosti“ (víc než den dopředu) je podvrh nebo chyba hodin – nepřijímá se."""
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() + 86400))


def _podepsany_spravcem(d):
    try:
        from . import spravci as SP
        return bool(d.get("podpis")) and SP.podpis_plati(d) and SP.klic_plati(d.get("klic"), d.get("kdy", ""))
    except Exception:
        return False


def _za_chvili(kdy, sekund=600):
    """kdy + 10 minut (tolerance rozdílu hodin mezi počítači)."""
    try:
        return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.mktime(time.strptime(str(kdy)[:19], "%Y-%m-%dT%H:%M:%S")) + sekund))
    except (ValueError, OverflowError):
        return str(kdy)


def _poradi(d):
    return (str(d.get("kdy", "")), str(d.get("id", "")))


def cesta(d):
    return f"{SLOZKA}{d['kdy'].replace(':', '').replace('-', '')}-{d['id']}.json"


def zaznamenej(jmeno, z, do, cislo="", sport="", z_cislo=""):
    """Volá se po přestupu v Databázi. Bez sdílení (nebo u nesdílené osoby) se nic neposílá."""
    try:
        from .synchronizace import je_nesdileny, nastaveno, nastaveni
        if not nastaveno() or je_nesdileny(jmeno):
            return None
        kdo = nastaveni()["jmeno"] or "?"
    except Exception:
        return None
    d = {"id": secrets.token_hex(8), "jmeno": _txt(jmeno), "z": _txt(z), "do": _txt(do),
         "cislo": str(cislo or "").strip()[:3], "sport": _txt(sport, 80), "kdo": kdo,
         "kdy": time.strftime("%Y-%m-%dT%H:%M:%S")}
    if not platny(d) or normalizuj(d["z"]) == normalizuj(d["do"]):
        return None
    # audit 7 P: přestup a hned Vrátit (nebo dva přestupy) ve stejné vteřině – u kolegů platí nejnovější podle času
    # a při shodě rozhodlo náhodné id; pozdější proto dostane čas aspoň o vteřinu větší (formát času zůstává)
    try:
        with _zamek():
            posl = max((str(x.get("kdy", "")) for x in _stav().get("prestupy", {}).values()
                        if isinstance(x, dict) and normalizuj(str(x.get("jmeno", ""))) == normalizuj(d["jmeno"])), default="")
        if posl and posl >= d["kdy"]:
            d["kdy"] = _za_chvili(posl, 1)
    except Exception:
        pass
    try:                                                 # přestup od správce je podepsaný (má přednost)
        from . import spravci as SP
        if SP.jsem_spravce():
            d = SP.podepis(d)
    except Exception:
        pass
    with _zamek():
        s = _stav()
        s.setdefault("prestupy", {})[d["id"]] = d
        if str(z_cislo or "").strip().isdecimal():
            # původní číslo pro „Vrátit“ jen u mě – v souboru přestupu by ho starší verze u kolegů
            # zahodily a soubor by se v repozitáři přepisoval pořád dokola
            s.setdefault("prestupy_z_cislo", {})[d["id"]] = str(z_cislo).strip()[:3]
        s.setdefault("k_odeslani", {})[cesta(d)] = json.dumps(d, ensure_ascii=False)
        s["prestupy_videne"] = max(str(s.get("prestupy_videne", "")), d["kdy"])     # svoje není třeba hlásit
        _uloz(s)
    return d


def prijmi(zaznamy, hlaseni=lambda *_a: None):
    """Nové záznamy z repozitáře (už stažené jako dict). Vrací počet nových."""
    n = 0
    with _zamek():
        s = _stav()
        znam = s.setdefault("prestupy", {})
        hranice = _nejpozdeji()
        for d in zaznamy:
            if platny(d) and d["id"] not in znam and d["kdy"] <= hranice:
                from .sprava import _cisty
                if _podepsany_spravcem(d) and len(json.dumps(d, ensure_ascii=False)) < 4000:
                    znam[d["id"]] = dict(d)              # podepsaný správcem: beze změny (podpis musí sedět)
                else:
                    znam[d["id"]] = {k: (_cisty(d.get(k)) if k in ("z", "do", "sport") else
                                         str(d.get("cislo") or "") if k == "cislo" else _txt(d.get(k)))
                                     for k in ("id", "jmeno", "z", "do", "cislo", "sport", "kdo", "kdy")}
                    znam[d["id"]]["prijato"] = time.strftime("%Y-%m-%dT%H:%M:%S")   # kdy přišel (ne kdy tvrdí)
                    if str(d.get("z_cislo") or "").isdecimal():
                        s.setdefault("prestupy_z_cislo", {})[d["id"]] = str(d["z_cislo"])[:3]
                n += 1
                hlaseni(_("Přestup od {k}: {j} {a} → {b}", k=d.get("kdo", "?"), j=d["jmeno"],
                          a=d.get("z") or "—", b=d.get("do") or "—"))
        if len(znam) > 3000:                             # starší než tisíce posledních už nejsou potřeba
            for k in sorted(znam, key=lambda x: _poradi(znam[x]))[:len(znam) - 3000]:
                znam.pop(k)
        _uloz(s)
    return n


def platne():
    """{normalizované jméno: nejnovější přestup}"""
    out, podepsane = {}, {}
    hranice = _nejpozdeji()
    for d in sorted(_stav().get("prestupy", {}).values(), key=_poradi):
        if str(d.get("kdy", "")) > hranice or d.get("zruseno"):
            continue                                     # z budoucnosti / zrušený správcem – neplatí
        k = normalizuj(d["jmeno"])
        if d.get("podpis") and _podepsany_spravcem(d):
            podepsane[k] = d
            out[k] = d
        elif k not in podepsane or (str(d.get("kdy", "")) > str(podepsane[k].get("kdy", ""))
                                    and str(d.get("kdy", "")) <= _za_chvili(d.get("prijato") or d.get("kdy", ""))):
            # pozdější přestup kolegy přebije rozhodnutí správce – ale jen když v době, kdy přišel, nebyl
            # „z budoucnosti“ (podvrh s datem dopředu tak podepsané vrácení správcem nepřebije)
            out[k] = d
    return out


def proved_vse():
    """U každého hráče platí jeho nejnovější přestup – provede se, kde ještě není (idempotentní)."""
    with _zamek():
        st = _stav()
        if "prestupy_provedene" not in st:
            # první spuštění 2.8.4: přestupy přijaté starší verzí už byly provedené – jejich číslo nesmí
            # přepsat číslo, které hráč dostal později (hráče, který v cílovém klubu ještě není, to neovlivní)
            st["prestupy_provedene"] = {pid: 1 for pid in st.get("prestupy", {})}
            _uloz(st)
    n = 0
    for d in platne().values():
        try:
            if proved(d):
                n += 1
        except OSError:
            pass
    return n


def _kluby_osoby(jmeno):
    from . import sprava as S
    from .kody import nacti as nacti_kody
    k = normalizuj(jmeno)
    v_csv = {kl: c for kl in S._kluby() for c, j, _p in S._cti_soupisku(kl) if normalizuj(j) == k}
    v_kodech = {kl for kl, zaz in nacti_kody().items() if isinstance(zaz, dict)
                for o in zaz.get("osoby", []) if normalizuj(o.get("jmeno", "")) == k}
    return v_csv, v_kodech


def _nechat_reprezentaci(kluby, cil, z=""):
    """Přestup mezi kluby hráče z reprezentace nevyřadí – ledaže přestupuje právě z ní (nebo je nově bez klubu).
    Nevyřadí ho ani z klubu, který má nastavený jiný sport: tam je to jmenovec (hokejista a fotbalista)."""
    from . import sporty as SP
    from .kody import klic_nazvu
    from .prestupy_zapis import je_reprezentace
    jiny = lambda kl: bool(z) and SP.porovnej_sporty(SP.sport_klubu(kl), SP.sport_klubu(cil)) == "jiny"
    return {kl for kl in kluby if cil and kl != cil and klic_nazvu(kl) != klic_nazvu(z) and (je_reprezentace(kl) or jiny(kl))}


def presun(jmeno, do, cislo="", sport="", z=""):
    """Přesune hráče do klubu „do“ (prázdné = bez klubu) – odebere ho ze všech ostatních soupisek a kódů
    (jen v reprezentaci zůstane, viz _nechat_reprezentaci).
    Číslo: zadané, jinak dosavadní; když ho v cílovém klubu má někdo jiný, hráč bude bez čísla."""
    from . import sprava as S
    from .kody import nacti as nacti_kody, uloz as uloz_kody
    k = normalizuj(jmeno)
    v_csv, v_kodech = _kluby_osoby(jmeno)
    cil = (S._najdi_klub(do) or S._cisty(do)) if do else ""
    nech = _nechat_reprezentaci(set(v_csv) | v_kodech, cil, z)
    cislo = str(cislo or "").strip() or next((c for kl, c in v_csv.items() if kl not in nech), "") or next(iter(v_csv.values()), "")
    post = next((p for kl in v_csv for c, j, p in S._cti_soupisku(kl) if normalizuj(j) == k), "")
    jmeno_ok = next((j for kl in v_csv for c, j, p in S._cti_soupisku(kl) if normalizuj(j) == k), jmeno)
    for kl in v_csv:
        if kl != cil and kl not in nech:
            S._zapis_soupisku(kl, [h for h in S._cti_soupisku(kl) if normalizuj(h[1]) != k])
    kd, zmena = nacti_kody(), False
    for kl, zaz in kd.items():
        if kl != cil and kl not in nech and isinstance(zaz, dict):
            zbyva = [o for o in zaz.get("osoby", []) if normalizuj(o.get("jmeno", "")) != k]
            if len(zbyva) != len(zaz.get("osoby", [])):
                zaz["osoby"], zmena = zbyva, True
    if zmena:
        uloz_kody(kd)
    if not cil:
        return
    if not (S.SOUPISKY / f"{cil}.csv").exists():
        S._zapis_soupisku(cil, [])
        if sport:
            try:
                S.nastav_sport_klubu(cil, sport)
            except S.Chyba:
                pass
    hraci = S._cti_soupisku(cil)
    if any(normalizuj(j) == k for _c, j, _p in hraci):
        if cislo and not any(c == cislo and normalizuj(j) != k for c, j, _p in hraci):
            S._zapis_soupisku(cil, [(cislo if normalizuj(j) == k else c, j, p) for c, j, p in hraci])
        return
    obsazeno = cislo and any(c == str(int(cislo)) for c, _j, _p in hraci) if cislo.isdecimal() else True
    if cislo and not obsazeno:
        S._pridej_na_soupisku(cil, cislo, jmeno_ok, post)
    elif cil not in v_kodech:
        S._do_klubu_bez_cisla(cil, jmeno_ok, None, post)


def _cilovy_klub(d):
    """Cílový klub přestupu dnes (audit 2 A): klub mohl být po přestupu přejmenován, sloučen s jiným nebo smazán.
    Vrátí název existujícího klubu, název, který se smí založit, nebo None = přestup už neprovádět
    (jinak by starý přestup při každé synchronizaci znovu založil přejmenovaný / smazaný klub)."""
    from . import sprava as S
    from .kody import klic_nazvu
    do = d.get("do") or ""
    k = S._najdi_klub(do)
    if k:
        return k
    s = _stav()
    vse = list(s.get("opravy", {}).values()) + list(s.get("moje_navrhy", {}).values())
    zrusene = {o["data"].get("id") for o in vse if isinstance(o, dict) and o.get("typ") == "zrusit"
               and isinstance(o.get("data"), dict)}
    kl = sorted((o for o in vse if isinstance(o, dict) and o.get("typ") == "klub" and o.get("id") not in zrusene
                 and isinstance(o.get("data"), dict)), key=lambda o: (str(o.get("kdy", "")), str(o.get("id", ""))))
    ted = do
    for o in kl:
        dd = o["data"]
        a = dd.get("akce")
        if a in ("prejmenovat", "sloucit") and klic_nazvu(dd.get("z", "")) == klic_nazvu(ted):
            ted = str(dd.get("na") or dd.get("do") or ted)
        elif a == "smazat" and klic_nazvu(dd.get("nazev", "")) == klic_nazvu(ted) \
                and str(o.get("kdy", "")) >= str(d.get("kdy", "")):
            return None                                  # klub po přestupu smazán – nezakládat znovu
    k = S._najdi_klub(ted)
    if k:
        return k
    if d.get("id") in s.get("prestupy_provedene", {}):
        return None                                      # už provedený přestup klub znovu nezakládá
    return ted


def proved(d):
    """Provede jeden přestup, pokud hráč u mě je a ještě není tam, kam přestoupil. Vrací True při změně."""
    from . import sprava as S
    v_csv, v_kodech = _kluby_osoby(d["jmeno"])
    if not v_csv and not v_kodech and not S._slozka_osoby(d["jmeno"]):
        from .cizi_pismena import Databazova
        muj = Databazova(rozliseni=True).najdi(d["jmeno"])   # „Hämäläinen“ od kolegy = „Hamalainen“ u mě
        if muj:
            return proved(dict(d, jmeno=muj))
        return False                                     # hráče u sebe nemám – přijde s daty kolegy
    cil = _cilovy_klub(d) if d.get("do") else ""
    if cil is None:
        _proveden(d["id"])
        return False
    d = dict(d, do=cil) if cil else d
    kluby = set(v_csv) | v_kodech
    kluby -= _nechat_reprezentaci(kluby, cil, d.get("z", ""))
    if cil and kluby == {cil}:
        # hráč už v klubu je (třeba přestup tam a zpět): nové číslo z přestupu jen poprvé (2.8.4) –
        # při dalších synchronizacích už ne, aby nepřebíjelo pozdější opravy čísla
        c = str(d.get("cislo") or "")
        if c and v_csv.get(cil) != c and d["id"] not in _stav().get("prestupy_provedene", {}):
            from .kody import mistni_kdy
            if mistni_kdy(cil, d["jmeno"]) <= max(str(d.get("kdy", "")), str(d.get("prijato", ""))):
                presun(d["jmeno"], d.get("do", ""), c, d.get("sport", ""), z=d.get("z", ""))
                _proveden(d["id"])
                return True
        _proveden(d["id"])
        return False
    if not cil and not kluby:
        return False
    # 2.8.4: hráče jsem do jiného klubu dal sám (import CR, úprava) až PO tomto přestupu → přestup už neplatí
    from .kody import mistni_kdy
    znam_od = max(str(d.get("kdy", "")), str(d.get("prijato", "")))     # přestup od kolegy platí od chvíle, kdy přišel
    if any(kl != cil and mistni_kdy(kl, d["jmeno"]) > znam_od for kl in kluby):
        return False
    stare_cislo = next((c for kl, c in v_csv.items() if kl != cil and kl in kluby), "")
    if stare_cislo and not d.get("z_cislo"):              # pro „Vrátit“ – zvlášť, podpis záznamu zůstane platný
        with _zamek():
            st = _stav()
            st.setdefault("prestupy_z_cislo", {}).setdefault(d["id"], stare_cislo)
            _uloz(st)
    presun(d["jmeno"], d.get("do", ""), d.get("cislo", ""), d.get("sport", ""), z=d.get("z", ""))
    _proveden(d["id"])
    return True


def _proveden(pid):
    with _zamek():
        st = _stav()
        pr = st.setdefault("prestupy_provedene", {})
        if pid not in pr:
            pr[pid] = 1
            if len(pr) > 5000:
                for k in list(pr)[:len(pr) - 5000]:
                    pr.pop(k)
            _uloz(st)


def vrat(pid):
    """Správce vrátí přestup = nový opačný přestup (rozešle se všem)."""
    d = _stav().get("prestupy", {}).get(pid)
    if not d:
        raise ValueError(_("Přestup nenalezen."))
    z_cislo = d.get("z_cislo") or _stav().get("prestupy_z_cislo", {}).get(pid, "")
    # původní klub mohl být mezitím přejmenován / sloučen (audit 2 A) – vrátit do jeho dnešního názvu
    z = (_cilovy_klub({"do": d.get("z", ""), "kdy": d.get("kdy", "")}) or d.get("z", "")) if d.get("z") else ""
    do = (_cilovy_klub({"do": d.get("do", ""), "kdy": d.get("kdy", "")}) or d.get("do", "")) if d.get("do") else ""
    presun(d["jmeno"], z, z_cislo, z=do)                                     # i s původním číslem (2.8.4)
    return zaznamenej(d["jmeno"], do, z, z_cislo, z_cislo=d.get("cislo", ""))


def zrus_od(kdo="", od=""):
    """Nástroj správce: přestupy od kolegy „kdo“ (a/nebo od data „od“) se vrátí – pro každého dotčeného hráče,
    jehož platný přestup vyhovuje, vznikne podepsaný opačný přestup. Vrací počet vrácených."""
    from . import spravci as SP
    if not SP.jsem_spravce():
        raise ValueError(_("Tohle smí jen správce."))
    kdo, od = _txt(kdo), str(od or "").strip()
    if not kdo and not od:
        raise ValueError(_("Zadej kolegu nebo datum."))
    n = 0
    for d in list(platne().values()):
        if (not kdo or normalizuj(d.get("kdo", "")) == normalizuj(kdo)) and (not od or str(d.get("kdy", "")) >= od):
            try:
                vrat(d["id"])
                n += 1
            except (ValueError, OSError):
                pass
    return n


def prehled(limit=200):
    s = _stav()
    videne = str(s.get("prestupy_videne", ""))
    vse = sorted(s.get("prestupy", {}).values(), key=_poradi, reverse=True)
    from .synchronizace import nastaveni
    ja = nastaveni()["jmeno"]
    return {"prestupy": [dict(d, nove=d.get("kdy", "") > videne and d.get("kdo") != ja) for d in vse[:limit]],
            "nove": sum(1 for d in vse if d.get("kdy", "") > videne and d.get("kdo") != ja)}


def nove_pocet():
    try:
        return prehled(0)["nove"]
    except Exception:
        return 0


def beru_na_vedomi():
    with _zamek():
        s = _stav()
        s["prestupy_videne"] = max([str(s.get("prestupy_videne", ""))] + [d.get("kdy", "") for d in s.get("prestupy", {}).values()])
        _uloz(s)

# 2.8.4: všechny zápisy databáze pod jedním zámkem (N.ZAMEK_DB, RLock – vnořená volání nevadí)
def _pod_zamkem(f):
    from .nastaveni import pod_zamkem
    return pod_zamkem(f)


for _jm in ('zaznamenej', 'prijmi', 'proved_vse', 'presun', 'proved', 'vrat', 'zrus_od'):
    globals()[_jm] = _pod_zamkem(globals()[_jm])
