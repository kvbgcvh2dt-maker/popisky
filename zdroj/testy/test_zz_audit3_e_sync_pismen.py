"""Audit 3 E: hromadná změna písmen (31 klubů naráz, i prohození V ↔ B) dojde ke kolegovi celá, ve správném
stavu a nic se při dalších synchronizacích nevrací ani nezacyklí."""
import base64, json, shutil, urllib.request
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from conftest import N, hlavicky_aplikace
from popisky import synchronizace as Y, spravci as SP, opravy as O, server, pm, sporty
from test_19_synchronizace import FalesnyGitHub
from test_26_spravci_opravy import SKLAD, _prepni, _sync, _uloz
from test_103_navrh_zkratek import FOTBAL, HOKEJ


@pytest.fixture
def svet(monkeypatch):
    shutil.rmtree(SKLAD, ignore_errors=True)
    g = FalesnyGitHub()
    monkeypatch.setattr(Y, "_pozadavek", g)
    monkeypatch.setattr(Y.time, "sleep", lambda *_: None)
    root = Ed25519PrivateKey.generate()
    pub = base64.b64encode(root.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
    monkeypatch.setattr(SP, "hlavni_verejny", lambda: pub)
    g.pem = root.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    Y.uloz_klic("github_pat_TESTOVACI_KLIC_1234567890")
    for kdo in ("eva", "lukas"):
        N.vytvor_slozky()
        N.nastav_hodnotu("SDILENI_REPO", "kolegove/popisky-databaze")
        N.nastav_hodnotu("SDILENI_JMENO", {"lukas": "Spravce Test", "eva": "Kolega Test"}[kdo])
        if kdo != "lukas":
            _uloz(kdo)
    yield g
    Y.uloz_klic("")
    shutil.rmtree(SKLAD, ignore_errors=True)


def _api(port, d):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/api/sprava", json.dumps(d).encode(), hlavicky_aplikace())
    return json.loads(urllib.request.urlopen(req).read())


def test_31_zkratek_naraz_ke_kolegovi(svet):
    g = svet
    O.do_fronty(SP.SOUBOR_REPO, SP.zalozit_hlavniho(g.pem, "Spravce Test"))
    kluby = FOTBAL + HOKEJ
    for i, k in enumerate(kluby):
        (N.SOUPISKY / f"{k}.csv").write_text(f"{i + 1};Hrac {i:02d}\n", encoding="utf-8")
    sporty.uloz_kluby({**{k: "Fotbal" for k in FOTBAL}, **{k: "Hokej" for k in HOKEJ}})
    pm.uloz_zkratky({k: f"Q{chr(65 + i // 23)}{chr(65 + i % 23)}" for i, k in enumerate(kluby)}
                    | {"FC Baník Ostrava": "B", "FC Zbrojovka Brno": "V"})         # V ↔ B se prohodí
    _sync()
    _prepni("lukas", "eva"); _sync()
    assert pm.nacti_zkratky()["FC Baník Ostrava"] == "B"
    _prepni("eva", "lukas")
    srv, port = server.spust_server(0)
    try:
        navrh = _api(port, {"op": "zkratky_navrh", "pevne": {"FC Baník Ostrava": "V"}})["navrh"]
        nove = {x["klub"]: x["nove"] for x in navrh}
        assert nove["FC Baník Ostrava"] == "V" and nove["FC Zbrojovka Brno"] != "V"
        r = _api(port, {"op": "zkratky_hromadne", "zkratky": nove})
        assert r["zmeneno"] == 31 and r["sdileni"] == "oprava"
    finally:
        srv.shutdown()
    cil = pm.nacti_zkratky()
    assert {k: cil[k] for k in kluby} == nove
    _sync()
    opravy = [f for f in g.soubory() if f.startswith("opravy/")]
    assert len(opravy) >= 31
    _prepni("lukas", "eva"); _sync()
    assert {k: pm.nacti_zkratky()[k] for k in kluby} == nove
    _sync(); _sync()                                       # nic se nevrací, nic nového se neposílá
    assert {k: pm.nacti_zkratky()[k] for k in kluby} == nove
    assert not Y.nacti_stav().get("k_odeslani")
    _prepni("eva", "lukas"); _sync()
    assert {k: pm.nacti_zkratky()[k] for k in kluby} == nove
    assert len([f for f in g.soubory() if f.startswith("opravy/")]) == len(opravy)
