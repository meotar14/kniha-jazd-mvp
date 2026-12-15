# Používateľská príručka

Návod na prácu s aplikáciou. Prehľad všetkých funkcií je v dokumente [Funkcionality](FUNKCIONALITY.md).

## 1. Ako je aplikácia rozložená

Hore sú štyri záložky: `Mesiac`, `Jazdy`, `Evidencia` a `Nastavenia`. Vpravo hore vyberieš vozidlo, mesiac a rok. Tým je určený mesačný plán, s ktorým pracuješ. Tlačidlo ◐ prepína svetlý a tmavý vzhľad.

- `Mesiac` je hlavná obrazovka. Vľavo je súhrn plánu. Vpravo je zoznam jázd a tankovaní v poradí podľa dátumu.
- `Jazdy` je úplná tabuľka jázd a tankovaní. Má filtre, nastavenie stĺpcov, výber riadkov a hromadné mazanie.
- `Evidencia` obsahuje `Autá`, `Vodiči` a `Zákazníci`.
- `Nastavenia` obsahujú údaje o spoločnosti, logo, import zákazníkov, dni pracovného voľna a zálohu.

V ľavom hornom rohu je logo. Slabo ho vidno aj na pozadí, ako šikmo opakovaná vodotlač. Ak nenahráš vlastné logo, zobrazí sa predvolené. Postup je v časti 10.

Stránka používa pre to isté slová `auto` aj `vozidlo`. V `Evidencii` je `Auto`, vo výbere hore a v hláseniach `vozidlo`. Príručka používa slovo, ktoré je na danom mieste na obrazovke.

### Prihlásenie

Aplikácia sa pri otvorení opýta na meno a heslo. Zadáš ich raz za reláciu prehliadača a potom ich prehliadač posiela sám. Meno a heslo určuje ten, kto aplikáciu prevádzkuje. Meno a heslo nepíš do adresy stránky, zadaj ich do prihlasovacieho okna prehliadača. Odhlásenie neexistuje: zavri prehliadač.

### Mesačný sprievodca

Mesiac sa robí na záložke `Mesiac` v štyroch krokoch. Sú nad súhrnom a každý je dostupný kedykoľvek, poradie nie je povinné.

1. `Plán`: údaje plánu (vozidlo, vodič, adresa základne, stavy tachometra).
2. `Jazdy a tankovania`: zápis jázd a tankovaní, generovanie chýbajúcich jázd.
3. `Kontrola`: report s kilometrami a spotrebou.
4. `Export`: stiahnutie súborov.

Ak pre vybrané vozidlo a mesiac ešte nie je plán, aplikácia to napíše a ponúkne tlačidlo `Vytvoriť plán`.

## 2. Prvé nastavenie

V `Nastaveniach` vyplň názov spoločnosti, IČO, adresu sídla alebo základne a podľa potreby logo. Názov spoločnosti sa používa v hlavičke aplikácie a v hlavičke mesačných hárkov exportov `Jazdy plánu (Excel)` a `Plán s tankovaniami (Excel)`. Logo sa zobrazuje len v aplikácii (v rohu a ako slabá vodotlač na pozadí).

## 3. Základné údaje

Pred generovaním jázd treba mať auto, vodiča a zákazníkov. Všetko je v `Evidencii`.

**Auto.** Zadaj `ŠPZ`, `Model`, `Spotreba (l/100 km)` (spotreba, ktorú od auta očakávaš) a `Objem nádrže (l)`. Voliteľne vyber hlavného vodiča. Ten sa potom predvyplní pri novom pláne. Auto môže mať vlastný zoznam zákazníkov, oddelený od spoločného.

**Vodič.** Zadaj meno a číslo vodičského preukazu.

**Zákazník.** Zadaj názov, adresu a vzdialenosť od základne v km. Vzdialenosť môžeš dať vypočítať tlačidlom `Dopočítať km z mapy` (pozri časť 6). Zákazníka, ktorého nechceš v generovaných jazdách, vyraď z generovania.

Zákazníkov môžeš triediť podľa mena, vzdialenosti, vytvorenia alebo úpravy. Označených zákazníkov môžeš naraz zaradiť do generovania alebo z neho vyradiť. Pri tlačidlách hromadných akcií vidíš `Vybrané: N`, teda koľko riadkov máš označených.

Auto nezmažeš, kým má mesačný plán alebo kým sa zákazníci z jeho vlastného číselníka používajú v jazdách. Vodiča nezmažeš, kým je v mesačnom pláne alebo je hlavným vodičom auta. Zákazníka nezmažeš, kým sa používa v jazdách. Aplikácia povie prečo.

## 4. Mesačný plán

Plán patrí jednému vozidlu a jednému mesiacu. Pre vozidlo a mesiac môže byť len jeden. Zadávaš:

- vozidlo a vodiča,
- rok a mesiac,
- adresu základne,
- počiatočný stav tachometra,
- koncový stav tachometra, ak ho už poznáš.

Ak existuje plán predchádzajúceho mesiaca, počiatočný stav sa doplní z jeho koncového stavu. Inak ho musíš zadať.

Koncový stav môžeš nechať prázdny, kým mesiac beží. Plán sa uloží s koncovým stavom rovnakým ako počiatočný a súhrn upozorní, že koncový stav chýba. Keď poznáš koncový stav, plán uprav.

Voliteľne zapni `Zohľadniť 10 % súkromných km mimo evidencie jázd`. Samotné uloženie plánu súkromné jazdy nevytvorí. Vzniknú až pri generovaní (časť 7): 10 % mesačného nájazdu sa vtedy vytvorí ako súkromné jazdy, ak je pri tlačidle `Generovať jazdy (uprednostniť pracovné dni)` zapnuté políčko `Pri generovaní započítať 10 % súkromných km mimo evidencie jázd`. Vidno ich v zozname jázd. V exportoch majú účel `Súkromná jazda` a bez adries. Počítajú sa do celkového nájazdu.

Zmazanie plánu zmaže aj jeho jazdy a tankovania. Aplikácia sa pred tým spýta.

## 5. Tankovania

Tlačidlom `Tankovanie` zapíšeš tankovanie. Povinné sú `Vozidlo`, `Dátum` a `Litre`. Voliteľne vyplň `Cena tankovania (€)`, `Mesto tankovania` a `Tachometer` a zaškrtni `Tankovanie v zahraničí`. Plán sa nájde sám podľa vozidla a dátumu. Ak plán pre ten mesiac nie je, aplikácia ťa upozorní.

Tankovanie nemôže mať viac litrov, než je objem nádrže auta.

## 6. Jazdy

### Ručná jazda

Ručná jazda je jazda, ktorú chceš mať v evidencii presne tak, ako ju zadáš. Hodí sa aj na služobné cesty na viac dní: vyplň `Dátum` a `Dátum do`. Oba dni musia byť v mesiaci plánu. V dňoch ručných jázd generátor nevytvára ďalšie služobné jazdy. Ak je pri generovaní zapnuté `Pri generovaní započítať 10 % súkromných km mimo evidencie jázd`, môže v ten istý deň pridať súkromnú jazdu (pri viacdňovej ručnej jazde v deň `Dátum`).

### Rýchle zadanie služobnej cesty

- Po výbere plánu sa `Štartová adresa` vyplní adresou základne. Ak ju prepíšeš, aplikácia ju už nemení.
- Po výbere zákazníka sa vyplní `Cieľová adresa` a vzdialenosť z jeho záznamu. Pri políčku vidíš, odkiaľ číslo je: `z číselníka zákazníkov`, `odhad vzdialenosti` alebo `zadané ručne`.
- Políčko `Cesta tam a späť` je predvolene zapnuté a vzdialenosť zdvojnásobí. V poli je vždy číslo, ktoré sa uloží.
- Číslo, ktoré do poľa napíšeš ručne, aplikácia neprepíše ani pri výbere zákazníka, ani pri prepnutí `Cesta tam a späť`. Výnimkou je tlačidlo `Odhadnúť vzdialenosť`: to číslo v poli nahradí odhadom.
- Ak už pre rovnaký deň a zákazníka jazda existuje, aplikácia upozorní. Jazdu môžeš aj tak uložiť.
- Po uložení sa formulár vyčistí. Plán a dátum ostanú. Počas ukladania je tlačidlo zamknuté a ukazuje `Ukladám…`, aby sa jazda neuložila dvakrát.

### Odhad vzdialenosti

Tlačidlá `Odhadnúť vzdialenosť` (pri jazde) a `Dopočítať km z mapy` (pri zákazníkovi) vypočítajú vzdialenosť cez verejné mapové služby. Na to sa na internet pošle štartová a cieľová adresa. Pri jazde je to `Štartová adresa` (predvyplnená adresou základne z plánu), pri zákazníkovi `Adresa sídla / základne` z `Nastavení`, ktorú treba mať vyplnenú. Výsledok je orientačný, skontroluj ho. Ak služba neodpovie alebo adresu nenájde, zobrazí sa krátka správa a vzdialenosť zadáš ručne.

### Odhad paliva

V zozname jázd je stĺpec `Odhad paliva`. Ukazuje sa len pri ručných služobných jazdách, nie pri súkromných ani generovaných. Je to len odhad, nie je to faktúra, náhrada ani daňový doklad. Nikde sa neukladá, nie je v exportoch ani v zálohe.

Odhad je vzdialenosť × spotreba auta × cena za liter z posledného tankovania toho auta v deň jazdy alebo pred ním. Zahraničné tankovania a tankovania bez ceny sa preskočia. Ak sa použiteľná cena nenájde, stĺpec ukáže `bez ceny`. Stĺpec ukáže `bez ceny` aj vtedy, ak má posledné tankovanie nezmyselnú cenu za liter. Starší záznam sa vtedy nepoužije. Nad zoznamom je počet jázd bez ceny. Stĺpec môžeš skryť v ponuke `Stĺpce`.

## 7. Generovanie jázd

Generovanie spustíš len tlačidlom `Generovať jazdy (uprednostniť pracovné dni)` v súhrne plánu na záložke `Mesiac`. Samo sa nikdy nespustí. Ak chýbajú kilometre, tlačidlo ukazuje `Vygenerovať chýbajúcich N km`. Súkromné km zapneš políčkom pri tlačidle.

Generátor:

- dopĺňa len chýbajúce kilometre do cieľového nájazdu plánu, nič nemaže,
- uprednostňuje pracovné dni a sviatky vynecháva; len ak nie je voľný žiadny pracovný deň, použije aj ostatné dni,
- nevytvára služobné jazdy v dňoch, ktoré už majú ručnú jazdu,
- používa len zákazníkov povolených pre generovanie,
- drží dĺžku jazdy blízko skutočnej trasy tam a späť,
- pred dňom tankovania sa snaží mať nájazd, ktorý tankovanie vysvetľuje.

Ak je spolu km za mesiac (ručné, generované aj súkromné) o aspoň 1 km menej alebo viac než plán, aplikácia to napíše v upozornení po generovaní, napríklad `Spolu km za mesiac: 980, plán na mesiac: 1000 km (menej o 20 km).` Rozdiel medzi tankovaním a odhadovanou spotrebou väčší ako 10 l tiež.

## 8. Kontrola (report)

V kroku `Kontrola` tlačidlo `Načítať report znova` ukáže:

- `Cieľový nájazd (plán)` a `Služobný cieľ po odpočte súkromných km`,
- `Zaznamenaný nájazd spolu (vrátane súkromných)`, `Služobné km (evidované)` a `Súkromné km`,
- jeden riadok o pláne: `Chýbajúci nájazd`, `Prekročený nájazd` alebo `Nájazd v súlade s plánom` (kým nie je zadaný konečný stav tachometra, je namiesto neho veta `Konečný stav tachometra zatiaľ nie je zadaný (alebo je mesiac 0 km). Rozdiel voči plánu sa nehodnotí, plán nie je overený.`),
- `Natankované`, `Odhad spotreby podľa plánu`, `Rozdiel medzi natankovaným a odhadom`, `Priemerná spotreba` a `Počet jázd`.

## 9. Exporty

Exporty v kroku `Export` (alebo v ponuke `Export`) patria k vybranému plánu:

- `Jazdy plánu (CSV)`: jazdy plánu. Stĺpce: `Meno vodiča`, `ŠPZ`, `Dátum cesty`, `Km na začiatku`, `Km na konci`, `Účel cesty`, `Štartová adresa`, `Cieľová adresa`, `Vzdialenosť (km)`.
- `Jazdy plánu (Excel)`: kniha jázd v excelovej šablóne. Obsahuje všetkých 12 mesačných hárkov `MM_<rok>`. Jazdy sú vyplnené v mesiacoch, v ktorých má vozidlo plán. Hárky mesiacov bez plánu ostanú bez jázd, ale v hlavičke majú rok exportu a názov spoločnosti z `Nastavení`. Ak má mesiac viac ako 34 jázd, tabuľka sa predĺži.
- `Plán s tankovaniami (Excel)`: to isté a navyše hárok `Tankovania` s tankovaniami celého roka.
- `Report (CSV)`: čísla z kontroly.

V záložke `Jazdy` sú tlačidlá `Export filtrovaných jázd (CSV)` a `Export filtrovaných jázd (Excel)`. Exportujú len jazdy, ktoré zodpovedajú filtru. Excel z filtra je jedna jednoduchá tabuľka v hárku `Kniha jázd`, nie šablóna.

Stavy tachometra „Km na začiatku“ a „Km na konci“ sa v exportoch počítajú od počiatočného stavu plánu postupne cez jazdy podľa dátumu.

Excel má v hárkoch s jazdami nastavenú tlač: oblasť po posledný riadok súhrnu, na šírku, jedna strana na šírku a výška podľa počtu riadkov. Hárky mesiacov bez plánu toto nastavenie nemajú, takže sa môžu vytlačiť rozdelené do šírky na viac strán. Ako sa hárok vytlačí na konkrétnej tlačiarni, aplikácia nezaručuje.

## 10. Logo a vodotlač

Do `Nastavení` môžeš zadať adresu loga a stlačiť `Uložiť nastavenia`. Alebo logo nahraj zo súboru: tlačidlom `Vybrať súbor` vyber obrázok (kým nič nevyberieš, stojí vedľa `Nevybraný súbor`) a stlač `Nahrať logo zo súboru`. Podporované sú PNG, JPG, JPEG, WEBP a SVG.

- Logo je v rohu aplikácie a ako slabá šikmá vodotlač na pozadí.
- Bez vlastného loga, alebo ak sa vlastné nenačíta, sa použije predvolené logo.
- Súbor nahratého loga sa do zálohy neukladá, ukladá sa len jeho adresa; po preinštalovaní alebo presune aplikácie môže zmiznúť a ostane predvolené logo, vtedy ho nahraj znova.

## 11. Filtrovanie a výber

V karte `Zoznam plánov` (krok `Plán` na záložke `Mesiac`, tlačidlo `Filtrovať`) a v záložke `Jazdy` (tlačidlo `Načítať jazdy`) filtruješ podľa vozidla, vodiča, roka a mesiaca. Pri jazdách aj podľa druhu: všetky, len ručné, len generované služobné, len súkromné. Riadky vyberáš zaškrtnutím. Klik so Shiftom označí celý rozsah.

## 12. Úprava a mazanie

Záznam otvoríš na úpravu tlačidlom `Upraviť`. Jazdu alebo tankovanie v zozname na `Mesiaci` otvoríš kliknutím na riadok. Na riadok môžeš prejsť aj klávesnicou a otvoriť ho klávesom Enter alebo medzerníkom. V okne jazdy a tankovania je aj tlačidlo `Zmazať`. Ostatné záznamy zmažeš tlačidlom `Zmazať` v riadku zoznamu.

- Pred zmazaním sa aplikácia spýta a pri jazde a tankovaní uvedie dátum a kilometre alebo litre, aby bolo jasné, čo sa maže.
- Hromadné mazanie sa pýta s počtom záznamov. Ak sa niektoré riadky nedali zmazať, aplikácia napíše napríklad `Zmazané: 2. Preskočené: 3 (2× používa sa v mesačných plánoch, je hlavným vodičom vozidla).` Takto to vyzerá pri vodičoch, dôvod je uvedený pri každom preskočenom riadku a rovnaké dôvody sa spočítajú. Preskočiť sa môžu len autá, vodiči a zákazníci.
- Chyba pri poli sa ukáže priamo pri ňom a aj v správe: v pruhu pod horným panelom, a keď je otvorené okno, v riadku na vrchu okna. Obyčajný výsledok v pruhu zmizne po asi 6 sekundách. Chyba v pruhu zostane, kým ju nezavrieš tlačidlom `×`, kým ju nenahradí nová správa, kým neprepneš záložku alebo kým hore nezmeníš vozidlo, rok či mesiac tak, že sa vyberie iný plán. Správa v okne sa sama neskryje.
- Po uložení nového záznamu sa hore na chvíľu zobrazí krátka správa, napríklad `Auto bolo uložené.`, `Vodič bol uložený.`, `Zákazník bol uložený.`, `Mesačný plán bol uložený.`, `Tankovanie bolo uložené.` alebo `Jazda bola uložená: 5. 3. 2026, 12 km`.
- Ak by úprava auta alebo vodiča dala rovnakú ŠPZ alebo rovnaké číslo preukazu, ako už má iný záznam, aplikácia úpravu odmietne a napíše napríklad `Vozidlo so ŠPZ AB123CD už existuje` alebo `Vodič s číslom preukazu 123456 už existuje`. Rovnaká správa príde aj pri zakladaní nového záznamu.

## 13. Import zákazníkov z CSV

V `Nastaveniach` v karte `Import zákazníkov` tlačidlom `Vybrať súbor` vyber súbor CSV. Vedľa tlačidla je názov súboru, kým nič nevyberieš, stojí tam `Nevybraný súbor`. Stĺpce sa rozpoznajú podľa hlavičky: `name` alebo `nazov`, `address` alebo `adresa` a nepovinne `distance_from_base_km`, `distance_km` alebo `vzdialenost_km`. Hlavička s diakritikou, napríklad `Názov`, sa automaticky nerozpozná: stĺpec vyber v zozname. To platí aj vtedy, ak sa stĺpce volajú inak. Súbor netreba upravovať.

Import spustíš takto: vyber súbor tlačidlom `Vybrať súbor`, podľa potreby vyber tri stĺpce v zoznamoch pod ním a stlač `Importovať CSV`. Oddeľovač môže byť čiarka aj bodkočiarka: vyberie sa ten, ktorý rozdelí hlavičku na viac stĺpcov, pri rovnosti čiarka. Čo je v úvodzovkách, ostáva v jednom stĺpci, aj keď tam je čiarka alebo bodkočiarka. Úvodzovka v strede názvu stĺpca je obyčajný znak.

Súbor môže mať najviac 2 MB a 1000 riadkov s údajmi (bez hlavičky). Väčší súbor aplikácia odmietne (`Súbor CSV je príliš veľký, najviac je 2 MB`, resp. `Súbor CSV má príliš veľa riadkov (viac ako 1000), najviac je 1000 dátových riadkov`) a nič sa neuloží. Súbor musí byť v kódovaní UTF-8. Ak nie je, aplikácia napíše `Súbor CSV nie je v kódovaní UTF-8. V Exceli ho ulož ako „CSV UTF-8“.`

- Zákazník s rovnakým názvom a adresou sa neduplikuje, len sa mu zmení vzdialenosť.
- Vzdialenosť zo súboru sa nekontroluje na „viac ako 0“: nula alebo záporné číslo sa uloží tak, ako je, a takého zákazníka generátor nepoužije.
- Ak vzdialenosť chýba a je zadaná adresa základne, aplikácia ju odhadne cez verejné mapové služby. Každý odhad vyžaduje spojenie s mapovými službami cez internet, preto import mnohých riadkov bez vzdialenosti môže trvať dlho.
- Po importe aplikácia napíše počty, napríklad `Import dokončený: vytvorené 5, aktualizované 2, chybné 2.` Za nimi uvedie prvých päť riadkov s problémom a dôvodom, napríklad `Riadky s problémom: riadok 3: chýba názov alebo adresa; riadok 7: vzdialenosť chýba a automatický odhad zlyhal.` Ak ich je viac, pripojí `a ďalších N.` Číslo riadku je poradie záznamu v súbore: hlavička je riadok 1 a úplne prázdne riadky sa nerátajú. Zoznam problémov má najviac 100 položiek, preto `N` v texte `a ďalších N` nie je väčšie než 95; presný počet chybných riadkov je pri slove `chybné`. Dôvod sa môže uviesť aj pri riadku, ktorý sa napriek tomu naimportoval, napríklad pri neplatnej vzdialenosti, ktorú nahradil odhad.

## 14. Dni pracovného voľna

Štátne sviatky Slovenskej republiky sa pre rok doplnia automaticky. Generátor v tie dni nevytvára služobné jazdy, pokiaľ v mesiaci ostáva voľný pracovný deň. Súkromné jazdy dáva na dni, v ktoré už je zapísaná služobná jazda, aj keď je to sviatok. Ak v pláne nie je žiadna služobná jazda, dá ich na dni, v ktoré by inak vytváral služobné jazdy. V `Nastaveniach` môžeš pridať aj vlastný deň voľna. Zmazaný štátny sviatok sa pri ďalšom načítaní roka vráti.

## 15. Záloha a obnova

V `Nastaveniach` v časti `Záloha a obnova` zálohuješ aj obnovuješ. Zálohu urob pred väčšou zmenou. Súbor ulož mimo počítača, na ktorom aplikácia beží.

**Záloha.** V časti `Export` zaškrtni sekcie (nastavenia, vodiči, autá, zákazníci, plány, jazdy, tankovania, sviatky) a stlač `Exportovať vybrané sekcie (JSON)`. Stiahne sa súbor JSON.

**Obnova.** V časti `Import` tlačidlom `Vybrať súbor` vyber súbor zálohy, zaškrtni sekcie a rozhodni sa pre `Úplná obnova vybraných sekcií`. Obnova sa spustí tlačidlom `Importovať vybrané sekcie`:

- Úplná obnova pri všetkých sekciách nahradí všetky údaje stavom zo súboru. Súbor musí obsahovať všetkých sedem hlavných sekcií: nastavenia, vodičov, autá, zákazníkov, plány, jazdy a tankovania. Sviatky sú voliteľné. Ak čosi chýba, aplikácia obnovu odmietne a nič sa nezmení. Ak súbor sviatky nemá, ostanú tie, ktoré v aplikácii už sú.
- Čiastočný súbor (napríklad len zákazníci) ostatné údaje nemaže. Sekcia, ktorá je zaškrtnutá, ale súbor ju neobsahuje, sa preskočí.
- Ak vyberieš len niektoré sekcie a `Úplná obnova vybraných sekcií` je zapnutá: pri zaškrtnutej sekcii `Jazdy` sa jazdy tých plánov, ku ktorým súbor obsahuje jazdy, nahradia údajmi zo súboru, a rovnako pri sekcii `Tankovania`. Ak je voľba vypnutá, údaje sa len dopĺňajú a aktualizujú.
- Pozor: v časti `Import` sú na začiatku zaškrtnuté všetky sekcie a zapnutá je voľba `Úplná obnova vybraných sekcií`. Ak vyberieš súbor úplnej zálohy a stlačíš `Importovať vybrané sekcie` bez zmeny, nahradia sa aktuálne údaje údajmi zo súboru (sviatky len vtedy, ak ich súbor obsahuje). Súbor, ktorý nie je úplnou zálohou, aplikácia pri týchto voľbách odmietne a nič sa nezmení. Pred obnovou sa aplikácia spýta, či pokračovať. Ak chceš údaje len doplniť, voľbu `Úplná obnova vybraných sekcií` vypni.
- Údaje sa pri dopĺňaní priraďujú podľa ŠPZ, čísla preukazu, mena a adresy zákazníka, mesiaca plánu a dátumu sviatku. Záznam, ku ktorému súbor nemá nadradený záznam, sa preskočí.
