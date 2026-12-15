# Kniha jázd

Webová aplikácia na evidenciu jázd služobného vozidla: mesačné plány, jazdy, tankovania, report a export do Excelu. Chýbajúce kilometre do cieľového nájazdu vie dopočítať generovaním jázd. Beží ako dva Docker kontajnery (aplikácia a PostgreSQL).

Tento súbor je pre vývojárov a správcov. Návod na prácu s aplikáciou je v [používateľskej príručke](docs/UZIVATELSKA_PRIRUCKA.md), prehľad funkcií v [Funkcionalitách](docs/FUNKCIONALITY.md).

## 1. Spustenie

Potrebuješ Docker s Compose. V adresári s týmto repozitárom:

```bash
cp .env.example .env
```

Potom `.env` otvor a uprav, ešte pred prvým spustením: `POSTGRES_DATA_PATH` (adresár na hostiteľovi), `POSTGRES_PASSWORD`, `APP_USERNAME` a `APP_PASSWORD` (heslo aspoň 10 znakov). So vzorovými hodnotami z `.env.example` sa aplikácia nespustí a kontajner sa bude dokola reštartovať. Pravidlá prihlásenia sú v časti Prihlásenie na konci tohto súboru.

```bash
mkdir -p /path/to/appdata/kniha-jazd/postgres
docker compose up -d
```

Prvý príkaz vytvorí adresár, ktorý máš v `POSTGRES_DATA_PATH`: cestu v príklade nahraď svojou. Adresár v `POSTGRES_DATA_PATH` musí existovať. Compose si stiahne hotový image z GHCR, nič sa nebuduje lokálne.

Po spustení:

- webové rozhranie: `http://localhost:8014/ui` (prehliadač sa opýta na meno a heslo z `APP_USERNAME` a `APP_PASSWORD`)
- dokumentácia API (Swagger): `http://localhost:8014/docs`
- kontrola stavu: `http://localhost:8014/health`

Adresa `/meta` vráti verziu aplikácie a kontaktné e-maily.

## 2. Nastavenie (`.env`)

Súbor `.env.example` má tieto kľúče:

| Kľúč | Význam | Kto ho číta |
| --- | --- | --- |
| `POSTGRES_DB` | názov databázy | aplikácia aj databáza |
| `POSTGRES_USER` | používateľ databázy | aplikácia aj databáza |
| `POSTGRES_PASSWORD` | heslo databázy, zmeň ho | aplikácia aj databáza |
| `POSTGRES_HOST` | server databázy, pri tomto Compose súbore `db` | aplikácia |
| `POSTGRES_PORT` | port databázy, `5432` | aplikácia |
| `POSTGRES_DATA_PATH` | adresár na hostiteľovi, kde PostgreSQL drží dáta | len `docker-compose.yml` |
| `APP_USERNAME` | prihlasovacie meno, bez dvojbodky; povinné, bez predvolenej hodnoty, bez neho sa aplikácia nespustí | aplikácia |
| `APP_PASSWORD` | prihlasovacie heslo, aspoň 10 znakov; povinné, bez predvolenej hodnoty, bez neho sa aplikácia nespustí | aplikácia |
| `APP_PORT` | port na hostiteľovi, na ktorom je aplikácia (vnútri kontajnera 8000) | len `docker-compose.yml` |

Aplikácia číta kľúče `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`, `APP_USERNAME` a `APP_PASSWORD` (`app/config.py`). Ak chýbajú kľúče databázy, použije predvolené hodnoty vrátane hostiteľa `localhost`, preto musí `POSTGRES_HOST` v Compose ostať `db`.

Pri štarte si aplikácia sama vytvorí tabuľky a doplní chýbajúce stĺpce. Samostatné migrácie nie sú.

## 3. Bezpečnosť a prevádzka

- Aplikácia má jedno spoločné prihlasovacie meno a heslo (`APP_USERNAME`, `APP_PASSWORD`, pozri časť Prihlásenie nižšie). Beží na obyčajnom HTTP, preto ju nevystavuj do internetu bez reverzného proxy s certifikátom alebo bez obmedzenia prístupu na sieti.
- Heslo v `POSTGRES_PASSWORD` zmeň z hodnoty v `.env.example`.
- Logo nahraté zo súboru sa ukladá do adresára `app/static/uploads` v kontajneri. Compose pre neho nemá zväzok, takže po vytvorení kontajnera nanovo je súbor preč a logo treba nahrať znova. Do zálohy sa ukladá len adresa loga, nie súbor.
- Databáza je v adresári `POSTGRES_DATA_PATH`. Zálohuj ju aj JSON zálohou z aplikácie.

## 4. Image a značky na GHCR

Image je `ghcr.io/meotar14/kniha-jazd-mvp`. Pri publikovaní sa nahrá so značkou `latest` a so značkou verzie (napr. `v0.6.7`), keď sa pošle git značka `vX.Y.Z`. Workflow je v `.github/workflows/docker-publish.yml` a dá sa spustiť aj ručne. Compose používa `latest`.

## 5. Čo aplikácia robí

- Eviduje autá (ŠPZ, model, spotreba, objem nádrže, hlavný vodič), vodičov a zákazníkov so vzdialenosťou od základne. Auto môže mať vlastný zoznam zákazníkov.
- Eviduje mesačný plán na auto a mesiac (základná adresa, stav tachometra na začiatku a na konci), tankovania a jazdy (aj viacdňové).
- Generuje chýbajúce jazdy do cieľového nájazdu plánu. Uprednostňuje pracovné dni, vynecháva sviatky a dni s ručnými jazdami, zohľadňuje dátumy tankovaní. Voliteľne vyčlení podiel súkromných km (rozhranie ponúka 10 %).
- Ráta report: cieľ, evidované a súkromné km, natankované litre, odhadovanú a priemernú spotrebu.
- Ukazuje pri ručných jazdách informatívny odhad paliva. Nie je to účtovný údaj, neukladá sa a nie je v exportoch.
- Exportuje jazdy do CSV a Excelu (`Jazdy plánu (Excel)` je šablóna knihy jázd s hárkami `MM_<rok>`, `Export filtrovaných jázd (Excel)` je jednoduchý zošit s jedným hárkom `Kniha jázd`), plán s tankovaniami (`Plán s tankovaniami (Excel)`, šablóna s hárkom `Tankovania`) a report do CSV (`Report (CSV)`).
- Importuje zákazníkov z CSV (najviac 2 MB a 1000 dátových riadkov, kódovanie UTF-8).
- Zálohuje a obnovuje údaje po sekciách do JSON.
- Má štátne sviatky Slovenska a vlastné dni voľna.

Čo aplikácia nerobí: nemá používateľské účty (je jedno spoločné prihlásenie, pozri časť Prihlásenie), nepracuje s viacerými firmami, nezapisuje čas jazdy (stĺpce „doba jazdy“ v šablóne ostávajú prázdne), ani nepočíta daňové či účtovné údaje.

## 6. Online odhad vzdialenosti

Odhad vzdialenosti používa dve verejné služby tretích strán:

- Nominatim (OpenStreetMap, `nominatim.openstreetmap.org`) zistí súradnice adresy,
- OSRM (`router.project-osrm.org`) vypočíta trasu autom.

Služby sa volajú, len keď používateľ požiada o odhad (tlačidlá `Odhadnúť vzdialenosť` pri jazde a `Dopočítať km z mapy` pri zákazníkovi), a pri importe zákazníkov z CSV, ktorým chýba vzdialenosť, ak je v nastaveniach adresa základne. Nominatim dostane adresy (základne a cieľa) ako text, OSRM dostane súradnice oboch miest. Okrem toho služby vidia IP adresu servera a hlavičku `User-Agent` s názvom aplikácie. Iné údaje z aplikácie neodchádzajú.

Obmedzenia: Nominatim dovoľuje približne jednu požiadavku za sekundu, preto server medzi dvoma vyhľadaniami čaká sekundu (ak ani jedna z adries nie je už v pamäti). Posledných 256 vyhľadaných adries si drží v pamäti procesu, po reštarte sú preč. Požiadavka má časový limit 15 sekúnd. Ak služba neodpovie alebo adresu nenájde, aplikácia vráti chybu a vzdialenosť sa zadá ručne. Výsledok je orientačný.

## 7. Zálohovanie a obnova (API)

Pracuje s tým aj sekcia `Záloha a obnova` v `Nastaveniach`.

- `GET /backup/export?sections=...` vráti súbor JSON. Sekcie: `settings`, `drivers`, `vehicles`, `customers`, `month_plans`, `trips`, `refuels`, `holidays`. Bez parametra sú všetky.
- `POST /backup/import` (formulár: `file`, `replace_existing`, predvolene `true`, a `sections`) nahrá súbor JSON.

Pravidlá importu:

- Úplná obnova je len pri `replace_existing=true` a všetkých ôsmich sekciách. Zmaže všetky údaje a nahrá ich zo súboru. Súbor musí mať sedem hlavných sekcií (všetky okrem `holidays`), inak vráti 400 a nič nezmení. Bez `holidays` v súbore ostanú uložené sviatky. Ak je `settings` v súbore prázdne (`null` alebo `{}`), nastavenia ostanú ako sú. Ak kľúč `settings` v súbore celkom chýba, úplná obnova vráti 400 a nič nezmení.
- Inak ide o čiastočný import. Sekcie, ktoré súbor nemá, sa preskočia a ostatné tabuľky sa nemažú. Záznamy sa párujú podľa ŠPZ, čísla preukazu, mena a adresy zákazníka, vozidla a mesiaca plánu a dátumu sviatku. Záznamy, ku ktorým sa nenájde nadradený záznam, sa preskočia. Odpoveď ukazuje, čo sa použilo a čo sa preskočilo.
- Pri `replace_existing=true` a len niektorých sekciách sa uložené jazdy (ak je vybraná sekcia `trips`) a tankovania (ak je vybraná sekcia `refuels`) tých plánov, ku ktorým súbor obsahuje jazdy, resp. tankovania, najprv zmažú a nahradia údajmi zo súboru. Pri `false` sa údaje len dopĺňajú a aktualizujú.
- Pozor na predvolené nastavenie v stránke: v `Nastaveniach` má časť `Záloha a obnova` pod nadpisom `Import` všetky sekcie zaškrtnuté a voľbu `Úplná obnova vybraných sekcií` zapnutú. Ak vyberieš súbor úplnej zálohy a stlačíš `Importovať vybrané sekcie` bez zmeny, nahradia sa všetky aktuálne údaje údajmi zo súboru (stránka sa predtým spýta, či pokračovať). Neúplný súbor server odmietne a nič nezmení. Ak chceš údaje len doplniť, `Úplná obnova vybraných sekcií` vypni (v API `replace_existing=false`).
- Import beží v jednej transakcii: pri chybe sa nič nezmení.

## 8. Testy

Testy bežia lokálne, na vymyslených dátach, v pamäti (SQLite), bez servera a bez siete. Z koreňa repozitára:

```bash
python -m pytest
```

Závislosti sú v `requirements-dev.txt`. Podrobnosti sú v `tests/README.md`.

## Prihlásenie

Aplikácia má jedno prihlasovacie meno a jedno heslo pre všetkých, nastavuje sa v prostredí stacku (`.env`, v Portainere v premenných stacku):

- `APP_USERNAME` – meno, nesmie byť prázdne ani obsahovať dvojbodku.
- `APP_PASSWORD` – heslo, aspoň 10 znakov. Použi dlhé náhodné heslo, ktoré nepoužívaš nikde inde.

Najprv nastav `APP_USERNAME` a `APP_PASSWORD` v stacku (premenné stacku v Portainere alebo `.env`) a až potom stack znovu nasaď. S novým obrazom a bez týchto premenných sa aplikácia nespustí a kontajner sa bude dokola reštartovať, kým ich nenastavíš.

V hesle používaj písmená, číslice a znaky `-_.`. Znak `$` si vykladá Compose (pre doslovný `$` napíš `$$`) a v súbore `.env` sa pokazí `#`, úvodzovky aj medzery na okrajoch.

Ak niektorá premenná chýba alebo nespĺňa pravidlá, aplikácia sa nespustí a v logu napíše, ktorú. Vypnúť prihlásenie sa nedá.

Stránka sa opýta raz za reláciu prehliadača cez jeho vlastné prihlasovacie okno a potom údaje posiela prehliadač sám. Na iPhone alebo iPade sa prihlasovacie okno nemusí zobraziť vo webovej aplikácii pridanej na plochu (neoverené); otvor stránku v bežnej karte Safari. Meno a heslo nepíš do adresy (`http://meno:heslo@adresa:8014/ui`): stránka sa vtedy načíta, ale prehliadač odmietne volania servera, ktoré stránka robí na pozadí (napríklad načítanie zoznamov a ukladanie). Zadaj ich do prihlasovacieho okna prehliadača. Odhlásenie neexistuje: zavri prehliadač alebo zmaž uložené heslo. Zmena hesla: uprav premennú v Portainere a stack znovu nasaď.

Bez prihlásenia ostávajú otvorené len `/health` a `/meta` (kontrola dostupnosti a verzie). Skripty musia posielať údaje, napríklad `curl -u meno:heslo http://localhost:8014/trips`.

Limit: aplikácia počúva na obyčajnom HTTP, takže v domácej sieti putuje heslo len zakódované (base64) a môže ho prečítať ten, kto túto sieť odpočúva. Šifrovanie (napríklad `tailscale serve` alebo proxy s certifikátom) je samostatná vrstva navyše a aplikácia ho sama neposkytuje. Každý zápis (okrem `GET`, `HEAD` a `OPTIONS`) aplikácia kontroluje vždy, aj na obyčajnom HTTP. Ak prehliadač pošle `Sec-Fetch-Site`, rozhoduje samotná hodnota: `same-origin` alebo `none` prejde, každá iná sa odmietne so stavom 403, aj keď sa `Origin` rovná `Host`. Ak `Sec-Fetch-Site` chýba (napríklad Chromium na adrese v domácej sieti bez HTTPS), musí sa časť hlavičky `Origin` za schémou (`http://`), ak ju prehliadač pošle, rovnať hlavičke `Host`, inak príde 403. Požiadavka bez oboch hlavičiek (`curl`, skripty) prejde. V aplikácii je jeden spoločný účet, bez histórie zmien podľa osôb.
