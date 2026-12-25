"""Audit 8 S (24. 12. 2026): zálohy a obnova – plný disk, obnova během synchronizace, data kolegů po obnově."""
import shutil, zipfile
import pytest
from conftest import N, DATA, osoba
from popisky import zaloha as Z, synchronizace as Y


def test_obnova_stahne_data_kolegu_znovu_i_bez_oprav():
    """Starší záloha nemá data kolegů z doby po jejím vytvoření – evidence stažení se musí vynulovat i tehdy,
    když ve sdílené databázi nejsou žádné opravy správců (dřív jen s opravami)."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    cil, _n = Z.zalohuj()
    Y._uloz_stav({"stazeno": {"Kolega B": "otisk-po-zaloze"}, "repo": "kolegove/popisky-databaze"})
    Z.obnov(cil)
    assert Y.nacti_stav().get("stazeno") == {}


def test_obnova_neprobehne_behem_synchronizace():
    """Synchronizace právě slučuje data kolegů: výměna celé databáze pod ní by data poškodila a synchronizace
    by na konci přepsala evidenci stažení. Obnova počká (srozumitelná chyba) a databáze zůstane."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    cil, _n = Z.zalohuj()
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    assert Y.ZAMEK.acquire(blocking=False)
    try:
        with pytest.raises(Z.ChybaZalohy):
            Z.obnov(cil)
    finally:
        Y.ZAMEK.release()
    assert (N.TVARE / "Politici" / "Joe Biden").exists()
    Z.obnov(cil)                                         # po synchronizaci obnova projde
    assert not (N.TVARE / "Politici" / "Joe Biden").exists()


def test_rozdelana_zaloha_po_plnem_disku_nezustane(monkeypatch):
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    puvodni = zipfile.ZipFile.write

    def plny(self, f, *a, **k):
        if str(f).endswith(".jpg"):
            raise OSError(28, "No space left on device")
        return puvodni(self, f, *a, **k)
    monkeypatch.setattr(zipfile.ZipFile, "write", plny)
    with pytest.raises(OSError):
        Z.zalohuj(auto=True)
    assert not list(Z.SLOZKA.glob("*.tmp")) and not list(Z.SLOZKA.glob("*.zip"))


def test_automaticka_zaloha_nezaplni_disk(monkeypatch):
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    monkeypatch.setattr(Z.shutil, "disk_usage", lambda p: shutil._ntuple_diskusage(100 << 30, 100 << 30, 50 << 20))
    assert Z.automaticka_denni() is None
    assert not Z.SLOZKA.exists() or not list(Z.SLOZKA.iterdir())


def test_poskozena_zaloha_nepokazi_databazi(tmp_path):
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    cil, _n = Z.zalohuj()
    data = bytearray(cil.read_bytes())
    i = data.find(b"\xff\xd8\xff")                       # poškodit uloženou fotku (CRC nesedí)
    data[i + 100:i + 140] = b"\x00" * 40
    vadna = tmp_path / "vadna.zip"
    vadna.write_bytes(bytes(data))
    with pytest.raises(Z.ChybaZalohy):
        Z.obnov(vadna)
    assert (N.TVARE / "Politici" / "Barack Obama" / "0.jpg").exists()
    assert not (N.KOREN / ".obnova").exists()


def test_obnova_prerusena_pri_vymene_slozek():
    """Pád / vypnutí Macu přesně při výměně složek: databáze zůstala jen jako databaze.pred-obnovou. Start
    nesmí založit prázdnou databázi (data by „zmizela“ a další obnova by je smazala)."""
    import shutil as sh
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    stara = N.DATABAZE.with_name("databaze.pred-obnovou")
    sh.rmtree(stara, ignore_errors=True)
    N.DATABAZE.rename(stara)
    N.vytvor_slozky()
    assert (N.TVARE / "Politici" / "Barack Obama" / "0.jpg").exists() and not stara.exists()
