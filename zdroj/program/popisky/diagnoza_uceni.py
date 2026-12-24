"""„Proč ho program nepozná?“ – rozbor učení u jednoho člověka na skutečných datech.

Projde všechny fotky (záznamy), kde je člověk určený, a pro každou jeho tvář spočítá, jak by ji program
poznal TEĎ (s dnešními fotkami tváře a naučenými tvářemi) – bez fotky tváře, která vznikla z téže fotky
(jinak by se poznal „sám se sebou“). U nepoznaných řekne proč: podobnost pod prahem, jen návrh, člověk
mimo skupiny akce (přísnější práh), podobný jiný člověk, zapamatovaný omyl. Navíc spočítá, z kolika
přiřazení se program opravdu naučil a proč z ostatních ne."""
from collections import Counter

import numpy as np

from . import nastaveni as N
from .databaze import Databaze, nacti_naucene, vyrezy_osoby
from .i18n import _
from .nastaveni import normalizuj

STEJNA_FOTKA = 0.97          # podobnost, nad kterou jde o tutéž tvář (fotka tváře vznikla z této fotky)
MAX_REFERENCI = 30           # kontrola.uloz víc fotek tváře k člověku nepřidává


def _sk(sims):
    """Stejné skóre jako tvare.podobnost (nejlepší / průměr 2–3 nejlepších)."""
    if len(sims) == 0:
        return -1.0
    s = np.sort(sims)
    k = 1 if len(s) < 4 else (2 if len(s) < 8 else 3)
    return float(np.mean(s[-k:]))


def _v_akci(akce_nazev, osoba, cache):
    if akce_nazev not in cache:
        p = N.AKCE / f"{akce_nazev}.txt"
        try:
            a = N.nacti_akci(p) if p.exists() else None
        except Exception:
            a = None
        if a is None:
            cache[akce_nazev] = None
        else:
            skup = {normalizuj(s) for s in a.skupiny}
            vse = bool(skup & {"vse", "vše", "vsechny", "všechny", "*"})
            from .kody import klic_nazvu
            cache[akce_nazev] = (vse, skup, {klic_nazvu(t) for t, _b in a.tymy})
    c = cache[akce_nazev]
    if c is None:
        return True
    vse, skup, tymy = c
    # tým akce může být zapsaný jinak („FC Domaci Klub“) – rozpoznávání ho najde přes najdi_klub (audit 7 L)
    from .kody import klic_nazvu
    return vse or normalizuj(osoba.skupina or "") in skup or bool(osoba.klub and klic_nazvu(osoba.klub) in tymy)


def _otisky_souboru(o, model):
    """[(název souboru, otisk)] fotek tváře člověka z mezipaměti otisků (spočítá ji reference_embeddingy)."""
    from .databaze import CACHE_SOUBOR, _ZAROVNANI, _nacti_npz
    try:
        meta, pole = _nacti_npz(CACHE_SOUBOR)
        cache = {klic: (pole["emb"][idx] if idx >= 0 else None) for klic, _p, idx in meta}
    except Exception:
        return []
    out = []
    for f in o.reference:
        try:
            st = f.stat()
        except OSError:
            continue
        e = cache.get(f"{model.id}|z{_ZAROVNANI}|{f}|{st.st_mtime_ns}|{st.st_size}")
        if e is not None:
            e = np.asarray(e, np.float32)
            out.append((f.name, e / (np.linalg.norm(e) or 1.0)))
    return out


def rozbor(jmeno, model=None):
    from .kontrola import _zaznamy_s_cache
    from .tvare import TvarovyModel
    from .zpracovani import emb_dekod
    db = Databaze()
    o = db.osoba(jmeno)
    if not o:
        return {"chyba": _("Osobu {o} jsem v databázi nenašel.", o=jmeno)}
    k = normalizuj(o.jmeno)
    model = model or TvarovyModel()
    n = N.nacti_nastaveni()
    expl = N.nastaveni_explicitni()
    prahy = {x: (n[x] if x in expl else model.prahy.get(x, n[x])) for x in ("JISTA_SHODA", "MOZNA_SHODA", "ODSTUP")}
    navic = float(n.get("NAVIC_MIMO_AKCI", 0.06))
    ref, _p = db.reference_embeddingy(model, lambda *_a: None)
    nau = nacti_naucene()
    galerie, minus = {}, {}
    for kk in db.osoby:
        casti = []
        if kk in ref and len(ref[kk]):
            casti.append(np.asarray(ref[kk], np.float32))
        pl = (nau.get(kk) or {}).get("plus") or []
        if pl:
            casti.append(np.stack([np.asarray(x, np.float32) for x in pl]))
        if casti:
            g = np.concatenate(casti)
            dobre = [i for i in range(len(g)) if not model.je_sum(g[i])]
            if dobre:
                galerie[kk] = g[dobre]
        mi = (nau.get(kk) or {}).get("minus") or []
        if mi:
            minus[kk] = np.stack([np.asarray(x, np.float32) for x in mi])
    dim = next((g.shape[1] for g in galerie.values()), None)
    # jeho fotky tváře po souborech – fotka tváře vzniklá z téže fotky se při zkoušce nepočítá
    vlastni_f = _otisky_souboru(o, model)
    plus_k = [np.asarray(x, np.float32) for x in ((nau.get(k) or {}).get("plus") or [])]

    fotky_tvare = len(o.reference)
    z_kontroly = sum(1 for f in o.reference if f.name.startswith("kontrola-"))
    slabe = 0
    if k in ref and len(ref[k]):
        slabe = sum(1 for e in np.asarray(ref[k], np.float32) if model.je_sum(e))
    naucenych = len(vyrezy_osoby(k, "plus"))
    omylu = len(vyrezy_osoby(k, "minus"))

    prirazeni, neuceno = 0, Counter()
    vysledky = Counter()
    souperi = Counter()
    akce_cache = {}
    priklady = []
    for pth, z in list(_zaznamy_s_cache()):
        zid = str(z.get("id") or getattr(pth, "stem", None) or str(pth).rsplit("/", 1)[-1].rsplit(".", 1)[0])
        for s in z.get("subjekty", []):
            if s.get("osoba") != k or not s.get("tvar", True):
                continue
            if s.get("rucne"):
                prirazeni += 1
                if s.get("neuceno"):
                    neuceno[s["neuceno"]] += 1
            e = emb_dekod(s.get("e", s.get("emb")))
            if e is None or dim is None or len(e) != dim:
                continue
            e = e / (np.linalg.norm(e) or 1.0)
            if model.je_sum(e):
                vysledky["sum"] += 1
                continue
            stejne = f"kontrola-{zid[:8]}-"
            casti = [em for nazev, em in vlastni_f if not nazev.startswith(stejne) and not model.je_sum(em)] + \
                [x for x in plus_k if not model.je_sum(x)]
            vlastni = np.stack(casti) @ e if casti else np.array([])
            vlastni = vlastni[vlastni < STEJNA_FOTKA]
            s1 = _sk(vlastni)
            jini = sorted(((_sk(gg @ e), kk) for kk, gg in galerie.items() if kk != k), reverse=True)
            s2, k2 = jini[0] if jini else (-1.0, None)
            mimo = 0.0 if _v_akci(z.get("akce", ""), o, akce_cache) else navic
            # přísnější práh malé tváře / davu / slabého nálezu – stejně jako rozpoznávání (audit 7 L)
            try:
                pp = max(0.0, float(s.get("pp", 0.0) or 0.0))
            except (TypeError, ValueError):
                pp = 0.0
            if k in minus and float(np.max(minus[k] @ e)) > s1:
                duvod = "omyl"
            elif s2 > s1:
                duvod = "jiny"
                souperi[k2] += 1
            elif s1 >= prahy["JISTA_SHODA"] + mimo + pp and s1 - s2 >= prahy["ODSTUP"]:
                duvod = "pozna"
            elif mimo and s1 >= prahy["JISTA_SHODA"] + pp and s1 - s2 >= prahy["ODSTUP"]:
                duvod = "mimo_akci"
            elif s1 >= prahy["JISTA_SHODA"] + mimo + pp and s1 - s2 < prahy["ODSTUP"]:
                duvod = "podobny"
                souperi[k2] += 1
            elif s1 >= prahy["MOZNA_SHODA"] + mimo + pp:
                duvod = "mozna"
            else:
                duvod = "pod_prahem"
            vysledky[duvod] += 1
            if len(priklady) < 400:
                priklady.append(round(s1, 3))

    celkem = sum(v for kk, v in vysledky.items() if kk != "sum")
    rady = []
    if fotky_tvare + naucenych == 0:
        rady.append(_("Nemá žádnou fotku tváře – program nemá podle čeho ho poznat."))
    if prirazeni and sum(neuceno.values()) >= max(2, prirazeni // 2):
        rady.append(_("Z většiny přiřazení se program neučil (tvář z boku, malá, nepodobná jeho fotkám nebo „Jen zapsat jméno“)."))
    if fotky_tvare >= MAX_REFERENCI:
        rady.append(_("Má už {n} fotek tváře – víc jich Kontrola nepřidává. Nepovedené fotky v Databázi smaž, ať je místo pro lepší.", n=fotky_tvare))
    if vysledky["mimo_akci"]:
        rady.append(_("{n}× by ho poznal, kdyby patřil do skupiny akce – přidej ho do skupiny, kterou akce používá (nebo skupinu do akce).", n=vysledky["mimo_akci"]))
    if souperi:
        kdo = ", ".join(f"{db.osoby[x].jmeno if x in db.osoby else x} ({c}×)" for x, c in souperi.most_common(3))
        rady.append(_("Plete si ho s: {k}. Zkontroluj u nich fotky tváře (cizí fotka u někoho funguje jako magnet).", k=kdo))
    if vysledky["omyl"]:
        rady.append(_("{n}× ho blokuje zapamatované „Není to on“ – v Databázi u něj zkontroluj naučené omyly.", n=vysledky["omyl"]))
    if vysledky["pod_prahem"] + vysledky["mozna"] > max(1, celkem // 2):
        rady.append(_("Jeho tváře na fotkách se málo podobají jeho fotkám tváře (světlo, úhel, maska) – pomůže přidat fotku tváře z podobné akce."))
    if slabe:
        rady.append(_("{n} jeho fotek tváře je nepovedených (zátylek, rozmazané) a nepoužívají se.", n=slabe))
    return {"jmeno": o.jmeno, "skupina": o.skupina, "klub": o.klub or "", "fotky_tvare": fotky_tvare, "z_kontroly": z_kontroly,
            "slabe": slabe, "naucenych": naucenych, "omylu": omylu, "prirazeni": prirazeni,
            "neuceno": dict(neuceno), "vysledky": dict(vysledky), "celkem": celkem,
            "souperi": [{"jmeno": db.osoby[x].jmeno if x in db.osoby else x, "pocet": c} for x, c in souperi.most_common(5)],
            "prahy": prahy, "navic_mimo": navic, "median": float(np.median(priklady)) if priklady else None,
            "rady": rady}
