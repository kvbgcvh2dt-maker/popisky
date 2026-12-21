"""Ověření přípravy + co je v pořádku: stejný soubor znovu (stejné místo) se přeskočí a nic se neztratí."""
from conftest import N
from popisky import kontrola as K
from pomoc_a4_kopie import priprav, beh, stav, ocek, zaznam_ok


def test_priprava_a_stejne_misto():
    a, orig, zid, m = priprav()
    print(m)
    print(zaznam_ok(zid))
    assert beh(a, [orig]) == [None]
    assert beh(a, [orig], nanecisto=True) == [None]
    assert stav(orig) == ocek(m)
    zo = zaznam_ok(zid)
    assert zo["ignorovano"] == 2 and zo["rucni_ramecek"] and zo["slova_rucne"] == ["Ručně"] and not zo["kontrola"]
