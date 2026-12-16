# Funkcionality aplikácie

Prehľad toho, čo aplikácia robí, podľa kódu. Návod na prácu je v [používateľskej príručke](UZIVATELSKA_PRIRUCKA.md), spustenie a nastavenie v [README](../README.md).

## Obrazovky

Hore sú záložky `Mesiac`, `Jazdy`, `Evidencia` a `Nastavenia`. Vpravo hore sa vyberie vozidlo, mesiac a rok. Tým je daný plán, s ktorým sa pracuje. Rok vo výbere je od 2000 do 2100 (šípky sa tam zastavia; rok mimo rozsahu stránka odmietne textom `Rok musí byť 2000 až 2100.`). Pri mene prihláseného používateľa je ponuka s položkami `Môj účet` a `Odhlásiť`.

- `Mesiac` (Mesačný sprievodca): kroky `Plán`, `Jazdy a tankovania`, `Kontrola`, `Export`. Vľavo súhrn plánu s tlačidlom na generovanie jázd, vpravo zoznam jázd a tankovaní podľa dátumu.
- `Jazdy`: úplná tabuľka jázd a tankovaní s filtrami, nastavením stĺpcov a hromadnými akciami.
- `Evidencia`: `Autá` (aj prehľad priemernej spotreby podľa auta), `Vodiči`, `Zákazníci`.
- `Nastavenia`: údaje spoločnosti a logo, import zákazníkov z CSV, dni pracovného voľna, `Môj účet`, `Používatelia` (len Správca), záloha a obnova (len Správca), verzia aplikácie a kontakty.
- Prepínač svetlého a tmavého vzhľadu v hornom paneli.

## Údaje

### Autá
- ŠPZ (jedinečná), model, priemerná spotreba (l/100 km), objem nádrže (predvolene 50 l), hlavný vodič (voliteľný).
- Auto môže používať vlastný číselník zákazníkov. Pri zapnutí sa naň skopírujú zákazníci zo spoločného číselníka.
- Pri uložení (nové aj úprava) sa odmietne ŠPZ, ktorú už má iné auto: `Vozidlo so ŠPZ <ŠPZ> už existuje` (409). Porovnáva sa bez ohľadu na veľkosť písmen a medzery na okrajoch; uložená ŠPZ sa o medzery na okrajoch očistí, samé medzery sú chyba (422). Úprava iných polí auta so starou ŠPZ v inej veľkosti písmen prejde.
- Auto sa nedá zmazať, ak má mesačné plány alebo ak sa zákazníci z jeho vlastného číselníka používajú v jazdách.

### Vodiči
- Meno a číslo vodičského preukazu (jedinečné). Číslo, ktoré už má iný vodič, sa pri zápise aj úprave odmietne: `Vodič s číslom preukazu <číslo> už existuje` (409), opäť bez ohľadu na veľkosť písmen a medzery na okrajoch. Meno jedinečné nie je.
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
- Zmazanie plánu zmaže aj jeho jazdy a tankovania. Stránka sa pred zmazaním na to výslovne spýta. Po zmazaní jedného plánu píše `Plán bol zmazaný (aj s jazdami a tankovaniami).`, po hromadnom zmazaní napríklad `Zmazané: 2 plány (aj s jazdami a tankovaniami).`

### Tankovania
- Dátum, litre (viac ako 0), cena celkom, mesto, príznak zahraničia, voliteľný stav tachometra.
- Pri zápise sa dá zadať plán alebo auto. S autom sa plán nájde podľa dátumu. Ak taký plán nie je, zápis sa odmietne.
- Tankovanie s viac litrami, než je objem nádrže auta, sa pri uložení odmietne.
- Formulár sa dá predvyplniť z bločku (časť Čítanie bločkov); uloženie je vždy rozhodnutie používateľa.

### Jazdy
- Ručné, generované a súkromné.
- Dátum, voliteľný `Dátum do` (viacdňová jazda), zákazník, štart, cieľ, vzdialenosť (viac ako 0), poznámka. Oba dátumy musia byť v mesiaci plánu.
- Rýchle zadanie služobnej cesty: štart z adresy základne plánu, cieľ a vzdialenosť z číselníka zákazníkov s uvedeným zdrojom, voľba `Cesta tam a späť`, tlačidlo `Odhadnúť vzdialenosť`, upozornenie na rovnaký deň a zákazníka, ochrana proti dvojitému uloženiu.
- Súkromné jazdy sa v zozname a exportoch ukazujú bez štartu a cieľa.

### Dni pracovného voľna
- Pri prvom načítaní roka a pri generovaní sa doplní 15 štátnych sviatkov Slovenska (vrátane Veľkého piatka a Veľkonočného pondelka podľa roka).
- Vlastný deň sa pridá s dátumom a názvom. Ak na ten dátum už sviatok je, prepíše sa mu názov.
- Zmazaný štátny sviatok sa pri ďalšom načítaní roka znova doplní.
- Rok v zozname musí byť od 1970 do 2100, inak 422 (`Hodnota musí byť aspoň 1970.`, resp. `najviac 2100.`). Mimo tohto rozsahu sa sviatky nedopĺňajú. Zoznam v stránke má pevnú výšku a vlastný posuvník, hlavička ostáva viditeľná.
- Pridať a zmazať deň voľna smie len Správca.

## Hlavné funkcie

- Vytváranie a mazanie všetkých záznamov, úprava všetkých okrem dní pracovného voľna (pridaním na ten istý dátum sa len prepíše názov). Úprava je plný formulár v okne.
- Tabuľky: výber riadkov, `Shift + klik` na rozsah, hromadné mazanie, počítadlo `Vybrané: N` (na karte Jazdy `Vybrané jazdy: N` a `Vybrané tankovania: N`). Ak sa niektoré záznamy nezmazali, stránka napíše napríklad `Zmazané: 2. Preskočené: 3 (2× používa sa v mesačných plánoch, je hlavným vodičom vozidla).` (príklad pre vodičov; dôvody sú od servera, rovnaké sa spočítajú). Server vracia `deleted` a `skipped` s dôvodom pri autách, vodičoch a zákazníkoch; plány, jazdy a tankovania sa preskočiť nemôžu. Hromadné mazanie áut a vodičov je len pre Správcu.
- Filtre plánov (auto, vodič, rok, mesiac) a jázd (plán, auto, vodič, rok, mesiac, druh: všetky, ručné, generované služobné, súkromné). Rok vo filtri plánov, jázd a exportov podľa filtra musí byť od 1970 do 2100 (inak 422). Stĺpce zoznamu jázd sa dajú presúvať a skrývať.
- Pri mazaní sa aplikácia spýta; jazdu a tankovanie pomenuje dátumom a údajmi.
- Chyby sa ukážu pri poli a v riadku správy: v otvorenom okne priamo v okne, inak v pruhu pod horným panelom. Počas ukladania je tlačidlo zamknuté (`Ukladám…`). Chybové hlásenia servera sú po slovensky.
- Výber súboru (logo, záloha, CSV zákazníkov): tlačidlo `Vybrať súbor` a text `Nevybraný súbor`, po výbere názov súboru.
- Logo: adresa alebo nahratie súboru (PNG, JPG, JPEG, WEBP, SVG). Logo smie mať najviac 2 MB (väčšie server odmietne), nové logo zmaže staršie súbory loga s inou príponou. Logo si prehliadač vyžiada znova pri každom načítaní stránky (`Cache-Control: no-cache`, server neodpovedá 304), takže nahradené logo sa ukáže hneď; pri bežnom logu (najviac 2 MB) je to lacné. Nahraný súbor je v adresári `app/static/uploads` v kontajneri; `docker-compose.yml` pre neho nemá zväzok, takže po vytvorení kontajnera nanovo zmizne. Bez loga alebo pri nenačítaní sa použije predvolené logo. To isté logo je v rohu a ako slabá šikmo opakovaná vodotlač na pozadí.
- Odhad vzdialenosti cez Nominatim a OSRM (pozri README, časť 6): pri jazde, pri zákazníkovi a pri importe zákazníkov bez vzdialenosti.

### Import zákazníkov z CSV
- Súbor `.csv`, najviac 2 MB (inak 413) a 1000 dátových riadkov (inak 422, nič sa neuloží). Import smie aj Používateľ. Kódovanie UTF-8, inak 400: `Súbor CSV nie je v kódovaní UTF-8. V Exceli ho ulož ako „CSV UTF-8“.`
- Oddeľovač čiarka alebo bodkočiarka podľa prvého riadku: vyberie sa ten, ktorý dá hlavičke viac polí (pravidlo modulu `csv` v Pythone), pri rovnosti čiarka. Oddeľovač v úvodzovkách sa nepočíta, úvodzovka otvára text len na začiatku poľa, `""` je znak úvodzovky, úvodzovka v strede poľa je obyčajný znak. Stránka číta hlavičku rovnakým pravidlom, aby ponúkla tie isté názvy stĺpcov.
- Hlavičky `name` alebo `nazov`, `address` alebo `adresa`, voliteľne `distance_from_base_km`, `distance_km` alebo `vzdialenost_km`. Stĺpce sa dajú zvoliť ručne. Hlavička s diakritikou (napríklad `Názov`) sa automaticky nerozpozná, stĺpec sa vtedy vyberie v zozname. Veľké a malé písmená a medzery na okrajoch nevadia.
- Zákazník s rovnakým názvom a adresou (presne, v ktoromkoľvek číselníku) sa neduplikuje, len sa mu zmení vzdialenosť. Ak je zhodných viac (napríklad kópia v číselníku auta), zmení sa len jeden z nich. Nový zákazník sa vždy založí v spoločnom číselníku.
- Názov má najviac 128 a adresa najviac 256 znakov, dlhšia hodnota je chyba daného riadku (`názov je dlhší ako 128 znakov`, `adresa je dlhšia ako 256 znakov`). Riadok s rovnakým názvom a adresou, ktorý je v súbore už vyššie, sa vynechá s dôvodom `duplicita v súbore`. Ostatné riadky sa naimportujú.
- Chýbajúca vzdialenosť sa odhadne od adresy základne z nastavení. Ak sa to nepodarí, riadok sa vynechá. Odhad sa použije len pri PRÁZDNEJ bunke vzdialenosti. Vzdialenosť, ktorú nemožno prečítať (napríklad `abc`) alebo ktorá nie je väčšia ako 0, je chybný riadok (`neplatná vzdialenosť: …`): nenaimportuje sa a odhadom sa nenahradí.
- Server vráti pri riadkoch s problémom dôvody (`errors`: poradové číslo záznamu a dôvod, najviac 100; hlavička je číslo 1. Úplne prázdne riadky sa nepočítajú a hodnota s viacerými riadkami v úvodzovkách je jeden záznam, takže sa číslo v takom súbore nemusí zhodovať s číslom riadku v tabuľke). Odpoveď má aj `problem_rows` (počet riadkov s problémom; jeden riadok môže mať dva dôvody) a `errors_total` (počet záznamov o problémoch vrátane tých, ktoré `errors` pre limit 100 už neukáže). Stránka za súhrnom počtov (`Import dokončený: vytvorené …, aktualizované …, chybné ….`) napíše prvých päť dôvodov v tvare `Riadky s problémom: riadok 3: chýba názov alebo adresa; riadok 7: …`; ak je ich viac, pripíše `a ďalších N.` (N sa počíta z `problem_rows`). Záznam v zozname nemusí znamenať, že sa riadok nenaimportoval. Dôvody sú `chýba názov alebo adresa`, `neplatná vzdialenosť: …`, `vzdialenosť chýba a automatický odhad zlyhal`, `duplicita v súbore` a dve hlásenia o dĺžke.

## Čítanie bločkov (od 0.9.0)

Voliteľné, predvolene vypnuté (kľúč Mistral API A `SCAN_ZDR_CONFIRMED=1`, pozri README). Serverový kód je v `app/receipts.py`, stránka v `app/static/index.html`.

- Tok: stránka pošle súbor ako telo `POST /refuels/scan?vehicle_id=N` (obyčajný `Content-Type`, nie multipart; `image/jpeg`, `image/png`, `image/webp`, `application/pdf`; prvé bajty musia súhlasiť s typom). Server prečíta text každej strany cez Mistral OCR (`SCAN_OCR_MODEL`), z textu malý model (`SCAN_EXTRACT_MODEL`, odpoveď podľa pevnej schémy) vytiahne bločky a náš kód každý overí a zostaví návrh. Server nič neukladá; odpoveď má `drafts`, `non_fuel_skipped`, `pages`, `page_errors`. Stránka návrhy drží len v pamäti, kým je okno otvorené.
- Limity: veľkosť podľa `SCAN_MAX_BYTES` (predvolene 8 MB, strop 16 MB), najviac 8 strán PDF, najviac 40 bločkov, najviac 20 000 znakov textu strany, 2 čítania naraz a 2 čakajúce (ďalšie 429 `busy`), 90 s na celé čítanie, strany jedného PDF sa čítajú paralelne najviac po štyri. Spojenie na jeden z dvoch pevných hostiteľov (`MISTRAL_REGION`), TLS, bez proxy z prostredia, bez presmerovaní, bez automatických opakovaní.
- Pravidlá dôkazu: každá vytlačená hodnota (dátum, množstvo, cena za liter, suma, mesto, krajina, mena) sa musí nájsť v prečítanom texte strany, inak sa vynechá (`not_in_text`). Dátum sa číta deň-mesiac-rok; neplatný, starý (viac než 400 dní), budúci (viac než 2 dni) alebo viacznačný dátum (viac dátumov, rozsah, dátum tlače alebo splatnosti) sa označí. Aritmetika: litre × cena za liter sa musí rovnať sume v rámci tolerancie (aspoň 0,05 € alebo 0,3 %, rozšírená o zaokrúhlenie vytlačených čísel, najviac o 0,5 €); inak `arithmetic_mismatch`. Znamienko sa číta zo strany (nie z odpovede modelu); záporná suma alebo slovo o vrátení (storno, dobropis, Gutschrift a podobne) nechá hodnoty prázdne. Jednotka: litre sa vyplnia len pri litroch (kWh, kg a iné jednotky ich nechajú prázdne; chýbajúca jednotka označí množstvo). Mena: suma sa vypĺňa len v EUR, iná mena alebo viac mien suma nevyplní, resp. označí. Krajina: `is_foreign` sa nastaví len keď je na strane doložená iná krajina než SK; pri viacerých krajinách na strane sa nenastaví.
- Odpoveď označuje každé pole značkou `ok`, `check` alebo `missing` (`unit_price` len na zobrazenie), pevnými slovenskými dôvodmi a upozorneniami (kódy ako `date_old`, `unit_not_printed`, `refund_wording`, `currency_conflict`; stránka ukazuje text, kód nevykladá). `possible_duplicate`: tankovanie toho istého vozidla s rovnakým dátumom a litrami do 0,01.
- Stránka: tlačidlo, vybraný súbor je telo požiadavky (fotka nad 8 MB sa v prehliadači zmenší na JPEG), zoznam návrhov, `Z bločku` vedľa formulára, značky na poliach (rovnaký mechanizmus ako chyby polí), uloženie bežným `POST /refuels`. Pri zatvorení okna, vypnutí funkcie a odhlásení sa polia, ktoré vyplnil bloček, vyprázdnia. Pri vypnutej funkcii sa nič z toho nezostaví.

## Kalendár dátumu (od 0.9.0)

Každé pole `input type="date"` (jazdy, tankovania, dni voľna a úpravy) vylepšuje jedna funkcia (`enhanceDateFields`): skutočné pole `type="date"` ostáva ukryté ako držiteľ hodnoty v ISO tvare `RRRR-MM-DD` (čítajú ho všetky doterajšie funkcie), pred ním je textové pole (zobrazenie `03.12.2026`) a tlačidlo kalendára. Zápis do `value` z kódu (napríklad predvyplnenie z bločku) sa hneď prejaví v texte; značky a chyby polí stránky sa zrkadlia na viditeľné pole. Písaný zápis sa číta deň-mesiac-rok; nečitateľný zápis nechá hodnotu prázdnu a pole označí. Kalendár: týždeň od pondelka, minulé dni sa dajú vybrať (`min` a `max` poľa sa rešpektujú), ovládanie klávesnicou, Esc zatvára len kalendár. Žiadna závislosť ani nová premenná.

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
- Všetky exporty smie aj Používateľ. Stránka ich sťahuje cez prihlásenú reláciu a ukladá ako súbory (nie do novej karty); pri vypršanej relácii ukáže prihlasovacie okno. Server posiela `Content-Disposition: attachment`.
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
- Hárky mesiacov bez plánu dostanú do hlavičky rok exportu (`J4`) a firmu z nastavení (`J2`, bez názvu firmy ostane `J2` prázdna a nápis `Spoločnosť:` zostáva). Inak ostanú také, aké sú v šablóne.
- Tlač mesačných hárkov: A4 na šírku, jedna strana na šírku, výška automatická, opakujú sa riadky 5 až 6 (hlavička tabuľky). Vyplnený hárok má oblasť `A1` až posledný riadok súhrnu (posúva sa s vloženými riadkami), hárok bez plánu oblasť `A1:K44` (rozsah šablóny). Podľa skúšky v LibreOffice sa celý rok (12 mesačných hárkov a `Tankovania`) tlačí na 13 strán; výsledok v Exceli ani na konkrétnej tlačiarni sa neskúšal.
- Šablóna má opravené texty (`Počiatočný stav km:`, `STAV TACHOMETRA`, `ŠPZ:`, `Mesiac:`, `Súhrn:`, `Prejdené km:`) a vzorec v `G40`. Dlhé texty v stĺpcoch `C`, `D`, `K` a v `A4` sa zmenšujú, aby sa nezrezali (`shrink_to_fit`).
- Súhrn: spolu km jázd, počiatočný a konečný stav plánu a rozdiel.
- Názov súboru: `kniha_jazd_<ŠPZ>_<rok>_<mode>.xlsx`.

### Plán s tankovaniami (`/month-plans/{id}/full-export.xlsx`)
- To isté ako Excel jázd plánu (všetky jazdy, bez filtra druhu) a navyše hárok `Tankovania` (nastavené šírky stĺpcov, A4 na šírku, jedna strana na šírku, opakovaný prvý riadok): `Mesiac`, `Dátum`, `Litre`, `Cena (€)`, `Mesto`, `Zahraničie` (`áno`/`nie`), `Tachometer (km)`. Tankovania za celý rok auta, nie len za vybraný mesiac.
- Názov: `kniha_jazd_<ŠPZ>_<rok>_full_export.xlsx`.

### Excel jázd podľa filtra (`/trips.xlsx`)
- Jednoduchá tabuľka v jednom hárku `Kniha jázd` s rovnakými stĺpcami ako CSV, nie šablóna.

### Report CSV (`/month-plans/{id}/report.csv`)
- Jeden riadok s anglickými názvami stĺpcov: `month_plan_id`, `target_km`, `service_target_km`, `recorded_service_km`, `hidden_private_km`, `total_km`, `refueled_l`, `estimated_fuel_l`, `fuel_difference_l`, `average_consumption_l_per_100km`.

## Záloha a obnova

- Export: `GET /backup/export?sections=...`, súbor `kniha_jazd_backup_<dátum>_<čas>.json` (čas UTC). Sekcie: `settings`, `drivers`, `vehicles`, `customers`, `month_plans`, `trips`, `refuels`, `holidays`. Súbor má navyše údaje o aplikácii, čase exportu a zoznam sekcií. Logo ako súbor v zálohe nie je, len jeho adresa. Používatelia a relácie (tabuľky `users` a `sessions`) v zálohe nie sú a obnova ich nikdy nemení. Export aj import smie len Správca. Ak niektorý záznam obsahuje neplatné číslo (NaN alebo nekonečno), export sa nevytvorí a odpoveď 409 pomenuje prvý chybný záznam.
- Import: `POST /backup/import`, len súbory `.json`.
- Úplná obnova (voľba `Nahradiť existujúce jazdy a tankovania` zapnutá, v API `replace_existing=true`, a všetkých osem sekcií): zmaže a nahrá všetko zo súboru vrátane identifikátorov. Súbor musí mať sedem hlavných sekcií, `holidays` je voliteľná. Inak 400 a nič sa nezmení. Prázdne `settings` ani chýbajúce `holidays` uložené údaje neprepíšu.
- Čiastočný import: sekcia, ktorú súbor nemá, sa preskočí. Záznamy sa párujú podľa ŠPZ, čísla preukazu, názvu a adresy zákazníka (v rámci číselníka), auta a mesiaca plánu, dátumu sviatku a pre jazdy a tankovania podľa ich údajov.
  - Zapnutá voľba `Nahradiť existujúce jazdy a tankovania` pri výbere len niektorých sekcií: ak je vybraná sekcia `Jazdy`, jazdy tých plánov, ku ktorým súbor obsahuje jazdy, sa najprv zmažú a nahradia súborom; to isté platí pre sekciu `Tankovania`. Ostatné vybrané sekcie sa len dopĺňajú a aktualizujú.
  - Voľba vypnutá: len dopĺňanie a aktualizácia.
  - Záznam, ku ktorému sa nenájde nadradený záznam (napr. plán bez auta), sa preskočí. Odpoveď to uvádza.
- Import v časti `Záloha a obnova` v `Nastaveniach` má voľbu `Nahradiť existujúce jazdy a tankovania` na začiatku vypnutú a zaškrtnuté všetky sekcie. Riadok pod voľbou a otázka pred spustením vždy hovoria, čo sa pri aktuálnom výbere stane: len zlúčenie bez mazania; nahradenie jázd a tankovaní z plánov v súbore a zlúčenie ostatných sekcií; alebo (voľba a všetkých osem sekcií) úplná obnova, pri ktorej sa celá databáza nahradí obsahom súboru (červený riadok). Neúplný súbor server pri úplnej obnove odmietne a nič nezmení. V API je `replace_existing` predvolene `true`.
- Číslo zapísané ako reťazec JSON alebo ako logická hodnota, ktoré sa nedá prečítať alebo nie je konečné, server odmietne s 400 pred akýmkoľvek zápisom a pomenuje sekciu, riadok a pole. Holé tokeny JSON NaN, Infinity, -Infinity a 1e999 odmietnu celý súbor bez udania miesta (`Súbor zálohy obsahuje neplatné číslo (NaN alebo nekonečno). Nič sa nezmenilo.`). Každá vybraná sekcia v súbore musí byť zoznam záznamov (prázdny zoznam `[]` je platný) a `meta.sections` zoznam, inak 400 s názvom sekcie a nič sa nezmení. Iná chyba importu dá všeobecný text `Import zálohy zlyhal: súbor zálohy má neplatný obsah. Nič sa nezmenilo.`, podrobnosti sú len v logu servera Ak databáza neodpovedá, server odpovie 503 `Databáza neodpovedá, skús to znova. Nič sa nezmenilo.`
- Import beží v jednej transakcii.

## Prihlásenie, používatelia a roly

- Stránka ukazuje vlastné prihlasovacie okno. Prihlásiť sa dá núdzovým účtom (meno a heslo z prostredia servera, stály záložný kľúč, vždy Správca, nikdy sa nezamkne) alebo účtom založeným vo webe. Nastavenie núdzového účtu je v README, časť Prihlásenie.
- Roly: `Správca` môže všetko. `Používateľ` vedie knihu jázd (jazdy, plány, tankovania, zákazníci, generovanie, exporty) a zoznamy číta. Správca navyše zakladá a spravuje používateľov, mení nastavenia a logo, zálohuje a obnovuje, zakladá, upravuje a maže autá a vodičov a pridáva a maže dni voľna. Používateľ tieto ovládacie prvky nevidí a server mu na ne odpovie 403 `Na túto akciu treba oprávnenie správcu.` Rola sa overuje pri každej požiadavke.
- `Používatelia` (karta v `Nastaveniach`, len Správca): zoznam so stavom a posledným prihlásením, `Pridať používateľa` (meno, voliteľné zobrazované meno, rola, heslo; stránka heslo vygeneruje a ukáže ho jedenkrát), `Nové heslo`, `Vypnúť` a `Zapnúť`, `Urobiť správcom` a `Urobiť používateľom`, `Odomknúť`, `Zmazať`. Núdzový účet je v zozname len zobrazený. Správca nemôže seba vypnúť, zmazať ani zmeniť na Používateľa; svoje heslo mení v `Môj účet`.
- Heslo nastavené Správcom je dočasné: používateľ si pri prvom prihlásení zvolí vlastné (aspoň 15 znakov, iné ako súčasné). Pri novom hesle od Správcu, pri zmene hesla (ostatné relácie) a pri vypnutí alebo zmazaní sa príslušné relácie ukončia.
- Meno používateľa: 3 až 32 znakov, písmená bez diakritiky, číslice, `.`, `_`, `-`; jedinečné bez ohľadu na veľkosť písmen; meno núdzového účtu je vyhradené.
- Po 10 zlých heslách pre meno sa toto meno na 60 sekúnd zamkne (aj pre správne heslo). Zlé prihlásenie sa pred odpoveďou 401 zdrží asi o sekundu a odpovie rovnako pre neznáme meno aj zlé heslo. Pri veľkom počte prihlásení naraz server odpovie 429 `Server je zaneprázdnený, skús to za chvíľu.`
- Relácia je cookie `kj_session` uložená v databáze: vyprší po 7 dňoch nečinnosti alebo 30 dňoch od prihlásenia. `Odhlásiť` ju zmaže a vždy odpovie 204, aj keď databáza nie je dostupná (stránka vtedy zabudne cookie, ale skopírovaný token ostane platný do vypršania relácie). Odpovede s osobnými údajmi (prihlásenie, používatelia, nastavenia, záloha, exporty) prehliadače neukladajú do pamäte. Súbory exportov v Exceli nenesú mená autorov zo šablóny, ako autor je uvedený `Kniha jázd`. Pri vypršaní stránka ukáže prihlasovacie okno (`Platnosť prihlásenia vypršala.`) a rozpísaná práca ostane; po novom prihlásení povie `Prihlásil si sa. Možno sa posledná akcia neuložila, skontroluj a zopakuj.` Odpočítavanie pri zamknutom mene je len informácia: formulár sa neblokuje a každé odoslanie ide na server, ktorý odpovie hneď. Núdzový účet sa podľa mena nezamyká. Obrazovka povinnej zmeny hesla má tlačidlo `Odhlásiť sa`.
- Každá odpoveď okrem obalu stránky (`/ui`), súborov `/assets`, `/health`, `/meta` a `/` nesie `Cache-Control: no-store`, aj chyby 401, 403, 404 a 422 (výnimka je neočakávaná chyba servera 500, tá nemá žiadnu hlavičku o ukladaní), takže ich neukladá ani spoločná vyrovnávacia pamäť, ani prehliadač pri návrate späť.
- Každé číselné pole v požiadavke musí byť konečné číslo: NaN, Infinity a 1e999 server odmietne s 422 `Zadaj konečné číslo.`
- Bez prihlásenia prejdú len `GET` a `HEAD` na `/health` a `/meta` (bez parametrov), `/ui`, `/ui/` a `/` (presmerovanie na `/ui`) a `POST /auth/login`, `POST /auth/logout`, `GET /auth/session`. Všetko ostatné vrátane `/docs`, exportov a zálohy odpovie 401 `Treba sa prihlásiť.`
- Skupiny ciest: `/auth/*` (`login`, `logout`, `session`, `password`), `/users*` (len Správca), a ďalej settings, holidays, vehicles, drivers, customers, month-plans, trips, refuels, backup. Zoznam rolí podľa cesty je v README.
- HTTP Basic prijíma server len pre núdzový účet, mlčky, bez výzvy prehliadaču (pre skripty). Platná cookie má prednosť.
- Zápisy po prihlásení musia prísť z tej istej stránky. Požiadavka z inej stránky dostane 403 `Požiadavka z inej stránky sa nepovolila.`
- Aplikácia nezaznamenáva, kto čo v údajoch zmenil.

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
