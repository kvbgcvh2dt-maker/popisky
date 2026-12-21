"""Audit A3 – sdílení naučených tváří s kolegy."""
from conftest import N, DATA
from popisky import sprava as S
from popisky.sdileni import export_databaze, sloucit
from popisky.databaze import nacti_naucene, vyrezy_osoby
from test_68_audit_sprava import _nauc


def test_zapomenuta_naucena_tvar_se_od_kolegy_nevrati():
    """Naučená tvář, kterou jsem smazal („Zapomenout“), se nesmí vrátit z balíčku kolegy, který ji ode mě dostal dřív."""
    S.uloz_osobu(None, {"jmeno": "Jan Novák", "skupina": "Politici"})
    k = _nauc("Jan Novák", 2)                        # omylem naučené 2 tváře (Obama + Biden)
    balik, _p = export_databaze(cil_slozka=N.KOREN / "export" / "kolega")   # kolega je má taky
    vid = vyrezy_osoby(k, "plus")[1].stem
    S.zapomen_vyrez("Jan Novák", "plus", vid)
    assert len(nacti_naucene()[k]["plus"]) == 1
    sloucit(balik, provest=True)
    assert len(vyrezy_osoby(k, "plus")) == 1, "smazaný výřez se vrátil od kolegy"
    assert len(nacti_naucene()[k]["plus"]) == 1, "smazaný otisk se vrátil od kolegy (naucene.json)"
