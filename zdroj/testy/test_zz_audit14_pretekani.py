"""2.9.2 – Editace databáze: texty nepřetékají z karet ani oken, i s dlouhými jmény, ve 4 jazycích a v nejmenším okně."""
import os

import pytest
from conftest import N, DATA, osoba
from popisky import server, sprava as S

# dlouhá, ale skutečně možná jména; slovo bez mezer (odkaz, název souboru) se musí zalomit
NAPLN = r"""()=>{
 const J="Maximilián Konstantin Schwarzenberský-Lobkovický", J2="Bartoloměj Nepomuk Hohenzollernský", K="TJ Sokol Horní Moštěnice–Dolní Věstonice nad Dyjí", kdy="2026-12-24T18:30:00", X="http://priklad.cz/"+"velmidlouhyodkazbezmezer".repeat(5);
 const op=(i,typ,data,d={})=>({id:"o"+i,typ,data,kdo:"Bartoloměj Hohenzollernský",kdy,popis:`úprava ${J}: strana ${K} → ${K}`,...d});
 const vic=f=>[...Array(6)].map((_,i)=>f(i));
 SPR={jsem_spravce:true,jsem_hlavni:true,sdileni_nastaveno:true,muj_klic:"k",verze_programu:"2.9.2",min_verze:"2.9.0",moje_navrhy:[],ceka_na_odeslani:0,muj_otisk:"ab",
  spravci:[{jmeno:J,klic:"k",hlavni:true},{jmeno:J2,klic:"l"}],zadosti:[{jmeno:J2,klic:"m",kdy,otisk:"AB12 CD34 EF56 7890 AB12",varovani:true}],
  spravci_neovereni:[J,J2],navrhy:vic(i=>op(i,i%2?"sloucit":"upravit",{z:J,do:J2})),
  duplicity:vic(i=>({a:J,b:J2,duvod:i%2?"stejne":"preklep",tvare:0.51,fotek_a:12,fotek_b:7})),
  hlaseni:vic(i=>({id:"h"+i,kdo:J,popis:"Program nepoznal hráče "+X,kdy,verze:"2.9.1",velikost:1234567,stav:"resi_se",nove:true,zpravy:[1,2]})),hlaseni_historie:[],
  historie:vic(i=>op(i,["prejmenovat","sloucit","upravit","zrusit","klub","dres"][i],{z:J,na:J2,do:J2},i===2?{nevratna:true,proc:"stara"}:i===4?{nevratna:true,proc:"nejde"}:{navrhl:J2,vraceno:i===5})),
  prestupy:vic(i=>({id:"p"+i,jmeno:J,z:K,do:K,cislo:"17",kdo:J2,kdy,nove:i<2})),prestupy_nove:2};
 KV={celkem:900,skryto:12,nalezy:[["jmeno","znaky:/@"],["stejna_zkratka","Q"],["stejny_kod","Q17"],["stejne_cislo",K+"|17"],["bez_fotky",""],["bez_skupiny",""],["bez_klubu","Fotbal"]].map(([typ,detail],i)=>({klic:"k"+i,typ,detail,vaha:2,jmeno:typ[0]==="s"?J+" · "+J2:J})),skryte:[{klic:"s",typ:"jmeno",detail:"velka",jmeno:J,vaha:1}]};
 PZ={bezi:false,cas:1,celkem:9000,hotovo:9000,skryte:[],nalezy:vic(i=>({klic:"z"+i,typ:i%2?"foto":"nauceno",id:"x",soubor:"0.jpg",jmeno:J,klub:K,vaha:2,duvody:["bez_tvare","sum","neshoda","profil"]}))};
 ZD={skore:68,osob:1642,bez_zavady:1117,foto:"neprovereno",ukoly:["zameny","foto","duplicity","stejne_cislo","dvojnici","jmeno","bez_fotky"].map(typ=>({typ,pocet:1234,priklady:[J+" × "+J2,J2+" × "+J,J]}))}; ZD_VSE=true;
 const kl=i=>({nazev:K+" "+i,sport:"Fotbal",zmeneno:1.7e9,hracu:30,hotovo:9,bez_cisla:[J,J2],bez_fotky:[J2,J,J2],malo_fotek:[J]});
 KLP={dost:4,kluby:vic(kl),dvojnici:[{zdroj:K,cil:K+" B",spolecnych:0,klic:"d"}],skryte:[{zdroj:K,cil:K+" C",spolecnych:4,klic:"e"}]}; KLP_SKR=true;
 KS=[{jmeno:J,verze_programu:"2.9.1",seznam_verze:12,prijate_opravy:320,odmitnute_opravy:12,kdy,upozorneni:["má starší verzi programu než ostatní","neposlal seznam osob"],prikazy:{a:{typ:"prepocitat_naucene",kdy,vysledek:"přepočítáno osob: 1642 "+X}}},{jmeno:J2,verze_programu:"2.9.2",kdy}];
 DR={nalezy:vic(i=>({id:i,uroven:["chyba","varovani","info"][i%3],text:`${J} je ve sdílené databázi i jako ${J2}, soubor clenove/${X}`,napravit:i%2?"smazat_soubor":"sloucit",tlacitko:`Sloučit do „${J}“`}))};
 SO={celkem:2,skupiny:{Fotbal:2},bez_seznamu:[J],osoby:vic(i=>({jmeno:J,skupina:"Fotbal",fotek:12,kdo:[{clen:J2,fotek:5},{clen:J,fotek:7}]}))};
 ZR={hlavni:true,zalohy:[{datum:"2026-12-26",souboru:1234,velikost:123456789}]};
 kresliSpravu(); kresliKvalitu(); kresliPodezrele(); kresliKlp(); kresliKs(); kresliDr(); kresliSdileneOsoby(); kresliZalohyRepa(); kresliZdravi(); clearTimeout(ZD_T);
 kresliMobil({propojeno:true}); document.querySelectorAll("#klpSeznam details").forEach((d,i)=>d.open=i<2)}"""

# co čte člověk: text mimo kartu / okno, ořezaný text, vodorovné posouvání a text zmáčknutý do úzkého sloupce
MERENI = r"""koren=>{
 const out=[], videt=e=>e.offsetParent!==null&&e.getClientRects().length, popis=e=>{let k=e.closest("[id]"); return (k?"#"+k.id:"")+" <"+e.tagName.toLowerCase()+(e.className?"."+String(e.className).split(" ").join("."):"")+"> "+(e.textContent||"").trim().replace(/\s+/g," ").slice(0,60)};
 const r=document.querySelector(koren), vyska=e=>{const g=document.createRange(); g.selectNodeContents(e); return Math.min(g.getBoundingClientRect().height,e.offsetHeight||1e9)};
 for(const e of r.querySelectorAll("*")){ if(!videt(e)||e.closest("svg,option,select"))continue;
  const s=getComputedStyle(e);
  if(e.scrollWidth>e.clientWidth+1&&e.clientWidth&&s.display!=="inline"&&!["INPUT","TEXTAREA"].includes(e.tagName)){
    if(s.textOverflow==="ellipsis")out.push("OREZANO "+popis(e)); else if(["auto","scroll","hidden"].includes(s.overflowX))out.push("POSOUVANI "+popis(e))}
  const karta=e.closest(".pz,.nt-blok.dng,.card,.dlg"); if(!karta||karta===e)continue;
  const a=e.getBoundingClientRect(), b=karta.getBoundingClientRect();
  if(a.right>b.right-(karta.matches(".galerie,#dbKluby")?-1:5)||a.left<b.left)out.push("VEN "+popis(e)+` (${Math.round(a.right-b.right)} px)`);
  if([...e.childNodes].some(n=>n.nodeType===3&&n.textContent.trim().length>25)&&!e.closest("button,th")&&a.width<150&&vyska(e)>(e.closest("table")?115:70))out.push(`UZKE ${Math.round(a.width)}x${Math.round(a.height)} `+popis(e));
 }
 const m=r.closest("main"); if(m){if(m.scrollWidth>m.clientWidth+1)out.push("STRANKA jde posouvat do strany"); for(const c of r.querySelectorAll(".card,.seg"))if(videt(c)&&c.getBoundingClientRect().right>m.getBoundingClientRect().right-20)out.push("KARTA mimo okno "+popis(c))}
 const rad=[...r.querySelectorAll(".btn")].filter(videt); for(const b of rad){if(b.offsetHeight>60)out.push("VYSOKE TLACITKO "+popis(b))}
 return [...new Set(out)]}"""

SIRKY = (940, 1100, 1300, 1600)
JAZYKY = ("cs", "en", "sk", "hu")


@pytest.fixture
def okno(monkeypatch):
    from playwright.sync_api import sync_playwright
    from popisky import spravci as SP
    monkeypatch.setattr(server, "_jsem_spravce", lambda: True)
    monkeypatch.setattr(SP, "jsem_spravce", lambda: True)
    for k in ("PRUVODCE_HOTOVO", "MOJE_DOTAZ", "JAZYK_POPISKU_DOTAZ", "SPRAVCE_OZNAMENO"):
        N.nastav_hodnotu(k, "ano")
    dlouhe = "Maximilián Konstantin Schwarzenberský-Lobkovický"
    osoba(dlouhe, "Fotbal", *[DATA / "obama.jpg"] * 3, popis="náhradní brankář a kapitán juniorského týmu")
    S.vytvor_klub("TJ Sokol Horní Moštěnice–Dolní Věstonice nad Dyjí", "Fotbal"); S.vytvor_klub("FC Druhý", "Fotbal")
    srv, port = server.spust_server(0)
    with sync_playwright() as p:
        b = p.webkit.launch()
        pg = b.new_page(viewport={"width": 1300, "height": 900})
        pg.goto(f"http://127.0.0.1:{port}/")
        pg.wait_for_timeout(600)
        yield pg
        b.close()
    srv.shutdown()


def _snimek(pg, nazev):
    if os.environ.get("SNIMKY"):
        pg.wait_for_timeout(500)
        pg.screenshot(path=f"{os.environ['SNIMKY']}/{nazev}.png")


def test_karty_editace(okno):
    pg, chyby = okno, []
    for jz in JAZYKY:
        pg.evaluate("j=>{document.querySelector(`#lang a[data-l=${j}]`).click(); ukaz('editace')}", jz)
        pg.wait_for_timeout(1200)                                   # skutečná (skoro prázdná) data doběhnou, pak ukázková
        for sirka in SIRKY:
            pg.set_viewport_size({"width": sirka, "height": 900})
            for tab in ("ukoly", "kluby", "osoby", "kolegove", "historie", "nastroje"):
                pg.evaluate("""e=>{ED_TAB=e; document.querySelectorAll('#edTaby a').forEach(x=>x.classList.toggle('on',x.dataset.e===e));
                    document.querySelectorAll('#p-editace .ed-pane').forEach(x=>x.classList.toggle('on',x.dataset.pane===e))}""", tab)
                pg.evaluate(NAPLN)
                chyby += [f"{jz} {sirka} {tab}: {x}" for x in pg.evaluate(MERENI, "#p-editace")]
                if jz == "cs" and sirka in (940, 1300) and os.environ.get("SNIMKY"):
                    pg.evaluate("()=>{const m=document.querySelector('main'); m.dataset.v=m.scrollHeight}")
                    pg.set_viewport_size({"width": sirka, "height": int(pg.evaluate("document.querySelector('main').scrollHeight")) + 40})
                    _snimek(pg, f"{tab}_{sirka}")
                    pg.set_viewport_size({"width": sirka, "height": 900})
    assert not chyby, "\n".join(chyby)


OKNA = {
    "osoba": "()=>{editOsoba(DB.osoby[0].jmeno)}",
    "sloucit_klub": "()=>{const k=DB.kluby.map(x=>x.nazev); slucDialog('klub',k[0],k,k[1])}",
    "vratit": "()=>{spAkce({akce:'x'},t_raw('sp_q_vratit'),t_raw('sp_vrati_se',{x:SPR.historie[0].popis}))}",
    "sloucit_osoby": "()=>{spSloucit(SPR.duplicity[0].a,SPR.duplicity[0].b)}",
    "nastroj": "()=>{ntPotvrd(DR.nalezy[0].text,DR.nalezy[0].tlacitko)}",
    "vyrizeno": "()=>{hlaseniVyrizeno('h1')}",
}


def test_okna_editace(okno):
    pg, chyby = okno, []
    for jz in JAZYKY:
        pg.evaluate("j=>{document.querySelector(`#lang a[data-l=${j}]`).click(); ukaz('editace')}", jz)
        pg.wait_for_timeout(700)
        pg.evaluate("async()=>{await nactiDb()}")
        pg.evaluate(NAPLN)
        for sirka in (940, 1300):
            pg.set_viewport_size({"width": sirka, "height": 640 if sirka == 940 else 900})
            for nazev, js in OKNA.items():
                pg.evaluate(js); pg.wait_for_timeout(350)
                assert pg.is_visible("#dlg"), nazev
                chyby += [f"{jz} {sirka} okno {nazev}: {x}" for x in pg.evaluate(MERENI, "#dlg")]
                if jz == "cs":
                    _snimek(pg, f"okno_{nazev}_{sirka}")
                pg.evaluate("()=>zavriDlg()"); pg.wait_for_timeout(120)
    assert not chyby, "\n".join(chyby)


# ---- Databáze, okno osoby s naučenými fotkami a Učení
NAPLN_DB = r"""()=>{
 clearTimeout(window.__x); const J="Maximilián Konstantin Schwarzenberský-Lobkovický", J2="Bartoloměj Nepomuk Hohenzollernský", K="TJ Sokol Horní Moštěnice–Dolní Věstonice nad Dyjí", P="náhradní brankář a kapitán juniorského reprezentačního týmu";
 const o0=DB.osoby[0], k0=DB.kluby[0];
 DB.osoby=[...Array(16)].map((_,i)=>({...o0,jmeno:(i%2?J:J2)+" "+"abcdefghijklmnop"[i],klub:i%3?K:"",cislo:i%3?"17":"",kod:"SM17",popis:P,strana:i%4?"":"Křesťanská a demokratická unie – Československá strana lidová",fotek:i%5?12:0,nauceno:i%4?240:0,velikost:12345678,puvod:["moje","sdilene","obe"][i%3],novy:i<2?{kdy:1.7e9,akce:"Zápas",fotka:"a.jpg"}:null}));
 DB.kluby=[K,K+" B","FC Druhý","Mladoboleslavský univerzitní házenkářský klub"].map((nazev,i)=>({...k0,nazev,sport:i<3?"Fotbal":"",sport_odhad:i===1,zkratka:"SM",pocet:28,vsech:31,s_tvari:i*10,kdo:J}));
 DB.podobne_kluby=[[K,K+" B",12]];
 DB.skupiny=[...DB.skupiny.slice(0,4),{nazev:"Mistrovství světa juniorů v zápase řecko-římském",pocet:1234,typ:"sport"}];
 DB.strany=[{nazev:"Křesťanská a demokratická unie – Československá strana lidová",pocet:12},{nazev:"Hnutí Nezávislí starostové pro Moravskoslezský kraj",pocet:4}];
 VYBER.clear(); VYBER.add(DB.osoby[0].jmeno); kresliDb();
 document.querySelectorAll("#klSelbar,#stSelbar,#selbar").forEach(x=>x.classList.add("on"))}"""

NAPLN_UCENI = r"""()=>{
 const J="Maximilián Konstantin Schwarzenberský-Lobkovický", J2="Bartoloměj Nepomuk Hohenzollernský", A="Mistrovství České republiky družstev juniorů a juniorek v atletice", S="20261224_MCR-druzstev-juniori-"+"finale".repeat(12)+".jpg";
 const v=[...Array(5)].map((_,i)=>["z",i]);
 UC={souhrn:{osob:1642,fotek:12345,nauceno:54321,omylu:1234,ke_kontrole:4321},nezname:[...Array(3)].map((_,i)=>({vzorky:v,fotek:123,akce:[A,A],navrh:i?J:"",clenove:v})),
  opravene:[{soubor:S,akce:A,program:[J,J2],ty:[J2,J]}],malo_fotek:[...Array(4)].map((_,i)=>({jmeno:J+i,funkce:"náhradní brankář a kapitán juniorského týmu",klub:"TJ Sokol Horní Moštěnice–Dolní Věstonice nad Dyjí",kod:"SM17",strana:"",skupina:"Fotbal",fotek:1,nauceno:2}))};
 kresliUceni(); kresliSamo({zapnuto:true,lide:[{jmeno:J,tvare:[...Array(14)].map((_,i)=>"t"+i)},{jmeno:J2,tvare:["a"]}]})}"""


def _databaze(pg, jz):
    pg.evaluate("j=>{document.querySelector(`#lang a[data-l=${j}]`).click(); ukaz('db')}", jz)
    pg.wait_for_timeout(700)
    pg.evaluate("async()=>{await nactiDb()}")


def test_databaze(okno):
    pg, chyby = okno, []
    for jz in JAZYKY:
        _databaze(pg, jz)
        for sirka in SIRKY:
            pg.set_viewport_size({"width": sirka, "height": 900})
            for tab, pohled in (("osoby", "mrizka"), ("osoby", "tabulka"), ("kluby", ""), ("skupiny", ""), ("strany", ""), ("sdileni", "")):
                pg.evaluate("([t,p])=>{prepniTab(t); if(p)DB_POHLED=p}", [tab, pohled])
                pg.evaluate(NAPLN_DB)
                chyby += [f"{jz} {sirka} {tab} {pohled}: {x}" for x in pg.evaluate(MERENI, "#p-db")]
                if jz == "cs" and sirka in (940, 1300):
                    _snimek(pg, f"db_{tab}{pohled}_{sirka}")
    assert not chyby, "\n".join(chyby)


NAPLN_JAK_UCI = r"""()=>kresliJakUci({uspesnost:{ted:{procent:87,tvari:12345},pred:{procent:93,tvari:9876}},tyden:1234,tyden_lidi:321,samo_zapnuto:false,
 tydny:[...Array(8)].map((_,i)=>({od:"2026-11-"+String(2+i).padStart(2,"0"),ty:i*140,samo:i*33})),zna:{dobre:612,zna:301,malo:399,nic:6},
 zdroje:["kontrola","samo","pm","fotky","kolegove"].map(zdroj=>({zdroj,celkem:12345,tyden:zdroj==="kontrola"?1234:null})),
 naposledy:[...Array(12)].map((_,i)=>({cas:1.79e9,zdroj:"kontrola",typ:"foto",id:"x",jmeno:"Maximilián Konstantin Schwarzenberský-Lobkovický"}))})"""


def test_naucene_fotky_a_uceni(okno):
    pg, chyby = okno, []
    pg.route("**/api/nauceno?*", lambda r: r.fulfill(json={"plus": [f"p{i}" for i in range(60)], "minus": [f"m{i}" for i in range(9)]}))
    zam = {"spatne": "Maximilián Konstantin Schwarzenberský-Lobkovický", "spravne": "Bartoloměj Nepomuk Hohenzollernský", "pocet": 12, "posledni": 1.7e9, "tvar": ["z", 0], "pricina": {"typ": "plus", "id": "x", "podobnost": .7}}
    pg.route("**/api/zameny", lambda r: r.fulfill(json={"zameny": [zam, {**zam, "pricina": None}]}))
    for jz in JAZYKY:
        _databaze(pg, jz)
        pg.evaluate(NAPLN_DB)
        for sirka in (940, 1300):
            pg.set_viewport_size({"width": sirka, "height": 640 if sirka == 940 else 900})
            pg.evaluate("()=>{editOsoba(DB.osoby[1].jmeno)}"); pg.wait_for_timeout(500)
            assert pg.locator("#eNauc .plus").count() == 60
            chyby += [f"{jz} {sirka} naučené: {x}" for x in pg.evaluate(MERENI, "#dlg")]
            if jz == "cs":
                _snimek(pg, f"db_naucene_{sirka}")
                pg.evaluate("()=>document.querySelector('#eNauc').scrollIntoView({block:'end'})"); _snimek(pg, f"db_naucene_dole_{sirka}")
            # v nejmenším okně je vidět aspoň 12 naučených tváří najednou a nejsou menší než 72 px
            m = pg.evaluate("()=>{const b=document.querySelector('#eNauc'),d=b.firstElementChild.getBoundingClientRect(); return [d.width,b.clientHeight]}")
            assert m[0] >= 72 and m[1] >= 300, m
            pg.evaluate("()=>zavriDlg()"); pg.wait_for_timeout(120)
        pg.evaluate("()=>ukaz('uceni')"); pg.wait_for_timeout(900)
        pg.evaluate(NAPLN_JAK_UCI)
        for sirka in SIRKY:
            pg.set_viewport_size({"width": sirka, "height": 900})
            pg.evaluate(NAPLN_UCENI)
            chyby += [f"{jz} {sirka} učení: {x}" for x in pg.evaluate(MERENI, "#p-uceni")]
            if jz == "cs" and sirka in (940, 1300):
                pg.set_viewport_size({"width": sirka, "height": 2000}); _snimek(pg, f"uceni_{sirka}")
    assert not chyby, "\n".join(chyby)
