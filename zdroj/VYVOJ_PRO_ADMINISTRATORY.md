# Popisky – jak může další administrátor upravovat aplikaci

Platí **varianta A**: další administrátoři připravují změny, ale **vydání aktualizace podepisuje jen Lukáš**. Svým soukromým klíčem `Popisky-soukromy-klic.pem` ho podepisuje on sám nebo jeho Claude. Kolegům se tak nikdy nenainstaluje nic, co neprošlo jeho schválením.

## Co administrátor potřebuje

1. Účet na GitHubu a přístup **pro zápis** do repozitáře `kvbgcvh2dt-maker/popisky`. Přidá ho Lukáš: *Settings → Collaborators → Add people*.
2. Vlastního Clauda s přístupem ke GitHubu, třeba Claude Code nebo Claude s propojeným GitHubem.
3. **Nikdy** nepotřebuje podpisový klíč a nikdy ho nemá dostat.

## Postup pro jednu změnu

1. Napiš svému Claudovi: „Naklonuj `kvbgcvh2dt-maker/popisky`, přečti `zdroj/PREDAVACI_PROTOKOL.md` a `zdroj/VYVOJ.md` a pak udělej: …“ a popiš, co chceš změnit.
2. Claude pracuje ve **vlastní větvi** (např. `uprava-kontroly`), nikdy přímo v `main`.
3. Spustí **všechny testy** (`zdroj/testy`, návod je ve VYVOJ.md) a doplní testy na novou změnu.
4. Připraví **dvě zprávy do novinek** (`program/novinky.json`):
   - `poznamky`: krátce, jen co uvidí běžný uživatel;
   - `spravci`: podrobně, technické a bezpečnostní změny pro správce.
5. Otevře **pull request** do `main` s popisem změny a výsledkem testů. Číslo verze **nemění** (určuje ho Lukáš při vydání).
6. Lukáš (nebo jeho Claude) pull request projde, sloučí ho, zvýší verzi, podepíše a vydá aktualizaci.

## Pravidla

- Do repozitáře nikdy nepatří: soukromý klíč, přístupové klíče (`github_pat_…`), fotky, skutečná jména kolegů.
- Žádná změna nesmí sama mazat fotky. Destruktivní akce nesmí být hlavním tlačítkem.
- Bezpečnostní pravidla a architektura jsou popsané v `PREDAVACI_PROTOKOL.md` a `VYVOJ.md`.
- Když dva administrátoři pracují souběžně, každý má svou větev. Konflikty se vyřeší v pull requestu.
