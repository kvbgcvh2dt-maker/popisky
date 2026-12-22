"""2.6.0 – dodavatelský řetězec (audit B2): podpis manifestu, odmítnutí staršího manifestu, nástroj vydavatele
ověří zveřejněný manifest, zip se symlinkem / zip slip."""
import base64, importlib.util, io, json, stat, sys, zipfile
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from conftest import N
from popisky import aktualizace as A


@pytest.fixture
def klic(tmp_path, monkeypatch):
    k = Ed25519PrivateKey.generate()
    pub = base64.b64encode(k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
    (tmp_path / "pub").write_text(pub)
    monkeypatch.setattr(A, "KLIC", tmp_path / "pub")
    pem = tmp_path / "klic.pem"
    pem.write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption()))
    return k, pem


def _podepis(m, k):
    m = dict(m)
    m["podpis"] = base64.b64encode(k.sign(A.kanonicky(m))).decode()
    return m


def test_starsi_podepsany_manifest_se_odmitne(tmp_path, klic):
    """Kdo ovládne hosting, nesmí podstrčit starší (i platně podepsaný) manifest – zablokování oprav / vadný model."""
    k, _pem = klic
    novy = _podepis({"format": A.FORMAT, "verze_formatu": 1, "vydano": "2026-12-20", "sekvence": 2000, "modely": []}, k)
    stary = _podepis({"format": A.FORMAT, "verze_formatu": 1, "vydano": "2020-01-01", "sekvence": 1000,
                      "modely": [{"id": "stazeny-vadny", "typ": "tvare", "verze": "1", "url": "x.zip",
                                  "sha256": "0" * 64, "doporuceny": True}]}, k)
    (tmp_path / "n.json").write_text(json.dumps(novy)); (tmp_path / "s.json").write_text(json.dumps(stary))
    N.nastav_hodnotu("AKTUALIZACE_URL", str(tmp_path / "n.json"))
    assert A.zkontroluj(vynutit=True)["vydano"] == "2026-12-20"
    N.nastav_hodnotu("AKTUALIZACE_URL", str(tmp_path / "s.json"))
    s = A.zkontroluj(vynutit=True)
    assert s.get("chyba") and s["vydano"] == "2026-12-20" and not s["nove"].get("modely")


def _nastroj():
    spec = importlib.util.spec_from_file_location("vydat_b2", N.PROGRAM / "nastroje" / "vydat_aktualizaci.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def test_nastroj_vydavatele_odmitne_podvrzeny_manifest_z_githubu(tmp_path, klic, monkeypatch):
    """vydat --github bez lokálního manifest.json ověří podpis ZVEŘEJNĚNÉHO manifestu – podvržený model nepodepíše."""
    k, pem = klic
    V = _nastroj()
    zly = {"format": "popisky-aktualizace", "modely": [{"id": "zly-model", "typ": "tvare", "verze": "9",
                                                        "url": "https://utocnik.example/zly.zip",
                                                        "sha256": "a" * 64, "doporuceny": True}],
           "podpis": "neplatny"}

    class Odp(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): return False
    import urllib.request
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **kw: Odp(json.dumps(zly).encode()))
    md = tmp_path / "model"; md.mkdir()
    (md / "model.json").write_text(json.dumps({"id": "dobry", "typ": "detektor", "engine": "opencv-yunet",
                                               "soubor": "m.onnx", "verze": "1"}))
    (md / "m.onnx").write_bytes(b"x")
    vystup = tmp_path / "web"
    monkeypatch.setattr(sys, "argv", ["v", "vydat", "--klic", str(pem), "--vystup", str(vystup),
                                      "--model", str(md), "--github", "ucet/popisky"])
    import argparse
    a = argparse.Namespace(klic=str(pem), vystup=str(vystup), program=None, model=[str(md)], doporuceny=False,
                           poznamky="", poznamky_soubor=None, github="ucet/popisky")
    with pytest.raises(SystemExit):
        V.prikaz_vydat(a)
    assert not (vystup / "manifest.json").exists()


def test_symlink_v_zipu_aktualizace_se_rozbali_jako_obycejny_soubor(tmp_path):
    z = tmp_path / "s.zip"
    with zipfile.ZipFile(z, "w") as zf:
        i = zipfile.ZipInfo("odkaz")
        i.external_attr = (stat.S_IFLNK | 0o777) << 16
        zf.writestr(i, "/etc/passwd")
        zf.writestr("a/../../b", "x") if False else None
    A._bezpecne_rozbal(z, tmp_path / "ven")
    p = tmp_path / "ven" / "odkaz"
    assert p.exists() and not p.is_symlink() and p.read_text() == "/etc/passwd"


@pytest.mark.parametrize("jmeno", ["../x", "/abs", "a\\..\\b", "a/../../x"])
def test_zip_slip_v_aktualizaci(tmp_path, jmeno):
    z = tmp_path / "s.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr(jmeno, "x")
    with pytest.raises(A.ChybaAktualizace):
        A._bezpecne_rozbal(z, tmp_path / "ven")


def test_podpis_nelze_obejit_typy(klic):
    k, _ = klic
    m = _podepis({"format": A.FORMAT, "vydano": "2026-12-20", "modely": []}, k)
    for zle in ({**m, "podpis": None}, {**m, "podpis": ["x"]}, {**m, "podpis": 5}, {**m, "vydano": "2026-12-21"}):
        with pytest.raises(A.ChybaAktualizace):
            A.over_podpis(zle)
