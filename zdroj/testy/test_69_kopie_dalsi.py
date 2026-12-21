"""Audit A4 – další situace se stejnou fotkou: jiná akce, fotka upravená v Kontrole jen klíčovými slovy,
jiný snímek se stejným názvem při kopiích do hotovo."""
import shutil
from conftest import N, DATA, osoba, akce, meta
from popisky import kontrola as K
from pomoc_a4_kopie import priprav, beh, stav, ocek


def test_6_jina_akce():
    a, orig, zid, m = priprav()
    b = akce("Zápas 2", popisek="Jiný text. [[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"],
             klicova_slova=["Hokej"])
    d = N.VSTUP / "jina"; d.mkdir()
    k = d / orig.name
    shutil.copy2(DATA / "hokej_lavicka.jpg", k)
    v = beh(b, [k])[0]
    s = stav(k)
    print("\n", v["jmena"], v["kontrola"], s)
    assert s["osoby"] == m["osoby"] and not s["kontrola"]
    assert s["popisek"].startswith("Jiný text.")
    assert "Ručně" in s["slova"]
    z = K.nacti(zid)
    print(" záznam akce:", z["akce"], "cesta:", z["cesta"])
    assert any(x["id"] == zid for x in K.seznam(akce="Zápas")), "fotka zmizela z Kontroly původní akce"


def test_jen_klicova_slova_v_kontrole():
    """Fotku program poznal celou sám; fotograf v Kontrole jen přidal klíčové slovo. Kopie z jiné složky."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"], klicova_slova=["Senát"])
    (N.VSTUP / "A").mkdir(); (N.VSTUP / "B").mkdir()
    fa, fb = N.VSTUP / "A" / "f.jpg", N.VSTUP / "B" / "f.jpg"
    shutil.copy(DATA / "two_people.jpg", fa); shutil.copy(DATA / "two_people.jpg", fb)
    v = beh(a, [fa])[0]
    assert v["jmena"] == ["Barack Obama", "Joe Biden"] and not v["kontrola"]
    K.uloz_slova(v["id"], [x for x in K.detail(v["id"])["slova"] if x != "Senát"] + ["Ručně"])
    ma = meta(fa)
    assert "Ručně" in ma["klicova_slova"] and "Senát" not in ma["klicova_slova"]
    beh(a, [fb])
    mb = meta(fb)
    print("\nA", ma["klicova_slova"], "\nB", mb["klicova_slova"])
    assert sorted(mb["klicova_slova"]) == sorted(ma["klicova_slova"])


def test_hotovo_jiny_snimek_stejne_jmeno():
    """Kopie do hotovo: dvě různé složky mají různé fotky se stejným názvem (IMG_0001 z dvou karet)."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"])
    (N.VSTUP / "A").mkdir(); (N.VSTUP / "B").mkdir()
    shutil.copy(DATA / "two_people.jpg", N.VSTUP / "A" / "IMG_0001.jpg")
    shutil.copy(DATA / "obama2.jpg", N.VSTUP / "B" / "IMG_0001.jpg")
    beh(a, [N.VSTUP / "A" / "IMG_0001.jpg"], na_miste=False)
    v = beh(a, [N.VSTUP / "B" / "IMG_0001.jpg"], na_miste=False)[0]
    print("\nB:", v)
    assert v is not None, "jiná fotka se stejným názvem se tiše přeskočila"
