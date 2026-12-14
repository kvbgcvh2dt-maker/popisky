"""1.7.3: referenční fotka s víc obličeji – výběr, který obličej patří k osobě."""
import json
import urllib.request

import cv2
import pytest
from conftest import N, DATA, osoba, hlavicky_aplikace
from popisky import server, sprava as S
from popisky.databaze import Databaze, pocty_tvari
from popisky.tvare import TvarovyModel

DVA = DATA / "two_people.jpg"


def _api(port, cesta, data=None):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{cesta}", json.dumps(data).encode() if data is not None else None,
                                 hlavicky_aplikace(data is not None))
    return json.loads(urllib.request.urlopen(req).read())


@pytest.fixture
def port():
    srv, p = server.spust_server(0)
    yield p
    srv.shutdown()


def test_najde_obe_tvare_zleva_doprava():
    tv = S.tvare_na_fotce(DVA.read_bytes())
    assert len(tv) == 2 and tv[0]["box"][0] < tv[1]["box"][0] and all(t["nahled"] for t in tv)


@pytest.mark.parametrize("kterou", [0, 1])
def test_pridani_s_vyberem_necha_jen_vybranou(kterou):
    data = DVA.read_bytes()
    tv = S.tvare_na_fotce(data)
    osoba("Jan Novák", "Politici")
    soubor = S.pridej_fotku("Jan Novák", "dva.jpg", data, box=tv[kterou]["box"])
    img = cv2.imread(str(N.TVARE / "Politici" / "Jan Novák" / soubor))
    model = TvarovyModel()
    zbyle = model.najdi(img)
    assert len(zbyle) == 1                                   # druhý obličej je zakrytý
    # zbylý obličej je opravdu ten vybraný (shodný otisk)
    puvodni = model.najdi(cv2.imread(str(DVA)))
    puvodni.sort(key=lambda t: t["box"][0])
    shody = [float(zbyle[0]["emb"] @ p["emb"]) for p in puvodni]
    assert max(range(2), key=lambda i: shody[i]) == kterou


def test_existujici_fotka_pocet_a_dodatecny_vyber(port):
    d = osoba("Jan Novák", "Politici", DVA)
    db = Databaze()
    _ref, problemy = db.reference_embeddingy(TvarovyModel())
    assert any("víc tváří" in p and "vyber" in p for p in problemy)
    soubor = next(f.name for f in d.iterdir() if f.suffix == ".jpg")
    r = _api(port, "/api/fotky?jmeno=" + urllib.request.quote("Jan Novák"))
    assert r["tvari"].get(soubor) == 2
    tv = _api(port, "/api/sprava", {"op": "tvare_fotky", "jmeno": "Jan Novák", "soubor": soubor})["tvare"]
    assert len(tv) == 2
    _api(port, "/api/sprava", {"op": "vyber_tvar", "jmeno": "Jan Novák", "soubor": soubor, "box": tv[1]["box"]})
    db = Databaze()
    _ref, problemy = db.reference_embeddingy(TvarovyModel())
    assert not any("víc tváří" in p for p in problemy)
    assert pocty_tvari(d).get(soubor) == 1


def test_spatny_box_se_odmitne(port):
    osoba("Jan Novák", "Politici", DVA)
    with pytest.raises(urllib.error.HTTPError):
        _api(port, "/api/sprava", {"op": "vyber_tvar", "jmeno": "Jan Novák", "soubor": "x.jpg", "box": [5, 5, 1, 1]})
