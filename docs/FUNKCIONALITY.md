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
- Pri uložení (nové aj úprava) sa odmietne ŠPZ, ktorú už má iné auto: `Vozidlo so ŠPZ <ŠPZ> už existuje` (409).
- Auto sa nedá zmazať, ak má mesačné plány alebo ak sa zákazníci z jeho vlastného číselníka používajú v jazdách.

### Vodiči
- Meno a číslo vodičského preukazu (jedinečné). Číslo, ktoré už má iný vodič, sa pri zápise aj úprave odmietne: `Vodič s číslom preukazu <číslo> už existuje` (409). Meno jedinečné nie je.
- Vodič sa nedá zmazať, ak je v pláne alebo je hlavným vodičom auta.

### Zákazníci
- Názov, adresa, vzdialenosť od základne v km (viac ako 0), príznak „Používať pri automatickom generovaní jázd“.
- Spoločný číselník alebo číselník konkrétneho auta. Triedenie podľa mena, vzdialenosti, vytvorenia, úpravy.
- Zákazník sa nedá zmazať, ak je v nejakej jazde.
- Import z CSV (pozri nižšie).

### Mesačné plány
- Jeden plán na auto, rok a mesiac (druhý sa odmietne).
- Vodič, adresa základne, stav tachometra na začiatku a na konci, voliteľne súkromné km (podiel 0 až 90 %, rozhranie nastavuje 10 %).
- Začiatočný stav sa doplní z koncového stavu plánu predchádzajúceho mesiaca. Ak taký plán nie je, musí sa zadať.
- Koncový stav môže ostať prázdny: uloží sa rovnaký ako začiatočný. Nižší koncový stav ako začiatočný sa odmietne.
- Pri novom pláne sa predvyplní hlavný vodič auta. Adresa základne sa predvyplní z plánu toho istého auta za predchádzajúci mesiac (pri januári z decembra predchádzajúceho roka), ak je vodič ten istý a plán adresu má.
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

- Vytváranie a mazanie všetkých záznamov, úprava všetkých okrem dní pracovného voľna (pridaním na ten istý dátum sa len prepíše názov). Úprava je plný formulár v okne.
- Tabuľky: výber riadkov, `Shift + klik` na rozsah, hromadné mazanie, počítadlo `Vybrané: N` (na karte Jazdy `Vybrané jazdy: N` a `Vybrané tankovania: N`). Ak sa niektoré záznamy nezmazali, stránka napíše napríklad `Zmazané: 2. Preskočené: 3 (2× používa sa v mesačných plánoch, je hlavným vodičom vozidla).` (príklad pre vodičov; dôvody sú od servera, rovnaké sa spočítajú). Server vracia `deleted` a `skipped` s dôvodom pri autách, vodičoch a zákazníkoch; plány, jazdy a tankovania sa preskočiť nemôžu.
- Filtre plánov (auto, vodič, rok, mesiac) a jázd (plán, auto, vodič, rok, mesiac, druh: všetky, ručné, generované služobné, súkromné). Stĺpce zoznamu jázd sa dajú presúvať a skrývať.
- Pri mazaní sa aplikácia spýta; jazdu a tankovanie pomenuje dátumom a údajmi.
- Chyby sa ukážu pri poli a v riadku správy: v otvorenom okne priamo v okne, inak v pruhu pod horným panelom. Počas ukladania je tlačidlo zamknuté (`Ukladám…`). Chybové hlásenia servera sú po slovensky.
- Výber súboru (logo, záloha, CSV zákazníkov): tlačidlo `Vybrať súbor` a text `Nevybraný súbor`, po výbere názov súboru.
- Logo: adresa alebo nahratie súboru (PNG, JPG, JPEG, WEBP, SVG). Nahraný súbor je v adresári `app/static/uploads` v kontajneri; `docker-compose.yml` pre neho nemá zväzok, takže po vytvorení kontajnera nanovo zmizne. Bez loga alebo pri nenačítaní sa použije predvolené logo. To isté logo je v rohu a ako slabá šikmo opakovaná vodotlač na pozadí.
- Odhad vzdialenosti cez Nominatim a OSRM (pozri README, časť 6): pri jazde, pri zákazníkovi a pri importe zákazníkov bez vzdialenosti.

### Import zákazníkov z CSV
- Súbor `.csv`, najviac 2 MB (inak 413) a 1000 dátových riadkov (inak 422, nič sa neuloží). Kódovanie UTF-8, inak 400: `Súbor CSV nie je v kódovaní UTF-8. V Exceli ho ulož ako „CSV UTF-8“.`
- Oddeľovač čiarka alebo bodkočiarka podľa prvého riadku: vyberie sa ten, ktorý dá hlavičke viac polí (pravidlo modulu `csv` v Pythone), pri rovnosti čiarka. Oddeľovač v úvodzovkách sa nepočíta, úvodzovka otvára text len na začiatku poľa, `""` je znak úvodzovky, úvodzovka v strede poľa je obyčajný znak. Stránka číta hlavičku rovnakým pravidlom, aby ponúkla tie isté názvy stĺpcov.
- Hlavičky `name` alebo `nazov`, `address` alebo `adresa`, voliteľne `distance_from_base_km`, `distance_km` alebo `vzdialenost_km`. Stĺpce sa dajú zvoliť ručne. Hlavička s diakritikou (napríklad `Názov`) sa automaticky nerozpozná, stĺpec sa vtedy vyberie v zozname. Veľké a malé písmená a medzery na okrajoch nevadia.
- Zákazník s rovnakým názvom a adresou (presne, v ktoromkoľvek číselníku) sa neduplikuje, len sa mu zmení vzdialenosť. Ak je zhodných viac (napríklad kópia v číselníku auta), zmení sa len jeden z nich. Nový zákazník sa vždy založí v spoločnom číselníku.
- Chýbajúca vzdialenosť sa odhadne od adresy základne z nastavení. Ak sa to nepodarí, riadok sa vynechá. Vzdialenosť zo súboru sa nekontroluje na „viac ako 0“: nula alebo záporné číslo sa uloží tak, ako je, a takého zákazníka generátor nepoužije. Neplatná hodnota vo vzdialenosti sa zapíše do zoznamu dôvodov, aj keď sa potom vzdialenosť podarí odhadnúť a riadok sa naimportuje.
- Server vráti pri riadkoch s problémom dôvody (`errors`: poradové číslo záznamu a dôvod, najviac 100; hlavička je číslo 1. Úplne prázdne riadky sa nepočítajú a hodnota s viacerými riadkami v úvodzovkách je jeden záznam, takže sa číslo v takom súbore nemusí zhodovať s číslom riadku v tabuľke). Stránka za súhrnom počtov (`Import dokončený: vytvorené …, aktualizované …, chybné ….`) napíše prvých päť dôvodov v tvare `Riadky s problémom: riadok 3: chýba názov alebo adresa; riadok 7: …`; ak je ich viac, pripíše `a ďalších N.` (N je najviac 95). Záznam v zozname nemusí znamenať, že sa riadok nenaimportoval. Dôvody sú `chýba názov alebo adresa`, `neplatná vzdialenosť: …` a `vzdialenosť chýba a automatický odhad zlyhal`.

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
- Tankovania: do dňa tankovania vrátane sa generátor snaží mať toľko km, koľko zodpovedá doteraz natankovaným litrom pri deklarovanej spotrebe (najviac po cieľ služobných km).
- Zvyšok do cieľa sa po vytvorení jázd rozdelí na už vygenerované jazdy, nie nad +20 %. Preto môžu po generovaní kilometre zostať nedorovnané. Ak je rozdiel oproti plánu aspoň 1 km, odpoveď obsahuje upozornenie „Spolu km za mesiac: …, plán na mesiac: … km (menej o … km).“ (pri prekročení plánu „viac o … km“).
- Upozornenie je aj vtedy, keď sa natankované litre líšia od odhadovanej spotreby o viac než 10 l.
- Ak ešte chýbajú služobné km a nie je použiteľný zákazník, nevygeneruje sa nič (ani súkromné km). Ak už služobné km nechýbajú, súkromné km sa doplnia aj bez zákazníka.

### Súkromné km mimo evidencie
- Zapínajú sa v pláne alebo pri generovaní. Podiel je 0 až 90 % nájazdu plánu (rozhranie používa 10 %).
- Generujú sa ako jazdy typu `Súkromná jazda`. Kilometre sa rozdelia rovnomerne (po 0,1 km) na služobné jazdy a každá súkromná jazda dostane dátum svojej služobnej jazdy (deň s dvoma služobnými jazdami dostane dva podiely, viacdňová jazda sa počíta len k dňu začiatku). Ak žiadna služobná jazda nie je, použijú sa pracovné dni.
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
- Stavy „Km na začiatku“ a „Km na konci“ v exportoch sa počítajú od začiatočného stavu plánu postupne cez jazdy podľa dátumu. Nie sú to ručne zadané hodnoty.
- Účel cesty: pri súkromných jazdách `Súkromná jazda`, inak text z poľa `Účel cesty / poznámka` (aj upravený text vygenerovanej jazdy; automatický text generátora sa nepoužije), inak `Cesta k zákazníkovi: <názov>`, inak `Služobná cesta`.
- Dátum je vo formáte `DD.MM.RRRR`. Filter `mode`: `all`, `manual`, `generated`, `private`.

### CSV jázd (`/month-plans/{id}/trips.csv`, `/trips.csv`)
- Stĺpce: `Meno vodiča`, `ŠPZ`, `Dátum cesty`, `Km na začiatku`, `Km na konci`, `Účel cesty`, `Štartová adresa`, `Cieľová adresa`, `Vzdialenosť (km)`.
- Prvý je jeden plán, druhý jazdy podľa filtra (plán, rok, mesiac, auto, vodič, druh).

### Excel jázd plánu (`/month-plans/{id}/trips.xlsx`)
- Šablóna knihy jázd s hárkami `MM_<rok>`. Hárky sa pomenujú podľa roka plánu.
- Vyplnia sa všetky plány toho auta v tom roku, nielen vybraný mesiac. Hárky mesiacov bez plánu ostanú bez jázd, v hlavičke dostanú len rok exportu a firmu (pozri nižšie).
- Do hlavičky ide vodič, firma, ŠPZ, model, spotreba, mesiac a rok. Tabuľka má 34 riadkov. Ak má mesiac viac ako 34 jázd, vložia sa ďalšie riadky a súhrn sa posunie nižšie. Nič sa neorezáva.
- Hárky mesiacov bez plánu dostanú do hlavičky rok exportu (`J4`) a firmu z nastavení (`J2`, bez nej `Spoločnosť`). Inak ostanú také, aké sú v šablóne.
- Tlač vyplnených mesačných hárkov: oblasť `A1` až posledný riadok súhrnu (posúva sa s vloženými riadkami), na šírku, jedna strana na šírku, výška automatická. Hárky bez plánu toto nastavenie nemajú, podľa skúšky v LibreOffice sa tlačia na tri strany na šírku.
- Šablóna má opravené texty `Počiatočný stav km:` a `STAV TACHOMETRA`.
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
  - Zapnutá `Úplná obnova vybraných sekcií` pri výbere len niektorých sekcií: ak je vybraná sekcia `Jazdy`, jazdy tých plánov, ku ktorým súbor obsahuje jazdy, sa najprv zmažú a nahradia súborom; to isté platí pre sekciu `Tankovania`. Ostatné vybrané sekcie sa len dopĺňajú a aktualizujú.
  - Vypnutá: len dopĺňanie a aktualizácia.
  - Záznam, ku ktorému sa nenájde nadradený záznam (napr. plán bez auta), sa preskočí. Odpoveď to uvádza.
- Import v časti `Záloha a obnova` v `Nastaveniach` má na začiatku zaškrtnuté všetky sekcie a zapnutú voľbu `Úplná obnova vybraných sekcií`. Ak sa pri tomto nastavení vyberie súbor úplnej zálohy, obnova nahradí všetky údaje (stránka sa najprv spýta); neúplný súbor server odmietne a nič nezmení.
- Import beží v jednej transakcii.

## Prihlásenie

- Jedno spoločné meno a heslo (`APP_USERNAME`, `APP_PASSWORD`), ktoré platí pre stránku aj pre API. Bez nich sa aplikácia nespustí. Nastavenie je v README, časť Prihlásenie.
- Bez prihlásenia prejdú len požiadavky `GET` a `HEAD` na presné adresy `/health` a `/meta` (bez koncovej lomky a bez parametrov v adrese). Na `HEAD` však aplikácia odpovie 405, takže údaje vráti len `GET`. Všetko ostatné vrátane `/docs`, exportov a zálohy odpovie 401 so správou `Treba sa prihlásiť.`
- Po zlom alebo chýbajúcom prihlásení server pred odpoveďou chvíľu (asi 1 s) čaká.
- Zápisy po prihlásení musia prísť z tej istej stránky. Požiadavka z inej stránky dostane 403 `Požiadavka z inej stránky sa nepovolila.`
- Odhlásenie neexistuje a aplikácia nezaznamenáva, kto čo zmenil.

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
