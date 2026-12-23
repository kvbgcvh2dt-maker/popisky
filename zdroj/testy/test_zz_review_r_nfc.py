"""Review R (2.8.4): normalizuj() nově převádí na NFC. Data uložená staršími verzemi pod klíčem normalizuj(jméno)
u lidí, jejichž jméno přišlo rozložené (NFD – názvy souborů z Finderu, import „34_Jméno_Příjmení.jpg“ v 2.8.2/2.8.3),
mají klíč v NFD. 2.8.4 je hledá pod NFC klíčem → naučené tváře a titulní fotka se „ztratí“ (bez převodu dat)."""
import unicodedata

import numpy as np

from conftest import N, DATA, osoba
from popisky.databaze import Databaze, nacti_naucene, uloz_naucene


def test_naucene_tvare_cloveka_s_nfd_jmenem_po_aktualizaci():
    jm_nfd = unicodedata.normalize("NFD", "Matouš Bábka")
    osoba(jm_nfd, "Hokej", DATA / "obama.jpg")
    stary_klic = " ".join(jm_nfd.split()).strip().casefold()          # normalizuj() ve 2.8.3 (bez NFC)
    e = np.random.default_rng(1).standard_normal(128).astype(np.float32)
    uloz_naucene({stary_klic: {"jmeno": jm_nfd, "plus": [e], "minus": []}})
    k = next(iter(Databaze().osoby))                                  # klíč, pod kterým ho hledá rozpoznávání
    assert k in nacti_naucene(), "naučené tváře osoby se po aktualizaci nenajdou (klíč NFD × NFC)"
