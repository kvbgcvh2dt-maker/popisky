"""2.8.2: opakovaný import fotek tváří podle názvů nesmí zdvojit fotky u hráče – ani když se fotka
při prvním importu zmenšila na výřez tváře, ztratila se paměť importů, fotka přišla od kolegy (přeuložená)
nebo se hráč mezitím přejmenoval. Jiná fotka téhož hráče se ale přidat musí."""
import shutil
import cv2
from conftest import N, DATA, osoba
from popisky import sprava as S


def _imp(jmeno, soubor, nazev=None):
    """Stejná cesta jako v programu: POST /api/sprava op=pridej_fotku."""
    data = soubor.read_bytes()
    return S.importuj_fotku(jmeno, nazev or soubor.name, data, "Fotbal")


def _pocet(jmeno):
    return len(S.fotky_osoby(jmeno))


def _velka_kopie(src, cil, sirka=2400):
    """Fotka jako z webu klubu – velká, takže se v databázi zmenší na výřez tváře."""
    img = cv2.imread(str(src)); s = sirka / img.shape[1]
    cv2.imwrite(str(cil), cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC), [cv2.IMWRITE_JPEG_QUALITY, 95])
    return cil


def test_opakovany_import(tmp_path):
    osoba("Viktor Budínský", "Fotbal")
    v1 = _velka_kopie(DATA / "obama.jpg", tmp_path / "viktor_budinsky.jpg")
    v2 = _velka_kopie(DATA / "obama2.jpg", tmp_path / "viktor_budinsky_2.jpg")
    # 1) stejný soubor dvakrát
    r = _imp("Viktor Budínský", v1); assert not r.get("stejna")
    assert _imp("Viktor Budínský", v1).get("stejna") and _pocet("Viktor Budínský") == 1
    # 2) jiná fotka téhož hráče se přidá
    assert not _imp("Viktor Budínský", v2).get("stejna") and _pocet("Viktor Budínský") == 2
    # 3) ztracená paměť importů (smazaná mezipaměť, starší verze) – uložená fotka je zmenšený výřez
    (N.MEZIPAMET / "importy_fotek.json").unlink()
    assert _imp("Viktor Budínský", v1).get("stejna"), "po ztrátě paměti importů se fotka zdvojila"
    assert _imp("Viktor Budínský", v2).get("stejna")
    assert _pocet("Viktor Budínský") == 2
    # 4) přejmenovaný hráč (oprava diakritiky) – paměť importů má staré jméno
    d = N.TVARE / "Fotbal" / "Viktor Budínský"; d.rename(d.with_name("Viktor Budinsky Ml"))
    assert _imp("Viktor Budinsky Ml", v1).get("stejna"), "po přejmenování hráče se fotka zdvojila"
    assert _pocet("Viktor Budinsky Ml") == 2


def test_fotka_od_kolegy_a_male_fotky(tmp_path):
    # fotka přišla od kolegy: stejný obraz, ale přeuložený (jiné bajty, jiný rozměr) → nepřidat znovu
    d = osoba("Jiří Boula", "Fotbal")
    img = cv2.imread(str(DATA / "biden.jpg"))
    cv2.imwrite(str(d / "od_kolegy.jpg"), cv2.resize(img, None, fx=0.7, fy=0.7, interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 80])
    shutil.copy(DATA / "biden.jpg", tmp_path / "jiri_boula.jpg")
    assert _imp("Jiří Boula", tmp_path / "jiri_boula.jpg").get("stejna"), "fotka od kolegy se zdvojila"
    assert _pocet("Jiří Boula") == 1
    # malá fotka (nezmenšuje se) – podruhé jako PNG z téže fotky
    osoba("Jan Novák", "Fotbal")
    shutil.copy(DATA / "obama_small.jpg", tmp_path / "jan_novak.jpg")
    cv2.imwrite(str(tmp_path / "jan_novak.png"), cv2.imread(str(DATA / "obama_small.jpg")))
    assert not _imp("Jan Novák", tmp_path / "jan_novak.jpg").get("stejna")
    assert _imp("Jan Novák", tmp_path / "jan_novak.png").get("stejna")
    assert _pocet("Jan Novák") == 1
    # různí lidé se stejnou fotkou se navzájem neovlivní (kontroluje se jen u téhož člověka)
    osoba("Petr Druhý", "Fotbal")
    assert not _imp("Petr Druhý", tmp_path / "jan_novak.jpg").get("stejna")
