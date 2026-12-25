"""Audit 8 M – zápis metadat do fotek end-to-end (pole, kódování, opakovaný zápis, hlášení chyb)."""
import json, shutil, subprocess
from conftest import N, DATA, osoba, akce, meta
from popisky.metadata import ExifTool


def _cti(f, *tagy):
    o = subprocess.run(["exiftool", "-j", "-G1", "-a", "-charset", "iptc=UTF8", *tagy, str(f)],
                       capture_output=True, text=True).stdout
    return json.loads(o)[0]


def _zapis(f, **kw):
    et = ExifTool()
    try:
        et.zapis(f, **kw)
    finally:
        et.zavri()


def _pop(a, *f, znovu=True):
    from popisky.zpracovani import Popisovac
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        return [p.zpracuj(x, znovu=znovu) for x in f]
    finally:
        p.zavri()


def test_nezlomitelna_mezera_zustane(tmp_path):
    """Alt+mezerník na Macu = nezlomitelná mezera (v češtině běžná: „v Ostravě“, „5 000“). Dřív ji filtr řídicích
    znaků vyhodil a slova se slepila („BaníkOstrava vakci“) ve všech třech polích popisku."""
    f = tmp_path / "x.jpg"; shutil.copy(DATA / "obama.jpg", f)
    text = "Baník\u00a0Ostrava v\u00a0akci, 5\u202f000 diváků"
    _zapis(f, popisek=text, osoby=["Jan\u00a0Novák"], pridat_slova=["FC\u00a0Baník"])
    m = _cti(f, "-IPTC:Caption-Abstract", "-XMP-dc:Description", "-IFD0:ImageDescription", "-XMP-iptcExt:PersonInImage",
             "-IPTC:Keywords")
    assert m["IPTC:Caption-Abstract"] == text
    assert m["XMP-dc:Description"] == text and m["IFD0:ImageDescription"] == text
    assert m["XMP-iptcExt:PersonInImage"] == "Jan\u00a0Novák" and m["IPTC:Keywords"] == "FC\u00a0Baník"


def test_iptc_digest_po_zapisu_sedi(tmp_path):
    """Fotka, kterou už jednou uložil Photoshop/Lightroom, nese IPTCDigest. Po zápisu nesměl zůstat starý –
    Adobe programy pak berou IPTC (zkrácené na 2000/64 B) jako novější než XMP a exiftool hlásí
    „IPTCDigest is not current. XMP may be out of sync“."""
    f = tmp_path / "x.jpg"; shutil.copy(DATA / "obama.jpg", f)
    assert _cti(f, "-Photoshop:IPTCDigest").get("Photoshop:IPTCDigest")         # předpoklad testu
    _zapis(f, popisek="Nový popisek – Šťastný", pridat_slova=["hokej"])
    m = _cti(f, "-Warning", "-Photoshop:IPTCDigest", "-File:CurrentIPTCDigest")
    assert "Warning" not in " ".join(m), m
    assert m["Photoshop:IPTCDigest"] == m["File:CurrentIPTCDigest"]


def test_stare_iptc_bez_kodovani_se_nerozbije(tmp_path):
    """IPTC ze starého programu v Latin-1 bez CodedCharacterSet: program nastaví UTF-8, ale pole, která sám
    nepíše (Credit, By-line…), dřív zůstala v Latin-1 bajtech → „Den�k“."""
    f = tmp_path / "x.jpg"; shutil.copy(DATA / "obama2.jpg", f)
    subprocess.run(["exiftool", "-q", "-overwrite_original", "-IPTC:all=", "-charset", "iptc=Latin",
                    "-IPTC:Credit=Deník Ostrava", "-IPTC:By-line=José Müller", str(f)], check=True)
    _zapis(f, pridat_slova=["hokej"])
    m = _cti(f, "-IPTC:Credit", "-IPTC:By-line", "-IPTC:Keywords", "-IPTC:CodedCharacterSet")
    assert m["IPTC:Credit"] == "Deník Ostrava" and m["IPTC:By-line"] == "José Müller"
    assert m["IPTC:Keywords"] == "hokej" and m["IPTC:CodedCharacterSet"] == "UTF8"


def test_ponechany_popisek_i_v_exif():
    """Akce bez přepisu popisku: popisek fotografa z PM zůstane – a musí být i v EXIF:ImageDescription,
    které portál čte jako první (jinak tam zůstane starý text / prázdná hodnota z fotoaparátu)."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("P", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"], prepsat_popisek=False)
    f = N.VSTUP / "p.jpg"; shutil.copy(DATA / "obama.jpg", f)
    text = "Prezident při focení portrétu, Washington."
    subprocess.run(["exiftool", "-q", "-overwrite_original", "-EXIF:ImageDescription=Starý text",
                    f"-IPTC:Caption-Abstract={text}", f"-XMP-dc:Description={text}", str(f)], check=True)
    _pop(a, f)
    m = _cti(f, "-IFD0:ImageDescription", "-XMP-dc:Description")
    assert m["XMP-dc:Description"] == text
    assert m["IFD0:ImageDescription"] == text


def test_odebrane_klicove_slovo_akce_zmizi_pri_popsat_znovu():
    """Fotograf opraví v akci klíčové slovo („Hokje“ → „Hokej“) a dá Popsat znovu: staré slovo nesmí ve fotce zůstat."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Q", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"],
             klicova_slova=["Hokje", "Extraliga"])
    f = N.VSTUP / "q.jpg"; shutil.copy(DATA / "obama.jpg", f)
    _pop(a, f)
    assert "Hokje" in meta(f)["klicova_slova"]
    a = akce("Q", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"],
             klicova_slova=["Hokej"])
    _pop(a, f)
    m = _cti(f, "-IPTC:Keywords", "-XMP-dc:Subject")
    for k in ("IPTC:Keywords", "XMP-dc:Subject"):
        v = m[k] if isinstance(m[k], list) else [m[k]]
        assert "Hokej" in v and "Hokje" not in v and "Extraliga" not in v, m
        assert len(v) == len(set(v))


def test_souhrn_hlasi_nezapsane_fotky(monkeypatch):
    """Dávka, kde zápis do části fotek selže (odpojený NAS, plný disk): souhrn nesmí tvrdit „Popsáno fotek: 3“."""
    from popisky import server as S, metadata as M
    akce("R", popisek="Test %JMENA%", format_jmena="{jmeno}")
    for i in range(3):
        shutil.copy(DATA / "obama_small.jpg", N.VSTUP / f"r{i}.jpg")
    puvodni = M.ExifTool.zapis

    def zapis(self, soubor, *a, **k):
        if "r1" in str(soubor):
            raise M.ChybaZapisu("Do fotky r1.jpg se nepodařilo zapsat: disk odpojen")
        return puvodni(self, soubor, *a, **k)
    monkeypatch.setattr(M.ExifTool, "zapis", zapis)
    S.ULOHA.reset()
    S._popis_bez("R", N.VSTUP, True, False, na_miste=True)
    texty = " ".join(x["text"] for x in S.ULOHA.log)
    assert "Popsáno fotek: 2" in texty, texty
    assert "1" in texty.split("Popsáno fotek: 2")[1], texty
