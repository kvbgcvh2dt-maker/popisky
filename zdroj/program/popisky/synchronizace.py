"""Automatické sdílení databáze tváří přes SOUKROMÝ repozitář na GitHubu.

Každý kolega má v repozitáři vlastní složku  clenove/<jméno>/  s exportem SVÝCH tváří
(info.json + části cast-001.bin, cast-002.bin … – GitHub nepřijme soubor nad 100 MB).
Program:
  1. stáhne exporty ostatních, které se od minula změnily, a SLOUČÍ je (nic nepřepisuje),
  2. nahraje svůj export, pokud se od posledního nahrání změnil.
Fotky převzaté od kolegů se zpět neposílají (repozitář se tak nenafukuje).
Historie repozitáře se při každém nahrání zkrátí na jeden commit, aby nerostl donekonečna.

Přístupový klíč (fine-grained token jen k tomuto repozitáři, oprávnění Contents: Read and write)
je v samostatném souboru .sdileni_klic s právy 600 – nikdy se nevypisuje ani neposílá jinam než na api.github.com.
Do veřejného repozitáře program nic nenahraje.
"""
import base64
import hashlib
import json
import random
import unicodedata
import os
import re
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import nastaveni as N
from .i18n import _

API = "https://api.github.com"
CAST = 30 * 1024 * 1024            # velikost jedné části (GitHub: max. 100 MB na soubor)
MAX_CASTI = 60
MAX_ODPOVED = 110 * 1024 * 1024    # víc GitHub v jednom souboru nevrátí
MAX_INFO = 1024 * 1024
INFO_FORMAT = 2                     # 2 = seznam osob i se stranou, funkcemi a klubem (pro správu z mobilu)
SLOZKA = "clenove"
KLIC = N.KOREN / ".sdileni_klic"
STAV = N.KOREN / ".aktualizace" / "sdileni.json"
ZAMEK = threading.Lock()


class ChybaSynchronizace(Exception):
    omezeni = False                    # audit 8 S: GitHub omezil počet požadavků (403 rate limit / 429) – pauza


# ------------------------------------------------------------------ nastavení a stav
def nastaveni():
    n = N.nacti_nastaveni()
    return {"repo": str(n.get("SDILENI_REPO", "") or "").strip().strip("/"),
            "jmeno": cisty_clen(str(n.get("SDILENI_JMENO", "") or "")),
            "auto": str(n.get("SDILENI_AUTO", "ano")).lower() in ("ano", "a", "yes", "1", "true")}


def cisty_clen(s):
    """Název složky kolegy: písmena (i s diakritikou), číslice, mezera, - a _."""
    s = re.sub(r"[^\w \-]", "", s, flags=re.UNICODE).strip()
    return re.sub(r"\s+", " ", s)[:40]


def platny_repo(repo):
    return bool(re.fullmatch(r"[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}", repo or ""))


SLUZBA_KLICENKA = "cz.lukaskabon.popisky"
UCET_KLICENKA = "sdileni-github"
_klic_cache = {"v": None}


def _klicenka():
    """macOS Klíčenka (Keychain) přes knihovnu keyring – klíč je šifrovaný a chráněný systémem."""
    if sys.platform != "darwin":
        return None
    try:
        import keyring
        k = keyring.get_keyring()
        if "macOS" not in type(k).__module__ and "macOS" not in type(k).__name__:
            return None
        return keyring
    except Exception:
        return None


def uloz_klic(klic):
    klic = (klic or "").strip()
    _klic_cache["v"] = None
    kr = _klicenka()
    if not klic:
        KLIC.unlink(missing_ok=True)
        if kr:
            try:
                kr.delete_password(SLUZBA_KLICENKA, UCET_KLICENKA)
            except Exception:
                pass
        return
    if not re.fullmatch(r"[A-Za-z0-9_]{20,255}", klic):
        raise ChybaSynchronizace(_("Přístupový klíč nevypadá správně – zkopíruj ho celý (začíná github_pat_…)."))
    if kr:
        try:
            kr.set_password(SLUZBA_KLICENKA, UCET_KLICENKA, klic)
            KLIC.unlink(missing_ok=True)            # v Klíčence je bezpečněji než v souboru
            return
        except Exception:
            pass
    KLIC.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(KLIC, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(klic)
    os.chmod(KLIC, 0o600)


def _klic():
    if _klic_cache["v"]:
        return _klic_cache["v"]
    kr = _klicenka()
    v = ""
    if kr:
        try:
            v = kr.get_password(SLUZBA_KLICENKA, UCET_KLICENKA) or ""
        except Exception:
            v = ""
    if not v:
        try:
            v = KLIC.read_text().strip()
        except OSError:
            v = ""
        if v and kr:                                  # převod ze souboru do Klíčenky
            try:
                kr.set_password(SLUZBA_KLICENKA, UCET_KLICENKA, v)
                KLIC.unlink(missing_ok=True)
            except Exception:
                pass
    _klic_cache["v"] = v or None
    return v


def ma_klic():
    return bool(_klic())


def kde_je_klic():
    if _klicenka() and not KLIC.exists() and _klic():
        return "klicenka"
    return "soubor" if KLIC.exists() else ""


ZALOHA_STAVU = STAV.with_name("sdileni.zaloha.json")


def nacti_stav():
    """Audit 8 S: poškozený / uříznutý stav (výpadek proudu, ruční úprava) se nesmí tiše nahradit prázdným –
    ztratila by se fronta neodeslaných oprav i evidence převzatých fotek (ty by se pak nahrály jako moje = zdvojení).
    Druhá kopie stavu se zapisuje s každým uložením; poškozený soubor zůstane vedle (.poskozeny)."""
    try:
        d = json.loads(STAV.read_text(encoding="utf-8"))
        if isinstance(d, dict):
            return d
    except FileNotFoundError:
        return {}
    except Exception:
        pass
    N.cti_json(STAV)                                   # uschová poškozený soubor vedle
    return N.cti_json(ZALOHA_STAVU)


STAV_ZAMEK = N.ZAMEK_DB          # 2.8.4: stejný zámek jako zápisy databáze – dva zámky v opačném pořadí by se zablokovaly
# „cizi“ (soubory převzaté od kolegů) tu není: zapisuje se jen pod zámkem databáze (_cizi_pridej, presun_cizi,
# _cizi_orez) – starší kopie ze začátku synchronizace by přepsala přesun při přejmenování z okna (audit 2 B)
_MOJE_KLICE = ("repo", "posledni_pokus", "stazeno", "stazeno_chyba", "nahrany_otisk", "posledni", "chyba", "info_format", "moje_info_sha", "posledni_nahrani")


def _uloz_sync_cast(stav):
    """Synchronizace uloží jen své údaje – opravy/návrhy mezitím přidané z okna se nepřepíšou."""
    with STAV_ZAMEK:
        akt = nacti_stav()
        akt.update({k: stav[k] for k in _MOJE_KLICE if k in stav})
        _uloz_stav(akt)


def _uloz_stav(s):
    STAV.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(s, ensure_ascii=False, indent=1)
    N.zapis_atomicky(STAV, text)                       # audit 8 S: i s fsync – po výpadku proudu nezůstane prázdný
    try:
        N.zapis_atomicky(ZALOHA_STAVU, text)
    except OSError:
        pass


# ------------------------------------------------------------------ osoby, které si fotograf nepřeje sdílet (pokročilé)
NESDILET = N.KOREN / "nesdilet.json"


def nesdilet():
    try:
        d = json.loads(NESDILET.read_text(encoding="utf-8"))
        return [str(x) for x in d if isinstance(x, str)][:5000]
    except Exception:
        return []


def nastav_nesdilet(jmena):
    vysl, videno = [], set()
    for j in jmena or []:
        j = " ".join(str(j).split())[:120]
        if j and N.normalizuj(j) not in videno:
            videno.add(N.normalizuj(j))
            vysl.append(j)
    NESDILET.write_text(json.dumps(sorted(vysl, key=N.normalizuj), ensure_ascii=False, indent=1), encoding="utf-8")
    return vysl


def je_nesdileny(*jmena):
    ns = {N.normalizuj(x) for x in nesdilet()}
    return any(N.normalizuj(str(j)) in ns for j in jmena if j)


def prejmenuj_v_nesdilenych(stare, nove):
    ns = nesdilet()
    if any(N.normalizuj(x) == N.normalizuj(stare) for x in ns):
        nastav_nesdilet([nove if N.normalizuj(x) == N.normalizuj(stare) else x for x in ns])


# ------------------------------------------------------------------ GitHub API
def _pozadavek(metoda, cesta, data=None, raw=False, klic=None):
    """Jeden požadavek na GitHub API. Vrací dict (JSON) nebo bytes (raw=True). klic = jiný než ke sdílené databázi."""
    klic = klic or _klic()
    if not klic:
        raise ChybaSynchronizace(_("Chybí přístupový klíč ke sdílené databázi."))
    hl = {"Authorization": f"Bearer {klic}", "X-GitHub-Api-Version": "2022-11-28",
          "User-Agent": "Popisky", "Accept": "application/vnd.github.raw" if raw else "application/vnd.github+json"}
    telo = None
    if data is not None:
        telo = json.dumps(data).encode()
        hl["Content-Type"] = "application/json"
    req = urllib.request.Request(API + cesta, data=telo, method=metoda, headers=hl)
    import http.client
    try:
        from .sit import otevri
        with otevri(req, timeout=300, povolene_hosty={"api.github.com"}) as r:
            b = r.read(MAX_ODPOVED + 1)
        if len(b) > MAX_ODPOVED:
            raise ChybaSynchronizace(_("Soubor je pro GitHub příliš velký."))
        from .statistiky import pricti
        pricti(nahrano_b=len(telo or b""), stazeno_b=len(b))
    except urllib.error.HTTPError as e:
        try:
            obsah = e.read()[:500]
        except Exception:
            obsah = b""
        raise _chyba_http(e.code, obsah)
    except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
        # audit 8 S: i spojení přerušené uprostřed stahování (IncompleteRead, uspání Macu, výpadek Wi-Fi)
        raise ChybaSynchronizace(_("GitHub není dostupný ({e}). Zkusím to později.", e=getattr(e, "reason", e)))
    if raw:
        return b
    try:
        return json.loads(b) if b else {}
    except ValueError:                                 # audit 8 S: místo JSON stránka proxy / výpadku GitHubu
        raise ChybaSynchronizace(_("GitHub není dostupný ({e}). Zkusím to později.", e="JSON"))


def _chyba_http(kod, telo=b""):
    ch = _hlaska_http(kod, telo)
    ch.kod = kod
    return ch


def _hlaska_http(kod, telo):
    if kod == 401:
        return ChybaSynchronizace(_("Přístupový klíč je neplatný nebo mu vypršela platnost."))
    if kod == 404:
        return ChybaSynchronizace(_("Repozitář nenalezen, nebo k němu klíč nemá přístup."))
    if kod == 429 or (kod == 403 and b"rate limit" in telo.lower()):
        ch = ChybaSynchronizace(_("GitHub dočasně omezil počet požadavků. Zkusím to později."))
        ch.omezeni = True                              # audit 8 S: pauza nezávisle na jazyku hlášky
        return ch
    if kod == 403:
        return ChybaSynchronizace(_("Klíč nemá oprávnění zapisovat do repozitáře (Contents: Read and write)."))
    if kod == 422 and b"too large" in telo.lower():
        return ChybaSynchronizace(_("Soubor je pro GitHub příliš velký."))
    return ChybaSynchronizace(_("GitHub vrátil chybu {k}.", k=kod))


def _repo_cesta(repo):
    return f"/repos/{repo}"


def over_pristup(repo=None):
    """Ověří klíč a repozitář. Repozitář MUSÍ být soukromý."""
    repo = repo or nastaveni()["repo"]
    if not platny_repo(repo):
        raise ChybaSynchronizace(_("Zadej repozitář ve tvaru uživatel/název."))
    info = _pozadavek("GET", _repo_cesta(repo))
    if not info.get("private"):
        raise ChybaSynchronizace(_("Repozitář je VEŘEJNÝ – sdílení databáze je zastaveno. Nastav ho na GitHubu jako soukromý (Private)."))
    prava = info.get("permissions") or {}
    if prava and not prava.get("push"):
        raise ChybaSynchronizace(_("Klíč nemá oprávnění zapisovat do repozitáře (Contents: Read and write)."))
    return {"repo": info.get("full_name", repo), "vetev": info.get("default_branch") or "main"}


def _hlava(repo, vetev):
    ref = _pozadavek("GET", f"{_repo_cesta(repo)}/git/ref/heads/{vetev}")
    commit = ref["object"]["sha"]
    c = _pozadavek("GET", f"{_repo_cesta(repo)}/git/commits/{commit}")
    return commit, c["tree"]["sha"]


def _strom(repo, strom_sha):
    t = _pozadavek("GET", f"{_repo_cesta(repo)}/git/trees/{strom_sha}?recursive=1")
    if t.get("truncated"):
        # GitHub vrátil jen část stromu – s neúplným seznamem souborů by samooprava i nahrávání dělaly chyby
        raise ChybaSynchronizace(_("Sdílená databáze má příliš mnoho souborů – GitHub nevrátil celý seznam. Napiš správci."))
    return {e["path"]: e for e in t.get("tree", []) if e.get("type") == "blob"}


def _blob(repo, sha):
    return _pozadavek("GET", f"{_repo_cesta(repo)}/git/blobs/{sha}", raw=True)


MAX_MEZIPAMET_BLOBU = 32 * 1024 * 1024
_MALE_BLOBY_B = [0]
_MALE_BLOBY = {}          # sha → obsah malých souborů (info.json, návrhy…): stejný sha = stejný obsah, nestahuje se znovu


def _maly_blob(repo, sha, limit=1024 * 1024):
    if sha in _MALE_BLOBY:
        return _MALE_BLOBY[sha]
    raw = _blob(repo, sha)
    if len(raw) <= limit:
        # audit 8 S: limit i na velikost – info.json kolegů (stovky kB) se mění s každým jejich nahráním
        # a aplikace otevřená celý den by jinak držela v paměti stovky MB starých verzí
        if len(_MALE_BLOBY) > 3000 or _MALE_BLOBY_B[0] + len(raw) > MAX_MEZIPAMET_BLOBU:
            _MALE_BLOBY.clear()
            _MALE_BLOBY_B[0] = 0
        _MALE_BLOBY[sha] = raw
        _MALE_BLOBY_B[0] += len(raw)
    return raw


def clenove(repo=None):
    """Seznam kolegů ve sdíleném repozitáři: {jméno: info.json}."""
    p = over_pristup(repo)
    _c, strom = _hlava(p["repo"], p["vetev"])
    soubory = _strom(p["repo"], strom)
    out = {}
    for cesta, e in soubory.items():
        casti = cesta.split("/")
        if len(casti) == 3 and casti[0] == SLOZKA and casti[2] == "info.json":
            try:
                out[casti[1]] = json.loads(_blob(p["repo"], e["sha"]))
            except Exception:
                continue
    return out


# ------------------------------------------------------------------ evidence převzatých souborů
def _soubory_db():
    from .databaze import VYREZY
    out = set()
    for koren in (N.TVARE, VYREZY):
        if koren.exists():
            for f in koren.rglob("*"):
                if f.is_file():
                    out.add(str(f.relative_to(N.DATABAZE)))
    return out


def _cizi():
    return set(nacti_stav().get("cizi", []))


def _cizi_pridej(nove):
    """Soubory, které právě přinesla data kolegy (volá se pod zámkem databáze)."""
    if not nove:
        return
    with STAV_ZAMEK:
        st = nacti_stav()
        st["cizi"] = sorted(set(st.get("cizi", [])) | set(nove))
        _uloz_stav(st)


def _cizi_orez():
    """Smazané soubory už nesledovat."""
    with STAV_ZAMEK:
        st = nacti_stav()
        c = set(st.get("cizi", []))
        zbyva = c & _soubory_db()
        if zbyva != c:
            st["cizi"] = sorted(zbyva)
            _uloz_stav(st)


def uz_neni_cizi(cesty):
    """Soubory, které odteď posílám kolegům já (2.9.2: tvář vrácená z koše)."""
    with STAV_ZAMEK:
        st = nacti_stav()
        nove = [x for x in st.get("cizi", []) if x not in set(cesty)]
        if len(nove) != len(st.get("cizi", [])):
            st["cizi"] = nove
            _uloz_stav(st)


def presun_cizi(pary):
    """Přesun souborů / složek v databázi (přejmenování osoby nebo skupiny, sloučení, zmenšení fotky):
    převzaté od kolegů zůstanou převzaté i pod novou cestou – jinak by je fotograf nahrál do repa znovu jako
    svoje a s každým přejmenováním by repozitář rostl. pary: [(stará cesta, nová cesta)] (absolutní)."""
    mapa = []
    for a, b in pary:
        try:
            ra, rb = str(Path(a).relative_to(N.DATABAZE)), str(Path(b).relative_to(N.DATABAZE))
        except ValueError:
            continue
        if ra != rb:
            mapa.append((ra, rb))
    if not mapa:
        return
    with STAV_ZAMEK:
        st = nacti_stav()
        c = list(st.get("cizi", []))
        if not c:
            return
        nove = []
        for x in c:
            for ra, rb in mapa:
                if x == ra:
                    x = rb
                elif x.startswith(ra + "/"):
                    x = rb + x[len(ra):]
            nove.append(x)
        if nove != c:
            st["cizi"] = sorted(set(nove))
            _uloz_stav(st)


def _otisk_zdroju(cizi):
    """Rychlý otisk mých dat (cesty, velikosti, časy změn) – jestli je co nahrávat."""
    from .databaze import NAUCENE
    h = hashlib.sha256()
    for rel in sorted(_soubory_db() - cizi):
        p = N.DATABAZE / rel
        try:
            st = p.stat()
        except OSError:
            continue
        h.update(f"{rel}|{st.st_size}|{int(st.st_mtime)}\n".encode())
    h.update(("nesdilet:" + "|".join(sorted(N.normalizuj(x) for x in nesdilet()))).encode())
    for d in (N.SOUPISKY, NAUCENE):
        if d.exists():
            for p in sorted(d.glob("*")):
                if p.is_file():
                    st = p.stat()
                    h.update(f"{p.name}|{st.st_size}|{int(st.st_mtime)}\n".encode())
    return h.hexdigest()


# ------------------------------------------------------------------ hlavní běh
ZAMEK_SOUBOR = N.KOREN / ".aktualizace" / "synchronizace.lock"


def _zamek_procesu():
    """Audit 8 S: zámek i mezi procesy (Popisky otevřené dvakrát – aplikace a „Spustit v prohlížeči“). Dvě souběžná
    sloučení dat kolegů do jedné databáze by zdvojila fotky. flock systém uvolní sám i po pádu programu."""
    try:
        import fcntl
    except ImportError:
        return None
    ZAMEK_SOUBOR.parent.mkdir(parents=True, exist_ok=True)
    f = open(ZAMEK_SOUBOR, "a")
    try:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        raise ChybaSynchronizace(_("Synchronizace už běží."))
    return f


def synchronizovat(hlaseni=print, vynutit=False, jen_nahrat=False):
    """Stáhne a sloučí změny kolegů, pak nahraje svoje. Vrací souhrn."""
    if not ZAMEK.acquire(blocking=False):
        raise ChybaSynchronizace(_("Synchronizace už běží."))
    try:
        zp = _zamek_procesu()
    except BaseException:
        ZAMEK.release()
        raise
    try:
        return _synchronizovat(hlaseni, vynutit, jen_nahrat)
    except ChybaSynchronizace as e:
        if getattr(e, "omezeni", False):
            _pauza(20)                                 # GitHub omezil počet požadavků – chvíli počkat
        raise
    finally:
        N.ZMENY_DB["sync"] = None
        if zp is not None:
            zp.close()                                 # zavření souboru uvolní flock
        ZAMEK.release()


MAX_MALY = 64 * 1024


def _sprava_faze(repo, vetev, nas, hlaseni):
    from . import opravy as O
    from . import spravci as SP
    _c, strom_sha = _hlava(repo, vetev)
    soubory = _strom(repo, strom_sha)

    def maly_json(e):
        try:
            if int(e.get("size") or 0) > MAX_MALY:      # velikost je ve stromu – obří soubor se vůbec nestahuje
                raise ValueError
        except (TypeError, ValueError):
            raise ValueError
        raw = _maly_blob(repo, e["sha"])
        if len(raw) > MAX_MALY:
            raise ValueError
        d = json.loads(raw)
        if not isinstance(d, dict):
            raise ValueError
        return d

    # seznam správců (platí jen podepsaný a novější; podpis se ověří DŘÍV, než se porovnají verze)
    _sprava_spravci(soubory, maly_json, hlaseni, repo)
    with STAV_ZAMEK:
        s = nacti_stav()
        znama = set(s.get("opravy", {}))
        spatne = set(s.get("opravy_neplatne", []))
        if s.get("znam_typy") != O.ZNAME_TYPY or s.get("neplatne_seznam") != int(SP.seznam().get("verze", 0) or 0):
            spatne = set()                             # změnil se seznam správců / verze programu → zkusit znovu
    from . import zapis_mobil as ZM
    ZM.prijmi_schranku(soubory, maly_json)
    # opravy – stahují se jen nové (id je v názvu souboru); neplatné se poznají podle obsahu (sha)
    nove = []
    for cesta, e in soubory.items():
        if cesta.startswith("opravy/") and cesta.endswith(".json"):
            oid = cesta.rsplit("-", 1)[-1][:-5]
            if oid in znama or e.get("sha") in spatne:
                continue
            try:
                nove.append((maly_json(e), e.get("sha")))
            except Exception:
                continue
    if nove:
        with STAV_ZAMEK:
            if O.zpracuj_z_repa(nove, hlaseni):
                O.konvergence()                        # souběžná přejmenování téže osoby se sejdou u jednoho jména
    # přestupy hráčů – smí kdokoli, platí nejnovější (stahují se jen nové, id je v názvu souboru)
    from . import prestupy as PR
    with STAV_ZAMEK:
        znam_pr = set(nacti_stav().get("prestupy", {}))
    nove_pr = []
    for cesta, e in soubory.items():
        if cesta.startswith(PR.SLOZKA) and cesta.endswith(".json") and cesta.rsplit("-", 1)[-1][:-5] not in znam_pr:
            try:
                nove_pr.append(maly_json(e))
            except Exception:
                continue
    if nove_pr:
        PR.prijmi(nove_pr, hlaseni)
    PR.proved_vse()
    try:                                              # opravy a přestupy bez nových dat kolegů → i tak nové CR (2.8.4)
        from .pm import obnov_cr_pozdeji
        obnov_cr_pozdeji(2.0)
    except Exception:
        pass
    # návrhy a žádosti (pro správce v okně); návrh z mého propojeného mobilu se rovnou podepíše a rozešle
    from . import mobil as M
    from . import nalezy_mobil as NM
    navrhy, zadosti, vyrizene = {}, {}, set()
    z_mobilu_vyridit = []                              # audit 10 M: schválení / zamítnutí návrhu kolegy z mobilu
    ja_spravce = SP.jsem_spravce()
    for cesta, e in soubory.items():
        try:
            if cesta.startswith("navrhy/") and cesta.endswith(".json"):
                d = maly_json(e)
                if ja_spravce and (z_mobilu := M.over(d)) and M.platne_vyrizeni(z_mobilu):
                    z_mobilu_vyridit.append(z_mobilu)   # až po načtení všech návrhů (návrh kolegy může být dál)
                    continue
                if ja_spravce and (z_mobilu := M.over(d)) and NM.platny(z_mobilu):
                    NM.proved(z_mobilu, hlaseni)        # 2.9.2: „Je to v pořádku“ / „Jsou to různí lidé“ z mobilu
                    continue
                if ja_spravce and (z_mobilu := M.over(d)) and O._platna_data(z_mobilu.get("typ"), z_mobilu.get("data")):
                    with STAV_ZAMEK:
                        hotove = nacti_stav().get("mobil_vyrizene", [])
                    if z_mobilu["id"] not in hotove:
                        o = O.schval_navrh(z_mobilu)
                        with STAV_ZAMEK:
                            st = nacti_stav()
                            st["mobil_vyrizene"] = (st.get("mobil_vyrizene", []) + [z_mobilu["id"]])[-500:]
                            _uloz_stav(st)
                        hlaseni(_("Oprava z mobilu provedena: {p}", p=O.popis(o)))
                    else:
                        O.do_fronty(f"navrhy/{z_mobilu['id']}.json", None)   # zopakovaný starý návrh jen uklidit
                    continue
                if O._platna_data(d.get("typ"), d.get("data")) and isinstance(d.get("id"), str):
                    navrhy[d["id"]] = {k: d.get(k) for k in ("id", "typ", "data", "kdo", "kdy")}
            elif cesta.startswith("zadosti/") and cesta.endswith(".json"):
                d = maly_json(e)
                SP._verejny_z_b64(d.get("klic", ""))
                jm = " ".join(str(d.get("jmeno", "")).split())[:60]
                zadosti[d["klic"]] = {"jmeno": jm, "klic": d["klic"], "kdy": str(d.get("kdy", ""))[:20],
                                      "otisk": SP.otisk_klice(d["klic"]), "cesta": cesta}
            elif cesta.startswith("vyrizene/") and cesta.endswith(".json"):
                d = maly_json(e)
                if SP.podpis_plati(d) and SP.klic_plati(d.get("klic"), d.get("kdy", "")) and isinstance(d.get("id"), str):
                    vyrizene.add(d["id"])
        except Exception:
            continue
    for z_mobilu in z_mobilu_vyridit:
        try:
            _vyrid_z_mobilu(z_mobilu, navrhy, hlaseni)
        except Exception as ex:                         # jeden vadný pokyn nesmí zastavit synchronizaci
            hlaseni(_("Příkaz správce se nepodařilo provést: {e}", e=ex))
    try:
        from . import hlaseni as HL                   # hlášení problémů od kolegů (pro správce)
        HL.prijmi(soubory, maly_json)
    except Exception:
        pass
    # samooprava: opravy a přestupy, které v repozitáři chybí nebo jsou přepsané jiným obsahem (souběžný zápis
    # kolegy, podvrh se stejným názvem), pošle znovu kdokoli, kdo je zná – nic se tak neztratí
    _samooprava(soubory, maly_json)
    with STAV_ZAMEK:
        s = nacti_stav()
        s["navrhy"] = navrhy
        fronta = s.setdefault("k_odeslani", {})
        # žádost, kterou jsem už vyřídil, ale smazání teprve čeká na odeslání, znovu neukazovat
        s["zadosti"] = _zadosti_pro_okno({k: z for k, z in zadosti.items() if fronta.get(z["cesta"], "") is not None})
        _moje_navrhy(s, navrhy, vyrizene, fronta)
        _uloz_stav(s)
        fronta = dict(s.get("k_odeslani", {}))
    try:                                                # příkazy správce na dálku (jednou, podepsané)
        from . import doktor as DK
        DK.proved_prikazy(soubory, maly_json, hlaseni)
    except Exception as ex:                             # příkaz nesmí zastavit synchronizaci
        hlaseni(_("Příkaz správce se nepodařilo provést: {e}", e=ex))
    # odeslání čekajících oprav, návrhů, žádostí a seznamu správců
    if fronta:
        obsah = {k: (v.encode("utf-8") if isinstance(v, str) else None) for k, v in fronta.items()}
        if SP.SOUBOR_REPO in obsah and obsah[SP.SOUBOR_REPO] is None:
            obsah.pop(SP.SOUBOR_REPO)
        zapis_do_repa(repo, vetev, obsah, f"Popisky: opravy a správa – {nas['jmeno']}")
        if SP.SOUBOR_REPO in obsah:
            with STAV_ZAMEK:
                st = nacti_stav()
                st["spravci_repo"] = repo
                _uloz_stav(st)
        with STAV_ZAMEK:
            s = nacti_stav()
            for k in obsah:
                if s.get("k_odeslani", {}).get(k, "×") == fronta.get(k, "×"):
                    s["k_odeslani"].pop(k, None)
            _uloz_stav(s)
        hlaseni(_("Odesláno oprav a návrhů: {n}", n=len(obsah)))


def _sprava_spravci(soubory, maly_json, hlaseni, repo=""):
    from . import spravci as SP

    def svazat():                                     # uložený seznam správců patří k tomuto repozitáři
        with STAV_ZAMEK:
            st = nacti_stav()
            if st.get("spravci_repo") != repo:
                st["spravci_repo"] = repo
                _uloz_stav(st)
    if SP.SOUBOR_REPO not in soubory:
        return
    try:
        vzdaleny = maly_json(soubory[SP.SOUBOR_REPO])
    except Exception:
        return
    with STAV_ZAMEK:
        cekam = nacti_stav().get("k_odeslani", {}).get(SP.SOUBOR_REPO)
    platny = SP.podpis_plati(vzdaleny)
    if cekam:
        try:
            muj = json.loads(cekam)
            mv = int(muj.get("verze", 0))
            vv = int(vzdaleny.get("verze", 0)) if platny else -1
        except (TypeError, ValueError):
            return
        # jen PLATNĚ podepsaný seznam od důvěryhodného správce může přebít mou čekající změnu
        if vv >= mv and vzdaleny.get("podpis") != muj.get("podpis") and SP.over_seznam(vzdaleny, i_stejnou=True):
            with STAV_ZAMEK:
                st = nacti_stav()
                st.get("k_odeslani", {}).pop(SP.SOUBOR_REPO, None)
                _uloz_stav(st)
            if SP.prijmi(vzdaleny, i_stejnou=True):
                hlaseni(_("Seznam správců mezitím změnil jiný správce – svou změnu zopakuj."))
        return
    if SP.prijmi(vzdaleny):
        svazat()
        hlaseni(_("Seznam správců aktualizován."))
        return
    if vzdaleny.get("podpis") and vzdaleny.get("podpis") == SP.seznam().get("podpis"):
        svazat()
        return
    if nacti_stav().get("spravci_repo") != repo:
        return                                        # můj seznam patří k jinému repozitáři – nic nenahrávat
    # návrat seznamu na starší verzi (nebo nepodepsaný / neplatný soubor): pošlu znovu svůj platný seznam
    mistni = SP.seznam()
    try:
        vv = int(vzdaleny.get("verze", 0)) if platny else -1
    except (TypeError, ValueError):
        vv = -1
    if mistni.get("podpis") and SP.podpis_plati(mistni) and vzdaleny.get("podpis") != mistni.get("podpis") \
            and vv < int(mistni.get("verze", 0) or 0):
        with STAV_ZAMEK:
            st = nacti_stav()
            st.setdefault("k_odeslani", {})[SP.SOUBOR_REPO] = json.dumps(mistni, ensure_ascii=False)
            st["spravci_navrat"] = {"kdy": time.strftime("%Y-%m-%dT%H:%M:%S"), "v_repu": vv,
                                    "mistni": int(mistni.get("verze", 0) or 0)}
            _uloz_stav(st)
        hlaseni(_("Seznam správců ve sdílené databázi byl starší nebo neplatný – obnovuji platnou verzi."))


def _zadosti_pro_okno(zadosti):
    """Žádosti o správcovství: klíč = jméno (při shodě jmen jméno + otisk klíče) a upozornění,
    když stejné jméno žádá s jiným klíčem nebo patří správci s jiným klíčem."""
    from . import spravci as SP
    duvera = SP.duveryhodne_klice()
    zbyva = [z for z in zadosti.values() if z["klic"] not in duvera]
    jmena_spravcu = {N.normalizuj(v): k for k, v in duvera.items()}
    pocet = {}
    for z in zbyva:
        pocet[N.normalizuj(z["jmeno"])] = pocet.get(N.normalizuj(z["jmeno"]), 0) + 1
    out = {}
    for z in sorted(zbyva, key=lambda z: z["kdy"]):
        kj = N.normalizuj(z["jmeno"])
        z = dict(z)
        z["varovani"] = pocet[kj] > 1 or (kj in jmena_spravcu and jmena_spravcu[kj] != z["klic"])
        out[f"{z['jmeno']} [{z['otisk']}]" if pocet[kj] > 1 else z["jmeno"]] = z
    return out


def _vyrid_z_mobilu(z_mobilu, navrhy, hlaseni):
    """Audit 10 M: správce na mobilu schválil / zamítl návrh kolegy. Schválí se jen návrh, který v repozitáři
    pořád je a má STEJNÝ obsah, jaký správce na mobilu viděl (kolega ho mezitím mohl přepsat)."""
    from . import opravy as O
    d = z_mobilu["data"]
    with STAV_ZAMEK:
        hotove = nacti_stav().get("mobil_vyrizene", [])
    puv = navrhy.get(d["navrh"])
    if z_mobilu["id"] not in hotove and puv:
        if d["vysledek"] == "zamitnout":
            O.zamitni_navrh(puv["id"])
            navrhy.pop(puv["id"], None)
            hlaseni(_("Z mobilu zamítnut návrh od {k}: {p}", k=puv.get("kdo", "?"), p=O.popis(puv)))
        elif puv.get("typ") == d.get("typ") and puv.get("data") == d.get("data"):
            o = O.schval_navrh(puv)
            navrhy.pop(puv["id"], None)
            hlaseni(_("Z mobilu schválen návrh od {k}: {p}", k=puv.get("kdo", "?"), p=O.popis(o)))
        else:
            hlaseni(_("Návrh od {k} se mezitím změnil – schval ho v okně Popisků.", k=puv.get("kdo", "?")))
    with STAV_ZAMEK:
        st = nacti_stav()
        if z_mobilu["id"] not in st.get("mobil_vyrizene", []):
            st["mobil_vyrizene"] = (st.get("mobil_vyrizene", []) + [z_mobilu["id"]])[-500:]
        st.setdefault("k_odeslani", {})[f"navrhy/{z_mobilu['id']}.json"] = None
        _uloz_stav(st)


def _moje_navrhy(s, navrhy, vyrizene, fronta):
    """Moje návrhy: vyřízené (schválené / zamítnuté) zapomenout, ZTRACENÉ (v repozitáři chybí a vyřízení
    nikde není – přepsal je souběžný zápis) poslat znovu."""
    opravy = list(s.get("opravy", {}).values())
    schvalene = {o.get("navrh_id") for o in opravy if isinstance(o, dict) and o.get("navrh_id")}
    hranice = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - 14 * 86400))
    for nid, n in list(s.get("moje_navrhy", {}).items()):
        if nid in navrhy or f"navrhy/{nid}.json" in fronta:
            continue
        stejna = any(isinstance(o, dict) and o.get("typ") == n.get("typ") and o.get("data") == n.get("data")
                     and str(o.get("kdy", "")) >= str(n.get("kdy", "")) for o in opravy)
        znovu = s.setdefault("navrhy_znovu", {})
        # ztracený návrh se pošle znovu nejvýš jednou: když zmizí podruhé, smazal ho nejspíš správce se starší
        # verzí programu (ta vyřízení neeviduje) – pak se zapomene, jinak by se posílal donekonečna
        if nid in vyrizene or nid in schvalene or stejna or str(n.get("kdy", "")) < hranice or znovu.get(nid, 0) >= 1:
            s["moje_navrhy"].pop(nid)
            znovu.pop(nid, None)
        else:
            fronta[f"navrhy/{nid}.json"] = json.dumps(n, ensure_ascii=False)
            znovu[nid] = znovu.get(nid, 0) + 1


MAX_OVERENI = 40               # nejvýš tolik souborů se při jedné synchronizaci stáhne kvůli kontrole obsahu


def _git_sha(data: bytes):
    """sha, které má soubor s tímto obsahem v gitu (GitHub ho vrací ve stromu) – ověření bez stahování."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def _samooprava(soubory, maly_json):
    """Opravy a přestupy, které v repozitáři chybějí nebo mají jiný obsah, zařadí k nahrání.
    - chybějící soubor → poslat znovu (bez stahování),
    - existující: obsah se ověří porovnáním git sha (bez stahování); jen když nesedí (jiný zápis JSON),
      stáhne se – nejvýš MAX_OVERENI za synchronizaci (po přechodu ze starší verze se ověřování rozloží),
    - chyba sítě při stahování = nic nepřepisovat (zkusí se příště)."""
    from . import opravy as O
    from . import prestupy as PR
    with STAV_ZAMEK:
        s = nacti_stav()
        fr = s.setdefault("k_odeslani", {})
        overene = s.setdefault("overene_soubory", {})
        doplneno, stazeno = 0, 0
        polozky = [(PR.cesta(d), {k: v for k, v in d.items() if k not in ("prijato", "z_cislo") or (k == "z_cislo" and d.get("podpis"))})   # „prijato“, „z_cislo“ jen moje evidence
                   for d in s.get("prestupy", {}).values() if PR.platny(d)]
        polozky += [(O.cesta_opravy(o), o) for o in s.get("opravy", {}).values()
                    if isinstance(o, dict) and o.get("kdy") and o.get("id")]
        for c, d in polozky:
            if c in fr:
                continue
            e = soubory.get(c)
            if e is not None:
                if overene.get(c) == e.get("sha") or e.get("sha") in (
                        _git_sha(json.dumps(d, ensure_ascii=False).encode("utf-8")),
                        _git_sha(json.dumps(d, ensure_ascii=False, indent=1).encode("utf-8"))):
                    overene[c] = e.get("sha")
                    continue
                if stazeno >= MAX_OVERENI:
                    continue                           # zbytek se ověří při dalších synchronizacích
                stazeno += 1
                try:
                    obsah = maly_json(e)
                except ValueError:
                    obsah = None                       # poškozený / obří / ne-JSON soubor = přepsaný
                except Exception:
                    continue                           # výpadek sítě, limit GitHubu – nic nepřepisovat
                if obsah == d:
                    overene[c] = e.get("sha")
                    continue
            fr[c] = json.dumps(d, ensure_ascii=False)
            doplneno += 1
        for c in list(overene):
            if c not in soubory:
                overene.pop(c)
        _uloz_stav(s)
    return doplneno


def _pauza(minut):
    with STAV_ZAMEK:
        s = nacti_stav()
        s["pauza_do"] = time.time() + minut * 60
        _uloz_stav(s)


def v_pauze():
    try:
        do = float(nacti_stav().get("pauza_do", 0) or 0)
    except (TypeError, ValueError):
        return False
    # audit 8 S: pauza je nejvýš 20 minut – vzdálenější konec = hodiny byly posunuté, pauza neplatí
    return time.time() < do <= time.time() + 3600


def _synchronizovat(hlaseni, vynutit, jen_nahrat=False):
    from .sdileni import ChybaSdileni, export_databaze, sloucit
    nas = nastaveni()
    if not nas["repo"]:
        raise ChybaSynchronizace(_("Nejdřív vyplň sdílený repozitář."))
    if not nas["jmeno"]:
        raise ChybaSynchronizace(_("Nejdřív vyplň své jméno pro sdílení."))
    p = over_pristup(nas["repo"])
    repo, vetev = p["repo"], p["vetev"]
    with STAV_ZAMEK:
        stav = nacti_stav()
        if stav.get("repo") and stav.get("repo") != repo:
            # jiný repozitář: seznam správců z toho minulého sem nepatří (nesmí se sem nahrát ani v něm platit)
            from . import spravci as SP
            if SP.LOKALNI.exists():
                SP.LOKALNI.replace(SP.LOKALNI.with_name("spravci-predchozi-repozitar.json"))
            stav.get("k_odeslani", {}).pop(SP.SOUBOR_REPO, None)
            stav.pop("spravci_repo", None)
        if stav.get("repo") != repo:                   # jiný repozitář = stahování začne načisto (fronta zůstane)
            for k in ("stazeno", "stazeno_chyba", "cizi", "nahrany_otisk", "opravy", "opravy_neplatne", "navrhy", "zadosti", "prestupy", "hlaseni", "hlaseni_historie", "hlaseni_zpravy", "moje_info_sha", "nalezy_mobil", "tvare_mobil"):
                stav.pop(k, None)
            stav["repo"] = repo
            _uloz_stav(stav)

    # ---------- 0) správci, opravy, návrhy, žádosti (a odeslání mých čekajících)
    _sprava_faze(repo, vetev, nas, hlaseni)
    stav = nacti_stav()
    stazeno = stav.setdefault("stazeno", {})
    # audit 8 S: data kolegy, která se nedají sloučit (poškozený balíček, novější formát), se znovu nestahují při
    # každé synchronizaci (až stovky MB každých 15 minut) – zkusí se, až je kolega změní, nebo po aktualizaci programu
    chybne = stav.get("stazeno_chyba") if isinstance(stav.get("stazeno_chyba"), dict) else {}
    stav["stazeno_chyba"] = chybne
    cizi = _cizi()
    nove_kluby = set()                                 # kluby, které vznikly až z dat kolegů (pro opakované smazání)
    souhrn = {"stazeno_od": [], "nove_osoby": 0, "nove_fotky": 0, "nahrano": False, "velikost": 0, "rozdily": []}

    # ---------- 1) stáhnout kolegy
    N.ZMENY_DB["sync"] = threading.get_ident()
    zmeny_pred = N.ZMENY_DB["n"]                       # dřív než otisk – změna mezi tím = raději nahrát
    otisk_pred = _otisk_zdroju(cizi)
    _c, strom_sha = _hlava(repo, vetev)
    soubory = _strom(repo, strom_sha)
    # po změně z práce se jen nahrává; data kolegů se stahují podle plánu (každých 15 minut)
    for cesta, e in ([] if jen_nahrat else sorted(soubory.items())):
        cc = cesta.split("/")
        if len(cc) != 3 or cc[0] != SLOZKA or cc[2] != "info.json" or cc[1] == nas["jmeno"]:
            continue
        clen = cc[1]
        if cisty_clen(clen) != clen:
            continue
        try:
            raw = _maly_blob(repo, e["sha"])
            if len(raw) > MAX_INFO:
                raise ValueError
            info = json.loads(raw)
            if not isinstance(info, dict) or not isinstance(info.get("casti"), list):
                raise ValueError
        except Exception:
            hlaseni(_("{c}: poškozený záznam – přeskočeno.", c=clen))
            continue
        if not vynutit and stazeno.get(clen) == info.get("otisk"):
            continue
        znacka_chyby = [str(info.get("otisk")), _verze()]
        if not vynutit and chybne.get(clen) == znacka_chyby:
            continue
        casti = info.get("casti") or []
        try:
            vadne = (not casti or len(casti) > MAX_CASTI or not all(isinstance(c, dict) for c in casti)
                     or sum(int(c.get("velikost", 0) or 0) for c in casti) > MAX_CASTI * CAST)
        except (TypeError, ValueError):                # audit 8 S: „velikost“ není číslo – dřív pád celé synchronizace
            vadne = True
        if vadne:
            hlaseni(_("{c}: poškozený záznam – přeskočeno.", c=clen))
            continue
        hlaseni(_("Stahuji databázi od: {c}", c=clen))
        with tempfile.TemporaryDirectory() as tmpd:
            zipcesta = Path(tmpd) / "db.zip"
            ok = True
            with open(zipcesta, "wb") as f:
                for c in casti:
                    nazev = Path(str(c.get("nazev", ""))).name
                    e2 = soubory.get(f"{SLOZKA}/{clen}/{nazev}")
                    if not e2 or (e2.get("size") is not None and int(e2["size"]) != int(c.get("velikost", -1) or -1)) \
                            or not isinstance(e2.get("sha"), str):
                        ok = False                     # chybí, nebo má jinou velikost, než slibuje info.json
                        break
                    data = _blob(repo, e2["sha"])
                    if hashlib.sha256(data).hexdigest() != c.get("sha256"):
                        ok = False
                        break
                    f.write(data)
            if not ok:
                hlaseni(_("{c}: neúplná data (kolega možná právě nahrává) – zkusím příště.", c=clen))
                chybne[clen] = znacka_chyby            # strom repozitáře je vždy celý commit – stejné info = stejná chyba
                continue
            # audit 2 B: stav před sloučením, sloučení i rozdíl pod jedním zámkem – fotka, kterou fotograf
            # mezitím přidal v okně, by jinak byla vedená jako převzatá od kolegy a nikdy by se neposlala
            with N.ZAMEK_DB:
                pred = _soubory_db()
                try:
                    from .opravy import filtr, filtr_stran
                    prevod, zahodit_tvar = filtr()
                    from . import sprava as _SPR
                    _SPR.AUTOR_KONTEXT.jmeno = clen        # nové kluby od kolegy = vytvořil je on
                    try:
                        r = sloucit(zipcesta, provest=True, prevod=prevod, zahodit_tvar=zahodit_tvar,
                                    strana=filtr_stran())
                    finally:
                        _SPR.AUTOR_KONTEXT.jmeno = None
                except OSError:
                    # plný disk apod. – chyba u mě, ne v datech kolegy: zkusí se příště celé znovu. Co se stihlo
                    # sloučit, je převzaté od kolegy (jinak by se to nahrálo jako moje = zdvojení v repozitáři)
                    _cizi_pridej(_soubory_db() - pred)
                    raise
                except Exception as ex:                # audit 8 S: dřív jen ChybaSdileni – jiná chyba v datech
                    # jednoho kolegy (poškozená fotka v balíčku, starší / novější formát) zastavila synchronizaci
                    # všem a natrvalo (ani vlastní data se už nenahrála)
                    _cizi_pridej(_soubory_db() - pred)
                    chybne[clen] = znacka_chyby
                    hlaseni(f"{clen}: {ex}" if isinstance(ex, ChybaSdileni)
                            else _("{c}: poškozený záznam – přeskočeno.", c=clen))
                    try:
                        from .diagnostika import zapis_vyjimku
                        zapis_vyjimku(f"sloučení dat kolegy {clen}", ex)
                    except Exception:
                        pass
                    continue
                _cizi_pridej(_soubory_db() - pred)
        chybne.pop(clen, None)
        stazeno[clen] = info.get("otisk")
        souhrn["stazeno_od"].append(clen)
        souhrn["nove_osoby"] += len(r["nove_osoby"])
        souhrn["nove_fotky"] += r["nove_fotky"]
        souhrn["rozdily"] += r["rozdily"]
        nove_kluby |= set(r.get("nove_kluby") or [])
        hlaseni(_("{c}: nových osob {o}, nových fotek {f}.", c=clen, o=len(r["nove_osoby"]), f=r["nove_fotky"]))
    if souhrn["stazeno_od"]:
        from . import opravy as O
        O.znovu_upravy()                               # data kolegů mohla přinést starou funkci / stranu
        _cizi_orez()
        _uloz_sync_cast(stav)
        O.znovu_strukturu(nove_kluby)                            # … starý / smazaný klub, skupinu, stranu, staré číslo dresu
        try:                                           # soupisky / zkratky od kolegů → soubory pro PM
            from .pm import obnov_cr_pozdeji
            obnov_cr_pozdeji(2.0)
        except Exception:
            pass
        O.konvergence()                                # … nebo osobu pod starým jménem (souběžné přejmenování)
        from . import prestupy as PR
        PR.proved_vse()                                # … i hráče ve starém klubu (kolega přestup ještě nemá)
        try:
            from .pm import obnov_cr_pozdeji
            obnov_cr_pozdeji(2.0)                      # CR až po opravách a přestupech (2.8.4)
        except Exception:
            pass
    _cizi_orez()                                        # smazané soubory už nesledovat
    _uloz_sync_cast(stav)
    # změny, které přinesli jen kolegové (soupisky, doplněné údaje), nejsou důvod znovu nahrávat –
    # ale jen když fotograf mezitím sám nic nezměnil (audit 2 B: jinak by jeho nová fotka / naučená tvář
    # platila za nahranou a kolegové by ji nedostali až do jeho další změny)
    with N.ZAMEK_DB:
        if souhrn["stazeno_od"] and stav.get("nahrany_otisk") == otisk_pred and N.ZMENY_DB["n"] == zmeny_pred:
            stav["nahrany_otisk"] = _otisk_zdroju(_cizi())
            _uloz_sync_cast(stav)

    # osoba smazaná správcem, kterou tu někdo založil znovu: zrušit smazání (jinak by ji kolegové nedostali)
    from . import opravy as O2
    if O2.znovu_zalozene():
        _sprava_faze(repo, vetev, nas, hlaseni)             # rovnou odeslat zrušení / návrh

    # ---------- 2) nahrát svoje
    cizi = _cizi()
    otisk = _otisk_zdroju(cizi)
    moje = f"{SLOZKA}/{nas['jmeno']}/"
    moje_v_repu = {k: v for k, v in soubory.items() if k.startswith(moje)}
    moje_info = moje_v_repu.get(f"{moje}info.json")
    prepsano = bool(moje_info and stav.get("moje_info_sha") and moje_info.get("sha") != stav.get("moje_info_sha"))
    if prepsano:
        hlaseni(_("Moje data ve sdílené databázi chybí nebo jsou starší – nahraji je znovu."))
    if not vynutit and not prepsano and stav.get("nahrany_otisk") == otisk and moje_info \
            and stav.get("info_format") == INFO_FORMAT:
        hlaseni(_("Moje databáze se od posledního nahrání nezměnila."))
    else:
        with tempfile.TemporaryDirectory() as tmpd:
            zipcesta, pocty = export_databaze(cil_slozka=tmpd, nazev="db.zip",
                                              vynechat={N.DATABAZE / c for c in cizi}, bez_osob=nesdilet())
            data = Path(zipcesta).read_bytes()
        # (jen zrušené omyly: moje dřívější „Není to on“ ve sdílené databázi se musí přepsat, jinak by platilo dál)
        if not (pocty["fotek"] or pocty.get("vyrezu") or pocty.get("hracu") or pocty.get("zruseno")):
            hlaseni(_("Nemám zatím žádné vlastní tváře k nahrání."))
        else:
            souhrn["velikost"] = len(data)
            casti = [data[i:i + CAST] for i in range(0, len(data), CAST)]
            if len(casti) > MAX_CASTI:
                raise ChybaSynchronizace(_("Databáze je na sdílení příliš velká."))
            hlaseni(_("Nahrávám svou databázi ({m} MB)…", m=round(len(data) / 1e6, 1)))
            stav["moje_info_sha"] = _nahraj(repo, vetev, nas["jmeno"], casti, otisk, pocty)
            stav["posledni_nahrani"] = time.time()
            stav["nahrany_otisk"] = otisk
            stav["info_format"] = INFO_FORMAT
            souhrn["nahrano"] = True
            hlaseni(_("Nahráno: osob {o}, fotek {f}.", o=pocty["osob"], f=pocty["fotek"]))
    stav["posledni"] = time.time()
    stav["chyba"] = ""
    _uloz_sync_cast(stav)
    try:                                               # stav pro správce (verze, přijaté/odmítnuté opravy…)
        from . import doktor as DK
        DK.zapis_stav(repo, vetev, nas["jmeno"], souhrn)
    except ChybaSynchronizace:
        pass
    except Exception:
        pass
    try:                                               # 2.9.2: hotové nálezy pro propojený mobil správce
        from . import nalezy_mobil as NM
        NM.zapis(repo, vetev, nas["jmeno"], soubory)
    except ChybaSynchronizace:
        pass                                           # zkusí se při další synchronizaci
    except Exception as ex:
        from .diagnostika import zapis_vyjimku
        zapis_vyjimku("nálezy pro mobil", ex)
    try:                                               # 2.9.3: malé náhledy tváří do seznamu osob v mobilu
        from . import tvare_mobil as TM
        TM.zapis(repo, vetev, nas["jmeno"], soubory)
    except ChybaSynchronizace:
        pass
    except Exception as ex:
        from .diagnostika import zapis_vyjimku
        zapis_vyjimku("náhledy pro mobil", ex)
    # ---------- 3) statistiky využití (jen počty) – nejvýš jednou za pár hodin
    from . import statistiky as ST
    ST.pricti(synchronizaci=1)
    if ST.je_cas_nahrat(vynutit):
        try:
            data = json.dumps(ST.souhrn_pro_sdileni(nas["jmeno"]), ensure_ascii=False).encode("utf-8")
            zapis_do_repa(repo, vetev, {f"statistiky/{nas['jmeno']}.json": data}, f"Popisky: statistiky – {nas['jmeno']}")
            ST.nahrano()
        except ChybaSynchronizace:
            pass
    return souhrn


_PREHLED_CACHE = {"t": 0.0, "d": None}
PREHLED_SOUBOR = N.KOREN / ".aktualizace" / "prehled_repa.json"


def prehled_repa(obnovit=False, jen_mezipamet=False):
    """Souhrn sdíleného repozitáře: velikosti souborů, info.json všech kolegů a jejich statistiky.
    Stahuje se paralelně a drží 5 minut (a na disku, aby se po spuštění hned něco ukázalo)."""
    if not obnovit and _PREHLED_CACHE["d"] is not None and time.time() - _PREHLED_CACHE["t"] < 300:
        return _PREHLED_CACHE["d"]
    if jen_mezipamet:
        if _PREHLED_CACHE["d"] is not None:
            return _PREHLED_CACHE["d"]
        try:
            d = json.loads(PREHLED_SOUBOR.read_text(encoding="utf-8"))
            if isinstance(d, dict) and isinstance(d.get("soubory"), dict):
                return d
        except (OSError, ValueError):
            pass
        return None
    nas = nastaveni()
    if not nas["repo"] or not ma_klic():
        raise ChybaSynchronizace(_("Sdílení není nastavené – otevři Databáze → Sdílení."))
    p = over_pristup(nas["repo"])
    _c, strom_sha = _hlava(p["repo"], p["vetev"])
    soubory = _strom(p["repo"], strom_sha)
    potreba = {c: e for c, e in soubory.items()
               if (c.startswith("statistiky/") and c.endswith(".json") and c.count("/") == 1)
               or (c.startswith(SLOZKA + "/") and c.endswith("/info.json") and c.count("/") == 2)}

    def nacti(polozka):
        cesta, e = polozka
        try:
            raw = _maly_blob(p["repo"], e["sha"])
            if len(raw) > MAX_INFO:
                return cesta, None
            d = json.loads(raw)
            return cesta, d if isinstance(d, dict) else None
        except Exception:
            return cesta, None
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=6) as ex:
        obsah = dict(ex.map(nacti, list(potreba.items())))
    d = {"soubory": {c: {"size": e.get("size", 0)} for c, e in soubory.items()},
         "obsah": {c: v for c, v in obsah.items() if v is not None}, "cas": time.time()}
    _PREHLED_CACHE.update(t=time.time(), d=d)
    try:
        PREHLED_SOUBOR.parent.mkdir(parents=True, exist_ok=True)
        tmp = PREHLED_SOUBOR.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        tmp.replace(PREHLED_SOUBOR)
    except OSError:
        pass
    return d


def _z_prehledu(d):
    from . import statistiky as ST

    def nacti_json(e):
        v = d["obsah"].get(e["_cesta"])
        if v is None:
            raise ValueError
        return v
    soubory = {c: {**e, "_cesta": c} for c, e in d["soubory"].items()}
    out = ST.prehled_z_repa(soubory, nacti_json)
    out["cas"] = d.get("cas", 0)
    return out


def statistiky_tymu(obnovit=False, jen_mezipamet=False):
    """Přehled využití za celý tým (pro správce)."""
    d = prehled_repa(obnovit, jen_mezipamet)
    return _z_prehledu(d) if d else None


def sdilene_osoby(obnovit=False, jen_mezipamet=False):
    """Všechny osoby ve sdílené databázi: kdo je sdílí a kolik fotek přidal (z info.json kolegů)."""
    d = prehled_repa(obnovit, jen_mezipamet)
    if not d:
        return None
    osoby, bez_seznamu = {}, []
    for c, v in d["obsah"].items():
        cc = c.split("/")
        if len(cc) != 3 or cc[0] != SLOZKA:
            continue
        clen = cisty_clen(cc[1])
        seznam = v.get("osoby")
        if not isinstance(seznam, list):
            bez_seznamu.append(clen)
            continue
        for x in seznam[:5000]:
            if not isinstance(x, dict):
                continue
            jm = " ".join(str(x.get("j", "")).split())[:80]
            if not jm:
                continue
            k = "".join(c for c in unicodedata.normalize("NFD", N.normalizuj(jm)) if not unicodedata.combining(c))
            o = osoby.setdefault(k, {"jmeno": jm, "skupina": " ".join(str(x.get("s", "")).split())[:60], "kdo": [], "fotek": 0})
            try:
                f = max(0, int(x.get("f", 0)))
            except (TypeError, ValueError):
                f = 0
            u = next((x for x in o["kdo"] if x["clen"] == clen), None)
            if u:                                          # kolega má „Novak“ i „Novák“ – v seznamu jednou
                u["fotek"] += f
            else:
                o["kdo"].append({"clen": clen, "fotek": f})
            o["fotek"] += f
    seznam = sorted(osoby.values(), key=lambda o: o["jmeno"].casefold())
    skupiny = {}
    for o in seznam:
        skupiny[o["skupina"] or "—"] = skupiny.get(o["skupina"] or "—", 0) + 1
    return {"osoby": seznam, "celkem": len(seznam), "skupiny": skupiny, "bez_seznamu": sorted(bez_seznamu),
            "cas": d.get("cas", 0)}


def zapis_do_repa(repo, vetev, soubory, zprava, smazat_s_predponou=None):
    """Zapíše do repozitáře několik souborů najednou (bytes = obsah, None = smazat).
    smazat_s_predponou: smaže i ostatní soubory s touto předponou (např. staré části mé databáze).
    Historie se nehromadí (commit bez předka); souběžný zápis jiného kolegy se pozná a zopakuje."""
    rp = _repo_cesta(repo)
    bloby = {}
    for cesta, obsah in soubory.items():
        if obsah is None:
            continue
        b = _pozadavek("POST", f"{rp}/git/blobs", {"content": base64.b64encode(obsah).decode(), "encoding": "base64"})
        bloby[cesta] = b["sha"]
    for pokus in range(4):
        hlava, strom_sha = _hlava(repo, vetev)
        stavajici = _strom(repo, strom_sha)
        smazat = {k for k, v in soubory.items() if v is None and k in stavajici}
        if smazat_s_predponou:
            smazat |= {k for k in stavajici if k.startswith(smazat_s_predponou) and k not in bloby}
        if not bloby and not smazat:
            return
        polozky = [{"path": k, "mode": "100644", "type": "blob", "sha": None} for k in sorted(smazat)]
        polozky += [{"path": k, "mode": "100644", "type": "blob", "sha": s_} for k, s_ in bloby.items()]
        strom = _pozadavek("POST", f"{rp}/git/trees", {"base_tree": strom_sha, "tree": polozky})
        commit = _pozadavek("POST", f"{rp}/git/commits", {"message": zprava, "tree": strom["sha"], "parents": []})
        if _hlava(repo, vetev)[0] != hlava:            # mezitím zapisoval někdo jiný → znovu
            time.sleep(2 + pokus * 3)
            continue
        _pozadavek("PATCH", f"{rp}/git/refs/heads/{vetev}", {"sha": commit["sha"], "force": True})
        # Kontrola po zápisu: když ve stejné chvíli zapsal i kolega, jeden zápis mohl přepsat druhý.
        # Ověří se, že moje soubory v repozitáři opravdu jsou (a smazané nejsou) – jinak se zapíše znovu.
        _h, novy_strom = _hlava(repo, vetev)
        ted = _strom(repo, novy_strom)
        if all(k in ted and ted[k].get("sha") == v for k, v in bloby.items()) and not any(k in ted for k in smazat):
            return bloby
        time.sleep(1 + pokus * 2 + random.random() * 2)
    raise ChybaSynchronizace(_("Do repozitáře zrovna nahrává někdo jiný. Zkusím to později."))


def _nahraj(repo, vetev, jmeno, casti, otisk, pocty):
    pocty = dict(pocty)
    seznam = pocty.pop("seznam", [])
    info = {"casti": [], "otisk": hashlib.sha256(b"".join(casti)).hexdigest(), "zdroj": otisk,
            "datum": time.strftime("%Y-%m-%d %H:%M"), "verze_programu": _verze(), "pocty": pocty, "osoby": seznam}
    moje = f"{SLOZKA}/{jmeno}/"
    soubory = {}
    for i, kus in enumerate(casti, 1):
        nazev = f"cast-{i:03d}.bin"
        soubory[moje + nazev] = kus
        info["casti"].append({"nazev": nazev, "sha256": hashlib.sha256(kus).hexdigest(), "velikost": len(kus)})
    soubory[moje + "info.json"] = json.dumps(info, ensure_ascii=False, indent=1).encode("utf-8")
    bloby = zapis_do_repa(repo, vetev, soubory, f"Popisky: databáze – {jmeno}", smazat_s_predponou=moje) or {}
    return bloby.get(moje + "info.json", "")


def _verze():
    try:
        return (N.KOREN / "program" / "verze.txt").read_text().strip()
    except OSError:
        return ""


# ------------------------------------------------------------------ automatika
def nastaveno():
    nas = nastaveni()
    return bool(nas["auto"] and nas["repo"] and nas["jmeno"] and ma_klic())


def je_cas():
    """Stáhnout změny kolegů: každých SDILENI_MINUT minut (výchozí 15)."""
    if not nastaveno() or v_pauze():
        return False
    try:
        minut = max(5.0, float(N.nacti_nastaveni().get("SDILENI_MINUT", 15) or 15))
    except (TypeError, ValueError):
        minut = 15.0
    # malý náhodný posun, aby se 10–20 kolegů, kteří zapnuli aplikaci ve stejnou chvíli, nesynchronizovalo naráz
    return N.uplynulo(nacti_stav().get("posledni_pokus", 0)) >= minut * 60 + _POSUN


_POSUN = random.uniform(0, 90)


def lze_nahrat_zmenu():
    """Změny z práce v Kontrole se nahrávají nejvýš jednou za SDILENI_NAHRAT_MINUT (výchozí 5) –
    při 10–20 kolezích by nahrávání po každé minutě zbytečně zatěžovalo GitHub i ostatní."""
    if v_pauze():
        return False
    try:
        minut = max(1.0, float(N.nacti_nastaveni().get("SDILENI_NAHRAT_MINUT", 5) or 5))
    except (TypeError, ValueError):
        minut = 5.0
    return N.uplynulo(nacti_stav().get("posledni_nahrani", 0)) >= minut * 60


def mam_zmeny():
    """Změnilo se u mě od posledního nahrání něco, co patří kolegům (nové tváře, soupisky, naučené)?"""
    if not nastaveno():
        return False
    st = nacti_stav()
    if not st.get("nahrany_otisk"):
        return any(N.TVARE.rglob("*.jpg")) if N.TVARE.exists() else False
    return _otisk_zdroju(set(st.get("cizi", []))) != st.get("nahrany_otisk")


def automaticky(hlaseni=lambda *_a: None, vynutit=False, jen_nahrat=False):
    """Volá se na pozadí; chyby jen zapíše do stavu."""
    if not vynutit and not je_cas():
        return None
    if not nastaveno():
        return None
    # jen nahrání neodkládá plánované stažení od kolegů; další pokus o nahrání nejdřív za pár minut (i po chybě)
    with STAV_ZAMEK:                                   # audit 8 S: pod zámkem – jinak by přepsal opravu zařazenou z okna
        s = nacti_stav()
        s["posledni_nahrani" if jen_nahrat else "posledni_pokus"] = time.time()
        _uloz_stav(s)
    try:
        return synchronizovat(hlaseni, jen_nahrat=jen_nahrat)
    except ChybaSynchronizace as e:
        with STAV_ZAMEK:
            s = nacti_stav()
            s["chyba"] = str(e)
            s["posledni_chyba"] = {"text": str(e)[:300], "kdy": time.strftime("%Y-%m-%dT%H:%M:%S")}
            _uloz_stav(s)
        return None
