"""Audit 2 A (23. 12. 2026): přestup a pozdější přejmenování / sloučení / smazání cílového klubu.
Starý přestup (do „HC Hoste“) se nesmí při synchronizaci provést znovu – nesmí znovu založit klub,
který mezitím někdo přejmenoval nebo smazal, ani do něj vrátit hráče."""
from conftest import N
from popisky import spravci as SP, opravy as O, sprava as S, pm
from test_88_audit_oprav import svet, Api  # noqa: F401
from test_26_spravci_opravy import _prepni, _sync
from test_zz_audit_d_prestupy_sdileni import _zaklad, _okno, _o, _dalsi_sekunda


def _kluby():
    return sorted(p.stem for p in N.SOUPISKY.glob("*.csv"))


def test_prestup_a_prejmenovani_ciloveho_klubu(svet):
    api = Api()
    try:
        _zaklad(svet)
        _okno(api, "Jan Novak", klub="HC Hoste", cislo="7")
        _dalsi_sekunda()
        api("/api/sprava", {"op": "prejmenuj_klub", "stary": "HC Hoste", "novy": "HC Hoste Novy"})
        assert _o("Jan Novak")[0] == "HC Hoste Novy"
        _sync(); _sync()
        assert "HC Hoste" not in _kluby(), _kluby()
        assert _o("Jan Novak")[0] == "HC Hoste Novy", _o("Jan Novak")
    finally:
        api.stop()
    _prepni("lukas", "eva"); _sync(); _sync()
    assert "HC Hoste" not in _kluby(), _kluby()
    assert _o("Jan Novak")[0] == "HC Hoste Novy", _o("Jan Novak")


def test_prestup_a_smazani_ciloveho_klubu(svet):
    api = Api()
    try:
        _zaklad(svet)
        _okno(api, "Jan Novak", klub="HC Hoste", cislo="7")
        _dalsi_sekunda()
        api("/api/sprava", {"op": "smaz_klub", "nazev": "HC Hoste", "i_hrace": False})
        _sync(); _sync()
        assert "HC Hoste" not in _kluby(), _kluby()
    finally:
        api.stop()
    _prepni("lukas", "eva"); _sync(); _sync()
    assert "HC Hoste" not in _kluby(), _kluby()


def test_prestup_a_slouceni_ciloveho_klubu(svet):
    api = Api()
    try:
        _zaklad(svet)
        S.vytvor_klub("HC Treti", "Hokej")
        _okno(api, "Jan Novak", klub="HC Hoste", cislo="7")
        _dalsi_sekunda()
        api("/api/sprava", {"op": "sluc", "typ": "klub", "zdroj": "HC Hoste", "cil": "HC Treti"})
        _sync(); _sync()
        assert "HC Hoste" not in _kluby(), _kluby()
        assert _o("Jan Novak")[0] == "HC Treti", _o("Jan Novak")
    finally:
        api.stop()
    _prepni("lukas", "eva"); _sync(); _sync()
    assert "HC Hoste" not in _kluby(), _kluby()
    assert _o("Jan Novak")[0] == "HC Treti", _o("Jan Novak")


def test_cislo_z_importu_cr_dorazi_ke_kolegum(svet):
    """Import CR v Databázi změní číslo hráče, který v klubu už je – kolegové musí dostat nové číslo (oprava dres),
    jinak u nich navždy zůstane staré (sloučení dat kolegů číslo nepřepisuje)."""
    api = Api()
    try:
        _zaklad(svet)
        r = api("/api/import_kody", {"text": "T55\tJan Novak\tHC Test\nT11\tPetr Svoboda\tHC Test", "nazev_souboru": "t.txt"})
        assert r["ok"]
        assert _o("Jan Novak")[:2] == ("HC Test", "55")
    finally:
        api.stop()
    _sync()
    _prepni("lukas", "eva"); _sync(); _sync()
    assert _o("Jan Novak")[:2] == ("HC Test", "55"), _o("Jan Novak")


def test_zkratka_kolegy_bez_prav_se_pri_sync_nevraci(svet):
    """Eva (není správce) změní zkratku klubu → návrh správci. Než ho správce vyřídí, nesmí jí synchronizace
    zkratku vracet na starou (stará oprava správce se při každém stažení dat kolegů provádí znovu)."""
    api = Api()
    try:
        _zaklad(svet)
        api("/api/sprava", {"op": "zkratka_klubu", "klub": "HC Test", "zkratka": "T"})   # podepsaná oprava správce
        _sync()
        _prepni("lukas", "eva"); _sync()
        assert pm.nacti_zkratky()["HC Test"] == "T"
        _dalsi_sekunda()
        r = api("/api/sprava", {"op": "zkratka_klubu", "klub": "HC Test", "zkratka": "TT"})
        assert r.get("sdileni") == "navrh"
        _sync()
        _prepni("eva", "lukas")
        S.uloz_osobu("Petr Svoboda", {"strana": "X"}, cast=["strana"])        # Lukášova data se změní
        _sync()
        _prepni("lukas", "eva"); _sync(); _sync()
        assert pm.nacti_zkratky()["HC Test"] == "TT", pm.nacti_zkratky()
    finally:
        api.stop()


def test_oprava_cisla_pro_prejmenovany_klub(svet):
    """Oprava „dres“ pro klub pod starým názvem (přišla až po přejmenování klubu) platí v přejmenovaném klubu."""
    api = Api()
    try:
        _zaklad(svet)
        api("/api/sprava", {"op": "prejmenuj_klub", "stary": "HC Test", "novy": "HC Test Novy"})
        O._proved_strukturu("dres", {"klub": "HC Test", "hraci": [["Jan Novak", "55"]]})
        assert _o("Jan Novak")[:2] == ("HC Test Novy", "55"), _o("Jan Novak")
        assert "HC Test" not in _kluby()
    finally:
        api.stop()
