"""2.8.9: jména z macOS složek (NFD – rozložená diakritika) nejsou „neobvyklé znaky“; skutečně cizí znak se ukáže."""
import unicodedata
from popisky.kvalita import _problem_jmena


def test_nfd_neni_problem():
    for j in ("David Štěpánek", "Dávid Krčík", "Dominik Javorček", "Hans-Peter Müller", "Jan O'Neill"):
        assert _problem_jmena(unicodedata.normalize("NFD", j)) == "", j


def test_cizi_znak_se_ukaze():
    assert _problem_jmena("Jan Novák/") == "znaky:/"
    assert _problem_jmena("Jan No(vák") == "znaky:("          # koncová „(…)“ = rozlišení jmenovců (2.9.0)
