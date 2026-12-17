# Kniha jázd

Webová aplikácia na evidenciu jázd služobného vozidla: mesačné plány, jazdy, tankovania, report a export do Excelu. Chýbajúce kilometre do cieľového nájazdu vie dopočítať generovaním jázd. Beží ako dva Docker kontajnery (aplikácia a PostgreSQL).

Tento súbor je pre vývojárov a správcov. Návod na prácu s aplikáciou je v [používateľskej príručke](docs/UZIVATELSKA_PRIRUCKA.md), prehľad funkcií v [Funkcionalitách](docs/FUNKCIONALITY.md).

## 1. Spustenie

Potrebuješ Docker s Compose. V adresári s týmto repozitárom:

```bash
cp .env.example .env
```

Potom `.env` otvor a uprav, ešte pred prvým spustením: `POSTGRES_DATA_PATH` (adresár na hostiteľovi), `POSTGRES_PASSWORD`, `APP_USERNAME` a `APP_PASSWORD` (núdzový účet, heslo aspoň 10 znakov, odporúča sa 15 a viac). So vzorovými hodnotami z `.env.example` sa aplikácia nespustí a kontajner sa bude dokola reštartovať. Pravidlá prihlásenia sú v časti Prihlásenie na konci tohto súboru, postup po prechode z 0.7.0 v časti Prechod z 0.7.0.

```bash
mkdir -p /path/to/appdata/kniha-jazd/postgres
docker compose up -d
```

Prvý príkaz vytvorí adresár, ktorý máš v `POSTGRES_DATA_PATH`: cestu v príklade nahraď svojou. Adresár v `POSTGRES_DATA_PATH` musí existovať. Compose si stiahne hotový image z GHCR, nič sa nebuduje lokálne.

Po spustení:

- webové rozhranie: `http://localhost:8014/ui` (aj `/ui/`; adresa `/` presmeruje na `/ui`). Stránka ukáže vlastné prihlasovacie okno, nie okno prehliadača. Prvý raz sa prihlás núdzovým účtom z `APP_USERNAME` a `APP_PASSWORD`, ďalších používateľov založ v `Nastaveniach`.
- dokumentácia API (Swagger): `http://localhost:8014/docs`
- kontrola stavu: `http://localhost:8014/health`

Adresa `/meta` vráti verziu aplikácie a kontaktné e-maily. `/health` a `/meta` odpovedajú aj na `HEAD`.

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
| `APP_USERNAME` | meno núdzového účtu, bez dvojbodky; povinné (alebo cez `APP_USERNAME_FILE`), bez predvolenej hodnoty, bez neho sa aplikácia nespustí | aplikácia |
| `APP_PASSWORD` | heslo núdzového účtu, aspoň 10 znakov (odporúča sa 15 a viac); povinné (alebo cez `APP_PASSWORD_FILE`), bez neho sa aplikácia nespustí | aplikácia |
| `APP_USERNAME_FILE`, `APP_PASSWORD_FILE` | voliteľné: cesta k súboru v kontajneri (Docker secrets), obsah súboru je meno, resp. heslo | aplikácia |
| `APP_PUBLIC_ORIGIN` | voliteľné: adresa, pod ktorou používatelia otvárajú aplikáciu cez HTTPS, napríklad `https://kniha.example.com` (len pôvod, bez cesty) | aplikácia |
| `APP_HASH_CONCURRENCY` | voliteľné: koľko hesiel sa smie hashovať naraz, 1 až 16, predvolene 2 (jedno hashovanie potrebuje asi 64 MiB pamäte) | aplikácia |
| `APP_PORT` | port na hostiteľovi, na ktorom je aplikácia (vnútri kontajnera 8000) | len `docker-compose.yml` |

Aplikácia číta kľúče `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`, `APP_USERNAME`, `APP_PASSWORD`, `APP_USERNAME_FILE`, `APP_PASSWORD_FILE`, `APP_PUBLIC_ORIGIN` a `APP_HASH_CONCURRENCY` (`app/config.py`). Ak chýbajú kľúče databázy, použije predvolené hodnoty vrátane hostiteľa `localhost`, preto musí `POSTGRES_HOST` v Compose ostať `db`.

Pri štarte si aplikácia sama vytvorí tabuľky (aj `users` a `sessions`) a doplní chýbajúce stĺpce. Samostatné migrácie nie sú.

## 3. Bezpečnosť a prevádzka

- Prihlásenie má núdzový účet z prostredia (`APP_USERNAME`, `APP_PASSWORD`) a používateľov založených vo webe, pozri časť Prihlásenie nižšie. Aplikácia beží na obyčajnom HTTP, preto ju nevystavuj do internetu bez reverzného proxy s certifikátom alebo bez obmedzenia prístupu na sieti. Cez obyčajné HTTP putuje heslo pri prihlásení aj cookie relácie bez šifrovania.
- Aplikácia musí bežať ako JEDEN proces uvicornu (Dockerfile to tak robí, bez `--workers`): počítadlo zlých pokusov, čakanie pri mene a fronta hashovania sú v pamäti procesu.
- Heslo v `POSTGRES_PASSWORD` zmeň z hodnoty v `.env.example`.
- Logo nahraté zo súboru sa ukladá do adresára `app/static/uploads` v kontajneri. Compose pre neho nemá zväzok, takže po vytvorení kontajnera nanovo je súbor preč a logo treba nahrať znova. Do zálohy sa ukladá len adresa loga, nie súbor. Logo smie mať najviac 2 MB; väčšie server odmietne s textom `Logo je príliš veľké (najviac 2 MB).` Nové logo zmaže staršie súbory loga s inou príponou. Logo si prehliadač vyžiada znova pri každom načítaní stránky (`Cache-Control: no-cache`, server neodpovedá 304); pri bežnom logu (najviac 2 MB) je to lacné.
- Aplikácia sama neobmedzuje veľkosť nahrávaných dát (logo, import zálohy, import CSV): limit loga 2 MB sa kontroluje až po prijatí nahraného súboru. Ak aplikáciu vystavíš mimo dôveryhodnej siete, nastav limit veľkosti požiadavky na reverznom proxy, napríklad `client_max_body_size 20m;` v nginxe. Aj najväčšia záloha bežnej inštalácie sa do toho vojde.
- Databáza je v adresári `POSTGRES_DATA_PATH`. Zálohuj ju aj JSON zálohou z aplikácie.

## 4. Image a značky na GHCR

Image je `ghcr.io/meotar14/kniha-jazd-mvp`. Pri publikovaní sa nahrá so značkou `latest` a so značkou verzie (napr. `v0.6.7`), keď sa pošle git značka `vX.Y.Z`. Workflow je v `.github/workflows/docker-publish.yml` a dá sa spustiť aj ručne. Compose používa `latest`.

## 5. Čo aplikácia robí

- Eviduje autá (ŠPZ, model, spotreba, objem nádrže, hlavný vodič), vodičov a zákazníkov so vzdialenosťou od základne. Auto môže mať vlastný zoznam zákazníkov.
- Eviduje mesačný plán na auto a mesiac (základná adresa, stav tachometra na začiatku a na konci), tankovania a jazdy (aj viacdňové).
- Generuje chýbajúce jazdy do cieľového nájazdu plánu. Uprednostňuje pracovné dni, vynecháva sviatky a dni s ručnými jazdami, zohľadňuje dátumy tankovaní. Voliteľne vyčlení podiel súkromných km (rozhranie ponúka 10 %).
- Ráta report: cieľ, evidované a súkromné km, natankované litre, odhadovanú a priemernú spotrebu.
- Ukazuje pri ručných jazdách informatívny odhad paliva. Nie je to účtovný údaj, neukladá sa a nie je v exportoch.
- Exportuje jazdy do CSV a Excelu (`Jazdy plánu (Excel)` je šablóna knihy jázd s hárkami `MM_<rok>`, každý mesačný hárok má nastavenú tlač (A4 na šírku, jedna strana na šírku, riadky 5 až 6 sa opakujú), `Export filtrovaných jázd (Excel)` je jednoduchý zošit s jedným hárkom `Kniha jázd`; vo vlastnostiach súborov Excelu je ako autor aj posledný editor len `Kniha jázd`, mená autorov šablóny sa v exportoch nenesú), plán s tankovaniami (`Plán s tankovaniami (Excel)`, šablóna s hárkom `Tankovania`) a report do CSV (`Report (CSV)`).
- Importuje zákazníkov z CSV (najviac 2 MB a 1000 dátových riadkov, kódovanie UTF-8; názov najviac 128 a adresa najviac 256 znakov, duplicity v súbore sa hlásia ako chyby riadku).
- Zálohuje a obnovuje údaje po sekciách do JSON. Používatelia a relácie v zálohe nie sú.
- Prihlasuje núdzový účet a používateľov z webu v rolách Správca a Používateľ.
- Má štátne sviatky Slovenska a vlastné dni voľna.

Čo aplikácia nerobí: nepracuje s viacerými firmami, nezapisuje čas jazdy (stĺpce „doba jazdy“ v šablóne ostávajú prázdne), ani nepočíta daňové či účtovné údaje.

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
- V stránke (`Nastavenia`, `Záloha a obnova`, `Import`) je voľba `Nahradiť existujúce jazdy a tankovania` na začiatku vypnutá a sekcie sú zaškrtnuté všetky. Riadok pod voľbou vždy hovorí, čo sa pri aktuálnom výbere stane: bez voľby sa vybrané sekcie zlúčia bez mazania, s voľbou a niektorými sekciami sa nahradia jazdy a tankovania z plánov v súbore a ostatné sekcie sa zlúčia, s voľbou a všetkými ôsmimi sekciami ide o úplnú obnovu (červený riadok). Rovnaký text je v otázke pred spustením. Úplná obnova vyžaduje úplnú zálohu, neúplný súbor server odmietne a nič nezmení. Pozor: v API je `replace_existing` predvolene `true`.
- Používatelia a relácie (tabuľky `users` a `sessions`) nie sú sekciou zálohy. Obnova ich nikdy nemení ani nemaže, ani pri úplnej obnove.
- Číslo zapísané ako reťazec JSON alebo ako logická hodnota, ktoré sa nedá prečítať alebo nie je konečné, server odmietne s 400 pred akýmkoľvek zápisom a pomenuje sekciu, riadok a pole. Holé tokeny JSON NaN, Infinity, -Infinity a 1e999 odmietnu celý súbor bez udania miesta (`Súbor zálohy obsahuje neplatné číslo (NaN alebo nekonečno). Nič sa nezmenilo.`). Každá vybraná sekcia v súbore musí byť zoznam záznamov (prázdny zoznam `[]` je platný) a `meta.sections` zoznam, inak 400 s názvom sekcie a nič sa nezmení. Export s takým záznamom sa nevytvorí (409) a pomenuje prvý chybný záznam. Iná chyba importu dá všeobecný text `Import zálohy zlyhal: súbor zálohy má neplatný obsah. Nič sa nezmenilo.`, podrobnosti sú len v logu servera Ak databáza neodpovedá, server odpovie 503 `Databáza neodpovedá, skús to znova. Nič sa nezmenilo.`
- Import beží v jednej transakcii: pri chybe sa nič nezmení.

## 8. Testy

Testy bežia lokálne, na vymyslených dátach, v pamäti (SQLite), bez servera a bez siete. Z koreňa repozitára:

```bash
python -m pytest
```

Závislosti sú v `requirements-dev.txt`. Podrobnosti sú v `tests/README.md`. Celú sadu spustíš príkazom `pytest` (časť skúša stránku v Node, treba `node`; test s LibreOffice sa preskočí, ak `soffice` nie je).

## Prihlásenie

Stránka má vlastné prihlasovacie okno (nie okno prehliadača). Prihlásiť sa dá dvoma spôsobmi:

- **Núdzový účet** z prostredia stacku (`.env`, v Portainere premenné stacku). Je to stály záložný kľúč a vždy je Správca. Nikde sa neukladá do databázy a v `Nastaveniach` je len zobrazený.
  - `APP_USERNAME` a `APP_PASSWORD`, alebo `APP_USERNAME_FILE` a `APP_PASSWORD_FILE` (cesta k súboru v kontajneri; obsah súboru je hodnota, koncový nový riadok sa odreže). Ak sú nastavené obe možnosti, vyhrá obyčajná premenná (prázdna sa počíta ako nenastavená). Súbor sa musí dať prečítať a nesmie byť prázdny, inak sa aplikácia nespustí.
  - Meno nesmie byť prázdne ani obsahovať dvojbodku. Heslo má mať aspoň 10 znakov, inak sa aplikácia nespustí. Heslo s 10 až 14 znakmi sa prijme, ale pri štarte sa do logu zapíše upozornenie: meno núdzového účtu sa dá zistiť (je v zozname používateľov v `Nastaveniach`), takže jeho jedinou ochranou je heslo. Použi 15 a viac znakov, náhodne.
  - Núdzový účet sa nikdy nezamkne. Zlé pokusy majú spoločný rozpočet (1 za sekundu, najviac 30 za minútu): nad rozpočet server odpovie 429 s hlavičkou `Retry-After`, správne heslo prejde vždy.
  - Mení sa len v prostredí stacku a stack sa potom nasadí znova. Pri každom štarte sa relácie núdzového účtu zrušia.
  - V hesle používaj písmená, číslice a znaky `-_.`. Znak `$` si vykladá Compose (pre doslovný `$` napíš `$$`) a v súbore `.env` sa pokazí `#`, úvodzovky aj medzery na okrajoch.
- **Používatelia z webu.** Správca ich zakladá v `Nastaveniach`, v karte `Používatelia`: meno (3 až 32 znakov, písmená bez diakritiky, číslice, `.`, `_`, `-`, jedinečné bez ohľadu na veľkosť písmen, nie meno núdzového účtu), rola a heslo (aspoň 15 znakov, najviac 1024 bajtov). Heslo, ktoré nastavil správca, je dočasné: používateľ si pri prvom prihlásení musí zvoliť vlastné (do tej doby server odpovedá 403 `Najprv si zmeň heslo.` na všetko okrem `/auth/*`). Vlastné heslo si používateľ mení v `Môj účet` (`POST /auth/password`; zmena ukončí jeho ostatné relácie). Správca môže používateľa vypnúť, nastaviť mu nové heslo (ukončí jeho relácie), zrušiť mu čakanie, zmazať ho a zmeniť rolu. Seba nesmie vypnúť, zmazať ani zmeniť na Používateľa a vlastné heslo mení v `Môj účet`.
  - Po 10 zlých heslách pre jedno meno sa toto meno na 60 sekúnd zamkne (aj pre správne heslo). Čakanie je v pamäti procesu a správca ho môže zrušiť (`Odomknúť`). Stránka počas čakania formulár neblokuje: odpočítavanie je len informácia a každé odoslanie ide na server, ktorý odpovie hneď. Zlé prihlásenie sa pred odpoveďou 401 zdrží asi o sekundu a odpovie rovnako pre neznáme meno, vypnutého používateľa aj zlé heslo. Keď je fronta hashovania plná (2 bežia, 4 čakajú), odpoveď je 429 `Server je zaneprázdnený, skús to za chvíľu.`

Roly: **Správca** (`admin`) môže všetko. **Používateľ** (`user`) vedie knihu jázd (jazdy, plány, tankovania, zákazníci, exporty, generovanie) a číta zoznamy. Len pre Správcu sú tieto cesty (rovnaký zoznam je v `tests/test_roles.py`):

- `GET /users`, `POST /users`, `PUT /users/{id}`, `PUT /users/{id}/password`, `POST /users/{id}/unlock`, `DELETE /users/{id}`,
- `GET /backup/export`, `POST /backup/import`,
- `PUT /settings`, `POST /settings/logo`,
- `POST /vehicles`, `PUT /vehicles/{id}`, `DELETE /vehicles/{id}`, `POST /vehicles/bulk-delete`,
- `POST /drivers`, `PUT /drivers/{id}`, `DELETE /drivers/{id}`, `POST /drivers/bulk-delete`,
- `POST /holidays`, `DELETE /holidays/{id}`.

Používateľ dostane na ne 403 `Na túto akciu treba oprávnenie správcu.` Rola sa číta z databázy pri každej požiadavke, takže zmena roly, vypnutie aj zmazanie platia hneď.

### Relácie a cookie

Po prihlásení (`POST /auth/login`) server nastaví cookie `kj_session` (`HttpOnly`, `SameSite=Strict`, `Path=/`, platnosť 30 dní). V databáze (tabuľka `sessions`) je len SHA-256 hodnoty cookie. Relácia vyprší po 7 dňoch nečinnosti alebo po 30 dňoch od prihlásenia; stránka vtedy ukáže prihlasovacie okno s textom `Platnosť prihlásenia vypršala.` Odhlásenie (`POST /auth/logout`, v stránke `Odhlásiť` v ponuke používateľa) reláciu zmaže a vždy odpovie 204, aj keď databáza nie je dostupná: stránka vtedy zabudne cookie, ale skopírovaný token ostane platný až do vypršania relácie. Odpovede s osobnými údajmi (`/auth/*`, `/users`, `/settings`, záloha, exporty CSV a Excel) majú `Cache-Control: no-store`, prehliadač ich neukladá do pamäte. Všetkých odhlásiš tak, že zmažeš riadky z tabuľky `sessions` (relácie núdzového účtu zruší aj reštart aplikácie).

Príznak `Secure` sa na cookie pridá, keď požiadavka prišla cez HTTPS, alebo keď je nastavené `APP_PUBLIC_ORIGIN` s `https://` a hlavička `Host` sa rovná tomuto pôvodu (pre reverzný proxy, ktorý schéme nepovie). Cez obyčajné HTTP cookie `Secure` nemá a ide nešifrovane. `APP_PUBLIC_ORIGIN` slúži aj na porovnanie `Origin` pri zápisoch (celý pôvod vrátane schémy).

### Otvorené cesty a HTTP Basic

Každá odpoveď okrem obalu stránky (`/ui`), súborov `/assets`, `/health`, `/meta` a `/` nesie `Cache-Control: no-store`, aj chyby 401, 403, 404 a 422 (výnimka je neočakávaná chyba servera 500, tá nemá žiadnu hlavičku o ukladaní), takže ich neukladá ani spoločná vyrovnávacia pamäť, ani prehliadač pri návrate späť. Každé číselné pole v požiadavke musí byť konečné číslo: NaN, Infinity a 1e999 server odmietne s 422 `Zadaj konečné číslo.`

Bez prihlásenia sú otvorené len: `GET` a `HEAD` na `/health` a `/meta` (bez parametrov v adrese), na `/ui`, `/ui/` a `/` (`/` presmeruje na `/ui`), a `POST /auth/login`, `POST /auth/logout`, `GET /auth/session`. Všetko ostatné vrátane `/docs`, exportov a zálohy odpovie 401 `Treba sa prihlásiť.`; ak nebolo poslané nič, bez čakania.

HTTP Basic prijíma server už len pre núdzový účet, mlčky (bez hlavičky `WWW-Authenticate`, takže prehliadač nikdy neukáže vlastné okno). Hodí sa pre skripty: `curl -u meno:heslo http://localhost:8014/trips`. Platná cookie má prednosť. Heslo sa pri Basic posiela len zakódované (base64) a cez HTTP ho prečíta ten, kto sieť odpočúva. Šifrovanie (napríklad `tailscale serve` alebo proxy s certifikátom) je samostatná vrstva navyše.

Každý zápis (okrem `GET`, `HEAD` a `OPTIONS`) aplikácia kontroluje vždy, aj na obyčajnom HTTP. Ak prehliadač pošle `Sec-Fetch-Site`, rozhoduje samotná hodnota: `same-origin` alebo `none` prejde, každá iná sa odmietne so stavom 403 `Požiadavka z inej stránky sa nepovolila.` Ak `Sec-Fetch-Site` chýba, musí sa časť hlavičky `Origin` za schémou, ak ju prehliadač pošle, rovnať hlavičke `Host`, inak príde 403. Požiadavka bez oboch hlavičiek (`curl`, skripty) prejde. Táto kontrola ide pred kontrolou údajov. Aplikácia nezaznamenáva zmeny podľa osôb; do logu kontajnera sa píšu len riadky o prihlásení, zakladaní a zmenách používateľov (bez hesiel).

## Prechod z 0.7.0

- Čo sa mení: pribudne prihlasovacie okno stránky, používatelia a roly vo webe, relácie v databáze. Pri prvom štarte sa vytvoria tabuľky `users` a `sessions`, údaje knihy jázd sa nemenia.
- Čo nastaviť: nič povinné. Doterajšie `APP_USERNAME` a `APP_PASSWORD` ostávajú ako núdzový účet. Voliteľne `APP_PUBLIC_ORIGIN` (ak sa aplikácia otvára cez HTTPS pred reverzným proxy).
- `docker-compose.yml` z tohto repozitára už odovzdáva nové premenné ako `${PREMENNÁ:-}` a nehlási chybu pri prázdnom `APP_USERNAME`, ak je zadaný súbor. Ak máš VLASTNÝ súbor Compose (napríklad stack v Portaineri), pridaj do prostredia služby `api` riadky `APP_USERNAME_FILE`, `APP_PASSWORD_FILE`, `APP_PUBLIC_ORIGIN` a `APP_HASH_CONCURRENCY` (každý v tvare `NÁZOV: ${NÁZOV:-}`), ak ich chceš používať. Bez nich zostane všetko pri starom.
- Prehliadač, ktorý si zapamätal staré prihlasovacie okno, posiela uložené Basic údaje ďalej. Pre núdzový účet to funguje; aby sa objavilo prihlasovacie okno stránky, zavri prehliadač a otvor stránku znova.
- Návrat: ak je potrebný, nasaď image so značkou `v0.7.0`. Tabuľky `users` a `sessions` ostanú v databáze nevyužité a 0.7.0 ich nepoužíva.

## Ďalšie zmeny 0.8.0 viditeľné pre prevádzku a API

- Rok ako parameter (`GET /holidays`, `GET /month-plans`, `GET /trips`, `GET /trips.csv`, `GET /trips.xlsx`) musí byť od 1970 do 2100, inak 422. Štátne sviatky sa mimo toho rozsahu nedopĺňajú.
- Pri zápise aj úprave auta a vodiča sa ŠPZ a číslo preukazu porovnávajú bez ohľadu na veľkosť písmen a medzery na okrajoch (409 ako doteraz); uložená hodnota sa očistí od medzier na okrajoch, hodnota len z medzier je 422.
- Import zákazníkov z CSV: názov najviac 128 a adresa najviac 256 znakov, duplicita riadku v súbore je chyba riadku. Odpoveď má okrem doterajších kľúčov `errors_total` (počet záznamov o problémoch) a `problem_rows` (počet riadkov s problémom); `errors` ukazuje prvých 100 záznamov.
- Excel: každý mesačný hárok knihy jázd (aj bez plánu) má oblasť tlače, A4 na šírku, jednu stranu na šírku, opakované riadky 5 až 6; hárok `Tankovania` má šírky stĺpcov, A4 na šírku a opakovaný prvý riadok. Opravené sú texty šablóny (`ŠPZ:`, `Mesiac:`, `Súhrn:`, `Prejdené km:`), vzorec `G40` a dlhé texty sa v bunkách zmenšujú (`shrink_to_fit`). Prázdny názov firmy nechá bunku `J2` prázdnu. Výsledok na konkrétnej tlačiarni ani v Exceli nezaručujeme.
- Stiahnutie exportov ide v stránke cez prihlásenú reláciu a uloží sa ako súbor, nie do novej karty.

## Čítanie bločkov (OCR)

Od verzie 0.9.0 vie okno `Tankovanie` predvyplniť formulár z fotky alebo PDF bločku. Funkcia je v predvolenom stave VYPNUTÁ: kým ju prevádzkovateľ nezapne, aplikácia sa správa ako 0.8.0 (okrem kalendára dátumu, pozri nižšie) a tlačidlo na čítanie sa vôbec neukáže.

### Ako to funguje
- Používateľ vyberie alebo odfotí bloček. Súbor a text z neho prečíta Mistral (OCR a malý jazykový model). Náš kód potom každú hodnotu skontroluje (musí sa nájsť v prečítanom texte, dátum sa číta deň-mesiac-rok, litre × cena za liter sa musí zhodovať so sumou v rámci zaokrúhlenia, znamienko sa berie zo strany, slová ako storno a vrátenie, jednotka, mena a krajina) a všetko pochybné označí. Presnosť čítania nezaručujeme: používateľ vždy kontroluje označené hodnoty.
- Zľava (od verzie 0.9.1): suma sa predvyplní ako cena, ktorú si ZAPLATIL, nie cena paliva pred zľavou. Model prečíta riadok paliva, zľavu a zaplatenú sumu a náš kód ich porovná (cena paliva − zľava = zaplatená suma, v rámci zaokrúhlenia na centy); cena po zľave je VŽDY označená na kontrolu (oranžová) s vysvetlením a číslami, aj keď to sedí presne na centy a zľava aj zaplatená suma stoja na bločku samy na svojom riadku; sumu predvyplníme ako zaplatenú, ale kód nevie dokázať, že ide o správne riadky. Vysvetlenie je inak širšie, keď to nesedí (zľava bez jasne vytlačenej zaplatenej sumy, iná zaplatená suma pri nákupe aj iného tovaru, zaplatená suma nižšia než cena paliva bez zľavy). Zľava, ktorá nie je menšia než cena riadku paliva (alebo nie je kladná), nie je zľava: berie sa, akoby ju model nenašiel (obyčajný bloček, kde model vrátil celkovú sumu ako zľavu, ostane bez označenia). Na slove zľavy nezáleží (`Úprava ceny`, `Rabatt`, `Sconto`...). Pri storne sa zľava nepočíta. Aj keď model zľavu nenájde, záporná suma za riadkom paliva urobí sumu oranžovou.
- Formulár sa len PREDVYPLNÍ. Používateľ hodnoty skontroluje a tankovanie uloží bežným tlačidlom; bez jeho potvrdenia sa nič neuloží.
- Server z bločku nič neukladá (ani obrázok, ani text, ani hodnoty). Zoznam návrhov drží len stránka v prehliadači, kým je okno otvorené.
- Na jedno nahratie môže byť viac bločkov (viac na strane, viac strán v PDF); stránka ich ukáže ako zoznam a každý sa ukladá zvlášť.

### Ako to zapnúť
Čítanie sa zapne, len keď platí OBOJE: je nastavený kľúč Mistral API A `SCAN_ZDR_CONFIRMED=1`. `SCAN_ZDR_CONFIRMED=1` je tvoje vlastné vyhlásenie, že v organizácii Mistral je vypnuté uchovávanie dát (zero data retention); aplikácia to nevie overiť. Bez tohto vyhlásenia ostane čítanie vypnuté, aj keď kľúč je.

| Kľúč | Význam | Predvolene |
| --- | --- | --- |
| `MISTRAL_API_KEY` | kľúč Mistral API priamo v prostredí | prázdne (vypnuté) |
| `MISTRAL_API_KEY_FILE` | cesta k súboru s kľúčom v kontajneri (odporúčané) | prázdne |
| `SCAN_ZDR_CONFIRMED` | `1` = potvrdzuješ vypnuté uchovávanie dát u Mistralu; iná hodnota čítanie nezapne | prázdne (vypnuté) |
| `MISTRAL_REGION` | `global` (`api.mistral.ai`) alebo `eu` (`api.eu.mistral.ai`); iná hodnota zastaví spustenie | `global` |
| `SCAN_OCR_MODEL` | model na prečítanie textu | `mistral-ocr-4-1` |
| `SCAN_EXTRACT_MODEL` | model na vytiahnutie hodnôt z textu | `mistral-small-2603` |
| `SCAN_MAX_BYTES` | najväčšia veľkosť nahraného súboru v bajtoch; od 1 do 16777216 (16 MB), neplatná hodnota zastaví spustenie | `8388608` (8 MB) |

- Nastav buď `MISTRAL_API_KEY`, alebo `MISTRAL_API_KEY_FILE`; keď sú nastavené obe, aplikácia sa nespustí.
- Odporúčaný je súbor (`MISTRAL_API_KEY_FILE`), pripojený do kontajnera len v službe `api`. Kľúč napísaný priamo v `.env` sa dostane aj do prostredia kontajnera `db`, lebo aj ten číta rovnaký `.env`. Je to známe a prijaté obmedzenie.
- Skutočný kľúč nikdy nedávaj do repozitára. `docker-compose.yml` odovzdáva nové premenné ako `${PREMENNÁ:-}`; ak máš vlastný súbor Compose, pridaj ich do prostredia služby `api`.
- Zapnutie zistíš v odpovedi `GET /auth/session` (`features.scan`), pozri nižšie.

### Čo opúšťa server
- Nahratý súbor a text z neho idú na nastavený hosť Mistral (`api.mistral.ai` alebo `api.eu.mistral.ai`), nikam inam. Spojenie je cez TLS s overovaním certifikátu, aplikácia neriadi premennými proxy (`HTTPS_PROXY` a podobné sa nečítajú) a nenásleduje presmerovania. Kľúč sa posiela len na tento hosť.
- Do logu kontajnera sa píše riadok o každom čítaní: stav, výsledok, počet strán, návrhov, bločkov, ktoré nie sú palivo, počet označených a chýbajúcich hodnôt, počet zlyhaných strán a trvanie v milisekundách. Nikdy sa nezapíše text bločku, hodnoty z neho ani kľúč.
- Čo Mistral s dátami robí, určuje nastavenie tvojej organizácie u Mistralu, nie táto aplikácia. Čítanie nie je určené na dôverné bločky nad rámec toho, čo prevádzkovateľ akceptuje poslať Mistralu. Stránka to používateľovi píše pri tlačidle.

### Prevádzka
- Reverzný proxy alebo HTTPS vstup musí pustiť telo požiadavky aspoň v nastavenej veľkosti `SCAN_MAX_BYTES`, napríklad `client_max_body_size 16m;` v nginxe (predvolený nginx pustí len 1 MB a fotka by sa odmietla ešte pred aplikáciou).
- Jedno bežiace čítanie potrebuje v pamäti približne štvornásobok veľkosti tela požiadavky. Naraz bežia najviac 2 čítania a najviac 2 ďalšie čakajú; ďalšie dostanú odpoveď 429 (`busy`, `Retry-After: 3`).
- Celé čítanie (čakanie vo fronte, načítanie súboru, volania na Mistral) má časový limit 90 s, potom odpoveď 504 (alebo 429, ak ešte čakalo vo fronte).
- Na jedno nahratie najviac 8 strán PDF a najviac 40 bločkov. Väčšia fotka než 8 MB sa v prehliadači zmenší na JPEG; PDF sa nezmenšuje a o jeho veľkosti rozhoduje server.
- Mistral účtuje čítané strany. Nastav si v konzole Mistral limit výdavkov; táto dokumentácia neuvádza ceny.
- Keď je čítanie vypnuté: `POST /refuels/scan` odpovie 404, stránka tlačidlo čítania nezobrazí a celé okno `Tankovanie` je ako v 0.8.0 (okrem kalendára).

### Známe obmedzenia
- Zľava: ak je zaplatená suma jasne vytlačená a rovná sa cene riadku paliva (na centy), riadok nič nezmenšilo a suma, ktorú model označí ako zľavu (DPH, základ DPH, cena za liter, litre), sa nepočíta (výnimka: suma vytlačená so znamienkom mínus). Bez jasne vytlačenej zaplatenej sumy sa taká suma (menšia než cena paliva) nedá štrukturálne vyvrátiť a cena ostane označená na kontrolu. Platí to len vtedy, keď je suma riadku paliva vytlačená ešte raz na neskoršom riadku (celkom, platba).
- Zľava vytlačená bez znamienka mínus, ktorú model zadá, a zaplatená suma, ktorá sa náhodou rovná cene riadku paliva (napríklad zľava 5,00 a iný tovar za 5,00 na tom istom bločku), ostane nepovšimnutá: cena sa predvyplní bez označenia.
- Ak model na obyčajnom bločku bez zľavy zle prečíta naraz „zľavu“ (napríklad celkovú sumu) aj „zaplatenú sumu“ (napríklad základ DPH z tabuľky), cena sa predvyplní ako ten základ a je označená na kontrolu (oranžová); hodnotu treba porovnať s bločkom.
- Zľava vytlačená BEZ znamienka mínus a bez toho, aby ju model našiel, sa nedá rozpoznať (kód nečíta slová): suma ostane cenou riadku paliva bez označenia.
- Zľava: bloček s dvoma rôznymi zľavovými riadkami k palivu alebo so zľavou za body zaplatenou zvlášť sa môže ukázať ako označená suma (model dá jednu zľavu, zaplatená suma je iná); riadok paliva, ktorého suma je už po zľave a cena za liter pred zľavou, sa nerozpozná ako zľava a ostane označený pre nesúlad litre × cena. Potvrdenka z terminálu vrátená modelom ako druhý bloček (rovnaká suma, bez litrov) je označená ako možný duplikát, nie zahodená.
- Ak model zamení zľavu a zaplatenú sumu (napríklad zľava 71,00 a zaplatené 9,00 pri riadku paliva 80,00), cena sa predvyplní ako rozdiel riadku a zľavy (tu 9,00), vždy označená na kontrolu (oranžová); text označenia vtedy neuvádza čísla ("zaplatená suma nie je jasne vytlačená"). Hodnotu treba porovnať s bločkom.
- Dva bločky na jednej strane (alebo fotke) s rovnakou sumou riadku paliva na cent: bloček BEZ zľavy môže dostať cenu po zľave toho druhého (označenú na kontrolu, s textom o zápornej sume); ostatné polia sú v poriadku.
- V zozname bločkov a v prehľade "Spolu" sa ukazuje cena riadku paliva tak, ako je vytlačená na bločku (napr. 80,00); pole ceny vo formulári má zaplatenú sumu (71,00). Vysvetlenie je v texte označenia pri cene.
- Keď model vráti základ DPH namiesto sumy paliva (napr. 57,72), cena sa predvyplní tak, ako ju model vrátil, označená na kontrolu pre nesúlad litre × cena (rovnako ako v 0.9.0).
- Na strane s bločkami z viacerých krajín stránka nevie povedať, ktorý bloček je zahraničný: krajina je označená na kontrolu a políčko `Tankovanie v zahraničí` sa nenastaví samo.
- Zlý dátum zo susedného bločku na strane s viacerými bločkami sa nezistí.
- Doklad o vrátení (storno), na ktorom sú sumy vytlačené bez znamienka a bez slova o vrátení, sa nerozpozná.
- Pomlčka s medzerami po obyčajnom slove (`Suma - 69,39`) sa číta ako oddeľovač, nie ako mínus.
- Veľké `SI` (napríklad v texte `NECHAJTE SI`) sa môže prečítať ako označenie krajiny; následok je len označená krajina.
- Zápis jednotky ako `ℓ` alebo iný nezvyčajný zápis dá označené litre (hodnota ostane vyplnená).
- Správanie fotiek zo Safari a iPhonu (HEIC, otočenie) a skutočné správanie opravy bunky v Exceli a pri tlači správcovia NEOVERILI.
- Ten istý súbor prečítaný dvakrát môže dať odlišné hodnoty.
- Slovo `Dátum tlače` samo na riadku nad dátumom sa rozpozná len vtedy, keď je riadok nad dátumom len tento popis.
- Každý bloček na strane s viacerými krajinami je označený na kontrolu pri krajine; tak je to určené.
- Popis tlače alebo splatnosti s ďalšími slovami samotný na riadku nad dátumom (`Printed on`, `Due on`, `Dátum a čas tlače`, `Fälligkeitsdatum`, `Splatné do`; to isté platí pre `Datum tisku`, `Vytištěno` a `Faelligkeit`) sa nerozpozná: takýto dátum môže vyzerať v poriadku; porovnaj ho s bločkom.
- Názov predajne alebo stanice, ktorý je slovom popisu (`Print`, `Tlač`, `Due`), do 30 znakov pred dátumom na TOM ISTOM riadku označí dátum oranžovo.
- Hlavička v dvoch stĺpcoch, napríklad `Dátum | Splatnosť` nad dvoma dátumami, označí oranžovo oba dátumy (stránka nerozlíši stĺpce).
- `Zmena <suma> <dátum>` na JEDNOM riadku (vrátené drobné pred dátumom) označí dátum oranžovo.
- Kompaktné pole dátumu a okná používajú CSS selektor `:has()` (Safari 15.4+, Firefox 121+, Chrome 105+): v starších prehliadačoch ukáže karta so zoznamom bločkov šírku 600 px namiesto 760 px.
- Označenie celého textu dátumu pri vstupe do poľa používa `select()`, čo na starších iOS nemusí fungovať.
- Po prepnutí na stránku z iného okna sa v zameranom poli dátumu označí aj rozpísaný dátum; ďalšie písanie ho prepíše.
- Vysvetlenia pri čítaní bločku (dôvod oranžovej značky, upozornenia) sa ukážu až po podržaní kurzora na značke alebo na riadku „Porovnaj hodnoty s bločkom“, alebo po ťuknutí či Enter/medzerníku; tooltip potrebuje myš, na dotyku a klávesnici ostáva ťuknutie. Vždy viditeľné ostávajú upozornenie na chýbajúci plán, veta, že tankovanie už existuje, červené riadky chýb a upozornenia bločku, ktorý nemá žiadne oranžové pole.
- Pri konci dvojstĺpcového okna na počítači maska pod tlačidlom uloženia môže orezať dolný okraj rámika (zameranie klávesnicou) tlačidiel `Preskočiť` a `Späť na zoznam`.
- Čistenie pamäte po čítaní: bloček sa nikam neukladá a po skončení požiadavky sa uvoľní; pamäť sa uvoľní, nie vynuluje, a systém môže stránky ponechať procesu (best effort). Odmietnuté nahratie (napríklad zlý typ súboru) môže zostať v pamäti webového servera najviac do zatvorenia spojenia (niekoľko sekúnd).

## Ďalšie zmeny 0.9.0 viditeľné pre prevádzku a API

- Nová cesta `POST /refuels/scan` (obe roly, relácia a ochrana zápisu ako inde). Telo je samotný súbor (nie multipart), hlavička `Content-Type` je `image/jpeg`, `image/png`, `image/webp` alebo `application/pdf`; voliteľný parameter `vehicle_id` slúži len na upozornenie na možný duplikát. Odpoveď 200 má `drafts` (po stranách a poradí; pri každom `fields`, `seen`, `marks`, `reasons`, `warnings`, `possible_duplicate`), `non_fuel_skipped`, `pages` a `page_errors`. Server nič neukladá.
- Stavy: 400 prázdny súbor; 401 neprihlásený; 403 treba najprv zmeniť heslo; 404 čítanie nie je zapnuté; 413 súbor je väčší než `SCAN_MAX_BYTES` (text uvádza nastavený limit); 415 iný typ súboru alebo obsah nezodpovedá typu; 422 viac než 8 strán PDF alebo viac než 40 bločkov; 429 čítanie je zaneprázdnené (`busy`, `Retry-After: 3`); 502 nesprávne nastavený kľúč, chýbajúci kredit alebo odpoveď, ktorú sa nepodarilo spracovať; 503 Mistral je preťažený (`Retry-After`); 504 prekročený limit 90 s. Strana, ktorá sa nepodarila, nie je chyba celého čítania: je v `page_errors`.
- `GET /auth/session` a odpoveď `POST /auth/login` majú nový kľúč `features`: `{"scan": false}` alebo `{"scan": true, "scan_host": "api.mistral.ai"}` (alebo `api.eu.mistral.ai`). Stránka podľa neho ukáže alebo schová tlačidlo čítania. Kľúč Mistral sa nikde neukáže.
- Excel, hárok `Tankovania`: mesto, ktoré začína znakom `=`, sa zapíše ako text, nie ako vzorec. Správanie v skutočnom Exceli a pri tlači správcovia neoverili.
- Nový kalendár dátumu: polia s dátumom majú textové pole a tlačidlo kalendára (deň-mesiac-rok, týždeň od pondelka); pod ním ostáva skutočné pole `type="date"` s hodnotou v ISO tvare. Nové premenné nie sú.
- `docker-compose.yml` a `.env.example` majú nové voliteľné premenné čítania bločkov (tabuľka vyššie).
