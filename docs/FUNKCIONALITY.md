# Funkcionality aplikácie

Prehľad toho, čo aplikácia robí, podľa kódu. Návod na prácu je v [používateľskej príručke](UZIVATELSKA_PRIRUCKA.md), spustenie a nastavenie v [README](../README.md).

## Obrazovky

Hore sú záložky `Mesiac`, `Jazdy`, `Evidencia` a `Nastavenia`. Vpravo hore sa vyberie vozidlo, mesiac a rok. Tým je daný plán, s ktorým sa pracuje.

- `Mesiac` (Mesačný sprievodca): kroky `Plán`, `Jazdy a tankovania`, `Kontrola`, `Export`. Vľavo súhrn plánu s tlačidlom na generovanie jázd, vpravo zoznam jázd a tankovaní podľa dátumu.
- `Jazdy`: úplná tabuľka jázd a tankovaní s filtrami, nastavením stĺpcov a hromadnými akciami.
- `Evidencia`: `Autá` (aj prehľad priemernej spotreby podľa auta), `Vodiči`, `Zákazníci`.
- `Nastavenia`: údaje spoločnosti a logo, import zákazníkov z CSV, dni pracovného voľna, záloha a obnova, verzia aplikácie a kontakty.
- Prepínač svetlého a tmavého vzhľadu v hornom paneli.

## Údaje

### Autá
- ŠPZ (jedinečná), model, priemerná spotreba (l/100 km), objem nádrže (predvolene 50 l), hlavný vodič (voliteľný).
- Auto môže používať vlastný číselník zákazníkov. Pri zapnutí sa naň skopírujú zákazníci zo spoločného číselníka.
- Auto sa nedá zmazať, ak má mesačné plány alebo ak sa zákazníci z jeho vlastného číselníka používajú v jazdách.

### Vodiči
- Meno a číslo vodičského preukazu (jedinečné).
- Vodič sa nedá zmazať, ak je v pláne alebo je hlavným vodičom auta.

### Zákazníci
- Názov, adresa, vzdialenosť od základne v km (viac ako 0), príznak „používať pri generovaní jázd".
- Spoločný číselník alebo číselník konkrétneho auta. Triedenie podľa mena, vzdialenosti, vytvorenia, úpravy.
- Zákazník sa nedá zmazať, ak je v nejakej jazde.
- Import z CSV (pozri nižšie).

### Mesačné plány
- Jeden plán na auto, rok a mesiac (druhý sa odmietne).
- Vodič, adresa základne, stav tachometra na začiatku a na konci, voliteľne súkromné km (podiel 0 až 90 %, rozhranie nastavuje 10 %).
- Začiatočný stav sa doplní z koncového stavu plánu predchádzajúceho mesiaca. Ak taký plán nie je, musí sa zadať.
- Koncový stav môže ostať prázdny: uloží sa rovnaký ako začiatočný. Nižší koncový stav ako začiatočný sa odmietne.
- Pri novom pláne sa predvyplní hlavný vodič auta. Adresa základne sa predvyplní z predchádzajúceho plánu auta, ak je vodič ten istý.
- Zmazanie plánu zmaže aj jeho jazdy a tankovania.

### Tankovania
- Dátum, litre (viac ako 0), cena celkom, mesto, príznak zahraničia, voliteľný stav tachometra.
- Pri zápise sa dá zadať plán alebo auto. S autom sa plán nájde podľa dátumu. Ak taký plán nie je, zápis sa odmietne.
- Tankovanie s viac litrami, než je objem nádrže auta, sa pri uložení odmietne.

### Jazdy
- Ručné, generované a súkromné.
- Dátum, voliteľný `Dátum do` (viacdňová jazda), zákazník, štart, cieľ, vzdialenosť (viac ako 0), poznámka. Oba dátumy musia byť v mesiaci plánu.
- Rýchle zadanie služobnej cesty: štart z adresy základne plánu, cieľ a vzdialenosť z číselníka zákazníkov s uvedeným zdrojom, voľba `Cesta tam a späť`, tlačidlo `Odhadnúť vzdialenosť`, upozornenie na rovnaký deň a zákazníka, ochrana proti dvojitému uloženiu.
- Súkromné jazdy sa v zozname a exportoch ukazujú bez štartu a cieľa.

### Dni pracovného voľna
- Pri prvom načítaní roka a pri generovaní sa doplní 15 štátnych sviatkov Slovenska (vrátane Veľkého piatka a Veľkonočného pondelka podľa roka).
- Vlastný deň sa pridá s dátumom a názvom. Ak na ten dátum už sviatok je, prepíše sa mu názov.
- Zmazaný štátny sviatok sa pri ďalšom načítaní roka znova doplní.

## Hlavné funkcie

- Vytváranie, úprava a mazanie všetkých záznamov. Úprava je plný formulár v okne.
- Tabuľky: výber riadkov, `Shift + klik` na rozsah, hromadné mazanie (aj s hlásením preskočených záznamov), počítadlo `Vybrané: N`.
- Filtre plánov (auto, vodič, rok, mesiac) a jázd (plán, auto, vodič, rok, mesiac, druh: všetky, ručné, generované služobné, súkromné). Stĺpce zoznamu jázd sa dajú presúvať a skrývať.
- Pri maze sa aplikácia spýta a jazdu a tankovanie pomenuje dátumom a údajmi.
- Chyby sa ukážu pri poli a v pruhu pod horným panelom. Počas ukladania je tlačidlo zamknuté (`Ukladám…`). Chybové hlásenia servera sú po slovensky.
- Logo: adresa alebo nahratie súboru (PNG, JPG, JPEG, WEBP, SVG). Bez loga alebo pri nenačítaní sa použije predvolené logo. To isté logo je v rohu a ako slabý šikmo opakovaný vodotlač na pozadí.
- Odhad vzdialenosti cez Nominatim a OSRM (pozri README, časť 6): pri jazde, pri zákazníkovi a pri importe zákazníkov bez vzdialenosti.

### Import zákazníkov z CSV
- Súbor `.csv`, oddeľovač čiarka alebo bodkočiarka (podľa prvého riadku).
- Hlavičky `name` alebo `nazov`, `address` alebo `adresa`, voliteľne `distance_from_base_km`, `distance_km` alebo `vzdialenost_km`. Stĺpce sa dajú zvoliť ručne.
- Zákazník s rovnakým názvom a adresou sa neduplikuje, len sa mu zmení vzdialenosť.
- Chýbajúca vzdialenosť sa odhadne od adresy základne z nastavení. Ak sa to nepodarí, riadok sa vynechá s dôvodom. Zoznam chýb má najviac 100 riadkov.

## Generovanie jázd

Generátor dopĺňa jazdy do cieľového nájazdu plánu (koncový mínus začiatočný stav). Spúšťa sa len ručne. Nič nemaže: pri opakovaní doplní len to, čo ešte chýba.

### Vstupy
- Stavy tachometra v pláne a podiel súkromných km.
- Zákazníci: len tí, čo sú povolení pre generovanie, majú vzdialenosť viac ako 0 a ich adresa nie je rovnaká ako adresa základne plánu. Z vlastného číselníka auta, ak ho používa, inak zo spoločného.
- Ručné jazdy (aj viacdňové), tankovania, pracovné dni, sviatky.

### Pravidlá
- Cieľ služobných km = nájazd plánu mínus súkromné km. Generátor doplní rozdiel oproti už zapísaným služobným km.
- Dĺžka jazdy je dĺžka cesty tam a späť (2 × vzdialenosť zákazníka) ±20 %.
- Dni: pracovné dni mesiaca bez sviatkov a bez dní s ručnými jazdami (aj celý rozsah `Dátum do`). Len ak taký deň nie je, použije sa ľubovoľný deň bez ručnej jazdy. Jazdy sa rozkladajú na dni čo najrovnomernejšie. Výber je pseudonáhodný, ale pre ten istý plán opakovateľný.
- Tankovania: pred dňom tankovania sa generátor snaží mať toľko km, koľko zodpovedá natankovaným litrom pri deklarovanej spotrebe (najviac po cieľ plánu).
- Zvyšok do cieľa sa po vytvorení jázd rozdelí na už vygenerované jazdy, nie nad +20 %. Preto môže po generovaní kilometre zostať nedorovnané. Odpoveď vtedy obsahuje upozornenie.
- Upozornenie je aj vtedy, keď sa natankované litre líšia od odhadovanej spotreby o viac než 10 l.
- Bez použiteľného zákazníka sa nevygeneruje nič.

### Súkromné km mimo evidencie
- Zapínajú sa v pláne alebo pri generovaní. Podiel je 0 až 90 % nájazdu plánu (rozhranie používa 10 %).
- Generujú sa ako jazdy typu `Súkromná jazda`, rozdelené rovnomerne po 0,1 km na dni, v ktoré je služobná jazda (ak žiadna nie je, na pracovné dni).
- Majú vzdialenosť, ale v zozname a v exportoch bez štartu a cieľa. Účel je `Súkromná jazda`.
- Započítavajú sa do celkového nájazdu. Report ich ukazuje osobitne.

## Odhad paliva

Informatívny odhad pre ručné, nie súkromné jazdy. Nie je v exportoch ani v zálohe, nikam sa neukladá. Dostupný je pri `GET /trips?fuel_estimate=true` (zoznam jázd s kľúčom `fuel_estimate` pri každom riadku) a v stĺpci `Odhad paliva`.

- Litre = vzdialenosť × deklarovaná spotreba auta / 100. Bez zadanej spotreby sa nevráti nič.
- Cena za liter = cena celkom / litre z posledného použiteľného tankovania toho istého auta v deň jazdy alebo pred ním (aj z predchádzajúceho mesiaca). Pri viacerých tankovaniach v ten deň platí najnovšie zapísané.
- Použiteľné je tankovanie s kladnými litrami a cenou, ktoré nie je zahraničné. Zahraničné sa preskočia.
- Ak cena za liter posledného použiteľného tankovania nie je medzi 0,5 a 5 €, cena je neznáma. Starší záznam sa vtedy nepoužije.
- Pri neznámej cene sú litre známe a suma prázdna. Stĺpec ukáže `bez ceny`.

## Report

`GET /month-plans/{id}/report` a krok `Kontrola`:

- cieľové km plánu, cieľové služobné km (po odpočítaní súkromných),
- evidované služobné km, súkromné km, spolu km, počet jázd,
- natankované litre, odhadované litre (cieľ plánu × spotreba auta / 100), rozdiel,
- priemerná spotreba mesiaca (litre / spolu km × 100), prázdna bez km.

V `Evidencii` je prehľad priemernej spotreby podľa auta za všetky plány: plány, km, litre, priemer.

## Exporty

Spoločné pravidlá:
- Stavy „Km na začiatku" a „Km na konci" v exportoch sa počítajú od začiatočného stavu plánu postupne cez jazdy podľa dátumu. Nie sú to ručne zadané hodnoty.
- Účel cesty: poznámka ručnej jazdy, inak `Cesta k zákazníkovi: <názov>`, inak `Služobná cesta`, pri súkromných `Súkromná jazda`.
- Dátum je vo formáte `DD.MM.RRRR`. Filter `mode`: `all`, `manual`, `generated`, `private`.

### CSV jázd (`/month-plans/{id}/trips.csv`, `/trips.csv`)
- Stĺpce: `Meno vodiča`, `ŠPZ`, `Dátum cesty`, `Km na začiatku`, `Km na konci`, `Účel cesty`, `Štartová adresa`, `Cieľová adresa`, `Vzdialenosť (km)`.
- Prvý je jeden plán, druhý jazdy podľa filtra (plán, rok, mesiac, auto, vodič, druh).

### Excel jázd plánu (`/month-plans/{id}/trips.xlsx`)
- Šablóna knihy jázd s hárkami `MM_<rok>`. Hárky sa pomenujú podľa roka plánu.
- Vyplnia sa všetky plány toho auta v tom roku, nielen vybraný mesiac. Hárky mesiacov bez plánu ostanú také, aké sú v šablóne.
- Do hlavičky ide vodič, firma, ŠPZ, model, spotreba, mesiac a rok. Tabuľka má 34 riadkov. Pri viac jazdách sa vložia ďalšie riadky a súhrn sa posunie nižšie. Nič sa neorezáva.
- Súhrn: spolu km jázd, počiatočný a konečný stav plánu a rozdiel.
- Názov súboru: `kniha_jazd_<ŠPZ>_<rok>_<mode>.xlsx`.

### Plán s tankovaniami (`/month-plans/{id}/full-export.xlsx`)
- To isté ako Excel jázd plánu (všetky jazdy, bez filtra druhu) a navyše hárok `Tankovania`: `Mesiac`, `Dátum`, `Litre`, `Cena (€)`, `Mesto`, `Zahraničie` (`áno`/`nie`), `Tachometer (km)`. Tankovania za celý rok auta, nie len za vybraný mesiac.
- Názov: `kniha_jazd_<ŠPZ>_<rok>_full_export.xlsx`.

### Excel jázd podľa filtra (`/trips.xlsx`)
- Jednoduchá tabuľka v jednom hárku `Kniha jázd` s rovnakými stĺpcami ako CSV, nie šablóna.

### Report CSV (`/month-plans/{id}/report.csv`)
- Jeden riadok s anglickými názvami stĺpcov: `month_plan_id`, `target_km`, `service_target_km`, `recorded_service_km`, `hidden_private_km`, `total_km`, `refueled_l`, `estimated_fuel_l`, `fuel_difference_l`, `average_consumption_l_per_100km`.

## Záloha a obnova

- Export: `GET /backup/export?sections=...`, súbor `kniha_jazd_backup_<dátum>_<čas>.json` (čas UTC). Sekcie: `settings`, `drivers`, `vehicles`, `customers`, `month_plans`, `trips`, `refuels`, `holidays`. Súbor má navyše údaje o aplikácii, čase exportu a zoznam sekcií. Logo ako súbor v zálohe nie je, len jeho adresa.
- Import: `POST /backup/import`, len súbory `.json`.
- Úplná obnova (zapnutá úplná obnova a všetky sekcie): zmaže a nahrá všetko zo súboru vrátane identifikátorov. Súbor musí mať sedem hlavných sekcií, `holidays` je voliteľná. Inak 400 a nič sa nezmení. Prázdne `settings` ani chýbajúce `holidays` uložené údaje neprepíšu.
- Čiastočný import: sekcia, ktorú súbor nemá, sa preskočí. Záznamy sa párujú podľa ŠPZ, čísla preukazu, názvu a adresy zákazníka (v rámci číselníka), auta a mesiaca plánu, dátumu sviatku a pre jazdy a tankovania podľa ich údajov.
  - Zapnutá úplná obnova pri výbere len niektorých sekcií: jazdy a tankovania plánov zo súboru sa najprv zmažú a nahradia súborom.
  - Vypnutá: len dopĺňanie a aktualizácia.
  - Záznam, ku ktorému sa nenájde nadradený záznam (napr. plán bez auta), sa preskočí. Odpoveď to uvádza.
- Import beží v jednej transakcii.

## Odporúčaný postup

1. Nastaviť firmu, logo a adresu základne.
2. Vytvoriť auto a vodiča.
3. Importovať alebo vytvoriť zákazníkov a skontrolovať vzdialenosti.
4. Vytvoriť mesačný plán, podľa potreby so súkromnými km.
5. Zapísať tankovania a ručné jazdy.
6. Spustiť generovanie jázd.
7. Skontrolovať report a spotrebu.
8. Exportovať knihu jázd.
9. Pred väčšou zmenou urobiť zálohu.
