"""Okna se vejdou na obrazovku: nadpis i tlačítka jsou pořád vidět, roluje se jen obsah (14" MacBook, malé i velké okno)."""
import shutil

import pytest
from conftest import N, DATA, osoba
from popisky import sprava as S
from test_zz_audit14_pretekani import okno  # noqa: F401

VELIKOSTI = ((1512, 877), (1280, 720), (940, 600), (820, 560), (1920, 1080))
DLOUHE = "x=>'<p>Dlouhý text, který se do okna nevejde.</p>'.repeat(80)"

# nadpis, všechna tlačítka a celý rámeček okna uvnitř obrazovky; tlačítka se nepřekrývají s obsahem
STAV = """()=>{const d=document.querySelector('#dlg'), R=e=>e.getBoundingClientRect(), r=R(d), zle=[];
 const uvnitr=(e,n)=>{const a=R(e); if(a.height<1||a.top<Math.max(0,r.top)-.5||a.bottom>Math.min(innerHeight,r.bottom)+.5)zle.push(n+' '+Math.round(a.top)+'–'+Math.round(a.bottom)+' / '+innerHeight)};
 if(r.top<0||r.bottom>innerHeight)zle.push('okno '+r.top+'–'+r.bottom);
 const h=d.querySelector(':scope>h2,:scope>h3,.eo-hlava h2'); if(h)uvnitr(h,'nadpis');
 d.querySelectorAll('.btns button').forEach(b=>uvnitr(b,'tlačítko '+b.textContent));
 const t=d.querySelector('.dlg-telo'); if(R(t).bottom>R(d.querySelector('.btns')).top+4.5)zle.push('obsah přes tlačítka');
 if(d.scrollTop||d.scrollHeight>d.clientHeight+1)zle.push('roluje celé okno'); return zle}"""


def _osoba_s_fotkami(jm, n):
    d = osoba(jm, "Politici", DATA / "obama.jpg", popis="prezident", strana="Demokraté")
    for i in range(1, n):
        shutil.copy(DATA / "obama_small.jpg", d / f"{i}.jpg")


def _kazda_velikost(pg, co):
    for w, h in VELIKOSTI:
        pg.set_viewport_size({"width": w, "height": h}); pg.wait_for_timeout(150)
        zle = pg.evaluate(STAV)
        assert not zle, (co, w, h, zle)


def test_okno_osoby_s_mnoha_fotkami(okno):
    pg = okno
    _osoba_s_fotkami("Alena Zkušební", 45)
    pg.evaluate("async()=>{await nactiDb()}")
    pg.set_viewport_size({"width": 1512, "height": 877})
    pg.evaluate("()=>{editOsoba('Alena Zkušební')}"); pg.wait_for_function("()=>document.querySelectorAll('#eFotky>div').length===45")
    pg.wait_for_timeout(500)
    # údaje a „Přidat fotky“ stojí, k poslední fotce i k naučeným tvářím se dá dorolovat
    pg.evaluate("()=>{const e=document.querySelector('.eo-rol'); e.scrollTop=1e6}")
    assert pg.evaluate("document.querySelector('.eo-rol').scrollTop") > 200
    videt = """s=>{const e=document.querySelector(s), a=e.getBoundingClientRect(), k=document.elementFromPoint(a.left+a.width/2,a.top+a.height/2); return !!k&&(k===e||e.contains(k)||k.contains(e))}"""
    for sel in ("#eJm", "#eCi", "#ePridat", "#eNauc", "#dlg .btn.pri"):
        assert pg.evaluate(videt, sel), sel
    # smazání fotky neodskočí na začátek
    pred = pg.evaluate("document.querySelector('.eo-rol').scrollTop=200")
    pg.evaluate("()=>document.querySelectorAll('#eFotky .x')[12].click()"); pg.wait_for_function("()=>document.querySelectorAll('#eFotky>div').length===44")
    assert abs(pg.evaluate("document.querySelector('.eo-rol').scrollTop") - pred) <= 1
    _kazda_velikost(pg, "osoba")
    # otevřené překlady dlouhý levý sloupec nevytlačí tlačítka
    pg.evaluate("()=>{document.querySelector('#ePreklady').open=true}")
    _kazda_velikost(pg, "osoba s překlady")
    # v malém okně se dá dorolovat k poslednímu poli i k fotkám
    pg.set_viewport_size({"width": 820, "height": 560})
    for sel in ("#eCi", "#eNauc", "#eJm"):
        pg.evaluate("s=>document.querySelector(s).scrollIntoView({block:'nearest'})", sel)
        assert pg.evaluate(videt, sel), sel


def test_nova_fotka_je_videt(okno):
    pg = okno
    _osoba_s_fotkami("Alena Zkušební", 45)
    pg.evaluate("async()=>{await nactiDb()}")
    pg.set_viewport_size({"width": 1512, "height": 877})
    pg.evaluate("()=>{editOsoba('Alena Zkušební')}"); pg.wait_for_function("()=>document.querySelectorAll('#eFotky>div').length===45")
    pg.set_input_files("#eFile", str(DATA / "obama2.jpg")); pg.wait_for_selector("#eFotky .nova", state="attached"); pg.wait_for_timeout(1500)
    assert pg.evaluate("()=>{const a=document.querySelector('#eFotky .nova').getBoundingClientRect(), r=document.querySelector('.eo-rol').getBoundingClientRect(); return a.top>=r.top-1&&a.bottom<=r.bottom+1}")


def test_ostatni_okna(okno):
    pg = okno
    S.vytvor_klub("HC Domácí", "Hokej"); S.vytvor_klub("HC Hosté", "Hokej")
    for i in range(40):
        S.uloz_osobu(None, {"jmeno": f"Jan Hráč{chr(65 + i % 26)}{'b' * (i // 26)}", "skupina": "", "klub": "HC Domácí", "cislo": str(i + 1)})
    pg.evaluate("async()=>{await nactiDb(); await nactiStav($('#selAkce').value)}")
    okna = {
        "obecné dlouhé": f"()=>{{dialog('<h2>Nadpis</h2>'+({DLOUHE})(),['|',{{t:'Zrušit'}},{{t:'Uložit',cls:'pri'}}])}}",
        "seznam v okně": f"()=>{{dialog('<h2>Nadpis</h2><p>Vysvětlení</p><div class=\"dlg-sez\">'+({DLOUHE})()+'</div><label>Pod seznamem</label>',['|',{{t:'Uložit',cls:'pri'}}])}}",
        "přestup": "()=>{prestupDlg(DB.osoby.filter(o=>o.klub==='HC Domácí').map(o=>o.jmeno))}",
        "hromadně": "()=>{VYBER.clear(); DB.osoby.slice(0,5).forEach(o=>VYBER.add(o.jmeno)); hromadneDlg()}",
        "popisky": "()=>{popiskySprava()}",
        "vlastní kapátko": "()=>{kapatko(()=>{}); const c=document.querySelector('#kapPlatno'); c.width=900; c.height=1600; c.style.display='block'}",
        "hlášení": "()=>{hlaseniVlakno({id:'x',kdo:'A',popis:'B',kdy:'',stav:'prijato',zpravy:[...Array(30)].map(()=>({kdo:'C',text:'Odpověď',kdy:''}))},'spravce')}",
        "průvodce": "()=>{pruvodce(); document.querySelector('#tDal').click()}",
    }
    for co, js in okna.items():
        pg.set_viewport_size({"width": 1512, "height": 877})
        pg.evaluate("()=>zavriDlg()"); pg.evaluate(js); pg.wait_for_timeout(700)
        assert pg.evaluate("document.querySelector('#ovl').classList.contains('on')"), co
        _kazda_velikost(pg, co)
        if co in ("seznam v okně", "přestup"):      # co je pod a nad seznamem, zůstane vidět
            pg.set_viewport_size({"width": 1512, "height": 877})
            assert pg.evaluate("()=>{const t=document.querySelector('.dlg-telo'), s=t.querySelector('.dlg-sez'); return t.scrollHeight<=t.clientHeight+1&&s.scrollHeight>s.clientHeight+50}"), co


def test_kratke_okno_zustane_kratke(okno):
    pg = okno
    pg.set_viewport_size({"width": 1512, "height": 877})
    pg.evaluate("()=>{potvrd('Smazat osobu?')}"); pg.wait_for_timeout(300)
    assert not pg.evaluate(STAV)
    assert pg.evaluate("document.querySelector('#dlg').offsetHeight") < 180
    assert pg.evaluate("()=>{const t=document.querySelector('.dlg-telo'); return t.scrollHeight<=t.clientHeight+1}")
