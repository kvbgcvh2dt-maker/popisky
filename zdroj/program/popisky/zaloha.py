"""Záloha celé databáze (tváře, soupisky, naučené, akce, nastavení, můj popisek) do jednoho .zip a obnova z něj."""
import json
import shutil
import time
import zipfile
from pathlib import Path, PurePosixPath

from . import nastaveni as N
from .i18n import _

SLOZKA = N.KOREN / "Zálohy"
ZNACKA = "popisky-zaloha.json"
AUTO_PONECHAT = 3
VYNECHAT = {".mezipamet", "kos"}          # dočasné věci se nezálohují
MAX_SOUBORU = 200_000
MAX_VELIKOST = 20 * 1024 ** 3


class ChybaZalohy(Exception):
    pass


def _polozky():
    """(cesta na disku, cesta v záloze)"""
    for f in sorted(N.DATABAZE.rglob("*")):
        rel = f.relative_to(N.DATABAZE)
        if f.is_file() and not (set(rel.parts) & VYNECHAT):
            yield f, "databaze/" + rel.as_posix()
    if N.AKCE.exists():
        for f in sorted(N.AKCE.glob("*.txt")):
            yield f, "akce/" + f.name
        for f in sorted(N.AKCE_SMAZANE.glob("*.txt")):         # čekají podle nich fotky v Kontrole (2.9.2)
            yield f, "akce/.smazane/" + f.name
    for f in (N.NASTAVENI_SOUBOR, N.KOREN / "muj_popisek.json", N.KOREN / "oblibene.json"):
        if f.exists():
            yield f, f.name


def zalohuj(auto=False, predpona=""):
    """Vytvoří zálohu ve složce Popisky/Zálohy. Vrací (cesta, počet souborů)."""
    from .aktualizace import verze_programu
    SLOZKA.mkdir(parents=True, exist_ok=True)
    SLOZKA.chmod(0o700)                                   # zálohy obsahují biometrická data
    zaklad = f"{'auto-' if auto else predpona}Popisky záloha {time.strftime('%Y-%m-%d %H-%M-%S')}"
    cil = SLOZKA / f"{zaklad}.zip"
    i = 2
    while cil.exists():                                  # nikdy nepřepsat jinou zálohu
        cil = SLOZKA / f"{zaklad} ({i}).zip"
        i += 1
    tmp = cil.with_suffix(".tmp")
    n = 0
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for f, jm in _polozky():
                # fotky jsou JPEG (už komprimované) – další komprese by nic neušetřila, jen zdržela
                try:
                    if f.suffix.lower() in (".jpg", ".jpeg"):
                        z.write(f, jm, compress_type=zipfile.ZIP_STORED)
                    else:
                        z.write(f, jm, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
                except FileNotFoundError:
                    continue                      # soubor mezitím smazaný (Kontrola, synchronizace) – záloha pokračuje
                n += 1
            z.writestr(ZNACKA, json.dumps({"verze_programu": verze_programu(), "datum": time.strftime("%Y-%m-%d %H:%M"),
                                           "souboru": n}, ensure_ascii=False))
        tmp.replace(cil)
    except BaseException:
        tmp.unlink(missing_ok=True)               # audit 8 S: plný disk – rozdělaná záloha nesmí zůstat a ubírat místo
        raise
    if auto:
        stare = sorted(SLOZKA.glob("auto-*.zip"))
        for p in stare[:-AUTO_PONECHAT]:
            p.unlink(missing_ok=True)
    return cil, n


def automaticka_denni():
    """Jednou denně při startu automatická záloha (ponechají se poslední 3)."""
    dnes = time.strftime("%Y-%m-%d")
    if SLOZKA.exists() and any(SLOZKA.glob(f"auto-Popisky záloha {dnes}*.zip")):
        return None
    if not N.TVARE.exists() or not any(N.TVARE.rglob("*.*")):
        return None
    # audit 8 S: automatická záloha nesmí zaplnit disk (pak by se nedala uložit ani databáze) – místo na zálohu
    # a ještě aspoň 1 GB rezervy, jinak se dnes přeskočí
    try:
        potreba = sum(f.stat().st_size for f, _jm in _polozky()) + 1024 ** 3
        if shutil.disk_usage(N.KOREN).free < potreba:
            try:
                from .diagnostika import zapis
                zapis("Automatická záloha přeskočena – na disku není dost místa.")
            except Exception:
                pass
            return None
    except OSError:
        pass
    return zalohuj(auto=True)


def seznam():
    if not SLOZKA.exists():
        return []
    return [{"soubor": p.name, "velikost": p.stat().st_size, "cas": p.stat().st_mtime}
            for p in sorted(SLOZKA.glob("*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)]


def obnov(zip_cesta):
    """Obnoví databázi ze zálohy. Současný stav se nejdřív sám zazálohuje, takže nic nezmizí."""
    try:
        z = zipfile.ZipFile(zip_cesta)
    except zipfile.BadZipFile:
        raise ChybaZalohy(_("Soubor není záloha Popisky."))
    with z:
        jmena = z.namelist()
        if ZNACKA not in jmena:
            raise ChybaZalohy(_("Soubor není záloha Popisky."))
        if len(jmena) > MAX_SOUBORU or sum(i.file_size for i in z.infolist()) > MAX_VELIKOST:
            raise ChybaZalohy(_("Balíček je příliš velký."))
        try:
            volno = shutil.disk_usage(N.KOREN).free
        except OSError:
            volno = None
        if volno is not None and sum(i.file_size for i in z.infolist()) * 2 > volno:
            raise ChybaZalohy(_("Na disku není dost místa na obnovu."))
        for n in jmena:
            p = PurePosixPath(n)
            if (p.is_absolute() or ".." in p.parts or "\\" in n or
                    not (p.parts[0] in ("databaze", "akce") or n in (ZNACKA, "nastaveni.txt", "muj_popisek.json", "oblibene.json"))):
                raise ChybaZalohy(_("Balíček obsahuje nebezpečné cesty – import zrušen."))
        # audit 8 S: ne během synchronizace – ta by do vyměňované databáze slučovala data kolegů a na konci
        # uložila starou evidenci stažení (data kolegů novější než záloha by se pak už nikdy nestáhla)
        from . import synchronizace as _SY
        if not _SY.ZAMEK.acquire(blocking=False):
            raise ChybaZalohy(_("Právě se synchronizuje sdílená databáze – chvilku počkej."))
        try:
            zp = _SY._zamek_procesu()
        except _SY.ChybaSynchronizace:
            _SY.ZAMEK.release()
            raise ChybaZalohy(_("Právě se synchronizuje sdílená databáze – chvilku počkej."))
        try:
            return _obnov(z, jmena)
        finally:
            if zp is not None:
                zp.close()
            _SY.ZAMEK.release()


def _obnov(z, jmena):
    pred, _n = zalohuj(predpona="před obnovou – ")  # pojistka: současný stav
    docasna = N.KOREN / ".obnova"
    shutil.rmtree(docasna, ignore_errors=True)
    try:
        z.extractall(docasna)
    except (zipfile.BadZipFile, OSError, EOFError) as e:   # poškozená záloha / plný disk: databáze zůstává
        shutil.rmtree(docasna, ignore_errors=True)
        raise ChybaZalohy(_("Soubor není záloha Popisky.") + f" ({e})")
    # výměna: databáze a akce celé, nastavení a můj popisek jen pokud jsou v záloze
    for nazev, cil in (("databaze", N.DATABAZE), ("akce", N.AKCE)):
        zdroj = docasna / nazev
        if zdroj.exists():
            stara = cil.with_name(cil.name + ".pred-obnovou")
            shutil.rmtree(stara, ignore_errors=True)
            if cil.exists():
                cil.rename(stara)
            shutil.move(str(zdroj), str(cil))
            for pod in ("sablony", ".smazane") if nazev == "akce" else ():
                if (stara / pod).is_dir() and not (cil / pod).exists():      # co v záloze není, obnova nesmí smazat
                    shutil.move(str(stara / pod), str(cil / pod))
            shutil.rmtree(stara, ignore_errors=True)
    for nazev in ("nastaveni.txt", "muj_popisek.json", "oblibene.json"):
        if (docasna / nazev).exists():
            shutil.move(str(docasna / nazev), str(N.KOREN / nazev))
    shutil.rmtree(docasna, ignore_errors=True)
    N.vytvor_slozky()
    try:                                     # opravy správců od vytvoření zálohy platí dál (audit 2 B)
        from .opravy import po_obnove_zalohy
        po_obnove_zalohy()
    except Exception as e:  # noqa: BLE001 – obnova sama proběhla; chybu opakování oprav aspoň do diagnostiky (audit 8 R)
        try:
            from . import diagnostika as DG
            DG.zapis_vyjimku("opravy po obnově zálohy", e)
        except Exception:
            pass
    return pred
