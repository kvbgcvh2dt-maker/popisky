import json, shutil
from conftest import N, DATA, osoba, akce, do_vstupu, meta
from popisky import modely as M, kontrola as K, aktualizace as A
from popisky.zpracovani import Popisovac, preindexuj

def zpr(a, f):
    p = Popisovac(a, hlaseni=lambda *_: None); 
    try: return p.zpracuj(f)
    finally: p.zavri()

def test_prepnuti_modelu_s_kontrolou():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Politika", popisek="%JMENA%", skupiny=["Politici"])
    f1, = do_vstupu(DATA / "two_people.jpg")
    v1 = zpr(a, f1)                                    # SFace
    assert v1["kontrola"]
    d = M.STAZENE / "edgeface-s"; d.mkdir(parents=True)
    shutil.copy("/tmp/modely/edgeface_s_gamma_05.onnx", d / "m.onnx")
    (d / "model.json").write_text(json.dumps({"id": "edgeface-s", "typ": "tvare", "engine": "onnx-arcface", "nazev": "EdgeFace", "verze": "1",
        "soubor": "m.onnx", "dim": 512, "vstup": 112, "mean": [127.5]*3, "scale": 1/127.5, "rgb": True}))
    N.nastav_hodnotu("MODEL_TVARI", "edgeface-s"); preindexuj(hlaseni=None)
    assert M.aktivni_id("tvare") == "edgeface-s"
    f2, = do_vstupu(DATA / "obama2.jpg")
    v2 = zpr(a, f2)
    print("obama2:", v2["jmena"])
    # Kontrola starého záznamu (SFace otisky) po přepnutí na EdgeFace
    det = K.detail(v1["id"])
    nez = [s for s in det["subjekty"] if s["hlavni"] and not s.get("osoba")]
    print("subjekty:", [(s.get("osoba"), s["hlavni"]) for s in det["subjekty"]])
    import traceback
    try:
        r = K.uloz(v1["id"], [{"i": nez[0]["i"], "co": "nova", "jmeno": "Joe Biden", "data": {"skupina": "Politici"}}])
        print("R:", {k: r[k] for k in r if k in ("jmena","popisek","problemy","chyba")})
    except Exception:
        traceback.print_exc()
    print("OSOBY", meta(K.cesta_fotky(K.nacti(v1["id"])))["osoby"])
    # učení z hotových fotek
    from popisky import uceni
