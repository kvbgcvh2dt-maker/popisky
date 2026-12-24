"""Denní záloha celé sdílené databáze z GitHubu (2.7.3) – jen u hlavního správce.

Sdílený repozitář nemá historii (zapisuje se bez předků, aby nerostl). Kdyby v něm někdo omylem
nebo úmyslně smazal či přepsal soubory, šel by stav vrátit jen odsud.

Úložiště: Popisky/Zálohy/Sdílená databáze (GitHub)/
  objekty/<sha>   – obsah souborů podle git otisku (každý soubor se stáhne jen jednou, i když je v mnoha zálohách)
  snimky/<datum>.json – {"repo", "cas", "soubory": {cesta: sha}}
Ponechá se posledních DNI snímků; objekty, na které už žádný snímek neukazuje, se smažou.
Obnova vrátí do repozitáře soubory, které tam chybí nebo jsou jiné (novější soubory navíc nemaže).
"""
import hashlib
import json
import time

from . import nastaveni as N
from .i18n import _

SLOZKA = N.KOREN / "Zálohy" / "Sdílená databáze (GitHub)"
DNI = 7


def _objekty():
    return SLOZKA / "objekty"


def _snimky():
    return SLOZKA / "snimky"


def git_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def je_cas():
    return not (_snimky() / f"{time.strftime('%Y-%m-%d')}.json").exists()


def seznam():
    out = []
    if _snimky().exists():
        for p in sorted(_snimky().glob("*.json"), reverse=True):
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                out.append({"datum": p.stem, "souboru": len(d.get("soubory", {})), "cas": d.get("cas", 0),
                            "velikost": int(d.get("velikost", 0) or 0)})
            except Exception:
                continue
    return out


def zalohuj(hlaseni=lambda *_a: None):
    """Stáhne aktuální stav repozitáře (jen nové soubory) a uloží dnešní snímek. -> {"souboru", "novych", "velikost"}"""
    from . import synchronizace as S
    nas = S.nastaveni()
    pr = S.over_pristup(nas.get("repo"))
    repo, vetev = pr["repo"], pr["vetev"]
    _h, strom_sha = S._hlava(repo, vetev)
    strom = S._strom(repo, strom_sha)
    _objekty().mkdir(parents=True, exist_ok=True)
    _snimky().mkdir(parents=True, exist_ok=True)
    novych, velikost = 0, 0
    for cesta, e in strom.items():
        sha = str(e.get("sha", ""))
        if not sha or len(sha) != 40:
            continue
        cil = _objekty() / sha
        velikost += int(e.get("size", 0) or 0)
        if cil.exists():
            continue
        data = S._blob(repo, sha)
        if git_sha(data) != sha:
            raise S.ChybaSynchronizace(_("Záloha sdílené databáze: soubor {c} se stáhl poškozený.", c=cesta))
        tmp = cil.with_suffix(".tmp")
        tmp.write_bytes(data)
        tmp.replace(cil)
        novych += 1
    snimek = {"repo": repo, "vetev": vetev, "cas": time.time(), "velikost": velikost,
              "soubory": {c: str(e.get("sha")) for c, e in strom.items() if len(str(e.get("sha", ""))) == 40}}
    N.zapis_atomicky(_snimky() / f"{time.strftime('%Y-%m-%d')}.json", json.dumps(snimek, ensure_ascii=False))
    _uklid()
    hlaseni(_("Záloha sdílené databáze: {n} souborů ({m} MB), nově staženo {k}.",
              n=len(snimek["soubory"]), m=round(velikost / 1e6, 1), k=novych))
    return {"souboru": len(snimek["soubory"]), "novych": novych, "velikost": velikost}


def _uklid():
    snimky = sorted(_snimky().glob("*.json"))
    for p in snimky[:-DNI]:
        p.unlink(missing_ok=True)
    potreba = set()
    for p in sorted(_snimky().glob("*.json")):
        try:
            potreba |= set(json.loads(p.read_text(encoding="utf-8")).get("soubory", {}).values())
        except Exception:
            return                        # poškozený snímek – raději nic nemazat
    for o in _objekty().iterdir():
        if o.name not in potreba:
            o.unlink(missing_ok=True)


def obnov(datum, hlaseni=lambda *_a: None):
    """Vrátí do repozitáře stav ze snímku: soubory, které chybí nebo jsou jiné. Soubory navíc nemaže.
    -> {"obnoveno": n, "beze_zmeny": n}"""
    from . import synchronizace as S
    p = _snimky() / f"{''.join(c for c in str(datum) if c.isdigit() or c == '-')}.json"
    if not p.exists():
        raise S.ChybaSynchronizace(_("Záloha z tohoto dne neexistuje."))
    snimek = json.loads(p.read_text(encoding="utf-8"))
    nas = S.nastaveni()
    pr = S.over_pristup(nas.get("repo"))
    if snimek.get("repo") and snimek["repo"].lower() != pr["repo"].lower():
        raise S.ChybaSynchronizace(_("Záloha je z jiného repozitáře ({r}).", r=snimek["repo"]))
    _h, strom_sha = S._hlava(pr["repo"], pr["vetev"])
    ted = S._strom(pr["repo"], strom_sha)
    vratit = {}
    vyrizeno = _vyrizene(ted)
    preskoceno = 0
    for cesta, sha in snimek.get("soubory", {}).items():
        if ted.get(cesta, {}).get("sha") == sha:
            continue
        if cesta not in ted and _uz_vyrizene(cesta, ted, vyrizeno):
            preskoceno += 1                   # vyřízený návrh / hlášení – obnova by ho vrátila ke schválení znovu
            continue
        o = _objekty() / sha
        if not o.exists():
            raise S.ChybaSynchronizace(_("V záloze chybí soubor {c}.", c=cesta))
        data = o.read_bytes()
        if git_sha(data) != sha:
            raise S.ChybaSynchronizace(_("Soubor {c} v záloze je poškozený.", c=cesta))
        vratit[cesta] = data
    if vratit:
        hlaseni(_("Vracím do sdílené databáze {n} souborů ze zálohy {d}…", n=len(vratit), d=p.stem))
        S.zapis_do_repa(pr["repo"], pr["vetev"], vratit, f"Obnova ze zálohy {p.stem}")
    return {"obnoveno": len(vratit), "beze_zmeny": len(snimek.get("soubory", {})) - len(vratit) - preskoceno,
            "vyrizene": preskoceno}


def _vyrizene(ted):
    """Id návrhů, které správci už vyřídili (schválené = oprava s navrh_id, zamítnuté = vyrizene/<id>.json)."""
    from . import synchronizace as S
    ids = {c[len("vyrizene/"):-len(".json")] for c in ted if c.startswith("vyrizene/") and c.endswith(".json")}
    try:
        ids |= {str(o.get("navrh_id")) for o in S.nacti_stav().get("opravy", {}).values()
                if isinstance(o, dict) and o.get("navrh_id")}
        ids |= {str(x) for x in S.nacti_stav().get("mobil_vyrizene", [])}
    except Exception:
        pass
    return ids


def _uz_vyrizene(cesta, ted, vyrizene_navrhy):
    """Audit 2 B: soubor, který v repu chybí, protože ho správce vyřídil (ne protože ho někdo smazal)."""
    casti = cesta.split("/")
    if len(casti) == 2 and casti[0] == "navrhy" and cesta.endswith(".json"):
        return casti[1][:-len(".json")] in vyrizene_navrhy
    if casti[0] == "hlaseni" and len(casti) >= 2 and casti[1] != "historie":
        historie = [c for c in ted if c.startswith("hlaseni/historie/")]
        if len(casti) == 2:                   # hlaseni/<čas>-<id>.zip|json → hlaseni/historie/<čas>-<id>.json
            stem = casti[1].rsplit(".", 1)[0]
            return f"hlaseni/historie/{stem}.json" in ted
        if casti[1] == "zpravy" and len(casti) >= 4:
            return any(c.endswith(f"-{casti[2]}.json") for c in historie)
    return False
