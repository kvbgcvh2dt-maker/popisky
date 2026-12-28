"""Správa databáze: osoby, skupiny, kluby (soupisky), strany. Mazání jde do koše."""
import json
import re
import shutil
import time
from pathlib import Path

from . import nastaveni as N
from .databaze import (Databaze, FOTO_PRIPONY, cti_info, nacti_naucene, prazdne_info, sluc_info,
                       nacti_soupisku, uloz_naucene, zapis_info)
from .nastaveni import DATABAZE, SOUPISKY, TVARE, ZAZNAMY, normalizuj
from .i18n import _

KOS = DATABAZE / "kos"
VYCHOZI_SKUPINA = "Ostatní"


class Chyba(Exception):
    pass


def _cisty(nazev: str) -> str:
    """Bezpečný název (složka / soubor): bez oddělovačů cest, řídicích znaků a teček na začátku, max. 120 znaků."""
    import unicodedata
    n = " ".join("".join(c for c in unicodedata.normalize("NFC", str(nazev or "")) if c not in '/\\:*?"<>|' and (c.isprintable() or c in "\t\n")).split())[:120]
    if n.startswith("."):
        n = n.lstrip(".")
    return n


def _do_kose(cesta: Path):
    if not cesta.exists():
        return
    cil = KOS / time.strftime("%Y-%m-%d %H-%M-%S") / cesta.relative_to(DATABAZE)
    cil.parent.mkdir(parents=True, exist_ok=True)
    if cil.exists():
        cil = cil.with_name(cil.name + f" ({int(time.time() * 1000) % 100000})")
    shutil.move(str(cesta), str(cil))


# ------------------------------------------------------------------ soupisky
def _cti_soupisku(klub):
    p = SOUPISKY / f"{klub}.csv"
    return nacti_soupisku(p) if p.exists() else []


# ------------------------------------------------------------------ kdo klub vytvořil (jen místní přehled pro správce)
import threading as _thr
AUTOR_KONTEXT = _thr.local()          # synchronizace sem dá jméno kolegy, od kterého klub přišel


def _soubor_autoru():
    return N.MEZIPAMET / "autori_klubu.json"


def autori_klubu():
    try:
        d = json.loads(_soubor_autoru().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def zapis_autora(klub, autor=None):
    if autor is None:
        autor = getattr(AUTOR_KONTEXT, "jmeno", None)
    if autor is None:
        try:
            from .synchronizace import nastaveni as _ns
            autor = _ns().get("jmeno") or ""
        except Exception:
            autor = ""
    d = autori_klubu()
    d[normalizuj(klub)] = {"autor": str(autor)[:60], "kdy": time.strftime("%Y-%m-%d")}
    try:
        _soubor_autoru().parent.mkdir(parents=True, exist_ok=True)
        N.zapis_atomicky(_soubor_autoru(), json.dumps(d, ensure_ascii=False))
    except Exception:
        pass


def _zapis_soupisku(klub, hraci):
    SOUPISKY.mkdir(parents=True, exist_ok=True)
    if not (SOUPISKY / f"{klub}.csv").exists():
        zapis_autora(klub)
    hraci = sorted(hraci, key=lambda h: (int(h[0]) if str(h[0]).isdecimal() else 999, h[1]))
    import csv
    import io
    buf = io.StringIO()                       # audit 2 B: středník / uvozovky ve jméně nebo funkci nerozdělí řádek
    w = csv.writer(buf, delimiter=";", lineterminator="\n")
    w.writerow(["cislo", "jmeno", "post"])
    for c, j, p in hraci:
        w.writerow([c, j, p])
    p = SOUPISKY / f"{klub}.csv"
    try:                                      # 2.9.2: beze změny se nepřepisuje – čas souboru = poslední změna soupisky
        if p.read_bytes() == buf.getvalue().encode("utf-8"):
            return
    except OSError:
        pass
    N.zapis_atomicky(p, buf.getvalue())


def _kluby():
    return sorted(p.stem for p in SOUPISKY.glob("*.csv")) if SOUPISKY.exists() else []


def _najdi_klub(nazev):
    from .kody import klic_nazvu
    n = klic_nazvu(nazev or "")
    if not n:
        return None
    kluby = _kluby()
    return nazev if nazev in kluby else next((k for k in kluby if klic_nazvu(k) == n), None)


def _odeber_ze_soupisek(jmeno):
    """Odebere hráče ze všech soupisek, vrátí [(klub, cislo, post)]."""
    k = normalizuj(jmeno)
    bylo = []
    for klub in _kluby():
        hraci = _cti_soupisku(klub)
        zbytek = [h for h in hraci if normalizuj(h[1]) != k]
        if len(zbytek) != len(hraci):
            bylo += [(klub, h[0], h[2]) for h in hraci if normalizuj(h[1]) == k]
            _zapis_soupisku(klub, zbytek)
    return bylo


def _pridej_na_soupisku(klub, cislo, jmeno, post=""):
    cislo = str(int(cislo)) if str(cislo).strip().isdecimal() else ""
    if not cislo:
        raise Chyba(_("U klubu {k} je potřeba zadat číslo dresu.", k=klub))
    hraci = _cti_soupisku(klub)
    for c, j, _p in hraci:
        if c == cislo and normalizuj(j) != normalizuj(jmeno):
            raise Chyba(_("Číslo {c} v klubu {k} už má {o}.", c=cislo, k=klub, o=j))
    hraci = [h for h in hraci if normalizuj(h[1]) != normalizuj(jmeno)] + [(cislo, jmeno, post)]
    _zapis_soupisku(klub, hraci)


# ------------------------------------------------------------------ naučené
def _modely_galerii():
    return sorted({p.stem[len("galerie-"):] for p in N.NAUCENE.glob("galerie-*.*") if p.suffix in (".npz", ".pkl")}) if N.NAUCENE.exists() else []


def _prejmenuj_v_naucenych(stare, nove):
    from .databaze import slozka_vyrezu
    ks, kn = normalizuj(stare), normalizuj(nove)
    for mid in _modely_galerii():
        g = nacti_naucene(mid)
        if ks in g:
            z = g.pop(ks)
            cil = g.setdefault(kn, {"jmeno": nove, "plus": [], "minus": []})
            if cil is not z:
                cil["plus"] += z.get("plus", [])
                cil["minus"] += z.get("minus", [])
            cil["jmeno"] = nove
            uloz_naucene(g, mid)
    src, dst = slozka_vyrezu(ks), slozka_vyrezu(kn)
    if src.exists() and src != dst:
        slouceni = dst.exists()                  # obě osoby mají naučené tváře (sloučení)
        presunute = []
        for typ in ("plus", "minus"):
            if (src / typ).exists():
                (dst / typ).mkdir(parents=True, exist_ok=True)
                for f in (src / typ).iterdir():
                    if not (dst / typ / f.name).exists():
                        shutil.move(str(f), str(dst / typ / f.name))
                        presunute.append((f, dst / typ / f.name))
        shutil.rmtree(src, ignore_errors=True)
        _cizi_presun(presunute)
        if slouceni:
            # audit 7 L: stejná naučená tvář u obou osob (výřez se nepřesunul) by v galerii zůstala dvakrát
            # a nad limit naučených – otisky přesně podle výřezů
            try:
                _prepocitej_naucene(kn)
            except Exception:
                pass
    _osoba_v_mistnich(ks, kn, nove)
    if ks == kn:
        return
    from . import samouceni
    from . import zameny
    samouceni.prejmenuj(ks, kn, nove)
    zameny.prejmenuj(ks, kn)
    _prejmenuj_v_zapomenutych(ks, kn)                  # zapomenuté tváře platí i pod novým jménem
    _prejmenuj_ve_zrusenych_omylech(ks, kn)
    try:                                               # „v pořádku“ u podezřelých fotek tváří (audit 7 P)
        from . import podezrele as _PZ
        ok = _PZ._v_poradku()
        nove_ok = {(f"{x.split('|', 2)[0]}|{kn}|{x.split('|', 2)[2]}" if x.count("|") >= 2 and x.split("|", 2)[1] == ks else x)
                   for x in ok}
        if nove_ok != ok:
            N.zapis_atomicky(_PZ.V_PORADKU, json.dumps(sorted(nove_ok)[-5000:], ensure_ascii=False))
    except Exception:
        pass
    # titulní fotka putuje s osobou (při sloučení zůstane cílova, když nějakou má)
    try:
        tit = nacti_titulni()
        if ks in tit:
            v = tit.pop(ks)
            tit.setdefault(kn, v)
            _titulni_soubor().write_text(json.dumps(tit, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    if ZAZNAMY.exists():
        hledat = (f'"{ks}"', json.dumps(ks))            # záznamy mohou mít diakritiku i jako \u00e1
        for p in ZAZNAMY.glob("*.json"):
            try:
                t = p.read_text(encoding="utf-8")
                if not any(h in t for h in hledat):
                    continue
                z = json.loads(t)
                for s_ in z.get("subjekty", []):
                    for pole in ("osoba", "navrh"):
                        if s_.get(pole) == ks:
                            s_[pole] = kn
                for pole in ("nauceno", "z_popisku"):
                    if z.get(pole):
                        z[pole] = list(dict.fromkeys(kn if x == ks else x for x in z[pole]))
                if z.get("naucene_z"):
                    z["naucene_z"] = [[kn if a == ks else a, b, c] for a, b, c in z["naucene_z"]]
                N.zapis_atomicky(p, json.dumps(z))
            except Exception:
                pass


def _smaz_z_naucenych(jmeno):
    from .databaze import slozka_vyrezu
    k = normalizuj(jmeno)
    for mid in _modely_galerii():
        g = nacti_naucene(mid)
        if g.pop(k, None) is not None:
            uloz_naucene(g, mid)
    _do_kose(slozka_vyrezu(k))
    from . import samouceni
    samouceni.smaz_osobu(k)


# ------------------------------------------------------------------ přehled
def prehled():
    db = Databaze()
    nau = nacti_naucene()
    try:                                             # soubory převzaté od kolegů (sdílení)
        from .synchronizace import nacti_stav
        cizi = set(nacti_stav().get("cizi", []))
    except Exception:
        cizi = set()
    from .nastaveni import DATABAZE
    from .nove import nacti as _nove
    nove_lide = _nove()
    titulni = nacti_titulni()
    # audit 6 S: bez Path.relative_to a zbytečných stat() u každé z ~1500 fotek / 1300 osob (prehled se volá po
    # každé změně v Databázi). Výsledek stejný: cesta „pod“ DATABAZE se pozná podle textu (relative_to je taky
    # jen textové), složka výřezů se hledá na disku jen u osob, jejichž název (bez ohledu na velikost písmen
    # a NFC/NFD) ve složce výřezů je.
    import os as _os
    _pred = str(DATABAZE).rstrip(_os.sep) + _os.sep
    from .databaze import VYREZY as _VYR
    try:
        _vyrezy = {N.normalizuj(p.name) for p in _VYR.iterdir()} if _VYR.is_dir() else set()
    except OSError:
        _vyrezy = None                                  # nejde přečíst – postaru u každé osoby
    from .databaze import slozka_vyrezu as _sv
    osoby = []
    for k, o in sorted(db.osoby.items(), key=lambda kv: kv[1].jmeno.casefold()):
        velikost, od_kolegu = 0, 0
        if o.slozka and Path(o.slozka).is_dir():
            for f in Path(o.slozka).iterdir():
                try:
                    if f.is_file() and not f.is_symlink():
                        velikost += f.stat().st_size
                except OSError:
                    pass
        if cizi:
            for f in o.reference:
                sf = str(f)
                if sf.startswith(_pred) and sf[len(_pred):] in cizi:
                    od_kolegu += 1
        vlastnich = len(o.reference) - od_kolegu
        ma_vyrezy = _vyrezy is None or N.normalizuj(_sv(k).name) in _vyrezy
        foto, vyrez = titulni_foto(k, o, titulni, ma_vyrezy)   # náhled do galerie (vybraný fotografem, jinak první)
        plus_vyrezu = _pocet_vyrezu(k, "plus") if ma_vyrezy else None
        osoby.append({
            "foto": foto, "vyrez": vyrez,
            "jmeno": o.jmeno, "skupina": o.skupina, "klub": o.klub, "cislo": o.cislo, "kod": o.kod,
            "novy": nove_lide.get(k),
            "strana": o.strana, "popis": o.vlastni_popis, "popisy": o.popisy, "jmena": o.jmena, "fotek": len(o.reference),
            "nauceno": plus_vyrezu if plus_vyrezu is not None else len(nau.get(k, {}).get("plus", [])), "velikost": velikost,
            "puvod": "sdilene" if od_kolegu and not vlastnich else ("obe" if od_kolegu else "moje"),
        })
    skupiny = {s: 0 for s in db.skupiny()}
    strany, kluby = {}, {k: 0 for k in db.soupisky}
    for o in osoby:
        if o["skupina"]:
            skupiny[o["skupina"]] = skupiny.get(o["skupina"], 0) + 1
        if o["strana"]:
            strany[o["strana"]] = strany.get(o["strana"], 0) + 1
    for k, hraci in db.soupisky.items():
        kluby[k] = len(hraci)
    from .pm import nacti_zkratky
    from . import sporty as SP
    zkr = nacti_zkratky()
    typy, mapa = SP.nacti_typy(), SP.nacti_kluby()
    autori = autori_klubu()
    try:
        from .synchronizace import sdilene_osoby
        sd = sdilene_osoby(jen_mezipamet=True) or {}
        sdil = {normalizuj(o["jmeno"]): [x["clen"] for x in o.get("kdo", [])] for o in sd.get("osoby", [])}
    except Exception:
        sdil = {}
    sport = {k: SP.sport_klubu(k, db, mapa) for k in kluby}
    # 2.8.4: členové klubu podle soupisky i kódů PM (hráč může být ve víc klubech – klub + reprezentace)
    clenove = {k: {normalizuj(j) for _c, j, _p in hr} for k, hr in db.soupisky.items()}
    try:
        from .kody import nacti as _nkp
        for k, zaz in _nkp().items():
            if k in clenove and isinstance(zaz, dict):
                clenove[k] |= {normalizuj(o.get("jmeno", "")) for o in zaz.get("osoby", []) if isinstance(o, dict) and o.get("jmeno")}
    except Exception:
        pass
    s_fotkou = {normalizuj(o["jmeno"]) for o in osoby if o["fotek"] or o["nauceno"]}
    return {
        "osoby": osoby,
        "skupiny": [{"nazev": k, "pocet": v, "typ": SP.typ_skupiny(k, typy),
                     "klubu": sum(1 for x in sport.values() if x[0] and normalizuj(x[0]) == normalizuj(k))}
                    for k, v in sorted(skupiny.items(), key=lambda kv: kv[0].casefold())],
        # pocet = hráči s číslem v soupisce; vsech = všichni lidé klubu (i bez čísla – trenéři, realizační tým, hráči
        # bez čísla z importu). „Pozná podle tváře“ se počítá ze všech, jinak vycházelo „37 z 31“ (2.8.3).
        "kluby": [{"nazev": k, "pocet": v, "vsech": max(v, len(clenove.get(k, ()))),
                   "zkratka": zkr.get(k, ""), **_autor_klubu(k, db, autori, sdil),
                   "sport": sport[k][0], "sport_odhad": sport[k][1],
                   "s_tvari": sum(1 for kk in clenove.get(k, ()) if kk in s_fotkou)}
                  for k, v in sorted(kluby.items(), key=lambda kv: kv[0].casefold())],
        "strany": [{"nazev": k, "pocet": v} for k, v in sorted(strany.items(), key=lambda kv: kv[0].casefold())],
        "podobne_kluby": podobne_kluby(db.soupisky),
    }


def _autor_klubu(k, db, autori, sdil):
    """Kdo klub vytvořil (zaznamenáno od 2.7.5), u starších klubů odhad: kdo sdílí nejvíc jeho hráčů."""
    a = autori.get(normalizuj(k))
    if isinstance(a, dict) and a.get("autor"):
        return {"autor": a["autor"], "autor_kdy": a.get("kdy", "")}
    pocty = {}
    for _c, j, _p in db.soupisky.get(k, []):
        for clen in set(sdil.get(normalizuj(j), [])):
            pocty[clen] = pocty.get(clen, 0) + 1
    if pocty:
        nej = sorted(pocty.items(), key=lambda kv: -kv[1])[:2]
        return {"autor_sdili": [{"clen": c, "hracu": n} for c, n in nej]}
    return {}


def podobne_kluby(soupisky=None, min_shoda=0.5):
    """Dvojice klubů, které jsou nejspíš stejný tým pod jiným názvem (většina hráčů stejná). [[a, b, společných]]"""
    if soupisky is None:
        soupisky = {k: _cti_soupisku(k) for k in _kluby()}
    jmena = {k: {normalizuj(j) for _c, j, _p in h} for k, h in soupisky.items()}
    v_akcich = set()
    for pa in N.seznam_akci():
        try:
            v_akcich |= {k for k, _b in N.nacti_akci(pa).tymy}
        except Exception:
            pass
    out = []
    kl = sorted(jmena)
    for i, a in enumerate(kl):
        for b in kl[i + 1:]:
            if not jmena[a] or not jmena[b]:
                continue
            spol = len(jmena[a] & jmena[b])
            if spol >= 2 and spol >= min_shoda * min(len(jmena[a]), len(jmena[b])):
                # [zdroj, cíl, společných] – cílem je název, který vypadá jako jméno klubu, ne souboru
                cil = max((a, b), key=lambda k: (k in v_akcich, not re.search(r"\(\d+\)|\s-\s", k), -len(k)))
                out.append([b if cil == a else a, cil, spol])
    return out


def _slozka_osoby(jmeno):
    k = normalizuj(jmeno)
    if TVARE.exists():
        for skup in TVARE.iterdir():
            if skup.is_dir():
                for oso in skup.iterdir():
                    if oso.is_dir() and normalizuj(oso.name) == k:
                        return oso
    return None


# ------------------------------------------------------------------ osoba
def uloz_osobu(puvodni, d, cast=None):
    """Vytvoří nebo upraví osobu.
    puvodni: dosavadní jméno (None = nová osoba)
    d: {jmeno, skupina, klub, cislo, strana, popis, jazyk, popisy, jmena}
       popis = funkce v jazyce „jazyk“ (výchozí: jazyk popisků); ostatní jazyky zůstanou.
       popisy / jmena = {jazyk: text} – úprava překladů (prázdný text jazyk smaže).
    cast: pokud je zadáno (hromadná úprava), mění se jen tato pole."""
    pole = set(cast) if cast is not None else {"jmeno", "skupina", "klub", "cislo", "strana", "popis", "popisy", "jmena"}
    stare = puvodni.strip() if puvodni else None
    slozka = _slozka_osoby(stare) if stare else None
    info = cti_info(slozka) if slozka else prazdne_info()
    stare_kluby, v_kodech, kluby_v_kodech = [], False, set()
    if stare:
        k = normalizuj(stare)
        stare_kluby = [(kl, c, p) for kl in _kluby() for c, j, p in _cti_soupisku(kl) if normalizuj(j) == k]
        from .kody import nacti as _nacti_kody
        kluby_v_kodech = {kl for kl, zaz in _nacti_kody().items() if isinstance(zaz, dict)
                          for o in zaz.get("osoby", []) if normalizuj(o.get("jmeno", "")) == k}
        v_kodech = bool(kluby_v_kodech)                 # trenér / hráč bez čísla z kódů Photo Mechanicu
        if not slozka and not stare_kluby and not v_kodech:
            raise Chyba(_("Osobu {o} jsem v databázi nenašel.", o=stare))

    jmeno = _cisty(N.jmeno_prijmeni(d.get("jmeno", stare or ""))) if "jmeno" in pole else stare
    if not jmeno:
        raise Chyba(_("Zadej jméno."))
    if (not stare or normalizuj(jmeno) != normalizuj(stare)):
        jina = _slozka_osoby(jmeno)
        v_soupisce = any(normalizuj(j) == normalizuj(jmeno) for kl in _kluby() for _, j, _ in _cti_soupisku(kl))
        if stare and not (jina or v_soupisce):
            # audit 2 B: i trenér / hráč bez čísla jen z kódů PM – přejmenování na něj by obě osoby potichu slilo
            from .kody import nacti as _nk_kol
            v_soupisce = any(normalizuj(o.get("jmeno", "")) == normalizuj(jmeno) for zaz in _nk_kol().values()
                             if isinstance(zaz, dict) for o in zaz.get("osoby", []) if isinstance(o, dict))
        if jina or v_soupisce:
            raise Chyba(_("Osoba {o} už v databázi je. Je-li to stejný člověk, zavři okno, označ oba a dej Sloučit osoby. Jiný člověk se stejným jménem: připiš rozlišení do závorky, např. „{o} (Plzeň)“ – v popiscích bude jen „{o}“.", o=jmeno))

    skupina = _cisty(d.get("skupina", "")) if "skupina" in pole else (slozka.parent.name if slozka else "")
    from . import sporty as SP
    novy_klub = _najdi_klub((d.get("klub") or "").strip()) if "klub" in pole and (d.get("klub") or "").strip() else None
    sport_klubu = SP.sport_klubu(novy_klub)[0] if novy_klub else ""
    if not skupina and sport_klubu and "skupina" in pole:
        skupina = _cisty(sport_klubu)                         # hráč klubu patří k jeho sportu (Hokej, Tenis…)
    # 2.8.4: klub, který ukazuje okno osoby (hráč může být i ve víc soupiskách – klub + reprezentace)
    zobr_klub = None
    if stare:
        from .databaze import Databaze as _DBz
        _oz = _DBz(tvare=False).osoba(stare)          # jen klub – bez čtení všech složek s fotkami (audit 6 S)
        zobr_klub = (_oz.klub if _oz else None) or (stare_kluby[0][0] if stare_kluby else next(iter(sorted(kluby_v_kodech)), None))
    # přestup do klubu jiného sportu: skupina = sport nového klubu, pokud byla sportem starého klubu (Hokej → Fotbal)
    if novy_klub and stare and zobr_klub and novy_klub != zobr_klub and sport_klubu:
        stary_sport = SP.sport_klubu(zobr_klub)[0]
        if stary_sport and normalizuj(stary_sport) != normalizuj(sport_klubu) and normalizuj(skupina or "") in ("", normalizuj(stary_sport)):
            skupina = _cisty(sport_klubu)
    if skupina:
        skupina = _najdi_skupinu(skupina) or skupina          # „politici“ -> existující „Politici“
    jazyk = str(d.get("jazyk") or "").lower()
    jazyk = jazyk if jazyk in N.JAZYKY_POPISKU else N.jazyk_popisku()
    popisy, jmena = dict(info["popisy"]), dict(info["jmena"])
    for druh, cil_dict in (("popisy", popisy), ("jmena", jmena)):
        if druh in pole and isinstance(d.get(druh), dict):
            for j, v in d[druh].items():
                if j in N.JAZYKY_POPISKU:
                    v = " ".join(str(v or "").split())[:200]
                    if v:
                        cil_dict[j] = v
                    else:
                        cil_dict.pop(j, None)
    if "popis" in pole and d.get("popis") is not None:
        v = " ".join(str(d.get("popis") or "").split())[:200]
        if v:
            popisy[jazyk] = v
        else:
            popisy.pop(jazyk, None)
    strana = (d.get("strana") or "").strip() if "strana" in pole else info["strana"]
    if strana:
        strana = _najdi_stranu(strana) or strana              # „Ano“ -> existující „ANO“
    nove_info = {"strana": strana, "popisy": popisy, "jmena": jmena}

    # --- složka s fotkami
    potreba_slozky = bool(skupina or popisy or jmena or strana or slozka)
    if potreba_slozky:
        skupina = skupina or VYCHOZI_SKUPINA
        cil = TVARE / skupina / jmeno
        if slozka and slozka != cil:
            cil.parent.mkdir(parents=True, exist_ok=True)
            if cil.exists() and normalizuj(str(cil)) != normalizuj(str(slozka)):
                raise Chyba(_("Složka {s} už existuje.", s=cil.relative_to(DATABAZE)))
            tmp = slozka.with_name(slozka.name + ".presun")
            slozka.rename(tmp)
            shutil.move(str(tmp), str(cil))
            _cizi_presun([(slozka, cil)])
            stara_skup = slozka.parent
            if stara_skup.exists() and not any(stara_skup.iterdir()):
                pass  # prázdnou skupinu nemažeme – smaže ji uživatel
        cil.mkdir(parents=True, exist_ok=True)
        zapis_info(cil, nove_info)

    # --- klub / soupiska
    if "klub" in pole or "cislo" in pole or (stare and jmeno != stare):
        if "klub" in pole:
            klub_nazev = (d.get("klub") or "").strip()
            klub = _najdi_klub(klub_nazev) if klub_nazev else None
            if klub_nazev and not klub:
                raise Chyba(_("Klub {k} neexistuje – nejdřív ho vytvoř.", k=klub_nazev))
        else:
            klub = zobr_klub or (stare_kluby[0][0] if stare_kluby else None)     # beze změny klubu (2.8.4)
        cislo = str(d.get("cislo") or "").strip() if "cislo" in pole else ""
        if not cislo:
            # při přestupu bez nového čísla ponecháme staré
            cislo = next((c for kl, c, _ in stare_kluby if kl == klub),
                         next((c for kl, c, _ in stare_kluby if kl == zobr_klub), stare_kluby[0][1] if stare_kluby else ""))
        if str(d.get("cislo") or "").strip() == "-":
            cislo = ""                                        # výslovně bez čísla (dialog Přestup)
        post = next((p for kl, _c, p in stare_kluby if kl == zobr_klub), stare_kluby[0][2] if stare_kluby else "")
        # záznam z kódů PM klubu, který okno ukazuje (trenér: kód VVT, funkce, text pro PM)
        from .kody import nacti as _nkz
        _kd_z = _nkz()
        stary_kod = next((dict(o) for o in (_kd_z.get(zobr_klub) or {}).get("osoby", []) if isinstance(o, dict)
                          and normalizuj(o.get("jmeno", "")) == normalizuj(stare or jmeno)), None) if zobr_klub else None
        if klub:
            # ověř číslo dřív, než cokoli odebereme
            for c, j, _p in _cti_soupisku(klub):
                if cislo and c == str(int(cislo)) and normalizuj(j) not in (normalizuj(jmeno), normalizuj(stare or "")):
                    raise Chyba(_("Číslo {c} v klubu {k} už má {o}.", c=int(cislo), k=klub, o=j))
        if stare:
            # jen ze soupisky klubu, který okno ukazuje; v ostatních soupiskách se jen přepíše jméno (2.8.4)
            for kl, c, p in stare_kluby:
                if kl == zobr_klub or not zobr_klub:
                    _zapis_soupisku(kl, [h for h in _cti_soupisku(kl) if normalizuj(h[1]) != normalizuj(stare)])
                elif jmeno != stare:
                    _zapis_soupisku(kl, [(h[0], jmeno if normalizuj(h[1]) == normalizuj(stare) else h[1], h[2])
                                         for h in _cti_soupisku(kl)])
        if klub and str(cislo).strip():
            _pridej_na_soupisku(klub, cislo, jmeno, post)
        elif klub:
            jednotlivci = SP.typ_skupiny(SP.sport_klubu(klub)[0] or skupina) == SP.JEDNOTLIVCI
            if not (v_kodech or any(popisy.values()) or jednotlivci or str(d.get("cislo") or "").strip() == "-"):
                raise Chyba(_("U klubu {k} je potřeba zadat číslo dresu.", k=klub))
            _do_klubu_bez_cisla(klub, jmeno, stare, popisy.get(jazyk, "") or popisy.get("cs", "") or (stary_kod or {}).get("post", ""),
                                stary=stary_kod, stary_klub=zobr_klub)   # trenér, hráč bez čísla
        if "klub" in pole and stare and zobr_klub != klub and (zobr_klub or klub):
            # PŘESTUP: kód a text z Photo Mechanicu starého klubu pryč (jinak by v popisku zůstal starý klub)
            from .kody import nacti as _nk2, uloz as _uk2
            kd2, zm2 = _nk2(), False
            ks_ = (normalizuj(jmeno), normalizuj(stare))
            for kl, zaz in kd2.items():
                if kl == zobr_klub and kl != klub and isinstance(zaz, dict):     # jen starý klub (2.8.4)
                    odchazi = [o for o in zaz.get("osoby", []) if normalizuj(o.get("jmeno", "")) in ks_]
                    if odchazi:
                        zaz["osoby"], zm2 = [o for o in zaz.get("osoby", []) if normalizuj(o.get("jmeno", "")) not in ks_], True
                        _byvali_uloz(kl, ks_, odchazi[0])   # funkce a text pro PM se vrátí, když se hráč do klubu vrátí
            # návrat do klubu, kde už hráč byl: funkce a text pro PM z archivu klubu
            zn = kd2.setdefault(klub, {"pripona": "", "osoby": []}) if klub else None
            byl = _byvali_vezmi(klub, ks_) if klub and str(cislo).strip() else None
            if byl and not any(normalizuj(o.get("jmeno", "")) in ks_ for o in zn.get("osoby", [])):
                from .kody import _oprav_jmeno_v_textu
                zn.setdefault("osoby", []).append(dict(byl, jmeno=jmeno, cislo=str(int(cislo)), kod="",
                                                       pm=_oprav_jmeno_v_textu(byl.get("pm", ""), jmeno, zn.get("pripona", ""), dict(byl, jmeno=jmeno))))
                zm2 = True
            if zm2:
                _uk2(kd2)
            from . import prestupy as PR
            stary_klub = zobr_klub or ""
            z_cislo = next((c for kl, c, _p in stare_kluby if kl == zobr_klub), "")
            PR.zaznamenej(jmeno, stary_klub, klub or "", cislo if klub else "", SP.sport_klubu(klub)[0] if klub else "", z_cislo=z_cislo)

    if stare and jmeno != stare:
        _prejmenuj_v_naucenych(stare, jmeno)
        _prejmenuj_v_importech(stare, jmeno)
        from .kody import nacti as _nk, uloz as _uk
        kd, zmena = _nk(), False
        for zaz in kd.values():
            for o in zaz.get("osoby", []) if isinstance(zaz, dict) else []:
                if normalizuj(o.get("jmeno", "")) == normalizuj(stare):
                    o["jmeno"], zmena = jmeno, True
        if zmena:
            _uk(kd)
    return jmeno


def _byvali_soubor():
    return SOUPISKY / ".byvali.json"


def _byvali_uloz(klub, klice, zaznam):
    """Archiv klubu (2.8.4): záznam z kódů PM hráče, který přestoupil (funkce, text pro PM) – pro případ návratu."""
    try:
        d = json.loads(_byvali_soubor().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    seznam = [b for b in d.get(klub, []) if normalizuj(b.get("jmeno", "")) not in klice][-200:]
    d[klub] = seznam + [{k: zaznam.get(k, "") for k in ("post", "pm")} | {"jmeno": zaznam.get("jmeno", "")}]
    N.zapis_atomicky(_byvali_soubor(), json.dumps(d, ensure_ascii=False))


def _byvali_vezmi(klub, klice):
    try:
        d = json.loads(_byvali_soubor().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    byl = next((b for b in d.get(klub, []) if normalizuj(b.get("jmeno", "")) in klice), None)
    if byl:
        d[klub] = [b for b in d[klub] if b is not byl]
        N.zapis_atomicky(_byvali_soubor(), json.dumps(d, ensure_ascii=False))
    return byl


def _do_klubu_bez_cisla(klub, jmeno, stare=None, post="", stary=None, stary_klub=None):
    """Člověk v klubu bez čísla dresu (trenér, asistent…) – vede se v kódech klubu.
    stary = jeho záznam v kódech dosavadního klubu: kód VVT → zkratka nového klubu + T, funkce a text pro PM s ním (2.8.4)."""
    from .kody import nacti as _nk, uloz as _uk, _text_pm
    from .pm import nacti_zkratky
    kd = _nk()
    novy_kod, novy_pred, novy_pm = "", "", ""
    if stary and stary_klub != klub:
        zk = nacti_zkratky()
        sp, np_ = str(stary.get("pred") or zk.get(stary_klub) or ""), str(zk.get(klub) or "")
        kod = str(stary.get("kod") or "")
        if kod and not stary.get("cislo") and sp and np_ and kod.upper().startswith(sp.upper()):
            novy_kod, novy_pred = np_ + kod[len(sp):], np_
        if stary.get("pm") or stary.get("post"):
            novy_pm = _text_pm({"post": post or stary.get("post", ""), "jmeno": jmeno}, (kd.get(klub) or {}).get("pripona", ""))
    for k, zaz in kd.items():                                  # z jiných klubů pryč
        if k != klub and isinstance(zaz, dict):
            zaz["osoby"] = [o for o in zaz.get("osoby", []) if normalizuj(o.get("jmeno", "")) not in
                            (normalizuj(jmeno), normalizuj(stare or ""))]
    zaz = kd.setdefault(klub, {"pripona": "", "osoby": []})
    for o in zaz["osoby"]:
        if normalizuj(o.get("jmeno", "")) in (normalizuj(jmeno), normalizuj(stare or "")):
            o["jmeno"], o["cislo"] = jmeno, ""
            break
    else:
        zaz["osoby"].append({"kod": novy_kod, "cislo": "", "jmeno": jmeno, "post": post, "pm": novy_pm,
                             **({"pred": novy_pred} if novy_pred else {})})
    _uk(kd)


def smaz_osoby(jmena):
    for j in jmena:
        s = _slozka_osoby(j)
        if s:
            _do_kose(s)
        _odeber_ze_soupisek(j)
        _smaz_z_naucenych(j)
    _odeber_z_kodu(jmena)                                # trenér / hráč bez čísla z kódů Photo Mechanicu
    _po_smazani(jmena)
    return len(jmena)


def _po_smazani(jmena):
    """Smazané osoby (smaz_osoby, smaz_skupinu): titulní fotka a záznamy Kontroly."""
    tit = nacti_titulni()                                # titulní fotka smazané osoby pryč (2.8.4) –
    ks = {normalizuj(j) for j in jmena}                  # znovu založené stejné jméno by ji jinak zdědilo
    if any(k in tit for k in ks):
        N.zapis_atomicky(_titulni_soubor(), json.dumps({k: v for k, v in tit.items() if k not in ks}, ensure_ascii=False))
    _smaz_v_zaznamech(ks)


def _smaz_v_zaznamech(ks):
    """Audit 2 B: tvář smazané osoby je v záznamech Kontroly zase neznámá. Dřív v nich zůstal vnitřní klíč
    (malými písmeny) – Kontrola ho ukazovala jako jméno a po další úpravě fotky ho zapsala do popisku."""
    if not ks or not ZAZNAMY.exists():
        return
    hledat = [h for k in ks for h in (f'"{k}"', json.dumps(k))]
    for p in ZAZNAMY.glob("*.json"):
        try:
            t = p.read_text(encoding="utf-8")
            if not any(h in t for h in hledat):
                continue
            z = json.loads(t)
            zmena = False
            for s_ in z.get("subjekty", []):
                if s_.get("osoba") in ks or s_.get("navrh") in ks:
                    if s_.get("osoba") in ks:
                        s_["osoba"] = None
                        s_.pop("rucne", None)
                        s_.pop("zdroj", None)
                    if s_.get("navrh") in ks:
                        s_["navrh"] = None
                    if not s_.get("osoba"):
                        s_["problem"] = _("neznámá osoba") if s_.get("hlavni") and not s_.get("ignorovat") else ""
                    zmena = True
            for pole in ("nauceno", "z_popisku"):
                if any(x in ks for x in z.get(pole) or []):
                    z[pole] = [x for x in z[pole] if x not in ks]
                    zmena = True
            if any(isinstance(x, list) and x and x[0] in ks for x in z.get("naucene_z") or []):
                z["naucene_z"] = [x for x in z["naucene_z"] if not (isinstance(x, list) and x and x[0] in ks)]
                zmena = True
            if zmena:
                N.zapis_atomicky(p, json.dumps(z))
        except Exception:
            continue


def obnov_z_kose(jmeno):
    """Vrácené smazání osoby (správce „Vrátit“): složka s fotkami a naučené výřezy se vrátí z koše (nejnovější
    smazání). Dřív se osoba vracela jen náhodou ze zastaralého balíčku kolegy – když byli všichni aktuální,
    „Vrátit“ nevrátilo nic. Soupisky se nevracejí (číslo dresu doplní fotograf). Vrací True, když se něco vrátilo."""
    from .databaze import VYREZY, slozka_vyrezu
    k = normalizuj(jmeno or "")
    if not k or not KOS.exists() or _slozka_osoby(jmeno):
        return False
    slozka, vyrezy = None, None
    rel_v = slozka_vyrezu(k).relative_to(DATABAZE)
    for d in sorted((p for p in KOS.iterdir() if p.is_dir()), reverse=True):
        if slozka is None and (d / "tvare").is_dir():
            for sk in sorted((d / "tvare").iterdir()):
                m = next((o for o in sorted(sk.iterdir()) if o.is_dir() and normalizuj(o.name) == k), None) if sk.is_dir() else None
                if m:
                    slozka = m
                    break
        if vyrezy is None and (d / rel_v).is_dir():
            vyrezy = d / rel_v
        if slozka is not None and vyrezy is not None:
            break
    vraceno = False
    if slozka is not None:
        cil = TVARE / slozka.parent.name / slozka.name
        if not cil.exists():
            cil.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(slozka), str(cil))
            vraceno = True
    if vyrezy is not None and not slozka_vyrezu(k).exists():
        slozka_vyrezu(k).parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(vyrezy), str(slozka_vyrezu(k)))
        try:
            _prepocitej_naucene(k)
        except Exception:
            pass
        vraceno = True
    return vraceno


def obnov_tvar_z_kose(jmeno_tehdy, jmeno, dhash, typ, soubor=""):
    """Vrácené smazání jedné tváře (2.9.2): fotka („foto“) nebo naučená tvář („plus“) se vrátí z koše k osobě,
    jak se jmenuje dnes. Hledá se podle obrazu; stejný název souboru má přednost. Vrací True, když se vrátila."""
    from .databaze import slozka_vyrezu
    from .sdileni import _dhash_souboru, _stejne
    kt, k = normalizuj(jmeno_tehdy or ""), normalizuj(jmeno or "")
    cil_sl = _slozka_osoby(jmeno) if typ == "foto" else slozka_vyrezu(k) / "plus"
    if not kt or not cil_sl or not KOS.exists():
        return False
    kand = []
    for d in sorted((p for p in KOS.iterdir() if p.is_dir()), reverse=True):
        if typ == "foto":
            slozky = [o for sk in (d / "tvare").iterdir() if sk.is_dir() for o in sk.iterdir()
                      if o.is_dir() and normalizuj(o.name) in (kt, k)] if (d / "tvare").is_dir() else []
        else:
            slozky = [d / slozka_vyrezu(x).relative_to(DATABAZE) / "plus" for x in dict.fromkeys((kt, k))]
        kand += [f for s in slozky if s.is_dir() for f in sorted(s.iterdir()) if f.suffix.lower() in FOTO_PRIPONY]
    kand.sort(key=lambda f: f.name != soubor)                # stabilní: jinak od nejnovějšího smazání
    f = next((f for f in kand if _stejne(_dhash_souboru(f), dhash)), None)
    if f is None:
        return False
    cil_sl.mkdir(parents=True, exist_ok=True)
    cil, i = cil_sl / f.name, 2
    while cil.exists():
        cil = cil_sl / f"{f.stem}-{i}{f.suffix}"
        i += 1
    shutil.move(str(f), str(cil))
    from .synchronizace import uz_neni_cizi
    uz_neni_cizi([_rel(cil)])                                # rozešlu ji já – kolega, od kterého byla, ji už nemá
    zrus_zapomenuti(jmeno_tehdy, dhash)
    zrus_zapomenuti(jmeno, dhash)
    if typ == "plus":
        _prepocitej_naucene(k)
    return True


def zrus_zapomenuti(jmeno, dhash):
    """Tvář, kterou správce vrátil, se smí zase převzít od kolegů."""
    from .sdileni import _stejne
    zap, k = nacti_zapomenute(), normalizuj(jmeno or "")
    zbyva = [h for h in zap.get(k, []) if not _stejne(int(h, 16), dhash)]
    if len(zbyva) != len(zap.get(k, [])):
        zap[k] = zbyva
        N.zapis_atomicky(_zapomenute_soubor(), json.dumps({a: b for a, b in zap.items() if b}, ensure_ascii=False))


def _sluc_slozky(sz, sc):
    """Fotky ze složky osoby sz přejdou do sc (stejné fotky se nezdvojí), údaje se doplní, sz jde do koše."""
    from .sdileni import _dhash_souboru, _stejne
    info_z, info_c = cti_info(sz), cti_info(sc)
    mistni = [(_dhash_souboru(f), f.name) for f in sc.iterdir() if f.suffix.lower() in FOTO_PRIPONY]
    presunute = []
    # titulní fotka zdroje (audit 2 B): po přesunu může mít jiný název (kolize) nebo je stejná jako fotka cíle
    tit_k = normalizuj(sz.name)
    tit_f = (nacti_titulni().get(tit_k) or {}).get("f")
    tit_jinde = bool(tit_f) and tit_k == normalizuj(sc.name) and (sc / tit_f).exists()   # stejný klíč – volba patří cíli
    tit_novy = None
    for f in sorted(sz.iterdir()):
        if f.suffix.lower() not in FOTO_PRIPONY:
            continue
        h = _dhash_souboru(f)
        stejna = next((n for m, n in mistni if _stejne(h, m)), None)
        if stejna:
            if f.name == tit_f:
                tit_novy = stejna
            continue
        c = sc / f.name
        i = 2
        while c.exists():
            c = sc / f"{f.stem}-{i}{f.suffix}"
            i += 1
        shutil.move(str(f), str(c))
        presunute.append((f, c))
        mistni.append((h, c.name))
        if f.name == tit_f:
            tit_novy = c.name
    zapis_info(sc, sluc_info(info_c, info_z)[0])
    _cizi_presun(presunute)
    if tit_novy and tit_novy != tit_f and not tit_jinde:
        tit = nacti_titulni()
        tit[tit_k] = {"f": tit_novy}
        N.zapis_atomicky(_titulni_soubor(), json.dumps(tit, ensure_ascii=False))
    _do_kose(sz)


def slouc_osoby(zdroj, cil):
    """Sloučí osobu „zdroj“ do osoby „cil“ (stejný člověk pod dvěma jmény):
    fotky, naučené tváře i soupisky přejdou k cíli, údaje se jen doplní, zdroj zmizí. Vrací jméno cíle."""
    from .sdileni import _dhash_souboru, _stejne
    if normalizuj(zdroj) == normalizuj(cil):
        raise Chyba(_("Vyber dvě různé osoby."))
    sz, sc = _slozka_osoby(zdroj), _slozka_osoby(cil)
    from .kody import nacti as _nk, uloz as _uk
    v_kodech = lambda j: any(normalizuj(o.get("jmeno", "")) == normalizuj(j) for zaz in _nk().values() if isinstance(zaz, dict)
                             for o in zaz.get("osoby", []))
    # trenér / hráč bez čísla je jen v kódech PM – i ten jde sloučit (2.8.4)
    v_soupisce = lambda j: any(normalizuj(x) == normalizuj(j) for kl in _kluby() for _c, x, _p in _cti_soupisku(kl)) or v_kodech(j)
    if not sz and not v_soupisce(zdroj):
        raise Chyba(_("Osobu {o} jsem v databázi nenašel.", o=zdroj))
    if not sc and not v_soupisce(cil):
        raise Chyba(_("Osobu {o} jsem v databázi nenašel.", o=cil))
    cil_jmeno = sc.name if sc else cil
    if sz:
        if not sc:
            sc = sz.parent / cil_jmeno
            sc.mkdir(parents=True, exist_ok=True)
        _sluc_slozky(sz, sc)
    # soupisky: cíl si nechá svoje, zdroj se odebere (když cíl na soupisce není, převezme místo zdroje)
    # 2.8.4: v každé soupisce zvlášť – kde cíl není, převezme místo zdroje (klub i reprezentace), jinak zdroj zmizí
    for kl in _kluby():
        hr = _cti_soupisku(kl)
        if not any(normalizuj(j) == normalizuj(zdroj) for _c, j, _p in hr):
            continue
        ma_cil = any(normalizuj(j) == normalizuj(cil_jmeno) for _c, j, _p in hr)
        nove = []
        for c, j, p in hr:
            if normalizuj(j) == normalizuj(zdroj):
                if ma_cil:
                    continue
                j, ma_cil = cil_jmeno, True
            nove.append((c, j, p))
        _zapis_soupisku(kl, nove)
    # kódy PM: záznam zdroje přejde na cíl (když ho cíl v klubu už má, zdroj zmizí) – jinak by se duplicita vrátila
    kd, zm = _nk(), False
    for zaz in kd.values():
        if not isinstance(zaz, dict):
            continue
        ma_cil = any(normalizuj(o.get("jmeno", "")) == normalizuj(cil_jmeno) for o in zaz.get("osoby", []))
        nove = []
        for o in zaz.get("osoby", []):
            if normalizuj(o.get("jmeno", "")) == normalizuj(zdroj):
                zm = True
                if ma_cil:
                    continue
                o = dict(o, jmeno=cil_jmeno)
                ma_cil = True
            nove.append(o)
        zaz["osoby"] = nove
    if zm:
        _uk(kd)
    _prejmenuj_v_naucenych(zdroj, cil_jmeno)            # naučené otisky a záznamy se spojí pod cíl
    _prejmenuj_v_importech(zdroj, cil_jmeno)
    return cil_jmeno


def hromadne(jmena, zmeny):
    """zmeny: dict jen s poli, která se mají změnit (skupina, klub, strana, popis; jazyk = jazyk funkce)."""
    povolene = {k: v for k, v in zmeny.items() if k in ("skupina", "klub", "strana", "popis")}
    if not povolene:
        raise Chyba(_("Není co změnit."))
    jazyk = zmeny.get("jazyk")
    chyby, ok = [], 0
    for j in jmena:
        try:
            uloz_osobu(j, dict(povolene, jazyk=jazyk), cast=povolene.keys())
            ok += 1
        except Chyba as e:
            chyby.append(str(e))
    return {"upraveno": ok, "chyby": chyby}


def preved_stare_funkce(jazyk):
    """Jednorázově: funkce ze starších verzí (bez jazyka) dostanou jazyk – odhadem, jinak jazyk popisků."""
    n = 0
    if not TVARE.exists():
        return 0
    for skup in TVARE.iterdir():
        if not skup.is_dir():
            continue
        for oso in skup.iterdir():
            p = oso / "osoba.txt"
            try:
                stary = (oso / "popis.txt").exists() or (p.exists() and "popis_" not in p.read_text(encoding="utf-8", errors="replace")
                                                         and any(r.split(":", 1)[1].strip() for r in p.read_text(encoding="utf-8", errors="replace").splitlines()
                                                                 if r.lower().startswith("popis:")))
                if oso.is_dir() and stary:
                    zapis_info(oso, cti_info(oso, jazyk))
                    n += 1
            except (OSError, IndexError):
                pass
    return n


def presun_funkce(jmena, z, do):
    """Funkce byla uložená pod špatným jazykem (např. anglický text jako čeština) – přesune ji.
    Když už v cílovém jazyce funkce je, nechá se a jen se smaže ta ve špatném jazyce."""
    if z not in N.JAZYKY_POPISKU or do not in N.JAZYKY_POPISKU or z == do:
        raise Chyba(_("Vyber dva různé jazyky."))
    n = 0
    for j in jmena:
        s = _slozka_osoby(j)
        if not s:
            continue
        info = cti_info(s)
        if not info["popisy"].get(z):
            continue
        hodnota = info["popisy"].pop(z)
        info["popisy"].setdefault(do, hodnota)
        zapis_info(s, info)
        n += 1
    return {"upraveno": n}


# ------------------------------------------------------------------ fotky
def fotky_osoby(jmeno):
    s = _slozka_osoby(jmeno)
    if not s:
        return []
    return [f.name for f in sorted(s.iterdir()) if f.suffix.lower() in FOTO_PRIPONY and not f.name.startswith(".")]


def cesta_fotky(jmeno, soubor):
    s = _slozka_osoby(jmeno)
    if not s:
        return None
    p = (s / soubor).resolve()
    return p if p.parent == s.resolve() and p.exists() else None


# ------------------------------------------------------------------ víc tváří na referenční fotce
import threading as _vl
_MODEL, _ZAMEK_MODELU = None, _vl.Lock()


def _model_tvari():
    global _MODEL
    with _ZAMEK_MODELU:
        if _MODEL is None:
            from .tvare import TvarovyModel
            _MODEL = TvarovyModel()
        return _MODEL


def _dekoduj(data: bytes):
    import cv2
    import numpy as np
    from .kompakt import delsi_strana
    d = delsi_strana(data)
    if d == 0:                                         # jen JPEG / PNG s čitelnou hlavičkou (bez ní nejde ohlídat velikost)
        raise Chyba(_("Fotku se nepodařilo načíst."))
    if d > 16000:                                      # ochrana paměti (obrázek-bomba); Z8 má 8256 px
        raise Chyba(_("Fotka je příliš velká."))
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise Chyba(_("Fotku se nepodařilo načíst."))
    return img


def _najdi_tvare(img):
    tv = _model_tvari().najdi(img, max_strana=1600)
    return sorted(tv, key=lambda t: t["box"][0])          # zleva doprava


def tvare_na_fotce(data: bytes = None, jmeno=None, soubor=None):
    """Obličeje na fotce (nové = data, nebo už uložené u osoby) pro výběr: [{box: [x,y,w,h] 0–1, nahled: base64 JPEG}]."""
    import base64
    import cv2
    if data is None:
        p = cesta_fotky(jmeno, soubor)
        if not p:
            raise Chyba(_("Fotku se nepodařilo načíst."))
        data = p.read_bytes()
    img = _dekoduj(data)
    H, W = img.shape[:2]
    vysledek = []
    for t in _najdi_tvare(img):
        x, y, w, h = t["box"]
        m = 0.35 * max(w, h)
        x0, y0 = max(0, int(x - m)), max(0, int(y - m))
        x1, y1 = min(W, int(x + w + m)), min(H, int(y + h + m))
        vyrez = img[y0:y1, x0:x1]
        if vyrez.size == 0:
            continue
        k = 160 / max(vyrez.shape[:2])
        if k < 1:
            vyrez = cv2.resize(vyrez, (max(1, round(vyrez.shape[1] * k)), max(1, round(vyrez.shape[0] * k))), interpolation=cv2.INTER_AREA)
        ok, b = cv2.imencode(".jpg", vyrez, [cv2.IMWRITE_JPEG_QUALITY, 85])
        vysledek.append({"box": [x / W, y / H, w / W, h / H], "nahled": base64.b64encode(b.tobytes()).decode() if ok else ""})
    return vysledek


def _orizni_na_tvar(img, box):
    """Výřez kolem vybraného obličeje; ostatní obličeje ve výřezu se zakryjí, aby na referenci zůstal jen jeden."""
    import numpy as np
    H, W = img.shape[:2]
    tvare = _najdi_tvare(img)
    if not tvare:
        raise Chyba(_("Na fotce jsem nenašel žádný obličej."))
    bx, by, bw, bh = (float(v) for v in box)
    cx, cy = (bx + bw / 2) * W, (by + bh / 2) * H

    def vzdalenost(t):
        x, y, w, h = t["box"]
        return (x + w / 2 - cx) ** 2 + (y + h / 2 - cy) ** 2
    vybrana = min(tvare, key=vzdalenost)
    x, y, w, h = vybrana["box"]
    if vzdalenost(vybrana) ** 0.5 > max(w, h):
        raise Chyba(_("Vybraný obličej už na fotce není."))
    m = 0.9 * max(w, h)
    x0, y0 = max(0, int(x - m)), max(0, int(y - m))
    x1, y1 = min(W, int(x + w + m)), min(H, int(y + h + m * 1.3))
    vyrez = img[y0:y1, x0:x1].copy()
    puvodni = vyrez.copy()
    barva = tuple(int(c) for c in np.median(vyrez.reshape(-1, 3), axis=0))
    for t in tvare:
        if t is vybrana:
            continue
        ox, oy, ow, oh = t["box"]
        r = 0.25 * max(ow, oh)
        a0, b0 = int(ox - r) - x0, int(oy - r) - y0
        a1, b1 = int(ox + ow + r) - x0, int(oy + oh + r) - y0
        a0, b0, a1, b1 = max(0, a0), max(0, b0), min(vyrez.shape[1], a1), min(vyrez.shape[0], b1)
        if a1 > a0 and b1 > b0:
            vyrez[b0:b1, a0:a1] = barva
    # vybraný obličej (s malou rezervou) vždy zůstane celý
    r = 0.08 * max(w, h)
    a0, b0 = max(0, int(x - r) - x0), max(0, int(y - r) - y0)
    a1, b1 = min(vyrez.shape[1], int(x + w + r) - x0), min(vyrez.shape[0], int(y + h + r) - y0)
    vyrez[b0:b1, a0:a1] = puvodni[b0:b1, a0:a1]
    return vyrez


def _zapis_obrazek(cesta: Path, img):
    import cv2
    pripona = ".png" if cesta.suffix.lower() == ".png" else ".jpg"
    ok, b = cv2.imencode(pripona, img, [cv2.IMWRITE_JPEG_QUALITY, 93] if pripona == ".jpg" else [])
    if not ok:
        raise Chyba(_("Fotku se nepodařilo načíst."))
    tmp = cesta.with_name(cesta.name + ".tmp")
    tmp.write_bytes(b.tobytes())
    tmp.replace(cesta)


def vyber_tvar(jmeno, soubor, box):
    """Fotka osoby s víc obličeji: nechá jen vybraný (výřez kolem něj). Jde o kopii v databázi, ne o originál."""
    p = cesta_fotky(jmeno, soubor)
    if not p:
        raise Chyba(_("Fotku se nepodařilo načíst."))
    _zapis_obrazek(p, _orizni_na_tvar(_dekoduj(p.read_bytes()), box))
    return p.name


def fotky_s_pocty(jmeno):
    from .databaze import pocty_tvari
    s = _slozka_osoby(jmeno)
    return {"fotky": fotky_osoby(jmeno), "tvari": pocty_tvari(s) if s else {}}


def _importy():
    p = DATABAZE / ".mezipamet" / "importy_fotek.json"
    try:
        return p, json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return p, {}


def stejna_fotka(jmeno, data: bytes):
    """Název fotky tváře, která už u člověka vznikla z TÉHOŽ souboru (import podle názvů dvakrát), jinak None.
    Uložená fotka bývá zmenšená / oříznutá na tvář, proto se pamatuje otisk (sha) původního souboru."""
    import hashlib
    s = _slozka_osoby(jmeno)
    if not s:
        return None
    _p, idx = _importy()
    zaz = idx.get(hashlib.sha256(data).hexdigest())
    if zaz and normalizuj(zaz[0]) == normalizuj(jmeno) and (s / zaz[1]).exists():
        return zaz[1]
    fotky = [f for f in s.iterdir() if f.is_file() and not f.name.startswith(".") and f.suffix.lower() in FOTO_PRIPONY]
    for f in fotky:
        try:
            if f.stat().st_size == len(data) and f.read_bytes() == data:
                return f.name
        except OSError:
            continue
    return _stejny_obraz(fotky, data)


# Otisk obrazu (dhash 256 bitů): tatáž fotka přeuložená / zmenšená / od kolegy se liší o pár bitů (měřeno ≤ 13),
# jiná fotka téhož člověka o víc než 100. Uložená fotka bývá výřez tváře (kompakt.zmensi) → porovnává se i výřez.
SHODA_OBRAZU = 12
SHODA_VYREZU = 24
_MODEL_IMPORTU = []


def _stejny_obraz(fotky, data: bytes):
    """2.8.2: stejná fotka, i když se při minulém importu zmenšila na výřez tváře, přišla od kolegy
    (přeuložená, menší) nebo z doby před pamětí importů. Vrátí název uložené fotky, jinak None."""
    if not fotky:
        return None
    import cv2
    import numpy as np
    from .sdileni import _dhash, _dhash_souboru, _rozmer_ok
    from . import kompakt
    if not _rozmer_ok(data):
        return None
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return None
    ulozene = []
    for f in fotky:
        try:
            ulozene.append((f, _dhash_souboru(f)))
        except Exception:
            continue
    rozdil = lambda a, b: bin(a ^ b).count("1") if a is not None and b is not None else 999
    h = _dhash(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
    for f, hf in ulozene:
        if rozdil(h, hf) <= SHODA_OBRAZU:
            return f.name
    try:                                                   # výřez tváře stejně jako při zmenšení (jen jedna tvář)
        if not _MODEL_IMPORTU:
            from .tvare import TvarovyModel
            _MODEL_IMPORTU.append(TvarovyModel())
        tvare = _MODEL_IMPORTU[0].najdi(img, max_strana=1600)
        if len(tvare) != 1:
            return None
        ok, buf = cv2.imencode(".jpg", kompakt.vyrez_tvare(img, tvare[0]["box"]), [cv2.IMWRITE_JPEG_QUALITY, 90])
        hv = _dhash(cv2.imdecode(buf, cv2.IMREAD_GRAYSCALE)) if ok else None
    except Exception:
        return None
    for f, hf in ulozene:
        if rozdil(hv, hf) <= SHODA_VYREZU:
            return f.name
    return None


def zaloz_z_importu(osoby):
    """2.8.2: hráči z „Přidat fotky podle názvů“, kteří v databázi nejsou – založí se rovnou do týmu.
    osoby: [{jmeno, klub, cislo}]. Číslo dresu je nepovinné (hráč bez čísla jde do klubu jako u trenérů);
    obsazené číslo se vynechá. Vrací ([založená jména], [{jmeno, chyba}])."""
    po_radcich, chyby = zaloz_z_importu_po_radcich(osoby)
    return [j for j in po_radcich if j], chyby


def zaloz_z_importu_po_radcich(osoby):
    """Jako zaloz_z_importu, ale výsledek pro každý řádek zvlášť (jméno nebo None) – UI tak spáruje fotku
    se založeným hráčem i když server jméno upraví („KOVALČÍK Rastislav“ → „Rastislav Kovalčík“)."""
    vysledky, chyby, v_davce = [], [], {}
    for o in list(osoby)[:500]:
        jm = " ".join(str(o.get("jmeno") or "").split())[:80]
        klub_n = str(o.get("klub") or "").strip()
        cislo = re.sub(r"\D", "", str(o.get("cislo") or ""))[:3]
        vysledek = None
        try:
            if not jm:
                raise Chyba(_("Zadej jméno."))
            if normalizuj(jm) in v_davce:                    # druhá fotka téhož nového hráče ve stejné dávce (2.8.4)
                vysledek = v_davce[normalizuj(jm)]
                continue
            klub = _najdi_klub(klub_n) if klub_n else None
            if klub_n and not klub:
                raise Chyba(_("Klub {k} neexistuje – nejdřív ho vytvoř.", k=klub_n))
            if cislo and not klub:
                chyby.append({"jmeno": jm, "upozorneni": True,
                              "chyba": _("{o}: bez týmu se číslo dresu {c} neuloží.", o=jm, c=int(cislo))})
                cislo = ""
            if klub and cislo:
                maji = next((j for c, j, _p in _cti_soupisku(klub) if c == str(int(cislo))), None)
                if maji:                                     # číslo už má jiný hráč – založí se bez čísla, uživatel se to dozví
                    chyby.append({"jmeno": jm, "upozorneni": True,
                                  "chyba": _("Číslo {c} v klubu {k} už má {o}.", c=int(cislo), k=klub, o=maji)})
                    cislo = ""
            if klub and cislo:
                j = uloz_osobu(None, {"jmeno": jm, "klub": klub, "cislo": cislo, "skupina": ""})
            else:
                from . import sporty as SP
                sk = (SP.sport_klubu(klub)[0] if klub else "") or VYCHOZI_SKUPINA
                j = uloz_osobu(None, {"jmeno": jm, "skupina": sk, "klub": ""})
                if klub:
                    _do_klubu_bez_cisla(klub, j, None, "")
            vysledek = j
            v_davce[normalizuj(jm)] = j
            if klub:
                from .kody import oznac_mistni
                oznac_mistni(klub, [j])
        except Chyba as e:
            chyby.append({"jmeno": jm, "chyba": str(e)})
        finally:
            vysledky.append(vysledek)
    return vysledky, chyby


def cisla_z_importu(osoby):
    """2.8.3: číslo dresu z názvu fotky (34_Jmeno_Prijmeni.jpg) u hráčů, kteří v databázi už jsou.
    osoby: [{jmeno, cislo}] – hráč musí být v klubu; obsazené číslo se nepřepíše (chyba). Vrací ([jména], [chyby])."""
    db = Databaze()
    zmeneno, chyby = [], []
    for x in list(osoby)[:500]:
        jm = str(x.get("jmeno") or "")
        cislo = re.sub(r"\D", "", str(x.get("cislo") or ""))[:3]
        o = db.osoba(jm)
        try:
            if not o or not cislo:
                raise Chyba(_("Osobu {o} jsem v databázi nenašel.", o=jm))
            if not o.klub:
                raise Chyba(_("{o} není v žádném klubu – číslo dresu nejde uložit.", o=o.jmeno))
            if str(o.cislo or "") == str(int(cislo)):
                continue
            uloz_osobu(o.jmeno, {"klub": o.klub, "cislo": str(int(cislo))}, cast=("klub", "cislo"))
            from .kody import oznac_mistni
            oznac_mistni(o.klub, [o.jmeno])
            zmeneno.append(o.jmeno)
        except Chyba as e:
            chyby.append({"jmeno": jm, "chyba": str(e)})
    return zmeneno, chyby


def _nazev_exportu(jmeno, cislo):
    zaklad = re.sub(r"[\\/:*?\"<>|]+", "", " ".join(str(jmeno).split())).replace(" ", "_") or "osoba"
    return f"{int(cislo)}_{zaklad}" if str(cislo or "").isdecimal() else zaklad


def export_fotek_klubu(klub):
    """2.8.3: titulní fotka tváře každého člověka klubu do export/Fotky tváří/<klub>/ jako 34_Jmeno_Prijmeni.jpg
    (bez čísla Jmeno_Prijmeni.jpg) – stejný formát, jaký umí „Přidat fotky podle názvů“. Kopie, originály zůstávají."""
    from .databaze import vyrezy_osoby
    from .pm import EXPORT
    k = _najdi_klub(str(klub or "").strip())
    if not k:
        raise Chyba(_("Klub {k} neexistuje – nejdřív ho vytvoř.", k=klub))
    cil = EXPORT / "Fotky tváří" / _cisty(k)
    cil.mkdir(parents=True, exist_ok=True)
    for f in cil.iterdir():                     # minulý export (staré číslo / jméno) – jen naše kopie v export/ (2.8.4)
        if f.is_file() and f.suffix.lower() in (".jpg", ".jpeg", ".png"):
            f.unlink(missing_ok=True)
    db, titulni = Databaze(), nacti_titulni()
    hotovo, bez_fotky, pouzite = 0, [], set()
    for kl, o in sorted(db.osoby.items(), key=lambda kv: kv[1].jmeno.casefold()):
        if o.klub != k:
            continue
        foto, vyrez = titulni_foto(kl, o, titulni)
        src = Path(o.slozka) / foto if foto else next((f for f in vyrezy_osoby(kl, "plus") if f.stem == vyrez), None) if vyrez else None
        if not src or not Path(src).is_file():
            bez_fotky.append(o.jmeno)
            continue
        nazev = _nazev_exportu(o.jmeno, o.cislo)
        i, jmeno_souboru = 2, nazev + Path(src).suffix.lower()
        while jmeno_souboru.casefold() in pouzite:
            jmeno_souboru = f"{nazev}-{i}{Path(src).suffix.lower()}"; i += 1
        pouzite.add(jmeno_souboru.casefold())
        shutil.copy2(src, cil / jmeno_souboru)
        hotovo += 1
    return {"slozka": str(cil), "pocet": hotovo, "bez_fotky": bez_fotky}


def importuj_fotku(jmeno, nazev, data: bytes, skupina=None, box=None):
    """Přidá fotku tváře k člověku, pokud ji už nemá (POST /api/sprava op=pridej_fotku)."""
    import cv2
    import numpy as np
    try:                                          # 2.8.4: poškozený / useknutý soubor se neuloží jako fotka tváře
        ok = cv2.imdecode(np.frombuffer(bytes(data[:60_000_000]), np.uint8), cv2.IMREAD_REDUCED_GRAYSCALE_8) is not None
    except Exception:
        ok = False
    if not ok:
        raise Chyba(_("Fotku se nepodařilo načíst."))
    uz = None if box else stejna_fotka(jmeno, data)
    if uz:
        return {"soubor": uz, "stejna": True}
    r = {"soubor": pridej_fotku(jmeno, nazev, data, skupina, box=box)}
    if not box:
        zapamatuj_import(jmeno, data, r["soubor"])
    return r


def _prejmenuj_v_importech(stare, nove):
    """Paměť importů fotek po přejmenování / sloučení (2.8.4)."""
    p, idx = _importy()
    zm = False
    for v in idx.values():
        if isinstance(v, list) and v and normalizuj(v[0]) == normalizuj(stare):
            v[0], zm = nove, True
    if zm:
        try:
            N.zapis_atomicky(p, json.dumps(idx, ensure_ascii=False))
        except Exception:
            pass


def zapamatuj_import(jmeno, data: bytes, soubor):
    import hashlib
    p, idx = _importy()
    idx[hashlib.sha256(data).hexdigest()] = [jmeno, soubor]
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        N.zapis_atomicky(p, json.dumps(idx, ensure_ascii=False))
    except Exception:
        pass


def pridej_fotku(jmeno, nazev, data: bytes, skupina=None, box=None):
    s = _slozka_osoby(jmeno)
    if not s:
        s = TVARE / (_cisty(skupina or "") or VYCHOZI_SKUPINA) / _cisty(jmeno)
        s.mkdir(parents=True, exist_ok=True)
        zapis_info(s, prazdne_info())
    puv = Path(str(nazev or "")).name
    # audit 2 B: dlouhý název (import podle názvů souborů) – zkrátit jen jméno, ne příponu (jinak „jen JPG a PNG“)
    nazev = (_cisty(Path(puv).stem)[:80] + Path(puv).suffix.lower()) if Path(puv).suffix else _cisty(puv)
    nazev = nazev if Path(nazev).stem else "foto.jpg"
    if Path(nazev).suffix.lower() not in FOTO_PRIPONY:
        raise Chyba(_("Podporované jsou fotky JPG a PNG."))
    cil = s / nazev
    i = 2
    while cil.exists():
        cil = s / f"{Path(nazev).stem}-{i}{Path(nazev).suffix}"
        i += 1
    if box:                                              # víc obličejů – uloží se jen výřez s vybraným
        img = _orizni_na_tvar(_dekoduj(data), box)
        if cil.suffix.lower() not in (".jpg", ".jpeg", ".png"):
            cil = cil.with_suffix(".jpg")
        _zapis_obrazek(cil, img)
    else:
        cil.write_bytes(data)
    from .nastaveni import nacti_nastaveni
    from . import kompakt
    if str(nacti_nastaveni()["ZMENSOVAT_FOTKY"]).lower() in ("ano", "a", "yes", "1", "true") and kompakt.potrebuje_zmensit(cil):
        cil = kompakt.zmensi(cil)
    return cil.name


def smaz_fotku(jmeno, soubor):
    p = cesta_fotky(jmeno, soubor)
    if p:
        _do_kose(p)


# ------------------------------------------------------------------ skupiny
def _najdi_skupinu(nazev):
    from .kody import klic_nazvu
    k = klic_nazvu(nazev)
    if TVARE.exists():
        presne = next((p.name for p in TVARE.iterdir() if p.is_dir() and p.name == nazev), None)
        if presne:
            return presne
        for p in sorted(TVARE.iterdir()):
            if p.is_dir() and not p.name.startswith(".") and klic_nazvu(p.name) == k:
                return p.name
    return None


def vytvor_skupinu(nazev, typ=""):
    n = _cisty(nazev)
    if not n:
        raise Chyba(_("Zadej název skupiny."))
    n = _najdi_skupinu(n) or n                 # „politici“ = existující „Politici“
    (TVARE / n).mkdir(parents=True, exist_ok=True)
    if typ:
        nastav_typ_skupiny(n, typ)
    return n


def nastav_typ_skupiny(skupina, typ):
    from . import sporty as SP
    sk = _najdi_skupinu(skupina)
    if not sk or typ not in SP.TYPY:
        raise Chyba(_("Skupina neexistuje."))
    SP.nastav_typ(sk, typ)


def nastav_sport_klubu(klub, sport):
    from . import sporty as SP
    k = _najdi_klub(klub)
    if not k:
        raise Chyba(_("Klub neexistuje."))
    sk = (_najdi_skupinu(sport) or _cisty(sport)) if sport else ""
    if sk and not (TVARE / sk).is_dir():
        (TVARE / sk).mkdir(parents=True, exist_ok=True)
    if sk and not SP.je_sport(sk):
        SP.nastav_typ(sk, SP.TYM)                # skupina vybraná jako sport klubu je sport
    SP.nastav_sport_klubu(k, sk)


def _jmeno_uvnitr(koren: Path, nazev, pripona=""):
    """Cesta k položce přímo uvnitř kořene (skupina, soupiska). Jméno s / \\ .. nebo úvodní tečkou se odmítne –
    jinak by šlo přejmenovat / smazat cokoli mimo databázi."""
    n = str(nazev or "")
    if not n or any(c in n for c in "/\\\0") or n.startswith(".") or n != n.strip():
        raise Chyba(_("Neplatný název."))
    p = koren / f"{n}{pripona}"
    if p.resolve().parent != koren.resolve():
        raise Chyba(_("Neplatný název."))
    return p


def prejmenuj_skupinu(stary, novy):
    n = _cisty(novy)
    src, cil = _jmeno_uvnitr(TVARE, stary), TVARE / n
    if not n or not src.is_dir():
        raise Chyba(_("Skupina neexistuje nebo chybí nový název."))
    from .kody import klic_nazvu
    jine = [x.name for x in TVARE.iterdir() if x.is_dir() and x.name != stary and klic_nazvu(x.name) == klic_nazvu(n)
            and not x.name.endswith(".presun")]
    existujici = (n if n in jine else jine[0]) if jine else None
    if existujici:
        # sloučení skupin (i „Politici“ + „politici“); stejný člověk v obou = fotky se spojí
        n, cil = existujici, TVARE / existujici
        for oso in list(src.iterdir()):
            if not oso.is_dir():
                continue
            shoda = next((x for x in cil.iterdir() if x.is_dir() and normalizuj(x.name) == normalizuj(oso.name)), None)
            if shoda:
                _sluc_slozky(oso, shoda)
            else:
                shutil.move(str(oso), str(cil / oso.name))
                _cizi_presun([(oso, cil / oso.name)])
        _do_kose(src)
    else:
        tmp = src.with_name(src.name + ".presun")
        src.rename(tmp)
        tmp.rename(cil)
        _cizi_presun([(src, cil)])
    _prepis_skupiny_v_akcich(stary, n)
    from . import sporty as SP
    SP.prejmenuj_skupinu(stary, n)
    return n


def smaz_skupinu(nazev, presunout_do=None):
    src = _jmeno_uvnitr(TVARE, nazev)
    if not src.is_dir():
        raise Chyba(_("Skupina neexistuje."))
    lide = [p for p in src.iterdir() if p.is_dir()]
    if presunout_do:
        cil = TVARE / (_najdi_skupinu(presunout_do) or _cisty(presunout_do))
        cil.mkdir(parents=True, exist_ok=True)
        for oso in lide:
            shoda = next((x for x in cil.iterdir() if x.is_dir() and normalizuj(x.name) == normalizuj(oso.name)), None)
            if shoda:
                _sluc_slozky(oso, shoda)
            else:
                shutil.move(str(oso), str(cil / oso.name))
                _cizi_presun([(oso, cil / oso.name)])
        # akce a šablony čekají přesunuté lidi v nové skupině (audit 2) – přepisuje se níž spolu se sporty
        # (audit 8 R: dřív dvakrát po sobě – každé volání čte a přepisuje všechny akce i šablony)
    else:
        for oso in lide:
            _odeber_ze_soupisek(oso.name)
            _smaz_z_naucenych(oso.name)
        _odeber_z_kodu([oso.name for oso in lide])        # 2.8.4: i z kódů PM, jinak by se vrátili
        _po_smazani([oso.name for oso in lide])           # audit 2 B: titulní fotky a záznamy Kontroly
    _do_kose(src)
    from . import sporty as SP
    if presunout_do:
        # audit 2 B: lidé jsou teď ve skupině cil – akce a sport klubů, které čekaly smazanou skupinu, čekají cíl
        # (jinak by akce své lidi „nečekala“ a poznávala je jen při velmi jisté shodě)
        _prepis_skupiny_v_akcich(nazev, cil.name)
        SP.prejmenuj_skupinu(nazev, cil.name)
    else:
        SP.smaz_skupinu(nazev)


def _prepis_skupiny_v_akcich(stary, novy):
    for p in N.seznam_akci():
        a = N.nacti_akci(p)
        if any(normalizuj(s) == normalizuj(stary) for s in a.skupiny):
            a.skupiny = [novy if normalizuj(s) == normalizuj(stary) else s for s in a.skupiny]
            N.uloz_akci(a, p)
    try:                                       # i v mých šablonách a v rozpracovaném popisku (audit 2)
        from . import sablony as SB
        SB.prepis_nazev("skupiny", stary, novy)
    except Exception:
        pass


# ------------------------------------------------------------------ kluby
def vytvor_klub(nazev, sport=""):
    n = _cisty(nazev)
    if not n:
        raise Chyba(_("Zadej název klubu."))
    if _najdi_klub(n):
        raise Chyba(_("Klub {k} už existuje.", k=n))
    _zapis_soupisku(n, [])
    if sport:
        nastav_sport_klubu(n, sport)
    return n


def sluc_kluby(zdroj, cil):
    """Klub „zdroj“ přejde do „cil“: hráči se doplní (při stejném čísle platí cíl), zkratka, kódy z PM
    a týmy v popiscích se převedou, zdroj zmizí."""
    from .kody import nacti as nacti_kody, uloz as uloz_kody, _prejmenuj_klub_v_akcich
    from .pm import nacti_zkratky, uloz_zkratky
    if zdroj == cil:
        return cil
    radky, jmena, bez_mista = {}, set(), []
    for c, j, p in _cti_soupisku(cil):
        radky[c] = (j, p); jmena.add(normalizuj(j))
    for c, j, p in _cti_soupisku(zdroj):
        if normalizuj(j) in jmena:
            continue
        if c in radky:
            bez_mista.append((j, p))          # číslo už má hráč cíle – zdrojový hráč zůstane v klubu bez čísla
            continue
        radky[c] = (j, p); jmena.add(normalizuj(j))
    (SOUPISKY / f"{zdroj}.csv").unlink(missing_ok=True)
    _zapis_soupisku(cil, [(c, j, p) for c, (j, p) in radky.items()])
    z = nacti_zkratky()
    if zdroj in z:
        if not z.get(cil):
            z[cil] = z[zdroj]
        z.pop(zdroj)
        uloz_zkratky(z)
    kd = nacti_kody()
    zmena_kd = bool(bez_mista) or zdroj in kd
    if bez_mista:
        moje = kd.setdefault(zdroj, {"pripona": "", "osoby": []})
        zname = {normalizuj(o.get("jmeno", "")) for o in moje.get("osoby", [])}
        moje["osoby"] += [{"kod": "", "cislo": "", "jmeno": j, "post": p, "pm": ""} for j, p in bez_mista
                          if normalizuj(j) not in zname]
    if zdroj in kd:
        moje = kd.setdefault(cil, {"pripona": kd[zdroj].get("pripona", ""), "osoby": []})
        zname = {normalizuj(o.get("jmeno", "")) for o in moje.get("osoby", [])}
        moje["osoby"] += [o for o in kd[zdroj].get("osoby", []) if normalizuj(o.get("jmeno", "")) not in zname]
        kd.pop(zdroj)
    if zmena_kd:
        uloz_kody(kd)
    _klub_v_mistnich(zdroj, cil)
    _prejmenuj_klub_v_akcich(zdroj, cil)
    from . import sporty as SP
    SP.prejmenuj_klub(zdroj, cil, sloucit=True)      # cíl si nechá svůj sport, jinak převezme sport zdroje
    return cil


def prejmenuj_klub(stary, novy):
    n = _cisty(novy)
    src = _jmeno_uvnitr(SOUPISKY, stary, ".csv")
    if not n or not src.exists():
        raise Chyba(_("Klub neexistuje nebo chybí nový název."))
    from .kody import klic_nazvu
    jine = [k for k in _kluby() if k != stary and klic_nazvu(k) == klic_nazvu(n)]
    if jine:
        cil = n if n in jine else jine[0]
        return sluc_kluby(stary, cil)          # stejný název (i jinými písmeny / bez diakritiky) = sloučení
    tmp = SOUPISKY / f"{stary}.presun.tmp"
    src.rename(tmp)                            # i jen změna velkých písmen na macOS
    tmp.rename(SOUPISKY / f"{n}.csv")
    au = autori_klubu()                        # autor klubu jde s ním
    if normalizuj(stary) in au and normalizuj(stary) != normalizuj(n):
        au[normalizuj(n)] = au.pop(normalizuj(stary))
        try:
            N.zapis_atomicky(_soubor_autoru(), json.dumps(au, ensure_ascii=False))
        except Exception:
            pass
    from .kody import nacti as nacti_kody, uloz as uloz_kody
    kd = nacti_kody()
    if stary in kd and stary != n:
        kd[n] = kd.pop(stary)
        uloz_kody(kd)
    from .pm import nacti_zkratky, uloz_zkratky
    z = nacti_zkratky()
    if stary in z:
        z[n] = z.pop(stary)
        uloz_zkratky(z)
    _klub_v_mistnich(stary, n)
    from .kody import _prejmenuj_klub_v_akcich
    _prejmenuj_klub_v_akcich(stary, n)         # akce + naučené barvy dresů + šablony a koncept (audit 2)
    from . import sporty as SP
    SP.prejmenuj_klub(stary, n)
    return n


def smaz_klub(nazev, i_hrace=False):
    src = _jmeno_uvnitr(SOUPISKY, nazev, ".csv")
    if not src.exists():
        raise Chyba(_("Klub neexistuje."))
    hraci = [j for _, j, _ in _cti_soupisku(nazev)]
    _do_kose(src)
    from . import sporty as SP
    SP.smaz_klub(nazev)
    # 2.8.4: i kódy PM a zkratka klubu – jinak by lidé dál měli smazaný klub (a znovu založený klub je převzal)
    from .kody import nacti as _nk, uloz as _uk
    from .pm import nacti_zkratky, uloz_zkratky
    kd = _nk()
    zaz = kd.pop(nazev, None) or {}
    bez_cisla = [o["jmeno"] for o in zaz.get("osoby", []) if isinstance(o, dict) and o.get("jmeno")]
    _uk(kd)
    zk = nacti_zkratky()
    if zk.pop(nazev, None) is not None:
        uloz_zkratky(zk)
    _odeber_klub_z_akci(nazev)                 # audit 7 P: i z týmů akcí, šablon a rozpracovaného popisku
    smazani = []
    if i_hrace:
        smazani = list(dict.fromkeys(hraci + bez_cisla))
        smaz_osoby(smazani)
    return smazani


def _odeber_klub_z_akci(nazev):
    """Smazaný klub v týmu akce zabíral jedno ze dvou míst pro tým zápasu a Upravit popisek ho nabízel dál."""
    for p in N.seznam_akci():
        try:
            a = N.nacti_akci(p)
        except Exception:
            continue
        if any(normalizuj(k) == normalizuj(nazev) for k, _b in a.tymy):
            a.tymy = [(k, b) for k, b in a.tymy if normalizuj(k) != normalizuj(nazev)]
            N.uloz_akci(a, p)
    try:
        from . import sablony as SB
        SB.odeber_nazev("tymy", nazev)
    except Exception:
        pass


def _klub_v_mistnich(stary, novy):
    """Audit 7 P: moje místní změny hráčů (.mistni_zmeny.json) a archiv bývalých hráčů (.byvali.json) jsou podle
    názvu klubu – po přejmenování / sloučení klubu platí pod novým názvem (jinak by stará oprava čísla od kolegy
    přepsala moji novější změnu a vracející se hráč by nedostal zpět funkci a text pro PM)."""
    if not stary or not novy or stary == novy:
        return
    from .kody import MISTNI
    for soubor, spoj in ((MISTNI, lambda a, b: {k: max(str(a.get(k, "")), str(b.get(k, ""))) for k in set(a) | set(b)}),
                         (_byvali_soubor(), lambda a, b: list(b) + [x for x in a if isinstance(x, dict) and
                                                                    normalizuj(x.get("jmeno", "")) not in
                                                                    {normalizuj(y.get("jmeno", "")) for y in b if isinstance(y, dict)}])):
        try:
            d = json.loads(soubor.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(d, dict) or stary not in d:
            continue
        z = d.pop(stary)
        prazdne = {} if isinstance(z, dict) else []
        d[novy] = spoj(z, d[novy]) if novy in d and type(d[novy]) is type(z) else z
        if d[novy] == prazdne:
            d.pop(novy)
        N.zapis_atomicky(soubor, json.dumps(d, ensure_ascii=False))


def _osoba_v_mistnich(ks, kn, nove_jmeno):
    """Audit 7 P: totéž pro přejmenovanou / sloučenou osobu (klíč osoby v .mistni_zmeny.json, jméno v .byvali.json)."""
    from .kody import MISTNI
    try:
        d = json.loads(MISTNI.read_text(encoding="utf-8"))
        if isinstance(d, dict) and any(isinstance(v, dict) and ks in v for v in d.values()):
            for v in d.values():
                if isinstance(v, dict) and ks in v:
                    kdy = v.pop(ks)
                    v[kn] = max(str(kdy), str(v.get(kn, "")))
            N.zapis_atomicky(MISTNI, json.dumps(d, ensure_ascii=False))
    except (OSError, ValueError):
        pass
    try:
        d = json.loads(_byvali_soubor().read_text(encoding="utf-8"))
        zmena = False
        for kl, sez in (d.items() if isinstance(d, dict) else []):
            for b in sez if isinstance(sez, list) else []:
                if isinstance(b, dict) and normalizuj(b.get("jmeno", "")) == ks:
                    b["jmeno"], zmena = nove_jmeno, True
        if zmena:
            N.zapis_atomicky(_byvali_soubor(), json.dumps(d, ensure_ascii=False))
    except (OSError, ValueError):
        pass


# ------------------------------------------------------------------ strany
def prejmenuj_stranu(stara, nova):
    return _pro_stranu(stara, lambda: nova.strip())


def smaz_stranu(stara):
    return _pro_stranu(stara, lambda: "")


def _vsechny_strany():
    out = {}
    if TVARE.exists():
        for skup in TVARE.iterdir():
            if skup.is_dir():
                for oso in skup.iterdir():
                    if oso.is_dir():
                        st = cti_info(oso)["strana"]
                        if st:
                            out[st] = out.get(st, 0) + 1
    return out


def _najdi_stranu(nazev):
    from .kody import klic_nazvu
    k = klic_nazvu(nazev)
    kand = [(n, c) for n, c in _vsechny_strany().items() if klic_nazvu(n) == k]
    return max(kand, key=lambda nc: nc[1])[0] if kand else None


def _sjednot_osoby_z_kodu():
    """Lidé pojmenovaní ve verzích ≤ 1.8.2 celým textem kódu („brankář Jan Novák z Domácích“) se spojí
    s čistým jménem („Jan Novák“), které už program zná ze soupisky."""
    from .databaze import Databaze
    from .kody import rozeber_text
    db = Databaze()
    zmeny = []
    for k, o in list(db.osoby.items()):
        cisty, post, pripona = rozeber_text(o.jmeno)
        if not (post or pripona) or normalizuj(cisty) == k or len(cisty.split()) < 2:
            continue
        cil = db.osoby.get(normalizuj(cisty))
        if cil is None or cil is o:
            continue
        try:
            slouc_osoby(o.jmeno, cil.jmeno)
            zmeny.append(f"{o.jmeno} → {cil.jmeno}")
        except Chyba:
            pass
    # jen naučené tváře (bez složky a soupisky)
    for mid in _modely_galerii():
        g = nacti_naucene(mid)
        for k in list(g):
            jm = g[k].get("jmeno") or k
            cisty, post, pripona = rozeber_text(jm)
            if (post or pripona) and normalizuj(cisty) != normalizuj(jm) and normalizuj(cisty) in db.osoby:
                _prejmenuj_v_naucenych(jm, db.osoby[normalizuj(cisty)].jmeno)
                zmeny.append(f"{jm} → {cisty}")
    return zmeny


_ID_VYREZU = __import__("re").compile(r"^[0-9a-f]{16}$")


def naucene_osoby(jmeno):
    """Tváře, které se program u člověka naučil sám (z Kontroly a z hotových fotek) – výřezy 112×112.
    plus = „tohle je on“, minus = „tohle NENÍ on“ (omyly, které už neudělá)."""
    from .databaze import vyrezy_osoby
    k = normalizuj(jmeno)
    g = nacti_naucene().get(k, {})
    return {"plus": [f.stem for f in vyrezy_osoby(k, "plus")], "minus": [f.stem for f in vyrezy_osoby(k, "minus")],
            "otisku": len(g.get("plus", [])), "otisku_minus": len(g.get("minus", []))}


def cesta_vyrezu(jmeno, typ, vid):
    from .databaze import slozka_vyrezu
    if typ not in ("plus", "minus") or not _ID_VYREZU.match(str(vid)):
        return None
    p = slozka_vyrezu(normalizuj(jmeno)) / typ / f"{vid}.jpg"
    return p if p.is_file() else None


def zapomen_vyrez(jmeno, typ, vid):
    """Smaže naučenou tvář (výřez i její otisk) – když se program naučil omylem někoho jiného.
    Otisky osoby se pak přepočítají přesně podle zbylých výřezů (nic „neviditelného“ nezůstane)."""
    p = cesta_vyrezu(jmeno, typ, vid)
    if not p:
        raise Chyba(_("Naučená tvář nenalezena."))
    k = normalizuj(jmeno)
    try:                                   # zapamatovat: stejná tvář se nesmí vrátit ze sdílení / importu
        from .sdileni import _dhash_souboru
        h = _dhash_souboru(p)
        if h is not None:
            zap = nacti_zapomenute()
            zap.setdefault(k, [])
            if format(h, "x") not in zap[k]:
                zap[k].append(format(h, "x"))
            _zapomenute_soubor().write_text(json.dumps(zap, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    if typ == "minus":
        zrus_omyl_vyrez(k, p)
        p.unlink(missing_ok=True)
    else:
        _do_kose(p)                        # do koše, ať jde správcovo „Vrátit u všech“ splnit (2.9.2)
    _prepocitej_naucene(k)
    return naucene_osoby(jmeno)


def _zapomenute_soubor():
    from .nastaveni import NAUCENE
    return NAUCENE / "zapomenute.json"


def _nfc_klice(d, spoj=lambda a, b: a + b if isinstance(a, list) and isinstance(b, list) else a):
    """2.8.4: klíče osob uložené staršími verzemi s rozloženou diakritikou (NFD) → stejný klíč jako normalizuj()."""
    if all(normalizuj(k) == k for k in d):
        return d
    out = {}
    for k, v in d.items():
        nk = normalizuj(k)
        out[nk] = spoj(out[nk], v) if nk in out else v
    return out


def nacti_zapomenute():
    """{klíč osoby: [dhash výřezu]} – naučené tváře, které fotograf zapomněl (Zapomenout)."""
    try:
        d = json.loads(_zapomenute_soubor().read_text(encoding="utf-8"))
        return _nfc_klice(d) if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


# ---- zrušené omyly („Není to on“, které fotograf vzal zpět)
MAX_ZRUSENYCH_OMYLU = 300                      # na osobu


def _zrusene_omyly_soubor():
    from .nastaveni import NAUCENE
    return NAUCENE / "zrusene_omyly.json"


def _spoj_omyly(a, b):
    return {h: bool(a.get(h)) or bool(b.get(h)) for h in {**a, **b}}


def nacti_zrusene_omyly():
    """{klíč osoby: {dhash výřezu: True = byl to můj omyl, False = převzatý od kolegy}}."""
    try:
        d = json.loads(_zrusene_omyly_soubor().read_text(encoding="utf-8"))
        return _nfc_klice({k: v for k, v in d.items() if isinstance(v, dict)}, _spoj_omyly) if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _uloz_zrusene_omyly(d):
    from .nastaveni import zapis_atomicky
    try:
        zapis_atomicky(_zrusene_omyly_soubor(), json.dumps({k: v for k, v in d.items() if v}, ensure_ascii=False))
    except OSError:
        pass


def zrus_omyl_vyrez(klic, f):
    """Smaže zapamatované „Není to on“ (výřez f) a zapamatuje si to: ze sdílení se nevrátí, a když byl omyl můj,
    zruší se i u kolegů, kteří si ho převzali (seznam jde s mými daty)."""
    from .sdileni import _dhash_souboru
    f = Path(f)
    h = _dhash_souboru(f)
    muj = _rel(f) not in _cizi_soubory()
    f.unlink(missing_ok=True)
    try:                                       # smazaný soubor už není „od kolegy“ – příští „Není to on“ je moje
        from .synchronizace import _cizi_orez
        if not muj:
            _cizi_orez()
    except Exception:  # noqa: BLE001 – jen evidence, uklidí se i při synchronizaci
        pass
    if h is None:
        return
    d = nacti_zrusene_omyly()
    v = d.setdefault(klic, {})
    hx = format(h, "x")
    v[hx] = muj or bool(v.pop(hx, False))
    d[klic] = dict(list(v.items())[-MAX_ZRUSENYCH_OMYLU:])
    _uloz_zrusene_omyly(d)


def plati_omyl(klic, f):
    """Nové „Není to on“ (výřez f): dřívější zrušení stejné tváře už neplatí."""
    d = nacti_zrusene_omyly()
    if klic not in d:
        return
    from .sdileni import _dhash_souboru, _stejne
    h = _dhash_souboru(f)
    zbyva = {x: v for x, v in d[klic].items() if not _stejne(int(x, 16), h)}
    if zbyva != d[klic]:
        d[klic] = zbyva
        _uloz_zrusene_omyly(d)


def slozky_osoby(jmeno):
    """Všechny složky se stejným jménem (stejný člověk ve dvou skupinách – měl by být jen v jedné)."""
    k = normalizuj(jmeno)
    out = []
    if TVARE.exists():
        for skup in sorted(TVARE.iterdir()):
            if skup.is_dir() and not skup.name.startswith("."):
                out += [o for o in sorted(skup.iterdir()) if o.is_dir() and normalizuj(o.name) == k]
    return out


def sjednot_slozky_osob():
    """Při startu: jeden člověk = jedna složka. Když je stejné jméno ve dvou skupinách (starší verze,
    změna skupiny, sdílení), fotky se přesunou do jedné složky – jinak Databáze ukazuje jiný počet
    fotek, než je vidět v okně osoby, a změny (přestup, skupina) se týkají jen části fotek."""
    if not TVARE.exists():
        return []
    podle = {}
    for skup in sorted(TVARE.iterdir()):
        if skup.is_dir() and not skup.name.startswith("."):
            for o in sorted(skup.iterdir()):
                if o.is_dir() and not o.name.startswith(".") and not o.name.endswith(".presun"):
                    podle.setdefault(normalizuj(o.name), []).append(o)
    dvojice = {k: v for k, v in podle.items() if len(v) > 1}
    if not dvojice:
        return []
    from .databaze import Databaze
    from . import sporty as SP
    db = Databaze()
    zmeny = []
    for k, slozky in dvojice.items():
        o = db.osoby.get(k)
        sport = SP.sport_klubu(o.klub, db)[0] if o and o.klub else ""
        fotek = lambda d: sum(1 for f in d.iterdir() if f.suffix.lower() in FOTO_PRIPONY)
        cil = next((d for d in slozky if sport and normalizuj(d.parent.name) == normalizuj(sport)), None) \
            or max(slozky, key=lambda d: (fotek(d), (d / "osoba.txt").exists()))
        info = cti_info(cil)
        for d in slozky:
            if d == cil:
                continue
            jine = cti_info(d)
            for pole in ("popisy", "jmena"):
                for jaz, v in (jine.get(pole) or {}).items():
                    if v and not info[pole].get(jaz):
                        info[pole][jaz] = v
            if jine.get("strana") and not info.get("strana"):
                info["strana"] = jine["strana"]
            presunuto = 0
            import hashlib
            otisky = {hashlib.sha1(x.read_bytes(), usedforsecurity=False).hexdigest()
                      for x in cil.iterdir() if x.is_file() and x.suffix.lower() in FOTO_PRIPONY}
            for f in sorted(d.iterdir()):
                if not f.is_file() or f.suffix.lower() not in FOTO_PRIPONY:
                    continue
                h = hashlib.sha1(f.read_bytes(), usedforsecurity=False).hexdigest()
                if h in otisky:                      # stejná fotka už v cílové složce je (i pod jiným názvem)
                    f.unlink()
                    continue
                otisky.add(h)
                c = cil / f.name
                if c.exists():
                    i = 2
                    while c.exists():
                        c = cil / f"{f.stem}-{i}{f.suffix}"
                        i += 1
                shutil.move(str(f), str(c))
                _cizi_presun([(f, c)])
                presunuto += 1
            zbytek = [f for f in d.iterdir() if f.name not in ("osoba.txt", "popis.txt", ".DS_Store")]
            if not zbytek:
                shutil.rmtree(d, ignore_errors=True)
                if d.parent.exists() and not any(d.parent.iterdir()):
                    d.parent.rmdir()
            zmeny.append(f"{cil.name}: {d.parent.name} -> {cil.parent.name} ({presunuto} fotek)")
        zapis_info(cil, info)
    return zmeny


def dokonci_presuny():
    """Při startu (audit 2 B): přejmenování přerušené pádem / vynuceným ukončením programu nechalo složku
    „Jméno.presun“ (Databáze ji ukazovala jako osobu / skupinu s tímto názvem) nebo soupisku „Klub.presun.tmp“
    (klub zmizel). Vrátí se pod původní název – přejmenování se ještě nikam nezapsalo."""
    zmeny = []
    if TVARE.exists():
        for p in sorted(TVARE.iterdir()):
            if p.is_dir() and p.name.endswith(".presun") and len(p.name) > len(".presun"):
                cil = p.with_name(p.name[:-len(".presun")])
                if not cil.exists():
                    p.rename(cil)
                    zmeny.append(cil.name)
        for skup in sorted(TVARE.iterdir()):
            if not skup.is_dir() or skup.name.endswith(".presun"):
                continue
            for o in sorted(skup.iterdir()):
                if o.is_dir() and o.name.endswith(".presun") and len(o.name) > len(".presun"):
                    cil = o.with_name(o.name[:-len(".presun")])
                    if cil.exists():
                        _sluc_slozky(o, cil)
                    else:
                        o.rename(cil)
                    zmeny.append(f"{skup.name}/{cil.name}")
    if SOUPISKY.exists():
        for p in sorted(SOUPISKY.glob("*.presun.tmp")):
            cil = SOUPISKY / (p.name[:-len(".presun.tmp")] + ".csv")
            if p.name[:-len(".presun.tmp")] and not cil.exists():
                p.rename(cil)
                zmeny.append(cil.name)
    return zmeny


def sjednot_nazvy():
    """Při startu: kluby, skupiny a strany, které se liší jen velikostí písmen / diakritikou / mezerami,
    spojí do jednoho (vybere zápis s diakritikou a velkými písmeny, u stran ten nejčastější)."""
    from .kody import klic_nazvu, sluc_duplicitni_kluby, _lepsi_nazev
    zmeny = sluc_duplicitni_kluby()
    zmeny += _sjednot_osoby_z_kodu()
    if TVARE.exists():
        podle = {}
        for p_ in sorted(TVARE.iterdir()):
            if p_.is_dir() and not p_.name.startswith("."):
                podle.setdefault(klic_nazvu(p_.name), []).append(p_.name)
        for nazvy in podle.values():
            if len(nazvy) > 1:
                lidi = lambda n: sum(1 for x in (TVARE / n).iterdir() if x.is_dir())
                cil = nazvy[0]
                for n in nazvy[1:]:
                    cil = n if lidi(n) > lidi(cil) else (cil if lidi(cil) > lidi(n) else _lepsi_nazev(cil, n))
                for n in nazvy:
                    if n != cil:
                        prejmenuj_skupinu(n, cil)
                        zmeny.append(f"{n} → {cil}")
    podle = {}
    for n, c in _vsechny_strany().items():
        podle.setdefault(klic_nazvu(n), []).append((n, c))
    for var in podle.values():
        if len(var) > 1:
            cil = max(var, key=lambda nc: (nc[1], sum(ch.isupper() for ch in nc[0])))[0]
            for n, _c in var:
                if n != cil:
                    _pro_stranu(n, lambda: cil, presne=True)
                    zmeny.append(f"{n} → {cil}")
    return zmeny


def _pro_stranu(stara, nova, presne=False):
    from .kody import klic_nazvu
    n = 0
    if TVARE.exists():
        for skup in TVARE.iterdir():
            if not skup.is_dir():
                continue
            for oso in skup.iterdir():
                if oso.is_dir():
                    info = cti_info(oso)
                    if (info["strana"] == stara) if presne else (klic_nazvu(info["strana"]) == klic_nazvu(stara)):
                        info["strana"] = nova()
                        zapis_info(oso, info)
                        n += 1
    return n


# ------------------------------------------------------------------ titulní fotka osoby (náhled v Databázi, 2.5.0)
def _titulni_soubor():
    return DATABAZE / ".titulni.json"


def nacti_titulni():
    try:
        d = json.loads(_titulni_soubor().read_text(encoding="utf-8"))
        return _nfc_klice(d) if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _titulni_prejmenuj(stara: Path, nova: Path):
    """Fotka osoby dostala jiný název (zmenšení .png → .jpg, sloučení s kolizí názvu) – titulní volba jde s ní."""
    stara, nova = Path(stara), Path(nova)
    k = normalizuj(nova.parent.name)
    tit = nacti_titulni()
    if (tit.get(normalizuj(stara.parent.name)) or {}).get("f") == stara.name:
        tit.pop(normalizuj(stara.parent.name), None)
        tit[k] = {"f": nova.name}
        N.zapis_atomicky(_titulni_soubor(), json.dumps(tit, ensure_ascii=False))


def _pocet_vyrezu(klic, typ):
    """Počet naučených výřezů – None, když osoba žádnou složku výřezů nemá (starší naučení jen v otiscích)."""
    from .databaze import slozka_vyrezu
    d = slozka_vyrezu(klic) / typ
    if not d.parent.exists():
        return None
    return len(list(d.glob("*.jpg"))) if d.exists() else 0


def titulni_foto(klic, o, titulni=None, ma_vyrezy=True):
    """-> (soubor fotky tváře, id naučeného výřezu): vybraná titulní, jinak první fotka tváře, jinak první naučená tvář.
    ma_vyrezy=False: volající ví, že osoba složku výřezů nemá (prehled)."""
    from .databaze import vyrezy_osoby
    volba = (titulni if titulni is not None else nacti_titulni()).get(klic) or {}
    sl = Path(o.slozka) if o.slozka else None
    vlastni = [Path(f).name for f in o.reference if sl is not None and Path(f).parent == sl]
    if volba.get("f") in vlastni:
        return volba["f"], ""
    plus = [f.stem for f in vyrezy_osoby(klic, "plus")] if ma_vyrezy else []
    if volba.get("v") in plus:
        return "", volba["v"]
    if vlastni:
        return vlastni[0], ""
    return "", (plus[0] if plus else "")


def nastav_titulni(jmeno, soubor="", vyrez=""):
    db = Databaze()
    o = db.osoba(jmeno)
    if not o:
        raise Chyba(_("Osoba neexistuje."))
    k = normalizuj(o.jmeno)
    d = nacti_titulni()
    if soubor:
        if not cesta_fotky(o.jmeno, soubor):
            raise Chyba(_("Fotka nenalezena."))
        d[k] = {"f": Path(soubor).name}
    elif vyrez:
        if not cesta_vyrezu(o.jmeno, "plus", vyrez):
            raise Chyba(_("Naučená tvář nenalezena."))
        d[k] = {"v": vyrez}
    else:
        d.pop(k, None)
    tmp = _titulni_soubor().with_suffix(".tmp")
    DATABAZE.mkdir(parents=True, exist_ok=True)
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    tmp.replace(_titulni_soubor())
    f, v = titulni_foto(k, o, d)
    return {"foto": f, "vyrez": v}


def _prepocitej_naucene(klic, model=None):
    """Otisky naučených tváří osoby = přesně podle výřezů, které jsou vidět (po smazání výřezu nesmí otisk zůstat).
    Galerie ostatních modelů se zahodí – při přepnutí modelu se přepočítají z výřezů."""
    import cv2
    import numpy as np
    from .databaze import vyrezy_osoby, galerie_soubor
    from .tvare import TvarovyModel
    model = model or TvarovyModel()
    g = nacti_naucene(model.id)
    z = g.setdefault(klic, {"jmeno": klic, "plus": [], "minus": []})
    try:
        limit = int(N.nacti_nastaveni()["MAX_NAUCENYCH"])
    except Exception:
        limit = 300
    limit = max(1, limit)
    cizi = _cizi_soubory()
    for typ in ("plus", "minus"):
        ots = []
        # limit naučených: mažou se jen nejstarší VLASTNÍ výřezy, a jen když jich je víc než limit;
        # převzaté od kolegů se nemažou (přišly by znovu; nad limit se ani nekopírují). Otisků je nejvýš limit:
        # nejdřív vlastní (nejnovější), pak převzaté (srovnej_naucene počítá s min(výřezů, limit))
        vlastni, prevzate = [], []
        for f in vyrezy_osoby(klic, typ):
            (prevzate if _rel(f) in cizi else vlastni).append(f)
        vlastni.sort(key=lambda f: (f.stat().st_mtime, f.name))
        for f in vlastni[:-limit] if len(vlastni) > limit else []:
            f.unlink(missing_ok=True)
        vlastni = vlastni[-limit:]
        pouzit = list(reversed(vlastni)) + sorted(prevzate, key=lambda f: f.name)
        for f in pouzit[:limit]:
            img = cv2.imread(str(f))
            if img is not None:
                ots.append(np.asarray(model.otisk_vyrezu(img), np.float32))
        z[typ] = ots
    if not z["plus"] and not z["minus"]:
        g.pop(klic, None)
    uloz_naucene(g, model.id)
    aktivni = galerie_soubor(model.id)
    for p in aktivni.parent.glob("galerie-*.npz") if aktivni.parent.exists() else []:
        if p.name != aktivni.name:
            p.unlink(missing_ok=True)


def srovnej_naucene():
    """Při startu: osoby, u kterých nesedí počet otisků a výřezů (smazaný výřez ve starší verzi), se přepočítají."""
    from .zpracovani import VYREZY_DIR
    g = nacti_naucene()
    spatne = []
    d = VYREZY_DIR()
    if not d.exists():
        return []
    try:
        limit = int(N.nacti_nastaveni()["MAX_NAUCENYCH"])
    except Exception:
        limit = 300
    for slozka in d.iterdir():
        if not slozka.is_dir():
            continue
        k = slozka.name
        for typ in ("plus", "minus"):
            n = len(list((slozka / typ).glob("*.jpg"))) if (slozka / typ).exists() else 0
            # otisků je nejvýš limit (převzaté výřezy nad limit se nepočítají) – jinak by se přepočítávalo při každém startu
            if min(n, limit) != len(g.get(k, {}).get(typ, [])):
                spatne.append(k)
                break
    if spatne:
        from .tvare import TvarovyModel
        m = TvarovyModel()
        for k in spatne:
            _prepocitej_naucene(k, m)
    return spatne


# ------------------------------------------------------------------ pomocné pro sdílení (opravy správců, limit naučených)
def _rel(f):
    try:
        return str(Path(f).relative_to(DATABAZE))
    except ValueError:
        return str(f)


def _cizi_presun(pary):
    """Přesunuté soubory převzaté od kolegů zůstanou v evidenci převzatých (synchronizace.presun_cizi)."""
    if not pary:
        return
    try:
        from .synchronizace import presun_cizi
        presun_cizi(pary)
    except Exception as e:  # noqa: BLE001 – přesun proběhl; jen evidence převzatých (audit 8 R: aspoň do diagnostiky)
        try:
            from . import diagnostika as DG
            DG.zapis_vyjimku("evidence převzatých souborů", e)
        except Exception:
            pass


def _cizi_soubory():
    """Soubory převzaté od kolegů (evidence synchronizace) – relativně k databázi."""
    try:
        from .synchronizace import nacti_stav
        return set(nacti_stav().get("cizi", []))
    except Exception:
        return set()


def _odeber_z_kodu(jmena):
    """Smazaná osoba zmizí i z kódů Photo Mechanicu (trenér, hráč bez čísla) – jinak by v databázi zůstala."""
    from .kody import nacti as _nk, uloz as _uk
    ks = {normalizuj(j) for j in jmena}
    kd, zmena = _nk(), False
    for zaz in kd.values():
        if isinstance(zaz, dict):
            zbyva = [o for o in zaz.get("osoby", []) if normalizuj(o.get("jmeno", "")) not in ks]
            if len(zbyva) != len(zaz.get("osoby", [])):
                zaz["osoby"], zmena = zbyva, True
    if zmena:
        _uk(kd)


def _prejmenuj_ve_zrusenych_omylech(ks, kn):
    d = nacti_zrusene_omyly()
    if ks in d:
        d[kn] = _spoj_omyly(d.pop(ks), d.get(kn, {}))
        _uloz_zrusene_omyly(d)


def _prejmenuj_v_zapomenutych(ks, kn):
    zap = nacti_zapomenute()
    if ks not in zap:
        return
    v = zap.pop(ks)
    zap[kn] = list(dict.fromkeys(list(zap.get(kn, [])) + [h for h in v if isinstance(h, str)]))
    try:
        _zapomenute_soubor().write_text(json.dumps(zap, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass

# 2.8.4: všechny zápisy databáze pod jedním zámkem (N.ZAMEK_DB, RLock – vnořená volání nevadí)
def _pod_zamkem(f):
    from .nastaveni import pod_zamkem
    return pod_zamkem(f)


for _jm in ('uloz_osobu', '_do_klubu_bez_cisla', 'smaz_osoby', 'obnov_z_kose', 'slouc_osoby', 'hromadne', 'presun_funkce', 'vyber_tvar', 'zaloz_z_importu', 'cisla_z_importu', 'export_fotek_klubu', 'importuj_fotku', 'zapamatuj_import', 'pridej_fotku', 'smaz_fotku', 'vytvor_skupinu', 'nastav_typ_skupiny', 'nastav_sport_klubu', 'prejmenuj_skupinu', 'smaz_skupinu', 'vytvor_klub', 'sluc_kluby', 'prejmenuj_klub', 'smaz_klub', 'prejmenuj_stranu', 'smaz_stranu', 'zapomen_vyrez', 'sjednot_slozky_osob', 'dokonci_presuny', 'sjednot_nazvy', 'nastav_titulni', 'srovnej_naucene', 'preved_stare_funkce', '_zapis_soupisku', '_odeber_z_kodu'):
    globals()[_jm] = _pod_zamkem(globals()[_jm])
