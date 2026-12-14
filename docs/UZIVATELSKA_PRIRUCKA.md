# Používateľská Príručka

Tento dokument je stručný návod pre bežného používateľa aplikácie `kniha-jazd-mvp`.

## 0. Ako je aplikácia rozložená

Hore sú štyri položky: `Mesiac`, `Jazdy`, `Evidencia` a `Nastavenia`. Vpravo hore vyberieš vozidlo a mesiac s rokom; tým je určený mesačný plán, s ktorým pracuješ. Ak by pre rovnaké vozidlo a mesiac existovalo viac plánov, zobrazí sa výber plánu (vodiča) a nič sa nevyberie samo.

- `Mesiac` je hlavná obrazovka. Tlačidlá `Pridať jazdu` a `Tankovanie` sú aj v `Jazdách`; tam sú stĺpce a hromadné akcie zbalené v ponukách `Stĺpce` a `Hromadné akcie`. Vľavo je súhrn plánu (stavy tachometra, cieľový nájazd, zaznamenané km osobitne služobné a súkromné, rozdiel voči plánu, počet jázd a tankovaní), vpravo chronologický zoznam jázd a tankovaní s tlačidlami `Pridať jazdu`, `Tankovanie` a `Export`. Nad nimi sú kroky `1 Plán`, `2 Jazdy a tankovania`, `3 Kontrola`, `4 Export`; každý krok je dostupný priamo a nie je medzi nimi povinné poradie.
- `Jazdy` je úplná tabuľka jázd a tankovaní so všetkými filtrami, nastavením stĺpcov, výberom riadkov a hromadným mazaním.
- `Evidencia` obsahuje `Autá` (aj prehľad priemernej spotreby), `Vodiči` a `Zákazníci`.
- `Nastavenia` obsahujú firemné údaje, import zákazníkov, sviatky a zálohy.

Formuláre pre novú jazdu, tankovanie a plán sa otvoria v okne po stlačení príslušného tlačidla. Generovanie jázd sa spustí len tlačidlom `Generuj jazdy` v súhrne plánu, nikdy samo pri prepnutí mesiaca. Ak koncový stav tachometra nie je zadaný, súhrn to hovorí a rozdiel voči plánu nehodnotí.

## 1. Prvé Nastavenie

Po prvom spustení otvor záložku `Nastavenia` a vyplň:
- názov spoločnosti
- IČO
- adresu sídla alebo základne
- logo firmy

Tieto údaje sa používajú v hlavičke aplikácie a pri exportoch.

## 2. Založenie Základných Dát

Pred generovaním jázd je potrebné vytvoriť:
- auto
- vodiča
- zákazníkov

### Auto
Vyplň:
- ŠPZ
- model
- priemernú spotrebu
- objem nádrže
- prípadne hlavného vodiča

Ak nastavíš hlavnému autu vodiča, pri vytváraní nového mesačného plánu sa tento vodič predvyplní automaticky.

Pri novom mesačnom pláne sa zároveň vie predvyplniť:
- počiatočný stav km z koncového stavu predchádzajúceho mesiaca pre rovnaké auto
- základná adresa z predchádzajúceho plánu pre rovnaké auto a vodiča

### Vodič
Vyplň:
- meno
- číslo vodičského preukazu

### Zákazníci
Pri zákazníkovi vyplň:
- názov
- adresu
- vzdialenosť od základne

Ak vzdialenosť nevieš, môžeš použiť tlačidlo na dopočítanie z mapy.

## 3. Mesačný Plán

Na `Mesiaci` tlačidlom `Vytvoriť plán` (alebo v kroku `1 Plán` tlačidlom `Nový plán`) vytvor mesačný plán; zoznam plánov s filtrami je v kroku `1 Plán`:
- vozidlo
- vodič
- rok a mesiac
- základná adresa
- počiatočný stav km
- koncový stav km, ak ho už poznáš

Ak koncový stav km ešte nevieš, môžeš plán uložiť aj bez neho. Systém ho dočasne nastaví rovnako ako počiatočný stav a neskôr ho pri ukončení mesiaca upravíš.

Voliteľne môžeš zapnúť:
- `Zohľadniť 10 % súkromných km mimo evidencie jázd`

Tento režim znamená:
- 10 % z mesačného nájazdu sa vygeneruje ako súkromné jazdy
- tieto jazdy budú viditeľné v zozname jázd
- v exporte budú mať účel `Sukromna jazda`
- tieto km sa započítajú do celkového mesačného plánu

## 4. Tankovania

Na `Mesiaci` tlačidlom `Tankovanie` môžeš zapisovať tankovania:
- vyber auto
- zadaj dátum
- litre
- cenu
- mesto
- prípadne označ zahraničie

Mesačný plán sa priradí automaticky podľa auta a dátumu.

## 5. Ručné Jazdy

Ručná jazda slúži na:
- reálne jazdy, ktoré chceš mať explicitne v evidencii
- služobné cesty na viac dní

Pri jazde môžeš zadať:
- mesačný plán
- zákazníka
- dátum
- dátum do
- štart
- cieľ
- vzdialenosť
- poznámku

Ak zadáš rozsah `dátum do`, generátor v týchto dňoch nebude vytvárať ďalšie jazdy.

Rýchle zadanie služobnej cesty:
- po výbere mesačného plánu sa `štart` vyplní adresou základne z plánu; ak ho prepíšeš, aplikácia ho už nemení
- po výbere zákazníka sa vyplní `cieľ` a vzdialenosť z katalógu zákazníka; pri políčku vidíš zdroj čísla (`z katalógu zákazníka`, `odhad vzdialenosti` alebo `zadané ručne`)
- zaškrtávacie políčko `Cesta tam a späť` (predvolene zapnuté) vzdialenosť zdvojnásobí; číslo v poli je vždy to, ktoré sa uloží
- číslo, ktoré napíšeš sám, aplikácia neprepíše pri zmene zákazníka ani políčka tam a späť; ak napíšeš presne automatickú hodnotu, počíta sa opäť ako automatická
- pre cieľ mimo katalógu zákazníkov použi tlačidlo `Odhadnúť vzdialenosť`; ak služba nie je dostupná, zobrazí sa krátka správa a jazdu môžeš uložiť s ručne zadanou vzdialenosťou
- ak už pre rovnaký deň a zákazníka jazda v načítanom zozname existuje, zobrazí sa upozornenie; jazdu môžeš aj tak uložiť
- po uložení sa formulár vyčistí (plán a dátum ostanú) a tlačidlo sa počas ukladania zamkne, aby sa jazda neuložila dvakrát

### Odhad paliva (len informatívny)

V zozname jázd je stĺpec `Odhad paliva` pre ručné služobné jazdy (nie súkromné a nie generované). Je to orientačný odhad: vzdialenosť × deklarovaná spotreba auta × cena z posledného tankovania toho istého auta k dátumu jazdy alebo pred ním. Nie je to faktúra, náhrada ani daňový doklad a nikam sa neukladá, nezobrazuje sa v exportoch ani v zálohe. Ak sa cena nedá určiť (chýba tankovanie s cenou, zahraničné tankovanie, nezmyselná cena alebo spotreba auta), riadok ukáže `bez ceny` a nad zoznamom je počet takých jázd. Ak je posledné tankovanie s nezmyselnou cenou (mimo rozumného rozsahu), ďalšie jazdy ukážu `bez ceny`, kým nepribudne nové použiteľné tankovanie (aplikácia zámerne nepoužije staršie tankovanie). Stĺpec môžeš skryť v nastavení stĺpcov.

## 6. Generovanie Jázd

Na `Mesiaci` (vľavo v súhrne plánu):
1. vyber vozidlo a mesiac
2. podľa potreby zaškrtni 10 % súkromných km mimo evidencie
3. klikni `Generuj jazdy` (pri chýbajúcich km sa tlačidlo volá `Vygenerovať chýbajúcich N km`); report je v kroku `3 Kontrola`, exporty v kroku `4 Export` alebo v ponuke `Export`

Generátor:
- preferuje pracovné dni
- rešpektuje ručne zadané jazdy
- rešpektuje dátumy tankovania
- negeneruje nezmyselné trasy
- snaží sa držať dĺžku jazdy blízko reálnej vzdialenosti

## 10. Záloha A Obnova

V `Nastaveniach` si vieš zvoliť, ktoré sekcie chceš:
- exportovať do JSON
- importovať späť do aplikácie

Možnosti importu:
- `Úplná obnova vybraných sekcií`
  Pri zapnutí a importe všetkých sekcií sa databáza obnoví presne zo zálohy.
- bez zapnutia
  Dáta sa len doplnia alebo aktualizujú bez mazania ostatných sekcií.

Pri čiastočnom importe sa nevybrané sekcie nemenia.

## 7. Report

Tlačidlo `Načítaj report` zobrazí:
- celkový cieľ km v pláne
- cieľ služobných km
- evidované služobné km
- skryté súkromné km
- spolu započítané km
- natankované litre
- odhadovanú spotrebu
- priemernú spotrebu

## 8. Exporty

### Export Jázd Pre Plán CSV
- jednoduchý export jázd pre vybraný plán

### Export Jázd Pre Plán Excel
- export do excel šablóny knihy jázd
- vypĺňa mesačné záložky za celý rok pre dané auto

### Export Mesačného Plánu: Jazdy + Tankovania
- ročný excel export jázd
- navyše obsahuje hárok `Tankovania`

### Export Reportu CSV
- kontrolný export čísel reportu

### Export Filtrovaných Jázd
- exportuje len to, čo je práve vyfiltrované v tabuľke

## 9. Filtrovanie

V zoznamoch `Plány` a `Jazdy` môžeš filtrovať podľa:
- auta
- vodiča
- roka
- mesiaca

Pri jazdách môžeš navyše filtrovať:
- len manuálne jazdy
- len generované jazdy
- len súkromné jazdy
- všetky jazdy

V zozname `Zákazníci` môžeš triediť podľa:
- mena
- vzdialenosti
- dátumu vytvorenia
- dátumu poslednej úpravy

Pri zákazníkoch môžeš tiež:
- prepínať medzi globálnym číselníkom a vlastným číselníkom konkrétneho auta
- hromadne označiť alebo vyradiť vybraných zákazníkov pre generovanie jázd

## 10. Editácia Záznamov

Každý záznam je možné upraviť tlačidlom `Upraviť`. V zozname na `Mesiaci` nemajú riadky tlačidlá: klikni na riadok (alebo naň prejdi klávesnicou a stlač Enter), otvorí sa okno úpravy a v ňom je aj tlačidlo `Zmazať` s potvrdením.

Výsledok akcie sa zobrazí v pruhu pod horným panelom. Obyčajný výsledok zmizne po približne 6 sekundách alebo pri zmene záložky či výberu vozidla a mesiaca. Chyba zostane, kým ju nezavrieš tlačidlom `×` alebo ju nenahradí iná správa.

Po vytvorení nového záznamu aplikácia zobrazí aj viditeľné potvrdenie uloženia, aby nevznikali duplicitné kliknutia.

Editácia sa otvára ako plný formulár, kde vidíš všetky polia naraz. To platí pre:
- autá
- vodičov
- zákazníkov
- plány
- jazdy
- tankovania

## 11. Záloha A Obnova

V záložke `Nastavenia` je sekcia:
- export zálohy do JSON
- import zálohy z JSON
- správa sviatkov a dní pracovného voľna

Odporúčaný postup:
1. pred aktualizáciou spraviť export zálohy
2. odložiť súbor mimo servera
3. až potom robiť update alebo redeploy
