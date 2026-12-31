"""Zápis o utkání z mobilu: fotograf ho vyfotí na stadionu a na jeho Macu čeká přečtená soupiska ke kontrole.

Cesta fotky: mobil (docs/sprava/zapis.html) → soukromý repozitář → Mac téhož člověka.
  * Zásilka je zašifrovaná v mobilu (AES-256-GCM) klíčem, který zná jen tento Mac a jeho mobil. V repozitáři
    z ní nejde přečíst nic, ani kolegové s přístupem do stejného repozitáře ji neotevřou.
  * Každá zásilka je samostatná větev  zapis/<schránka>/<id>  s jediným souborem. Mobil tak nikdy nezapisuje do
    hlavní větve (nemůže se potkat se synchronizací) a Mac větev po převzetí smaže.

Kudy zásilky chodí:
  * správce s propojenou Správou z mobilu: přes sdílenou databázi, párovacím klíčem správy (mobil.py),
  * kolegové: přes SAMOSTATNÝ repozitář („schránku“) s vlastním přístupovým klíčem. GitHub neumí omezit klíč jen
    na část repozitáře, proto klíč ke sdílené databázi do mobilu kolegy nikdy nejde. Že klíč schránky databázi
    neotevře, ověří nastav_schranku(). Schránku nastaví správce, ke kolegům se dostane podepsaná synchronizací.

Zpátky do mobilu jde jediná větev  zapis-mac/<schránka>  (stejná šifra): přečtené zápisy ke kontrole, historie
soupisek tohoto Macu a výsledky schválení. Schválení z mobilu je zásilka druhu „schvaleni“; Mac provede totéž co
tlačítko Uložit a nahrát do databáze. Kolega tak z mobilu zmůže jen to, co na svém Macu, a vidí jen své soupisky.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import threading
import time

from . import mobil as M
from . import nastaveni as N
from .i18n import _

SOUBOR_REPO = "zapisy/schranka.json"
SCHRANKA = N.KOREN / ".aktualizace" / "zapis_schranka.json"
SLOZKA = N.KOREN / ".aktualizace" / "zapisy_mobil"
UCET = "mobil-zapis"
SOUBOR_KLICE = N.KOREN / ".aktualizace" / "mobil_zapis_klic"
VETVE = "zapis"
VETVE_MAC = "zapis-mac"
MAX_HISTORIE = 30
MAX_STARI = 30                         # dní; starší schválení (zkopírované z repozitáře) se neprovede
MAX_ZASILKA = 40 * 1024 * 1024
MAX_SOUBORU = 6
MAX_NARAZ = 10
STAV = {"kdy": None, "chyba": "", "aktivni": 0.0, "zverejneno": {}}
_ZAMEK = threading.Lock()
_ID = re.compile(r"^[0-9a-f]{16}$")


def _Y():
    from . import synchronizace as Y
    return Y


# ------------------------------------------------------------------ schránka kolegů (samostatný repozitář)
def schranka():
    """{repo, token} schránky pro zápisy kolegů, nebo None. Platí jen pro sdílenou databázi, ze které přišla."""
    d = N.cti_json(SCHRANKA)
    if not d.get("repo") or not d.get("token") or d.get("databaze") != _Y().nastaveni()["repo"]:
        return None
    return {"repo": d["repo"], "token": d["token"]}


def _uloz_schranku(d):
    SCHRANKA.parent.mkdir(parents=True, exist_ok=True)
    tmp = SCHRANKA.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, SCHRANKA)


def _platna_schranka(d):
    from . import spravci as SP
    if not (isinstance(d, dict) and d.get("typ") == "schranka" and isinstance(d.get("kdy"), str)
            and isinstance(d.get("repo"), str) and isinstance(d.get("token"), str)):
        return False
    if d["repo"] and not (_Y().platny_repo(d["repo"]) and re.fullmatch(r"[A-Za-z0-9_]{20,255}", d["token"])):
        return False
    return SP.podpis_plati(d) and SP.klic_plati(d.get("klic"), d["kdy"])


def prijmi_schranku(soubory, maly_json):
    """Při synchronizaci: schránka podepsaná správcem a novější než moje."""
    if SOUBOR_REPO not in soubory:
        return
    try:
        d = maly_json(soubory[SOUBOR_REPO])
    except Exception:
        return
    databaze = _Y().nastaveni()["repo"]
    moje = N.cti_json(SCHRANKA)
    if moje.get("databaze") == databaze and str(moje.get("kdy", "")) >= str(d.get("kdy", "")):
        return
    if _platna_schranka(d):
        _uloz_schranku({"repo": d["repo"], "token": d["token"], "kdy": d["kdy"], "databaze": databaze})


def _rozesli_schranku(repo, token):
    from . import opravy as O
    from . import spravci as SP
    kdy = time.strftime("%Y-%m-%dT%H:%M:%S")
    O.do_fronty(SOUBOR_REPO, SP.podepis({"typ": "schranka", "repo": repo, "token": token, "kdy": kdy}))
    _uloz_schranku({"repo": repo, "token": token, "kdy": kdy, "databaze": _Y().nastaveni()["repo"]})


def nastav_schranku(repo, token):
    """Správce zapne posílání zápisů pro kolegy. Ověří, že repozitář je soukromý, že do něj klíč smí zapisovat
    a hlavně že se tím klíčem NEDÁ dostat do sdílené databáze."""
    from . import spravci as SP
    Y = _Y()
    if not SP.jsem_spravce():
        raise M.ChybaMobilu(_("Tohle smí jen správce."))
    repo, token = str(repo or "").strip().strip("/"), str(token or "").strip()
    databaze = Y.nastaveni()["repo"]
    if not databaze or not Y.ma_klic():
        raise M.ChybaMobilu(_("Nejdřív nastav sdílení databáze."))
    if not Y.platny_repo(repo):
        raise M.ChybaMobilu(_("Zadej repozitář ve tvaru uživatel/název."))
    if not re.fullmatch(r"[A-Za-z0-9_]{20,255}", token):
        raise M.ChybaMobilu(_("Přístupový klíč nevypadá správně – zkopíruj ho celý (začíná github_pat_…)."))
    if repo.casefold() == databaze.casefold():
        raise M.ChybaMobilu(_("Zápisy potřebují vlastní repozitář, ne ten se sdílenou databází."))
    try:
        info = Y._pozadavek("GET", f"/repos/{repo}", klic=token)
        if not info.get("private"):
            raise M.ChybaMobilu(_("Repozitář je VEŘEJNÝ. V zápisech jsou jména lidí, nastav ho na GitHubu jako soukromý (Private)."))
        try:
            Y._pozadavek("GET", f"/repos/{databaze}", klic=token)
        except Y.ChybaSynchronizace as e:
            if getattr(e, "kod", None) not in (403, 404) or getattr(e, "omezeni", False):
                raise                                  # výpadek sítě není důkaz, že klíč databázi neotevře
        else:
            raise M.ChybaMobilu(_("Tenhle klíč otevře i sdílenou databázi. Vytvoř nový, který má přístup jen k repozitáři pro zápisy."))
        try:
            Y._pozadavek("GET", f"/repos/{repo}/git/matching-refs/heads/{VETVE}/", klic=token)
        except Y.ChybaSynchronizace as e:
            if getattr(e, "kod", None) != 409:
                raise
            # úplně prázdný repozitář: GitHub v něm nedovolí vytvořit větev, dokud nemá první soubor
            Y._pozadavek("PUT", f"/repos/{repo}/contents/README.md", klic=token,
                         data={"message": "Popisky", "content": base64.b64encode(b"# Popisky\n").decode()})
        Y._pozadavek("POST", f"/repos/{repo}/git/blobs", {"content": "", "encoding": "utf-8"}, klic=token)   # smí zapisovat?
    except Y.ChybaSynchronizace as e:
        raise M.ChybaMobilu(str(e)) from e
    _rozesli_schranku(repo, token)


def vypni_schranku():
    from . import spravci as SP
    if not SP.jsem_spravce():
        raise M.ChybaMobilu(_("Tohle smí jen správce."))
    _rozesli_schranku("", "")


# ------------------------------------------------------------------ propojení mobilu
def _tajemstvi():
    return M._cti(UCET, SOUBOR_KLICE)


def _odkaz(tajemstvi):
    from . import i18n
    s = schranka()
    if not s:
        raise M.ChybaMobilu(_("Posílání zápisů z mobilu zatím správce nezapnul."))
    data = {"r": s["repo"], "t": s["token"], "k": M._b64u(tajemstvi), "l": i18n.jazyk()}
    return M.ADRESA + "zapis.html#z=" + M._b64u(json.dumps(data, ensure_ascii=False).encode("utf-8"))


def propojit():
    """Nový klíč zásilek (dřív propojený mobil tím přestane platit) → odkaz a QR kód."""
    tajemstvi = secrets.token_bytes(32)
    odkaz = _odkaz(tajemstvi)
    M._zapis(tajemstvi, UCET, SOUBOR_KLICE)
    return {"odkaz": odkaz, "qr": M.qr_svg(odkaz)}


def odpojit():
    M._zapis(None, UCET, SOUBOR_KLICE)


def ukaz_odkaz():
    t = _tajemstvi()
    if not t:
        return {}
    odkaz = _odkaz(t)
    return {"odkaz": odkaz, "qr": M.qr_svg(odkaz)}


def _odvozeny(tajemstvi, ucel):
    return hmac.new(tajemstvi, ucel.encode(), hashlib.sha256).digest()


def id_schranky(tajemstvi):
    """Veřejné označení zásilek jednoho mobilu (z klíče se odvodí, klíč z něj ne)."""
    return _odvozeny(tajemstvi, "popisky-zapis-schranka-1").hex()[:24]


def _sifra(tajemstvi):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    return AESGCM(_odvozeny(tajemstvi, "popisky-zapis-sifra-1"))


def desifruj(tajemstvi, zid, data):
    """Zásilka → (hlavička, [obsah souborů]). Poškozená nebo podvržená vyvolá výjimku."""
    b = _sifra(tajemstvi).decrypt(data[:12], data[12:], f"popisky-zapis|{zid}".encode())
    n = int.from_bytes(b[:4], "big")
    h = json.loads(b[4:4 + n])
    od, soubory = 4 + n, []
    for v in h["soubory"][:MAX_SOUBORU]:
        soubory.append(b[od:od + int(v)])
        od += int(v)
    if not soubory and h.get("druh") != "schvaleni":
        raise ValueError("prázdná zásilka")
    return h, soubory


# ------------------------------------------------------------------ převzetí
def _zdroje():
    """[(repo, klíč k repozitáři nebo None = klíč databáze, tajemství)] – odkud si tento Mac bere zásilky."""
    from . import spravci as SP
    Y, out = _Y(), []
    t = M._cti()
    if t and Y.nastaveni()["repo"] and Y.ma_klic() and SP.jsem_spravce():
        out.append((Y.nastaveni()["repo"], None, t))
    s, t = schranka(), _tajemstvi()
    if s and t:
        out.append((s["repo"], s["token"], t))
    return out


def ceka_na_mobil():
    return bool(_zdroje())


def _pripona(b):
    return ".jpg" if b[:3] == b"\xff\xd8\xff" else ".png" if b[:4] == b"\x89PNG" else ".pdf" if b[:4] == b"%PDF" else None


def _hotove():
    return N.cti_json(SLOZKA / "prevzate.json").get("id", [])


def _uloz_zasilku(zid, soubory, chyba=""):
    d = SLOZKA / zid
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    nazvy = []
    for i, b in enumerate(soubory):
        nazvy.append(f"{i}{_pripona(b)}")
        (d / nazvy[-1]).write_bytes(b)
    _uloz_meta(zid, {"id": zid, "prijato": time.strftime("%Y-%m-%dT%H:%M:%S"), "soubory": nazvy, "chyba": chyba, "cte": not chyba})
    _zapamatuj(zid)


def _zapamatuj(zid):
    N.zapis_atomicky(SLOZKA / "prevzate.json", json.dumps({"id": (_hotove() + [zid])[-300:]}))


def _uloz_meta(zid, m):
    N.zapis_atomicky(SLOZKA / zid / "zasilka.json", json.dumps(m, ensure_ascii=False))


def _prevezmi(repo, klic, tajemstvi, ref):
    """Jedna zásilka: stáhnout, uložit na Mac (schválení provést) a teprve potom smazat z repozitáře.
    Vrací id nového zápisu, nebo None."""
    Y, r = _Y(), f"/repos/{repo}"
    vetev = ref["ref"].removeprefix("refs/")
    zid, nova = vetev.rsplit("/", 1)[-1], None
    if _ID.match(zid) and zid not in _hotove():
        commit = Y._pozadavek("GET", f"{r}/git/commits/{ref['object']['sha']}", klic=klic)
        strom = Y._pozadavek("GET", f"{r}/git/trees/{commit['tree']['sha']}", klic=klic)
        blob = next((e for e in strom.get("tree", []) if e.get("path") == "zapis.bin"), None)
        h, soubory, chyba = {}, [], ""
        try:
            if not blob or int(blob.get("size") or 0) > MAX_ZASILKA:
                raise ValueError("velikost")
            data = Y._pozadavek("GET", f"{r}/git/blobs/{blob['sha']}", raw=True, klic=klic)
            h, soubory = desifruj(tajemstvi, zid, data)
            if not all(_pripona(b) for b in soubory):
                raise ValueError("druh souboru")
        except Y.ChybaSynchronizace:
            raise                                      # výpadek sítě: zásilka zůstane, zkusí se příště
        except Exception:
            soubory, chyba = [], "poskozeny"
        STAV["aktivni"] = time.time()
        if h.get("druh") == "schvaleni":
            _zapamatuj(zid)                            # dřív než provedení: po pádu se nesmí nahrát dvakrát
            _schval(h)
        else:
            _uloz_zasilku(zid, soubory, chyba)
            nova = zid
    Y._pozadavek("DELETE", f"{r}/git/refs/{vetev}", klic=klic)
    return nova


def stahni():
    """Převezme čekající zásilky a rovnou je přečte. Vrací počet nových."""
    if not _ZAMEK.acquire(blocking=False):
        return 0
    try:
        Y, nove = _Y(), []
        if Y.v_pauze():
            return 0
        chyba, zdroje = "", _zdroje()
        for repo, klic, tajemstvi in zdroje:
            try:
                predpona = f"{VETVE}/{id_schranky(tajemstvi)}/"
                refy = Y._pozadavek("GET", f"/repos/{repo}/git/matching-refs/heads/{predpona}", klic=klic)
                for ref in [x for x in refy if str(x.get("ref", "")).startswith(f"refs/heads/{predpona}")][:MAX_NARAZ]:
                    zid = _prevezmi(repo, klic, tajemstvi, ref)
                    if zid:
                        nove.append(zid)
            except Y.ChybaSynchronizace as e:
                chyba = str(e)
        for z in seznam():                             # i to, co se kvůli zavření aplikace nestihlo přečíst minule
            if z["cte"]:
                precti(z["id"])
        for repo, klic, tajemstvi in zdroje:
            try:
                _zverejni(repo, klic, tajemstvi)
            except Y.ChybaSynchronizace as e:
                chyba = str(e)
        STAV.update(kdy=time.strftime("%Y-%m-%dT%H:%M:%S"), chyba=chyba)
        return len(nove)
    finally:
        _ZAMEK.release()


def interval():
    """Sekundy do další kontroly: když fotograf právě posílá nebo schvaluje z mobilu, po chvilkách."""
    return 15 if time.time() - STAV["aktivni"] < 15 * 60 else 120


# ------------------------------------------------------------------ zpátky do mobilu a schválení
def _vysledky():
    return N.cti_json(SLOZKA / "vysledky.json")


def _zapis_vysledek(zid, ok, text="", **navic):
    v = _vysledky()
    v.pop(zid, None)
    v[zid] = {"ok": ok, "text": str(text)[:300], "kdy": time.strftime("%Y-%m-%dT%H:%M:%S")} | navic
    N.zapis_atomicky(SLOZKA / "vysledky.json", json.dumps(dict(list(v.items())[-50:]), ensure_ascii=False))


def _schval(h):
    """Soupiska zkontrolovaná a schválená v mobilu → totéž, co na Macu udělá Uložit a nahrát do databáze."""
    from . import zapis as ZA
    zid = str(h.get("zid") or "")
    if not _ID.match(zid) or (_vysledky().get(zid) or {}).get("ok"):
        return                                         # schváleno podruhé (dva telefony, dvojí klepnutí): už je uloženo
    try:
        if not abs(time.time() - float(h.get("kdy") or 0) / 1000) < MAX_STARI * 86400:
            raise ValueError("Schválení je moc staré. Otevři zápis v mobilu a schval ho znovu.")
        m, d = _meta(zid), h.get("data") if isinstance(h.get("data"), dict) else {}
        navrh = _navrh(zid)
        from . import historie_soupisek as HS
        hid = HS.nove_id()
        HS.uloz_nahled(hid, nahled(zid))
        N.zaznamenej_zmenu()                           # kolegům se nahraje hned jako změna z okna
        with N.ZAMEK_DB:                               # stejně jako /api/zapis/uloz na serveru
            r = ZA.uloz_soupisku({"tymy": d.get("tymy"), "prestupy": _vybrane(d, navrh["info"]), "sport": d.get("sport"),
                                  "nahrat": True, "s_funkci": True, "hid": hid, "info": navrh["info"], "zpusob": slova(zid)[1],
                                  "puvodni_soubor": _("zápis z mobilu"), "z_mobilu": m["id"]})
        pr = r.get("prestupy") or {}
        if pr.get("vratit"):
            STAV["prestupy"] = pr                      # na Macu půjdou vrátit ze stránky Soupiska ze zápisu
        _zapis_vysledek(zid, True, **{k: v for k, v in (*pr.items(), ("jmenovci", r.get("jmenovci"))) if v and k != "vratit"})
        from .pm import obnov_cr_pozdeji
        obnov_cr_pozdeji(3.0)
    except ValueError as e:
        _zapis_vysledek(zid, False, _(str(e)))
    except Exception as e:  # noqa: BLE001 – vadné schválení nesmí zastavit příjem dalších
        from . import diagnostika as DG
        DG.zapis_vyjimku("schválení z mobilu", e)
        _zapis_vysledek(zid, False, _("Soupisku se nepodařilo uložit. Otevři ji na Macu."))


def _navrh(zid):
    """Přečtený zápis tak, jak ho nabídne i okno: klub a jeho zkratka podle databáze, kódy z písmene klubu."""
    from . import zapis as ZA
    from .databaze import Databaze
    from .pm import nacti_zkratky
    r = ZA.navrh(slova(zid)[0])
    db, zkratky = Databaze(), nacti_zkratky()
    for t in r["tymy"]:
        t["klub"] = db.najdi_klub(t["nazev"]) or t["nazev"] if t.get("nazev") else ""
        zk, puvodni = zkratky.get(t["klub"]), t["predpona"]
        if zk:
            for o in t["lide"]:
                if o["kod"].startswith(puvodni):
                    o["kod"] = zk + o["kod"][len(puvodni):]
            t["predpona"] = zk
    r["sport"] = _sport([t["klub"] for t in r["tymy"]])
    return r


def pro_mobil():
    """Co mobil ukazuje: zápisy ke kontrole, historie soupisek z tohoto Macu a výsledky schválení."""
    from . import historie_soupisek as HS
    from . import prestupy_zapis as PZ
    from . import sporty as SP
    from .databaze import Databaze
    clovek = lambda o: {k: o.get(k) or "" for k in ("kod", "cislo", "jmeno", "post")} | {"zahrnout": bool(o.get("zahrnout", True))} \
        | {k: o[k] for k in ("pozor", "por", "brankar") if o.get(k) is not None}
    tym = lambda t: {k: t.get(k) or "" for k in ("tym", "nazev", "klub", "predpona", "pripona", "razeni")} | {"lide": [clovek(o) for o in t["lide"]], "pozor": t.get("pozor") or [], "radku": t.get("radku") or 0}
    cekaji, historie = [], []
    for z in seznam():
        if z["cte"]:
            continue
        x = {k: z[k] or "" for k in ("id", "prijato", "nazev", "chyba")}
        if not z["chyba"]:
            try:
                r = _navrh(z["id"])
                x |= {"tymy": [tym(t) for t in r["tymy"]], "info": r["info"], "sport": r["sport"], "prestupy": PZ.navrh(r["tymy"], r["info"].get("datum"), r["sport"])}
            except Exception:  # noqa: BLE001 – nečitelný zápis se v mobilu ukáže bez tabulky
                x["chyba"] = "necitelny"
        cekaji.append(x)
    for h in HS.seznam()[:MAX_HISTORIE]:
        try:
            z = HS.nacti(h["id"])
        except ValueError:
            continue
        historie.append({k: h[k] or "" for k in ("id", "nazev", "info", "sport", "upraveno", "nahrano")}
                        | {"tymy": [tym(t) for t in z["tymy"]]})
    return {"format": 1, "cekaji": cekaji, "historie": historie, "vysledky": _vysledky(),
            "sporty": [s for s in Databaze().skupiny() if SP.typ_skupiny(s) == "tym"]}


def _vybrane(d, info):
    """Přestupy zaškrtnuté v mobilu. Když tam fotograf přepsal název klubu, má přestup jiné id – platí pro téhož člověka
    dál, pokud u nového klubu nevyšla pochybnost. Co v mobilu vidět nemohl, zůstane nezaškrtnuté (vrátí se v „nechano“)."""
    from . import prestupy_zapis as PZ
    vybrane = {str(x) for x in d.get("prestupy")} if isinstance(d.get("prestupy"), list) else set()
    lide = {x.partition("|")[0] for x in vybrane}
    navrhy = PZ.navrh(d.get("tymy"), info.get("datum"), d.get("sport")) if lide else []
    return [x["id"] for x in navrhy if x["id"] in vybrane or (not x["duvod"] and x["id"].partition("|")[0] in lide)]


def _zverejni(repo, klic, tajemstvi):
    """Zašifrovaný přehled pro mobil; zapisuje se, jen když se změnil."""
    Y, r, box = _Y(), f"/repos/{repo}", id_schranky(tajemstvi)
    text = json.dumps(pro_mobil(), ensure_ascii=False, sort_keys=True).encode()
    otisk = hashlib.sha256(text).hexdigest()
    if STAV["zverejneno"].get(box) == otisk:
        return
    iv, vetev = secrets.token_bytes(12), f"{VETVE_MAC}/{box}"
    data = iv + _sifra(tajemstvi).encrypt(iv, text, f"popisky-zapis-mac|{box}".encode())
    blob = Y._pozadavek("POST", f"{r}/git/blobs", {"content": base64.b64encode(data).decode(), "encoding": "base64"}, klic=klic)
    strom = Y._pozadavek("POST", f"{r}/git/trees", {"tree": [{"path": "zapis.bin", "mode": "100644", "type": "blob", "sha": blob["sha"]}]}, klic=klic)
    commit = Y._pozadavek("POST", f"{r}/git/commits", {"message": "Popisky", "tree": strom["sha"], "parents": []}, klic=klic)
    refy = Y._pozadavek("GET", f"{r}/git/matching-refs/heads/{vetev}", klic=klic)
    if any(x.get("ref") == f"refs/heads/{vetev}" for x in refy):
        Y._pozadavek("PATCH", f"{r}/git/refs/heads/{vetev}", {"sha": commit["sha"], "force": True}, klic=klic)
    else:
        Y._pozadavek("POST", f"{r}/git/refs", {"ref": f"refs/heads/{vetev}", "sha": commit["sha"]}, klic=klic)
    STAV["zverejneno"][box] = otisk


# ------------------------------------------------------------------ přečtené zápisy, které čekají na kontrolu
def _meta(zid):
    if not (isinstance(zid, str) and _ID.match(zid)):
        raise ValueError("Zápis z mobilu už tu není.")
    m = N.cti_json(SLOZKA / zid / "zasilka.json")
    if not m.get("id"):
        raise ValueError("Zápis z mobilu už tu není.")
    return m


def _cesty(m):
    return [SLOZKA / m["id"] / s for s in m["soubory"]]


def slova(zid):
    """(slova, způsob) ze všech stran zápisu; výsledek čtení se pamatuje, otevření v okně je pak hned."""
    from . import zapis as ZA
    m = _meta(zid)
    if not m["soubory"]:
        raise ValueError("Zásilka je poškozená. Pošli zápis z mobilu znovu.")
    ulozene = N.cti_json(SLOZKA / zid / "slova.json")
    if ulozene.get("slova"):
        return ulozene["slova"], ulozene["zpusob"]
    out, zpusob = [], ""
    for cesta in _cesty(m):
        dalsi, zpusob = ZA.extrahuj_slova(cesta)
        posun = max((s["p"] for s in out), default=-1) + 1       # druhá fotka = další strana
        out += [{**s, "p": s["p"] + posun} for s in dalsi]
    N.zapis_atomicky(SLOZKA / zid / "slova.json", json.dumps({"slova": out, "zpusob": zpusob}, ensure_ascii=False))
    return out, zpusob


def precti(zid):
    """Po převzetí: přečíst jména, ať je v seznamu vidět, o který zápas jde."""
    from . import zapis as ZA
    m = _meta(zid)
    if m["chyba"]:
        return
    try:
        r = ZA.navrh(slova(zid)[0])
        m["nazev"] = " - ".join(t["nazev"] for t in r["tymy"] if t.get("nazev"))[:200]
        m["lidi"] = sum(len(t["lide"]) for t in r["tymy"])
        m["sport"] = _sport([t.get("nazev") or "" for t in r["tymy"]])
    except Exception as e:  # noqa: BLE001 – fotka zůstane, jde otevřít znovu
        from . import diagnostika as DG
        DG.zapis_vyjimku("zápis z mobilu", e)
        m["lidi"] = 0
    m["cte"] = False
    if (SLOZKA / zid).is_dir():                        # mezitím smazaný v okně se nevrací
        _uloz_meta(zid, m)


def _sport(nazvy):
    from . import sporty as SP
    from .databaze import Databaze
    db = Databaze()
    return next((s for s in (SP.sport_klubu(k)[0] for k in map(db.najdi_klub, nazvy) if k) if s), "")


def soubor_nahledu(zid):
    """Náhled uložený vedle zásilky, nebo None."""
    p = SLOZKA / _meta(zid)["id"] / "nahled.jpg"
    if not p.is_file():
        b = nahled(zid)
        if not b:
            return None
        p.write_bytes(b)
    return p


def nahled(zid):
    """JPEG všech stran pod sebou (pro porovnání s tabulkou a do historie)."""
    import cv2
    import numpy as np
    from . import zapis as ZA
    strany = [b for b in (ZA.nahled_zapisu(c) for c in _cesty(_meta(zid))) if b]
    if len(strany) < 2:
        return strany[0] if strany else None
    obr = [cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_COLOR) for b in strany]
    w = min(o.shape[1] for o in obr)
    obr = [cv2.resize(o, (w, round(o.shape[0] * w / o.shape[1])), interpolation=cv2.INTER_AREA) for o in obr]
    return cv2.imencode(".jpg", np.vstack(obr), [cv2.IMWRITE_JPEG_QUALITY, 75])[1].tobytes()


def seznam():
    out = []
    for f in SLOZKA.glob("*/zasilka.json"):
        m = N.cti_json(f)
        if m.get("id") == f.parent.name:
            out.append({k: m.get(k) for k in ("id", "prijato", "chyba", "nazev", "lidi", "sport")}
                       | {"stran": len(m["soubory"]), "cte": bool(m.get("cte")), "nahled": bool(m["soubory"])})
    return sorted(out, key=lambda m: m["prijato"], reverse=True)


def smaz(zid):
    shutil.rmtree(SLOZKA / _meta(zid)["id"], ignore_errors=True)


def stav():
    from . import prestupy_zapis as PZ
    from . import spravci as SP
    s, spravce = schranka(), SP.jsem_spravce()
    pr = STAV.get("prestupy") or {}
    return {"zapisy": seznam(), "prestupy": pr if PZ.jde_vratit(pr.get("vratit")) else None, "spravce": spravce, "sprava_mobil": spravce and M.propojeno(), "zapnuto": bool(s),
            "propojeno": bool(s and _tajemstvi()), "repo": s["repo"] if s and spravce else "", "chyba": STAV["chyba"]}
