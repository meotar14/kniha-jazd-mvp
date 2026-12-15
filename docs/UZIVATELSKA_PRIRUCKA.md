# Používateľská príručka

Návod na prácu s aplikáciou Kniha jázd. Pre inštaláciu a spustenie pozri [README](../README.md). Prehľad všetkých funkcií je v dokumente [Funkcionality](FUNKCIONALITY.md).

## 1. Ako je aplikácia rozložená

Hore sú štyri záložky: `Mesiac`, `Jazdy`, `Evidencia` a `Nastavenia`. Vpravo hore vyberieš vozidlo, mesiac a rok. Tým je určený mesačný plán, s ktorým pracuješ. Tlačidlo ◐ prepína svetlý a tmavý vzhľad.

- `Mesiac` je hlavná obrazovka. Vľavo je súhrn plánu. Vpravo je zoznam jázd a tankovaní v poradí podľa dátumu.
- `Jazdy` je úplná tabuľka jázd a tankovaní. Má filtre, nastavenie stĺpcov, výber riadkov a hromadné mazanie.
- `Evidencia` obsahuje `Autá`, `Vodiči` a `Zákazníci`.
- `Nastavenia` obsahujú údaje o spoločnosti, logo, import zákazníkov, dni pracovného voľna a zálohu.

V ľavom hornom rohu je logo. Slabo ho vidno aj na pozadí, ako šikmo opakovaný vodotlač. Ak nenahráš vlastné logo, zobrazí sa predvolené. Postup je v časti 10.

Stránka používa pre to isté slová `auto` aj `vozidlo`. V `Evidencii` je `Auto`, vo výbere hore a v hláseniach `vozidlo`. Príručka používa slovo, ktoré je na danom mieste na obrazovke.

### Prihlásenie

Aplikácia sa pri otvorení opýta na meno a heslo. Zadáš ich raz za reláciu prehliadača a potom ich prehliadač posiela sám. Meno a heslo určuje ten, kto aplikáciu prevádzkuje. Odhlásenie neexistuje: zavri prehliadač.

### Mesačný sprievodca

Mesiac sa robí na záložke `Mesiac` v štyroch krokoch. Sú nad súhrnom a každý je dostupný kedykoľvek, poradie nie je povinné.

1. `Plán`: údaje plánu (vozidlo, vodič, adresa základne, stavy tachometra).
2. `Jazdy a tankovania`: zápis jázd a tankovaní, generovanie chýbajúcich jázd.
3. `Kontrola`: report s kilometrami a spotrebou.
4. `Export`: stiahnutie súborov.

Ak pre vybrané vozidlo a mesiac ešte nie je plán, aplikácia to napíše a ponúkne tlačidlo `Vytvoriť plán`.

## 2. Prvé nastavenie

V `Nastaveniach` vyplň názov spoločnosti, IČO, adresu sídla alebo základne a podľa potreby logo. Názov a logo sa používajú v hlavičke aplikácie a v exportoch.

## 3. Základné údaje

Pred generovaním jázd treba mať auto, vodiča a zákazníkov. Všetko je v `Evidencii`.

**Auto.** Zadaj ŠPZ, model, priemernú spotrebu (l/100 km) a objem nádrže. Voliteľne vyber hlavného vodiča. Ten sa potom predvyplní pri novom pláne. Auto môže mať vlastný zoznam zákazníkov, oddelený od spoločného.

**Vodič.** Zadaj meno a číslo vodičského preukazu.

**Zákazník.** Zadaj názov, adresu a vzdialenosť od základne v km. Vzdialenosť môžeš dať vypočítať tlačidlom `Dopočítať km z mapy` (pozri časť 6). Zákazníka, ktorého nechceš v generovaných jazdách, vyraď z generovania.

Zákazníkov môžeš triediť podľa mena, vzdialenosti, vytvorenia alebo úpravy. Označených zákazníkov môžeš naraz zaradiť do generovania alebo z neho vyradiť. Pri tlačidlách hromadných akcií vidíš `Vybrané: N`, teda koľko riadkov máš označených.

Auto, vodiča ani zákazníka nezmažeš, kým sa používa (v pláne alebo v jazdách). Aplikácia ti povie prečo.

## 4. Mesačný plán

Plán patrí jednému vozidlu a jednému mesiacu. Pre vozidlo a mesiac môže byť len jeden. Zadávaš:

- vozidlo a vodiča,
- rok a mesiac,
- adresu základne,
- počiatočný stav tachometra,
- koncový stav tachometra, ak ho už poznáš.

Ak existuje plán predchádzajúceho mesiaca, počiatočný stav sa doplní z jeho koncového stavu. Inak ho musíš zadať.

Koncový stav môžeš nechať prázdny, kým mesiac beží. Plán sa uloží s koncovým stavom rovnakým ako počiatočný a súhrn upozorní, že koncový stav chýba. Keď poznáš koncový stav, plán uprav.

Voliteľne zapni `Zohľadniť 10 % súkromných km mimo evidencie jázd`. Vtedy sa 10 % mesačného nájazdu vytvorí ako súkromné jazdy. Vidno ich v zozname jázd. V exportoch majú účel `Súkromná jazda` a bez adries. Počítajú sa do celkového nájazdu.

Zmazanie plánu zmaže aj jeho jazdy a tankovania. Aplikácia sa pred tým spýta.

## 5. Tankovania

Tlačidlom `Tankovanie` zapíšeš tankovanie: vozidlo, dátum, litre, cenu, mesto a či to bolo v zahraničí. Voliteľne aj stav tachometra. Plán sa nájde sám podľa vozidla a dátumu. Ak plán pre ten mesiac nie je, aplikácia ťa upozorní.

Tankovanie nemôže mať viac litrov, než je objem nádrže auta.

## 6. Jazdy

### Ručná jazda

Ručná jazda je jazda, ktorú chceš mať v evidencii presne tak, ako ju zadáš. Hodí sa aj na služobné cesty na viac dní: vyplň `Dátum` a `Dátum do`. Oba dni musia byť v mesiaci plánu. V dňoch ručných jázd generátor nevytvára ďalšie jazdy.

### Rýchle zadanie služobnej cesty

- Po výbere plánu sa `Štart` vyplní adresou základne. Ak ho prepíšeš, aplikácia ho už nemení.
- Po výbere zákazníka sa vyplní `Cieľ` a vzdialenosť z jeho záznamu. Pri políčku vidíš, odkiaľ číslo je: `z číselníka zákazníkov`, `odhad vzdialenosti` alebo `zadané ručne`.
- Políčko `Cesta tam a späť` je predvolene zapnuté a vzdialenosť zdvojnásobí. V poli je vždy číslo, ktoré sa uloží.
- Číslo, ktoré napíšeš sám, aplikácia neprepíše.
- Ak už pre rovnaký deň a zákazníka jazda existuje, aplikácia upozorní. Jazdu môžeš aj tak uložiť.
- Po uložení sa formulár vyčistí. Plán a dátum ostanú. Počas ukladania je tlačidlo zamknuté a ukazuje `Ukladám…`, aby sa jazda neuložila dvakrát.

### Odhad vzdialenosti

Tlačidlo `Odhadnúť vzdialenosť` (pri jazde) a `Dopočítať km z mapy` (pri zákazníkovi) vypočíta vzdialenosť cez verejné mapové služby. Na to sa na internet pošle adresa základne a adresa cieľa. Výsledok je orientačný, skontroluj ho. Ak služba neodpovie alebo adresu nenájde, zobrazí sa krátka správa a vzdialenosť zadáš ručne.

### Odhad paliva

V zozname jázd je stĺpec `Odhad paliva`. Ukazuje sa len pri ručných služobných jazdách, nie pri súkromných ani generovaných. Je to len odhad, nie je to faktúra, náhrada ani daňový doklad. Nikde sa neukladá, nie je v exportoch ani v zálohe.

Odhad je vzdialenosť × spotreba auta × cena za liter z posledného tankovania toho auta v deň jazdy alebo pred ním. Zahraničné tankovania a tankovania bez ceny sa preskočia. Ak sa použiteľná cena nenájde, stĺpec ukáže `bez ceny`. Rovnako ak má posledné tankovanie nezmyselnú cenu za liter: starší záznam sa vtedy nepoužije. Nad zoznamom je počet jázd bez ceny. Stĺpec môžeš skryť v ponuke `Stĺpce`.

## 7. Generovanie jázd

Generovanie spustíš len tlačidlom `Generovať jazdy (uprednostniť pracovné dni)` v súhrne plánu na záložke `Mesiac`. Samo sa nikdy nespustí. Ak chýbajú kilometre, tlačidlo ukazuje `Vygenerovať chýbajúcich N km`. Súkromné km zapneš políčkom pri tlačidle.

Generátor:

- dopĺňa len chýbajúce kilometre do cieľového nájazdu plánu, nič nemaže,
- uprednostňuje pracovné dni a vynecháva sviatky,
- nevytvára jazdy v dňoch, ktoré už majú ručnú jazdu,
- používa len zákazníkov povolených pre generovanie,
- drží dĺžku jazdy blízko skutočnej trasy tam a späť,
- pred dňom tankovania sa snaží mať nájazd, ktorý tankovanie vysvetľuje.

Ak je vygenerovaných km menej alebo viac než plán, aplikácia to napíše. Rozdiel medzi tankovaním a odhadovanou spotrebou väčší ako 10 l tiež.

## 8. Kontrola (report)

V kroku `Kontrola` tlačidlo `Načítať report znova` ukáže:

- cieľ km v pláne a cieľ služobných km,
- evidované služobné km,
- skryté súkromné km,
- spolu započítané km a počet jázd,
- natankované litre, odhadovanú a priemernú spotrebu.

## 9. Exporty

Exporty v kroku `Export` (alebo v ponuke `Export`) patria k vybranému plánu:

- `Jazdy plánu (CSV)`: jazdy plánu. Stĺpce: `Meno vodiča`, `ŠPZ`, `Dátum cesty`, `Km na začiatku`, `Km na konci`, `Účel cesty`, `Štartová adresa`, `Cieľová adresa`, `Vzdialenosť (km)`.
- `Jazdy plánu (Excel)`: kniha jázd v excelovej šablóne. Obsahuje mesačné hárky `MM_<rok>` pre všetky mesiace roka, v ktorých má vozidlo plán. Hárky mesiacov bez plánu ostanú bez jázd, ale v hlavičke majú rok exportu a názov spoločnosti z `Nastavení`. Ak má mesiac viac jázd, než sa zmestí do tabuľky, tabuľka sa predĺži.
- `Plán s tankovaniami (Excel)`: to isté a navyše hárok `Tankovania` s tankovaniami celého roka.
- `Report (CSV)`: čísla z kontroly.

V záložke `Jazdy` sú tlačidlá `Export filtrovaných jázd (CSV)` a `Export filtrovaných jázd (Excel)`. Exportujú len jazdy, ktoré zodpovedajú filtru. Excel z filtra je jedna jednoduchá tabuľka v hárku `Kniha jázd`, nie šablóna.

Stavy tachometra „Km na začiatku" a „Km na konci" sa v exportoch počítajú od počiatočného stavu plánu postupne cez jazdy podľa dátumu.

Excel má v hárkoch s jazdami nastavenú tlač: oblasť po posledný riadok súhrnu, na šírku, jedna strana na šírku a výška podľa počtu riadkov. Hárky mesiacov bez plánu toto nastavenie nemajú. Podľa skúšky v LibreOffice sa tlačia na tri strany na šírku. Ako to vyjde na tvojej tlačiarni, aplikácia nezaručuje.

## 10. Logo a vodotlač

Do `Nastavení` môžeš zadať adresu loga alebo ho nahrať tlačidlom `Nahrať logo zo súboru`. Podporované sú PNG, JPG, JPEG, WEBP a SVG.

- Logo je v rohu aplikácie a ako slabý šikmý vodotlač na pozadí.
- Bez vlastného loga, alebo ak sa vlastné nenačíta, sa použije predvolené logo.
- Súbor nahratého loga sa do zálohy neukladá, ukladá sa len jeho adresa. Súbor je uložený v kontajneri aplikácie. Ak sa aplikácia vytvorí nanovo alebo ju presunieš inam, môže zmiznúť a ostane predvolené logo. Vtedy nahraj logo znova.

## 11. Filtrovanie a výber

V zoznamoch `Plány` a `Jazdy` filtruješ podľa vozidla, vodiča, roka a mesiaca. Pri jazdách aj podľa druhu: všetky, len ručné, len generované služobné, len súkromné. Riadky vyberáš zaškrtnutím. Klik so Shiftom označí celý rozsah.

## 12. Úprava a mazanie

Záznam otvoríš na úpravu tlačidlom `Upraviť`. V zozname na `Mesiaci` klikni na riadok alebo naň prejdi klávesnicou a stlač Enter. Otvorí sa okno so všetkými poľami a tlačidlom `Zmazať`.

- Pred zmazaním sa aplikácia spýta a pri jazde a tankovaní uvedie dátum a kilometre alebo litre, aby si vedel, čo mažeš.
- Hromadné mazanie sa pýta s počtom záznamov. Ak sa niektoré riadky nedali zmazať, aplikácia napíše napríklad `Zmazané: 2. Preskočené: 3 (2× používa sa v jazdách, je hlavným vodičom vozidla).` Pri každom preskočenom riadku je dôvod, rovnaké dôvody sa spočítajú.
- Chyba pri poli sa ukáže priamo pri ňom a aj v pruhu pod horným panelom. Obyčajný výsledok zmizne po asi 6 sekundách. Chyba zostane, kým ju nezavrieš tlačidlom `×`.
- Po uložení nového záznamu sa na chvíľu zobrazí `Uložené.`.
- Ak by úprava auta alebo vodiča dala rovnakú ŠPZ alebo rovnaké číslo preukazu, ako už má iný záznam, aplikácia úpravu odmietne a napíše napríklad `Vozidlo so ŠPZ AB123CD už existuje` alebo `Vodič s číslom preukazu 123456 už existuje`. Rovnaká správa príde aj pri zakladaní nového záznamu.

## 13. Import zákazníkov z CSV

V `Nastaveniach` tlačidlom `Vybrať súbor` vyber súbor CSV. Vedľa tlačidla je názov súboru, kým nič nevyberieš, stojí tam `Nevybraný súbor`. Stĺpce sa rozpoznajú podľa hlavičky: `name` alebo `nazov`, `address` alebo `adresa` a nepovinne `distance_from_base_km`. Ak sa stĺpce volajú inak, vyber ich v zoznamoch pod výberom súboru. Súbor netreba upravovať. Oddeľovač môže byť čiarka aj bodkočiarka: vyberie sa ten, ktorý rozdelí hlavičku na viac stĺpcov, pri rovnosti čiarka. Čo je v úvodzovkách, ostáva v jednom stĺpci, aj keď tam je čiarka alebo bodkočiarka. Úvodzovka v strede názvu stĺpca je obyčajný znak.

Súbor môže mať najviac 2 MB a 1000 riadkov s údajmi (bez hlavičky). Väčší súbor aplikácia odmietne (`Súbor CSV je príliš veľký, najviac je 2 MB`, resp. `Súbor CSV má príliš veľa riadkov (viac ako 1000), najviac je 1000 dátových riadkov`) a nič sa neuloží. Súbor musí byť v kódovaní UTF-8. Ak nie je, aplikácia napíše `Súbor CSV nie je v kódovaní UTF-8. V Exceli ho ulož ako „CSV UTF-8“.`

- Zákazník s rovnakým názvom a adresou sa neduplikuje, len sa mu zmení vzdialenosť.
- Ak vzdialenosť chýba a je zadaná adresa základne, aplikácia ju odhadne cez mapovú službu.
- Riadky, ktoré sa nepodarilo načítať, sa vypíšu s dôvodom.

## 14. Dni pracovného voľna

Štátne sviatky Slovenskej republiky sa pre rok doplnia automaticky. Generátor v tie dni nevytvára jazdy. V `Nastaveniach` môžeš pridať aj vlastný deň voľna. Zmazaný štátny sviatok sa pri ďalšom načítaní roka vráti.

## 15. Záloha a obnova

V `Nastaveniach` v časti `Záloha a obnova` zálohuješ aj obnovuješ. Zálohu urob pred väčšou zmenou. Súbor ulož mimo počítača, na ktorom aplikácia beží.

**Záloha.** V časti `Export` zaškrtni sekcie (nastavenia, vodiči, autá, zákazníci, plány, jazdy, tankovania, sviatky) a stlač `Exportovať vybrané sekcie (JSON)`. Stiahne sa súbor JSON.

**Obnova.** V časti `Import` tlačidlom `Vybrať súbor` vyber súbor zálohy, zaškrtni sekcie a rozhodni sa pre `Úplná obnova vybraných sekcií`. Obnova sa spustí tlačidlom `Importovať vybrané sekcie`:

- Úplná obnova pri všetkých sekciách nahradí všetky údaje stavom zo súboru. Súbor musí obsahovať všetkých sedem hlavných sekcií: nastavenia, vodičov, autá, zákazníkov, plány, jazdy a tankovania. Sviatky sú voliteľné. Ak čosi chýba, aplikácia obnovu odmietne a nič sa nezmení. Ak súbor sviatky nemá, ostanú tie, ktoré v aplikácii už sú.
- Čiastočný súbor (napríklad len zákazníci) ostatné údaje nemaže. Sekcia, ktorú si zaškrtol, ale súbor ju neobsahuje, sa preskočí.
- Ak vyberieš len niektoré sekcie a `Úplná obnova vybraných sekcií` je zapnutá, jazdy a tankovania plánov zo súboru (ak ich máš zaškrtnuté) sa nahradia údajmi zo súboru. Ak je vypnutá, údaje sa len dopĺňajú a aktualizujú.
- Údaje sa pri dopĺňaní priraďujú podľa ŠPZ, čísla preukazu, mena a adresy zákazníka, mesiaca plánu a dátumu sviatku. Záznam, ku ktorému súbor nemá nadradený záznam, sa preskočí.
