"""Nálezy z Macu pro správu z mobilu (2.9.2).

Mobil dřív hledal chyby sám, jen podle jmen – ukazoval proto i to, co správce na Macu dávno označil za
v pořádku. Mac správce s propojeným mobilem teď po synchronizaci uloží své hotové nálezy (Možné duplicity podle
tváří a Kvalita databáze, i skryté) do SOUKROMÉHO sdíleného repozitáře: nalezy/<jméno>.json.
Soubor je podepsaný párovacím klíčem (HMAC), takže mobil pozná nálezy svého Macu a podvržené nepoužije.
Osoby, které si fotograf nepřeje sdílet, v něm nejsou – mobil dostane jen jejich počet.
Mobil zpátky posílá pokyn „nalez“ (je to v pořádku / vrátit / jsou to různí lidé…), viz proved().
Pro nástroje správy v mobilu jsou v nálezech i Zdraví databáze, Kluby a soupisky, opakované záměny a podezřelé
fotky tváří. Zmenšené fotky jsou zvlášť (nalezy/fotky/<jméno>.json), aby se kvůli nim nepřepisoval velký soubor.
"""
import base64
import json
import time

from . import nastaveni as N
from .i18n import _

SLOZKA = "nalezy/"
FORMAT = 1
INTERVAL = 6 * 3600                      # beze změny se soubor obnoví jednou za 6 hodin (mobil ukazuje, jak je starý)
# pokyny z mobilu a jejich povinná textová pole
AKCE = {"v_poradku": ("klic",), "vratit": ("klic",), "ruzni": ("a", "b"),
        "foto_proverit": (), "foto_ok": ("klic",), "foto_vratit": ("klic",), "foto_smazat": ("klic",),
        "zamena_skryt": ("a", "b"), "hrac": ("jmeno", "klub", "cislo")}
MAX_FOTEK = 40                           # kolik podezřelých fotek mobil dostane (nejzávažnější první)
STRANA_FOTKY = 200                       # delší strana zmenšené fotky v bodech


def sestav():
    """Nálezy Macu v podobě pro mobil (bez času)."""
    from . import kvalita as KV
    from .databaze import Databaze
    from .duplicity import najdi
    from .synchronizace import _verze, nacti_stav, nesdilet
    tajne = {N.normalizuj(x) for x in nesdilet()}
    jen_mac = 0

    def smi(*jmena):
        return not any(N.normalizuj(j) in tajne for j in jmena)

    def jmena_nalezu(x):                                # kluby u „stejná zkratka“ nejsou osoby
        return [] if x["typ"] == "stejna_zkratka" else x["jmeno"].split(" · ") + [x["jmeno"]]
    dupl = []
    for x in najdi():
        if smi(x["a"], x["b"]):
            dupl.append(x)
        else:
            jen_mac += 1
    kv = KV.kontrola()
    nalezy = [x for x in kv["nalezy"] if smi(*jmena_nalezu(x))]
    jen_mac += len(kv["nalezy"]) - len(nalezy)
    skryte = [x for x in kv["skryte"] if smi(*jmena_nalezu(x))]
    zkrat = lambda s: [{**x, "klic": x["klic"][:200]} for x in s]
    stav = nacti_stav()
    osoby = Databaze().osoby
    ruzni = [[osoby[a].jmeno, osoby[b].jmeno] for a, b in stav.get("nejsou_duplicity", [])
             if a in osoby and b in osoby and smi(a, b)]
    return {"format": FORMAT, "verze": _verze(), "zapis": True, "duplicity": dupl, "kvalita": zkrat(nalezy),
            "kvalita_celkem": kv["celkem"] - (len(kv["nalezy"]) - len(nalezy)), "skryte": zkrat(skryte),
            "ruzni": ruzni, "jen_mac": jen_mac, "vyrizene": stav.get("mobil_vyrizene", [])[-200:],
            "chyby": {i: _bez_tajnych(t, tajne) for i, t in stav.get("mobil_chyby", {}).items()},
            **_nastroje(osoby, smi)}


def _bez_tajnych(text, tajne):
    """Hláška (např. „číslo už má …“) nesmí prozradit osobu, kterou fotograf nesdílí."""
    n = N.normalizuj(text)
    return _("Podrobnosti uvidíš v Popiscích na Macu.") if any(t and t in n for t in tajne) else text


def _nastroje(osoby, smi):
    """Zdraví databáze, kluby se soupiskami, opakované záměny a podezřelé fotky – co ukazuje Správa na Macu."""
    from . import podezrele as PZ
    from . import zdravi as ZD
    from .pm import nacti_zkratky
    zdr = ZD.prehled()
    kl, zkratky = ZD.kluby(s_hraci=True), nacti_zkratky()
    kluby = [{"nazev": k["nazev"], "sport": k["sport"], "zkratka": str(zkratky.get(k["nazev"]) or ""),
              "zmeneno": time.strftime("%Y-%m-%d", time.localtime(k["zmeneno"])) if k["zmeneno"] else "",
              "hotovo": k["hotovo"], "hracu": k["hracu"],
              "hraci": [[h["jmeno"], h["cislo"], h["tvari"]] for h in k["hraci"] if smi(h["jmeno"])],
              # číslo nesdíleného hráče: mobil ví, že je obsazené, ale ne kým
              "obsazeno": [h["cislo"] for h in k["hraci"] if h["cislo"] and not smi(h["jmeno"])]} for k in kl["kluby"]]
    dv = lambda s: [{**x, "klic": x["klic"][:200]} for x in s]                                      # noqa: E731
    foto = PZ.posledni()
    return {"zdravi": {"skore": zdr["skore"], "osob": zdr["osob"], "bez_zavady": zdr["bez_zavady"],
                       "ukoly": [{"typ": x["typ"], "pocet": x["pocet"]} for x in zdr["ukoly"]]},      # bez jmen
            "kluby": kluby, "dost": kl["dost"], "dvojnici": dv(kl["dvojnici"]), "dvojnici_skryte": dv(kl["skryte"]),
            "zameny": [{"a": osoby[a].jmeno, "b": osoby[b].jmeno, "pocet": n} for a, b, n in ZD._zameny(osoby) if smi(a, b)][:50],
            "foto": {"stav": "bezi" if foto["bezi"] else "neprovereno" if foto["nalezy"] is None else "hotovo",
                     "kdy": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(foto["cas"])) if foto["cas"] else "",
                     "nalezy": [{k: x.get(k) for k in ("klic", "typ", "jmeno", "klub", "duvody", "fotek")}
                                for x in foto["nalezy"] or [] if smi(x["jmeno"])]}}


def _zmensene(nalezy):
    """{klíč: malý JPEG v base64} pro prvních MAX_FOTEK podezřelých fotek."""
    import cv2
    from .databaze import Databaze
    from .podezrele import soubor_nalezu
    out, osoby = {}, Databaze().osoby if nalezy else {}
    for x in nalezy[:MAX_FOTEK]:
        p = soubor_nalezu(x["klic"], osoby)
        img = cv2.imread(str(p), cv2.IMREAD_COLOR) if p else None
        if img is None:
            continue
        m = STRANA_FOTKY / max(img.shape[:2])
        if m < 1:
            img = cv2.resize(img, None, fx=m, fy=m, interpolation=cv2.INTER_AREA)
        ok, b = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 72])
        if ok:
            out[x["klic"]] = base64.b64encode(b.tobytes()).decode()
    return out


def zapis(repo, vetev, jmeno, soubory):
    """Po synchronizaci: nahraje nálezy, když se změnily, v repozitáři chybí / jsou jiné, nebo jsou starší 6 hodin.
    Bez propojeného mobilu (nebo když už nejsem správce) svůj dřívější soubor smaže. soubory = strom repozitáře."""
    from . import mobil as M
    from . import spravci as SP
    from . import synchronizace as Y
    pred = Y.nacti_stav().get("nalezy_mobil")
    pred = pred if isinstance(pred, dict) else {}
    cesta = f"{SLOZKA}{Y.cisty_clen(jmeno)}.json"
    cesta_fotek = f"{SLOZKA}fotky/{Y.cisty_clen(jmeno)}.json"
    if not (SP.jsem_spravce() and M.propojeno()):
        if pred.get("cesta"):
            Y.zapis_do_repa(repo, vetev, {c: None for c in (pred["cesta"], pred.get("fotky")) if c}, f"Popisky: nálezy – {jmeno}")
            _uloz(None)
        return False
    d = sestav()
    otisk = M.podpis(json.dumps(d, sort_keys=True, ensure_ascii=False))    # nové propojení = jiný otisk
    v_repu = lambda c: (soubory.get(c) or {}).get("sha")                                           # noqa: E731
    klice = [x["klic"] for x in d["foto"]["nalezy"][:MAX_FOTEK]]
    otisk_fotek = M.podpis(json.dumps(klice, ensure_ascii=False)) if klice else ""
    fotky_ok = (pred.get("fotky") == cesta_fotek and pred.get("otisk_fotek") == otisk_fotek
                and v_repu(cesta_fotek) == pred.get("sha_fotek")) if klice else not pred.get("fotky")
    if pred.get("otisk") == otisk and pred.get("cesta") == cesta and v_repu(cesta) and v_repu(cesta) == pred.get("sha") \
            and fotky_ok and N.uplynulo(pred.get("cas", 0)) < INTERVAL:
        return False
    d["kdy"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    obsah = json.dumps(d, ensure_ascii=False, separators=(",", ":"))
    data = {cesta: json.dumps({"obsah": obsah, "hmac": M.podpis(obsah)}, ensure_ascii=False).encode("utf-8")}
    if pred.get("cesta") and pred["cesta"] != cesta:    # změněné jméno pro sdílení: starý soubor pryč
        data[pred["cesta"]] = None
    if pred.get("fotky") and (not klice or pred["fotky"] != cesta_fotek):
        data[pred["fotky"]] = None
    if klice and not fotky_ok:
        obsah = json.dumps(_zmensene(d["foto"]["nalezy"]), ensure_ascii=False, separators=(",", ":"))
        data[cesta_fotek] = json.dumps({"obsah": obsah, "hmac": M.podpis(obsah)}, ensure_ascii=False).encode("utf-8")
    bloby = Y.zapis_do_repa(repo, vetev, data, f"Popisky: nálezy – {jmeno}") or {}
    _uloz({"otisk": otisk, "cesta": cesta, "sha": bloby.get(cesta, ""), "cas": time.time(),
           **({"fotky": cesta_fotek, "otisk_fotek": otisk_fotek,
               "sha_fotek": pred.get("sha_fotek") if fotky_ok else bloby.get(cesta_fotek, "")} if klice else {})})
    return True


def _uloz(zaznam):
    from . import synchronizace as Y
    with Y.STAV_ZAMEK:
        s = Y.nacti_stav()
        if zaznam is None:
            s.pop("nalezy_mobil", None)
        else:
            s["nalezy_mobil"] = zaznam
        Y._uloz_stav(s)


def platny(z_mobilu):
    """Pokyn z mobilu: {akce, …povinná textová pole podle AKCE}."""
    d = z_mobilu.get("data") if isinstance(z_mobilu, dict) else None
    if not isinstance(d, dict) or z_mobilu.get("typ") != "nalez" or not isinstance(d.get("akce"), str) or d["akce"] not in AKCE:
        return False
    if not all(isinstance(d.get(k), str) and 0 < len(d[k]) <= (300 if d["akce"].startswith("foto_") else 200) for k in AKCE[d["akce"]]):
        return False
    return d["akce"] != "hrac" or (d["cislo"].isascii() and d["cislo"].isdigit() and len(d["cislo"]) <= 4)


def proved(z_mobilu, hlaseni):
    """Provede pokyn (každý jen jednou) – stejně, jako by správce klikl v okně na Macu.
    Co provést nejde (číslo dresu už někdo má…), se mobil dozví při další synchronizaci („chyby“)."""
    from . import opravy as O
    from . import synchronizace as Y
    from .sprava import Chyba
    if z_mobilu["id"] not in Y.nacti_stav().get("mobil_vyrizene", []):
        chyba = ""
        try:
            hlaseni(_proved(z_mobilu["data"]))
        except (Chyba, ValueError) as ex:
            chyba = str(ex)[:300]
            hlaseni(_("Pokyn z mobilu se nepodařilo provést: {e}", e=chyba))
        with Y.STAV_ZAMEK:
            s = Y.nacti_stav()
            s["mobil_vyrizene"] = (s.get("mobil_vyrizene", []) + [z_mobilu["id"]])[-500:]
            if chyba:
                s["mobil_chyby"] = dict(list(s.get("mobil_chyby", {}).items())[-49:] + [(z_mobilu["id"], chyba)])
            Y._uloz_stav(s)
    O.do_fronty(f"navrhy/{z_mobilu['id']}.json", None)


def _proved(d):
    """Vrací větu do průběhu synchronizace."""
    akce = d["akce"]
    if akce == "ruzni":
        from .duplicity import nejsou_stejni
        nejsou_stejni(d["a"], d["b"])
        return _("Z mobilu: {a} a {b} jsou různí lidé.", a=d["a"], b=d["b"])
    if akce == "zamena_skryt":
        from . import zameny
        zameny.skryj(d["a"], d["b"])
        return _("Z mobilu skryta záměna: {a} × {b}", a=d["a"], b=d["b"])
    if akce == "hrac":
        _hrac(d["jmeno"], d["klub"], d["cislo"])
        return _("Z mobilu: {o} má v klubu {k} číslo {c}.", o=d["jmeno"], k=d["klub"], c=d["cislo"])
    if akce.startswith("foto_"):
        from . import podezrele as PZ
        if akce == "foto_proverit":
            PZ.spust()                                  # běží na pozadí, výsledek odejde při další synchronizaci
            return _("Z mobilu spuštěno prověření fotek tváří.")
        if akce == "foto_smazat":
            j = PZ.smaz(d["klic"])
            if not j:
                raise ValueError(_("Fotka už v databázi není."))
            return _("Z mobilu smazána fotka tváře: {o}", o=j)
        (PZ.oznac_v_poradku if akce == "foto_ok" else PZ.vrat)(d["klic"])
    else:
        from . import kvalita as KV
        (KV.v_poradku if akce == "v_poradku" else KV.vrat)(d["klic"])
    popis = d["klic"].split("|", 1)[-1].replace("|", " · ")
    return _("Z mobilu označeno jako v pořádku: {p}", p=popis) if akce in ("v_poradku", "foto_ok") \
        else _("Z mobilu vráceno mezi nálezy: {p}", p=popis)


def _hrac(jmeno, klub, cislo):
    """Klub a číslo dresu hráče – totéž co uložení v okně osoby (změna klubu = přestup, změna čísla = oprava „dres“)."""
    from . import nove
    from . import opravy as O
    from . import sprava as S
    from .kody import oznac_mistni
    udaje, dresy = O.snimek_udaju([jmeno]), O.snimek_dresu([jmeno])
    if not S._najdi_klub(klub):
        raise ValueError(_("Klub {k} neexistuje – nejdřív ho vytvoř.", k=klub))
    S.uloz_osobu(jmeno, {"klub": klub, "cislo": cislo}, cast=["klub", "cislo"])
    oznac_mistni(S._najdi_klub(klub), [jmeno])
    nove.hotovo(jmeno, jmeno)
    O.zaznamenej_upravy(udaje)
    O.zaznamenej_dresy(dresy, O.snimek_dresu([jmeno]))
