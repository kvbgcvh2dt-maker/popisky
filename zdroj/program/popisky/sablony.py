"""Moje šablony popisků (2.3.0): fotograf si uloží svůj standardní popisek (autor, práva, místo, klíčová slova,
text…) a při dalším focení ho jedním klikem použije – bez importu z Photo Mechanicu.

Uloženo lokálně v akce/sablony/<název>.json (nesdílí se s kolegy). Jednu šablonu lze označit jako výchozí –
podle ní se předvyplní každý nový popisek (má přednost před „Můj výchozí popisek“ z Nastavení)."""
import json
from . import nastaveni as N

MAX_SABLON = 200
MAX_VELIKOST = 200_000
_ZAKAZANE = '/\\:*?"<>|'


def _slozka():
    return N.AKCE / "sablony"


def cisty_nazev(nazev):
    n = "".join(c for c in str(nazev or "").strip() if c not in _ZAKAZANE and c >= " ").strip().strip(".")
    return n[:80]


def _vychozi_soubor():
    return _slozka() / ".vychozi"


def vychozi():
    try:
        n = _vychozi_soubor().read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    return n if (_slozka() / f"{n}.json").exists() else ""


def seznam():
    if not _slozka().exists():
        return []
    v = vychozi()
    return [{"nazev": p.stem, "vychozi": p.stem == v}
            for p in sorted(_slozka().glob("*.json"), key=lambda p: p.stem.lower()) if not p.name.startswith(".")]


def nacti(nazev):
    n = cisty_nazev(nazev)
    if not n:
        return None
    try:
        d = json.loads((_slozka() / f"{n}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) else None


def uloz(nazev, data, jako_vychozi=None):
    n = cisty_nazev(nazev)
    if not n:
        raise ValueError("Zadej název šablony.")
    if not isinstance(data, dict):
        raise ValueError("Neplatná šablona.")
    data = {k: v for k, v in data.items() if k != "nazev"}
    text = json.dumps(data, ensure_ascii=False, indent=1)
    if len(text.encode("utf-8")) > MAX_VELIKOST:
        raise ValueError("Šablona je příliš velká.")
    s = _slozka()
    s.mkdir(parents=True, exist_ok=True)
    cil = s / f"{n}.json"
    if not cil.exists() and len(list(s.glob("*.json"))) >= MAX_SABLON:
        raise ValueError("Šablon je už moc – nějaké smaž.")
    tmp = cil.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(cil)
    if jako_vychozi is True:
        nastav_vychozi(n)
    elif jako_vychozi is False and vychozi() == n:
        nastav_vychozi("")
    return n


def nastav_vychozi(nazev):
    n = cisty_nazev(nazev)
    s = _slozka()
    s.mkdir(parents=True, exist_ok=True)
    if n and not (s / f"{n}.json").exists():
        raise ValueError("Šablona neexistuje.")
    _vychozi_soubor().write_text(n, encoding="utf-8")


def smaz(nazev):
    n = cisty_nazev(nazev)
    p = _slozka() / f"{n}.json"
    if n and p.exists():
        p.unlink()
    if vychozi() == "" and _vychozi_soubor().exists():
        try:
            if _vychozi_soubor().read_text(encoding="utf-8").strip() == n:
                _vychozi_soubor().write_text("", encoding="utf-8")
        except OSError:
            pass


def _koncept_soubor():
    return N.KOREN / ".aktualizace" / "koncept.json"       # = server.KONCEPT (rozpracovaný popisek)


def _prepis_data(data, pole, stary, novy):
    """V datech šablony / konceptu přepíše název klubu (pole 'tymy') nebo skupiny (pole 'skupiny'). True = změna."""
    from .nastaveni import normalizuj
    if not isinstance(data, dict) or not isinstance(data.get(pole), list):
        return False
    st = normalizuj(stary)
    if pole == "tymy":
        vys, videno, zmena = [], set(), False
        for t in data["tymy"]:
            if isinstance(t, dict) and isinstance(t.get("klub"), str) and normalizuj(t["klub"]) == st:
                t = {**t, "klub": novy}
                zmena = True
            k = t.get("klub") if isinstance(t, dict) else None
            if k is not None and k in videno:          # sloučení dvou týmů akce do jednoho klubu – jen jednou
                zmena = True
                continue
            videno.add(k)
            vys.append(t)
    else:
        vys, zmena = [], False
        for s in data["skupiny"]:
            if isinstance(s, str) and normalizuj(s) == st:
                s, zmena = novy, True
            if s not in vys:
                vys.append(s)
    if zmena:
        data[pole] = vys
    return zmena


def odeber_nazev(pole, nazev):
    """Audit 7 P: smazaný klub ('tymy') zmizí i z mých šablon a z rozpracovaného popisku."""
    from .nastaveni import normalizuj
    if not nazev:
        return

    def odeber(data):
        if not isinstance(data, dict) or not isinstance(data.get(pole), list):
            return False
        zbyle = [x for x in data[pole] if not (normalizuj((x.get("klub") if isinstance(x, dict) else x) or "") == normalizuj(nazev))]
        if len(zbyle) == len(data[pole]):
            return False
        data[pole] = zbyle
        return True
    s = _slozka()
    for p in sorted(s.glob("*.json")) if s.exists() else []:
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            if odeber(d):
                N.zapis_atomicky(p, json.dumps(d, ensure_ascii=False, indent=1))
        except (OSError, ValueError):
            pass
    k = _koncept_soubor()
    try:
        d = json.loads(k.read_text(encoding="utf-8"))
        if isinstance(d, dict) and odeber(d.get("data")):
            N.zapis_atomicky(k, json.dumps(d, ensure_ascii=False))
    except (OSError, ValueError):
        pass


def prepis_nazev(pole, stary, novy):
    """Přejmenovaný / sloučený klub ('tymy') nebo skupina ('skupiny') – i v mých šablonách a v rozpracovaném
    popisku (jinak by se po použití šablony vrátil starý název, který už v databázi není)."""
    if not stary or not novy or stary == novy:
        return
    s = _slozka()
    for p in sorted(s.glob("*.json")) if s.exists() else []:
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            if _prepis_data(d, pole, stary, novy):
                N.zapis_atomicky(p, json.dumps(d, ensure_ascii=False, indent=1))
        except (OSError, ValueError):
            pass
    k = _koncept_soubor()
    try:
        d = json.loads(k.read_text(encoding="utf-8"))
        if isinstance(d, dict) and _prepis_data(d.get("data"), pole, stary, novy):
            N.zapis_atomicky(k, json.dumps(d, ensure_ascii=False))
    except (OSError, ValueError):
        pass
