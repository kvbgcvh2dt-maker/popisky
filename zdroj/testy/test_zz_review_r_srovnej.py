"""Review R (2.8.4): kody.srovnej na starých datech + výkon zápisu na velké databázi."""
import json
import time
import unicodedata

from conftest import N
from popisky import kody as K, sprava as S
from popisky.databaze import Databaze
from popisky.pm import nacti_zkratky, uloz_zkratky


def _kody(d):
    (N.SOUPISKY / ".kody.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")


def _cti_kody():
    return json.loads((N.SOUPISKY / ".kody.json").read_text(encoding="utf-8"))


def _soup(klub, radky):
    (N.SOUPISKY / f"{klub}.csv").write_text("cislo;jmeno;post\n" + "".join(f"{c};{j};\n" for c, j in radky),
                                            encoding="utf-8")


# ---------------------------------------------------------------- stará data (2.8.3 a starší)
def test_stara_data_trener_a_hrac_zustanou():
    """Typická data z 2.8.3: soupiska + kódy z PM (bez „pred“), trenér VT. Jeden zápis nesmí nic ztratit."""
    _soup("HC Vítkovice", [("12", "Samuel Kňažko"), ("31", "Patrik Švančara")])
    _kody({"HC Vítkovice": {"pripona": "z Vítkovic", "osoby": [
        {"kod": "V12", "cislo": "12", "jmeno": "Samuel Kňažko", "post": "", "pm": "Samuel Kňažko z Vítkovic"},
        {"kod": "V31", "cislo": "31", "jmeno": "Patrik Švančara", "post": "brankář", "pm": "brankář Patrik Švančara z Vítkovic"},
        {"kod": "VT", "cislo": "", "jmeno": "Miloš Holaň", "post": "trenér", "pm": "trenér Miloš Holaň z Vítkovic"}]}})
    uloz_zkratky({"HC Vítkovice": "V"})
    K.srovnej()
    os_ = {o["jmeno"]: o for o in _cti_kody()["HC Vítkovice"]["osoby"]}
    assert os_["Patrik Švančara"]["pm"] == "brankář Patrik Švančara z Vítkovic" and os_["Patrik Švančara"]["kod"] == "V31"
    assert os_["Miloš Holaň"]["kod"] == "VT" and os_["Miloš Holaň"]["pm"].startswith("trenér")


def test_klub_v_kodech_s_nfd_nazvem_souboru():
    """Soupiska vznikla z názvu souboru z Finderu (NFD, verze ≤ 2.8.3 nenormalizovala), klíč v kódech NFC
    (stejný klub, třeba data od kolegy / vytvořený z okna). srovnej nesmí smazat kódy hráčů."""
    nfd = unicodedata.normalize("NFD", "HC Vítkovice")
    _soup(nfd, [("12", "Samuel Kňažko"), ("31", "Patrik Švančara")])
    _kody({"HC Vítkovice": {"pripona": "z Vítkovic", "osoby": [
        {"kod": "V12", "cislo": "12", "jmeno": "Samuel Kňažko", "post": "", "pm": "Samuel Kňažko z Vítkovic"},
        {"kod": "V31", "cislo": "31", "jmeno": "Patrik Švančara", "post": "brankář", "pm": "brankář Patrik Švančara z Vítkovic"}]}})
    K.srovnej()
    jm = [o["jmeno"] for o in _cti_kody().get("HC Vítkovice", {}).get("osoby", [])]
    assert "Patrik Švančara" in jm, f"kódy hráčů smazány (funkce „brankář“ a text pro PM jsou pryč): {_cti_kody()}"


def test_kody_hrace_s_cislem_v_klubu_bez_zkratky():
    """Klub bez zkratky: číslo ze soupisky se srovná, ale kód zůstane starý (V12 u hráče s číslem 15)."""
    _soup("HC Vítkovice", [("15", "Samuel Kňažko")])
    _kody({"HC Vítkovice": {"pripona": "", "osoby": [
        {"kod": "V12", "cislo": "12", "jmeno": "Samuel Kňažko", "post": "", "pm": "Samuel Kňažko"}]}})
    K.srovnej()
    o = _cti_kody()["HC Vítkovice"]["osoby"][0]
    assert not (o["cislo"] == "15" and o["kod"] == "V12"), f"nekonzistentní záznam: {o}"


# ---------------------------------------------------------------- výkon
def _velka_db(kluby=40, hracu=30):
    kd, zk = {}, {}
    for i in range(kluby):
        kl = f"Klub {i:02d}"
        _soup(kl, [(str(c + 1), f"Hráč{i:02d} Příjmení{c:02d}") for c in range(hracu)])
        kd[kl] = {"pripona": f"z klubu {i}", "osoby": [
            {"kod": f"K{i}x{c + 1}", "cislo": str(c + 1), "jmeno": f"Hráč{i:02d} Příjmení{c:02d}", "post": "",
             "pm": f"Hráč{i:02d} Příjmení{c:02d} z klubu {i}"} for c in range(hracu)] + [
            {"kod": f"K{i}xT", "cislo": "", "jmeno": f"Trenér{i:02d} Novák", "post": "trenér", "pm": f"trenér Trenér{i:02d} Novák"}]}
        zk[kl] = f"K{i}x"
    _kody(kd)
    uloz_zkratky(zk)


def test_vykon_srovnej_a_zapisu_40x30(capsys):
    _velka_db()
    t = time.perf_counter(); K.srovnej(); t_srov = time.perf_counter() - t
    t = time.perf_counter(); K.srovnej(); t_srov2 = time.perf_counter() - t
    t = time.perf_counter()
    for c in range(30):
        S.uloz_osobu(f"Hráč05 Příjmení{c:02d}", {"klub": "Klub 05", "cislo": str(c + 40)}, cast=("klub", "cislo"))
    t_30 = time.perf_counter() - t
    t = time.perf_counter(); Databaze(); t_db = time.perf_counter() - t
    with capsys.disabled():
        print(f"\n[VÝKON 40×30] srovnej první {t_srov*1000:.0f} ms, opakovaný {t_srov2*1000:.0f} ms, "
              f"Databaze() {t_db*1000:.0f} ms, 30× uloz_osobu(číslo) {t_30:.2f} s ({t_30/30*1000:.0f} ms/zápis)")
    assert t_30 < 30
