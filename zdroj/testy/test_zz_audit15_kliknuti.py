"""2.9.2 – po kliknutí tlačítko neuskočí: filtr, sbalení, schválení, dopočítaná data nad ním, hláška v okně; tlačítka v řadě jsou zarovnaná."""
import pytest
from conftest import N
from test_zz_audit14_pretekani import okno, NAPLN, NAPLN_DB, _databaze  # noqa: F401

# prvek doprostřed okna, klik, poloha po 80 a 500 ms
KLIK = r"""async ([sel,text])=>{const najdi=()=>[...document.querySelectorAll(sel)].find(e=>e.getClientRects().length&&(!text||e.textContent.includes(text))), m=document.querySelector("main");
 let e=najdi(); if(!e)throw new Error("není "+sel+" "+text); const R=m.getBoundingClientRect(); m.scrollTop+=e.getBoundingClientRect().top-(R.top+R.height*.6); await new Promise(q=>setTimeout(q,100));
 const id=e.id, drzi=()=>e.isConnected?e:id?document.getElementById(id):null, kont=e.parentElement.closest("[id]"), a=e.getBoundingClientRect(), ka=kont.getBoundingClientRect().top;
 e.click(); const out=[]; for(const c of [80,420]){await new Promise(q=>setTimeout(q,c)); const x=drzi(); if(x&&x.getClientRects().length){const b=x.getBoundingClientRect(); out.push(Math.abs(b.top-a.top),Math.abs(b.left-a.left))} else out.push(Math.abs(kont.getBoundingClientRect().top-ka))}
 return Math.max(...out)}"""


def _bez_site(pg):
    pg.evaluate("()=>{nactiZdravi=async()=>{}; nactiKvalitu=async()=>{}; nactiPodezrele=async()=>{}; nactiKlp=async()=>{}; nactiSpravu=async()=>{}}")


def test_editace_neskace(okno):
    pg = okno
    pg.set_viewport_size({"width": 1300, "height": 800})
    pg.evaluate("()=>ukaz('editace')"); pg.wait_for_timeout(900); _bez_site(pg)
    for tab, sel, text in (("ukoly", "#kvFiltr a", "Jméno"), ("ukoly", "#kvFiltr a", "Stejný kód"), ("ukoly", "#zdVse", ""), ("ukoly", "#pzFiltr a", "Zátylek"),
                           ("ukoly", "#edTaby a", "Osoby"), ("kluby", "#klpSkryte", ""), ("kluby", "#klpSeznam summary", ""), ("nastroje", "#edTaby a", "Historie")):
        pg.evaluate("t=>edTab(t)", tab); pg.evaluate(NAPLN)
        assert pg.evaluate(KLIK, [sel, text]) <= 1.5, (tab, sel, text)


def test_dopoctena_data_nad_tlacitkem(okno):
    """Zdraví se překreslí až chvíli po schválení; co je pod ním, zůstane na místě. Rolování uživatele ukotvení zruší."""
    pg = okno
    pg.evaluate("()=>ukaz('editace')"); pg.wait_for_timeout(900); _bez_site(pg); pg.evaluate(NAPLN)
    r = pg.evaluate("""async()=>{const m=document.querySelector('main'), b=()=>document.querySelector('#kvFiltr'), w=x=>new Promise(q=>setTimeout(q,x));
      b().scrollIntoView({block:'center',behavior:'instant'}); await w(80); document.querySelector('#kvFiltr a').click(); const a=b().getBoundingClientRect().top;
      ZD={...ZD,ukoly:ZD.ukoly.slice(0,1)}; kresliZdravi(); await w(50); const p1=b().getBoundingClientRect().top-a;
      m.scrollTop-=200; await w(80); const st=m.scrollTop; ZD={...ZD,ukoly:[...ZD.ukoly,...ZD.ukoly,...ZD.ukoly]}; kresliZdravi(); await w(50);
      return [p1,m.scrollTop-st]}""")
    assert abs(r[0]) <= 1 and abs(r[1]) <= 1, r


def test_databaze_a_prepnuti_stranky(okno):
    pg = okno
    _databaze(pg, "cs"); pg.evaluate("()=>{prepniTab('osoby'); DB_POHLED='tabulka'}"); pg.evaluate(NAPLN_DB)
    assert pg.evaluate(KLIK, ["#btnOznacVse", ""]) <= 1.5
    pg.evaluate("()=>{document.querySelector('main').scrollTop=400}"); pg.wait_for_timeout(60)
    pg.evaluate("()=>ukaz('nastaveni')")
    assert pg.evaluate("document.querySelector('main').scrollTop") == 0          # nová stránka začíná nahoře
    # prázdné místo dole po zkrácení stránky zmizí, jakmile se odroluje
    pg.evaluate("()=>{kotvaMezera(500); const m=document.querySelector('main'); m.scrollTop=300; setTimeout(()=>{m.scrollTop=0},50)}"); pg.wait_for_timeout(200)
    assert pg.evaluate("KOTVA_MEZERA") == 0


def test_popis_akce_sekce(okno):
    pg = okno
    pg.set_viewport_size({"width": 1300, "height": 800})
    pg.evaluate("()=>navAkce()"); pg.wait_for_timeout(900)
    for k in ("jmena", "koho", "udaje"):
        assert pg.evaluate(KLIK, [f"#akSek_{k}>header", ""]) <= 1.5, k
        assert pg.evaluate(f"document.querySelector('#akSek_{k}').classList.contains('open')")


def test_hlaska_v_okne_neposune_tlacitko(okno):
    pg = okno
    for js in ("()=>{ntPotvrd('Opravdu?','Ano')}", "()=>{editOsoba(DB.osoby[0].jmeno)}"):
        pg.evaluate("async()=>{if(!DB)await nactiDb()}")
        pg.evaluate(js); pg.wait_for_timeout(700)
        y = "()=>document.querySelector('#dlg .btns').getBoundingClientRect().top"
        a = pg.evaluate(y); pg.evaluate("()=>toast('Zkušební chyba, která se nevejde na jeden řádek, protože je opravdu dlouhá a podrobná')")
        assert abs(pg.evaluate(y) - a) <= 1
        v = pg.evaluate("()=>{const h=document.querySelector('#dlg .dlg-hlaska').getBoundingClientRect(), d=document.querySelector('#dlg').getBoundingClientRect(); return h.top>=d.top&&h.bottom<=d.bottom+1&&h.height>20}")
        assert v, js
        pg.evaluate("()=>{toast('x'); document.querySelector('#dlg .dlg-hlaska')&&0; zavriDlg()}"); pg.wait_for_timeout(150)


def test_zarovnani_rad(okno):
    pg = okno
    _databaze(pg, "cs")
    pg.evaluate("()=>prepniTab('kluby')"); pg.evaluate(NAPLN_DB)
    zle = pg.evaluate("""()=>[...document.querySelectorAll('.kl-h .row')].filter(r=>r.querySelector('.sp-ok')).map(r=>r.querySelector('select').offsetHeight-r.querySelector('.sp-ok').offsetHeight)""")
    assert zle and all(abs(x) <= 1 for x in zle), zle
    pg.evaluate("()=>ukaz('statistiky')"); pg.wait_for_timeout(300)
    assert abs(pg.evaluate("document.querySelector('#stObdobi').offsetHeight-document.querySelector('.st-hlava .btn').offsetHeight")) <= 1
