"""2.7.3 – denní záloha celé sdílené databáze z GitHubu u hlavního správce a obnova ze zálohy."""
import json
from conftest import N
from popisky import synchronizace as S, zaloha_repa as ZR, server


def _github(monkeypatch, soubory):
    """soubory: {cesta: bytes} – „repozitář“; vrací seznam zápisů."""
    stav = {"soubory": dict(soubory)}
    zapisy, stazeno = [], []
    monkeypatch.setattr(S, "nastaveni", lambda: {"repo": "tym/db", "jmeno": "Já", "minut": 15})
    monkeypatch.setattr(S, "over_pristup", lambda repo=None: {"repo": "tym/db", "vetev": "main"})
    monkeypatch.setattr(S, "_hlava", lambda repo, vetev: ("c", "t"))
    monkeypatch.setattr(S, "_strom", lambda repo, sha: {c: {"sha": ZR.git_sha(d), "size": len(d)} for c, d in stav["soubory"].items()})
    obsah = lambda: {ZR.git_sha(d): d for d in stav["soubory"].values()}
    monkeypatch.setattr(S, "_blob", lambda repo, sha: stazeno.append(sha) or obsah()[sha])

    def zapis(repo, vetev, sb, zprava, smazat_s_predponou=None):
        zapisy.append(dict(sb)); stav["soubory"].update(sb)
    monkeypatch.setattr(S, "zapis_do_repa", zapis)
    return stav, zapisy, stazeno


def test_zaloha_jen_nove_soubory_a_obnova(monkeypatch):
    stav, zapisy, stazeno = _github(monkeypatch, {"clenove/Eva/info.json": b'{"a":1}', "clenove/Eva/cast-001.bin": b"x" * 5000,
                                                   "opravy/20261220-1.json": b'{"o":1}', "spravci.json": b'{"s":1}'})
    r = ZR.zalohuj()
    assert r["souboru"] == 4 and r["novych"] == 4 and not ZR.je_cas()
    assert ZR.seznam()[0]["souboru"] == 4
    # druhý den: změnil se jen jeden soubor → stáhne se jen ten
    snimek = ZR._snimky() / f"{__import__('time').strftime('%Y-%m-%d')}.json"
    snimek.rename(snimek.with_name("2026-12-01.json"))
    stazeno.clear()
    stav["soubory"]["clenove/Eva/info.json"] = b'{"a":2}'
    assert ZR.zalohuj()["novych"] == 1 and len(stazeno) == 1
    # někdo smaže skoro všechno
    stav["soubory"] = {"clenove/Eva/info.json": b'{"a":2}'}
    r = ZR.obnov("2026-12-01")
    assert r["obnoveno"] == 4 and zapisy[-1]["clenove/Eva/cast-001.bin"] == b"x" * 5000
    assert stav["soubory"]["clenove/Eva/info.json"] == b'{"a":1}' and stav["soubory"]["spravci.json"] == b'{"s":1}'


def test_stare_zalohy_a_objekty_se_uklidi(monkeypatch):
    stav, _z, _s = _github(monkeypatch, {"a.json": b"1"})
    ZR._snimky().mkdir(parents=True, exist_ok=True); ZR._objekty().mkdir(parents=True, exist_ok=True)
    for i in range(1, 10):
        sha = ZR.git_sha(f"stary{i}".encode())
        (ZR._objekty() / sha).write_bytes(f"stary{i}".encode())
        (ZR._snimky() / f"2026-11-0{i}.json").write_text(json.dumps({"soubory": {f"s{i}": sha}}))
    ZR.zalohuj()
    assert len(list(ZR._snimky().glob("*.json"))) == ZR.DNI
    assert not (ZR._objekty() / ZR.git_sha(b"stary1")).exists() and (ZR._objekty() / ZR.git_sha(b"stary9")).exists()


def test_denni_zaloha_jen_u_hlavniho_spravce(monkeypatch):
    _github(monkeypatch, {"a.json": b"1"})
    from popisky import spravci as SP
    server.SYNC.chyba = ""
    monkeypatch.setattr(SP, "jsem_hlavni", lambda: False)
    server._zaloha_repa_denne()
    assert ZR.je_cas()
    monkeypatch.setattr(SP, "jsem_hlavni", lambda: True)
    server._zaloha_repa_denne()
    assert not ZR.je_cas()
