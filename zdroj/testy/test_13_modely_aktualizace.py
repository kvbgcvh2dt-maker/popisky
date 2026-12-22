"""Výměnné modely, automatické aktualizace (podpis, kontrolní součty, bezpečnost) a spouštěč s návratem."""
import base64, hashlib, importlib.util, json, os, shutil, subprocess, sys, time, zipfile
from pathlib import Path
import cv2, numpy as np, pytest
from conftest import N, DATA, KOPIE, osoba, akce, do_vstupu
from popisky import modely as M, aktualizace as A
from popisky.zpracovani import Popisovac, naucit, preindexuj
from popisky.databaze import nacti_naucene, vyrezy_osoby
from popisky.metadata import ExifTool

spec = importlib.util.spec_from_file_location("vydat", KOPIE / "program" / "nastroje" / "vydat_aktualizaci.py")
V = importlib.util.module_from_spec(spec); spec.loader.exec_module(V)
SFACE = KOPIE / "program" / "modely" / "face_recognition_sface_2021dec.onnx"


def zpracuj(a, f):
    p = Popisovac(a, hlaseni=lambda *_: None)
    try:
        return p.zpracuj(f, znovu=True)
    finally:
        p.zavri()


def model_slozka(cil, mid="arcface-test", rgb=False, engine="onnx-arcface", verze="1", soubor=True):
    """„Nový“ model: stejná síť, ale jiný vstup (BGR) = jiný prostor otisků – jako skutečně jiný model."""
    d = cil / mid; d.mkdir(parents=True, exist_ok=True)
    if soubor:
        shutil.copy(SFACE, d / "model.onnx")
    (d / "model.json").write_text(json.dumps({"id": mid, "typ": "tvare", "engine": engine, "nazev": "Test ArcFace",
        "verze": verze, "soubor": "model.onnx", "vstup": 112, "rgb": rgb,
        "prahy": {"jista_shoda": 0.5, "mozna_shoda": 0.38, "odstup": 0.06}}))
    return d


@pytest.fixture
def vydavatel(tmp_path, monkeypatch):
    klic = tmp_path / "klic.pem"
    import io, contextlib
    with contextlib.redirect_stdout(io.StringIO()) as out:
        V.prikaz_klic(type("A", (), {"soukromy": str(klic)}))
    pub = tmp_path / "klic.pub"; pub.write_text(out.getvalue().strip())
    monkeypatch.setattr(A, "KLIC", pub)
    web = tmp_path / "web"; web.mkdir()

    def vydej(program=None, modely=(), doporuceny=True):
        V.prikaz_vydat(type("A", (), {"klic": str(klic), "vystup": str(web), "program": program,
                                       "model": [str(m) for m in modely], "doporuceny": doporuceny, "poznamky": "test"}))
        return web / "manifest.json"
    vydej.web, vydej.klic, vydej.tmp = web, klic, tmp_path
    return vydej


# ------------------------------------------------------------ registr a adaptéry
def test_registr_a_vychozi_modely():
    assert M.aktivni_id("detektor") == "yunet-2023mar" and M.aktivni_id("tvare") == "sface-2021dec"
    N.nastav_hodnotu("MODEL_TVARI", "neexistuje")
    assert M.aktivni_id("tvare") == "sface-2021dec"                     # neplatná volba -> výchozí
    model_slozka(M.STAZENE, engine="neznamy-engine")
    assert not M.podporovany(M.seznam()["arcface-test"])
    N.nastav_hodnotu("MODEL_TVARI", "arcface-test")
    assert M.aktivni_id("tvare") == "sface-2021dec"                     # nepodporovaný se nepoužije


def test_obecny_onnx_adapter_je_shodny_s_vestavenym():
    model_slozka(M.STAZENE, mid="sface-onnx", rgb=True)
    from popisky.tvare import TvarovyModel
    a, b = TvarovyModel(), TvarovyModel(tvare_id="sface-onnx")
    img = cv2.imread(str(DATA / "two_people.jpg"))
    for x, y in zip(a.najdi(img), b.najdi(img)):
        assert float(x["emb"] @ y["emb"]) > 0.999


def test_vymena_modelu_prepocita_naucene_tvare():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    (N.TVARE / "Politici" / "Joe Biden").mkdir(parents=True)
    a = akce(popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", prepsat_popisek=True)
    f, = do_vstupu(DATA / "two_people.jpg")
    zpracuj(a, f)
    et = ExifTool(); et.zapis(N.HOTOVO / "test" / f.name, popisek="Na snímku zleva Barack Obama a Joe Biden."); et.zavri()
    naucit(hlaseni=lambda *_: None)
    vyr = vyrezy_osoby("joe biden", "plus")
    assert len(vyr) == 1 and vyr[0].stat().st_size < 8000              # výřez 112×112 ≈ 4 kB
    # přepnutí na jiný model
    model_slozka(M.STAZENE)
    N.nastav_hodnotu("MODEL_TVARI", "arcface-test")
    assert nacti_naucene("arcface-test") == {}
    f2, = do_vstupu(DATA / "biden.jpg")
    v = zpracuj(a, f2)                                                   # přepočet proběhne sám při startu
    assert v["jmena"] == ["Joe Biden"]
    g_novy, g_stary = nacti_naucene("arcface-test"), nacti_naucene("sface-2021dec")
    assert len(g_novy["joe biden"]["plus"]) == 1 and len(g_stary["joe biden"]["plus"]) == 1
    assert float(g_novy["joe biden"]["plus"][0] @ g_stary["joe biden"]["plus"][0]) < 0.99   # jiný prostor otisků
    f3, = do_vstupu(DATA / "obama2.jpg")
    assert zpracuj(a, f3)["jmena"] == ["Barack Obama"]                   # reference z výřezů taky
    # návrat ke starému modelu – data pro něj zůstala
    N.nastav_hodnotu("MODEL_TVARI", "sface-2021dec")
    assert zpracuj(a, f2)["jmena"] == ["Joe Biden"]


def test_sdileni_mezi_ruznymi_modely(tmp_path):
    from popisky.sdileni import export_databaze, sloucit
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    (N.TVARE / "Politici" / "Joe Biden").mkdir(parents=True)
    a = akce(popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", prepsat_popisek=True)
    f, = do_vstupu(DATA / "two_people.jpg"); zpracuj(a, f)
    et = ExifTool(); et.zapis(N.HOTOVO / "test" / f.name, popisek="Na snímku zleva Barack Obama a Joe Biden."); et.zavri()
    naucit(hlaseni=lambda *_: None)
    balik, _p = export_databaze(cil_slozka=tmp_path)
    for d in (N.TVARE, N.NAUCENE, N.MEZIPAMET):
        shutil.rmtree(d)
    N.vytvor_slozky()
    model_slozka(M.STAZENE); N.nastav_hodnotu("MODEL_TVARI", "arcface-test")     # kolega má jiný model
    r = sloucit(balik, provest=True)
    assert r["vyrezy"] == 2 and r["naucene"] == 2                           # Obama (potvrzený) + Biden (opravený)
    f2, = do_vstupu(DATA / "biden.jpg")
    assert zpracuj(a, f2)["jmena"] == ["Joe Biden"]


# ------------------------------------------------------------ aktualizace
def test_aktualizace_modelu_a_programu(vydavatel, monkeypatch):
    prog = vydavatel.tmp / "program"
    shutil.copytree(KOPIE / "program", prog, ignore=shutil.ignore_patterns("__pycache__"))
    (prog / "verze.txt").write_text("9.0.0")
    manifest = vydavatel(program=str(prog), modely=[model_slozka(vydavatel.tmp / "zdroj")])
    N.nastav_hodnotu("AKTUALIZACE_URL", str(manifest))
    s = A.zkontroluj(vynutit=True)
    assert s["chyba"] is None and s["nove"]["aplikace"]["verze"] == "9.0.0" and s["nove"]["modely"][0]["id"] == "arcface-test"
    s = A.nainstaluj_vse()
    assert s["posledni_instalace"]["modely"] == ["arcface-test"] and s["posledni_instalace"]["aplikace"] == "9.0.0"
    assert M.aktivni_id("tvare") == "arcface-test"                         # doporučený model se rovnou použije
    assert (A.NOVA / "verze.txt").read_text().strip() == "9.0.0"
    assert not (A.NOVA / ".venv").exists()
    s = A.zkontroluj(vynutit=True)
    assert s["nove"]["modely"] == [] and s["nove"]["aplikace"]["pripravena"]   # nic se nestahuje dvakrát
    assert (N.DATABAZE).exists() and N.NASTAVENI_SOUBOR.exists()          # data uživatele nedotčena


def test_podvrzeny_manifest_je_odmitnut(vydavatel):
    manifest = vydavatel(modely=[model_slozka(vydavatel.tmp / "zdroj")])
    m = json.loads(manifest.read_text()); m["modely"][0]["url"] = "https://utocnik.example/zly.zip"
    manifest.write_text(json.dumps(m))
    N.nastav_hodnotu("AKTUALIZACE_URL", str(manifest))
    s = A.nainstaluj_vse()
    assert "Podpis" in s["chyba"] and not (M.STAZENE / "arcface-test").exists()


def test_cizi_klic_je_odmitnut(vydavatel, monkeypatch, tmp_path):
    manifest = vydavatel(modely=[model_slozka(vydavatel.tmp / "zdroj")])
    jiny = tmp_path / "jiny.pem"
    import io, contextlib
    with contextlib.redirect_stdout(io.StringIO()):
        V.prikaz_klic(type("A", (), {"soukromy": str(jiny)}))
    m = json.loads(manifest.read_text()); V.podepis(m, jiny); manifest.write_text(json.dumps(m))
    N.nastav_hodnotu("AKTUALIZACE_URL", str(manifest))
    assert "Podpis" in A.zkontroluj(vynutit=True)["chyba"]


def test_poskozeny_soubor_se_neinstaluje(vydavatel):
    manifest = vydavatel(modely=[model_slozka(vydavatel.tmp / "zdroj")])
    z = next(vydavatel.web.glob("model-*.zip"))
    with open(z, "ab") as f:
        f.write(b"poskozeno")
    N.nastav_hodnotu("AKTUALIZACE_URL", str(manifest))
    s = A.nainstaluj_vse()
    assert any("kontrolní součet" in c for c in s["posledni_instalace"]["chyby"])
    assert not (M.STAZENE / "arcface-test").exists() and M.aktivni_id("tvare") == "sface-2021dec"


def test_skodlivy_balicek_modelu(vydavatel):
    zdroj = model_slozka(vydavatel.tmp / "zdroj")
    vydavatel(modely=[zdroj])
    z = next(vydavatel.web.glob("model-*.zip"))
    with zipfile.ZipFile(z, "a") as zz:
        zz.writestr("../../zlo.txt", "x")
    m = json.loads((vydavatel.web / "manifest.json").read_text()); m["modely"][0]["sha256"] = V.sha(z)
    V.podepis(m, vydavatel.klic); (vydavatel.web / "manifest.json").write_text(json.dumps(m))
    N.nastav_hodnotu("AKTUALIZACE_URL", str(vydavatel.web / "manifest.json"))
    s = A.nainstaluj_vse()
    assert any("nebezpečné" in c for c in s["posledni_instalace"]["chyby"])
    assert not (vydavatel.tmp / "zlo.txt").exists() and not (vydavatel.web.parent.parent / "zlo.txt").exists()


def test_model_pro_novejsi_program_se_nenainstaluje(vydavatel):
    manifest = vydavatel(modely=[model_slozka(vydavatel.tmp / "zdroj", engine="budouci-engine")])
    N.nastav_hodnotu("AKTUALIZACE_URL", str(manifest))
    s = A.nainstaluj_vse()
    # 2.7.1: doporučený model, který tu nepoběží, se tiše přeskočí (žádná opakovaná chyba při každé kontrole)
    assert not s["posledni_instalace"]["chyby"] and not s["posledni_instalace"]["modely"]
    assert M.aktivni_id("tvare") == "sface-2021dec"
    # ruční stažení z Nastavení ale řekne proč
    import pytest
    with pytest.raises(A.ChybaAktualizace, match="novější verzi programu"):
        A.stahni_model(s["nabidka"][0]["id"])


def test_jen_https(monkeypatch):
    N.nastav_hodnotu("AKTUALIZACE_URL", "http://example.com/manifest.json")
    assert "https" in A.zkontroluj(vynutit=True)["chyba"]


def test_automaticka_kontrola_jednou_denne(vydavatel):
    manifest = vydavatel(modely=[model_slozka(vydavatel.tmp / "zdroj")])
    assert A.automaticky() is None                                       # bez adresy nic
    N.nastav_hodnotu("AKTUALIZACE_URL", str(manifest)); N.nastav_hodnotu("AKTUALIZACE_AUTO", "ne")
    s = A.automaticky()
    assert s["nove"]["modely"] and not (M.STAZENE / "arcface-test").exists()   # jen zkontroluje
    N.nastav_hodnotu("AKTUALIZACE_AUTO", "ano")
    assert A.automaticky()["nove"]["modely"]                               # do 20 h se znovu nekontroluje
    assert not (M.STAZENE / "arcface-test").exists()
    st = A.nacti_stav(); st["posledni_kontrola"] = time.time() - 25 * 3600; A.uloz_stav(st)
    A.automaticky()
    assert (M.STAZENE / "arcface-test").exists()


def test_verze():
    assert A.novejsi("1.10.0", "1.9.9") and not A.novejsi("1.1", "1.1.0") and A.novejsi("2", "1.99")


# ------------------------------------------------------------ spouštěč (výměna programu a návrat)
def priprav_koren(tmp_path, stara_ok=True, nova=None, req_jine=False, uv_ok=True):
    k = tmp_path / "Popisky"; (k / "program").mkdir(parents=True); (k / ".prostredi" / "bin").mkdir(parents=True)
    py = k / ".prostredi" / "bin" / "python"
    py.write_text(f"#!/bin/bash\nexec {sys.executable} \"$@\"\n"); py.chmod(0o755)
    shutil.copy(KOPIE / "program" / "spoustec.sh", k / ".spoustec.sh")
    def program(d, verze, ok):
        d.mkdir(parents=True, exist_ok=True)
        (d / "verze.txt").write_text(verze); (d / "requirements.txt").write_text("numpy\n")
        (d / "app.py").write_text("import pathlib,sys\npathlib.Path(__file__).parent.parent.joinpath('bezi.txt').write_text("
                                  f"'{verze}')\nsys.exit({0 if ok else 1})\n")
    program(k / "program", "1.0.0", stara_ok)
    if nova:
        program(k / "program_nova", nova[0], nova[1])
        if req_jine:
            (k / "program_nova" / "requirements.txt").write_text("numpy\nnovy-balicek\n")
    bindir = tmp_path / "bin"; bindir.mkdir()
    (bindir / "uv").write_text(f"#!/bin/bash\nexit {0 if uv_ok else 1}\n"); (bindir / "uv").chmod(0o755)
    env = dict(os.environ, PATH=f"{bindir}:{os.environ['PATH']}", HOME=str(tmp_path))
    return k, env


def spust(k, env):
    return subprocess.run(["/bin/bash", str(k / ".spoustec.sh")], env=env, capture_output=True, timeout=60).returncode


def test_spoustec_nasadi_novou_verzi(tmp_path):
    k, env = priprav_koren(tmp_path, nova=("1.1.0", True), req_jine=True)
    assert spust(k, env) == 0
    assert (k / "program" / "verze.txt").read_text() == "1.1.0" and (k / "bezi.txt").read_text() == "1.1.0"
    assert (k / "program_stara" / "verze.txt").read_text() == "1.0.0" and not (k / "program_nova").exists()
    assert "Instaluji knihovny" in (k / ".aktualizace" / "spoustec.log").read_text()


def test_spoustec_vrati_starou_verzi_kdyz_nova_spadne(tmp_path):
    k, env = priprav_koren(tmp_path, nova=("1.1.0", False))
    assert spust(k, env) == 0
    assert (k / "program" / "verze.txt").read_text() == "1.0.0" and (k / "bezi.txt").read_text() == "1.0.0"
    assert (k / "program_vadna" / "verze.txt").read_text() == "1.1.0"
    assert "vracím předchozí" in (k / ".aktualizace" / "spoustec.log").read_text()


def test_spoustec_vrati_starou_verzi_kdyz_selzou_knihovny(tmp_path):
    k, env = priprav_koren(tmp_path, nova=("1.1.0", True), req_jine=True, uv_ok=False)
    spust(k, env)
    assert (k / "program" / "verze.txt").read_text() == "1.0.0"


def test_spoustec_bez_aktualizace(tmp_path):
    k, env = priprav_koren(tmp_path)
    assert spust(k, env) == 0 and (k / "bezi.txt").read_text() == "1.0.0" and not (k / "program_stara").exists()


def test_vydany_program_se_da_rozbalit_a_spustit(vydavatel, tmp_path):
    """Celý řetězec: vydání -> stažení -> program_nova -> spouštěč -> běží nová verze."""
    prog = tmp_path / "zdroj_programu"
    shutil.copytree(KOPIE / "program", prog, ignore=shutil.ignore_patterns("__pycache__"))
    (prog / "verze.txt").write_text("9.9.9")
    manifest = vydavatel(program=str(prog))
    N.nastav_hodnotu("AKTUALIZACE_URL", str(manifest))
    A.nainstaluj_vse()
    assert (A.NOVA / "app.py").exists() and (A.NOVA / "popisky" / "aktualizace.py").exists()
    out = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import popisky.server, popisky.zpracovani; print('ok')",
                          str(A.NOVA)], capture_output=True, text=True, timeout=60)
    assert out.stdout.strip() == "ok", out.stderr
    shutil.rmtree(A.NOVA)


def test_vychozi_adresa_je_github():
    from conftest import NASTAVENI_PUVODNI
    assert "raw.githubusercontent.com/kvbgcvh2dt-maker/popisky/main/manifest.json" in NASTAVENI_PUVODNI
    assert N.VYCHOZI["AKTUALIZACE_URL"].startswith("https://raw.githubusercontent.com/")


def test_balicek_programu_bez_velkych_modelu(vydavatel, tmp_path):
    """Nová verze se posílá bez .onnx souborů; při instalaci se převezmou z nainstalovaného programu."""
    prog = tmp_path / "zdroj"
    shutil.copytree(KOPIE / "program", prog, ignore=shutil.ignore_patterns("__pycache__"))
    (prog / "verze.txt").write_text("9.1.0")
    manifest = vydavatel(program=str(prog))
    z = next(vydavatel.web.glob("program-*.zip"))
    assert z.stat().st_size < 2_000_000 and not any(n.endswith(".onnx") for n in zipfile.ZipFile(z).namelist())
    N.nastav_hodnotu("AKTUALIZACE_URL", str(manifest))
    assert A.nainstaluj_vse()["posledni_instalace"]["aplikace"] == "9.1.0"
    for f in ("face_detection_yunet_2023mar.onnx", "face_recognition_sface_2021dec.onnx"):
        assert (A.NOVA / "modely" / f).stat().st_size == (KOPIE / "program" / "modely" / f).stat().st_size
    shutil.rmtree(A.NOVA)


# ------------------------------------------------------------ nabídka modelů a kontrolní výpočet (2.0.9)
def test_nedoporuceny_model_se_jen_nabidne_a_stahne_na_vyzadani(vydavatel):
    manifest = vydavatel(modely=[model_slozka(vydavatel.tmp / "zdroj")], doporuceny=False)
    N.nastav_hodnotu("AKTUALIZACE_URL", str(manifest))
    s = A.nainstaluj_vse()
    assert s["posledni_instalace"]["modely"] == [] and not (M.STAZENE / "arcface-test").exists()
    assert [x["id"] for x in s["nabidka"]] == ["arcface-test"] and s["nabidka"][0]["nazev"] == "Test ArcFace"
    from popisky import server
    info = server._aktualizace_info()
    assert [x["id"] for x in info["nabidka"]] == ["arcface-test"] and info["nabidka"][0]["podporovany"]
    A.stahni_model("arcface-test", hlaseni=lambda *_: None)                # tlačítko „Stáhnout a použít“
    assert M.aktivni_id("tvare") == "arcface-test"
    assert server._aktualizace_info()["nabidka"] == []                     # nainstalovaný už se nenabízí
    with pytest.raises(A.ChybaAktualizace):
        A.stahni_model("neexistuje")


def test_kontrolni_vypocet_modelu(vydavatel):
    """Model, který na tomto počítači počítá jinak než u autora (jiné OpenCV), se nepoužije."""
    d = model_slozka(vydavatel.tmp / "zdroj")
    m = dict(json.loads((d / "model.json").read_text()), slozka=str(d))
    spravny = M.Rozpoznavac(m).otisk(M.testovaci_vyrez())
    (d / "model.json").write_text(json.dumps(dict(json.loads((d / "model.json").read_text()), test_otisk=[float(x) for x in spravny])))
    assert M.podporovany(dict(json.loads((d / "model.json").read_text()), slozka=str(d)))
    spatny = model_slozka(vydavatel.tmp / "zdroj2", mid="spatny")
    (spatny / "model.json").write_text(json.dumps(dict(json.loads((spatny / "model.json").read_text()), test_otisk=[float(x) for x in -spravny])))
    manifest = vydavatel(modely=[spatny])
    N.nastav_hodnotu("AKTUALIZACE_URL", str(manifest))
    s = A.nainstaluj_vse()
    assert any("nepočítá správně" in c for c in s["posledni_instalace"]["chyby"])
    assert M.aktivni_id("tvare") == "sface-2021dec" and not (M.STAZENE / "spatny").exists()
    # i kdyby se takový model do složky dostal jinak, program ho nepoužije
    shutil.copytree(spatny, M.STAZENE / "spatny"); N.nastav_hodnotu("MODEL_TVARI", "spatny")
    assert M.aktivni_id("tvare") == "sface-2021dec"


def test_prah_shluku_patri_k_modelu():
    assert M.prahy(None)["SHLUK"] == 0.5
    assert M.prahy({"prahy": {"shluk": 0.4}})["SHLUK"] == 0.4


def test_aktualizace_nepouzivaneho_modelu_ho_nezapne(vydavatel):
    vydavatel(modely=[model_slozka(vydavatel.tmp / "zdroj")], doporuceny=False)
    N.nastav_hodnotu("AKTUALIZACE_URL", str(vydavatel.web / "manifest.json"))
    A.stahni_model("arcface-test", hlaseni=lambda *_: None)
    assert M.aktivni_id("tvare") == "arcface-test"
    N.nastav_hodnotu("MODEL_TVARI", "sface-2021dec")                      # fotograf se vrátil k SFace
    vydavatel(modely=[model_slozka(vydavatel.tmp / "zdroj2", verze="2")], doporuceny=False)
    from popisky import server
    A.zkontroluj(vynutit=True)
    assert [(x["id"], x["aktualizace"]) for x in server._aktualizace_info()["nabidka"]] == [("arcface-test", True)]
    A.stahni_model("arcface-test", hlaseni=lambda *_: None)
    assert M.seznam()["arcface-test"]["verze"] == "2" and M.aktivni_id("tvare") == "sface-2021dec"
