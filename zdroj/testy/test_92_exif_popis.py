"""2.7.10: popisek se zapisuje i do EXIF:ImageDescription – portál Deníku ho čte jako první a bez něj
zobrazí Title (Lightroom Classic 16.1 ho při exportu nezapisuje)."""
import json, shutil, subprocess
from conftest import N, DATA
from popisky.metadata import ExifTool


def _cti(f):
    o = subprocess.run(["exiftool", "-j", "-G1", "-charset", "exif=UTF8", "-EXIF:ImageDescription", "-IPTC:Caption-Abstract",
                        "-XMP-dc:Description", "-XMP-dc:Title", str(f)], capture_output=True, text=True).stdout
    return json.loads(o)[0]


def test_popisek_i_do_exif(tmp_path):
    f = tmp_path / "x.jpg"; shutil.copy(DATA / "obama.jpg", f)
    subprocess.run(["exiftool", "-q", "-overwrite_original", "-EXIF:ImageDescription=Starý popis z Lightroomu",
                    "-XMP-dc:Title=FC Baník Ostrava, fotbal", str(f)], check=True)
    text = "Anthony Nellis z Vítkovic a Michal Tomeček z Olomouce během utkání."
    et = ExifTool(); et.zapis(f, popisek=text); et.zavri()
    m = _cti(f)
    assert m["IFD0:ImageDescription"] == text
    assert m["IPTC:Caption-Abstract"] == text and m["XMP-dc:Description"] == text
    assert m["XMP-dc:Title"] == "FC Baník Ostrava, fotbal"           # Title program nemění
