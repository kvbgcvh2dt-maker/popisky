"""Lokální server pro okno aplikace (běží jen na 127.0.0.1)."""
import base64
import json
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import cv2

from . import nastaveni as N
from .databaze import Databaze, nacti_naucene
from .i18n import _

UI = N.PROGRAM / "ui"
OKNO = {"window": None}      # nastaví app.py (pywebview)
SOUBOR_PM = {"id": "", "cil": None, "ulozeny": None}   # Soupiska ze zápisu: místo vybrané v okně a naposledy uložený soubor


class Uloha:
    def __init__(self):
        self.zamek = threading.Lock()
        self.reset()

    def reset(self):
        self.bezi = False
        self.stop = False
        self.typ = ""
        self.hotovo = 0
        self.celkem = 0
        self.nauceno = {"tvari": 0, "osoby": []}
        self.log = []
        self.vysledky = []
        self.hlida = False
        self.vstup = None

    def hlas(self, text):
        with self.zamek:
            self.log.append({"t": time.strftime("%H:%M:%S"), "text": text})

    def stav(self, od_log=0, od_vys=0):
        with self.zamek:
            return {"bezi": self.bezi, "typ": self.typ, "hotovo": self.hotovo, "celkem": self.celkem, "zastaveno": bool(self.stop),
                    # review 5: kopie – odpověď se serializuje mimo zámek a obnova přehledu (pod zámkem) mezitím
                    # mění tytéž slovníky („dictionary changed size during iteration“)
                    "hlida": self.hlida, "log": self.log[od_log:], "vysledky": [dict(v) for v in self.vysledky[od_vys:]],
                    "nauceno": getattr(self, "nauceno", {"tvari": 0, "osoby": []}),
                    "pocet_log": len(self.log), "pocet_vys": len(self.vysledky)}


ULOHA = Uloha()
_ULOHA_START = threading.Lock()


def _zaber_ulohu(typ, jine=None):
    """Audit 7 W: kontrola „už něco běží“ a označení úlohy jako běžící naráz (pod zámkem). Server obsluhuje
    každý požadavek ve vlastním vlákně – dvojklik na „Načíst a rozpoznat“ dřív spustil dvě souběžná zpracování
    stejné složky. jine() = další důvod, proč teď nezačínat (vrací text chyby nebo None)."""
    with _ULOHA_START:
        if ULOHA.bezi:
            return _("Už něco běží.")
        chyba = jine() if jine else None
        if chyba:
            return chyba
        ULOHA.reset()
        ULOHA.bezi, ULOHA.typ = True, typ
        return None


def _zaber_prepocet():
    """Audit 7 W: „Znovu rozpoznat“ (přepočet Kontroly) se bere stejně atomicky – dvojklik / souběh se spuštěním popisu."""
    from . import kontrola as K
    with _ULOHA_START:
        if ULOHA.bezi or K.PREPOCET["bezi"]:
            return False
        K.PREPOCET["bezi"] = True
        return True


KONTAKT_EMAIL = "info@lukaskabon.cz"
import hmac
import secrets

# ------------------------------------------------------------------ zabezpečení místního serveru
# Server poslouchá jen na 127.0.0.1. Proti útokům z webových stránek otevřených v prohlížeči
# (CSRF, DNS rebinding) chrání:  kontrola hlavičky Host, kontrola Origin, náhodný klíč relace
# (cookie SameSite=Strict + hlavička X-Popisky-Token u každé změny) a přísná Content-Security-Policy.
TOKEN = secrets.token_urlsafe(32)
# Spouštěcí klíč: stránku (a s ní TOKEN) dostane jen okno, které otevřela aplikace (URL ?k=…), nebo okno,
# které už cookie má. Jiný uživatel / proces na stejném Macu, který se připojí na 127.0.0.1, TOKEN nezíská.
SPUSTECI_KLIC = secrets.token_urlsafe(32)
VYZADOVAT_SPUSTECI_KLIC = True           # testy ho vypínají (conftest), ochranu ověřuje vlastní test
ZAPISY_DB = ("/api/akce/", "/api/sprava", "/api/zapis/uloz", "/api/import_kody", "/api/soupiska", "/api/kontrola", "/api/db_nahrat", "/api/db_sloucit",
             "/api/zmensit", "/api/uceni/pojmenovat", "/api/uceni/skryt")
# audit 2 B: zmenšení fotek přejmenovává soubory (.png → .jpg) a Učení „Kdo je to?“ zakládá osoby a přidává tváře
# stejně jako Kontrola – ani jedno nesmí běžet souběžně se slučováním dat kolegů
ZALOZENO_IMPORTEM = set()      # hráči založení importem fotek v tomto běhu (smí se vrátit tlačítkem Vrátit)
MAX_TELO = 64 * 1024 * 1024              # JSON požadavky (např. .XMP v base64)
MAX_NAHRANI = 4 * 1024 ** 3              # import databáze (.zip)
BEZPECNOSTNI_HLAVICKY = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}
CSP = ("default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data: blob:; connect-src 'self'; font-src 'self' data:; "
       "frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'")


def _mozna_u_kolegu_osoba(S, O, jmeno):
    """Mohla osoba odejít kolegům? (její fotky / údaje nebo soupiska jejího klubu byly od změny nahrané)"""
    try:
        sl = S._slozka_osoby(jmeno)
        soubory = [f for f in sl.iterdir() if f.is_file()] if sl else []
        from .databaze import normalizuj as _nz
        soubory += [S.SOUPISKY / f"{kl}.csv" for kl in S._kluby()
                    if any(_nz(j) == _nz(jmeno) for _c, j, _p in S._cti_soupisku(kl))]
        return any(O.mozna_u_kolegu(f) for f in soubory)
    except Exception:
        return False


def _tymy_dnes(tymy):
    """Audit 7 P: okno Upravit popisek mohlo mít otevřený tým, který mezitím synchronizace přejmenovala, sloučila
    nebo smazala (oprava správce) – akce se uloží s dnešním klubem (smazaný tým vypadne), ne se starým názvem."""
    try:
        from . import sprava as S, prestupy as PR
        out, videno = [], set()
        for k, b in tymy:
            dnes = k if S._najdi_klub(k) else PR._cilovy_klub({"do": k, "kdy": ""})
            if dnes is None:
                continue
            dnes = S._najdi_klub(dnes) or dnes
            if dnes not in videno:
                videno.add(dnes); out.append((dnes, b))
        return out
    except Exception:
        return tymy


def bezpecna_akce(nazev):
    """Cesta k souboru akce – jen uvnitř složky akce (žádné ../)."""
    nazev = str(nazev or "")
    if not nazev or any(c in nazev for c in '/\\\0') or nazev.startswith("."):
        raise ValueError(_("Neplatný název akce."))
    p = (N.AKCE / f"{nazev}.txt").resolve()
    if p.parent != N.AKCE.resolve():
        raise ValueError(_("Neplatný název akce."))
    return p


class _LRU:
    """Malá mezipaměť náhledů (aby se při překreslení mřížky znovu nedekódovaly velké fotky)."""

    def __init__(self, max_bajtu=24 * 1024 * 1024):
        from collections import OrderedDict
        self.d, self.max, self.bajtu, self.z = OrderedDict(), max_bajtu, 0, threading.Lock()
        self.posledni = {}           # (cesta, px) -> klíč nejnovějšího náhledu té fotky

    def get(self, k):
        with self.z:
            v = self.d.get(k)
            if v is not None:
                self.d.move_to_end(k)
            return v

    def put(self, k, v):
        with self.z:
            if k in self.d:
                return
            # audit 4 G: klíč náhledu = (cesta, velikost souboru, čas změny, px). Po zápisu do fotky (Popsat po
            # Načíst, Kontrola) je starý náhled téže fotky jen mrtvá váha – vytlačoval by platné náhledy jiných fotek
            if isinstance(k, tuple) and len(k) == 4:
                stary = self.posledni.pop((k[0], k[3]), None)
                if stary is not None and stary in self.d:
                    self.bajtu -= len(self.d.pop(stary))
                self.posledni[(k[0], k[3])] = k
            self.d[k] = v
            self.bajtu += len(v)
            while self.bajtu > self.max and self.d:
                _k, s = self.d.popitem(last=False)
                self.bajtu -= len(s)
                if isinstance(_k, tuple) and len(_k) == 4 and self.posledni.get((_k[0], _k[3])) == _k:
                    del self.posledni[(_k[0], _k[3])]


# Audit 4 G: náhledy seznamu (360 px fotky ve výsledcích, 220 px fotky osob, výřezy) mají vlastní mezipaměť –
# 1500 fotek × ~30 kB = ~45 MB; dřív 24 MB pro všechno, takže při 1500 fotkách polovina náhledů vypadla
# a při rolování lišty výsledků se 45Mpx fotky dekódovaly znovu (~0,1–0,3 s každá, po dvou). Velké náhledy
# otevřené fotky v Kontrole (1600 px, ~330 kB) jdou do zvláštní mezipaměti: 70 otevřených fotek dřív
# vytlačilo všechny náhledy seznamu.
_NAHLEDY = _LRU(max_bajtu=64 * 1024 * 1024)
_NAHLEDY_VELKE = _LRU(max_bajtu=32 * 1024 * 1024)


def _mezipamet_nahledu(velikost):
    return _NAHLEDY_VELKE if velikost >= 1000 else _NAHLEDY
POVOLENE_NAHLEDY = set()
POSLEDNI_ZNAMKA = 0.0        # kdy se naposledy ozvala stránka (režim prohlížeče se po zavření karty sám ukončí)     # cesty popsaných fotek, jejichž náhled smí okno zobrazit


def _po_popsani(p, u, akce, nanecisto):
    """2.9.1: po rozpoznání dávky doplní neurčené lidi ze sousedních snímků série a z velmi jistých shod se naučí.
    Chyba tady nesmí pokazit hotové popsání."""
    from . import diagnostika as DG, kontrola as K, samouceni, serie
    ids = [v["id"] for v in u.vysledky if v.get("id")]
    if not ids:
        return
    try:
        zmenene = set(serie.dopln(p, akce.nazev, jen=set(ids)))
        if zmenene:
            zmeny = K.zmeny_vysledku([v for v in u.vysledky if v.get("id") in zmenene])
            with u.zamek:
                for v, nove in zmeny:
                    v.update(nove)
            u.hlas(_("Podle sousedních snímků série doplněno nebo navrženo na {n} fotkách.", n=len(zmenene)))
    except Exception as e:
        DG.zapis_vyjimku("série snímků", e)
    if nanecisto:
        return                                  # jen načtené fotky – učí se až z popsaných (po Kontrole)
    try:
        n, jmena = samouceni.nauc(p, ids)
        if n:
            u.hlas(_("Program se sám naučil nové tváře z velmi jistých shod ({n}): {j}", n=n, j=", ".join(jmena[:12]) + ("…" if len(jmena) > 12 else "")))
    except Exception as e:
        DG.zapis_vyjimku("samoučení", e)


def _over_serii(akce_nazev, jen=None):
    """Po opravě v Kontrole: jména odvozená ze série, jejichž vzor už neplatí, zrušit, a zkusit doplnit další."""
    from . import diagnostika as DG, kontrola as K, serie
    from .tvare import TvarovyModel
    from .zpracovani import Popisovac
    try:
        with K._ROZPOZNAVAC["zamek"]:
            r = K._rozpoznavac({"akce": akce_nazev}, Popisovac, TvarovyModel)
        return serie.dopln(r, akce_nazev, jen=jen)
    except Exception as e:
        DG.zapis_vyjimku("série snímků", e)
        return []


def _popis_bez(akce_nazev, vstup, znovu, hlidat, na_miste=False, nanecisto=False):
    from .zpracovani import Popisovac, soubory_ve_slozce, s_predcitanim
    u = ULOHA
    u.vstup = vstup
    from . import dresy, diagnostika as DG
    dresy.reset_stavu()
    try:
        akce = N.nacti_akci(bezpecna_akce(akce_nazev))
        u.hlas(_("Akce: {a}", a=akce.nazev))
        DG.zapis(f"Zpracování: popisek „{akce.nazev}“, složka {vstup}, dresy={akce.cisla_dresu}, na místě={na_miste}, načíst={nanecisto}")
        p = Popisovac(akce, hlaseni=u.hlas, na_miste=na_miste)
        u.nauceno = dict(getattr(p.db, "nove_naucene", None) or {"tvari": 0, "osoby": []})
        if u.nauceno["tvari"]:
            u.hlas(_("Naučeno {t} nových tváří u {o} lidí – od teď je program pozná.", t=u.nauceno["tvari"], o=len(u.nauceno["osoby"])))
        hotove = set()
        try:
            while True:
                soubory = soubory_ve_slozce(vstup, vynechat=hotove)
                if hlidat and soubory:   # počkej, až se soubory dopíšou (export z Lightroomu, kopírování) – všechny najednou
                    velikosti = {}
                    for f in soubory:
                        try:
                            velikosti[f] = f.stat().st_size
                        except OSError:
                            pass
                    time.sleep(0.5)
                    stabilni = []
                    for f, s1 in velikosti.items():
                        try:
                            if s1 > 0 and f.stat().st_size == s1:
                                stabilni.append(f)
                        except OSError:
                            pass
                    soubory = stabilni
                with u.zamek:
                    u.celkem += len(soubory)
                for f, img in s_predcitanim(soubory, p, znovu):
                    if u.stop:
                        break
                    try:
                        v = p.zpracuj(f, znovu=znovu, nanecisto=nanecisto, img=img)
                        if v is None:
                            v = {"soubor": f.name, "preskoceno": True}
                        v["akce"] = akce.nazev
                        if v.get("cesta"):
                            pc = Path(v["cesta"]).resolve()
                            POVOLENE_NAHLEDY.add(str(pc))
                            # náhled pro výsledky rovnou z už dekódované fotky (jinak by okno dekódovalo 45 Mpx znovu)
                            if img is not None:
                                try:
                                    st = pc.stat()
                                    _NAHLEDY.put((str(pc), st.st_size, st.st_mtime_ns, 360), _nahled_z_obrazu(img, 360))
                                except Exception:
                                    pass
                    except Exception as e:
                        DG.zapis_vyjimku(f"fotka {f.name}", e)
                        v = {"soubor": f.name, "chyba": f"{type(e).__name__}: {e}" if not str(e) else str(e), "akce": akce.nazev}
                    hotove.add(f.name)
                    with u.zamek:
                        u.hotovo += 1
                        u.vysledky.append(v)
                p._uloz_otisky()                          # hlídání složky běží dlouho – průběžně
                if soubory and not u.stop:
                    _po_popsani(p, u, akce, nanecisto)
                    if hlidat:
                        DG.uloz_beh(u.stav()["vysledky"], u.log, vstup)
                if not hlidat or u.stop:
                    break
                time.sleep(2)
        finally:
            p.zavri()
        n_k = sum(1 for v in u.vysledky if v.get("kontrola"))
        n_p = sum(1 for v in u.vysledky if v.get("preskoceno"))
        n_ch = sum(1 for v in u.vysledky if v.get("chyba"))     # audit 8 M: nezapsané fotky nejsou „popsané“
        if u.stop:                                # audit 7 W: zastavený běh nehlásí jen „Hotovo“
            u.hlas(_("Zastaveno – zbylé fotky zůstaly beze změny."))
        elif not u.celkem and not hlidat:         # audit 7 W: prázdná složka (nebo v ní nejsou fotky) – říct to
            u.hlas(_("Ve složce {s} nejsou žádné fotky.", s=vstup))
        if n_p:
            u.hlas(_("Přeskočeno {n} fotek, které už program popsal (opravy z Kontroly zůstávají). Chceš-li je rozpoznat znovu, zapni „Popsat i fotky, které už program jednou popsal“.", n=n_p))
        if dresy.STAV["selhani"]:
            u.hlas(_("Čtení čísel dresů selhalo ({e}) – fotky jsou rozpoznané jen podle tváří. Pošli prosím diagnostiku (Nastavení → Diagnostika).",
                     e=dresy.STAV["chyba"]))
        if nanecisto:
            u.hlas(_("Načteno fotek: {n}, ke kontrole: {k}. Do fotek zatím nic nezapsáno – zkontroluj je a pak klikni na Popsat fotky.", n=u.hotovo - n_ch, k=n_k))
        elif na_miste:
            u.hlas(_("Hotovo. Popsáno fotek: {n}, ke kontrole: {k}. Metadata jsou zapsaná přímo ve fotkách.", n=u.hotovo - n_ch, k=n_k))
        else:
            u.hlas(_("Hotovo. Popsáno fotek: {n}, ke kontrole: {k}. Výsledky jsou ve složce hotovo/{a}.", n=u.hotovo - n_ch, k=n_k, a=akce.nazev))
        if n_ch:
            u.hlas(_("Do {n} fotek se nepodařilo zapsat (chyba u fotky ve výsledcích) – zůstaly beze změny. Zkontroluj disk a spusť popis znovu.", n=n_ch))
    except Exception as e:
        u.hlas(_("Chyba: {e}", e=e))
        DG.zapis_vyjimku("zpracování", e)
        traceback.print_exc()
    finally:
        if u.vysledky:
            DG.uloz_beh(u.stav()["vysledky"], u.log, vstup)
        u.bezi = False
        u.hlida = False


def spust_aktualizace_na_pozadi():
    """Po startu: nejvýš jednou za den zkontroluje (a podle nastavení nainstaluje) aktualizace."""
    from . import aktualizace as A
    from .statistiky import pricti
    pricti(spusteni=1)

    def beh():
        # po startu a pak každou hodinu (aplikace bývá otevřená celý den); samotná kontrola proběhne
        # nejvýš jednou za A.INTERVAL
        while True:
            try:
                A.automaticky()
            except Exception:
                traceback.print_exc()
            time.sleep(3600)
    threading.Thread(target=beh, daemon=True).start()
    global _SMYCKA
    _SMYCKA += 1
    threading.Thread(target=_sdileni_smycka, args=(_SMYCKA,), daemon=True).start()
    threading.Thread(target=_zapisy_smycka, args=(_SMYCKA,), daemon=True).start()

    def zaloha():
        from . import zaloha as Z
        try:
            time.sleep(30)
            Z.automaticka_denni()
        except Exception:
            traceback.print_exc()
    threading.Thread(target=zaloha, daemon=True).start()


# ------------------------------------------------------------------ sdílená databáze (soukromý GitHub)
class _Sync:
    def __init__(self):
        self.bezi = False
        self.log = []
        self.vysledek = None
        self.chyba = ""

    def hlas(self, t):
        self.log.append(time.strftime("%H:%M ") + str(t))
        self.log = self.log[-200:]


SYNC = _Sync()
POMALE_S = 2.0


def _zkratky_pm():
    try:
        from .pm import nacti_zkratky
        return nacti_zkratky()
    except Exception:
        return {}


def _prepocet_bezi():
    try:
        from . import kontrola as K
        return bool(K.PREPOCET.get("bezi"))
    except Exception:
        return False
PRACE = {"posledni": 0.0}     # kdy fotograf naposledy něco udělal (Kontrola, Databáze) – automatická synchronizace počká
PRACE_KLID = 120              # s
PRACE_MAX_ODKLAD = 20 * 60    # déle synchronizace čekat nebude


def _zaber_sync(i_uloha=True):
    """Kontrola „synchronizace už běží“ a její označení naráz (pod zámkem jako u úloh): dvojklik, hodinová smyčka
    a tlačítko ve správě dřív uměly spustit dvě synchronizace najednou, nebo synchronizaci těsně po začátku popisu.
    i_uloha: odmítnout i tehdy, když běží popis nebo jiná úloha."""
    with _ULOHA_START:
        if SYNC.bezi or (i_uloha and ULOHA.bezi):
            return False
        SYNC.bezi = True
        return True


def _sdileni_beh(vynutit=False, auto=False, jen_nahrat=False):
    from . import synchronizace as S
    SYNC.bezi, SYNC.chyba = True, ""
    try:
        r = S.automaticky(SYNC.hlas, vynutit=vynutit, jen_nahrat=jen_nahrat) if auto else S.synchronizovat(SYNC.hlas, vynutit)
        if r is not None:
            SYNC.vysledek = r
        if auto:
            SYNC.chyba = S.nacti_stav().get("chyba", "")
        _zaloha_repa_denne()
    except S.ChybaSynchronizace as e:
        SYNC.chyba = str(e)
        SYNC.hlas("" + str(e))
        with S.STAV_ZAMEK:                             # audit 8 S: jinak by přepsal opravu zařazenou mezitím z okna
            st = S.nacti_stav()
            st["chyba"] = str(e)
            S._uloz_stav(st)
    except Exception as e:
        traceback.print_exc()
        SYNC.chyba = str(e)
        SYNC.hlas("" + str(e))
    finally:
        SYNC.bezi = False


def _zaloha_repa_denne():
    """Hlavní správce: jednou denně po synchronizaci kopie celé sdílené databáze do Popisky/Zálohy."""
    try:
        from . import spravci as SP
        from . import zaloha_repa as ZR
        if SYNC.chyba or not SP.jsem_hlavni() or not ZR.je_cas():
            return
        ZR.zalohuj(SYNC.hlas)
    except Exception as e:  # noqa: BLE001 – záloha nesmí pokazit synchronizaci
        from . import diagnostika as DG
        DG.zapis_vyjimku("záloha sdílené databáze", e)


_SMYCKA = 0        # pořadí spuštěného serveru – smyčka staršího serveru (testy, restart) skončí


def _sdileni_smycka(cislo=0):
    """Na pozadí: hned po startu synchronizuje, pak každých 15 minut stáhne změny kolegů
    a svoje změny nahraje zhruba minutu poté, co je uděláš (aby kolegové měli databázi hned)."""
    from . import synchronizace as S
    time.sleep(5)
    prvni = True
    predchozi_zmena = False
    odklad_od = None
    while cislo == _SMYCKA:
        try:
            # fotograf právě pracuje (Kontrola, Databáze): synchronizace počká, až bude ~2 minuty klid
            # (nejdéle 20 minut) – stahování a balení databáze by jinak brzdilo okno
            pracuje = time.time() - PRACE["posledni"] < PRACE_KLID
            if pracuje and not prvni:
                odklad_od = odklad_od or time.time()
            if pracuje and not prvni and time.time() - odklad_od < PRACE_MAX_ODKLAD:
                pass
            elif not ULOHA.bezi and not SYNC.bezi:
                odklad_od = None
                zmena = S.mam_zmeny()
                plan = prvni or S.je_cas()
                if plan or (zmena and predchozi_zmena and S.lze_nahrat_zmenu()):   # změna ≥ 1 min, nahrání nejvýš po 5 min
                    if cislo != _SMYCKA:
                        break
                    if not _zaber_sync():              # mezitím začal popis nebo jiná synchronizace – zkusí to za minutu
                        time.sleep(60)
                        continue
                    # vynutit jen při startu: jinak se stáhne jen kolega, který něco změnil, a nahraje se jen změna
                    _sdileni_beh(auto=True, vynutit=prvni, jen_nahrat=not plan)
                    prvni = False
                    zmena = False
                predchozi_zmena = zmena
        except Exception:
            traceback.print_exc()
        time.sleep(60)


def _zapisy_smycka(cislo):
    """Na pozadí: jednou za čas se podívá, jestli z mobilu nepřišel zápis o utkání nebo jeho schválení (jen s propojeným mobilem)."""
    from . import zapis_mobil as ZM
    time.sleep(8)
    while cislo == _SMYCKA:
        try:
            if ZM.ceka_na_mobil():
                ZM.stahni()
        except Exception:
            traceback.print_exc()
        time.sleep(ZM.interval())


def sdileni_pri_zavreni(limit=120):
    """Při zavření aplikace nahraje poslední změny (nejvýš ~2 minuty)."""
    from . import synchronizace as S
    from .statistiky import uloz_ted
    uloz_ted()
    try:
        if SYNC.bezi or not S.mam_zmeny() or not _zaber_sync(i_uloha=False):
            return
    except Exception:
        return
    t = threading.Thread(target=_sdileni_beh, kwargs={"auto": True, "vynutit": True}, daemon=True)
    t.start()
    t.join(limit)


def _sdileni_info():
    from . import synchronizace as S
    n = S.nastaveni()
    st = S.nacti_stav()
    return {"repo": n["repo"], "jmeno": n["jmeno"] or N.nacti_nastaveni().get("SDILENI_JMENO", ""),
            "jmeno_navrh": S.cisty_clen(str(N.nacti_nastaveni().get("MOJE_AUTOR", "") or "")),
            "auto": n["auto"], "ma_klic": S.ma_klic(), "nastaveno": S.nastaveno(),
            "posledni": st.get("posledni"), "chyba": SYNC.chyba or st.get("chyba", ""), "nesdilet": S.nesdilet(),
            "bezi": SYNC.bezi, "log": SYNC.log[-60:], "vysledek": SYNC.vysledek}


def _aktualizovat():
    from . import aktualizace as A
    u = ULOHA
    try:
        u.hlas(_("Hledám aktualizace…"))
        s = A.nainstaluj_vse(hlaseni=u.hlas)
        if s.get("chyba"):
            u.hlas(_("Chyba: {e}", e=s["chyba"]))
        souhrn = s.get("posledni_instalace") or {}
        for m in souhrn.get("modely", []):
            u.hlas(_("Nainstalován model {m}.", m=m))
        if souhrn.get("aplikace"):
            u.hlas(_("Nová verze {v} je připravená – nasadí se při příštím spuštění.", v=souhrn["aplikace"]))
        for ch in souhrn.get("chyby", []):
            u.hlas(_("Chyba: {e}", e=ch))
        if not s.get("chyba") and not souhrn.get("modely") and not souhrn.get("aplikace") and not souhrn.get("chyby"):
            u.hlas(_("Vše je aktuální."))
    except Exception as e:
        u.hlas(_("Chyba: {e}", e=e))
        traceback.print_exc()
    finally:
        u.bezi = False


def _stahni_model(mid):
    from . import aktualizace as A
    u = ULOHA
    try:
        A.stahni_model(mid, hlaseni=u.hlas)
        u.hlas(_("Hotovo – model se používá."))
    except Exception as e:  # noqa: BLE001
        u.hlas(_("Chyba: {e}", e=e))
        traceback.print_exc()
    finally:
        u.bezi = False


def _prepni_model(typ, mid):
    from . import modely as M
    u = ULOHA
    try:
        u.hlas(_("Přepínám model a přepočítávám naučené tváře…"))
        N.nastav_hodnotu(M.KLIC_NASTAVENI[typ], mid)
        if typ == "tvare":
            from .zpracovani import preindexuj
            preindexuj(hlaseni=u.hlas)
    except Exception as e:
        u.hlas(_("Chyba: {e}", e=e))
        traceback.print_exc()
    finally:
        u.bezi = False


def _je_aktualizace():
    from . import aktualizace as A
    nove = A.nacti_stav().get("nove") or {}
    return bool(nove.get("aplikace") or nove.get("modely"))


_PREHLED_PORADI = {"n": 0, "id": {}}     # review 5: pořadí obnov přehledu – id záznamu -> pořadí poslední zapsané obnovy


def obnov_prehled(zmizele=False, jen_id=None):
    """Přehled „Popsat fotky“ podle aktuálních záznamů -> kopie položek pro odpověď.
    Audit 4 G: záznamy (1500 JSONů), databáze (1300 osob) a existence fotek (NAS) se čtou MIMO zámek přehledu.
    Dřív pod ním: popis na pozadí (každá fotka zapisuje výsledek pod tímtéž zámkem) i dotaz na průběh
    (okno každých 0,7 s) stály, dokud se celý přehled nepřečetl – lišta s fotkami se „zasekávala“.
    Pod zámkem se teď jen přepíšou hodnoty položek (a vyřadí fotky, které zmizely z disku)."""
    from . import kontrola as K
    with ULOHA.zamek:
        _PREHLED_PORADI["n"] += 1
        poradi = _PREHLED_PORADI["n"]
        kopie = [v for v in ULOHA.vysledky if jen_id is None or v.get("id") == jen_id]
    pryc = set()
    if zmizele:                      # fotky, které mezitím zmizely z disku (přesunuté, smazané), z přehledu vypadnou
        pryc = {id(v) for v in kopie if v.get("cesta") and not Path(v["cesta"]).exists()}
    zmeny = K.zmeny_vysledku([v for v in kopie if id(v) not in pryc])
    with ULOHA.zamek:                # kopie drží položky naživu – id() se mezitím nemůže použít znovu
        if pryc:
            ULOHA.vysledky = [v for v in ULOHA.vysledky if id(v) not in pryc]
        # review 5: celé čtení trvá sekundy; když mezitím novější obnova (uložení v Kontrole) zapsala tutéž
        # fotku, starší hodnoty ji nesmí přepsat
        posl = _PREHLED_PORADI["id"]
        if len(posl) > 50000:
            posl.clear()
        for v, nove in zmeny:
            if posl.get(v.get("id"), 0) > poradi:
                continue
            posl[v.get("id")] = poradi
            v.update(nove)
        return [dict(v) for v in ULOHA.vysledky] if jen_id is None else None


def _prepocet(akce_nazev, krome):
    from . import kontrola as K
    try:
        while True:
            K.prepocitej_akci(akce_nazev, krome)
            _over_serii(akce_nazev)
            obnov_prehled()
            # během přepočtu fotograf určil dalšího člověka -> projít fotky ještě jednou s novými tvářemi
            dalsi = K.PREPOCET.pop("znovu", None)
            if not dalsi or ULOHA.bezi:
                break
            akce_nazev, krome = dalsi
    except Exception:
        traceback.print_exc()
    finally:
        K.PREPOCET["bezi"] = False


def _sync_brzy():
    """Po změně ve správě odeslat co nejdřív (na pozadí)."""
    from . import synchronizace as S
    if S.nastaveno() and _zaber_sync():
        threading.Thread(target=_sdileni_beh, daemon=True).start()


def _duplicity_bez_zamku():
    """Hledání duplicit jen čte (stejně jako GET /api/sprava_sdileni) – při prvním otevření může počítat otisky
    tváří i desítky sekund; s drženým ZAMEK_DB by mezitím čekalo každé uložení v Databázi (2.8.6)."""
    from .duplicity import najdi
    from .kontrola import _bez_zamku_db
    return _bez_zamku_db(najdi)


def _sprava_sdileni(d):
    """Akce na záložce Správa (správci, návrhy, historie, sloučení duplicit)."""
    import base64 as b64
    from . import opravy as O
    from . import spravci as SP
    from . import synchronizace as S
    akce = d.get("akce")
    if akce == "nejsou_stejni":
        from .duplicity import najdi as duplicity, nejsou_stejni
        nejsou_stejni(str(d.get("a", "")), str(d.get("b", "")))
        return {"ok": True, **O.prehled(), "duplicity": _duplicity_bez_zamku()}
    if not S.nastaveno():
        raise ValueError(_("Sdílení není nastavené – otevři Databáze → Sdílení."))
    try:
        if akce == "hlavni":
            obj = SP.zalozit_hlavniho(b64.b64decode(str(d.get("pem", ""))), S.nastaveni()["jmeno"])
            O.do_fronty(SP.SOUBOR_REPO, obj)
        elif akce == "zadost":
            z = SP.zadost(S.nastaveni()["jmeno"])
            # v názvu souboru i otisk klíče: dvě žádosti se stejným jménem se nepřepíšou (a správce je rozliší)
            O.do_fronty(f"zadosti/{S.cisty_clen(z['jmeno']) or 'kolega'}-{SP.otisk_klice(z['klic']).replace(' ', '')[:8]}.json", z)
            with S.STAV_ZAMEK:
                st = S.nacti_stav()
                st["moje_zadost_otisk"] = SP.otisk_klice(z["klic"])
                S._uloz_stav(st)
        elif akce in ("schvalit_spravce", "zamitnout_zadost"):
            if not SP.jsem_spravce():
                raise SP.ChybaSpravcu(_("Tohle smí jen správce."))
            klic = str(d.get("klic", ""))
            zad = next((z for z in S.nacti_stav().get("zadosti", {}).values() if z.get("klic") == klic), None)
            if akce == "schvalit_spravce":
                if not zad:
                    raise SP.ChybaSpravcu(_("Žádost nenalezena."))
                O.do_fronty(SP.SOUBOR_REPO, SP.pridat(zad["jmeno"], klic))
            cesta = (zad or {}).get("cesta") or f"zadosti/{S.cisty_clen(str(d.get('jmeno', ''))) or 'kolega'}.json"
            if cesta.startswith("zadosti/") and cesta.endswith(".json") and ".." not in cesta:
                O.do_fronty(cesta, None)
            with S.STAV_ZAMEK:                         # vyřízená žádost zmizí hned, ne až po synchronizaci
                st = S.nacti_stav()
                st["zadosti"] = {k: z for k, z in st.get("zadosti", {}).items() if z.get("klic") != klic}
                S._uloz_stav(st)
        elif akce == "odebrat_spravce":
            O.do_fronty(SP.SOUBOR_REPO, SP.odebrat(str(d.get("klic", ""))))
        elif akce in ("schvalit_navrh", "zamitnout_navrh"):
            navrh = S.nacti_stav().get("navrhy", {}).get(str(d.get("id", "")))
            if not navrh:
                raise SP.ChybaSpravcu(_("Návrh nenalezen."))
            O.schval_navrh(navrh) if akce == "schvalit_navrh" else O.zamitni_navrh(navrh["id"])
        elif akce in ("hlaseni_stahnout", "hlaseni_vyrizeno", "hlaseni_ukaz"):
            if not SP.jsem_spravce():
                raise SP.ChybaSpravcu(_("Tohle smí jen správce."))
            from . import hlaseni as HL
            if akce == "hlaseni_stahnout":
                cil = HL.stahnout(str(d.get("id", "")))
                if sys.platform == "darwin":
                    subprocess.Popen(["/usr/bin/open", "-R", str(cil)])
            elif akce == "hlaseni_ukaz":
                cil = HL.stazeny_soubor(str(d.get("id", "")))
                if not cil:
                    raise ValueError(_("Hlášení nenalezeno."))
                if sys.platform == "darwin":
                    subprocess.Popen(["/usr/bin/open", "-R", str(cil)])
            else:
                HL.vyrizeno(str(d.get("id", "")), str(d.get("poznamka", ""))[:4000])
        elif akce == "prestupy_videno":
            from . import prestupy as PR
            PR.beru_na_vedomi()
        elif akce == "vratit_prestup":
            if not SP.jsem_spravce():
                raise SP.ChybaSpravcu(_("Tohle smí jen správce."))
            from . import prestupy as PR
            PR.vrat(str(d.get("id", "")))
        elif akce == "vratit":
            if not SP.jsem_spravce():
                raise SP.ChybaSpravcu(_("Tohle smí jen správce."))
            hlaska = O.vrat(str(d.get("id", "")))
            _sync_brzy()
            return {"ok": True, **O.prehled(), "duplicity": _duplicity_bez_zamku(), "zprava": hlaska}
        elif akce in ("doktor", "stav_kolegu"):          # nástroje správce – jen čtení, bez synchronizace
            if not SP.jsem_spravce():
                raise SP.ChybaSpravcu(_("Tohle smí jen správce."))
            from . import doktor as DK
            try:
                return {"ok": True, "doktor": DK.kontrola()} if akce == "doktor" else {"ok": True, "kolegove": DK.stav_kolegu()}
            except S.ChybaSynchronizace as e:
                raise ValueError(str(e))
        elif akce == "doktor_napravit":
            from . import doktor as DK
            zprava = DK.napravit(str(d.get("napravit", "")), d.get("data") if isinstance(d.get("data"), dict) else {})
            _sync_brzy()
            return {"ok": True, "zprava": zprava}
        elif akce == "prikaz":
            from . import doktor as DK
            DK.vytvor_prikaz(str(d.get("typ", "")), str(d.get("cil", "*") or "*"), d.get("dni", 7))
        elif akce == "vycistit_naucene":
            from . import doktor as DK
            DK.vycistit_naucene(str(d.get("jmeno", "")))
        elif akce == "prepodepsat":
            mv = d.get("min_verze")
            obj = SP.prepodepsat(b64.b64decode(str(d.get("pem", ""))), None if mv is None else str(mv))
            O.do_fronty(SP.SOUBOR_REPO, obj)
        elif akce == "min_verze":
            O.do_fronty(SP.SOUBOR_REPO, SP.nastav_min_verze(str(d.get("verze", ""))))
        elif akce == "zrusit_prestupy":
            from . import prestupy as PR
            n = PR.zrus_od(str(d.get("kdo", "")), str(d.get("od", "")))
            _sync_brzy()
            from .duplicity import najdi as duplicity
            return {"ok": True, **O.prehled(), "duplicity": _duplicity_bez_zamku(), "zruseno_prestupu": n}
        else:
            raise ValueError(_("Neplatný požadavek."))
    except SP.ChybaSpravcu as e:
        raise ValueError(str(e))
    _sync_brzy()
    from .duplicity import najdi as duplicity
    return {"ok": True, **O.prehled(), "duplicity": _duplicity_bez_zamku()}


ROZLOZENI = N.KOREN / ".aktualizace" / "rozlozeni.json"
# při „Výchozím nastavení“ zůstanou: tvoje údaje, sdílení, jazyk, aktualizace a to, co program už udělal
KONCEPT = N.KOREN / ".aktualizace" / "koncept.json"      # rozpracovaný popisek (pamatuje se i po zavření)
STANDARDNI_SKUPINY = ("Politici", "Hokej", "Fotbal", "Reportáž", "Tenis", "Atletika", "Para hokej", "Volejbal", "Plavání")


def _zaloz_skupiny():
    """Standardní skupiny a sporty (jako vzory popisků) – založí se jednou, smazané se nevracejí.
    Sporty přidané ve verzi 1.8.15 dostanou i dosavadní instalace (jednou)."""
    from . import sporty as SP
    from .sprava import _najdi_skupinu
    try:
        n = N.nacti_nastaveni()
        if str(n.get("SKUPINY_ZALOZENY", "")) != "ano":
            for s in STANDARDNI_SKUPINY:
                if not _najdi_skupinu(s):
                    (N.TVARE / s).mkdir(parents=True, exist_ok=True)
            N.nastav_hodnotu("SKUPINY_ZALOZENY", "ano")
            N.nastav_hodnotu("SPORTY_PRIDANE", "1.8.15")
        elif str(n.get("SPORTY_PRIDANE", "")) != "1.8.15":
            for s in SP.NOVE_SPORTY_1815:
                if not _najdi_skupinu(s):
                    (N.TVARE / s).mkdir(parents=True, exist_ok=True)
            N.nastav_hodnotu("SPORTY_PRIDANE", "1.8.15")
    except OSError:
        pass


PONECHAT_PRI_RESETU = {"JAZYK", "JAZYK_POPISKU", "JAZYK_POPISKU_DOTAZ", "AKTUALIZACE_URL", "PRUVODCE_HOTOVO", "NOVINKY_VIDENE", "VZORY_PRIDANE", "SPRAVCE_OZNAMENO", "SKUPINY_ZALOZENY", "SPORTY_PRIDANE", "MOJE_DOTAZ"}


def _vychozi_nastaveni():
    for k in list(N.VYCHOZI) + ["OKNO_SIRKA", "OKNO_VYSKA", "OKNO_X", "OKNO_Y"]:
        if k in PONECHAT_PRI_RESETU or k.startswith(("MOJE_", "SDILENI_")):
            continue
        N.odeber_hodnotu(k)
    ROZLOZENI.unlink(missing_ok=True)


def _hlaseni_moje_nove():
    try:
        from . import hlaseni as HL
        return HL.moje_nove()
    except Exception:
        return 0


def _k_vyrizeni():
    try:
        from .synchronizace import nacti_stav
        st = nacti_stav()
        from . import prestupy as PR
        return len(st.get("navrhy", {})) + len(st.get("zadosti", {})) + PR.nove_pocet() + len(st.get("hlaseni", {}))
    except Exception:
        return 0


def _jsem_spravce():
    try:
        from . import spravci as SP
        return SP.jsem_spravce()
    except Exception:
        return False


def _novinky_vse():
    """Novinky; část „spravci“ (jen pro správce) dostanou jen správci – ostatním se vůbec neposílá."""
    try:
        d = json.loads((N.PROGRAM / "novinky.json").read_text(encoding="utf-8"))
        d = [h for h in d if isinstance(h, dict) and h.get("verze")]
    except Exception:
        return []
    spravce = _jsem_spravce()
    vysledek = []
    for h in d:
        pozn = dict(h.get("poznamky") or {})
        sp = h.get("spravci") or {}
        h2 = {k: v for k, v in h.items() if k != "spravci"}
        h2["poznamky"] = pozn
        if spravce and sp:                 # technické podrobnosti zvlášť – v okně jsou sbalené
            h2["spravci"] = {j: str(t) for j, t in sp.items()}
        if any(str(v).strip() for v in pozn.values()) or h2.get("spravci"):
            vysledek.append(h2)
    return vysledek


_JEN_SPRAVCI = re.compile(r"<!-- jen-spravci -->.*?<!-- /jen-spravci -->\n?", re.S)


def navod_text(jaz):
    """Návod; části mezi <!-- jen-spravci --> … <!-- /jen-spravci --> vidí jen správci."""
    f = N.PROGRAM / "navod" / f"{jaz}.md"
    t = f.read_text(encoding="utf-8") if f.exists() else ""
    if _jsem_spravce():
        return re.sub(r"<!-- /?jen-spravci -->\n?", "", t)
    return _JEN_SPRAVCI.sub("", t)


def _novinky():
    """Co je nového od verze, kterou uživatel naposledy viděl (i přes několik přeskočených verzí)."""
    from . import aktualizace as A
    ted = A.verze_programu()
    n = N.nacti_nastaveni()
    videne = str(n.get("NOVINKY_VIDENE", "") or "").strip()
    vse = _novinky_vse()
    if not videne:
        if str(n.get("PRUVODCE_HOTOVO", "ne")).lower() not in ("ano", "a", "yes", "1", "true"):
            N.nastav_hodnotu("NOVINKY_VIDENE", ted)         # nová instalace – průvodce stačí
            return {"verze": ted, "novinky": [], "historie": vse}
        # aktualizace ze starší verze bez záznamu – předchozí verze zůstala ve složce program_stara
        try:
            videne = (N.KOREN / "program_stara" / "verze.txt").read_text().strip()
        except OSError:
            videne = ""
    if videne:
        vse_nove = [h for h in vse if A.novejsi(h["verze"], videne) and not A.novejsi(h["verze"], ted)]
    else:
        vse_nove = [h for h in vse if h["verze"] == ted]
    return {"verze": ted, "novinky": sorted(vse_nove, key=lambda h: A._v(h["verze"]), reverse=True), "historie": vse}


def _loc(v, jazyk):
    if isinstance(v, dict):
        return v.get(jazyk) or v.get("cs") or ""
    return str(v or "")


def _aktualizace_info():
    from . import aktualizace as A
    from . import modely as M
    n = N.nacti_nastaveni()
    vse = M.seznam()
    jazyk = n["JAZYK"]
    modely = []
    for mid, m in sorted(vse.items(), key=lambda kv: (kv[1]["typ"], kv[0])):
        popis = m.get("popis", {})
        modely.append({"id": mid, "typ": m["typ"], "nazev": m.get("nazev", mid), "verze": m.get("verze", ""),
                       "vestaveny": m.get("vestaveny", False), "podporovany": M.podporovany(m),
                       "popis": _loc(popis, jazyk), "presnost": _loc(m.get("presnost", ""), jazyk),
                       "licence": m.get("licence", ""), "aktivni": M.aktivni_id(m["typ"]) == mid})
    s = A.nacti_stav()
    nabidka = []
    for pol in s.get("nabidka") or []:
        ted = vse.get(pol.get("id"))
        if ted and not A.novejsi(pol.get("verze", "0"), ted.get("verze", "0")):
            continue                              # už nainstalovaný ve stejné verzi
        nabidka.append({"id": pol["id"], "typ": pol["typ"], "nazev": pol.get("nazev", pol["id"]), "verze": pol.get("verze", ""),
                        "popis": _loc(pol.get("popis", ""), jazyk), "presnost": _loc(pol.get("presnost", ""), jazyk),
                        "licence": pol.get("licence", ""), "velikost": pol.get("velikost", 0),
                        "doporuceny": bool(pol.get("doporuceny")), "aktualizace": bool(ted),
                        "podporovany": M.podporovany({"typ": pol["typ"], "engine": pol.get("engine"), "min_opencv": pol.get("min_opencv")})
                        if pol.get("engine") else True})
    return {"verze": A.verze_programu(), "url": A.adresa(),
            "auto": str(n.get("AKTUALIZACE_AUTO", "ano")).lower() in ("ano", "a", "yes", "1", "true"),
            "stav": s, "modely": modely, "nabidka": nabidka, "pripravena": (A.NOVA / "verze.txt").read_text().strip() if (A.NOVA / "verze.txt").exists() else None,
            "lze_restart": sys.platform == "darwin" and (N.KOREN / "Popisky.app").exists()}


def _uceni():
    from .zpracovani import naucit
    try:
        naucit(hlaseni=ULOHA.hlas)
    except Exception as e:
        ULOHA.hlas(_("Chyba: {e}", e=e))
        traceback.print_exc()
    finally:
        ULOHA.bezi = False


def _otevri(cesta: Path):
    if not cesta.exists():
        if N.KOREN.resolve() not in cesta.resolve().parents:
            return                      # cizí neexistující cestu nevytváříme
        cesta.mkdir(parents=True, exist_ok=True)
    if sys.platform == "darwin":
        subprocess.Popen(["/usr/bin/open", str(cesta)])
    elif sys.platform.startswith("win"):
        subprocess.Popen([shutil.which("explorer") or "explorer", str(cesta)])
    else:
        subprocess.Popen([shutil.which("xdg-open") or "/usr/bin/xdg-open", str(cesta)])


def _ukaz_soubor(cesta: Path):
    if sys.platform == "darwin":
        subprocess.Popen(["/usr/bin/open", "-R", str(cesta)])
    else:
        _otevri(cesta.parent)


def _pocet_novych():
    from .nove import nacti
    return len(nacti())


def _oblibene_akce():
    try:
        v = json.loads(str(N.nacti_nastaveni().get("OBLIBENE_POPISKY") or "[]"))
        return [str(x) for x in v if isinstance(x, str)][:50]
    except ValueError:
        return []


def _vychozi_vstup():
    """Složka s fotkami po spuštění: naposledy použitá, jinak Plocha, jinak složka vstup programu."""
    posledni = str(N.nacti_nastaveni().get("POSLEDNI_VSTUP") or "").strip()
    if posledni and Path(posledni).is_dir():
        return Path(posledni)
    for plocha in (Path.home() / "Desktop", Path.home() / "Plocha"):
        if plocha.is_dir():
            return plocha
    return N.VSTUP


def _zapamatuj_vstup(cesta):
    try:
        if cesta and Path(cesta).is_dir():
            N.nastav_hodnotu("POSLEDNI_VSTUP", str(cesta))
    except Exception:
        pass


def _plocha():
    """Plocha, jinak domovská složka."""
    return next((p for p in (Path.home() / "Desktop", Path.home() / "Plocha") if p.is_dir()), Path.home())


def _volny_nazev(cil: Path):
    """Stejný soubor už existuje → „název 2.txt“ (nic se nepřepíše bez dotazu)."""
    n, x = cil, 2
    while n.exists():
        n, x = cil.with_name(f"{cil.stem} {x}{cil.suffix}"), x + 1
    return n


def _vyber_kam_ulozit(nazev):
    """Systémové okno Uložit jako, předvyplněný název, vždy začíná na Ploše. None = zrušeno.
    Na přepsání existujícího souboru se ptá samo okno. V prohlížeči okno není → rovnou volný název na Ploše."""
    start = _plocha()
    w = OKNO["window"]
    if w is None:
        return _volny_nazev(start / nazev)
    try:
        import webview
        typ = getattr(getattr(webview, "FileDialog", None), "SAVE", None) or webview.SAVE_DIALOG
        r = w.create_file_dialog(typ, directory=str(start), save_filename=nazev)
    except Exception:                          # okno se nepodařilo otevřít – soubor se neztratí, bude na Ploše
        traceback.print_exc()
        return _volny_nazev(start / nazev)
    if r and not isinstance(r, str):           # macOS vrací text, jiné systémy seznam
        r = r[0]
    if not r:
        return None
    cil = Path(str(r))
    if cil.suffix.lower() != ".txt":           # uživatel příponu smazal – na tenhle název se okno neptalo
        cil = _volny_nazev(cil.with_name(cil.name + ".txt"))
    return cil


def _vyber_slozku(vychozi=None):
    w = OKNO["window"]
    if w is None:
        return None
    try:
        import webview
        typ = getattr(getattr(webview, "FileDialog", None), "FOLDER", None) or webview.FOLDER_DIALOG
        start = Path(str(vychozi)).expanduser() if vychozi else None
        if not (start and start.is_dir()):
            start = _vychozi_vstup()
        r = w.create_file_dialog(typ, directory=str(start))
        if r:
            _zapamatuj_vstup(r[0])
        return r[0] if r else None
    except Exception:
        traceback.print_exc()
        return None


def _databaze():
    db = Databaze()
    nau = nacti_naucene()
    osoby = []
    for k, o in sorted(db.osoby.items(), key=lambda kv: (kv[1].skupina or "~", kv[1].jmeno)):
        if not o.reference and not nau.get(k) and not o.skupina:
            continue   # hráči jen ze soupisky bez fotek – ty ukazujeme u soupisek
        osoby.append({"jmeno": o.jmeno, "skupina": o.skupina or "—", "popis": o.popis,
                      "fotek": len(o.reference), "nauceno": len(nau.get(k, {}).get("plus", []))})
    from .pm import nacti_zkratky
    zkr = nacti_zkratky()
    soupisky = []
    for klub, hraci in db.soupisky.items():
        s_tvari = sum(1 for _, j, _ in hraci
                      if (o := db.osoba(j)) and (o.reference or nau.get(N.normalizuj(j), {}).get("plus")))
        soupisky.append({"klub": klub, "hracu": len(hraci), "s_tvari": s_tvari, "zkratka": zkr.get(klub, "")})
    return {"osoby": osoby, "soupisky": soupisky, "skupiny": db.skupiny()}


class _JenKluby:
    """Názvy klubů (soupisky) a skupiny bez načtení celé databáze. Databaze() čte složky a osoba.txt všech
    ~1300 osob (na Macu desítky až stovky ms) – /api/stav a /api/akce (každý výběr popisku na obrazovce
    Popsat fotky) z ní potřebují jen názvy klubů a skupin (audit 4 G). Stejné pořadí i hledání jako Databaze."""
    skupiny = Databaze.skupiny
    najdi_klub = Databaze.najdi_klub

    def __init__(self):
        from . import databaze as D
        self.soupisky = {p.stem: None for p in sorted(D.SOUPISKY.glob("*.csv"))} if D.SOUPISKY.exists() else {}


def _akce_dict(a: N.Akce):
    # tým uložený pod starším zápisem názvu (jiná velikost písmen, bez diakritiky) = klub, jak je teď v databázi
    try:
        db = _JenKluby() if a.tymy else None
        tymy = [(db.najdi_klub(k) or k, b) for k, b in a.tymy] if db else []
    except Exception:
        tymy = list(a.tymy)
    return {"nazev": a.nazev, "popisek": a.popisek, "format_jmena": a.format_jmena, "zleva": a.zleva, "spojka": a.spojka,
            "skupiny": a.skupiny, "tymy": [{"klub": k, "barva": b} for k, b in tymy],
            "klicova_slova": a.klicova_slova, "prepsat_popisek": a.prepsat_popisek, "pole": a.pole(),
            "jazyk": a.jazyk, "dalsi": a.dalsi, "dresy": bool(a.dresy or a.tymy)}


def _mistni_souhrn():
    """Co je teď u mě: osoby, fotky, ke kontrole, verze, poslední synchronizace."""
    from .databaze import Databaze
    from . import kontrola as K
    from . import synchronizace as S
    db = Databaze()
    try:
        ke_kontrole = len(K.seznam(jen_kontrola=True))
    except Exception:
        ke_kontrole = 0
    try:
        posledni = float(S.nacti_stav().get("posledni", 0) or 0)
    except Exception:
        posledni = 0
    try:
        jmeno = S.nastaveni().get("jmeno", "")
    except Exception:
        jmeno = ""
    return {"jmeno": jmeno, "osob": len(db.osoby), "fotek": sum(len(o.reference) for o in db.osoby.values()), "ke_kontrole": ke_kontrole,
            "verze": (N.PROGRAM / "verze.txt").read_text().strip(), "posledni_sync": posledni}


def _dalsi_z_pozadavku(d):
    from .metadata import cista_hodnota, platny_tag
    dalsi = d.get("dalsi") if isinstance(d.get("dalsi"), dict) else {}
    return {str(k): cista_hodnota(v) for k, v in list(dalsi.items())[:40] if platny_tag(str(k)) and cista_hodnota(v)}


def sirka_obrazku(p):
    from .kompakt import delsi_strana
    return delsi_strana(p)


_DEKODOVANI = threading.Semaphore(2)
_DEKODOVANI_VELKE = threading.Semaphore(2)   # otevřená fotka (1600 px) nečeká ve frontě za náhledy seznamu


def _nahled_z_obrazu(img, v=360):
    h, w = img.shape[:2]
    m = cv2.resize(img, (w // 4, h // 4), interpolation=cv2.INTER_NEAREST) if max(h, w) > 4 * v else img
    k = v / max(m.shape[:2])
    if k < 1:
        m = cv2.resize(m, (round(m.shape[1] * k), round(m.shape[0] * k)), interpolation=cv2.INTER_AREA)
    return cv2.imencode(".jpg", m, [cv2.IMWRITE_JPEG_QUALITY, 82])[1].tobytes()


def _vyrob_nahled(p, st, velikost):
    """Náhled velikost px: velké fotky (Z8 = 45 Mpx) se dekódují rovnou zmenšené – podle rozměrů z hlavičky
    (ne podle velikosti souboru: jednobarevný 6000×6000 JPEG má pár set kB a v plné velikosti zabere stovky MB)."""
    sirka = sirka_obrazku(p)
    if sirka:
        redukce = next((r for f, r in ((8, cv2.IMREAD_REDUCED_COLOR_8), (4, cv2.IMREAD_REDUCED_COLOR_4),
                                       (2, cv2.IMREAD_REDUCED_COLOR_2)) if sirka / f >= velikost), cv2.IMREAD_COLOR)
    else:
        redukce = cv2.IMREAD_REDUCED_COLOR_8 if st.st_size > 2_000_000 else cv2.IMREAD_REDUCED_COLOR_4
    img = cv2.imread(str(p), redukce)
    if img is None:
        return None
    h, w = img.shape[:2]
    if max(h, w) < velikost and redukce != cv2.IMREAD_COLOR:       # příliš malé – načíst ostřeji
        img = cv2.imread(str(p), cv2.IMREAD_REDUCED_COLOR_2) if redukce == cv2.IMREAD_REDUCED_COLOR_8 else cv2.imread(str(p))
        if img is None:
            return None
        h, w = img.shape[:2]
    s = velikost / max(h, w)
    if s < 1:
        img = cv2.resize(img, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA)
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 82])[1].tobytes()


class Handler(BaseHTTPRequestHandler):
    timeout = 60                          # neúplný požadavek (slowloris) nedrží vlákno navždy

    def log_message(self, *a):
        pass

    def _hlavicky(self):
        for k, v in BEZPECNOSTNI_HLAVICKY.items():
            self.send_header(k, v)

    def _host_ok(self):
        port = self.server.server_address[1]
        return (self.headers.get("Host") or "") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def _origin_ok(self):
        o = self.headers.get("Origin")
        if not o:
            return True
        port = self.server.server_address[1]
        return o in (f"http://127.0.0.1:{port}", f"http://localhost:{port}")

    def _cookie_ok(self):
        from http.cookies import SimpleCookie
        try:
            c = SimpleCookie(self.headers.get("Cookie") or "")
        except Exception:
            return False
        m = c.get("popisky")
        return bool(m) and hmac.compare_digest(m.value, TOKEN)

    def _overeno(self, zmena):
        """True = požadavek smí projít. Jinak už odešle 403."""
        if not self._host_ok() or not self._origin_ok():
            self._json({"chyba": "Zakázáno."}, 403)
            return False
        # požadavek z jiného webu na localhostu (jiný port = „same-site“) neprojde ani jako GET
        sfs = self.headers.get("Sec-Fetch-Site")
        if sfs and sfs not in ("same-origin", "none"):
            self._json({"chyba": "Zakázáno."}, 403)
            return False
        if self.path.split("?")[0] in ("/", "/index.html"):
            if not VYZADOVAT_SPUSTECI_KLIC or self._cookie_ok():
                return True
            k = parse_qs(urlparse(self.path).query).get("k", [""])[0]
            if k and hmac.compare_digest(k, SPUSTECI_KLIC):
                return True
            self._json({"chyba": "Zakázáno."}, 403)
            return False
        ok = self._cookie_ok()
        if zmena:
            ok = ok and hmac.compare_digest(self.headers.get("X-Popisky-Token") or "", TOKEN)
        if not ok:
            self._json({"chyba": "Zakázáno."}, 403)
        return ok

    def do_OPTIONS(self):                       # žádný CORS – cizí stránky nedostanou nic
        self._json({"chyba": "Zakázáno."}, 403)

    def do_PUT(self):
        self._json({"chyba": "Zakázáno."}, 403)

    do_DELETE = do_PATCH = do_PUT

    def _json(self, data, kod=200):
        b = json.dumps(data, ensure_ascii=False).encode("utf-8")
        t0 = getattr(self, "_t0", None)
        if t0 is not None and time.time() - t0 > POMALE_S:       # pomalá odpověď → do diagnostiky (Nahlásit problém)
            try:
                from . import diagnostika as DG
                DG.zapis(f"pomalé: {self.command} {urlparse(self.path).path} {time.time() - t0:.1f} s"
                         + (" (synchronizace běží)" if SYNC.bezi else "") + (" (prohledávání běží)" if _prepocet_bezi() else ""))
            except Exception:
                pass
        self.send_response(kod)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self._hlavicky()
        self.end_headers()
        self.wfile.write(b)

    def _prazdny(self):
        b = base64.b64decode("R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7")
        self.send_response(200)
        self.send_header("Content-Type", "image/gif")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self._hlavicky()
        self.end_headers()
        self.wfile.write(b)

    def _obrazek(self, p, velikost):
        st = p.stat()
        klic = (str(p), st.st_size, st.st_mtime_ns, velikost)
        # okno si náhled pamatuje: stejná fotka (velikost, čas změny) = 304 bez dekódování 45Mpx JPEGu
        etag = f'"{st.st_size:x}-{st.st_mtime_ns:x}-{velikost}"'
        if self.headers.get("If-None-Match") == etag:
            self.send_response(304)
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", "no-cache")
            self._hlavicky()
            self.end_headers()
            return
        mp = _mezipamet_nahledu(velikost)
        b = mp.get(klic)
        if b is None:
            with (_DEKODOVANI_VELKE if velikost >= 1000 else _DEKODOVANI):   # nejvýš 2 najednou – nesmí brát CPU popisování fotek
                b = mp.get(klic) or _vyrob_nahled(p, st, velikost)
            if b is None:
                return self._json({"chyba": "nelze načíst"}, 404)
            mp.put(klic, b)
        self._jpeg(b, etag)

    def _jpeg(self, b, etag=None):
        self.send_response(200)
        self.send_header("Content-Type", "image/jpeg")
        self.send_header("Content-Length", str(len(b)))
        if etag:
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", "no-cache")
        else:
            self.send_header("Cache-Control", "no-store")
        self._hlavicky()
        self.end_headers()
        self.wfile.write(b)

    def _db_nahrat(self, cil_nazev="import_databaze.zip", nahled=True):
        """Tělo požadavku = surový .zip (bez base64). Vrátí náhled sloučení."""
        from .sdileni import ChybaSdileni, sloucit
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0 or n > MAX_NAHRANI:
                return self._json({"chyba": _("Balíček je příliš velký.")}, 413)
            cil = N.MEZIPAMET / cil_nazev
            cil.parent.mkdir(parents=True, exist_ok=True)
            with open(cil, "wb") as f:
                zbyva = n
                while zbyva > 0:
                    kus = self.rfile.read(min(zbyva, 1 << 20))
                    if not kus:
                        break
                    f.write(kus)
                    zbyva -= len(kus)
            if not nahled:
                return self._json({"ok": True})
            self._json(sloucit(cil, provest=False))
        except ChybaSdileni as e:
            self._json({"chyba": str(e)}, 400)
        except FileNotFoundError:
            self._json({"chyba": _("Nenalezeno.")}, 404)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError, json.JSONDecodeError) as e:
            self._json({"chyba": str(e) if isinstance(e, ValueError) else _("Neplatný požadavek.")}, 400)
        except Exception as e:
            traceback.print_exc()
            from . import diagnostika as DG
            DG.zapis_vyjimku(f"server {self.path.split('?')[0]}", e)
            self._json({"chyba": str(e)}, 500)

    def _telo(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n < 0 or n > MAX_TELO:
            raise ValueError(_("Požadavek je příliš velký."))
        if n and "application/json" not in (self.headers.get("Content-Type") or ""):
            raise ValueError("Content-Type")
        d = json.loads(self.rfile.read(n) or b"{}")
        if not isinstance(d, dict):
            raise ValueError("JSON")
        return d

    def do_GET(self):
        self._t0 = time.time()
        if not self._overeno(zmena=False):
            return
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path in ("/", "/index.html"):
                b = (UI / "index.html").read_bytes().replace(b"__POPISKY_TOKEN__", TOKEN.encode())
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(b)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Security-Policy", CSP)
                self.send_header("Set-Cookie", f"popisky={TOKEN}; Path=/; HttpOnly; SameSite=Strict")
                self._hlavicky()
                self.end_headers()
                self.wfile.write(b)
            elif u.path == "/api/stav":
                db = _JenKluby()                  # jen skupiny a kluby – ne celá databáze (audit 4 G)
                self._json({"akce": [p.stem for p in N.seznam_akci()], "vzory": _vzory_nezmenene(),
                            "skupiny": db.skupiny(),
                            "kluby": list(db.soupisky), "vstup": str(_vychozi_vstup()),
                            "zkratky": _zkratky_pm(),
                            "oblibene_akce": _oblibene_akce(),
                            "nove_lide": _pocet_novych(),
                            "hlaseni_moje_nove": _hlaseni_moje_nove(),
                            "mac": sys.platform == "darwin",
                            "jazyk": N.nacti_nastaveni()["JAZYK"],
                            "jazyk_popisku": N.jazyk_popisku(),
                            "jazyk_popisku_dotaz": str(N.nacti_nastaveni().get("JAZYK_POPISKU_DOTAZ", "")) == "ano",
                            "na_miste": str(N.nacti_nastaveni()["ZAPIS_DO_ORIGINALU"]).lower() in ("ano", "a", "yes", "1", "true"),
                            "publikum_od": N.nacti_nastaveni().get("PUBLIKUM_OD", 20),
                            "ucit_samo": str(N.nacti_nastaveni().get("UCIT_SE_SAMO", "ano")).lower() in ("ano", "a", "yes", "1", "true"),
                            "pruvodce": str(N.nacti_nastaveni()["PRUVODCE_HOTOVO"]).lower() in ("ano", "a", "yes", "1", "true"),
                            "aktualizace": _je_aktualizace(),
                            "moje": {k: N.nacti_nastaveni()[k] for k in ("MOJE_AUTOR", "MOJE_PRAVA", "MOJE_ZDROJ")},
                            "znacky": str(N.nacti_nastaveni().get("ZNACKY", "<>")),
                            "spravce": _jsem_spravce(), "k_vyrizeni": _k_vyrizeni(),
                            "vzhled": str(N.nacti_nastaveni().get("VZHLED", "auto")),
                            "spravce_oznameno": str(N.nacti_nastaveni().get("SPRAVCE_OZNAMENO", "")) == "ano",
                            "moje_dotaz": str(N.nacti_nastaveni().get("MOJE_DOTAZ", "")) == "ano"})
            elif u.path == "/api/akce":
                self._json(_akce_dict(N.nacti_akci(bezpecna_akce(q.get("nazev")))))
            elif u.path == "/api/akce/smazane":
                from . import popisky_sprava as PS
                self._json({"smazane": PS.smazane()})
            elif u.path == "/api/velikost":
                from .kompakt import prehled_velikosti
                self._json(prehled_velikosti())
            elif u.path == "/api/hlaseni/moje":
                from . import hlaseni as HL
                self._json({"hlaseni": HL.moje()})
            elif u.path == "/api/kontrola/seznam":
                from . import kontrola as K
                vse = K.seznam(limit=100000)          # jeden průchod záznamy (dřív dva)
                fot = K.seznam(q.get("akce")) if q.get("akce") else vse
                if q.get("jen") == "1":
                    fot = [x for x in fot if x["kontrola"]]
                if q.get("pocty") == "1":            # jen počty po akcích (odznak v menu) – bez seznamu fotek (audit 4 G)
                    fot = []
                else:                                # nejdřív fotky, jejichž určení vyřeší nejvíc dalších (2.9.1)
                    fot = K.serad_podle_prinosu(fot)
                self._json({"fotky": fot[:3000], "akce": K.akce_se_zaznamy(vse)})
            elif u.path == "/api/kontrola/hromadne":
                from . import kontrola as K
                self._json(dict(K.HROMADNE))
            elif u.path == "/api/kontrola/detail":
                from . import kontrola as K
                try:
                    if not ULOHA.bezi and not K.PREPOCET["bezi"]:
                        try:
                            K.prehodnot(q["id"])          # mezitím přibyly fotky / naučené tváře -> poznat znovu
                        except K.ChybaKontroly:
                            raise
                        except Exception as e:
                            print("prehodnot:", e)
                    self._json(K.detail(q["id"]))
                except K.ChybaKontroly as e:
                    self._json({"chyba": str(e)}, 404)
            elif u.path == "/api/zapis/z_mobilu":
                from . import mobil as M
                from . import zapis_mobil as ZM
                try:
                    self._json(ZM.stav() | (ZM.ukaz_odkaz() if q.get("odkaz") == "1" else {}))
                except M.ChybaMobilu as e:
                    self._json({"chyba": str(e)}, 400)
            elif u.path == "/api/zapis/z_mobilu/nahled":
                from . import zapis_mobil as ZM
                try:
                    p = ZM.soubor_nahledu(q.get("id"))
                except ValueError:
                    p = None
                if not p:
                    return self._json({"chyba": "nenalezeno"}, 404)
                self._obrazek(p, int(q.get("v", 1600)) if str(q.get("v", "")).isdecimal() else 1600)
            elif u.path == "/api/zapis/historie":
                from . import historie_soupisek as HS
                self._json({"historie": HS.seznam()})
            elif u.path == "/api/zapis/historie/detail":
                from . import historie_soupisek as HS
                try:
                    self._json(HS.nacti(str(q.get("id", ""))))
                except ValueError as e:
                    self._json({"chyba": _(str(e))}, 404)
            elif u.path == "/api/zapis/historie/nahled":
                from . import historie_soupisek as HS
                p = HS.nahled(str(q.get("id", "")))
                if not p:
                    return self._json({"chyba": "nenalezeno"}, 404)
                self._obrazek(p, int(q.get("v", 1600)) if str(q.get("v", "")).isdecimal() else 1600)
            elif u.path == "/api/kontrola/obrazek":
                from . import kontrola as K
                try:
                    p = K.cesta_fotky(K.nacti(q["id"]))
                except K.ChybaKontroly:
                    return self._json({"chyba": "nenalezeno"}, 404)
                if not p.is_file():
                    return self._json({"chyba": "nenalezeno"}, 404)
                self._obrazek(p, int(q.get("v", 1600)) if str(q.get("v", "")).isdecimal() else 1600)
            elif u.path == "/api/navod":
                jaz = str(q.get("jazyk", "cs"))
                jaz = jaz if jaz in ("cs", "en", "sk", "hu") else "cs"
                self._json({"text": navod_text(jaz)})
            elif u.path == "/api/rozlozeni":
                try:
                    self._json(json.loads(ROZLOZENI.read_text(encoding="utf-8")))
                except Exception:
                    self._json({})
            elif u.path == "/api/muj_popisek":
                from .pm import muj_popisek
                self._json(muj_popisek())
            elif u.path == "/api/sablony":
                from . import sablony as SB
                self._json({"sablony": SB.seznam(), "vychozi": SB.vychozi()})
            elif u.path == "/api/sablona":
                from . import sablony as SB
                d = SB.nacti(q.get("nazev") or "")
                self._json(d if d is not None else {"chyba": _("Šablona neexistuje.")}, 200 if d is not None else 404)
            elif u.path == "/api/sdileni":
                self._json(_sdileni_info())
            elif u.path == "/api/sdileni_stav":          # lehký dotaz pro ukazatel v bočním panelu (každých pár sekund)
                from . import synchronizace as S
                st = S.nacti_stav()
                self._json({"nastaveno": S.nastaveno(), "posledni": st.get("posledni"), "bezi": SYNC.bezi,
                            "chyba": SYNC.chyba or st.get("chyba", ""), "vysledek": SYNC.vysledek})
            elif u.path == "/api/zije":
                global POSLEDNI_ZNAMKA
                POSLEDNI_ZNAMKA = time.time()
                self._json({"ok": True})
            elif u.path == "/api/vysledky":
                # fotky, které mezitím zmizely z disku, vypadnou; čte se mimo zámek přehledu (audit 4 G)
                self._json({"vysledky": obnov_prehled(zmizele=True)})
            elif u.path == "/api/kontrola/prepocet":
                from . import kontrola as K
                self._json(dict(K.PREPOCET))
            elif u.path == "/api/podobna_jmena":
                from .duplicity import podobna_jmena
                self._json({"jmena": podobna_jmena(str(q.get("jmeno", ""))[:120])})
            elif u.path == "/api/sprava_sdileni":
                from . import opravy as O
                from .duplicity import najdi as duplicity
                self._json({**O.prehled(), "duplicity": duplicity()})
            elif u.path == "/api/novinky":
                self._json(_novinky())
            elif u.path == "/api/aktualizace":
                self._json(_aktualizace_info())
            elif u.path == "/api/prubeh":
                self._json(ULOHA.stav(int(q.get("od_log", 0)), int(q.get("od_vys", 0))))
            elif u.path == "/api/databaze":
                self._json(_databaze())
            elif u.path == "/api/prehled":
                from .sprava import prehled
                d = prehled()
                d["znak_kodu"] = N.nacti_nastaveni()["ZNAK_KODU"]
                self._json(d)
            elif u.path == "/api/fotky":
                from .sprava import fotky_s_pocty
                self._json(fotky_s_pocty(q["jmeno"]))
            elif u.path == "/api/nauceno":
                from .sprava import naucene_osoby
                self._json(naucene_osoby(str(q.get("jmeno", ""))))
            elif u.path == "/api/vyrez":
                from .sprava import cesta_vyrezu
                p = cesta_vyrezu(str(q.get("jmeno", "")), str(q.get("typ", "")), str(q.get("id", "")))
                if not p:
                    return self._json({"chyba": "nenalezeno"}, 404)
                self._obrazek(p, 112)
            elif u.path == "/api/foto":
                from .sprava import cesta_fotky
                p = cesta_fotky(q["jmeno"], q["soubor"])
                if not p:
                    return self._json({"chyba": "nenalezeno"}, 404)
                self._obrazek(p, 220)
            elif u.path == "/api/koncept":
                try:
                    k = json.loads(KONCEPT.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    k = None
                self._json({"koncept": k if isinstance(k, dict) else None})
            elif u.path == "/api/oblibene":
                from . import oblibene
                self._json(oblibene.nacti())
            elif u.path == "/api/mobil":
                from . import mobil as M
                if not _jsem_spravce():
                    return self._json({"chyba": _("Tohle smí jen správce.")}, 403)
                self._json(M.stav(s_odkazem=q.get("odkaz") == "1"))
            elif u.path == "/api/role":
                from . import spravci as SP
                self._json({"spravce": _jsem_spravce(), "hlavni": SP.jsem_hlavni() if _jsem_spravce() else False,
                            "oznameno": str(N.nacti_nastaveni().get("SPRAVCE_OZNAMENO", "")) == "ano"})
            elif u.path == "/api/uceni/navrhy":
                from . import uceni as U
                self._json(U.navrhy(s_pm=q.get("pm") == "1"))
            elif u.path == "/api/uceni/prehled":
                from . import uceni as U
                self._json(U.prehled_uceni())
            elif u.path == "/api/zameny":
                from . import zameny
                self._json({"zameny": zameny.prehled()})
            elif u.path == "/api/samouceni":
                from . import samouceni
                self._json(samouceni.prehled())
            elif u.path == "/api/samouceni/tvar":
                from . import samouceni
                p = samouceni.cesta(q.get("id", ""))
                if not p or not p.is_file():
                    return self._json({"chyba": "nenalezeno"}, 404)
                self._obrazek(p, 112)
            elif u.path == "/api/priprava":
                from . import priprava
                self._json(priprava.prehled(str(q.get("akce", ""))))
            elif u.path == "/api/uceni/tvar":
                from . import kontrola as K
                from . import uceni as U
                try:
                    self._jpeg(U.vyrez_jpeg(q.get("z", ""), int(q.get("i", -1))))
                except K.ChybaKontroly:
                    self._prazdny()
            elif u.path == "/api/misto":
                from . import uklid
                self._json(uklid.prehled())
            elif u.path == "/api/zaloha_repa":
                if not _jsem_spravce():
                    return self._json({"chyba": _("Tohle smí jen správce.")}, 403)
                from . import zaloha_repa as ZR
                from . import spravci as SP
                self._json({"zalohy": ZR.seznam(), "hlavni": SP.jsem_hlavni(), "slozka": str(ZR.SLOZKA)})
            elif u.path == "/api/podezrele":
                if not _jsem_spravce():
                    return self._json({"chyba": _("Tohle smí jen správce.")}, 403)
                from . import podezrele as PZ
                self._json(PZ.prehled())
            elif u.path == "/api/diagnoza_uceni":
                from . import diagnoza_uceni as DU
                self._json(DU.rozbor(q.get("jmeno", "")))
            elif u.path == "/api/kvalita":
                if not _jsem_spravce():
                    return self._json({"chyba": _("Tohle smí jen správce.")}, 403)
                from . import kvalita as KV
                self._json(KV.kontrola())
            elif u.path in ("/api/zdravi", "/api/zdravi/kluby"):
                if not _jsem_spravce():
                    return self._json({"chyba": _("Tohle smí jen správce.")}, 403)
                from . import zdravi as ZD
                self._json(ZD.kluby() if u.path.endswith("kluby") else ZD.prehled())
            elif u.path in ("/api/statistiky", "/api/sdilene_osoby"):
                from . import synchronizace as S
                from . import statistiky as ST
                if not _jsem_spravce():
                    return self._json({"chyba": _("Tohle smí jen správce.")}, 403)
                rychle, obnovit = q.get("rychle") == "1", q.get("obnovit") == "1"
                try:
                    if u.path.endswith("sdilene_osoby"):
                        return self._json({"data": S.sdilene_osoby(obnovit, jen_mezipamet=rychle), "chyba": ""})
                    tym, chyba = S.statistiky_tymu(obnovit, jen_mezipamet=rychle), ""
                    sdilene = S.sdilene_osoby(False, jen_mezipamet=True)
                except S.ChybaSynchronizace as e:
                    tym, sdilene, chyba = None, None, str(e)
                ST.uloz_ted()
                try:
                    from . import rozbor as RZ
                    rozbor = RZ.rozbor()
                except Exception:
                    traceback.print_exc()
                    rozbor = None
                ja = ST.nacti()
                ja.pop("omyly_osob", None)
                import datetime as _dt
                obdobi = {"tyden": ST._tyden(), "mesic": ST._mesic(),
                          "tydny": [ST._tyden(_dt.date.today() - _dt.timedelta(weeks=i)) for i in range(11, -1, -1)]}
                self._json({"tym": tym, "chyba": chyba, "ja": ja, "mistni": _mistni_souhrn(), "rozbor": rozbor, "obdobi": obdobi,
                            "sdilene": {k: sdilene[k] for k in ("celkem", "skupiny", "bez_seznamu")} if sdilene else None})
            elif u.path == "/api/nahled":
                if q.get("cesta"):
                    p = Path(q["cesta"]).resolve()
                    if str(p) not in POVOLENE_NAHLEDY:
                        return self._json({"chyba": "nenalezeno"}, 404)
                    if not p.exists():                     # fotku mezitím někdo přesunul/smazal → prázdný náhled
                        return self._prazdny()
                else:
                    p = (N.HOTOVO / q["akce"] / q["soubor"]).resolve()
                    if N.HOTOVO.resolve() not in p.parents or not p.exists():
                        return self._json({"chyba": "nenalezeno"}, 404)
                self._obrazek(p, 360)
            else:
                self._json({"chyba": "nenalezeno"}, 404)
        except FileNotFoundError:
            self._json({"chyba": _("Nenalezeno.")}, 404)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError, json.JSONDecodeError) as e:
            self._json({"chyba": str(e) if isinstance(e, ValueError) else _("Neplatný požadavek.")}, 400)
        except Exception as e:
            traceback.print_exc()
            from . import diagnostika as DG
            DG.zapis_vyjimku(f"server {self.path.split('?')[0]}", e)
            self._json({"chyba": str(e)}, 500)

    def do_POST(self):
        self._t0 = time.time()
        if not self._overeno(zmena=True):
            return
        u = urlparse(self.path)
        if u.path.startswith(("/api/kontrola", "/api/sprava", "/api/uceni")):
            PRACE["posledni"] = time.time()
        if u.path.startswith(("/api/sprava", "/api/zapis/uloz", "/api/import_kody", "/api/export_kody", "/api/soupiska", "/api/akce",
                              "/api/kontrola/uloz", "/api/uceni/pojmenovat")):   # audit 7 P: i nový hráč z Učení
            try:                                   # soubory pro PM (export/Code replacements) se po změně přepíšou samy
                from .pm import obnov_cr_pozdeji
                obnov_cr_pozdeji(3.0)
            except Exception:
                pass
        # 2.8.4: zápisy do databáze (soupisky, kódy PM, osoby) jen jeden po druhém – dva souběžné zápisy
        # (okno + synchronizace na pozadí) dřív uměly přepsat soupisku useknutou verzí
        if u.path.startswith(ZAPISY_DB):
            with N.ZAMEK_DB:
                N.zaznamenej_zmenu()               # audit 2 B: změna z okna během synchronizace se nahraje
                return self._do_post_telo(u)
        return self._do_post_telo(u)

    def _doplnit_rozbor(self, r, zpusob, hid, nazev):
        """Co k přečtenému zápisu potřebuje okno: náhled, kluby v databázi a jejich zkratky."""
        from . import historie_soupisek as HS
        from .pm import nacti_zkratky
        return r | {"zpusob": zpusob, "hid": hid, "nahled": bool(HS.nahled(hid)), "puvodni_soubor": nazev,
                    "kluby": sorted(Databaze().soupisky), "zkratky": nacti_zkratky()}

    def _rozbor_z_mobilu(self, zid):
        from . import historie_soupisek as HS
        from . import zapis as ZA
        from . import zapis_mobil as ZM
        hid = HS.nove_id()
        try:
            slova, zpusob = ZM.slova(zid)
            r = ZA.navrh(slova)
            HS.uloz_nahled(hid, ZM.nahled(zid))
        except ValueError as e:
            return self._json({"chyba": _(str(e))}, 400)
        except Exception as e:  # noqa: BLE001
            from . import diagnostika as DG
            DG.zapis_vyjimku("rozbor zápisu", e)
            return self._json({"chyba": _("Zápis se nepodařilo přečíst: {e}", e=e)}, 400)
        self._json(self._doplnit_rozbor(r, zpusob, hid, _("zápis z mobilu")) | {"z_mobilu": zid})

    def _do_post_telo(self, u):
        if u.path == "/api/db_nahrat":
            return self._db_nahrat()
        if u.path == "/api/zaloha/nahrat":
            return self._db_nahrat(cil_nazev="obnova.zip", nahled=False)
        try:
            d = self._telo()
            if u.path == "/api/akce":
                nazev = "".join(c for c in d["nazev"].strip() if c not in '/\\:*?"<>|').strip()
                if not nazev:
                    return self._json({"chyba": _("Zadej název akce.")}, 400)
                a = N.Akce(nazev=nazev, popisek=N.normalizuj_znacky(str(d.get("popisek", ""))),
                           format_jmena=N.normalizuj_format(str(d.get("format_jmena") or "")) or "{jmeno} ({popis})",
                           zleva=d.get("zleva", "(zleva)"), spojka=d.get("spojka") or "a", skupiny=d.get("skupiny") or ["vše"],
                           tymy=list({t["klub"]: (t["klub"], t.get("barva", "")) for t in d.get("tymy", [])
                                  if t.get("klub")}.values())[:2],     # 2.8.6: zápas = nejvýš dva týmy
                           klicova_slova=d.get("klicova_slova", []),
                           prepsat_popisek=bool(d.get("prepsat_popisek", True)),
                           jazyk=str(d.get("jazyk") or "") if str(d.get("jazyk") or "") in ("cs", "sk", "en", "hu", "ap") else "",
                           dalsi=_dalsi_z_pozadavku(d), dresy=bool(d.get("dresy")),
                           **{k: str((d.get("pole") or {}).get(k, "")).strip() for k in
                              ("mesto", "kraj", "zeme", "zdroj", "autor", "prava", "nalehavost", "instrukce")})
                if not a.dresy:
                    a.tymy = []                       # bez čísel dresů nemají týmy smysl
                a.tymy = _tymy_dnes(a.tymy)
                N.uloz_akci(a, bezpecna_akce(nazev))
                from . import oblibene
                oblibene.zaznamenej(a)
                KONCEPT.unlink(missing_ok=True)       # uložený popisek už není rozpracovaný
                self._json({"ok": True, "nazev": nazev})
            elif u.path in ("/api/akce/smazat_vzory", "/api/akce/obnovit_vic"):
                from . import kontrola as K
                from . import popisky_sprava as PS
                nazvy = [str(x) for x in d.get("nazvy") or []][:500]
                with _ULOHA_START:
                    if ULOHA.bezi or K.PREPOCET["bezi"]:
                        return self._json({"chyba": _("Právě se zpracovávají fotky – chvilku počkej.")}, 409)
                    if u.path.endswith("smazat_vzory"):   # jen nezměněné vzory, vlastní popisek nikdy
                        hotovo = [n for n in _vzory_nezmenene() if n in nazvy]
                        for n in hotovo:
                            PS.smaz(n)
                    else:
                        hotovo = PS.obnov_vic(nazvy)
                self._json({"ok": True, "hotovo": hotovo, "smazane": PS.smazane()})
            elif u.path in ("/api/akce/prejmenovat", "/api/akce/smazat", "/api/akce/obnovit"):
                from . import kontrola as K
                from . import popisky_sprava as PS
                nazev = str(d.get("nazev") or "")
                with _ULOHA_START:                    # popis ani přepočet mezitím nezačne se starým názvem
                    if ULOHA.bezi or K.PREPOCET["bezi"]:
                        return self._json({"chyba": _("Právě se zpracovávají fotky – chvilku počkej.")}, 409)
                    if u.path.endswith("smazat"):
                        PS.smaz(nazev)
                    elif u.path.endswith("obnovit"):
                        PS.obnov(nazev)
                    else:
                        nazev = PS.prejmenuj(nazev, d.get("novy"))
                        with ULOHA.zamek:
                            for v in ULOHA.vysledky:
                                if v.get("akce") == str(d["nazev"]):
                                    v["akce"] = nazev
                self._json({"ok": True, "nazev": nazev, "smazane": PS.smazane()})
            elif u.path == "/api/spustit":
                from . import kontrola as K
                vstup = Path(str(d.get("vstup") or N.VSTUP))
                if not vstup.is_dir():
                    return self._json({"chyba": _("Složka {s} neexistuje.", s=vstup)}, 400)
                akce_nazev = str(d.get("akce") or "")
                if not bezpecna_akce(akce_nazev).exists():         # ověřit dřív, než se úloha označí jako běžící
                    return self._json({"chyba": _("Nenalezeno.")}, 404)
                chyba = _zaber_ulohu("popis", lambda: _("Právě se synchronizuje sdílená databáze – chvilku počkej.") if SYNC.bezi
                                     else _("Už něco běží.") if K.PREPOCET["bezi"] else None)
                if chyba:
                    return self._json({"chyba": chyba}, 409)
                _zapamatuj_vstup(vstup)
                nanecisto = bool(d.get("nanecisto"))
                ULOHA.hlida = bool(d.get("hlidat")) and not nanecisto
                ULOHA.nanecisto = nanecisto
                na_miste = d.get("na_miste")
                if na_miste is None:
                    na_miste = str(N.nacti_nastaveni()["ZAPIS_DO_ORIGINALU"]).lower() in ("ano", "a", "yes", "1", "true")
                threading.Thread(target=_popis_bez, daemon=True,
                                 args=(akce_nazev, vstup, bool(d.get("znovu")), bool(d.get("hlidat")) and not nanecisto,
                                       bool(na_miste), nanecisto)).start()
                self._json({"ok": True})
            elif u.path == "/api/naucit":
                if _zaber_ulohu("uceni"):
                    return self._json({"chyba": _("Už něco běží.")}, 409)
                threading.Thread(target=_uceni, daemon=True).start()
                self._json({"ok": True})
            elif u.path == "/api/zastavit":
                ULOHA.stop = True
                self._json({"ok": True})
            elif u.path == "/api/otevrit":
                from .kontrola import KE_SMAZANI
                from .zaloha import SLOZKA as ZALOHY
                mapa = {"databaze": N.DATABAZE, "tvare": N.TVARE, "soupisky": N.SOUPISKY, "ke_smazani": KE_SMAZANI,
                        "zalohy": ZALOHY,
                        "hotovo": N.HOTOVO, "vstup": N.VSTUP, "akce": N.AKCE}
                if d.get("co") == "cr":                       # soubory pro PM, které se samy aktualizují
                    from .pm import obnov_cr, CR_SLOZKA
                    obnov_cr()
                    mapa["cr"] = CR_SLOZKA
                cil = mapa.get(d.get("co"))
                if d.get("co") == "hotovo" and d.get("akce"):
                    cil = (N.HOTOVO / str(d["akce"])).resolve()
                    if cil.parent != N.HOTOVO.resolve():
                        cil = None
                if d.get("co") == "soubor_zapisu":            # uložený soubor pro PM ze Soupisky ze zápisu – ukázat ve Finderu
                    f = SOUBOR_PM["ulozeny"]
                    if not f or not f.is_file():
                        return self._json({"chyba": _("Nenalezeno.")}, 404)
                    _ukaz_soubor(f)
                    return self._json({"ok": True})
                if d.get("cesta"):
                    cil = Path(str(d["cesta"])).expanduser()
                    if cil.is_absolute() and not cil.exists():      # audit 7 W: odpojený disk / smazaná složka – říct to, ne mlčet
                        return self._json({"chyba": _("Složka {s} neexistuje.", s=cil)}, 400)
                    # otevírají se jen složky (ne programy, .app ani skripty)
                    if (not cil.is_absolute() or not cil.is_dir() or cil.suffix.lower() in (".app", ".bundle", ".pkg", ".command", ".prefpane", ".saver", ".workflow", ".plugin", ".kext", ".framework", ".mpkg", ".action", ".scptd", ".appex", ".xpc",
                                                                                     ".qlgenerator", ".mdimporter", ".wdgt", ".component", ".service")
                            or (cil / "Contents" / "Info.plist").exists()):    # žádné balíčky (aplikace, rozšíření)
                        cil = None
                if cil:
                    _otevri(cil)
                self._json({"ok": True})
            elif u.path == "/api/export_popisek":
                from .pm import export_sablony
                cil = export_sablony(N.nacti_akci(bezpecna_akce(d.get("akce"))))
                _ukaz_soubor(cil)
                self._json({"ok": True, "cesta": str(cil), "soubor": cil.name})
            elif u.path == "/api/import_popisek":
                from .metadata import ExifTool
                from .pm import import_sablony
                pripona = Path(d.get("nazev_souboru", "x.xmp")).suffix.lower() or ".xmp"
                if pripona not in (".xmp", ".jpg", ".jpeg"):
                    return self._json({"chyba": _("Podporované soubory: .XMP šablona nebo .JPG fotka.")}, 400)
                tmp = N.MEZIPAMET / f"import{pripona}"
                tmp.write_bytes(base64.b64decode(d["data"]))
                et = ExifTool()
                try:
                    r = import_sablony(tmp, et)
                finally:
                    et.zavri()
                    tmp.unlink(missing_ok=True)
                if not r["popisek"] and not r["klicova_slova"] and not r["pole"] and not r.get("dalsi"):
                    return self._json({"chyba": _("V souboru jsem nenašel popisek ani klíčová slova.")}, 400)
                self._json(r)
            elif u.path in ("/api/sablona", "/api/sablona/smaz", "/api/sablona/vychozi"):
                from . import sablony as SB
                try:
                    if u.path == "/api/sablona":
                        n = SB.uloz(d.get("nazev"), d.get("data"), d.get("vychozi"))
                    elif u.path == "/api/sablona/smaz":
                        SB.smaz(d.get("nazev")); n = ""
                    else:
                        SB.nastav_vychozi(d.get("nazev") or ""); n = d.get("nazev") or ""
                except ValueError as e:
                    return self._json({"chyba": _(str(e))}, 400)
                self._json({"ok": True, "nazev": n, "sablony": SB.seznam(), "vychozi": SB.vychozi()})
            elif u.path == "/api/muj_popisek":
                from .metadata import ExifTool
                from .pm import import_sablony, nastav_muj_popisek
                pripona = Path(d.get("nazev_souboru", "x.xmp")).suffix.lower() or ".xmp"
                if pripona not in (".xmp", ".jpg", ".jpeg"):
                    return self._json({"chyba": _("Podporované soubory: .XMP šablona nebo .JPG fotka.")}, 400)
                tmp = N.MEZIPAMET / f"muj{pripona}"
                tmp.parent.mkdir(parents=True, exist_ok=True)
                tmp.write_bytes(base64.b64decode(d["data"]))
                et = ExifTool()
                try:
                    r = import_sablony(tmp, et)
                finally:
                    et.zavri()
                    tmp.unlink(missing_ok=True)
                if not r["popisek"]:
                    return self._json({"chyba": _("V souboru jsem nenašel popisek ani klíčová slova.")}, 400)
                mp, doplneno = nastav_muj_popisek(r)
                self._json({"ok": True, "muj_popisek": mp, "doplneno": doplneno})
            elif u.path == "/api/muj_popisek/obnovit":
                from .pm import smaz_muj_popisek
                self._json({"ok": True, "muj_popisek": smaz_muj_popisek()})
            elif u.path == "/api/export_kody":
                from .pm import export_kodu
                from .pm import cista_zkratka
                pary = [(t["klub"], cista_zkratka(t["zkratka"])) for t in d.get("kluby", []) if cista_zkratka(t.get("zkratka", ""))]
                if not pary:
                    return self._json({"chyba": _("Chybí zkratka.")}, 400)
                # víc sportů = soubor pro každý sport (stejné písmeno v hokeji a fotbale se v PM nepřepíše)
                from . import sporty as SPT
                from . import databaze as _DBM
                db_ = _DBM.Databaze()
                mapa_ = SPT.nacti_kluby()
                po_sportech = {}
                for kl, zk in pary:
                    po_sportech.setdefault(SPT.sport_klubu(kl, db_, mapa_)[0] or "", []).append((kl, zk))
                if len(po_sportech) == 1 or len(pary) == 1:
                    cile = [export_kodu(pary)]
                else:
                    cile = [export_kodu(p, nazev=(sp or _("bez sportu"))) for sp, p in sorted(po_sportech.items())]
                _ukaz_soubor(cile[0])
                self._json({"ok": True, "cesta": str(cile[0]), "soubor": ", ".join(c.name for c in cile),
                            "soubory": [c.name for c in cile]})
            elif u.path == "/api/zrusit_nacteni":
                # „Načíst a rozpoznat“ bez zápisu: zahodit výsledky; záznamy jen načtených fotek zmizí i z Kontroly
                from . import kontrola as K
                with ULOHA.zamek:
                    if ULOHA.bezi:
                        return self._json({"chyba": _("Počkej, až zpracování doběhne.")}, 409)
                    smazano = 0
                    for v in ULOHA.vysledky:
                        if not v.get("nacteno") or not v.get("id"):
                            continue
                        try:
                            z = K.nacti(v["id"])
                        except Exception:
                            continue
                        if z.get("nanecisto"):
                            K._zaznam_cesta(v["id"]).unlink(missing_ok=True)
                            smazano += 1
                    ULOHA.vysledky, ULOHA.log, ULOHA.hotovo, ULOHA.celkem = [], [], 0, 0
                self._json({"ok": True, "zahozeno": smazano})
            elif u.path == "/api/oblibeny_popisek":
                nazev = str(d.get("nazev") or "")[:200]
                obl = [x for x in _oblibene_akce() if x != nazev]
                if d.get("zap") and nazev:
                    obl.insert(0, nazev)
                N.nastav_hodnotu("OBLIBENE_POPISKY", json.dumps(obl, ensure_ascii=False))
                self._json({"oblibene": obl})
            elif u.path == "/api/zapis/rozbor":
                import base64 as _b64
                from . import zapis as ZA
                z_mobilu = str(d.get("z_mobilu") or "")
                if z_mobilu:
                    return self._rozbor_z_mobilu(z_mobilu)
                nazev = Path(str(d.get("nazev_souboru") or "zapis.jpg")).name
                pripona = Path(nazev).suffix.lower()
                if pripona not in ZA.PRIPONY_FOTO | {".pdf"}:
                    return self._json({"chyba": _("Nahraj fotku (JPG, HEIC, PNG) nebo PDF zápisu.")}, 400)
                try:
                    data = _b64.b64decode(str(d.get("data") or ""), validate=False)
                except Exception:
                    return self._json({"chyba": _("Soubor se nepodařilo přečíst.")}, 400)
                if not data:
                    return self._json({"chyba": _("Soubor se nepodařilo přečíst.")}, 400)
                tmp = N.MEZIPAMET / f"zapis{pripona}"
                tmp.parent.mkdir(parents=True, exist_ok=True)
                tmp.write_bytes(data)
                from . import historie_soupisek as HS
                hid = HS.nove_id()
                try:
                    slova, zpusob = ZA.extrahuj_slova(tmp)
                    r = ZA.navrh(slova)
                    HS.uloz_nahled(hid, ZA.nahled_zapisu(tmp))
                except Exception as e:  # noqa: BLE001
                    from . import diagnostika as DG
                    DG.zapis_vyjimku("rozbor zápisu", e)
                    return self._json({"chyba": _("Zápis se nepodařilo přečíst: {e}", e=e)}, 400)
                finally:
                    tmp.unlink(missing_ok=True)
                self._json(self._doplnit_rozbor(r, zpusob, hid, nazev))
            elif u.path == "/api/zapis/z_mobilu":
                from . import mobil as M
                from . import zapis_mobil as ZM
                akce, navic = d.get("akce"), {}
                try:
                    if akce == "zkontrolovat":
                        ZM.stahni()
                    elif akce == "propojit":
                        navic = ZM.propojit()
                    elif akce == "odpojit":
                        ZM.odpojit()
                    elif akce == "smazat":
                        ZM.smaz(d.get("id"))
                    elif akce == "schranka":
                        ZM.nastav_schranku(d.get("repo"), d.get("token"))
                    elif akce == "schranka_vypnout":
                        ZM.vypni_schranku()
                    else:
                        return self._json({"chyba": _("Neplatný požadavek.")}, 400)
                except (M.ChybaMobilu, ValueError) as e:
                    return self._json({"chyba": _(str(e))}, 400)
                self._json(ZM.stav() | navic)
            elif u.path == "/api/zapis/kam":                 # okno „kam uložit“ – mimo ZAPISY_DB, čeká na uživatele
                from . import zapis as ZA
                tymy = d.get("tymy")
                if not isinstance(tymy, list) or not all(isinstance(t, dict) for t in tymy):
                    raise ValueError(_("Neplatný požadavek."))
                try:
                    nazev = ZA.radky_souboru(tymy)[3]         # chyba v tabulce se řekne dřív, než okno vyskočí
                except ValueError as e:
                    return self._json({"chyba": _(str(e))}, 400)
                cil = _vyber_kam_ulozit(nazev)
                SOUBOR_PM.update(id=secrets.token_urlsafe(16) if cil else "", cil=cil)
                self._json({"kam": SOUBOR_PM["id"]})
            elif u.path == "/api/zapis/uloz":
                from . import zapis as ZA
                cil = None
                if not d.get("nahrat"):                      # cestu zná jen server, stránka posílá jen klíč z /api/zapis/kam
                    if not SOUBOR_PM["cil"] or d.get("kam") != SOUBOR_PM["id"]:
                        return self._json({"chyba": _("Neplatný požadavek.")}, 400)
                    cil = SOUBOR_PM["cil"]
                    SOUBOR_PM.update(id="", cil=None)
                try:
                    r = ZA.uloz_soupisku(d, cil)
                except ValueError as e:
                    return self._json({"chyba": _(str(e))}, 400)
                if cil:
                    SOUBOR_PM["ulozeny"] = cil
                    r["slozka"] = cil.parent.name
                    r["plocha"] = cil.parent == _plocha()
                self._json(r)
            elif u.path == "/api/zapis/prestupy":            # kdo ze soupisky je v databázi v jiném klubu (jen čte)
                from . import prestupy_zapis as PZ
                info_ = d.get("info") if isinstance(d.get("info"), dict) else {}
                self._json({"prestupy": PZ.navrh(d.get("tymy"), info_.get("datum"), d.get("sport"))})
            elif u.path == "/api/zapis/historie_smaz":
                from . import historie_soupisek as HS
                try:
                    HS.smaz(str(d.get("id", "")))
                except ValueError as e:
                    return self._json({"chyba": _(str(e))}, 400)
                self._json({"ok": True})
            elif u.path == "/api/import_kody":
                from .pm import import_kodu
                from . import opravy as O
                try:                                   # audit 2 A: jiné číslo hráče, který v klubu už je → kolegům
                    pred_dresy = O.snimek_dresu([o.jmeno for o in Databaze().osoby.values() if o.klub])
                except Exception:
                    pred_dresy = None
                text = d.get("text", "")
                if d.get("data"):                      # audit 8 Z: surové bajty – kódování (UTF-16, Windows-1250) pozná server
                    import base64 as _b64
                    from .databaze import dekoduj_text
                    text = dekoduj_text(_b64.b64decode(str(d.get("data") or ""), validate=False))
                vytvoreno = import_kodu(text, d.get("nazev_souboru", "kódy"))
                if not vytvoreno:
                    return self._json({"chyba": _("V souboru jsem nenašel kódy s čísly (např. v17 → Jan Novák).")}, 400)
                r = {"ok": True, "vytvoreno": vytvoreno}
                if pred_dresy:
                    try:
                        r["sdileni"] = O.zaznamenej_dresy(pred_dresy, O.snimek_dresu(list(pred_dresy)))
                    except Exception as e:  # noqa: BLE001
                        from . import diagnostika as DG
                        DG.zapis_vyjimku("čísla dresů pro kolegy", e)
                self._json(r)
            elif u.path == "/api/sprava":
                from . import sprava as S
                from . import opravy as O
                from . import vraceni as V
                op = d.get("op")
                try:
                    if op == "uloz_osobu":
                        pred_udaje = O.snimek_udaju([d["puvodni"]]) if d.get("puvodni") else {}
                        pred_dresy = O.snimek_dresu([d["puvodni"]]) if d.get("puvodni") else {}
                        r = {"jmeno": S.uloz_osobu(d.get("puvodni"), d["data"])}
                        try:                              # moje změna – starší přestup / oprava čísla ji nepřepíše
                            from .kody import oznac_mistni
                            from .databaze import Databaze as _DBm
                            _om = _DBm(tvare=False).osoba(r["jmeno"])     # jen klub (audit 6 S)
                            if _om and _om.klub:
                                oznac_mistni(_om.klub, [r["jmeno"]])
                        except Exception:
                            pass
                        from . import nove
                        nove.hotovo(d.get("puvodni") or "", r["jmeno"])      # upravený v Databázi = už není „k doplnění“
                        if d.get("puvodni") and r["jmeno"] != " ".join(str(d["puvodni"]).split()):   # i jen velká písmena (2.8.4)
                            r["sdileni"] = O.zaznamenej("prejmenovat", {"z": d["puvodni"], "na": r["jmeno"]})
                            from .synchronizace import prejmenuj_v_nesdilenych
                            prejmenuj_v_nesdilenych(d["puvodni"], r["jmeno"])
                        if pred_udaje:                    # strana / skupina / funkce → oprava (správce) nebo návrh
                            r["sdileni"] = O.zaznamenej_upravy(pred_udaje, {d["puvodni"]: r["jmeno"]}) or r.get("sdileni")
                        if pred_dresy:                    # jiné číslo dresu ve stejném klubu
                            r["sdileni"] = O.zaznamenej_dresy(pred_dresy, O.snimek_dresu([r["jmeno"]]),
                                                              {d["puvodni"]: r["jmeno"]}) or r.get("sdileni")
                    elif op == "titulni_foto":
                        r = S.nastav_titulni(str(d.get("jmeno", "")), str(d.get("soubor") or ""), str(d.get("vyrez") or ""))
                    elif op == "zapomen_vyrez":
                        from .sdileni import _dhash_souboru
                        pv = S.cesta_vyrezu(str(d.get("jmeno", "")), str(d.get("typ", "")), str(d.get("id", "")))
                        h = _dhash_souboru(pv) if pv and str(d.get("typ", "")) == "plus" else None
                        r = S.zapomen_vyrez(str(d.get("jmeno", "")), str(d.get("typ", "")), str(d.get("id", "")))
                        if h is not None:
                            # zapomenutá naučená tvář se nesmí vrátit od kolegů
                            r = dict(r) if isinstance(r, dict) else {"vysledek": r}
                            r["sdileni"] = O.zaznamenej("smazat_tvar", {"jmeno": str(d.get("jmeno", "")), "dhash": format(h, "x"),
                                                                        "pred": {"typ": "plus", "soubor": pv.name}})
                    elif op == "zaloz_z_importu":            # 2.8.2: noví hráči z importu fotek podle názvů
                        po_r, chy = S.zaloz_z_importu_po_radcich(d.get("osoby") or [])
                        zal = list(dict.fromkeys(j for j in po_r if j))
                        from . import nove
                        for j in zal:
                            nove.oznac(j)                         # značka „nový“ – zmizí po úpravě v Databázi
                            ZALOZENO_IMPORTEM.add(j)
                        r = {"zalozeno": zal, "po_radcich": po_r, "chyby": chy}
                    elif op == "cisla_z_importu":            # 2.8.3: číslo dresu z 34_Jmeno_Prijmeni.jpg u existujících hráčů
                        jm_ = [str(x.get("jmeno") or "") for x in d.get("osoby") or []]
                        pred_dresy = O.snimek_dresu(jm_)
                        zm_, chy_ = S.cisla_z_importu(d.get("osoby") or [])
                        r = {"zmeneno": zm_, "chyby": chy_}
                        if zm_:
                            r["sdileni"] = O.zaznamenej_dresy(pred_dresy, O.snimek_dresu(zm_))
                    elif op == "export_fotek_klubu":         # 2.8.3: fotky tváří klubu jako 34_Jmeno_Prijmeni.jpg
                        r = S.export_fotek_klubu(str(d.get("klub") or ""))
                    elif op == "prestup":                     # 2.8.4: dialog Přestup… (jeden i víc hráčů, i Vrátit)
                        os_ = [x for x in (d.get("osoby") or []) if isinstance(x, dict)][:200]
                        jm_ = [str(x.get("jmeno") or "") for x in os_]
                        pred_udaje, pred_dresy = O.snimek_udaju(jm_), O.snimek_dresu(jm_)
                        from .databaze import Databaze as _DBp
                        from .kody import oznac_mistni
                        db_, hotovo_, chy_, puv_ = _DBp(), [], [], []
                        for x in os_:
                            o_ = db_.osoba(str(x.get("jmeno") or ""))
                            if not o_:
                                chy_.append({"jmeno": str(x.get("jmeno") or ""), "chyba": _("Osoba neexistuje.")})
                                continue
                            try:
                                kl_, c_ = str(x.get("klub") or "").strip(), str(x.get("cislo") or "").strip()
                                S.uloz_osobu(o_.jmeno, {"klub": kl_, "cislo": c_ or "-"}, cast=("klub", "cislo"))
                                puv_.append({"jmeno": o_.jmeno, "klub": o_.klub or "", "cislo": o_.cislo or ""})
                                hotovo_.append(o_.jmeno)
                                if kl_:
                                    oznac_mistni(kl_, [o_.jmeno])
                            except S.Chyba as e:
                                chy_.append({"jmeno": o_.jmeno, "chyba": str(e)})
                        r = {"hotovo": hotovo_, "chyby": chy_, "puvodni": puv_}
                        r["sdileni"] = O.zaznamenej_upravy(pred_udaje)
                        r["sdileni"] = O.zaznamenej_dresy(pred_dresy, O.snimek_dresu(hotovo_)) or r["sdileni"]
                    elif op == "prestupy_zapisu_vratit":     # „Vrátit“ po uložení soupisky s přestupy
                        from . import prestupy_zapis as PZ
                        r = {"hotovo": PZ.vrat(d.get("vratit"))}
                    elif op == "zrus_zalozene":              # „Vrátit“ po importu: jen ti, které import právě založil
                        jm = [str(j) for j in d.get("jmena") or [] if str(j) in ZALOZENO_IMPORTEM]
                        # audit 7 P: synchronizace je mezitím mohla rozeslat – pak se smazání rozešle taky
                        odesli = [j for j in jm if _mozna_u_kolegu_osoba(S, O, j)]
                        r = {"smazano": S.smaz_osoby(jm) if jm else 0}
                        for j in odesli:
                            r["sdileni"] = O.zaznamenej("smazat_osobu", {"jmeno": j})
                        from . import nove
                        nove.hotovo(*jm)
                        for j in jm:
                            ZALOZENO_IMPORTEM.discard(j)
                    elif op == "smaz_osoby":
                        jmena = [str(j) for j in d["jmena"]]
                        r = {"smazano": S.smaz_osoby(jmena)}
                        from . import nove
                        nove.hotovo(*jmena)
                        for j in jmena:
                            r["sdileni"] = O.zaznamenej("smazat_osobu", {"jmeno": j})
                    elif op == "slouc_osoby":
                        r = {"jmeno": S.slouc_osoby(str(d["z"]), str(d["do"]))}
                        from . import nove
                        nove.hotovo(str(d["z"]))
                        r["sdileni"] = O.zaznamenej("sloucit", {"z": str(d["z"]), "do": r["jmeno"]})
                        from .synchronizace import prejmenuj_v_nesdilenych
                        prejmenuj_v_nesdilenych(str(d["z"]), r["jmeno"])
                    elif op == "hromadne":
                        pred_udaje = O.snimek_udaju([str(j) for j in d["jmena"]])
                        pred_dresy = O.snimek_dresu([str(j) for j in d["jmena"]])
                        r = S.hromadne([str(j) for j in d["jmena"]], dict(d["zmeny"]))
                        if d["zmeny"].get("klub"):
                            from .kody import oznac_mistni
                            oznac_mistni(str(d["zmeny"]["klub"]), [str(j) for j in d["jmena"]])
                        r = dict(r) if isinstance(r, dict) else {"vysledek": r}
                        r["sdileni"] = O.zaznamenej_upravy(pred_udaje)
                        r["sdileni"] = O.zaznamenej_dresy(pred_dresy, O.snimek_dresu([str(j) for j in d["jmena"]])) or r["sdileni"]
                        from . import nove
                        nove.hotovo(*[str(j) for j in d["jmena"]])
                    elif op == "nove_hotovo":
                        from . import nove
                        nove.hotovo(*[str(j) for j in d.get("jmena") or []])
                        r = {"ok": True}
                    elif op == "presun_funkce":
                        pred_udaje = O.snimek_udaju([str(j) for j in d["jmena"]])
                        r = S.presun_funkce([str(j) for j in d["jmena"]], str(d.get("z", "")), str(d.get("do", "")))
                        r = dict(r) if isinstance(r, dict) else {"vysledek": r}
                        r["sdileni"] = O.zaznamenej_upravy(pred_udaje)
                    elif op == "pridej_fotku":
                        r = S.importuj_fotku(d["jmeno"], d["nazev"], base64.b64decode(d["data"]), d.get("skupina"), box=_box(d.get("box")))
                    elif op == "tvare_fotky":
                        r = {"tvare": S.tvare_na_fotce(base64.b64decode(d["data"])) if d.get("data")
                             else S.tvare_na_fotce(jmeno=str(d["jmeno"]), soubor=str(d["soubor"]))}
                    elif op == "vyber_tvar":
                        box = _box(d.get("box"))
                        if not box:
                            return self._json({"chyba": _("Neplatný požadavek.")}, 400)
                        from .sdileni import _dhash_souboru, _stejne
                        f_ = S.cesta_fotky(str(d["jmeno"]), str(d["soubor"]))
                        h_ = _dhash_souboru(f_) if f_ else None
                        r = {"soubor": S.vyber_tvar(str(d["jmeno"]), str(d["soubor"]), box)}
                        # audit 7 P: původní fotka s víc obličeji už mohla odejít kolegům – u nich pryč (vybraný
                        # obličej dostanou jako novou fotku), jinak tam zůstane i s cizím obličejem
                        f_ = S.cesta_fotky(str(d["jmeno"]), r["soubor"])
                        h2_ = _dhash_souboru(f_) if f_ else None
                        if h_ is not None and not (h2_ is not None and _stejne(h_, h2_)):
                            r["sdileni"] = O.zaznamenej("smazat_tvar", {"jmeno": str(d["jmeno"]), "dhash": format(h_, "x")})
                    elif op == "smaz_fotku":
                        from .sdileni import _dhash_souboru
                        f = S.cesta_fotky(d["jmeno"], d["soubor"])
                        h = _dhash_souboru(f) if f else None
                        S.smaz_fotku(d["jmeno"], d["soubor"]); r = {}
                        if h is not None:
                            r["sdileni"] = O.zaznamenej("smazat_tvar", {"jmeno": str(d["jmeno"]), "dhash": format(h, "x"),
                                                                        "pred": {"typ": "foto", "soubor": f.name}})
                    elif op == "vytvor_skupinu":
                        r = {"nazev": S.vytvor_skupinu(d["nazev"], str(d.get("typ") or ""))}
                    elif op == "prejmenuj_skupinu":
                        pred_ = V.pred_prejmenovanim("skupina", str(d["stary"]), str(d["novy"]))
                        r = {"nazev": S.prejmenuj_skupinu(d["stary"], d["novy"])}
                        r["sdileni"] = O.zaznamenej("skupina", {"akce": "prejmenovat", "z": str(d["stary"]), "na": r["nazev"], "pred": pred_})
                    elif op == "smaz_skupinu":
                        lide = [p.name for p in (N.TVARE / str(d["nazev"])).iterdir() if p.is_dir()] \
                            if (N.TVARE / str(d["nazev"])).is_dir() and not d.get("presunout_do") else []
                        S.smaz_skupinu(d["nazev"], d.get("presunout_do") or None); r = {}
                        r["sdileni"] = O.zaznamenej("skupina", {"akce": "smazat", "nazev": str(d["nazev"]),
                                                                **({"do_skupiny": str(d["presunout_do"])} if d.get("presunout_do") else {})})
                        for j in lide:                     # smazaní lidé se nesmí vrátit od kolegů
                            O.zaznamenej("smazat_osobu", {"jmeno": j})
                        from . import nove
                        nove.hotovo(*lide)                 # audit 7 P: značka „nový“ smazaného pryč
                    elif op == "vytvor_klub":
                        r = {"nazev": S.vytvor_klub(d["nazev"], str(d.get("sport") or ""))}
                    elif op == "sluc":
                        typ, zdroj, cil = d.get("typ"), str(d.get("zdroj") or ""), str(d.get("cil") or "")
                        if not zdroj or not cil or zdroj == cil:
                            return self._json({"chyba": _("Vyber dvě různé položky.")}, 400)
                        if typ == "klub":
                            if not (N.SOUPISKY / f"{zdroj}.csv").exists() or not (N.SOUPISKY / f"{cil}.csv").exists() \
                                    or "/" in zdroj + cil or ".." in zdroj + cil:
                                return self._json({"chyba": _("Klub neexistuje.")}, 400)
                            r = {"nazev": S.sluc_kluby(zdroj, cil)}
                            r["sdileni"] = O.zaznamenej("klub", {"akce": "sloucit", "z": zdroj, "do": r["nazev"]})
                        elif typ == "skupina":
                            if not (N.TVARE / cil).is_dir() or not (N.TVARE / zdroj).is_dir() \
                                    or any(c in zdroj + cil for c in "/\\") or zdroj.startswith(".") or cil.startswith("."):
                                return self._json({"chyba": _("Skupina neexistuje.")}, 400)
                            r = {"nazev": S.prejmenuj_skupinu(zdroj, cil)}
                            r["sdileni"] = O.zaznamenej("skupina", {"akce": "prejmenovat", "z": zdroj, "na": r["nazev"],
                                                                    "pred": {"slouceno": True}})
                        elif typ == "strana":
                            r = {"pocet": S.prejmenuj_stranu(zdroj, cil)}
                            r["sdileni"] = O.zaznamenej("strana", {"akce": "prejmenovat", "z": zdroj, "na": cil.strip(),
                                                                   "pred": {"slouceno": True}})
                        else:
                            return self._json({"chyba": _("Neplatný požadavek.")}, 400)
                    elif op == "prejmenuj_klub":
                        pred_ = V.pred_prejmenovanim("klub", str(d["stary"]), str(d["novy"]))
                        r = {"nazev": S.prejmenuj_klub(d["stary"], d["novy"])}
                        r["sdileni"] = O.zaznamenej("klub", {"akce": "prejmenovat", "z": str(d["stary"]), "na": r["nazev"], "pred": pred_})
                    elif op == "smaz_klub":
                        hraci = S.smaz_klub(d["nazev"], bool(d.get("i_hrace"))) or []; r = {}   # i trenéři z kódů (2.8.4)
                        r["sdileni"] = O.zaznamenej("klub", {"akce": "smazat", "nazev": str(d["nazev"]),
                                                             "i_hrace": bool(d.get("i_hrace"))})
                        for j in hraci:                    # smazaní hráči se nesmí vrátit od kolegů
                            O.zaznamenej("smazat_osobu", {"jmeno": j})
                        from . import nove
                        nove.hotovo(*hraci)                # audit 7 P: značka „nový“ smazaného pryč
                    elif op == "sport_klubu":
                        pred_sport = V.pred_nastavenim("klub", "sport", str(d.get("klub") or ""))
                        S.nastav_sport_klubu(str(d.get("klub") or ""), str(d.get("sport") or "")); r = {}
                        r["sdileni"] = O.zaznamenej("klub", {"akce": "sport", "klub": str(d.get("klub") or ""),
                                                             "sport": str(d.get("sport") or ""), "pred": pred_sport})
                        # hráči klubu dostanou sport klubu jako skupinu (Fotbal → skupina Fotbal), rozešle se jako úprava osob
                        sport_ = str(d.get("sport") or "").strip()
                        if sport_:
                            from .databaze import normalizuj as _nz
                            from . import databaze as _DBM2
                            sk_ = (S._najdi_skupinu(sport_) or sport_)
                            hraci_ = [o.jmeno for o in _DBM2.Databaze().osoby.values()
                                      if _nz(o.klub or "") == _nz(str(d.get("klub") or "")) and _nz(o.skupina or "") != _nz(sk_)]
                            if hraci_:
                                pred_ = O.snimek_udaju(hraci_)
                                rh_ = S.hromadne(hraci_, {"skupina": sk_})
                                O.zaznamenej_upravy(pred_)
                                r["presunuto"] = rh_.get("upraveno", 0)
                    elif op == "typ_skupiny":
                        pred_ = V.pred_nastavenim("skupina", "typ", str(d.get("skupina") or ""))
                        S.nastav_typ_skupiny(str(d.get("skupina") or ""), str(d.get("typ") or "")); r = {}
                        r["sdileni"] = O.zaznamenej("skupina", {"akce": "typ", "skupina": str(d.get("skupina") or ""),
                                                                "typ": str(d.get("typ") or ""), "pred": pred_})
                    elif op == "zkratky_navrh":            # 2.8.5: návrh jedinečných písmen pro všechny kluby
                        from .pm import navrh_zkratek
                        r = {"navrh": navrh_zkratek(d.get("pevne") or {})}
                    elif op == "zkratky_hromadne":         # 2.8.5: uložit víc zkratek naráz (každá jako op zkratka_klubu)
                        from .pm import nacti_zkratky, uloz_zkratky, cista_zkratka
                        z = nacti_zkratky(); zmeny = []
                        for klub, zk in dict(d.get("zkratky") or {}).items():
                            klub = str(klub)
                            if "/" in klub or not (N.SOUPISKY / f"{klub}.csv").exists():
                                continue
                            zk_ = cista_zkratka(zk)
                            if not zk_ or z.get(klub) == zk_:
                                continue
                            zmeny.append((klub, zk_, str(z.get(klub) or ""))); z[klub] = zk_
                        uloz_zkratky(z)
                        sd = None
                        for klub, zk_, puv_ in zmeny:
                            sd = O.zaznamenej("klub", {"akce": "zkratka", "klub": klub, "zkratka": zk_, "pred": {"zkratka": puv_}}) or sd
                        r = {"zmeneno": len(zmeny), "sdileni": sd}
                    elif op == "zkratka_klubu":
                        from .pm import nacti_zkratky, uloz_zkratky, cista_zkratka
                        if not (N.SOUPISKY / f"{d['klub']}.csv").exists() or "/" in str(d["klub"]):
                            return self._json({"chyba": _("Klub neexistuje.")}, 400)
                        zk_ = cista_zkratka(d["zkratka"])          # jen písmena, max. 6 (audit 2 A)
                        z = nacti_zkratky()
                        pred_ = {"zkratka": str(z.get(d["klub"]) or "")}
                        if zk_:
                            z[d["klub"]] = zk_
                        else:
                            z.pop(d["klub"], None)        # prázdná = zrušit (stejně jako oprava od kolegy; audit 2 D)
                        uloz_zkratky(z); r = {"zkratka": zk_}
                        r["sdileni"] = O.zaznamenej("klub", {"akce": "zkratka", "klub": str(d["klub"]),
                                                             "zkratka": zk_, "pred": pred_})
                    elif op == "prejmenuj_stranu":
                        pred_ = V.pred_prejmenovanim("strana", str(d["stary"]), str(d["novy"]))
                        r = {"pocet": S.prejmenuj_stranu(d["stary"], d["novy"])}
                        r["sdileni"] = O.zaznamenej("strana", {"akce": "prejmenovat", "z": str(d["stary"]),
                                                               "na": str(d["novy"]).strip(), "pred": pred_})
                    elif op == "smaz_stranu":
                        r = {"pocet": S.smaz_stranu(d["nazev"])}
                        r["sdileni"] = O.zaznamenej("strana", {"akce": "smazat", "nazev": str(d["nazev"])})
                    else:
                        return self._json({"chyba": "neznámá operace"}, 400)
                except S.Chyba as e:
                    return self._json({"chyba": str(e)}, 400)
                self._json({"ok": True, **r})
            elif u.path == "/api/sdileni/nastaveni":
                from . import synchronizace as S
                repo = str(d.get("repo", "")).strip().strip("/")
                if repo.startswith("https://github.com/"):
                    repo = repo[len("https://github.com/"):].removesuffix(".git").strip("/")
                if repo and not S.platny_repo(repo):
                    return self._json({"chyba": _("Zadej repozitář ve tvaru uživatel/název.")}, 400)
                jmeno = S.cisty_clen(str(d.get("jmeno", "")))
                try:
                    if d.get("klic"):
                        S.uloz_klic(str(d["klic"]))
                except S.ChybaSynchronizace as e:
                    return self._json({"chyba": str(e)}, 400)
                N.nastav_hodnotu("SDILENI_REPO", repo)
                N.nastav_hodnotu("SDILENI_JMENO", jmeno)
                N.nastav_hodnotu("SDILENI_AUTO", "ano" if d.get("auto", True) else "ne")
                self._json({"ok": True, **_sdileni_info()})
            elif u.path == "/api/sdileni/overit":
                from . import synchronizace as S
                try:
                    cl = S.clenove()
                except S.ChybaSynchronizace as e:
                    return self._json({"chyba": str(e)}, 400)
                self._json({"ok": True, "clenove": [{"jmeno": k, "datum": v.get("datum", ""),
                                                     "osob": (v.get("pocty") or {}).get("osob", 0),
                                                     "fotek": (v.get("pocty") or {}).get("fotek", 0)}
                                                    for k, v in sorted(cl.items())]})
            elif u.path == "/api/sdileni/spustit":
                if not _zaber_sync():
                    return self._json({"chyba": _("Synchronizace už běží.") if SYNC.bezi else _("Už něco běží.")}, 409)
                SYNC.log, SYNC.vysledek = [], None
                threading.Thread(target=_sdileni_beh, args=(bool(d.get("vynutit")),), daemon=True).start()
                self._json({"ok": True})
            elif u.path == "/api/sdileni/nesdilet":
                from . import synchronizace as S
                jmena = d.get("jmena")
                if not isinstance(jmena, list):
                    raise ValueError(_("Neplatný požadavek."))
                S.nastav_nesdilet(jmena)
                self._json({"ok": True, **_sdileni_info()})
            elif u.path == "/api/sdileni/odpojit":
                from . import synchronizace as S
                S.uloz_klic("")
                self._json({"ok": True, **_sdileni_info()})
            elif u.path == "/api/nastaveni" and d.get("klic") == "ZAPIS_DO_ORIGINALU":
                N.nastav_hodnotu("ZAPIS_DO_ORIGINALU", "ano" if d.get("hodnota") else "ne")
                self._json({"ok": True})
            elif u.path == "/api/nastaveni" and d.get("klic") in ("MOJE_AUTOR", "MOJE_PRAVA", "MOJE_ZDROJ"):
                N.nastav_hodnotu(d["klic"], " ".join(str(d.get("hodnota", "")).split())[:200])
                self._json({"ok": True})
            elif u.path == "/api/nastaveni" and d.get("klic") == "ZNACKY":
                if not N.platne_znacky(d.get("hodnota")):
                    return self._json({"chyba": _("Neplatný požadavek.")}, 400)
                N.nastav_hodnotu("ZNACKY", d["hodnota"])
                self._json({"ok": True})
            elif u.path == "/api/zameny/skryt":
                from . import zameny
                zameny.skryj(str(d.get("spatne", "")), str(d.get("spravne", "")))
                self._json({"ok": True})
            elif u.path == "/api/samouceni/zapomen":
                from . import samouceni
                samouceni.zapomen(str(d.get("id", "")), str(d.get("jmeno", "")))
                self._json(samouceni.prehled())
            elif u.path == "/api/nastaveni" and d.get("klic") == "UCIT_SE_SAMO":
                N.nastav_hodnotu("UCIT_SE_SAMO", "ano" if d.get("hodnota") else "ne")
                self._json({"ok": True})
            elif u.path == "/api/nastaveni" and d.get("klic") == "PUBLIKUM_OD":
                try:
                    v = int(d.get("hodnota") or 0)
                except (TypeError, ValueError):
                    return self._json({"chyba": _("Neplatný požadavek.")}, 400)
                N.nastav_hodnotu("PUBLIKUM_OD", str(max(0, min(500, v))))
                self._json({"ok": True})
            elif u.path == "/api/nastaveni" and d.get("klic") == "VZHLED":
                if d.get("hodnota") not in ("auto", "svetly", "tmavy"):
                    return self._json({"chyba": _("Neplatný požadavek.")}, 400)
                N.nastav_hodnotu("VZHLED", d["hodnota"])
                self._json({"ok": True})
            elif u.path == "/api/nastaveni" and d.get("klic") == "JAZYK":
                from .i18n import JAZYKY, nastav_jazyk
                j = str(d.get("hodnota", "cs")).lower()
                if j in JAZYKY:
                    puvodni_jp = N.jazyk_popisku()
                    N.nastav_hodnotu("JAZYK", j)
                    nastav_jazyk(j)
                    if not str(N.nacti_nastaveni().get("JAZYK_POPISKU") or "").strip():
                        N.nastav_hodnotu("JAZYK_POPISKU", puvodni_jp)   # jazyk popisků se změnou menu nemění
                self._json({"ok": True})
            elif u.path == "/api/nastaveni" and d.get("klic") == "JAZYK_POPISKU":
                j = str(d.get("hodnota", "")).lower()
                if j not in N.JAZYKY_POPISKU:
                    return self._json({"chyba": _("Neplatný požadavek.")}, 400)
                prvne = str(N.nacti_nastaveni().get("JAZYK_POPISKU_DOTAZ", "")) != "ano"
                N.nastav_hodnotu("JAZYK_POPISKU", j)
                N.nastav_hodnotu("JAZYK_POPISKU_DOTAZ", "ano")
                if prvne:
                    from . import sprava as S
                    S.preved_stare_funkce(j)      # funkce ze starších verzí dostanou jazyk
                _dopln_vzory(j)                   # vzorové popisky v jazyce popisků
                self._json({"ok": True, "jazyk_popisku": j})
            elif u.path == "/api/nastaveni":
                if d.get("klic") != "ZNAK_KODU":
                    return self._json({"chyba": "Nepovolené nastavení."}, 400)
                hodnota = str(d.get("hodnota", "")).strip()[:3]
                if not hodnota or " " in hodnota:
                    return self._json({"chyba": _("Zadej jeden znak, např. = nebo /")}, 400)
                N.nastav_hodnotu("ZNAK_KODU", hodnota)
                self._json({"ok": True})
            elif u.path == "/api/koncept":
                if d.get("smazat"):
                    KONCEPT.unlink(missing_ok=True)
                    return self._json({"ok": True})
                data = d.get("data")
                if not isinstance(data, dict):
                    return self._json({"chyba": _("Neplatný požadavek.")}, 400)
                obsah = json.dumps({"zaklad": str(d.get("zaklad") or "")[:200], "data": data, "cas": time.time()}, ensure_ascii=False)
                if len(obsah) > 256 * 1024:
                    return self._json({"chyba": _("Požadavek je příliš velký.")}, 400)
                KONCEPT.parent.mkdir(parents=True, exist_ok=True)
                tmp = KONCEPT.with_suffix(".tmp")
                tmp.write_text(obsah, encoding="utf-8")
                tmp.replace(KONCEPT)
                self._json({"ok": True})
            elif u.path == "/api/oblibene":
                from . import oblibene
                try:
                    self._json(oblibene.nastav_oblibenou(str(d.get("pole")), d.get("hodnota"), bool(d.get("oblibena", True))))
                except ValueError:
                    self._json({"chyba": _("Neplatný požadavek.")}, 400)
            elif u.path == "/api/uklid":
                from . import uklid
                b = uklid.uklid()
                self._json({"ok": True, "usetreno": b, "misto": uklid.prehled()})
            elif u.path == "/api/moje_dotaz":
                N.nastav_hodnotu("MOJE_DOTAZ", "ano")
                self._json({"ok": True})
            elif u.path == "/api/diagnostika":
                from . import diagnostika as DG
                with ULOHA.zamek:
                    vys, log, slozka = list(ULOHA.vysledky), list(ULOHA.log), ULOHA.vstup
                try:
                    cil = DG.export(vys, log, slozka, s_fotkami=bool(d.get("fotky", True)))
                except Exception as e:  # noqa: BLE001
                    DG.zapis_vyjimku("export diagnostiky", e)
                    return self._json({"chyba": str(e)}, 500)
                if sys.platform == "darwin" and d.get("ukazat", True):
                    subprocess.Popen(["/usr/bin/open", "-R", str(cil)])
                self._json({"soubor": str(cil), "nazev": cil.name, "velikost": cil.stat().st_size,
                            "fotek": DG.pocet_fotek(cil)})
            elif u.path == "/api/hlaseni":
                from . import hlaseni as HL
                from . import diagnostika as DG
                with ULOHA.zamek:
                    vys, log, slozka = list(ULOHA.vysledky), list(ULOHA.log), ULOHA.vstup
                try:
                    r = HL.odeslat(str(d.get("popis", "")), vys, log, slozka, s_fotkami=bool(d.get("fotky", True)))
                except Exception as e:  # noqa: BLE001
                    DG.zapis_vyjimku("hlášení problému", e)
                    return self._json({"chyba": str(e)}, 500)
                if not r["odeslano"] and sys.platform == "darwin" and d.get("ukazat", True):
                    subprocess.Popen(["/usr/bin/open", "-R", r["soubor"]])
                self._json(r)
            elif u.path == "/api/hlaseni_zprava":
                from . import hlaseni as HL
                from . import spravci as SP2
                hid, od = str(d.get("id", "")), str(d.get("od", ""))
                smi = (od == "spravce" and SP2.jsem_spravce()) or (od == "autor" and HL.je_moje(hid))
                if not smi:
                    return self._json({"chyba": _("Tohle smí jen správce.")}, 403)
                try:
                    if d.get("precteno"):
                        HL.precteno(hid)
                        return self._json({"ok": True})
                    HL.napsat(hid, str(d.get("text", "")), od, str(d.get("stav") or "") if od == "spravce" else "")
                except ValueError as e:
                    return self._json({"chyba": str(e)}, 400)
                except Exception as e:  # noqa: BLE001
                    return self._json({"chyba": str(e)}, 500)
                self._json({"ok": True})
            elif u.path == "/api/diag_fotka":
                from . import diagnostika as DG
                zp = N.ZAZNAMY / f"{re.sub(r'[^0-9a-f]', '', str(d.get('id', '')))}.json"
                try:
                    cesta = json.loads(zp.read_text(encoding="utf-8"))["cesta"]
                except Exception:
                    return self._json({"chyba": _("Fotku jsem nenašel.")}, 404)
                self._json({"ok": True, "pocet": DG.oznac_fotku(cesta)})
            elif u.path == "/api/mobil":
                from . import mobil as M
                if not _jsem_spravce():
                    return self._json({"chyba": _("Tohle smí jen správce.")}, 403)
                try:
                    self._json(M.propojit() if d.get("akce") == "propojit" else M.odpojit() if d.get("akce") == "odpojit"
                               else {"chyba": _("Neplatný požadavek.")})
                except M.ChybaMobilu as e:
                    self._json({"chyba": str(e)}, 400)
            elif u.path == "/api/role/oznameno":
                N.nastav_hodnotu("SPRAVCE_OZNAMENO", "ano" if d.get("hodnota", True) else "")
                self._json({"ok": True})
            elif u.path in ("/api/uceni/pojmenovat", "/api/uceni/skryt"):
                from . import kontrola as K
                from . import uceni as U
                if ULOHA.bezi:
                    return self._json({"chyba": _("Už něco běží.")}, 409)
                try:
                    if u.path.endswith("skryt"):
                        r = U.skryj(d.get("clenove"))
                    else:
                        data = d.get("data") if isinstance(d.get("data"), dict) else {}
                        r = U.pojmenuj(d.get("clenove"), d.get("jmeno"), bool(d.get("nova")),
                                       {k: str(v)[:100] for k, v in data.items() if k in ("skupina", "klub", "cislo", "strana", "popis")})
                except K.ChybaKontroly as e:
                    return self._json({"chyba": str(e)}, 400)
                self._json(r)
            elif u.path == "/api/zmensit":
                from . import kompakt
                if ULOHA.bezi:
                    return self._json({"chyba": _("Už něco běží.")}, 409)
                pocet, usetreno = kompakt.zmensi_vse()
                smazano = kompakt.smaz_stare_zaznamy(int(N.nacti_nastaveni()["ZAZNAMY_DNU"]))
                self._json({"ok": True, "fotek": pocet, "usetreno": usetreno, "zaznamu": smazano,
                            "velikost": kompakt.prehled_velikosti()})
            elif u.path == "/api/vysypat_kos":
                from . import kompakt
                self._json({"ok": True, "usetreno": kompakt.vysypat_kos()})
            elif u.path == "/api/aktualizace/nastaveni":
                url = str(d.get("url", "")).strip()
                if url and not url.startswith("https://"):
                    return self._json({"chyba": _("Aktualizace se stahují jen přes zabezpečené https://.")}, 400)
                N.nastav_hodnotu("AKTUALIZACE_URL", url)
                N.nastav_hodnotu("AKTUALIZACE_AUTO", "ano" if d.get("auto", True) else "ne")
                self._json({"ok": True})
            elif u.path == "/api/aktualizace/kontrola":
                from . import aktualizace as A
                A.zkontroluj(vynutit=True)
                self._json(_aktualizace_info())
            elif u.path == "/api/aktualizace/instalovat":
                if _zaber_ulohu("aktualizace"):
                    return self._json({"chyba": _("Už něco běží.")}, 409)
                threading.Thread(target=_aktualizovat, daemon=True).start()
                self._json({"ok": True})
            elif u.path == "/api/model/stahnout":
                mid = str(d.get("id") or "")
                if _zaber_ulohu("model"):
                    return self._json({"chyba": _("Už něco běží.")}, 409)
                threading.Thread(target=_stahni_model, args=(mid,), daemon=True).start()
                self._json({"ok": True})
            elif u.path == "/api/model/aktivovat":
                from . import modely as M
                m = M.seznam().get(d.get("id"))
                if not m or not M.podporovany(m):
                    return self._json({"chyba": _("Neznámý model.")}, 400)
                if _zaber_ulohu("model"):
                    return self._json({"chyba": _("Už něco běží.")}, 409)
                threading.Thread(target=_prepni_model, args=(m["typ"], m["id"]), daemon=True).start()
                self._json({"ok": True})
            elif u.path == "/api/restart":
                app = N.KOREN / "Popisky.app"
                if sys.platform != "darwin" or not app.exists():
                    return self._json({"chyba": _("Aplikaci nelze restartovat – zavři ji a spusť znovu.")}, 400)
                self._json({"ok": True})
                subprocess.Popen(["/bin/sh", "-c", 'sleep 1; /usr/bin/open -n "$1"', "sh", str(app)])
                threading.Timer(0.5, lambda: __import__("os")._exit(0)).start()
            elif u.path == "/api/kontakt":
                from . import aktualizace as A
                import platform
                from urllib.parse import quote
                predmet = f"Popisky {A.verze_programu()} – "
                telo = (f"\n\n---\nPopisky {A.verze_programu()} · {platform.system()} {platform.mac_ver()[0] or platform.release()}"
                        f" · {platform.machine()}")
                url = f"mailto:{KONTAKT_EMAIL}?subject={quote(predmet)}&body={quote(telo)}"
                if sys.platform == "darwin":
                    subprocess.Popen(["/usr/bin/open", url])
                self._json({"ok": True, "url": url})
            elif u.path == "/api/rozlozeni":
                txt = json.dumps(d.get("data") or {}, ensure_ascii=False)
                if len(txt) > 64 * 1024:
                    raise ValueError(_("Požadavek je příliš velký."))
                ROZLOZENI.parent.mkdir(parents=True, exist_ok=True)
                ROZLOZENI.write_text(txt, encoding="utf-8")
                self._json({"ok": True})
            elif u.path == "/api/vychozi":
                _vychozi_nastaveni()
                self._json({"ok": True})
            elif u.path == "/api/novinky/videno":
                from . import aktualizace as A
                N.nastav_hodnotu("NOVINKY_VIDENE", A.verze_programu())
                self._json({"ok": True})
            elif u.path == "/api/pruvodce":
                N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano" if d.get("hotovo", True) else "ne")
                N.nastav_hodnotu("MOJE_DOTAZ", "ano")          # průvodce se na údaje už zeptal
                if not str(N.nacti_nastaveni().get("NOVINKY_VIDENE", "") or "").strip():
                    from . import aktualizace as A
                    N.nastav_hodnotu("NOVINKY_VIDENE", A.verze_programu())
                self._json({"ok": True})
            elif u.path == "/api/kontrola/slova":
                from . import kontrola as K
                try:
                    r = K.uloz_slova(d["id"], d.get("slova") or [])
                except K.ChybaKontroly as e:
                    return self._json({"chyba": str(e)}, 400)
                self._json(r)
            elif u.path in ("/api/kontrola/uloz", "/api/kontrola/hotovo"):
                from . import kontrola as K
                try:
                    if u.path.endswith("hotovo"):
                        r = K.hotovo_zbytek_ignorovat(d["id"], vse=bool(d.get("vse")))
                    else:
                        r = K.uloz(d["id"], d.get("prirazeni", []))
                except K.ChybaKontroly as e:
                    return self._json({"chyba": str(e)}, 400)
                obnov_prehled(jen_id=d["id"])          # mimo zámek přehledu (audit 4 G)
                # nově naučené tváře hned zkus najít i na ostatních fotkách ke kontrole z této akce
                # „Fotka je v pořádku“ potvrzuje tváře (číslo dresu / popisek) – i to jsou nově naučené tváře
                nauc = any(p.get("co") in ("osoba", "nova", "potvrdit") for p in d.get("prirazeni", [])) \
                    or (u.path.endswith("hotovo") and bool(r.get("potvrzeno")))
                if nauc and not ULOHA.bezi and K.PREPOCET["bezi"]:
                    K.PREPOCET["znovu"] = (K.nacti(d["id"]).get("akce", ""), d["id"])
                elif nauc and not ULOHA.bezi and _zaber_prepocet():
                    akce_nazev = K.nacti(d["id"]).get("akce", "")
                    threading.Thread(target=_prepocet, args=(akce_nazev, d["id"]), daemon=True).start()
                    r["prepocet"] = True
                elif not nauc and not ULOHA.bezi:
                    from . import serie
                    odvozene = serie.odvozene_od(d["id"])
                    if odvozene:
                        _over_serii(K.nacti(d["id"]).get("akce", ""), odvozene)
                        obnov_prehled()
                self._json(r)
            elif u.path in ("/api/zaloha_repa/ted", "/api/zaloha_repa/obnov"):
                from . import spravci as SP
                from . import zaloha_repa as ZR
                from . import synchronizace as S
                if not SP.jsem_hlavni():
                    return self._json({"chyba": _("Tohle smí jen hlavní správce.")}, 403)
                if not _zaber_sync(i_uloha=False):
                    return self._json({"chyba": _("Už něco běží.")}, 409)
                try:
                    if u.path.endswith("ted"):
                        r = ZR.zalohuj(SYNC.hlas)
                    else:
                        r = ZR.obnov(str(d.get("datum") or ""), SYNC.hlas)
                except S.ChybaSynchronizace as e:
                    return self._json({"chyba": str(e)}, 400)
                finally:
                    SYNC.bezi = False
                self._json({"ok": True, **r, "zalohy": ZR.seznam()})
            elif u.path in ("/api/podezrele/proverit", "/api/podezrele/v_poradku", "/api/podezrele/vratit"):
                if not _jsem_spravce():
                    return self._json({"chyba": _("Tohle smí jen správce.")}, 403)
                from . import podezrele as PZ
                if u.path.endswith("proverit"):
                    PZ.spust()
                elif u.path.endswith("vratit"):
                    PZ.vrat(str(d.get("klic") or ""))
                else:
                    PZ.oznac_v_poradku(str(d.get("klic") or ""))
                self._json(PZ.prehled())
            elif u.path in ("/api/kvalita/v_poradku", "/api/kvalita/vratit"):
                if not _jsem_spravce():
                    return self._json({"chyba": _("Tohle smí jen správce.")}, 403)
                from . import kvalita as KV
                (KV.vrat if u.path.endswith("vratit") else KV.v_poradku)(str(d.get("klic") or ""))
                self._json({"ok": True, **KV.kontrola()})
            elif u.path in ("/api/zdravi/nejsou_dvojnici", "/api/zdravi/vratit"):
                if not _jsem_spravce():
                    return self._json({"chyba": _("Tohle smí jen správce.")}, 403)
                from . import kvalita as KV
                from . import zdravi as ZD
                (KV.vrat if u.path.endswith("vratit") else KV.v_poradku)(str(d.get("klic") or ""))
                self._json({"ok": True, **ZD.kluby()})
            elif u.path == "/api/kontrola/publikum":
                from . import kontrola as K
                ids = [str(i) for i in (d.get("ids") or [])][:2000]
                n = K.naplanuj_publikum(ids)
                self._json({"ok": True, "oznaceno": n})
            elif u.path == "/api/kontrola/odebrat":
                from . import kontrola as K
                ids = [str(i) for i in (d.get("ids") or [])][:5000]
                n = K.naplanuj_odebrat(ids, presunout=bool(d.get("presunout")))
                pryc = set(ids)                        # audit 4 G: dřív set(ids) znovu pro každou položku (1500 × 5000)
                with ULOHA.zamek:
                    ULOHA.vysledky = [v for v in ULOHA.vysledky if v.get("id") not in pryc]
                self._json({"ok": True, "odebrano": n})
            elif u.path == "/api/zaloha":
                from . import zaloha as Z
                if ULOHA.bezi:
                    return self._json({"chyba": _("Už něco běží.")}, 409)
                cil, n = Z.zalohuj()
                _ukaz_soubor(cil)
                self._json({"ok": True, "soubor": cil.name, "souboru": n, "velikost": cil.stat().st_size})
            elif u.path == "/api/zaloha/obnovit":
                from . import zaloha as Z
                if ULOHA.bezi or SYNC.bezi:
                    return self._json({"chyba": _("Už něco běží.")}, 409)
                zdroj = N.MEZIPAMET / "obnova.zip"
                if not zdroj.exists():
                    return self._json({"chyba": _("Nejdřív nahraj soubor se zálohou.")}, 400)
                tmp = N.KOREN / ".obnova.zip"
                shutil.move(str(zdroj), str(tmp))           # mezipaměť je uvnitř databáze, která se vymění
                try:
                    with N.ZAMEK_DB:                         # výměna celé databáze – ne souběžně s jiným zápisem
                        pred = Z.obnov(tmp)
                except Z.ChybaZalohy as e:
                    return self._json({"chyba": str(e)}, 400)
                finally:
                    tmp.unlink(missing_ok=True)
                try:                                         # audit 7 P: soubory pro PM podle obnovené databáze
                    from .pm import obnov_cr_pozdeji
                    obnov_cr_pozdeji(1.0)
                except Exception:
                    pass
                self._json({"ok": True, "pojistka": pred.name})
            elif u.path == "/api/sync_ted":
                if SYNC.bezi:
                    return self._json({"chyba": _("Synchronizace už běží.")}, 409)
                from . import synchronizace as S
                if not S.nastaveno():
                    return self._json({"chyba": _("Sdílení není nastavené – otevři Databáze → Sdílení.")}, 400)
                if not _zaber_sync(i_uloha=False):
                    return self._json({"chyba": _("Synchronizace už běží.")}, 409)
                SYNC.log, SYNC.vysledek = [], None
                threading.Thread(target=_sdileni_beh, daemon=True).start()
                self._json({"ok": True})
            elif u.path == "/api/sprava_sdileni":
                self._json(_sprava_sdileni(d))
            elif u.path == "/api/kontrola/prepocitat":
                from . import kontrola as K
                if not _zaber_prepocet():
                    return self._json({"chyba": _("Už něco běží.")}, 409)
                threading.Thread(target=_prepocet, args=(str(d.get("akce", "")), None), daemon=True).start()
                self._json({"ok": True})
            elif u.path == "/api/db_export":
                from .sdileni import export_databaze
                cil, pocty = export_databaze(d.get("skupiny"), d.get("kluby"), bool(d.get("akce")))
                _ukaz_soubor(cil)
                self._json({"ok": True, "soubor": cil.name, "pocty": pocty})
            elif u.path == "/api/db_sloucit":
                from .sdileni import ChybaSdileni, sloucit
                zdroj = N.MEZIPAMET / "import_databaze.zip"
                if not zdroj.exists():
                    return self._json({"chyba": _("Nejdřív nahraj soubor s databází.")}, 400)
                try:
                    # ruční import platí stejná pravidla jako synchronizace: opravy správců (smazané osoby
                    # a tváře, přejmenování, sloučení) se uplatní – smazané se importem nevrátí
                    from .opravy import filtr, konvergence
                    prevod, zahodit_tvar = filtr()
                    from .opravy import filtr_stran
                    r = sloucit(zdroj, provest=True, prevod=prevod, zahodit_tvar=zahodit_tvar, strana=filtr_stran())
                    # audit 7 P: jako po stažení dat kolegů – starý název klubu / skupiny, smazaný klub, stará
                    # funkce nebo hráč ve starém klubu z balíčku se srovná podle oprav a přestupů
                    from . import opravy as O, prestupy as PR
                    O.znovu_upravy()
                    O.znovu_strukturu(set(r.get("nove_kluby") or []))
                    konvergence()
                    PR.proved_vse()
                    from .pm import obnov_cr_pozdeji
                    obnov_cr_pozdeji(1.0)
                except ChybaSdileni as e:
                    return self._json({"chyba": str(e)}, 400)
                zdroj.unlink(missing_ok=True)
                self._json(r)
            elif u.path == "/api/vybrat_slozku":
                self._json({"cesta": _vyber_slozku(d.get("vychozi"))})
            else:
                self._json({"chyba": "nenalezeno"}, 404)
        except FileNotFoundError:
            self._json({"chyba": _("Nenalezeno.")}, 404)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError, json.JSONDecodeError) as e:
            self._json({"chyba": str(e) if isinstance(e, ValueError) else _("Neplatný požadavek.")}, 400)
        except Exception as e:
            traceback.print_exc()
            from . import diagnostika as DG
            DG.zapis_vyjimku(f"server {self.path.split('?')[0]}", e)
            self._json({"chyba": str(e)}, 500)


JAZYKY_VZORU = ("cs", "sk", "en", "hu")


def _otisk_vzoru(p: Path):
    """Obsah vzoru bez komentářů a pořadí – pozná, jestli ho uživatel změnil."""
    try:
        a = N.nacti_akci(p)
    except Exception:
        return None
    return (N.normalizuj_znacky(a.popisek).split(), a.format_jmena, a.zleva, a.spojka, sorted(a.skupiny), a.tymy,
            a.klicova_slova, a.mesto, a.zeme, a.nalehavost, a.dalsi, a.dresy,
            # 2.9.3: i jen doplněný autor nebo práva je uživatelova práce – takový vzor se nesmí tiše nahradit ani smazat
            a.kraj, a.zdroj, a.autor, a.prava, a.instrukce, a.jazyk, a.prepsat_popisek)


_VZORY_PAMET = {}


def _otisk_z_pameti(p: Path):
    """Otisk souboru, znovu se čte jen po změně (stav se načítá často)."""
    try:
        st = p.stat()
    except OSError:
        return None
    k, stav = str(p), (st.st_mtime_ns, st.st_size)
    if k not in _VZORY_PAMET or _VZORY_PAMET[k][0] != stav:
        _VZORY_PAMET[k] = (stav, _otisk_vzoru(p))
    return _VZORY_PAMET[k][1]


def _vzory_nezmenene():
    """Názvy vzorů z programu, které uživatel nezměnil. Upravený vzor už je jeho vlastní popisek."""
    ven = []
    for p in N.seznam_akci():
        for j in JAZYKY_VZORU:
            v = N.PROGRAM / "vzory" / j / p.name
            if v.exists():
                o = _otisk_z_pameti(p)
                if o is not None and o == _otisk_z_pameti(v):
                    ven.append(p.stem)
                    break
    return ven


def _box(b):
    """Box obličeje z UI: 4 čísla 0–1, jinak None."""
    if not isinstance(b, (list, tuple)) or len(b) != 4:
        return None
    try:
        v = [float(x) for x in b]
    except (TypeError, ValueError):
        return None
    return v if all(-0.1 <= x <= 1.1 for x in v) and v[2] > 0 and v[3] > 0 else None


def _dopln_vzory(jazyk=None):
    """Vzorové popisky v jazyce popisků (nezávisle na jazyce menu).
    - Nové vzory se přidají jen jednou (když je uživatel smaže, už se nevrátí).
    - Při změně jazyka se nezměněné vzory jiného jazyka nahradí vzory nového jazyka."""
    try:
        jazyk = jazyk or N.jazyk_popisku()
        if jazyk not in JAZYKY_VZORU:
            jazyk = "cs"
        koren = N.PROGRAM / "vzory"
        hotove = {h if "/" in h else f"cs/{h}" for h in str(N.nacti_nastaveni().get("VZORY_PRIDANE", "")).split("|") if h}
        for f in (koren / "cs").glob("*.txt"):             # české vzory z instalace se počítají jako přidané
            if (N.AKCE / f.name).exists():
                hotove.add(f"cs/{f.name}")
        # 0) nezměněné vzory ze starších verzí (s konkrétním městem a týmy) → nové univerzální vzory
        for j in JAZYKY_VZORU:
            for stary in (koren / "_puvodni" / j).glob("*.txt"):
                cil, novy = N.AKCE / stary.name, koren / j / stary.name
                if cil.exists() and novy.exists() and _otisk_vzoru(cil) == _otisk_vzoru(stary):
                    cil.write_bytes(novy.read_bytes())
        # 1) nezměněné vzory jiných jazyků pryč
        for j in JAZYKY_VZORU:
            if j == jazyk:
                continue
            for f in (koren / j).glob("*.txt"):
                cil = N.AKCE / f.name
                if cil.exists() and _otisk_vzoru(cil) == _otisk_vzoru(f):
                    cil.unlink()
                    hotove.discard(f"{j}/{f.name}")
        # 2) vzory zvoleného jazyka doplnit
        for f in sorted((koren / jazyk).glob("*.txt")):
            klic = f"{jazyk}/{f.name}"
            if klic not in hotove:
                cil = N.AKCE / f.name
                if not cil.exists():
                    cil.write_bytes(f.read_bytes())
                hotove.add(klic)
        N.nastav_hodnotu("VZORY_PRIDANE", "|".join(sorted(hotove)))
    except OSError:
        pass


def spust_server(port=0):
    N.vytvor_slozky()
    try:                                  # hromadné odebrání / publikum rozdělané při minulém zavření
        from . import kontrola as _K

        def _po_hromadne():
            obnov_prehled()               # mimo zámek přehledu (audit 4 G)
        _K.PO_HROMADNE[0] = _po_hromadne
        _K.spust_hromadne()
        _K.obnov_zapisy()                 # zápisy do fotek z Kontroly, které se při minulém zavření nestihly
    except Exception:
        traceback.print_exc()
    _zaloz_skupiny()
    _dopln_vzory()
    from . import diagnostika as DG
    try:                                  # jednorázová oprava soupisek z importu kódů ve verzích ≤ 1.8.2
        from .kody import oprav_soupisky
        zm = oprav_soupisky()
        if zm and (zm.get("jmena") or zm.get("kluby")):
            DG.zapis(f"Oprava soupisek: {zm}")
        from .sprava import dokonci_presuny, sjednot_nazvy
        zm1 = dokonci_presuny()                       # přejmenování přerušené pádem programu (audit 2 B)
        if zm1:
            DG.zapis(f"Dokončené přesuny: {zm1}")
        zm2 = sjednot_nazvy()
        if zm2:
            DG.zapis(f"Sloučené názvy: {zm2}")
        from .sprava import sjednot_slozky_osob
        zm3 = sjednot_slozky_osob()
        if zm3:
            DG.zapis(f"Sloučené složky osob: {zm3}")
        from .sprava import srovnej_naucene
        zm4 = srovnej_naucene()
        if zm4:
            DG.zapis(f"Přepočítané naučené tváře: {zm4}")
    except Exception as e:  # noqa: BLE001
        DG.zapis_vyjimku("Oprava soupisek", e)
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]
