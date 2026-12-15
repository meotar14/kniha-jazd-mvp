# Kniha jázd MVP (Docker)

Backend pripravený pre Docker na evidenciu jázd a automatické dopočítanie jázd na konci mesiaca.

## 1. Spustenie

```bash
cd kniha-jazd-mvp
cp .env.example .env
mkdir -p /path/to/appdata/kniha-jazd/postgres
docker compose up -d
```

V `.env` nastav hlavne:

```env
POSTGRES_DATA_PATH=/path/to/appdata/kniha-jazd/postgres
APP_PORT=8014
POSTGRES_DB=kniha_jazd
POSTGRES_USER=kniha_user
POSTGRES_PASSWORD=strong_password_here
```

API beží na:

- `http://localhost:8014`
- Swagger docs: `http://localhost:8014/docs`
- Web UI: `http://localhost:8014/ui`

## 2. Čo systém vie

- Evidencia vozidla, vodiča, zákazníkov a ich vzdialenosti od základne
- Možnosť nastaviť autu hlavného vodiča, ktorý sa pri novom mesačnom pláne predvyplní automaticky
- Evidencia objemu nádrže na vozidle + kontrola, aby tankovanie neprekročilo kapacitu nádrže
- Pri tankovaní je možné vybrať vozidlo a dátum, plán sa priradí automaticky podľa mesiaca
- Evidencia mesačného plánu (`start_odometer_km`, `end_odometer_km`)
- Počas bežiaceho mesiaca môže zostať `end_odometer_km` prázdne; systém ho dočasne uloží rovnako ako `start_odometer_km`, aby sa dali evidovať tankovania a plán priebežne dopĺňať
- Pri novom mesačnom pláne sa vie predvyplniť počiatočný stav km z koncového stavu predchádzajúceho mesiaca rovnakého auta
- Základná adresa sa vie predvyplniť z predchádzajúceho plánu rovnakého auta a vodiča
- Backend vie prázdny `start_odometer_km` dopočítať aj na strane servera z predchádzajúceho plánu, ak existuje
- Evidencia tankovaní
- Ručný zápis jázd
- Automatické generovanie chýbajúcich jázd na dorovnanie celkových km (preferencia pracovných dní)
- Mesačný report s porovnaním odhadovanej spotreby a tankovania
- Export jázd a reportu do CSV + export jázd do Excelu (.xlsx)
- Export mesačného plánu do jedného Excelu (jazdy všetkých mesiacov roka pre vybrané vozidlo a navyše hárok `Tankovania` s tankovaniami za celý rok)
- Voliteľné zohľadnenie 10 % súkromných km mimo evidencie jázd
- Generované súkromné jazdy sa zobrazujú v zozname jázd aj v exportoch ako samostatné položky typu `Súkromná jazda`
- Editácia a mazanie záznamov priamo z tabuliek (vozidlá, vodiči, zákazníci, plány, jazdy, tankovania)
- Editácia všetkých entít cez plný formulár v modálnom okne
- Výrazné potvrdenie uloženia po vytvorení auta, vodiča, zákazníka, plánu, jazdy a tankovania
- Triedenie zákazníkov podľa mena, vzdialenosti, dátumu vytvorenia a dátumu úpravy
- Vozidlo môže používať vlastný číselník zákazníkov oddelený od globálneho číselníka
- Hromadné označovanie a odznačovanie zákazníkov vhodných pre generovanie
- Výber viacerých riadkov v tabuľkách a hromadné mazanie
- Filter plánov a jázd podľa auta, vodiča, roka a mesiaca
- Export len ručných alebo len generovaných jázd
- Rozhranie Mesačný sprievodca: horná navigácia Mesiac, Jazdy, Evidencia, Nastavenia; výber vozidla a mesiaca určuje plán, súhrn plánu z reportu, kroky Plán, Jazdy a tankovania, Kontrola, Export
- Záložka Nastavenia: názov spoločnosti, IČO, logo, adresa sídla/základne
- Nahrávanie loga aj zo súboru (nielen cez URL)
- Import zákazníkov z CSV + mapovanie stĺpcov + dôvody zlyhania po riadkoch
- Generátor jázd zohľadňuje dátumy tankovania a preferuje pracovné dni
- Generátor sa vyhýba aj štátnym sviatkom a zadaným dňom pracovného voľna
- Export a import zálohy po sekciách (nastavenia, autá, vodiči, zákazníci, plány, jazdy, tankovania, sviatky)
- Úplná obnova zo zálohy alebo bezpečné doplnenie/aktualizácia vybraných sekcií

## 3. Odporúčaný postup

1. Vytvor vozidlo (`/vehicles`) a vodiča (`/drivers`)
2. Nahraj zoznam zákazníkov (`/customers`)
3. Vytvor mesiac (`/month-plans`)
4. Zapíš reálne tankovania (`/refuels`) a prípadne ručné jazdy (`/trips`)
5. Spusti generovanie (`POST /month-plans/{id}/generate`)
6. Skontroluj report (`GET /month-plans/{id}/report`)
7. Stiahni CSV (`GET /month-plans/{id}/trips.csv`, `GET /month-plans/{id}/report.csv`)

## 4. Rýchly webový klient

Po spustení otvor:

- `http://localhost:8014/ui`

V UI vyplníš:

1. vozidlo, vodiča a zákazníkov
2. mesačný plán
3. tankovania a prípadné ručné jazdy
4. spusti tlačidlom automatické generovanie jázd a stiahni export CSV

## 5. Poznámky

- Vzdialenosť k zákazníkovi je číslo v poli `distance_from_base_km`; pri novej jazde alebo zákazníkovi ju vie aplikácia aj odhadnúť cez online služby (adresy cez Nominatim, trasa cez OSRM). Odhad je orientačný a treba ho skontrolovať.
- V produkcii používaj reverzný proxy server (Traefik/Nginx) a silné heslá v `.env`.
- Verejný Docker image: `ghcr.io/meotar14/kniha-jazd-mvp:latest`

## 6. Dokumentácia

- Detailný prehľad funkcionalít, exportov a väzieb na tankovanie: [`docs/FUNKCIONALITY.md`](docs/FUNKCIONALITY.md)
- Používateľská príručka: [`docs/UZIVATELSKA_PRIRUCKA.md`](docs/UZIVATELSKA_PRIRUCKA.md)

## Prihlásenie

Aplikácia má jedno prihlasovacie meno a jedno heslo pre všetkých, nastavuje sa v prostredí stacku (`.env`, v Portainere v premenných stacku):

- `APP_USERNAME` – meno, nesmie byť prázdne ani obsahovať dvojbodku.
- `APP_PASSWORD` – heslo, aspoň 10 znakov. Použi dlhé náhodné heslo, ktoré nepoužívaš nikde inde.

Najprv nastav `APP_USERNAME` a `APP_PASSWORD` v stacku (premenné stacku v Portainere alebo `.env`) a až potom stack znovu nasaď. S novým obrazom a bez týchto premenných sa aplikácia nespustí a kontajner sa bude dokola reštartovať, kým ich nenastavíš.

V hesle používaj písmená, číslice a znaky `-_.`. Znak `$` si vykladá Compose (pre doslovný `$` napíš `$$`) a v súbore `.env` sa pokazí `#`, úvodzovky aj medzery na okrajoch.

Ak niektorá premenná chýba alebo nespĺňa pravidlá, aplikácia sa nespustí a v logu napíše, ktorú. Vypnúť prihlásenie sa nedá.

Stránka sa opýta raz za reláciu prehliadača cez jeho vlastné prihlasovacie okno a potom údaje posiela prehliadač sám. Na iPhone alebo iPade sa prihlasovacie okno nemusí zobraziť vo webovej aplikácii pridanej na plochu (neoverené); otvor stránku v bežnej karte Safari. Odhlásenie neexistuje: zavri prehliadač alebo zmaž uložené heslo. Zmena hesla: uprav premennú v Portainere a stack znovu nasaď.

Bez prihlásenia ostávajú otvorené len `/health` a `/meta` (kontrola dostupnosti a verzie). Skripty musia posielať údaje, napríklad `curl -u meno:heslo http://localhost:8014/trips`.

Limit: aplikácia počúva na obyčajnom HTTP, takže v domácej sieti putuje heslo len zakódované (base64) a môže ho prečítať ten, kto túto sieť odpočúva. Šifrovanie (napríklad `tailscale serve` alebo proxy s certifikátom) by bola samostatná vrstva navyše a nie je súčasťou tejto zmeny. Ak sa neskôr pred aplikáciu dá proxy s TLS, aplikácia prijme zápis, keď prehliadač pošle `Sec-Fetch-Site: same-origin`; inak sa musí `Origin` rovnať `Host`. Aplikácia ostáva jeden spoločný účet bez histórie zmien podľa osôb.
